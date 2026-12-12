from django.shortcuts import render
from django.db.models import Q

from .models import Order, CargoType, OrderStatus

from django.http import JsonResponse
from django.core.exceptions import ValidationError
from django.views.decorators.http import require_POST, require_http_methods, require_GET

from .dispatcher_auth import (
    login_dispatcher,
    logout_dispatcher,
    dispatcher_required,
)

from .services import (
    open_dispatcher_order,
    change_order_status,
    prepare_transport_plan,
    create_transport_plan,
    find_suitable_resources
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

    # Статусы, доступные в списке ручного выбора
    status_names = [
        "Принят",
        "В обработке",
        "Перевозится",
        "Завершен"
    ]

    # Получаем существующие статусы из PostgreSQL
    existing_statuses = set(
        OrderStatus.objects.filter(
            status_name__in=status_names
        ).values_list("status_name", flat=True)
    )

    # Формируем варианты в нужном порядке
    status_options = [
        {"value": name, "label": name}
        for name in status_names
        if name in existing_statuses
    ]

    # Передаем данные в HTML-шаблон
    return render(request, 'orders_list.html', {
        'orders': orders,
        'query': query,
        'status_options': status_options,
    })

@require_http_methods(["GET", "POST"])
def dispatcher_login(request):
    # Отображаем страницу входа
    if request.method == 'GET':
        return render(request, 'dispatcher_login.html')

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
@require_http_methods(["GET", "POST"])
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

    # Для GET-запроса отображаем карточку заказа
    if request.method == 'GET':

        # По умолчанию поиск ресурсов не выполняется
        plan_options = []

        # Проверяем, запрошен ли просмотр вариантов
        show_plan = (
            request.GET.get('show_plan') == '1'
            and order.status.status_name == 'В обработке'
        )

        # Получаем подходящие пары только по запросу
        if show_plan:
            plan_options = find_suitable_resources(order.pk)

        # Статусы для ручного выбора диспетчером
        status_names = [
            "Принят",
            "В обработке",
            "Перевозится",
            "Завершен"
        ]

        # Получаем существующие статусы из PostgreSQL
        existing_statuses = set(
            OrderStatus.objects.filter(
                status_name__in=status_names
            ).values_list("status_name", flat=True)
        )

        # Формируем варианты в заданном порядке
        status_options = [
            {"value": name, "label": name}
            for name in status_names
            if name in existing_statuses
        ]

        return render(request, 'order_detail.html', {
            'order': order,
            'plan_options': plan_options,
            'plan_search_done': show_plan,
            'status_options': status_options,
        })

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

@dispatcher_required
@require_POST
def dispatcher_prepare_transport_plan(request, order_id):
    try:
        pairs = prepare_transport_plan(
            order_id,
            request.dispatcher
        )
    except ValidationError as error:
        message = error.messages[0]

        status_code = 404 if message == 'Заказ не найден' else 400

        return JsonResponse(
            {'error': message},
            status=status_code
        )

    # Если подходящих ресурсов нет,
    # заказ уже автоматически отклонен
    if not pairs:
        return JsonResponse({
            'success': True,
            'status': 'Отклонен',
            'options': []
        })

    # Возвращаем доступные пары для выбора диспетчером
    options = []

    for driver, vehicle in pairs:
        options.append({
            'driver_id': driver.pk,
            'driver_name': driver.full_name,
            'vehicle_id': vehicle.pk,
            'vehicle_model': vehicle.model,
            'registration_number': vehicle.registration_number
        })

    return JsonResponse({
        'success': True,
        'status': 'В обработке',
        'options': options
    })

@dispatcher_required
@require_POST
def dispatcher_create_transport_plan(request, order_id):
    # Получаем выбранные ресурсы
    try:
        driver_id = int(request.POST.get('driver_id', ''))
        vehicle_id = int(request.POST.get('vehicle_id', ''))
    except (TypeError, ValueError):
        return JsonResponse(
            {'error': 'Необходимо выбрать водителя и автомобиль'},
            status=400
        )

    if driver_id <= 0 or vehicle_id <= 0:
        return JsonResponse(
            {'error': 'Некорректные идентификаторы ресурсов'},
            status=400
        )

    # Формируем план перевозки
    try:
        plan = create_transport_plan(
            order_id=order_id,
            driver_id=driver_id,
            vehicle_id=vehicle_id,
            dispatcher=request.dispatcher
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
        'plan_id': plan.pk,
        'order_number': plan.order.order_number,
        'status': plan.order.status.status_name,
        'driver': plan.driver.full_name,
        'vehicle': plan.vehicle.model,
        'planned_start': plan.planned_start.isoformat(),
        'planned_end': plan.planned_end.isoformat()
    })

@dispatcher_required
def dispatcher_order_history(request, order_id):
    # Получаем заказ
    try:
        order = Order.objects.get(pk=order_id)
    except Order.DoesNotExist:
        return JsonResponse(
            {'error': 'Заказ не найден'},
            status=404
        )

    # Получаем историю изменения статусов
    history = order.status_history.select_related(
        'status',
        'dispatcher'
    ).order_by('changed_at', 'pk')

    # Отображаем HTML-страницу истории
    if request.GET.get('format') == 'html':
        return render(request, 'order_history.html', {
            'order': order,
            'history': history
        })

    history_data = []

    for entry in history:
        status_name = entry.status.status_name

        # Определяем отображаемое имя автора
        if entry.dispatcher_id is not None:
            changed_by = entry.dispatcher.login
        elif status_name == 'Отклонен':
            changed_by = 'Система'
        elif status_name == 'Отменен':
            changed_by = 'Клиент'
        else:
            changed_by = 'Не указан'

        history_data.append({
            'status': status_name,
            'changed_at': entry.changed_at.isoformat(),
            'changed_by': changed_by
        })

    return JsonResponse({
        'order_number': order.order_number,
        'history': history_data
    })

@require_GET
def order_create_page(request):

    # Варианты типа клиента
    client_type_options = [
        {'value': 'individual', 'label': 'Физическое лицо'},
        {'value': 'legal', 'label': 'Юридическое лицо'},
    ]

    # Получаем типы груза из PostgreSQL
    cargo_types = CargoType.objects.order_by('type_name')

    cargo_type_options = [
        {'value': cargo_type.pk, 'label': cargo_type.type_name}
        for cargo_type in cargo_types
    ]

    return render(request, 'order_create.html', {
        'client_type_options': client_type_options,
        'cargo_type_options': cargo_type_options,
    })