from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import (
    Order,
    OrderStatus,
    Address,
    Cargo,
    CargoType,
)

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

    return order