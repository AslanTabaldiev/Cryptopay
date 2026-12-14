"""Smoke-тесты: ничего не создают, поэтому запускаются и против Render (E2E_BASE_URL)."""

import pytest
from selenium.webdriver.common.by import By

from pages.base import BasePage
from pages.pay_page import PayPage
from pages.shop_page import ShopPage

pytestmark = pytest.mark.smoke


def test_tc01_home_page_and_navigation(driver, base_url):
    """TC-01. Главная открывается, из меню можно перейти в Кофейню и Кабинет."""
    home = BasePage(driver, base_url).open("/")
    assert "CryptoPay" in home.find(".brand").text
    assert home.button("Попробовать оплату").is_displayed()

    driver.find_element(By.LINK_TEXT, "Кофейня").click()
    ShopPage(driver, base_url).wait_loaded()
    assert home.url.endswith("/shop")

    driver.find_element(By.LINK_TEXT, "Кабинет").click()
    home.wait_url_contains("/dashboard")
    home.wait_text("h1", "Кабинет магазина")


def test_tc02_shop_cart_calculates_total(driver, base_url):
    """TC-02. Каталог Кофейни загружен; корзина пересчитывает сумму; пустую корзину оплатить нельзя."""
    shop = ShopPage(driver, base_url).open()
    assert shop.product_names() == ["Эспрессо", "Латте", "Круассан", "Кофе в зёрнах"]
    assert not shop.checkout_enabled(), "кнопка оплаты активна при пустой корзине"

    shop.add("Латте", 2).add("Круассан")
    assert shop.cart_lines() == ["Латте × 2\n0.001", "Круассан × 1\n0.0004"]
    assert shop.cart_total() == "0.0014 ETH"
    assert shop.checkout_enabled()


def test_tc03_unknown_invoice_shows_friendly_error(driver, base_url):
    """TC-03. Ссылка на несуществующий счёт → «Счёт недоступен», а не белый экран."""
    page = PayPage(driver, base_url).open_invoice("does-not-exist")
    text = page.unavailable_message()
    assert "Счёт недоступен" in text
    assert "не найден" in text


def test_tc04_unknown_route_shows_404_page(driver, base_url):
    """TC-04. Неизвестный адрес → страница «Страница не найдена» с кнопкой на главную."""
    page = BasePage(driver, base_url).open("/no-such-page")
    page.wait_text("h1", "Страница не найдена")
    page.click("На главную")
    page.wait().until(lambda d: d.current_url.rstrip("/") == base_url)
