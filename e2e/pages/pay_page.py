"""Страница оплаты счёта (/pay/{id}) — главный экран покупателя."""

from __future__ import annotations

from pages.base import BasePage

AWAITING = "Ожидает оплаты"
CONFIRMING = "Подтверждается"
PAID = "Оплачен"
EXPIRED = "Истёк"
FAILED = "Ошибка"


class PayPage(BasePage):
    def wait_loaded(self) -> None:
        self.wait().until(lambda _: self.exists(".pay-card .pill") or self.exists(".pay-card h1"))

    def open_invoice(self, invoice_id: str, return_to: str | None = None) -> "PayPage":
        return self.open(f"/pay/{invoice_id}" + (f"?return={return_to}" if return_to else ""))

    def ready(self) -> "PayPage":
        self.wait_loaded()
        return self

    @property
    def invoice_id(self) -> str:
        return self.url.split("/pay/")[1].split("?")[0]

    def status(self) -> str:
        return self.find(".pay-card .pill").text

    def wait_status(self, label: str, timeout: float = 30) -> None:
        self.wait_text(".pay-card .pill", label, timeout)

    def amount(self) -> str:
        return self.find(".pay-amount").text.replace("\n", " ")

    def description(self) -> str:
        return self.find(".pay-desc").text

    def state_title(self) -> str:
        return self.find(".state-box strong").text

    def state_text(self) -> str:
        return self.find(".state-box").text

    def unavailable_message(self) -> str:
        return self.find(".pay-card").text

    def has_install_metamask(self) -> bool:
        return bool(self.driver.find_elements("xpath", "//a[normalize-space()='Установить MetaMask']"))

    def timeline(self, min_events: int = 1, timeout: float = 15) -> list[str]:
        self.wait(timeout).until(lambda _: len(self.find_all(".timeline li p")) >= min_events)
        return [e.text for e in self.find_all(".timeline li p")]

    def wait_timeline_contains(self, text: str, timeout: float = 20) -> list[str]:
        self.wait(timeout).until(lambda _: any(text in e.text for e in self.find_all(".timeline li p")))
        return self.timeline()

    def connect_wallet(self) -> "PayPage":
        self.click("Подключить MetaMask")
        return self

    def wait_connected(self) -> None:
        self.button("Оплатить")

    def pay(self) -> "PayPage":
        self.click("Оплатить")
        return self

    def connect_and_pay(self) -> "PayPage":
        self.connect_wallet()
        self.wait_connected()
        return self.pay()

    def back_to_shop(self):
        from pages.shop_page import OrderPage

        self.click("Вернуться в магазин")
        self.wait_url_contains("/shop/orders/")
        return OrderPage(self.driver, self.base_url).ready()
