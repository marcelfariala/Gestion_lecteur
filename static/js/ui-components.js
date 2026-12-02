(() => {
    const initialiseToasts = () => {
        if (!window.bootstrap?.Toast) return;

        document.querySelectorAll(".ui-toast").forEach((element) => {
            window.bootstrap.Toast.getOrCreateInstance(element).show();
        });
    };

    const initialiseConfirmations = () => {
        const dialog = document.getElementById("ui-confirm-dialog");
        if (!dialog || !window.bootstrap?.Modal) return;

        const title = dialog.querySelector("#ui-confirm-title");
        const message = dialog.querySelector("#ui-confirm-message");
        const accept = dialog.querySelector("[data-confirm-accept]");
        const modal = window.bootstrap.Modal.getOrCreateInstance(dialog);
        let pendingElement = null;
        let bypassConfirmation = false;
        const tones = ["primary", "success", "warning", "danger"];

        const prepareDialog = (element) => {
            const actionButton = element.matches("form")
                ? element.querySelector("button[type='submit'], input[type='submit']")
                : element;
            let tone = element.dataset.confirmTone || actionButton?.dataset.confirmTone;
            if (!tones.includes(tone)) {
                if (actionButton?.matches(".btn-success, .btn-outline-success")) tone = "success";
                else if (actionButton?.matches(".btn-warning, .btn-outline-warning")) tone = "warning";
                else if (actionButton?.querySelector(".bi-archive")) tone = "warning";
                else if (actionButton?.matches(".btn-primary, .btn-outline-primary")) tone = "primary";
                else tone = "danger";
            }
            title.textContent = element.dataset.confirmTitle || "Confirmer l’action";
            message.textContent = element.dataset.confirm || "Voulez-vous vraiment continuer ?";
            accept.textContent = element.dataset.confirmLabel || "Confirmer";
            dialog.classList.remove(...tones.map((name) => `ui-confirm-modal--${name}`));
            dialog.classList.add(`ui-confirm-modal--${tone}`);
            accept.classList.remove(...tones.map((name) => `btn-${name}`));
            accept.classList.add(`btn-${tone}`);
        };

        const continueAction = () => {
            if (!pendingElement) return;

            const element = pendingElement;
            pendingElement = null;
            bypassConfirmation = true;

            if (element.matches("a[href]")) {
                window.location.assign(element.href);
                return;
            }

            if (element.matches("button, input[type='submit']")) {
                const form = element.form;
                if (form) {
                    if (typeof form.requestSubmit === "function") {
                        form.requestSubmit(element);
                    } else {
                        form.submit();
                    }
                }
                return;
            }

            if (element.matches("form")) {
                if (typeof element.requestSubmit === "function") {
                    element.requestSubmit();
                } else {
                    element.submit();
                }
            }
        };

        document.addEventListener("click", (event) => {
            const trigger = event.target.closest("[data-confirm]");
            if (!trigger || trigger.matches("form") || bypassConfirmation) {
                bypassConfirmation = false;
                return;
            }

            event.preventDefault();
            pendingElement = trigger;
            prepareDialog(trigger);
            modal.show();
        });

        document.addEventListener("submit", (event) => {
            const form = event.target.closest("form[data-confirm]");
            if (!form || bypassConfirmation) {
                bypassConfirmation = false;
                return;
            }

            event.preventDefault();
            if (!form.checkValidity()) {
                const invalid = form.querySelector(":invalid");
                if (invalid) invalid.reportValidity();
                return;
            }
            pendingElement = form;
            prepareDialog(form);
            modal.show();
        });

        accept.addEventListener("click", () => {
            modal.hide();
            continueAction();
        });

        dialog.addEventListener("hidden.bs.modal", () => {
            pendingElement = null;
        });
    };

    const initialiseResponsiveTables = () => {
        document.querySelectorAll(".table-responsive > table").forEach((table) => {
            if (
                table.matches(".app-messes-calendar, [data-responsive-mode='scroll']") ||
                table.closest("[data-responsive-mode='scroll']")
            ) return;

            const headerRows = table.tHead?.rows;
            const headerRow = headerRows?.[headerRows.length - 1];
            if (!headerRow || headerRow.cells.length < 2) return;

            const labels = Array.from(headerRow.cells).map((cell) =>
                cell.textContent.replace(/\s+/g, " ").trim() || "Action",
            );

            table.classList.add("ui-table-cards");
            table.closest(".table-responsive")?.classList.add("ui-table-cards-wrap");

            Array.from(table.tBodies).forEach((body) => {
                Array.from(body.rows).forEach((row) => {
                    Array.from(row.cells).forEach((cell, index) => {
                        if (cell.colSpan > 1) {
                            cell.classList.add("ui-table-cards__wide-cell");
                            return;
                        }
                        if (!cell.hasAttribute("data-label")) {
                            cell.dataset.label = labels[index] || "Information";
                        }
                    });
                });
            });
        });
    };

    const initialiseBusinessForms = () => {
        document.querySelectorAll("main form").forEach((form) => {
            if (form.matches("[data-auth-login], [data-registration-wizard], .app-dashboard__logout, .app-candidate-portal__logout")) return;
            form.classList.add("ui-form-enhanced");
            const method = (form.getAttribute("method") || "get").toLowerCase();
            form.classList.add(method === "get" ? "ui-filter-form" : "ui-business-form");
        });
    };

    const initialiseFiltresAutomatiques = () => {
        document.querySelectorAll("form[method='get'] select").forEach((select) => {
            const form = select.form;
            if (!form || form.matches("[data-financial-report-form]")) return;

            select.addEventListener("change", () => {
                if (typeof form.requestSubmit === "function") {
                    form.requestSubmit();
                } else {
                    form.submit();
                }
            });
        });
    };

    document.addEventListener("DOMContentLoaded", () => {
        initialiseToasts();
        initialiseConfirmations();
        initialiseResponsiveTables();
        initialiseBusinessForms();
        initialiseFiltresAutomatiques();
    });
})();
