"""Запуск автотестов с сайта.

Кнопка на странице /tests запускает workflow .github/workflows/test-report.yml в GitHub Actions.
Он прогоняет модульные и E2E-тесты и кладёт отчёт (results.json, скриншоты, видео) в ветку
test-report. Сервер только запускает workflow и сообщает его статус: токен GitHub хранится
на сервере и в браузер не попадает.
"""

from __future__ import annotations

import threading
import time
from datetime import datetime, timedelta
from typing import Callable

import httpx
from fastapi import APIRouter, HTTPException, Request

from app.payments import utc_now

WORKFLOW = "test-report.yml"
REPORT_BRANCH = "test-report"
SOURCE = "кнопка на сайте"


class GitHubError(Exception):
    pass


class GitHubActions:
    """Адаптер к REST API GitHub: последний прогон workflow, коммит с отчётом, запуск."""

    def __init__(self, repo: str, token: str | None = None, transport: httpx.BaseTransport | None = None):
        self.repo = repo
        self.can_dispatch = bool(token)
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        self.http = httpx.Client(base_url=f"https://api.github.com/repos/{repo}", headers=headers,
                                 timeout=10, transport=transport)

    def _get(self, path: str, **params) -> httpx.Response:
        try:
            return self.http.get(path, params=params)
        except httpx.HTTPError as exc:
            raise GitHubError(f"GitHub недоступен: {exc}") from exc

    def latest_run(self) -> dict | None:
        response = self._get(f"/actions/workflows/{WORKFLOW}/runs", per_page=1)
        if response.status_code == 404:
            return None
        if response.status_code != 200:
            raise GitHubError(f"GitHub ответил {response.status_code}")
        runs = response.json().get("workflow_runs", [])
        return runs[0] if runs else None

    def report_commit(self) -> str | None:
        response = self._get(f"/branches/{REPORT_BRANCH}")
        if response.status_code == 404:
            return None
        if response.status_code != 200:
            raise GitHubError(f"GitHub ответил {response.status_code}")
        return response.json()["commit"]["sha"]

    def dispatch(self, source: str) -> None:
        try:
            response = self.http.post(f"/actions/workflows/{WORKFLOW}/dispatches",
                                      json={"ref": "main", "inputs": {"source": source}})
        except httpx.HTTPError as exc:
            raise GitHubError(f"GitHub недоступен: {exc}") from exc
        if response.status_code not in (200, 204):
            raise GitHubError(f"GitHub не принял запуск ({response.status_code})")


def _parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


class TestRuns:
    """Статус прогонов для страницы /tests и защита от слишком частых запусков."""

    __test__ = False  # не тестовый класс для pytest, хоть и начинается с Test

    def __init__(self, github: GitHubActions | None, cooldown_minutes: float = 5,
                 clock: Callable[[], datetime] = utc_now, cache_seconds: float | None = None):
        self.github = github
        self.cooldown = timedelta(minutes=cooldown_minutes)
        self.clock = clock
        # без токена у GitHub лимит 60 запросов в час, поэтому статус кешируется дольше
        self.cache_seconds = cache_seconds if cache_seconds is not None else (10 if github and github.can_dispatch else 90)
        self._lock = threading.Lock()
        self._cache: tuple[float, dict] | None = None
        self._requested_at: datetime | None = None  # запуск отправлен, а GitHub ещё не показал прогон

    def status(self, fresh: bool = False) -> dict:
        if self.github is None:
            return {"enabled": False, "can_start": False, "run": None, "report_url": None, "next_start_at": None}
        with self._lock:
            if not fresh and self._cache and time.monotonic() - self._cache[0] < self.cache_seconds:
                return self._with_pending(self._cache[1])
            try:
                run, commit = self.github.latest_run(), self.github.report_commit()
            except GitHubError as exc:
                if self._cache:
                    return self._with_pending(self._cache[1])
                return {"enabled": True, "can_start": False, "run": None, "report_url": None,
                        "next_start_at": None, "error": str(exc)}
            data = {
                "enabled": True,
                "can_start": self.github.can_dispatch,
                "run": self._describe(run) if run else None,
                "report_url": f"https://raw.githubusercontent.com/{self.github.repo}/{commit}/" if commit else None,
                "next_start_at": None,
            }
            if run:
                next_start = _parse_time(run["created_at"]) + self.cooldown
                if next_start > self.clock():
                    data["next_start_at"] = next_start.isoformat()
            self._cache = (time.monotonic(), data)
            return self._with_pending(data)

    def start(self) -> dict:
        if self.github is None or not self.github.can_dispatch:
            raise HTTPException(503, "Запуск тестов с сайта не настроен: на сервере не задан GITHUB_TOKEN.")
        current = self.status(fresh=True)
        run = current["run"]
        if run and run["active"]:
            raise HTTPException(409, f"Прогон #{run['number']} уже идёт. Дождитесь результата.")
        if current["next_start_at"]:
            wait = _parse_time(current["next_start_at"]) - self.clock()
            minutes = max(1, round(wait.total_seconds() / 60))
            raise HTTPException(429, f"Тесты запускались только что. Следующий запуск — через {minutes} мин.")
        try:
            self.github.dispatch(SOURCE)
        except GitHubError as exc:
            raise HTTPException(502, str(exc)) from exc
        with self._lock:
            self._requested_at = self.clock()
            self._cache = None
        return self.status()

    def _with_pending(self, data: dict) -> dict:
        """GitHub создаёт прогон через несколько секунд после запуска: до этого показываем «в очереди»."""
        requested = self._requested_at
        if requested is None:
            return data
        run = data["run"]
        if (run and _parse_time(run["created_at"]) >= requested - timedelta(seconds=5)) \
                or self.clock() - requested > timedelta(minutes=2):
            self._requested_at = None
            return data
        return {**data, "run": {"number": (run["number"] + 1) if run else 1, "status": "queued", "conclusion": None,
                                "active": True, "created_at": requested.isoformat(), "updated_at": None,
                                "title": SOURCE, "url": None}}

    @staticmethod
    def _describe(run: dict) -> dict:
        return {
            "number": run["run_number"],
            "status": run["status"],  # queued, in_progress, completed
            "conclusion": run.get("conclusion"),  # success, failure, cancelled
            "active": run["status"] != "completed",
            "created_at": run["created_at"],
            "updated_at": run.get("updated_at"),
            "title": run.get("display_title"),
            "url": run.get("html_url"),
        }


router = APIRouter(prefix="/api/test-runs", tags=["Тесты"])


@router.get("", summary="Последний прогон автотестов и адрес его отчёта")
def get_test_runs(request: Request):
    return request.app.state.services.test_runs.status()


@router.post("", status_code=202, summary="Запустить автотесты в GitHub Actions")
def start_test_run(request: Request):
    return request.app.state.services.test_runs.start()
