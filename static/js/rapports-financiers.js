document.addEventListener("DOMContentLoaded", () => {
    const form = document.querySelector("[data-financial-report-form]");
    if (!form) {
        return;
    }

    const typeField = form.querySelector("[data-report-type]");
    const summary = form.querySelector("[data-report-summary]");
    const conditionalFields = form.querySelectorAll("[data-report-filter]");
    const summaries = {
        mensuel: "Les cotisations du mois en cours seront incluses.",
        annuel: "Toutes les cotisations de l’année en cours seront incluses.",
        retards: "Seules les cotisations non entièrement payées seront incluses.",
        devise: "Les cotisations seront filtrées selon la devise choisie.",
        lecteur: "Le rapport sera limité au lecteur sélectionné.",
    };

    const updateForm = () => {
        const selectedType = typeField.value;
        conditionalFields.forEach((field) => {
            const isActive = field.dataset.reportFilter === selectedType;
            field.classList.toggle("is-active", isActive);
            field.querySelectorAll("select").forEach((select) => {
                select.disabled = !isActive;
            });
        });
        summary.textContent = summaries[selectedType] || "";
    };

    typeField.addEventListener("change", updateForm);
    updateForm();
});
