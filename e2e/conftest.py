"""Фикстуры E2E-тестов: сервер в тестовом режиме, браузер с фейковым кошельком, API-клиент.

E2E_BASE_URL — запуск smoke-тестов против задеплоенного сайта.
E2E_HEADLESS=0 — показать окно браузера.
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
from selenium import webdriver

E2E_DIR = Path(__file__).resolve().parent
ROOT = E2E_DIR.parent
BACKEND_DIR = ROOT / "backend"
DIST_DIR = ROOT / "frontend" / "dist"
ARTIFACTS = E2E_DIR / "artifacts"
FAKE_WALLET_JS = (E2E_DIR / "fake_wallet.js").read_text(encoding="utf-8")

REMOTE_URL = os.environ.get("E2E_BASE_URL", "").rstrip("/")
HEADLESS = os.environ.get("E2E_HEADLESS", "1") != "0"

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


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Результат теста нужен фикстуре driver для скриншота при падении."""
    outcome = yield
    report = outcome.get_result()
    setattr(item, f"rep_{report.when}", report)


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
@pytest.fixture
def driver(request, base_url):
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

    yield browser

    report = getattr(request.node, "rep_call", None)
    if report is not None and report.failed:
        ARTIFACTS.mkdir(exist_ok=True)
        browser.save_screenshot(str(ARTIFACTS / f"{request.node.name}.png"))
    browser.quit()
