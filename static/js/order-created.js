document.addEventListener("DOMContentLoaded", function () {

    const copyButton = document.getElementById("copy-order-data");

    const orderNumber = document.getElementById("created-order-number");

    const accessCode = document.getElementById("created-access-code");

    // Если модального окна на странице нет, ничего не делаем
    if (!copyButton || !orderNumber || !accessCode) {
        return;
    }

    copyButton.addEventListener("click", async function () {

        // Получаем реальные данные оформленного заказа
        const number = orderNumber.textContent.trim();
        const code = accessCode.textContent.trim();

        const textToCopy =
            `Номер заказа: ${number}\nКод доступа: ${code}`;

        try {
            // Копируем текст в буфер обмена
            await navigator.clipboard.writeText(textToCopy);

            // Показываем пользователю результат
            copyButton.textContent = "Скопировано!";

        } catch (error) {
            alert("Не удалось скопировать данные.");
        }

    });

});