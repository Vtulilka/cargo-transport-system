from django.shortcuts import render
from django.contrib.admin.views.decorators import staff_member_required
from django.db.models import Q

from .models import Order

def home(request):
    return render(request, 'home.html')

@staff_member_required
def orders_list(request):
    # Получаем поисковый запрос из адресной строки
    query = request.GET.get('q', '').strip()

    # Получаем заказы вместе с их статусами
    orders = Order.objects.select_related('status').order_by(
        '-transport_date'
    )

    # Если пользователь ввел запрос, выполняем поиск
    if query:
        orders = orders.filter(
            Q(client_name__icontains=query) |
            Q(order_number__icontains=query)
        )

    # Передаем данные в HTML-шаблон
    return render(request, 'orders_list.html', {
        'orders': orders,
        'query': query,
    })