"""Прогон всех тестов и сборка отчёта для сайта и документации.

    cd e2e && ../backend/.venv/bin/python make_report.py
    cd e2e && python make_report.py --out ../report     # так запускает GitHub Actions

Что делает:
  1. собирает сайт (npm run build) и запускает модульные и API-тесты бэкенда;
  2. запускает E2E-тесты Selenium со скриншотами шагов и видео главного сценария;
  3. пишет frontend/public/test-report/results.json, скриншоты и видео — их показывает страница /tests;
  4. пишет docs/09-test-report.md — тот же отчёт для GitHub;
  5. собирает сайт ещё раз, чтобы свежий отчёт попал в frontend/dist.

С --out отчёт только складывается в указанную папку (шаги 3–5 пропускаются): workflow
test-report.yml публикует её в ветку test-report, а сайт показывает оттуда последний прогон.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

E2E_DIR = Path(__file__).resolve().parent
ROOT = E2E_DIR.parent
BACKEND_DIR = ROOT / "backend"
OUT_DIR = ROOT / "frontend" / "public" / "test-report"
STAGE_DIR = E2E_DIR / "artifacts" / "report"  # новый отчёт собирается здесь, старый виден сайту до конца прогона
DOC = ROOT / "docs" / "09-test-report.md"
SITE_URL = "https://cryptopay-lw6t.onrender.com/tests"

STATUS = {"passed": "✅ пройден", "failed": "❌ упал", "skipped": "⏭ пропущен"}


def build_frontend() -> None:
    subprocess.run(["npm", "run", "build"], cwd=ROOT / "frontend", check=True, capture_output=True)


def run_backend_tests(tmp: Path) -> dict:
    xml_file = tmp / "backend.xml"
    subprocess.run([sys.executable, "-m", "pytest", "-q", f"--junitxml={xml_file}"], cwd=BACKEND_DIR)
    suite = ET.parse(xml_file).getroot()
    suite = suite if suite.tag == "testsuite" else suite.find("testsuite")
    total, failures, errors, skipped = (int(suite.get(k, 0)) for k in ("tests", "failures", "errors", "skipped"))
    return {"total": total, "failed": failures + errors, "skipped": skipped,
            "passed": total - failures - errors - skipped, "duration": round(float(suite.get("time", 0)), 2)}


def run_e2e_tests() -> dict:
    started = datetime.now()
    subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=E2E_DIR,
                   env={**os.environ, "E2E_REPORT_DIR": str(STAGE_DIR)})
    data = json.loads((STAGE_DIR / "e2e.json").read_text(encoding="utf-8"))
    (STAGE_DIR / "e2e.json").unlink()
    order = ["test_smoke.py", "test_create_invoice.py", "test_payment_flow.py", "test_payment_errors.py"]
    tests = sorted(data["tests"], key=lambda t: (order.index(t["file"]) if t["file"] in order else len(order),
                                                 int(t["id"][3:]) if t["id"].startswith("TC-") else 0))
    count = lambda outcome: sum(t["outcome"] == outcome for t in tests)  # noqa: E731
    return {"total": len(tests), "passed": count("passed"), "failed": count("failed"), "skipped": count("skipped"),
            "duration": round((datetime.now() - started).total_seconds(), 1),
            "environment": data["environment"], "tests": tests}


def write_markdown(report: dict) -> None:
    e2e, backend = report["e2e"], report["backend"]
    img = "../frontend/public/test-report/"
    lines = [
        "# 9. Отчёт о тестировании",
        "",
        "> Этот файл создаётся автоматически скриптом `e2e/make_report.py`. Тот же отчёт со",
        f"> скриншотами открывается на сайте: **[{SITE_URL}]({SITE_URL})**.",
        "",
        f"**Дата прогона:** {report['generated_at']}",
        "",
        "| Набор | Всего | Прошло | Упало | Время |",
        "|---|---|---|---|---|",
        f"| E2E (Selenium, {e2e['environment'].get('browser', 'Chrome')}) | {e2e['total']} | {e2e['passed']} | "
        f"{e2e['failed']} | {e2e['duration']} с |",
        f"| Модульные и API (pytest) | {backend['total']} | {backend['passed']} | {backend['failed']} | "
        f"{backend['duration']} с |",
        "",
        f"Окружение: {e2e['environment'].get('os')}, Python {e2e['environment'].get('python')}, "
        f"{e2e['environment'].get('base_url')}.",
        "",
    ]

    main = next((t for t in e2e["tests"] if t["id"] == "TC-08"), None)
    if main:
        lines += ["## Главный сценарий по шагам (TC-08)", "",
                  "Корзина → счёт → оплата → подтверждения → вебхук → заказ оплачен.", ""]
        if (main.get("video") or {}).get("file"):
            lines += [f"Видео прогона: [{main['video']['file']}]({img}{main['video']['file']}) "
                      f"(на сайте играет прямо на странице /tests).", ""]
        for i, shot in enumerate(main["screenshots"], 1):
            lines += [f"**Шаг {i}. {shot['caption']}**", "", f"![{shot['caption']}]({img}{shot['file']})", ""]

    lines += ["## Все E2E-тесты", "", "| ID | Тест-кейс | Результат | Время |", "|---|---|---|---|"]
    group = None
    for t in e2e["tests"]:
        if t["group"] != group:
            group = t["group"]
            lines.append(f"| | **{group}** | | |")
        title = t["title"] + (f" `[{t['param']}]`" if t["param"] else "")
        lines.append(f"| {t['id']} | {title} | {STATUS[t['outcome']]} | {t['duration']} с |")
    failed = [t for t in e2e["tests"] if t["outcome"] == "failed"]
    if failed:
        lines += ["", "## Упавшие тесты", ""]
        lines += [f"- **{t['id']}** {t['title']}: `{t['error']}`" for t in failed]
    lines.append("")
    DOC.write_text("\n".join(lines), encoding="utf-8")


def run_info() -> dict:
    """Где и кем запущен прогон: в GitHub Actions workflow передаёт это через переменные окружения."""
    if os.environ.get("GITHUB_ACTIONS"):
        server, repo, run_id = (os.environ.get(k, "") for k in ("GITHUB_SERVER_URL", "GITHUB_REPOSITORY", "GITHUB_RUN_ID"))
        return {"where": "GitHub Actions", "trigger": os.environ.get("E2E_TRIGGER") or "вручную",
                "number": int(os.environ.get("GITHUB_RUN_NUMBER", 0)) or None,
                "url": f"{server}/{repo}/actions/runs/{run_id}",
                "commit": os.environ.get("GITHUB_SHA", "")[:7]}
    return {"where": "локальный компьютер", "trigger": "make_report.py", "number": None, "url": None, "commit": None}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, help="только сложить отчёт в эту папку (для GitHub Actions)")
    args = parser.parse_args()

    shutil.rmtree(STAGE_DIR, ignore_errors=True)
    STAGE_DIR.mkdir(parents=True)
    tmp = STAGE_DIR.parent

    build_frontend()
    backend = run_backend_tests(tmp)
    e2e = run_e2e_tests()
    now = datetime.now(timezone.utc)
    report = {"generated_at": datetime.now().strftime("%d.%m.%Y %H:%M"),
              "generated_at_iso": now.isoformat(timespec="seconds"),
              "run": run_info(), "backend": backend, "e2e": e2e}
    (STAGE_DIR / "results.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    destination = args.out.resolve() if args.out else OUT_DIR
    shutil.rmtree(destination, ignore_errors=True)
    shutil.copytree(STAGE_DIR, destination)
    if not args.out:
        write_markdown(report)
        build_frontend()

    print(f"\nE2E: {e2e['passed']}/{e2e['total']}, бэкенд: {backend['passed']}/{backend['total']}")
    print(f"Отчёт: {destination / 'results.json'}" + ("" if args.out else f" и {DOC}"))
    return 0 if not (e2e["failed"] or backend["failed"]) else 1


if __name__ == "__main__":
    sys.exit(main())
