document.addEventListener("DOMContentLoaded", function () {

    const section = document.querySelector(
    ".orders-section, .order-detail-page"
    );

    if (!section) return;

    section.addEventListener("custom-select:change", async function (event) {

        const select = event.target;

        // Обрабатываем только списки статусов заказов
        if (!select.classList.contains("custom-select--status")) {
            return;
        }

        const statusBox = select.closest(".status-selector");
        const hiddenInput = select.querySelector(".custom-select-value");
        const label = select.querySelector(".custom-select-label");
        const trigger = select.querySelector(".custom-select-trigger");

        const newStatus = event.detail.value;
        const previousValue = event.detail.previousValue;
        const previousLabel = event.detail.previousLabel;

        // Если статус не изменился, запрос не нужен
        if (newStatus === previousValue) return;

        // Временно запрещаем повторный выбор
        trigger.disabled = true;

        try {
            const response = await fetch(statusBox.dataset.statusUrl, {
                method: "POST",
                credentials: "same-origin",
                headers: {
                    "X-CSRFToken": section.dataset.csrfToken,
                    "Content-Type": "application/x-www-form-urlencoded",
                    "Accept": "application/json"
                },
                body: new URLSearchParams({
                    status: newStatus
                })
            });

            const result = await response.json();

            if (!response.ok || !result.success) {
                throw new Error(
                    result.error || "Не удалось изменить статус заказа"
                );
            }

            // Получаем актуальные данные и цвет статуса
            window.location.reload();

        } catch (error) {

            // Возвращаем предыдущее значение
            hiddenInput.value = previousValue;
            label.textContent = previousLabel;

            select.classList.toggle(
                "has-value",
                Boolean(previousValue)
            );

            alert(error.message || "Ошибка при изменении статуса");

        } finally {
            trigger.disabled = false;
        }

    });

});