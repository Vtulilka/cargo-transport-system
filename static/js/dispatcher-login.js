document.addEventListener("DOMContentLoaded", function () {

    const form = document.getElementById("dispatcher-login-form");

    if (!form) {
        return;
    }

    const errorMessage = document.getElementById(
        "dispatcher-login-error"
    );

    const submitButton = form.querySelector('button[type="submit"]');

    form.addEventListener("submit", async function (event) {

        event.preventDefault();

        // Скрываем предыдущую ошибку
        errorMessage.hidden = true;
        errorMessage.textContent = "";

        if (submitButton) {
            submitButton.disabled = true;
        }

        try {
            // Отправляем логин и пароль в Django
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
                errorMessage.textContent =
                    data.error || "Не удалось выполнить вход.";

                errorMessage.hidden = false;
                return;
            }

            // При успешном входе открываем список заказов
            window.location.href = form.dataset.redirectUrl;

        } catch (error) {
            errorMessage.textContent =
                "Не удалось выполнить вход. Попробуйте ещё раз.";

            errorMessage.hidden = false;

        } finally {
            if (submitButton) {
                submitButton.disabled = false;
            }
        }

    });

});