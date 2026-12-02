document.addEventListener("DOMContentLoaded", () => {
    const thread = document.querySelector("[data-message-thread]");
    if (thread) {
        thread.scrollTop = thread.scrollHeight;
    }

    const form = document.querySelector("[data-message-form]");
    if (!form) {
        return;
    }

    const field = form.querySelector("textarea");
    const counter = form.querySelector("[data-message-counter]");
    const submitButton = form.querySelector("[data-message-submit]");

    if (!field || !counter || !submitButton) {
        return;
    }

    const maximum = field.maxLength > 0 ? field.maxLength : 4000;
    const formatNumber = (value) => new Intl.NumberFormat("fr-FR").format(value);

    const updateCounter = () => {
        const length = field.value.length;
        counter.textContent = `${formatNumber(length)} / ${formatNumber(maximum)}`;
        counter.classList.toggle("is-near-limit", length >= maximum * 0.9);
    };

    updateCounter();
    field.addEventListener("input", updateCounter);
    field.addEventListener("keydown", (event) => {
        if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
            event.preventDefault();
            form.requestSubmit();
        }
    });

    form.addEventListener("submit", () => {
        if (!field.value.trim()) {
            return;
        }
        submitButton.disabled = true;
        submitButton.querySelector("span").textContent = "Envoi en cours…";
        submitButton.querySelector("i").className = "spinner-border spinner-border-sm";
    });
});
