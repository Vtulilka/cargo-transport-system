document.addEventListener('DOMContentLoaded', function () {

    // Находим все выпадающие списки на странице
    const selects = document.querySelectorAll('.custom-select');

    // Закрытие выпадающего списка
    function closeSelect(select) {
        select.classList.remove('open');

        const trigger = select.querySelector('.custom-select-trigger');
        trigger.setAttribute('aria-expanded', 'false');
    }

    // Изменение плейсхолдера поля клиента
    function updatePlaceholder(select, value) {
        const targetId = select.dataset.placeholderTarget;

        // Если список не связан с другим полем, ничего не делаем
        if (!targetId) return;

        const input = document.getElementById(targetId);
        if (!input) return;

        if (value === 'individual') {
            input.placeholder = 'ФИО';
        } else if (value === 'legal' || value === 'legal_entity') {
            input.placeholder = 'Название организации';
        } else {
            input.placeholder = 'ФИО';
        }
    }

    // Настраиваем каждый список
    selects.forEach(function (select) {

        const trigger = select.querySelector('.custom-select-trigger');
        const label = select.querySelector('.custom-select-label');
        const hiddenInput = select.querySelector('.custom-select-value');
        const options = select.querySelectorAll('.custom-select-option');

        // Восстанавливаем отображение ранее выбранного значения
        if (hiddenInput.value) {
            select.classList.add('has-value');

            options.forEach(function (option) {
                if (option.dataset.value === hiddenInput.value) {
                    label.textContent = option.textContent.trim();
                }
            });
        }

        updatePlaceholder(select, hiddenInput.value);

        // Открытие и закрытие по нажатию
        trigger.addEventListener('click', function () {

            const wasOpen = select.classList.contains('open');

            // Закрываем остальные списки
            selects.forEach(closeSelect);

            if (!wasOpen) {
                select.classList.add('open');
                trigger.setAttribute('aria-expanded', 'true');
            }
        });

        // Выбор варианта
        options.forEach(function (option) {

            option.addEventListener('click', function () {

                const value = option.dataset.value;
                const text = option.textContent.trim();

                // Запоминаем предыдущее значение
                const previousValue = hiddenInput.value;
                const previousLabel = label.textContent.trim();

                // Сохраняем выбранное значение
                hiddenInput.value = value;

                // Отображаем выбранный вариант
                label.textContent = text;

                select.classList.add('has-value');

                // Обновляем связанное поле при необходимости
                updatePlaceholder(select, value);

                closeSelect(select);
                trigger.focus();

                // Сообщаем другим скриптам об изменении значения
                select.dispatchEvent(new CustomEvent("custom-select:change", {
                    bubbles: true,
                    detail: {
                        value: value,
                        previousValue: previousValue,
                        previousLabel: previousLabel
                    }
                }));
            });

        });

    });

    // Закрываем списки при нажатии вне компонента
    document.addEventListener('click', function (event) {

        selects.forEach(function (select) {
            if (!select.contains(event.target)) {
                closeSelect(select);
            }
        });

    });

    // Закрываем списки клавишей Escape
    document.addEventListener('keydown', function (event) {

        if (event.key === 'Escape') {
            selects.forEach(closeSelect);
        }

    });

});