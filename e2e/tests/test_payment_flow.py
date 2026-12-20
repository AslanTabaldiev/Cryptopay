"""Диаграммы 3.2 и 3.3: успешная оплата."""

import pytest

from conftest import REQUIRED_CONFIRMATIONS
from pages.base import BasePage
from pages.dashboard_page import DashboardPage
from pages.pay_page import AWAITING, CONFIRMING, PAID, PayPage
from pages.shop_page import ShopPage

pytestmark = pytest.mark.simulator


@pytest.mark.video
def test_tc08_full_purchase_flow_from_shop(driver, base_url, api, snap):
    """TC-08. Главный сценарий: корзина → счёт → оплата → подтверждения → вебхук → заказ оплачен."""
    shop = ShopPage(driver, base_url).open()
    shop.add("Латте", 2).add("Круассан")
    snap("Кофейня: в корзине Латте ×2 и Круассан, итого 0.0014 ETH")
    pay = shop.checkout()
    assert "return=/shop/orders/" in pay.url

    assert pay.status() == AWAITING
    assert pay.amount() == "0.0014 ETH"
    assert "Латте ×2" in pay.description() and "Круассан ×1" in pay.description()
    snap("Магазин создал счёт в CryptoPay: страница оплаты, статус «Ожидает оплаты»")

    pay.connect_wallet()
    pay.wait_connected()
    snap("Кошелёк подключён, кнопка «Оплатить 0.0014 ETH»")
    pay.pay()

    pay.wait_status(CONFIRMING)
    assert f"из {REQUIRED_CONFIRMATIONS}" in pay.state_text()
    snap("Сервер проверил транзакцию в блокчейне: «Подтверждается», 1 из 2")

    pay.wait_status(PAID)
    assert pay.state_title() == "Оплата получена"
    snap("Набрано 2 подтверждения: счёт «Оплачен»")

    timeline = pay.wait_timeline_contains("Вебхук")
    assert "Счёт создан" in timeline[0]
    assert any("Получена транзакция" in t for t in timeline)
    assert any(f"подтверждение {REQUIRED_CONFIRMATIONS} из {REQUIRED_CONFIRMATIONS}" in t for t in timeline)
    assert any("Счёт оплачен" in t for t in timeline)
    snap("Хронология платежа: все шаги диаграммы последовательности с точным временем", scroll_to=".timeline-card")

    # порядок событий как на диаграмме последовательности
    events = api.events(pay.invoice_id)
    order = ["invoice.created", "transaction.received", "transaction.confirmation", "invoice.paid", "webhook.delivered"]
    positions = [events.index(e) for e in order]
    assert positions == sorted(positions), events

    calls = pay.wallet()["calls"]
    assert calls.index("eth_requestAccounts") < calls.index("eth_chainId") < calls.index("eth_sendTransaction")

    order_page = pay.back_to_shop()
    order_page.wait_status("Оплачен")
    assert "Заказ оплачен" in order_page.find(".pay-card").text
    webhook = order_page.webhook_text()
    assert "Вебхук получен" in webhook and "invoice.paid" in webhook and "HMAC-SHA256" in webhook
    assert api.order(order_page.order_id)["status"] == "paid"
    snap("Магазин получил вебхук invoice.paid с верной подписью HMAC: заказ «Оплачен»")


def test_tc09_invoice_from_dashboard_paid_and_status_visible_to_merchant(driver, base_url, api):
    """TC-09. Счёт из кабинета оплачен по ссылке; продавец видит «Оплачен» в списке счетов."""
    dashboard = DashboardPage(driver, base_url).open()
    dashboard.create_invoice("0.003", "Подписка на месяц", order_id="ORDER-E2E-09")
    pay = dashboard.go_to_payment()

    pay.connect_and_pay()
    pay.wait_status(PAID)
    assert api.invoice(pay.invoice_id)["confirmations"] >= REQUIRED_CONFIRMATIONS

    dashboard.open()
    assert PAID in dashboard.wait_invoice_row("ORDER-E2E-09")


def test_tc10_wallet_on_wrong_network_is_switched_to_sepolia(driver, base_url, api):
    """TC-10. Кошелёк в сети Ethereum Mainnet → сайт сам переключает его на Sepolia и платёж проходит."""
    invoice = api.create_invoice("0.001", "Смена сети")
    pay = PayPage(driver, base_url).open_invoice(invoice["id"])
    pay.configure_wallet(chain_id="0x1")

    pay.connect_and_pay()
    pay.wait_status(CONFIRMING)
    wallet = pay.wallet()
    assert "wallet_switchEthereumChain" in wallet["calls"]
    assert wallet["chainId"] == "0xaa36a7"
    pay.wait_status(PAID)


def test_tc11_try_payment_button_on_home_creates_demo_invoice(driver, base_url):
    """TC-11. «Попробовать оплату» на главной создаёт демо-счёт на 0.001 ETH и открывает оплату."""
    home = BasePage(driver, base_url).open("/")
    home.click("Попробовать оплату")
    home.wait_url_contains("/pay/")
    pay = PayPage(driver, base_url).ready()
    assert pay.status() == AWAITING
    assert pay.amount() == "0.001 ETH"
    assert pay.button("Подключить MetaMask").is_displayed()
