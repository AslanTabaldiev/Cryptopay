"""Smoke-тесты: сайт, навигация, страницы ошибок и отчёт.

Ничего не создают, поэтому запускаются и против Render (E2E_BASE_URL).
"""

import httpx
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


def test_tc19_test_report_page(driver, base_url):
    """TC-19. Страница «Тесты» показывает результаты прогона, главный сценарий (видео и шаги) и список тест-кейсов."""
    if httpx.get(f"{base_url}/test-report/results.json", timeout=30).status_code != 200:
        pytest.skip("отчёт ещё не опубликован (нет /test-report/results.json)")
    page = BasePage(driver, base_url).open("/")
    driver.find_element(By.LINK_TEXT, "Тесты").click()
    page.wait_text("h1", "Отчёт о тестировании")

    assert len(page.find_all(".stat")) == 4
    page.wait_visible(".viewer-steps button")
    if page.exists(".viewer video"):
        assert page.find(".viewer video").get_attribute("src").endswith(".mp4")
        page.click("Скриншоты", exact=True)
    page.wait_visible(".viewer img")
    steps = page.find_all(".viewer-steps button")
    assert len(steps) >= 5
    steps[-1].click()
    page.wait_text(".viewer-shot figcaption", f"Шаг {len(steps)} из {len(steps)}")

    rows = page.find_all(".test-row summary")
    assert any("TC-08" in r.text for r in rows)
    rows[0].click()
    page.wait_visible(".test-row details[open] img")
