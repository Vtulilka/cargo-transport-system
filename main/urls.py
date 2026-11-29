from django.urls import path
from . import views
from .views import (
    orders_list,
    dispatcher_login,
    dispatcher_logout,
    dispatcher_order_detail,
    dispatcher_change_order_status,
)

urlpatterns = [
    path('', views.home, name='home'),
    path('orders/', orders_list, name='orders_list'),
    path(
        'dispatcher/login/',
        dispatcher_login,
        name='dispatcher_login'
    ),
    path(
        'dispatcher/logout/',
        dispatcher_logout,
        name='dispatcher_logout'
    ),
    path(
        'dispatcher/orders/<int:order_id>/',
        dispatcher_order_detail,
        name='dispatcher_order_detail'
    ),
    path(
        'dispatcher/orders/<int:order_id>/status/',
        dispatcher_change_order_status,
        name='dispatcher_change_order_status'
    ),
]