from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django.core.exceptions import ValidationError
from django.db import transaction, connection
from django.utils import timezone

from .models import (
    Order,
    OrderStatus,
    OrderStatusHistory,
    Address,
    Cargo,
    CargoType,
    Dispatcher,
    TransportPlan,
    Driver,
    Vehicle,
)

from django.contrib.auth.hashers import check_password

def positive_decimal(value, field_name):
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError(
            f'Некорректное значение поля: {field_name}'
        )

    if not number.is_finite() or number <= 0:
        raise ValidationError(
            f'Поле {field_name} должно быть больше нуля'
        )

    return number

@transaction.atomic
def create_order(
    client_type,
    client_name,
    phone,
    origin,
    destination,
    transport_date,
    cargo_type_id,
    weight,
    volume,
    distance,
    comment=''
):
    # Проверка типа клиента
    if client_type not in dict(Order.CLIENT_TYPES):
        raise ValidationError(
            'Некорректный тип клиента'
        )

    # Проверка обязательных текстовых данных
    client_name = client_name.strip()
    phone = phone.strip()
    origin = origin.strip()
    destination = destination.strip()

    if not all([client_name, phone, origin, destination]):
        raise ValidationError(
            'Необходимо заполнить все обязательные поля'
        )

    # Проверка даты и времени перевозки
    if not isinstance(transport_date, datetime):
        raise ValidationError(
            'Некорректная дата перевозки'
        )

    if timezone.is_naive(transport_date):
        transport_date = timezone.make_aware(
            transport_date,
            timezone.get_default_timezone()
        )

    if transport_date <= timezone.now():
        raise ValidationError(
            'Дата перевозки должна быть в будущем'
        )

    # Проверка числовых значений
    weight = positive_decimal(weight, 'Масса')
    volume = positive_decimal(volume, 'Объем')
    distance = positive_decimal(distance, 'Расстояние')

    # Получение типа груза
    try:
        cargo_type = CargoType.objects.get(
            pk=cargo_type_id
        )
    except CargoType.DoesNotExist:
        raise ValidationError(
            'Указанный тип груза не существует'
        )

    # Начальный статус заказа
    status = OrderStatus.objects.get(
        status_name='Принят'
    )

    # Создание заказа
    order = Order(
        client_type=client_type,
        client_name=client_name,
        phone=phone,
        transport_date=transport_date,
        distance=distance,
        comment=comment,
        status=status
    )

    order.save()

    # Сохранение адреса отправления
    Address.objects.create(
        order=order,
        address_type='origin',
        address_text=origin
    )

    # Сохранение адреса назначения
    Address.objects.create(
        order=order,
        address_type='destination',
        address_text=destination
    )

    # Сохранение сведений о грузе
    Cargo.objects.create(
        order=order,
        cargo_type=cargo_type,
        weight=weight,
        volume=volume
    )

    # Получаем номер и код доступа,
    # сформированные триггером PostgreSQL
    order.refresh_from_db()

    # Фиксируем первоначальный статус в истории
    OrderStatusHistory.objects.create(
        order=order,
        status=status
    )

    return order

def get_order_by_credentials(order_number, access_code):
    # Проверяем типы входных данных
    if not isinstance(order_number, str) or not isinstance(access_code, str):
        raise ValidationError(
            'Неверный номер заказа или код доступа'
        )

    # Убираем лишние пробелы
    order_number = order_number.strip()
    access_code = access_code.strip().upper()

    # Проверяем заполнение полей
    if not order_number or not access_code:
        raise ValidationError(
            'Необходимо указать номер заказа и код доступа'
        )

    # Ищем заказ по двум значениям одновременно
    order = (
        Order.objects
        .select_related('status')
        .prefetch_related('addresses')
        .filter(
            order_number=order_number,
            access_code=access_code
        )
        .first()
    )

    # Если совпадений нет - возвращаем ошибку
    if order is None:
        raise ValidationError(
            'Неверный номер заказа или код доступа'
        )

    return order

@transaction.atomic
def cancel_order(order_number, access_code):
    # Проверяем номер заказа и код доступа
    order = get_order_by_credentials(
        order_number,
        access_code
    )

    # Блокируем запись на время изменения статуса
    order = Order.objects.select_for_update().get(
        pk=order.pk
    )

    # Статусы, при которых отмена разрешена
    allowed_statuses = [
        'Принят',
        'В обработке',
        'Запланирован'
    ]

    # Провреяем возможность отмены
    if order.status.status_name not in allowed_statuses:
        raise ValidationError(
            'Отмена заказа недоступна при текущем статусе'
        )

    # Получаем статус "Отменен"
    cancelled_status = OrderStatus.objects.get(
        status_name='Отменен'
    )

    # Изменяем статус заказа
    order.status = cancelled_status
    order.save(update_fields=['status'])

    return order

