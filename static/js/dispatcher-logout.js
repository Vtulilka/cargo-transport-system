document.addEventListener('DOMContentLoaded', function () {
    const form = document.getElementById('dispatcher-logout-form');

    if (!form) return;

    form.addEventListener('submit', async function (event) {
        event.preventDefault();

        const button = form.querySelector('button');
        button.disabled = true;

        try {
            const response = await fetch(form.action, {
                method: 'POST',
                body: new FormData(form),
                credentials: 'same-origin'
            });

            if (!response.ok) {
                throw new Error('Ошибка выхода');
            }

            const data = await response.json();

            if (data.success) {
                window.location.href = form.dataset.redirectUrl;
            } else {
                throw new Error('Выход не подтверждён');
            }

        } catch (error) {
            alert('Не удалось выйти из системы');
            button.disabled = false;
        }
    });
});