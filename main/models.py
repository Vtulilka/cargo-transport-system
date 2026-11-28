from django.db import models
from datetime import timedelta

class OrderStatus(models.Model):
    status_id = models.AutoField(primary_key=True)
    status_name = models.CharField(max_length=50, unique=True)

    def __str__(self):
        return self.status_name

    class Meta:
        db_table = 'order_status'

class CargoType(models.Model):
    cargo_type_id = models.AutoField(primary_key=True)
    type_name = models.CharField(max_length=100, unique=True)
    tariff_coefficient = models.DecimalField(
        max_digits=5,
        decimal_places=2
    )

    def __str__(self):
        return self.type_name

    class Meta:
        db_table = 'cargo_type'

class LicenseCategory(models.Model):
    category_id = models.AutoField(primary_key=True)
    category_name = models.CharField(max_length=10, unique=True)

    def __str__(self):
        return self.category_name

    class Meta:
        db_table = 'license_category'

class Dispatcher(models.Model):
    dispatcher_id = models.AutoField(primary_key=True)
    login = models.CharField(max_length=100, unique=True)
    password_hash = models.CharField(max_length=255)

    def __str__(self):
        return self.login

    class Meta:
        db_table = 'dispatcher'

class Order(models.Model):
    CLIENT_TYPES = [
        ('individual', 'Физическое лицо'),
        ('legal', 'Юридическое лицо'),
    ]

    order_id = models.AutoField(primary_key=True)

    order_number = models.CharField(
        max_length=20,
        unique=True,
        null=True,
        blank=True,
        editable=False
    )

    access_code = models.CharField(
        max_length=4,
        unique=True,
        null=True,
        blank=True,
        editable=False
    )

    phone = models.CharField(max_length=20)
    client_type = models.CharField(
        max_length=20,
        choices=CLIENT_TYPES
    )
    client_name = models.CharField(max_length=200)

    transport_date = models.DateTimeField()
    deadline = models.DateTimeField(editable=False)

    distance = models.DecimalField(
        max_digits=10,
        decimal_places=2
    )

    price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True
    )

    comment = models.TextField(blank=True)

    status = models.ForeignKey(
        OrderStatus,
        on_delete=models.PROTECT,
        related_name='orders'
    )

    dispatcher = models.ForeignKey(
        Dispatcher,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='orders'
    )

    def save(self, *args, **kwargs):
        self.deadline = self.transport_date + timedelta(hours=7)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.order_number or f'Заказ {self.pk or "новый"}'

    class Meta:
        db_table = 'transport_order'

class Address(models.Model):
    ADDRESS_TYPES = [
        ('origin', 'Адрес отправления'),
        ('destination', 'Адрес назначения'),
    ]

    address_id = models.AutoField(primary_key=True)

    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name='addresses'
    )

    address_type = models.CharField(
        max_length=20,
        choices=ADDRESS_TYPES
    )

    address_text = models.CharField(max_length=255)

    def __str__(self):
        return f'{self.get_address_type_display()}: {self.address_text}'

    class Meta:
        db_table = 'address'
        constraints = [
            models.UniqueConstraint(
                fields=['order', 'address_type'],
                name='unique_order_address_type'
            )
        ]

class Cargo(models.Model):
    cargo_id = models.AutoField(primary_key=True)

    order = models.OneToOneField(
        Order,
        on_delete=models.CASCADE,
        related_name='cargo'
    )

    cargo_type = models.ForeignKey(
        CargoType,
        on_delete=models.PROTECT,
        related_name='cargoes'
    )

    weight = models.DecimalField(
        max_digits=10,
        decimal_places=2
    )

    volume = models.DecimalField(
        max_digits=10,
        decimal_places=2
    )

    def __str__(self):
        return f'Груз заказа {self.order_id}'

    class Meta:
        db_table = 'cargo'

class Driver(models.Model):
    driver_id = models.AutoField(primary_key=True)
    full_name = models.CharField(max_length=200)
    phone = models.CharField(max_length=20)

    license_categories = models.ManyToManyField(
        LicenseCategory,
        through='DriverLicenseCategory',
        related_name='drivers'
    )

    def __str__(self):
        return self.full_name

    class Meta:
        db_table = 'driver'

class DriverLicenseCategory(models.Model):
    driver = models.ForeignKey(
        Driver,
        on_delete=models.CASCADE,
        related_name='license_links'
    )

    category = models.ForeignKey(
        LicenseCategory,
        on_delete=models.CASCADE,
        related_name='driver_links'
    )

    pk = models.CompositePrimaryKey(
        'driver_id',
        'category_id'
    )

    def __str__(self):
        return f'{self.driver.full_name} - {self.category.category_name}'

    class Meta:
        db_table = 'driver_license_category'

class Vehicle(models.Model):
    vehicle_id = models.AutoField(primary_key=True)
    model = models.CharField(max_length=100)
    registration_number = models.CharField(
        max_length=20,
        unique=True
    )

    load_capacity = models.DecimalField(
        max_digits=10,
        decimal_places=2
    )

    volume_capacity = models.DecimalField(
        max_digits=10,
        decimal_places=2
    )

    required_category = models.ForeignKey(
        LicenseCategory,
        on_delete=models.PROTECT,
        related_name='vehicles'
    )

    def __str__(self):
        return f'{self.model} ({self.registration_number})'

    class Meta:
        db_table = 'vehicle'

class TransportPlan(models.Model):
    plan_id = models.AutoField(primary_key=True)

    order = models.OneToOneField(
        Order,
        on_delete=models.CASCADE,
        related_name='transport_plan'
    )

    driver = models.ForeignKey(
        Driver,
        on_delete=models.PROTECT,
        related_name='transport_plans'
    )

    vehicle = models.ForeignKey(
        Vehicle,
        on_delete=models.PROTECT,
        related_name='transport_plans'
    )

    planned_start = models.DateTimeField()
    planned_end = models.DateTimeField()

    def __str__(self):
        return f'План №{self.plan_id} для заказа №{self.order_id}'

    class Meta:
        db_table = 'transport_plan'

class OrderStatusHistory(models.Model):
    history_id = models.AutoField(primary_key=True)

    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name='status_history'
    )

    status = models.ForeignKey(
        OrderStatus,
        on_delete=models.PROTECT,
        related_name='history_records'
    )

    dispatcher = models.ForeignKey(
        Dispatcher,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='status_changes'
    )

    changed_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'История №{self.history_id} заказа №{self.order_id}'

    class Meta:
        db_table = 'order_status_history'