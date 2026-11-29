from django.shortcuts import render
from django.db.models import Q

from .models import Order

from django.http import JsonResponse
from django.core.exceptions import ValidationError
from django.views.decorators.http import require_POST

from .dispatcher_auth import (
    login_dispatcher,
    logout_dispatcher,
    dispatcher_required,
)

def home(request):
    return render(request, 'home.html')

@dispatcher_required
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

@require_POST
def dispatcher_login(request):
    login = request.POST.get('login', '')
    password = request.POST.get('password', '')

    try:
        dispatcher = login_dispatcher(
            request,
            login,
            password
        )
    except ValidationError as error:
        return JsonResponse(
            {'error': error.messages[0]},
            status=401
        )

    return JsonResponse({
        'success': True,
        'dispatcher_id': dispatcher.dispatcher_id,
        'login': dispatcher.login
    })

@require_POST
def dispatcher_logout(request):
    logout_dispatcher(request)

    return JsonResponse({
        'success': True
    })