"""Альтернативные ветки диаграмм 3.2 и 3.3."""

import pytest

from pages.pay_page import AWAITING, CONFIRMING, EXPIRED, FAILED, PayPage
from pages.shop_page import ShopPage

pytestmark = pytest.mark.simulator

REJECTED = "Вы отклонили запрос в MetaMask."


@pytest.mark.no_wallet
def test_tc12_no_metamask_installed(driver, base_url, api):
    """TC-12. В браузере нет MetaMask → ссылка «Установить MetaMask» и подсказка, кнопки оплаты нет."""
    invoice = api.create_invoice("0.001", "Без кошелька")
    pay = PayPage(driver, base_url).open_invoice(invoice["id"])
    assert pay.has_install_metamask()
    assert "MetaMask не найден" in pay.find(".pay-actions").text
    assert not pay.find_all("button.btn-primary")


def test_tc13_buyer_rejects_wallet_connection(driver, base_url, api):
    """TC-13. Покупатель нажал «Отмена» при подключении кошелька → сообщение, можно попробовать снова."""
    invoice = api.create_invoice("0.001", "Отказ при подключении")
    pay = PayPage(driver, base_url).open_invoice(invoice["id"])
    pay.configure_wallet(reject_connect=True)

    pay.connect_wallet()
    assert pay.alert_text() == REJECTED
    assert pay.button("Подключить MetaMask").is_enabled()
    assert pay.status() == AWAITING


def test_tc14_buyer_rejects_payment(driver, base_url, api):
    """TC-14. Покупатель отклонил перевод в кошельке → счёт остаётся «Ожидает оплаты», на сервер ничего не ушло."""
    invoice = api.create_invoice("0.001", "Отказ при оплате")
    pay = PayPage(driver, base_url).open_invoice(invoice["id"])
    pay.configure_wallet(reject_payment=True)

    pay.connect_and_pay()
    assert pay.alert_text() == REJECTED
    assert pay.status() == AWAITING
    assert api.invoice(invoice["id"])["tx_hash"] is None


def test_tc15_underpayment_is_rejected(driver, base_url, api):
    """TC-15. Отправлено меньше, чем в счёте → сервер отклоняет транзакцию с причиной, счёт не оплачен."""
    invoice = api.create_invoice("0.002", "Недоплата")
    pay = PayPage(driver, base_url).open_invoice(invoice["id"])
    pay.configure_wallet(underpay=True)

    pay.connect_and_pay()
    alert = pay.alert_text()
    assert "Недостаточная сумма" in alert and "получено 0.001 ETH" in alert and "ожидалось 0.002 ETH" in alert
    assert pay.status() == AWAITING


def test_tc16_same_transaction_cannot_pay_two_invoices(driver, base_url, api):
    """TC-16. Защита от повторного использования: хэш оплаченного счёта не принимается для другого (409)."""
    first = api.create_invoice("0.001", "Первый счёт")
    pay = PayPage(driver, base_url).open_invoice(first["id"])
    pay.connect_and_pay()
    pay.wait_status(CONFIRMING)
    used_hash = pay.wallet()["lastHash"]

    second = api.create_invoice("0.001", "Второй счёт")
    pay = PayPage(driver, base_url).open_invoice(second["id"])
    pay.configure_wallet(replay_hash=used_hash)
    pay.connect_and_pay()
    assert "уже использована для другого счёта" in pay.alert_text()
    assert pay.status() == AWAITING
    assert api.submit_tx(second["id"], used_hash).status_code == 409


def test_tc17_reverted_transaction_fails_invoice_and_order(driver, base_url, api, snap):
    """TC-17. Сеть отклонила транзакцию (reverted) → «Ошибка», магазин получает invoice.failed."""
    shop = ShopPage(driver, base_url).open()
    shop.add("Эспрессо")
    pay = shop.checkout()
    pay.configure_wallet(revert=True)

    pay.connect_and_pay()
    pay.wait_status(FAILED)
    assert pay.state_title() == "Оплата не прошла"
    assert "reverted" in pay.state_text()
    snap("Сеть отклонила транзакцию: счёт «Ошибка» с причиной")

    order = pay.back_to_shop()
    order.wait_status("Ошибка оплаты")
    assert "invoice.failed" in order.webhook_text()
    snap("Магазин получил вебхук invoice.failed: заказ «Ошибка оплаты»")


def test_tc18_expired_invoice_cannot_be_paid(driver, base_url, api, snap):
    """TC-18. Счёт не оплачен вовремя → «Истёк», оплатить нельзя, магазин получает invoice.expired."""
    shop = ShopPage(driver, base_url).open()
    shop.add("Кофе в зёрнах")
    pay = shop.checkout()
    invoice_id = pay.invoice_id
    assert pay.status() == AWAITING

    api.time_travel(minutes=16)
    pay.wait_status(EXPIRED, timeout=15)
    assert pay.state_title() == "Срок действия счёта истёк"
    assert not pay.find_all(".pay-actions"), "кнопки оплаты остались у просроченного счёта"
    snap("Часы сервера сдвинуты на 16 минут: счёт «Истёк», оплатить нельзя")

    order = pay.back_to_shop()
    order.wait_status("Истёк")
    assert "invoice.expired" in order.webhook_text()
    snap("Магазин получил вебхук invoice.expired: заказ «Истёк»")
    assert api.invoice(invoice_id)["status"] == "expired"
