"""Фикстуры E2E-тестов: сервер в тестовом режиме, браузер с фейковым кошельком, API-клиент.

E2E_BASE_URL — запуск smoke-тестов против задеплоенного сайта.
E2E_HEADLESS=0 — показать окно браузера; действия замедляются, чтобы их было видно.
E2E_SLOWMO — пауза после клика, ввода и перехода в секундах (с окном по умолчанию 0.8, без окна 0).
E2E_REPORT_DIR — папка для отчёта: результаты (e2e.json), скриншоты шагов и видео тестов с меткой video.
"""

from __future__ import annotations

import inspect
import json
import os
import platform
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
from selenium import webdriver
from selenium.common.exceptions import WebDriverException
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement

from recorder import Recorder

E2E_DIR = Path(__file__).resolve().parent
ROOT = E2E_DIR.parent
BACKEND_DIR = ROOT / "backend"
DIST_DIR = ROOT / "frontend" / "dist"
ARTIFACTS = E2E_DIR / "artifacts"
FAKE_WALLET_JS = (E2E_DIR / "fake_wallet.js").read_text(encoding="utf-8")

REMOTE_URL = os.environ.get("E2E_BASE_URL", "").rstrip("/")
HEADLESS = os.environ.get("E2E_HEADLESS", "1") != "0"
SLOWMO = float(os.environ.get("E2E_SLOWMO") or ("0" if HEADLESS else "0.8"))
REPORT_DIR = Path(os.environ["E2E_REPORT_DIR"]).resolve() if os.environ.get("E2E_REPORT_DIR") else None
REPORT: dict = {"tests": [], "environment": {}}

MERCHANT = "0x1111111111111111111111111111111111111111"
REQUIRED_CONFIRMATIONS = 2


# ================================================================ выбор тестов
def pytest_collection_modifyitems(config, items):
    """Против удалённого сервера запускаются только smoke-тесты."""
    if not REMOTE_URL:
        return
    skip = pytest.mark.skip(reason="E2E_BASE_URL задан: на удалённом сервере запускаются только smoke-тесты")
    for item in items:
        if "smoke" not in item.keywords:
            item.add_marker(skip)


def _first_paragraph(text: str | None) -> str:
    paragraph = inspect.cleandoc(text or "").split("\n\n")[0]
    return " ".join(line.strip() for line in paragraph.splitlines()).rstrip(".")


