from django.urls import path
from . import views
from .views import (
    orders_list,
    dispatcher_login,
    dispatcher_logout,
    dispatcher_order_detail,
    dispatcher_change_order_status,
    dispatcher_prepare_transport_plan,
    dispatcher_create_transport_plan,
    dispatcher_order_history,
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
    path(
        'dispatcher/orders/<int:order_id>/prepare-plan/',
        dispatcher_prepare_transport_plan,
        name='dispatcher_prepare_transport_plan'
    ),
    path(
        'dispatcher/orders/<int:order_id>/confirm-plan/',
        dispatcher_create_transport_plan,
        name='dispatcher_create_transport_plan'
    ),
    path(
        'dispatcher/orders/<int:order_id>/history/',
        dispatcher_order_history,
        name='dispatcher_order_history'
    ),
    path(
        'order/create/',
        views.order_create_page,
        name='order_create_page'
    ),
    path(
        'order/track/',
        views.track_order,
        name='track_order'
    ),
    path(
        'order/<int:order_id>/',
        views.client_order_detail,
        name='client_order_detail'
    ),
    path(
        'order/<int:order_id>/cancel/',
        views.client_cancel_order,
        name='client_cancel_order'
    ),
]