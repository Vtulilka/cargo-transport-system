from django.shortcuts import render, redirect, get_object_or_404
from datetime import datetime

from .models import Order, CargoType, OrderStatus
from .forms import OrderCreateForm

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
    find_suitable_resources,
    create_order,
    get_order_by_credentials,
    cancel_order
)

def home(request):
    return render(request, 'home.html')

@dispatcher_required
def orders_list(request):

    # Получаем заказы вместе с их статусами
    orders = Order.objects.select_related('status').order_by(
        '-transport_date'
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

        # Показываем результат автоматического отклонения
        plan_failed = (
            request.GET.get("plan_failed") == "1"
            and order.status.status_name == "Отклонен"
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
            'plan_search_done': show_plan or plan_failed,
            'plan_failed': plan_failed,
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

@require_http_methods(["GET", "POST"])
def order_create_page(request):

    # Создаём пустую форму для GET
    # или заполняем её данными POST-запроса
    form = OrderCreateForm(
        request.POST if request.method == "POST" else None
    )

    created_order = None

    # Получаем данные последнего оформленного заказа
    # после перенаправления
    created_order_data = None

    if request.method == "GET":
        created_order_data = request.session.pop(
            "created_order_data",
            None
        )

    # Обрабатываем отправленную форму
    if request.method == "POST" and form.is_valid():

        data = form.cleaned_data

        # Объединяем дату и время перевозки
        transport_datetime = datetime.combine(
            data["transport_date"],
            data["transport_time"]
        )

        try:
            # Вызываем существующую функцию создания заказа
            created_order = create_order(
                client_type=data["client_type"],
                client_name=data["client_name"],
                phone=data["phone"],
                origin=data["origin"],
                destination=data["destination"],
                transport_date=transport_datetime,
                cargo_type_id=data["cargo_type"].pk,
                weight=data["weight"],
                volume=data["volume"],
                distance=data["distance"],
                comment=data["comment"]
            )

            # Сохраняем результат оформления в сессии
            request.session["created_order_data"] = {
                "number": created_order.order_number,
                "code": created_order.access_code
            }

            # Перенаправляем на страницу оформления
            return redirect(request.path)

        except ValidationError as error:
            # Передаём ошибку в форму
            form.add_error(None, error)

    # Варианты типа клиента
    client_type_options = [
        {"value": "individual", "label": "Физическое лицо"},
        {"value": "legal", "label": "Юридическое лицо"}
    ]

    # Получаем типы груза из PostgreSQL
    cargo_types = CargoType.objects.order_by("type_name")

    cargo_type_options = [
        {"value": cargo_type.pk, "label": cargo_type.type_name}
        for cargo_type in cargo_types
    ]

    # Сохраняем выбранный тип клиента
    selected_client_type = form["client_type"].value()

    selected_client_type_label = next(
        (
            option["label"]
            for option in client_type_options
            if str(option["value"]) == str(selected_client_type)
        ),
        ""
    )

    # Сохраняем выбранный тип груза
    selected_cargo_type = form["cargo_type"].value()

    selected_cargo_type_label = next(
        (
            option["label"]
            for option in cargo_type_options
            if str(option["value"]) == str(selected_cargo_type)
        ),
        ""
    )

    # Отображаем страницу
    return render(request, "order_create.html", {
        "form": form,
        "client_type_options": client_type_options,
        "cargo_type_options": cargo_type_options,
        "created_order": created_order,

        "created_order_number": (
            created_order_data["number"]
            if created_order_data else None
        ),
        "created_access_code": (
            created_order_data["code"]
            if created_order_data else None
        ),
        "selected_client_type": selected_client_type,
        "selected_client_type_label": selected_client_type_label,
        "selected_cargo_type": selected_cargo_type,
        "selected_cargo_type_label": selected_cargo_type_label,
    })

@require_POST
def track_order(request):

    # Получаем данные из формы отслеживания
    order_number = request.POST.get(
        "order_number", ""
    )

    access_code = request.POST.get(
        "access_code", ""
    )

    try:
        # Ищем заказ по номеру и коду доступа
        order = get_order_by_credentials(
            order_number,
            access_code
        )

    except ValidationError as error:

        # Если данные неправильные,
        # возвращаем главную страницу с ошибкой
        return render(request, "home.html", {
            "track_order_error": error.messages[0],
            "track_order_number": order_number.strip()
        }, status=400)

    # Запоминаем, к какому заказу клиент получил доступ
    request.session["tracked_order_id"] = order.pk

    # Открываем карточку найденного заказа
    return redirect(
        "client_order_detail",
        order_id=order.pk
    )

@require_GET
def client_order_detail(request, order_id):

    # Проверяем, разрешён ли просмотр этого заказа
    tracked_order_id = request.session.get(
        "tracked_order_id"
    )

    if tracked_order_id != order_id:
        return redirect("home")

    # Получаем заказ из PostgreSQL
    order = get_object_or_404(
        Order.objects
        .select_related("status")
        .prefetch_related(
            "addresses",
            "cargo__cargo_type"
        ),
        pk=order_id
    )

    # Получаем адреса перевозки
    addresses = {
        address.address_type: address.address_text
        for address in order.addresses.all()
    }

    # Получаем результат предыдущей попытки отмены
    cancel_success = request.session.pop(
        "cancel_order_success",
        False
    )

    cancel_error = request.session.pop(
        "cancel_order_error",
        None
    )

    # Проверяем, разрешена ли отмена
    can_cancel = order.status.status_name in [
        "Принят",
        "В обработке",
        "Запланирован"
    ]

    # Передаём данные в готовый HTML-шаблон
    return render(request, "client_order_detail.html", {
        "order": order,
        "origin": addresses.get("origin"),
        "destination": addresses.get("destination"),
        "cancel_success": cancel_success,
        "cancel_error": cancel_error,
        "can_cancel": can_cancel
    })

@require_POST
def client_cancel_order(request, order_id):

    # Проверяем, что клиент ранее подтвердил
    # право доступа к данному заказу
    tracked_order_id = request.session.get(
        "tracked_order_id"
    )

    if tracked_order_id != order_id:
        return redirect("home")

    # Получаем заказ из базы данных
    order = get_object_or_404(Order, pk=order_id)

    try:
        # Используем существующую бизнес-логику отмены
        cancel_order(
            order.order_number,
            order.access_code
        )

        request.session["cancel_order_success"] = True

    except ValidationError as error:
        # Сохраняем сообщение об ошибке
        request.session["cancel_order_error"] = error.messages[0]

    # Возвращаем клиента к карточке заказа
    return redirect(
        "client_order_detail",
        order_id=order.pk
    )