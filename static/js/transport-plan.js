document.addEventListener("DOMContentLoaded", function () {

    const forms = document.querySelectorAll(
        ".js-transport-plan-form"
    );

    const errorMessage = document.getElementById(
        "transport-plan-error"
    );

    forms.forEach(function (form) {

        form.addEventListener("submit", async function (event) {

            event.preventDefault();

            // Скрываем предыдущую ошибку
            if (errorMessage) {
                errorMessage.hidden = true;
                errorMessage.textContent = "";
            }

            // Блокируем кнопки, чтобы избежать повторной отправки
            const buttons = document.querySelectorAll(
                ".js-transport-plan-form button[type='submit']"
            );

            buttons.forEach(button => button.disabled = true);

            try {
                // Отправляем выбранные ресурсы в Django
                const response = await fetch(form.action, {
                    method: "POST",
                    body: new FormData(form),
                    credentials: "same-origin",
                    headers: {
                        "Accept": "application/json"
                    }
                });

                const data = await response.json();

                if (!response.ok || !data.success) {
                    throw new Error(
                        data.error || "Не удалось сформировать план"
                    );
                }

                // После сохранения открываем актуальную
                // карточку заказа без параметра show_plan
                window.location.href = form.dataset.successUrl;

            } catch (error) {

                if (errorMessage) {
                    errorMessage.textContent =
                        error.message || "Ошибка формирования плана";

                    errorMessage.hidden = false;
                }

                buttons.forEach(button => button.disabled = false);
            }

        });

    });

});

document.addEventListener("DOMContentLoaded", function () {

    const button = document.getElementById("prepare-plan-button");

    if (!button) return;

    const actions = button.closest(".order-detail-actions");
    const page = document.querySelector(".order-detail-page");

    let processing = false;

    button.addEventListener("click", async function (event) {

        event.preventDefault();

        if (processing) return;
        processing = true;

        try {
            const response = await fetch(actions.dataset.prepareUrl, {
                method: "POST",
                credentials: "same-origin",
                headers: {
                    "X-CSRFToken": page.dataset.csrfToken,
                    "Accept": "application/json"
                }
            });

            const data = await response.json();

            if (!response.ok || !data.success) {
                throw new Error(
                    data.error || "Не удалось сформировать план"
                );
            }

            // Если ресурсов нет, заказ уже отклонён сервером
            if (data.status === "Отклонен") {
                window.location.href = actions.dataset.failedUrl;
                return;
            }

            // Если ресурсы найдены, открываем список вариантов
            if (data.options && data.options.length > 0) {
                window.location.href = button.href;
                return;
            }

            throw new Error("Не удалось получить варианты перевозки");

        } catch (error) {
            alert(error.message);
        } finally {
            processing = false;
        }

    });

});