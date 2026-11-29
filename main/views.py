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

from .services import open_dispatcher_order, change_order_status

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

@dispatcher_required
@require_POST
def dispatcher_order_detail(request, order_id):
    try:
        order = open_dispatcher_order(order_id)

    except ValidationError as error:
        message = error.messages[0]

        status_code = 404 if message == 'Заказ не найден' else 400

        return JsonResponse(
            {'error': message},
            status=status_code
        )

    # Получаем адреса заказа
    addresses = {
        address.address_type: address.address_text
        for address in order.addresses.all()
    }

    # Получаем сведения о грузе
    cargo = getattr(order, 'cargo', None)

    cargo_data = None

    if cargo is not None:
        cargo_data = {
            'type': cargo.cargo_type.type_name,
            'weight': str(cargo.weight),
            'volume': str(cargo.volume)
        }

    # Возвращаем подробную информацию
    return JsonResponse({
        'order_number': order.order_number,
        'access_code': order.access_code,
        'client_type': order.client_type,
        'client_name': order.client_name,
        'phone': order.phone,
        'status': order.status.status_name,
        'transport_date': order.transport_date.isoformat(),
        'deadline': order.deadline.isoformat(),
        'origin': addresses.get('origin'),
        'destination': addresses.get('destination'),
        'cargo': cargo_data,
        'distance': str(order.distance),
        'price': str(order.price) if order.price is not None else None,
        'comment': order.comment
    })

@dispatcher_required
@require_POST
def dispatcher_change_order_status(request, order_id):
    # Получаем новый статус из Post-запроса
    new_status = request.POST.get('status', '').strip()

    if not new_status:
        return JsonResponse(
            {'error': 'Не указан новый статус заказа'},
            status=400
        )

    try:
        # Изменяем статус от имени авторизованного диспетчера
        order = change_order_status(
            order_id,
            new_status,
            request.dispatcher
        )

    except ValidationError as error:
        message = error.messages[0]

        status_code = 404 if message == 'Заказ не найден' else 400

        return JsonResponse(
            {'error': message},
            status=status_code
        )

    # Возвращаем результат
    return JsonResponse({
        'success': True,
        'order_number': order.order_number,
        'status': order.status.status_name
    })