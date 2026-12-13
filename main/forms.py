from decimal import Decimal
from django import forms
from .models import Order, CargoType
from django.core.validators import RegexValidator

class OrderCreateForm(forms.Form):

    # Сведения о заказчике
    client_type = forms.ChoiceField(
        label="Тип клиента",
        choices=Order.CLIENT_TYPES
    )

    client_name = forms.CharField(
        label="ФИО или название организации",
        max_length=200
    )

    phone = forms.CharField(
        label="Номер телефона",
        max_length=20,
        validators=[
            RegexValidator(
                regex=r"^(?:\+7|8)\d{10}$",
                message=(
                    "Введите корректный номер телефона "
                    "в формате 89990000000 или +79990000000."
                )
            )
        ],
        error_messages={
            "required": "Укажите номер телефона."
        }
    )

    # Адреса перевозки
    origin = forms.CharField(
        label="Адрес отправления",
        max_length=255
    )

    destination = forms.CharField(
        label="Адрес назначения",
        max_length=255
    )

    # Дата и время начала перевозки
    transport_date = forms.DateField(
        label="Дата перевозки",
        input_formats=["%Y-%m-%d"]
    )

    transport_time = forms.TimeField(
        label="Время перевозки",
        input_formats=["%H:%M", "%H:%M:%S"]
    )

    # Характеристики груза
    cargo_type = forms.ModelChoiceField(
        label="Тип груза",
        queryset=CargoType.objects.order_by("type_name")
    )

    weight = forms.DecimalField(
        label="Масса груза",
        max_digits=10,
        decimal_places=2,
        min_value=Decimal("0.01"),
        error_messages={
            "required": "Укажите массу груза.",
            "invalid": "Введите корректную массу груза.",
            "min_value": "Масса должна быть не менее %(limit_value)s кг."
        }
    )

    volume = forms.DecimalField(
        label="Объём груза",
        max_digits=10,
        decimal_places=2,
        min_value=Decimal("0.01")
    )

    distance = forms.DecimalField(
        label="Расстояние перевозки",
        max_digits=10,
        decimal_places=2,
        min_value=Decimal("0.01")
    )

    # Необязательный комментарий
    comment = forms.CharField(
        label="Комментарий",
        required=False
    )