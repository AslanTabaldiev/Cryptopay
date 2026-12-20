"""Диаграмма 3.1: создание счёта."""

import pytest

from pages.dashboard_page import DashboardPage
from pages.pay_page import AWAITING

pytestmark = pytest.mark.simulator


def test_tc05_merchant_creates_invoice_and_gets_payment_link(driver, base_url, api, snap):
    """TC-05. Счёт создаётся, появляется в списке со статусом «Ожидает оплаты», ссылка ведёт на оплату."""
    dashboard = DashboardPage(driver, base_url).open()
    assert not dashboard.api_key_required()

    dashboard.create_invoice("0.002", "Кофе в зёрнах 250 г", order_id="ORDER-E2E-05", ttl="30")
    card = dashboard.created_card_text()
    assert "Счёт создан" in card and "Кофе в зёрнах 250 г" in card and "0.002 ETH" in card

    row = dashboard.wait_invoice_row("ORDER-E2E-05")
    assert AWAITING in row and "0.002 ETH" in row
    snap("Кабинет: счёт создан и появился в списке со статусом «Ожидает оплаты»")

    pay = dashboard.go_to_payment()
    assert pay.status() == AWAITING
    assert pay.amount() == "0.002 ETH"
    assert pay.description() == "Кофе в зёрнах 250 г"
    snap("Ссылка ведёт на страницу оплаты с суммой и описанием счёта")
    assert "Счёт создан на 0.002 ETH" in pay.timeline()[0]
    assert api.invoice(pay.invoice_id)["order_id"] == "ORDER-E2E-05"


@pytest.mark.parametrize("amount, message", [
    ("0", "Сумма: должно быть больше 0"),
    ("abc", "Сумма: должно быть числом"),
    ("5000", "Сумма: должно быть не больше 1000"),
])
def test_tc06_invalid_amount_is_rejected(driver, base_url, amount, message):
    """TC-06. Неверная сумма → понятная ошибка на русском, счёт не создаётся."""
    dashboard = DashboardPage(driver, base_url).open()
    before = len(dashboard.invoice_rows())
    dashboard.create_invoice(amount, "Неверная сумма")
    assert message in dashboard.alert_text()
    assert not dashboard.exists(".created-card")
    assert len(dashboard.invoice_rows()) == before


def test_tc07_api_key_switch_protects_invoice_creation(driver, base_url, api):
    """TC-07. При включённой проверке ключа: без ключа форма скрыта, неверный ключ → ошибка,
    верный ключ → можно создать счёт. API без ключа отвечает 401."""
    dashboard = DashboardPage(driver, base_url).open()
    dashboard.toggle_api_key()
    assert dashboard.api_key_required()
    assert not dashboard.form_visible(), "форма доступна без ключа"
    assert api.http.post("/api/invoices", json={"amount_eth": "0.001", "description": "x"}).status_code == 401

    dashboard.apply_key("wrong-key")
    assert "Неверный API-ключ" in dashboard.alert_text()

    dashboard.apply_key(dashboard.shown_api_key())
    dashboard.wait_text(".ok-text", "Ключ принят")
    dashboard.create_invoice("0.001", "Счёт с ключом", order_id="ORDER-E2E-07")
    assert "Счёт с ключом" in dashboard.created_card_text()
