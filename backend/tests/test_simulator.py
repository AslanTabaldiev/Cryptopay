"""Тестовый режим CHAIN_MODE=simulated."""

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import Services, create_app
from app.simulator import SimulatedBlockchain
from tests.fakes import MERCHANT, PAYER, InMemoryInvoiceRepository, InMemoryTimelineRepository, _in_memory_shop


def make_sim_client(**overrides):
    settings = Settings(merchant_address=MERCHANT, run_watcher=False, chain_mode="simulated",
                        sim_block_seconds=3600, required_confirmations=2, webhook_url=None, **overrides)
    services = Services.build(settings, repo=InMemoryInvoiceRepository(), timeline=InMemoryTimelineRepository(),
                              shop_orders=_in_memory_shop())
    return TestClient(create_app(services)), services


def test_simulator_routes_absent_in_normal_mode():
    from tests.fakes import make_client

    client, *_ = make_client()
    assert client.post("/api/simulator/transactions", json={}).status_code == 404


def test_simulated_payment_reaches_paid_as_blocks_grow():
    client, services = make_sim_client()
    chain: SimulatedBlockchain = services.chain
    invoice = client.post("/api/invoices", json={"amount_eth": "0.01", "description": "Кофе"}).json()

    sent = client.post("/api/simulator/transactions",
                       json={"from": PAYER, "to": MERCHANT, "value": invoice["amount_wei"]})
    assert sent.status_code == 200
    paid = client.post(f"/api/invoices/{invoice['id']}/transaction", json={"tx_hash": sent.json()["hash"]}).json()
    assert paid["status"] == "confirming" and paid["confirmations"] == 1

    chain.start_block += 1
    services.payments.process_pending()
    assert client.get(f"/api/invoices/{invoice['id']}").json()["status"] == "paid"


def test_reverted_transaction_fails_invoice():
    client, services = make_sim_client()
    invoice = client.post("/api/invoices", json={"amount_eth": "0.01", "description": "Кофе"}).json()
    tx = client.post("/api/simulator/transactions",
                     json={"from": PAYER, "to": MERCHANT, "value": invoice["amount_wei"], "revert": True}).json()
    result = client.post(f"/api/invoices/{invoice['id']}/transaction", json={"tx_hash": tx["hash"]}).json()
    assert result["status"] == "failed"
    assert "reverted" in result["failure_reason"]


def test_time_travel_expires_invoice():
    client, _ = make_sim_client()
    invoice = client.post("/api/invoices", json={"amount_eth": "0.01", "description": "Кофе", "ttl_minutes": 5}).json()
    client.post("/api/simulator/time-travel", json={"minutes": 6})
    assert client.get(f"/api/invoices/{invoice['id']}").json()["status"] == "expired"
