"""Кабинет магазина (/dashboard): создание счетов и переключатель API-ключа."""

from __future__ import annotations

from selenium.webdriver.common.by import By

from pages.base import BasePage


class DashboardPage(BasePage):
    path = "/dashboard"

    def wait_loaded(self) -> None:
        self.wait_visible(".access-card")

    def form_visible(self) -> bool:
        return bool(self.driver.find_elements(By.XPATH, "//h2[normalize-space()='Новый счёт']"))

    def _field(self, label: str):
        return self.driver.find_element(By.XPATH, f"//label[.//span[starts-with(normalize-space(), '{label}')]]//input")

    def fill(self, label: str, value: str) -> None:
        self.type_into(self._field(label), value)

    def create_invoice(self, amount: str, description: str, order_id: str = "", ttl: str = "15") -> None:
        self.fill("Сумма", amount)
        self.fill("Описание", description)
        self.fill("Номер заказа", order_id)
        self.fill("Срок действия", ttl)
        self.click("Создать счёт", exact=True)

    def created_card_text(self) -> str:
        return self.wait_visible(".created-card").text

    def go_to_payment(self):
        from pages.pay_page import PayPage

        self.wait_visible(".created-card a.btn-primary").click()
        self.wait_url_contains("/pay/")
        return PayPage(self.driver, self.base_url).ready()

    def invoice_rows(self) -> list[str]:
        return [e.text for e in self.find_all(".invoice-row")]

    def wait_invoice_row(self, text: str, timeout: float = 15) -> str:
        self.wait(timeout).until(lambda _: any(text in r for r in self.invoice_rows()))
        return next(r for r in self.invoice_rows() if text in r)

    def api_key_required(self) -> bool:
        return self.find("button[role='switch']").get_attribute("aria-checked") == "true"

    def toggle_api_key(self) -> None:
        before = self.api_key_required()
        self.find("button[role='switch']").click()
        self.wait().until(lambda _: self.api_key_required() != before)

    def shown_api_key(self) -> str:
        return self.find(".key-line code").text

    def apply_key(self, key: str) -> None:
        self.type_into(self.find(".key-form input"), key)
        self.click("Применить", exact=True)
