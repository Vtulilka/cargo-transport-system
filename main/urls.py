from django.urls import path
from . import views
from .views import (
    orders_list,
    dispatcher_login,
    dispatcher_logout,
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
]