def authenticate_dispatcher(login, password):
    # Проверяем входные данные
    if not isinstance(login, str) or not isinstance(password, str):
        raise ValidationError('Неверный логин или пароль')

    login = login.strip()

    if not login or not password:
        raise ValidationError('Неверный логин или пароль')

    # Ищем диспетчера по логину
    dispatcher = Dispatcher.objects.filter(
        login=login
    ).first()

    # Проверяем пароль по сохраненному хешу
    if dispatcher is None or not check_password(
        password,
        dispatcher.password_hash
    ):
        raise ValidationError('Неверный логин или пароль')

    return dispatcher

@transaction.atomic
def open_dispatcher_order(order_id):
    # Получаем заказ и блокируем его на время обработки
    try:
        order = (
            Order.objects
            .select_for_update()
            .get(pk=order_id)
        )
    except Order.DoesNotExist:
        raise ValidationError('Заказ не найден')

    # Рассчитываем стоимость, только елси она еще не определена
    if order.price is None:

        # Получаем сведения о грузе
        try:
            cargo = order.cargo
        except Cargo.DoesNotExist:
            raise ValidationError(
                'Для заказа не указаны сведения о грузе'
            )

        # Фиксированный базовый тариф: 100 рублей за километр
        base_tariff = Decimal('100.00')

        # Коэффициент зависит от типа груза
        coefficient = cargo.cargo_type.tariff_coefficient

        if coefficient <= 0:
            raise ValidationError(
                'Некорректный тарифный коэффициент'
            )

        # Рассчитываем стоимость перевозки
        price = (
            order.distance * base_tariff * coefficient
        ).quantize(
            Decimal('0.01'),
            rounding=ROUND_HALF_UP
        )

        # Сохраняем рассчитанную стоимость в PostgreSQL
        Order.objects.filter(pk=order.pk).update(
            price=price
        )

        order.price = price

    return order

# Разрешенные ручные переходы статусов
DISPATCHER_STATUS_TRANSITIONS = {
    'Принят': ['В обработке'],
    'Запланирован': ['Перевозится'],
    'Перевозится': ['Завершен'],
}

@transaction.atomic
def change_order_status(order_id, new_status_name, dispatcher):
    # Проверяем диспетчера
    if (
        not isinstance(dispatcher, Dispatcher)
        or dispatcher.pk is None
        or not Dispatcher.objects.filter(pk=dispatcher.pk).exists()
    ):
        raise ValidationError('Диспетчер не найден')

    # Получаем заказ с блокировкой
    try:
        order = Order.objects.select_for_update().get(
            pk=order_id
        )
    except Order.DoesNotExist:
        raise ValidationError('Заказ не найден')

    current_status = order.status.status_name

    # Проверяем разрешенный переход
    allowed = DISPATCHER_STATUS_TRANSITIONS.get(
        current_status, []
    )

    if new_status_name not in allowed:
        raise ValidationError(
            f'Нельзя изменить статус с '
            f'«{current_status}» на «{new_status_name}»'
        )

    # Начать перевозку можно только при наличии плана
    if new_status_name == 'Перевозится':
        if not TransportPlan.objects.filter(
            order_id=order.pk
        ).exists():
            raise ValidationError(
                'Невозможно начать перевозку без плана'
            )

    # Получаем новый статус
    try:
        new_status = OrderStatus.objects.get(
            status_name=new_status_name
        )
    except OrderStatus.DoesNotExist:
        raise ValidationError('Указанный статус не найден')

    # Передаем идентификатор диспетчера триггеру
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT set_config(" \
            "'app.status_change_dispatcher_id', %s, true)",
            [str(dispatcher.pk)]
        )

    # Изменяем статус заказа
    order.status = new_status
    update_fields = ['status']

    # Закрепляем диспетчера при начале обработки
    if new_status_name == 'В обработке':
        order.dispatcher = dispatcher
        update_fields.append('dispatcher')

    order.save(update_fields=update_fields)

    return order