def _error_text(report) -> str:
    crash = getattr(report.longrepr, "reprcrash", None)
    text = crash.message if crash else str(report.longrepr)
    return text.split("\n")[0][:300]


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Результат теста нужен фикстуре driver для скриншота при падении и отчёту."""
    outcome = yield
    report = outcome.get_result()
    setattr(item, f"rep_{report.when}", report)
    if REPORT_DIR is None:
        return
    if report.when == "call" or (report.when == "setup" and not report.passed):
        title = _first_paragraph(item.function.__doc__)
        match = re.match(r"(TC-\d+)\.\s*(.*)", title)
        REPORT["tests"].append({
            "id": match.group(1) if match else item.name,
            "title": match.group(2) if match else title,
            "name": item.name,
            "param": f"ввод: {next(iter(item.callspec.params.values()))}" if hasattr(item, "callspec") else None,
            "group": _first_paragraph(item.module.__doc__),
            "file": item.module.__name__.split(".")[-1] + ".py",
            "outcome": "skipped" if report.skipped else report.outcome,
            "duration": round(report.duration, 2),
            "error": _error_text(report) if report.failed else None,
            "screenshots": getattr(item, "screenshots", []),
            "video": getattr(item, "video", None),  # заполняется после теста в фикстуре driver
        })


def pytest_sessionfinish(session, exitstatus):
    if REPORT_DIR is None:
        return
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    REPORT["environment"].update({"os": f"{platform.system()} {platform.release()}",
                                  "python": platform.python_version(),
                                  "base_url": REMOTE_URL or "локальный сервер, CHAIN_MODE=simulated"})
    (REPORT_DIR / "e2e.json").write_text(json.dumps(REPORT, ensure_ascii=False, indent=2), encoding="utf-8")


# ================================================================ сервер
def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_healthy(url: str, timeout: float = 40) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if httpx.get(f"{url}/health", timeout=2).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.3)
    raise RuntimeError(f"Сервер {url} не ответил на /health за {timeout} с")


@pytest.fixture(scope="session")
def base_url(tmp_path_factory) -> str:
    if REMOTE_URL:
        try:
            wait_healthy(REMOTE_URL, timeout=90)  # Render free tier долго просыпается
        except RuntimeError as exc:
            pytest.exit(f"{exc}. Проверьте, что сервис на Render запущен.", returncode=3)
        yield REMOTE_URL
        return

    if not (DIST_DIR / "index.html").exists():
        pytest.exit("Нет собранного сайта. Выполните: cd frontend && npm ci && npm run build", returncode=2)

    port = free_port()
    url = f"http://127.0.0.1:{port}"
    workdir = tmp_path_factory.mktemp("server")
    env = {
        **os.environ,
        "CHAIN_MODE": "simulated",
        "SIM_BLOCK_SECONDS": "1.5",
        "REQUIRED_CONFIRMATIONS": str(REQUIRED_CONFIRMATIONS),
        "POLL_INTERVAL_SECONDS": "1",
        "DATABASE_URL": f"sqlite:///{workdir / 'e2e.db'}",
        "MERCHANT_ADDRESS": MERCHANT,
        "PUBLIC_URL": url,
        "WEBHOOK_URL": "",
        "WEBHOOK_SECRET": "e2e-secret",
        "API_KEY_REQUIRED": "false",
        "MERCHANT_API_KEY": "e2e-demo-key",
        "TELEGRAM_BOT_TOKEN": "",
        "TELEGRAM_CHAT_ID": "",
        "STATIC_DIR": str(DIST_DIR),
        "GITHUB_REPO": "",  # кнопка запуска тестов на странице /tests выключена: сервер не ходит в GitHub
    }
    log_file = open(workdir / "server.log", "w")
    process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:create_app", "--factory",
         "--host", "127.0.0.1", "--port", str(port)],
        cwd=BACKEND_DIR, env=env, stdout=log_file, stderr=subprocess.STDOUT,
    )
    try:
        wait_healthy(url)
        yield url
    finally:
        process.terminate()
        process.wait(timeout=10)
        log_file.close()
        ARTIFACTS.mkdir(exist_ok=True)
        (ARTIFACTS / "server.log").write_text((workdir / "server.log").read_text())


# ================================================================ API-помощник
class Api:
    """Подготовка данных и проверки через REST API."""

    def __init__(self, base_url: str):
        self.http = httpx.Client(base_url=base_url, timeout=15)

    def create_invoice(self, amount_eth: str = "0.001", description: str = "E2E-тест", **extra) -> dict:
        response = self.http.post("/api/invoices", json={"amount_eth": amount_eth, "description": description, **extra})
        response.raise_for_status()
        return response.json()

    def invoice(self, invoice_id: str) -> dict:
        return self.http.get(f"/api/invoices/{invoice_id}").json()

    def events(self, invoice_id: str) -> list[str]:
        return [e["type"] for e in self.http.get(f"/api/invoices/{invoice_id}/events").json()]

    def order(self, order_id: str) -> dict:
        return self.http.get(f"/api/shop/orders/{order_id}").json()

    def set_api_key_required(self, required: bool) -> None:
        self.http.post("/api/access", json={"required": required}).raise_for_status()

    def time_travel(self, minutes: float) -> None:
        self.http.post("/api/simulator/time-travel", json={"minutes": minutes}).raise_for_status()

    def submit_tx(self, invoice_id: str, tx_hash: str) -> httpx.Response:
        return self.http.post(f"/api/invoices/{invoice_id}/transaction", json={"tx_hash": tx_hash})


@pytest.fixture(scope="session")
def api(base_url) -> Api:
    return Api(base_url)


@pytest.fixture(autouse=True)
def _reset_api_key_switch(api):
    """Выключить проверку API-ключа после каждого теста."""
    yield
    if not REMOTE_URL:
        api.set_api_key_required(False)


# ================================================================ браузер
def _slow_down(monkeypatch) -> None:
    """Замедлить клики, ввод и переходы, чтобы в окне браузера было видно каждый шаг."""
    click, send_keys, get = WebElement.click, WebElement.send_keys, WebDriver.get

    def slow_click(self):
        try:
            self.parent.execute_script(
                "arguments[0].style.outline = '3px solid #f59e0b'; arguments[0].style.outlineOffset = '2px'", self)
        except WebDriverException:
            pass
        time.sleep(SLOWMO / 2)
        click(self)
        time.sleep(SLOWMO)

    def slow_send_keys(self, *value):
        text = "".join(map(str, value))
        if text and all(ch < "\ue000" for ch in text):  # обычный текст, не служебные клавиши
            for ch in text:
                send_keys(self, ch)
                time.sleep(0.05)
            time.sleep(SLOWMO / 2)
        else:
            send_keys(self, *value)

    def slow_get(self, url):
        get(self, url)
        time.sleep(SLOWMO)

    monkeypatch.setattr(WebElement, "click", slow_click)
    monkeypatch.setattr(WebElement, "send_keys", slow_send_keys)
    monkeypatch.setattr(WebDriver, "get", slow_get)


@pytest.fixture
def driver(request, base_url, monkeypatch):
    if SLOWMO > 0:
        _slow_down(monkeypatch)
    options = webdriver.ChromeOptions()
    if HEADLESS:
        options.add_argument("--headless=new")
    options.add_argument("--window-size=1280,1000")
    options.add_argument("--lang=ru-RU")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    browser = webdriver.Chrome(options=options)
    browser.set_page_load_timeout(90)

    if request.node.get_closest_marker("no_wallet") is None:
        browser.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source": FAKE_WALLET_JS})

    REPORT["environment"].setdefault("browser", f"Chrome {browser.capabilities.get('browserVersion', '')}"
                                     + (" (headless)" if HEADLESS else ""))
    request.node.screenshots = []
    recorder = None
    if REPORT_DIR is not None and request.node.get_closest_marker("video"):
        recorder = Recorder(browser).start()
        request.node.recorder, request.node.video = recorder, {}
    yield browser

    report = getattr(request.node, "rep_call", None)
    if recorder is not None:
        recorder.stop()
        _save_video(recorder, request.node)
    if report is not None and report.failed:
        ARTIFACTS.mkdir(exist_ok=True)
        browser.save_screenshot(str(ARTIFACTS / f"{request.node.name}.png"))
    if REPORT_DIR is not None and report is not None and not request.node.screenshots:
        caption = "Ошибка: состояние страницы при падении" if report.failed else "Итоговое состояние страницы"
        _save_snap(browser, request.node, caption)
    browser.quit()


def _safe_name(node) -> str:
    name = node.originalname
    if hasattr(node, "callspec"):
        name += "-" + str(next(iter(node.callspec.params.values())))
    return re.sub(r"[^a-z0-9_]+", "-", name.lower()).strip("-")


def _save_video(recorder: Recorder, node) -> None:
    """MP4 прогона и время каждого шага в нём: страница отчёта подсвечивает шаги во время просмотра."""
    file = f"video/{_safe_name(node)}.mp4"
    start = recorder.save(REPORT_DIR / file)
    if start is None:
        return
    for shot in node.screenshots:
        shot["t"] = round(max(shot.pop("at", start) - start, 0), 2)
    node.video["file"] = file


def _save_snap(browser, node, caption: str) -> None:
    folder = REPORT_DIR / "screenshots"
    folder.mkdir(parents=True, exist_ok=True)
    file = f"{_safe_name(node)}-{len(node.screenshots) + 1}.png"
    browser.save_screenshot(str(folder / file))
    shot = {"file": f"screenshots/{file}", "caption": caption}
    if getattr(node, "recorder", None) is not None:
        shot["at"] = time.time()
    node.screenshots.append(shot)


@pytest.fixture
def snap(request, driver):
    """Скриншот шага для отчёта: snap("Корзина собрана", scroll_to=".cart")."""

    def take(caption: str, scroll_to: str | None = None) -> None:
        if REPORT_DIR is None:
            return
        if scroll_to:
            driver.execute_script("document.querySelector(arguments[0])?.scrollIntoView({block: 'center'})",
                                  scroll_to)
        else:
            driver.execute_script("window.scrollTo(0, 0)")
        _save_snap(driver, request.node, caption)
        if getattr(request.node, "recorder", None) is not None:
            time.sleep(1.2)  # на видео шаг задерживается, чтобы его успели разглядеть

    return take
