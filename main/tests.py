from datetime import timedelta
from decimal import Decimal
from unittest import TestCase as UnitTestCase

from django.contrib.auth.hashers import make_password
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .forms import OrderCreateForm
from .models import (
    CargoType, Dispatcher, Driver, LicenseCategory, Order, OrderStatus,
    TransportPlan, Vehicle,
)
from .services import (
    authenticate_dispatcher, cancel_order, change_order_status, create_order,
    create_transport_plan, find_suitable_resources, get_order_by_credentials,
    open_dispatcher_order, positive_decimal, prepare_transport_plan,
)


STATUSES = ('Принят', 'В обработке', 'Запланирован', 'Перевозится',
            'Завершен', 'Отклонен', 'Отменен')
TEST_LOGIN = 'lab10_dispatcher'
TEST_PASSWORD = 'Test-only-Lab10-42!'


def create_test_data():
    """Тестовые справочники. В рабочую базу данные не записываются."""
    for name in STATUSES:
        OrderStatus.objects.create(status_name=name)
    cargo_type = CargoType.objects.create(
        type_name='Обычный груз', tariff_coefficient=Decimal('1.20')
    )
    dispatcher = Dispatcher.objects.create(
        login=TEST_LOGIN, password_hash=make_password(TEST_PASSWORD)
    )
    category = LicenseCategory.objects.create(category_name='C')
    driver = Driver.objects.create(full_name='Тестовый водитель', phone='89990000001')
    driver.license_categories.add(category)
    vehicle = Vehicle.objects.create(
        model='Тестовый грузовик', registration_number='Т001ЕСТ',
        load_capacity=Decimal('1000'), volume_capacity=Decimal('20'),
        required_category=category,
    )
    return cargo_type, dispatcher, driver, vehicle


def order_parameters(cargo_type, **changes):
    params = {
        'client_type': 'individual', 'client_name': 'Тестовый клиент',
        'phone': '89990000000', 'origin': 'Томск, ул. Ленина, 10',
        'destination': 'Томск, ул. Кирова, 20',
        'transport_date': timezone.now() + timedelta(days=2),
        'cargo_type_id': cargo_type.pk, 'weight': '100', 'volume': '2',
        'distance': '50', 'comment': 'Тестовая перевозка',
    }
    params.update(changes)
    return params


class DecimalValidationTests(UnitTestCase):
    def test_positive_value(self):
        self.assertEqual(positive_decimal('12.50', 'Масса'), Decimal('12.50'))

    def test_invalid_values(self):
        for value in ('0', '-1', 'abc', 'NaN', 'Infinity', None):
            with self.subTest(value=value):
                with self.assertRaises(ValidationError):
                    positive_decimal(value, 'Масса')


class OrderServiceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cargo_type, cls.dispatcher, cls.driver, cls.vehicle = create_test_data()

    def make_order(self, **changes):
        return create_order(**order_parameters(self.cargo_type, **changes))

    def test_create_order_and_related_records(self):
        order = self.make_order()
        self.assertTrue(order.order_number)
        self.assertRegex(order.access_code, r'^[A-Z]{4}$')
        self.assertEqual(order.status.status_name, 'Принят')
        self.assertEqual(order.deadline, order.transport_date + timedelta(hours=7))
        self.assertEqual(order.addresses.count(), 2)
        self.assertEqual(order.cargo.weight, Decimal('100'))
        self.assertEqual(order.cargo.cargo_type, self.cargo_type)
        self.assertEqual(order.status_history.get().status.status_name, 'Принят')

    def test_reject_past_date(self):
        with self.assertRaises(ValidationError):
            self.make_order(transport_date=timezone.now() - timedelta(days=1))
        self.assertFalse(Order.objects.exists())

    def test_reject_nonpositive_weight(self):
        with self.assertRaises(ValidationError):
            self.make_order(weight='-1')
        self.assertFalse(Order.objects.exists())

    def test_order_tracking_credentials(self):
        order = self.make_order()
        self.assertEqual(get_order_by_credentials(order.order_number, order.access_code.lower()), order)
        with self.assertRaises(ValidationError):
            get_order_by_credentials(order.order_number, 'НЕВЕРНО')

    def test_cancel_order_and_history(self):
        order = self.make_order()
        cancel_order(order.order_number, order.access_code)
        order.refresh_from_db()
        self.assertEqual(order.status.status_name, 'Отменен')
        self.assertTrue(order.status_history.filter(status__status_name='Отменен').exists())
        with self.assertRaises(ValidationError):
            cancel_order(order.order_number, order.access_code)

    def test_price_calculation(self):
        order = self.make_order()
        calculated = open_dispatcher_order(order.pk)
        self.assertEqual(calculated.price, Decimal('6000.00'))
        order.refresh_from_db()
        self.assertEqual(order.price, Decimal('6000.00'))

    def test_dispatcher_password(self):
        self.assertEqual(authenticate_dispatcher(TEST_LOGIN, TEST_PASSWORD), self.dispatcher)
        with self.assertRaises(ValidationError):
            authenticate_dispatcher(TEST_LOGIN, 'wrong-password')

    def test_status_transition_and_history(self):
        order = self.make_order()
        with self.assertRaises(ValidationError):
            change_order_status(order.pk, 'Завершен', self.dispatcher)
        change_order_status(order.pk, 'В обработке', self.dispatcher)
        order.refresh_from_db()
        self.assertEqual(order.status.status_name, 'В обработке')
        self.assertEqual(order.dispatcher, self.dispatcher)
        self.assertEqual(order.status_history.get(status__status_name='В обработке').dispatcher,
                         self.dispatcher)

    def test_plan_and_busy_resources(self):
        first = self.make_order()
        second = self.make_order(transport_date=first.transport_date)
        for order in (first, second):
            change_order_status(order.pk, 'В обработке', self.dispatcher)
        self.assertIn((self.driver, self.vehicle), find_suitable_resources(first.pk))
        plan = create_transport_plan(first.pk, self.driver.pk, self.vehicle.pk, self.dispatcher)
        first.refresh_from_db()
        self.assertEqual(first.status.status_name, 'Запланирован')
        self.assertEqual(plan.planned_end, first.deadline)
        self.assertEqual(find_suitable_resources(second.pk), [])
        with self.assertRaises(ValidationError):
            create_transport_plan(second.pk, self.driver.pk, self.vehicle.pk, self.dispatcher)
        self.assertEqual(TransportPlan.objects.count(), 1)

    def test_no_suitable_resources_rejection(self):
        order = self.make_order(weight='5000')
        change_order_status(order.pk, 'В обработке', self.dispatcher)
        self.assertEqual(prepare_transport_plan(order.pk, self.dispatcher), [])
        order.refresh_from_db()
        self.assertEqual(order.status.status_name, 'Отклонен')
        self.assertFalse(TransportPlan.objects.filter(order=order).exists())
        self.assertIsNone(order.status_history.get(status__status_name='Отклонен').dispatcher)


class WebViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cargo_type, cls.dispatcher, _, _ = create_test_data()

    def form_data(self, **changes):
        data = order_parameters(self.cargo_type)
        date = timezone.localtime(data.pop('transport_date'))
        data['transport_date'] = date.strftime('%Y-%m-%d')
        data['transport_time'] = date.strftime('%H:%M')
        data['cargo_type'] = data.pop('cargo_type_id')
        data.update(changes)
        return data

    def test_home_and_order_form(self):
        for name, template in [('home', 'home.html'), ('order_create_page', 'order_create.html')]:
            with self.subTest(name=name):
                response = self.client.get(reverse(name))
                self.assertEqual(response.status_code, 200)
                self.assertTemplateUsed(response, template)

    def test_invalid_phone_and_weight(self):
        form = OrderCreateForm(self.form_data(phone='123', weight='-1'))
        self.assertFalse(form.is_valid())
        self.assertIn('phone', form.errors)
        self.assertIn('weight', form.errors)
        response = self.client.post(reverse('order_create_page'), self.form_data(phone='123'))
        self.assertContains(response, 'Введите корректный номер телефона')
        self.assertFalse(Order.objects.exists())

    def test_create_order_view(self):
        response = self.client.post(reverse('order_create_page'), self.form_data(), follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Заказ успешно оформлен!')
        order = Order.objects.get()
        self.assertContains(response, order.order_number)
        self.assertContains(response, order.access_code)

    def test_track_order_and_access_control(self):
        order = create_order(**order_parameters(self.cargo_type))
        detail_url = reverse('client_order_detail', args=[order.pk])
        self.assertRedirects(self.client.get(detail_url), reverse('home'))
        response = self.client.post(reverse('track_order'), {
            'order_number': order.order_number, 'access_code': 'НЕВЕРНО',
        })
        self.assertEqual(response.status_code, 400)
        response = self.client.post(reverse('track_order'), {
            'order_number': order.order_number, 'access_code': order.access_code,
        }, follow=True)
        self.assertTemplateUsed(response, 'client_order_detail.html')
        self.assertContains(response, order.order_number)
        self.assertContains(response, 'Принят')
        self.assertRedirects(self.client.post(reverse('client_cancel_order', args=[order.pk])), detail_url)
        order.refresh_from_db()
        self.assertEqual(order.status.status_name, 'Отменен')

    def test_dispatcher_login_logout_and_protection(self):
        self.assertEqual(self.client.get(reverse('orders_list')).status_code, 401)
        response = self.client.post(reverse('dispatcher_login'), {
            'login': TEST_LOGIN, 'password': 'wrong-password',
        })
        self.assertEqual(response.status_code, 401)
        response = self.client.post(reverse('dispatcher_login'), {
            'login': TEST_LOGIN, 'password': TEST_PASSWORD,
        })
        self.assertTrue(response.json()['success'])
        self.assertEqual(self.client.session['dispatcher_id'], self.dispatcher.pk)
        self.assertTemplateUsed(self.client.get(reverse('orders_list')), 'orders_list.html')
        self.assertTrue(self.client.post(reverse('dispatcher_logout')).json()['success'])
        self.assertEqual(self.client.get(reverse('orders_list')).status_code, 401)


class AdminAccessTests(TestCase):
    """Проверка служебного входа и отсутствия публичных учётных записей."""

    def test_public_account_routes_are_unavailable(self):
        from django.contrib.auth import get_user_model
        User = get_user_model()
        before = User.objects.count()
        response = self.client.get(reverse('home'))
        self.assertNotContains(response, '/accounts/signup/')
        self.assertNotContains(response, '/accounts/login/')
        for url in ('/accounts/signup/', '/accounts/login/', '/accounts/logout/'):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 404)
                self.assertEqual(self.client.post(url, {
                    'username': 'client_test', 'password': TEST_PASSWORD,
                    'password1': TEST_PASSWORD, 'password2': TEST_PASSWORD,
                }).status_code, 404)
        self.assertEqual(User.objects.count(), before)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_admin_login_logout(self):
        from django.contrib.auth import get_user_model
        User = get_user_model()
        admin = User.objects.create_superuser(username='lab10_admin', password=TEST_PASSWORD)
        login_url = reverse('admin:login')
        index_url = reverse('admin:index')
        self.assertRedirects(self.client.get(index_url), login_url + '?next=' + index_url)
        response = self.client.post(login_url, {
            'username': admin.username, 'password': 'wrong-password', 'next': index_url,
        })
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertRedirects(self.client.post(login_url, {
            'username': admin.username, 'password': TEST_PASSWORD, 'next': index_url,
        }), index_url)
        self.assertEqual(int(self.client.session['_auth_user_id']), admin.pk)
        self.assertEqual(self.client.get(index_url).status_code, 200)
        self.assertEqual(self.client.post(reverse('admin:logout')).status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertRedirects(self.client.get(index_url), login_url + '?next=' + index_url)

    def test_non_staff_cannot_enter_admin(self):
        from django.contrib.auth import get_user_model
        user = get_user_model().objects.create_user(username='non_staff_test', password=TEST_PASSWORD)
        response = self.client.post(reverse('admin:login'), {
            'username': user.username, 'password': TEST_PASSWORD,
            'next': reverse('admin:index'),
        })
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)
