from django.urls import path
from . import views
from .views import orders_list

urlpatterns = [
    path('', views.home, name='home'),
    path('orders/', orders_list, name='orders_list'),
]