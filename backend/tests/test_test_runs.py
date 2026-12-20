"""Кнопка «Запустить тесты»: статус прогона, запуск workflow и защита от частых запусков."""

from datetime import datetime, timedelta, timezone

import httpx
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import Services, create_app
from app.test_runs import GitHubActions
from tests.fakes import MERCHANT, InMemoryInvoiceRepository, InMemoryTimelineRepository, _in_memory_shop

NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)


class FakeGitHub:
    """Ответы REST API GitHub для одного репозитория."""

    def __init__(self, runs=None, report_sha="abc123"):
        self.runs = runs or []
        self.report_sha = report_sha
        self.dispatched = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/actions/workflows/test-report.yml/runs"):
            return httpx.Response(200, json={"workflow_runs": self.runs[:1]})
        if path.endswith("/branches/test-report"):
            if self.report_sha is None:
                return httpx.Response(404, json={})
            return httpx.Response(200, json={"commit": {"sha": self.report_sha}})
        if path.endswith("/dispatches") and request.method == "POST":
            self.dispatched.append(request.headers.get("Authorization"))
            return httpx.Response(204)
        return httpx.Response(404, json={})


def run(number=7, status="completed", conclusion="success", minutes_ago=60):
    created = (NOW - timedelta(minutes=minutes_ago)).isoformat().replace("+00:00", "Z")
    return {"run_number": number, "status": status, "conclusion": conclusion, "created_at": created,
            "updated_at": created, "display_title": "Прогон тестов", "html_url": f"https://github.com/r/{number}"}


def make_client(fake: FakeGitHub, token="secret-token"):
    settings = Settings(merchant_address=MERCHANT, run_watcher=False, webhook_url=None,
                        github_repo="owner/repo", github_token=token)
    github = GitHubActions("owner/repo", token, transport=httpx.MockTransport(fake.handler))
    services = Services.build(settings, repo=InMemoryInvoiceRepository(), timeline=InMemoryTimelineRepository(),
                              shop_orders=_in_memory_shop(), github=github)
    services.test_runs.clock = lambda: NOW
    services.test_runs.cache_seconds = 0
    return TestClient(create_app(services))


def test_status_shows_latest_run_and_report_commit():
    client = make_client(FakeGitHub(runs=[run()]))
    data = client.get("/api/test-runs").json()
    assert data["can_start"] is True
    assert data["run"]["number"] == 7 and data["run"]["active"] is False
    assert data["report_url"] == "https://raw.githubusercontent.com/owner/repo/abc123/"


def test_start_dispatches_workflow_with_server_token():
    fake = FakeGitHub(runs=[run(minutes_ago=60)])
    client = make_client(fake)
    response = client.post("/api/test-runs")
    assert response.status_code == 202
    assert fake.dispatched == ["Bearer secret-token"]
    assert response.json()["run"]["status"] == "queued"  # GitHub ещё не создал прогон


def test_cannot_start_while_run_is_active():
    fake = FakeGitHub(runs=[run(status="in_progress", conclusion=None, minutes_ago=10)])
    response = make_client(fake).post("/api/test-runs")
    assert response.status_code == 409
    assert fake.dispatched == []


def test_cooldown_after_recent_run():
    fake = FakeGitHub(runs=[run(minutes_ago=2)])
    response = make_client(fake).post("/api/test-runs")
    assert response.status_code == 429
    assert "3 мин" in response.json()["detail"]
    assert fake.dispatched == []


def test_without_token_status_works_but_start_is_disabled():
    fake = FakeGitHub(runs=[], report_sha=None)
    client = make_client(fake, token=None)
    data = client.get("/api/test-runs").json()
    assert data["can_start"] is False and data["run"] is None and data["report_url"] is None
    assert client.post("/api/test-runs").status_code == 503


def test_disabled_when_repo_not_configured():
    from tests.fakes import make_client as make_default_client

    client, *_ = make_default_client()
    assert client.get("/api/test-runs").json()["enabled"] is False
