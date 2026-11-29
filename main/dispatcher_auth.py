from .models import Dispatcher
from .services import authenticate_dispatcher

from functools import wraps
from django.http import JsonResponse

SESSION_KEY = 'dispatcher_id'

def login_dispatcher(request, login, password):
    # Проверяем логин и пароль
    dispatcher = authenticate_dispatcher(login, password)

    # Обновляем идентификатор сеанса для безопасности
    request.session.cycle_key()

    # Запоминаем вошедшего диспетчера
    request.session[SESSION_KEY] = dispatcher.pk

    return dispatcher

def get_current_dispatcher(request):
    # Получаем ID диспетчера из сеанса
    dispatcher_id = request.session.get(SESSION_KEY)

    if dispatcher_id is None:
        return None

    # Проверяем, что диспетчер существует в базе
    dispatcher = Dispatcher.objects.filter(
        pk=dispatcher_id
    ).first()

    if dispatcher is None:
        request.session.pop(SESSION_KEY, None)

    return dispatcher

def logout_dispatcher(request):
    # Удаляем авторизацию диспетчера
    request.session.pop(SESSION_KEY, None)

    # Обновляем идентификатор сеанса
    request.session.cycle_key()

def dispatcher_required(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):

        dispatcher = get_current_dispatcher(request)

        if dispatcher is None:
            return JsonResponse(
                {'error': 'Требуется авторизация диспетчера'},
                status=401
            )

        request.dispatcher = dispatcher

        return view_func(request, *args, **kwargs)

    return wrapper