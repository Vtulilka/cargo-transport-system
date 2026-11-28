from django.contrib import admin

from .models import (
    Order,
    Address,
    Cargo,
    CargoType,
    OrderStatus,
    OrderStatusHistory,
    Dispatcher,
    Driver,
    LicenseCategory,
    Vehicle,
    TransportPlan,
)

@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = (
        'order_number',
        'client_name',
        'phone',
        'status',
        'transport_date',
        'price',
    )
    search_fields = ('order_number', 'client_name', 'phone')
    list_filter = ('status', 'client_type')
    readonly_fields = ('order_number', 'access_code', 'deadline')

@admin.register(OrderStatusHistory)
class OrderStatusHistoryAdmin(admin.ModelAdmin):
    list_display = (
        'history_id', 
        'order',
        'status',
        'dispatcher',
        'changed_at',
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj = None):
        return False

    def has_delete_permission(self, request, obj = None):
        return False

@admin.register(Dispatcher)
class DispatcherAdmin(admin.ModelAdmin):
    list_display = ('dispatcher_id', 'login')
    readonly_fields = ('password_hash',)

    def has_add_permission(self, request):
        return False

admin.site.register([
    Address,
    Cargo,
    CargoType,
    OrderStatus,
    Driver,
    LicenseCategory,
    Vehicle,
    TransportPlan,
])