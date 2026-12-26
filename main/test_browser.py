"""Тесты реального интерфейса (Django + Playwright/Chromium)."""
import os
from pathlib import Path
from unittest import skipUnless
from concurrent.futures import ThreadPoolExecutor
from django.db import connections

from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.urls import reverse
from django.utils import timezone
from datetime import timedelta

from .models import Order
from .services import create_order
from .tests import create_test_data, order_parameters, TEST_LOGIN, TEST_PASSWORD

try:
    from playwright.sync_api import sync_playwright, expect
except ImportError:
    sync_playwright = None


@skipUnless(sync_playwright, 'Для браузерных тестов установите playwright и Chromium')
class InterfaceTests(StaticLiveServerTestCase):
    def setUp(self):
        self.cargo_type, self.dispatcher, _, _ = create_test_data()
        self.playwright = sync_playwright().start()
        self.addCleanup(self.playwright.stop)
        executable = os.getenv('LAB10_CHROMIUM')
        options = {'headless': True}
        if executable:
            options['executable_path'] = executable
        self.browser = self.playwright.chromium.launch(**options)
        self.addCleanup(self.browser.close)
        self.context = self.browser.new_context(viewport={'width': 1360, 'height': 850})
        self.addCleanup(self.context.close)
        # Внешний шрифт не нужен для проверки бизнес-функций.
        self.context.route('https://fonts.googleapis.com/**', lambda route: route.abort())
        self.page = self.context.new_page()
        self.page.set_default_timeout(10000)

    @staticmethod
    def db(function):
        """Выполняет синхронный ORM отдельно от цикла событий Playwright."""
        def run():
            try:
                return function()
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(run).result()

    def open(self, name, *args):
        self.page.goto(self.live_server_url + reverse(name, args=args), wait_until='domcontentloaded')

    def shot(self, name):
        directory = os.getenv('LAB10_SCREENSHOTS')
        if directory:
            Path(directory).mkdir(parents=True, exist_ok=True)
            self.page.screenshot(path=str(Path(directory) / (name + '.png')), animations='disabled')

    def select_custom(self, name, label):
        control = self.page.locator(f'.custom-select:has(input[name="{name}"])')
        control.locator('.custom-select-trigger').click()
        control.locator('.custom-select-option').filter(has_text=label).click()

    def test_order_form_in_browser(self):
        self.open('home')
        self.page.get_by_role('link', name='Оформить перевозку').click()
        expect(self.page.locator('.order-create-card')).to_be_visible()
        self.select_custom('client_type', 'Физическое лицо')
        self.select_custom('cargo_type', 'Обычный груз')
        dt = timezone.localtime(timezone.now() + timedelta(days=2))
        data = {
            'client_name': 'Тестовый клиент', 'phone': '123',
            'origin': 'Томск, ул. Ленина, 10', 'destination': 'Томск, ул. Кирова, 20',
            'transport_date': dt.strftime('%Y-%m-%d'), 'transport_time': '12:00',
            'weight': '100', 'volume': '2', 'distance': '50',
            'comment': 'Проверка интерфейса',
        }
        for name, value in data.items():
            self.page.locator(f'[name="{name}"]').fill(value)
        self.page.get_by_role('button', name='Оформить перевозку').click()
        expect(self.page.get_by_role('alert')).to_contain_text('Введите корректный номер телефона')
        self.assertFalse(self.db(lambda: Order.objects.exists()))
        self.shot('01_order_validation')
        self.page.locator('[name="phone"]').fill('89990000000')
        self.page.get_by_role('button', name='Оформить перевозку').click()
        expect(self.page.get_by_role('heading', name='Заказ успешно оформлен!')).to_be_visible()
        order = self.db(lambda: Order.objects.get())
        expect(self.page.locator('#created-order-number')).to_have_text(order.order_number)
        expect(self.page.locator('#created-access-code')).to_have_text(order.access_code)
        self.shot('02_order_created')

    def test_tracking_and_cancellation_in_browser(self):
        order = self.db(lambda: create_order(**order_parameters(self.cargo_type)))
        self.open('home')
        self.page.get_by_role('link', name='Отследить заказ').click()
        expect(self.page.locator('#track-order-modal')).to_be_visible()
        self.page.locator('[name="order_number"]').fill(order.order_number)
        self.page.locator('[name="access_code"]').fill('0000')
        self.page.get_by_role('button', name='Отследить заказ').click()
        expect(self.page.get_by_role('alert')).to_contain_text('Неверный номер заказа или код доступа')
        self.shot('03_track_error')
        self.page.locator('[name="access_code"]').fill(order.access_code)
        self.page.get_by_role('button', name='Отследить заказ').click()
        expect(self.page.get_by_text(f'Заказ №{order.order_number}', exact=True)).to_be_visible()
        expect(self.page.locator('.status-badge')).to_have_text('Принят')
        self.page.get_by_role('link', name='Отменить заказ').click()
        self.page.get_by_role('button', name='Да', exact=True).click()
        expect(self.page.locator('.status-badge')).to_have_text('Отменен')
        expect(self.page.get_by_text('Заказ успешно отменён.')).to_be_visible()
        self.db(order.refresh_from_db)
        self.assertEqual(self.db(lambda: order.status.status_name), 'Отменен')
        self.shot('04_order_cancelled')

    def test_dispatcher_login_in_browser(self):
        order = self.db(lambda: create_order(**order_parameters(self.cargo_type)))
        self.open('dispatcher_login')
        self.page.get_by_label('Логин').fill(TEST_LOGIN)
        self.page.get_by_label('Пароль').fill('wrong-password')
        self.page.get_by_role('button', name='Войти').click()
        expect(self.page.get_by_role('alert')).to_have_text('Неверный логин или пароль')
        self.shot('05_dispatcher_login_error')
        self.page.get_by_label('Пароль').fill(TEST_PASSWORD)
        self.page.get_by_role('button', name='Войти').click()
        expect(self.page).to_have_url(self.live_server_url + reverse('orders_list'))
        expect(self.page.get_by_text(f'Заказ №{order.order_number}', exact=True)).to_be_visible()
        self.shot('06_dispatcher_orders')
        self.page.get_by_role('button', name='Выйти').click()
        expect(self.page).to_have_url(self.live_server_url + reverse('dispatcher_login'))

    def test_admin_login_and_public_home_in_browser(self):
        from django.contrib.auth import get_user_model
        username = 'lab10_admin'
        self.db(lambda: get_user_model().objects.create_superuser(
            username=username, password=TEST_PASSWORD,
        ))
        self.open('home')
        expect(self.page.get_by_role('link', name='Оформить перевозку')).to_be_visible()
        expect(self.page.get_by_role('link', name='Отследить заказ')).to_be_visible()
        expect(self.page.locator('a[href^="/accounts/"]')).to_have_count(0)
        self.shot('07_public_home')
        self.open('admin:index')
        expect(self.page.locator('#id_username')).to_be_visible()
        self.page.locator('#id_username').fill(username)
        self.page.locator('#id_password').fill('wrong-password')
        self.page.locator('input[type="submit"]').click()
        expect(self.page.locator('.errornote')).to_be_visible()
        self.shot('08_admin_login_error')
        self.page.locator('#id_password').fill(TEST_PASSWORD)
        self.page.locator('input[type="submit"]').click()
        expect(self.page).to_have_url(self.live_server_url + reverse('admin:index'))
        expect(self.page.locator('#user-tools')).to_contain_text(username)
        self.shot('09_admin_dashboard')
        self.page.locator('#logout-form button').click()
        expect(self.page.locator('#user-tools')).to_have_count(0)
        self.open('admin:index')
        expect(self.page.locator('#id_username')).to_be_visible()
