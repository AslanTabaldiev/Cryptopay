"""Демо-магазин «Кофейня» (/shop) и страница заказа (/shop/orders/{id})."""

from __future__ import annotations

from selenium.webdriver.common.by import By

from pages.base import BasePage, xpath_literal


class ShopPage(BasePage):
    path = "/shop"

    def wait_loaded(self) -> None:
        self.wait_visible(".product h3")

    def product_names(self) -> list[str]:
        return [e.text for e in self.find_all(".product h3")]

    def _card(self, name: str):
        return self.driver.find_element(
            By.XPATH, f"//div[contains(concat(' ', @class, ' '), ' product ')][.//h3[normalize-space()={xpath_literal(name)}]]")

    def add(self, name: str, qty: int = 1) -> "ShopPage":
        for _ in range(qty):
            card = self._card(name)
            buttons = card.find_elements(By.XPATH, ".//button[normalize-space()='В корзину']")
            (buttons[0] if buttons else card.find_element(By.CSS_SELECTOR, f"button[aria-label='Добавить {name}']")).click()
        return self

    def cart_lines(self) -> list[str]:
        return [e.text for e in self.find_all(".cart-lines li")]

    def cart_total(self) -> str:
        return self.find(".cart-total strong").text

    def checkout_enabled(self) -> bool:
        return self.button("Оплатить криптовалютой").is_enabled()

    def checkout(self):
        from pages.pay_page import PayPage

        self.click("Оплатить криптовалютой")
        self.wait_url_contains("/pay/")
        return PayPage(self.driver, self.base_url).ready()


ORDER_STATUS_PAID = "Оплачен"


class OrderPage(BasePage):
    def wait_loaded(self) -> None:
        self.wait_visible(".order-status")

    def ready(self) -> "OrderPage":
        self.wait_loaded()
        return self

    @property
    def order_id(self) -> str:
        return self.url.rstrip("/").split("/")[-1]

    def status(self) -> str:
        return self.find(".order-status").text

    def wait_status(self, label: str, timeout: float = 20) -> None:
        self.wait_text(".order-status", label, timeout)

    def webhook_text(self) -> str:
        return self.find(".webhook-box").text

    def total(self) -> str:
        return self.find(".cart-total strong").text