def find_suitable_resources(order_id):
    # Получаем заказ
    try:
        order = Order.objects.select_related('status').get(
            pk=order_id
        )
    except Order.DoesNotExist:
        raise ValidationError('Заказ не найден')

    # Планирование доступно только для заказов в обработке
    if order.status.status_name != 'В обработке':
        raise ValidationError(
            'Заказ должен находиться в статусе «В обработке»'
        )

    # Получаем характеристики груза
    try:
        cargo = order.cargo
    except Cargo.DoesNotExist:
        raise ValidationError(
            'Для заказа не указаны сведения о грузе'
        )

    # Находим планы, пересекающиеся по времени
    busy_plans = TransportPlan.objects.filter(
        planned_start__lt=order.deadline,
        planned_end__gt=order.transport_date,
        order__status__status_name__in=[
            'Запланирован',
            'Перевозится'
        ]
    )

    # Получаем идентификаторы занятых ресурсов
    busy_drivers = set(
        busy_plans.values_list('driver_id', flat=True)
    )

    busy_vehicles = set(
        busy_plans.values_list('vehicle_id', flat=True)
    )

    # Подбираем автомобили по массе и объему груза
    vehicles = Vehicle.objects.filter(
        load_capacity__gte=cargo.weight,
        volume_capacity__gte=cargo.volume
    ).select_related('required_category')

    suitable_pairs = []

    for vehicle in vehicles:

        # Пропускаем занятые автомобили
        if vehicle.pk in busy_vehicles:
            continue

        # Ищем водителей с подходящей категорией прав
        drivers = Driver.objects.filter(
            license_categories=vehicle.required_category
        ).distinct()

        for driver in drivers:

            # Пропускаем занятых водителей
            if driver.pk in busy_drivers:
                continue

            suitable_pairs.append((driver, vehicle))

    return suitable_pairs

@transaction.atomic
def create_transport_plan(order_id, driver_id, vehicle_id, dispatcher):

    # Проверяем диспетчера
    if (
        not isinstance(dispatcher, Dispatcher)
        or dispatcher.pk is None
        or not Dispatcher.objects.filter(pk=dispatcher.pk).exists()
    ):
        raise ValidationError('Диспетчер не найден')

    # Получаем заказ с блокировкой
    try:
        order = Order.objects.select_for_update().get(
            pk=order_id
        )
    except Order.DoesNotExist:
        raise ValidationError('Заказ не найден')

    # Формирование плана доступно только при обработке
    if order.status.status_name != 'В обработке':
        raise ValidationError(
            'Заказ должен находиться в статусе «В обработке»'
        )

    # Проверяем, что план еще не существует
    if TransportPlan.objects.filter(order=order).exists():
        raise ValidationError(
            'Для заказа уже сформирован план перевозки'
        )

    # Блокируем выбранные ресурсы
    try:
        driver = Driver.objects.select_for_update().get(
            pk=driver_id
        )
    except Driver.DoesNotExist:
        raise ValidationError('Водитель не найден')

    try:
        vehicle = Vehicle.objects.select_for_update().get(
            pk=vehicle_id
        )
    except Vehicle.DoesNotExist:
        raise ValidationError('Автомобиль не найден')

    # Повторно проверяем доступность выбранной пары
    available_pairs = find_suitable_resources(order.pk)

    pair_available = any(
        d.pk == driver.pk and v.pk == vehicle.pk
        for d, v in available_pairs
    )

    if not pair_available:
        raise ValidationError(
            'Выбранные водитель и автомобиль больше недоступны'
        )

    # Сохраняем план перевозки
    plan = TransportPlan.objects.create(
        order=order,
        driver=driver,
        vehicle=vehicle,
        planned_start=order.transport_date,
        planned_end=order.deadline
    )

    # Получаем новый статус
    planned_status = OrderStatus.objects.get(
        status_name='Запланирован'
    )

    # Передаем автора изменения триггеру PostgreSQL
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT set_config(" \
            "'app.status_change_dispatcher_id', %s, true)",
            [str(dispatcher.pk)]
        )

    # Автоматически устанавливаем статус
    order.status = planned_status
    order.save(update_fields=['status'])

    return plan

@transaction.atomic
def prepare_transport_plan(order_id, dispatcher):
    # Проверяем диспетчера
    if (
        not isinstance(dispatcher, Dispatcher)
        or dispatcher.pk is None
        or not Dispatcher.objects.filter(pk=dispatcher.pk).exists()
    ):
        raise ValidationError('Диспетчер не найден')

    # Получаем заказ с блокировкой
    try:
        order = Order.objects.select_for_update().get(
            pk=order_id
        )
    except Order.DoesNotExist:
        raise ValidationError('Заказ не найден')

    # Проверяем текущий статус
    if order.status.status_name != 'В обработке':
        raise ValidationError(
            'Заказ должен находиться в статусе «В обработке»'
        )

    # Ищем доступные пары водитель-автомобиль
    available_pairs = find_suitable_resources(order.pk)

    # Если варианты найдены, возвращаем их диспетчеру
    if available_pairs:
        return available_pairs

    # Если вариантов нет, автоматически отклоняем заказ
    rejected_status = OrderStatus.objects.get(
        status_name='Отклонен'
    )

    # Изменение выполняет система, а не диспетчер вручную
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT set_config(" \
            "'app.status_change_dispatcher_id', '', true)"
        )

    order.status = rejected_status
    order.save(update_fields=['status'])

    return []