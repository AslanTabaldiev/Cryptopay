"""Базовый Page Object: навигация, ожидания, кнопки, фейковый кошелёк."""

from __future__ import annotations

from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

DEFAULT_TIMEOUT = 15


def xpath_literal(text: str) -> str:
    """Строка для XPath с учётом кавычек."""
    if '"' not in text:
        return f'"{text}"'
    return "concat(" + ", '\"', ".join(f'"{part}"' for part in text.split('"')) + ")"


class BasePage:
    path = "/"

    def __init__(self, driver: WebDriver, base_url: str):
        self.driver = driver
        self.base_url = base_url.rstrip("/")

    def open(self, path: str | None = None):
        self.driver.get(self.base_url + (path or self.path))
        self.wait_loaded()
        return self

    def wait_loaded(self) -> None:
        self.wait_visible("main")

    @property
    def url(self) -> str:
        return self.driver.current_url

    def wait_url_contains(self, part: str, timeout: float = DEFAULT_TIMEOUT) -> str:
        WebDriverWait(self.driver, timeout).until(EC.url_contains(part))
        return self.url

    def wait(self, timeout: float = DEFAULT_TIMEOUT) -> WebDriverWait:
        return WebDriverWait(self.driver, timeout, poll_frequency=0.2)

    def find(self, css: str) -> WebElement:
        return self.driver.find_element(By.CSS_SELECTOR, css)

    def find_all(self, css: str) -> list[WebElement]:
        return self.driver.find_elements(By.CSS_SELECTOR, css)

    def exists(self, css: str) -> bool:
        return bool(self.find_all(css))

    def wait_visible(self, css: str, timeout: float = DEFAULT_TIMEOUT) -> WebElement:
        return self.wait(timeout).until(EC.visibility_of_element_located((By.CSS_SELECTOR, css)))

    def wait_text(self, css: str, text: str, timeout: float = DEFAULT_TIMEOUT) -> WebElement:
        try:
            self.wait(timeout).until(EC.text_to_be_present_in_element((By.CSS_SELECTOR, css), text))
        except TimeoutException:
            actual = [e.text for e in self.find_all(css)]
            raise AssertionError(f"Ожидали «{text}» в {css}, а на странице: {actual}") from None
        return self.find(css)

    def button(self, text: str, *, exact: bool = False) -> WebElement:
        literal = xpath_literal(text)
        cond = f"normalize-space()={literal}" if exact else f"contains(normalize-space(), {literal})"
        locator = (By.XPATH, f"//button[{cond}] | //a[contains(@class,'btn')][{cond}]")
        return self.wait().until(EC.visibility_of_element_located(locator))

    def click(self, text: str, *, exact: bool = False) -> None:
        element = self.button(text, exact=exact)
        self.wait().until(lambda _: element.is_enabled())
        # кнопка может оказаться под закреплённой шапкой сайта
        self.driver.execute_script("arguments[0].scrollIntoView({block: 'center'})", element)
        element.click()

    def type_into(self, element: WebElement, value: str) -> None:
        # element.clear() не вызывает onChange в React
        element.send_keys(Keys.END)
        element.send_keys(Keys.BACKSPACE * len(element.get_attribute("value") or ""))
        if value:
            element.send_keys(value)

    def alert_text(self, timeout: float = DEFAULT_TIMEOUT) -> str:
        return self.wait_visible(".alert", timeout).text

    def configure_wallet(self, **options) -> None:
        mapping = {"reject_connect": "rejectConnect", "reject_payment": "rejectPayment",
                   "replay_hash": "replayHash", "chain_id": "chainId", "delay_ms": "delayMs"}
        js_options = {mapping.get(k, k): v for k, v in options.items()}
        self.driver.execute_script("Object.assign(window.__fakeWallet, arguments[0])", js_options)

    def wallet(self) -> dict:
        return self.driver.execute_script(
            "const w = window.__fakeWallet; return w && {chainId: w.chainId, calls: w.calls, lastHash: w.lastHash};")
