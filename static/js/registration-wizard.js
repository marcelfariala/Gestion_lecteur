(() => {
    const initialisePasswordToggles = (root) => {
        root.querySelectorAll("[data-password-toggle]").forEach((button) => {
            const input = document.getElementById(button.dataset.passwordToggle);
            if (!input) return;

            button.addEventListener("click", () => {
                const reveal = input.type === "password";
                const icon = button.querySelector("i");
                input.type = reveal ? "text" : "password";
                if (icon) icon.className = reveal ? "bi bi-eye-slash" : "bi bi-eye";
                button.setAttribute(
                    "aria-label",
                    reveal ? "Masquer le mot de passe" : "Afficher le mot de passe",
                );
            });
        });
    };

    const initialisePhotoPreview = (root) => {
        const input = root.querySelector("#id_photo");
        const preview = root.querySelector("#photo-preview");
        const placeholder = root.querySelector("#photo-placeholder");
        if (!input || !preview || !placeholder) return;

        let objectUrl = null;
        input.addEventListener("change", () => {
            if (objectUrl) URL.revokeObjectURL(objectUrl);
            const file = input.files?.[0];
            if (!file) {
                objectUrl = null;
                preview.hidden = true;
                preview.removeAttribute("src");
                placeholder.hidden = false;
                return;
            }

            objectUrl = URL.createObjectURL(file);
            preview.src = objectUrl;
            preview.hidden = false;
            placeholder.hidden = true;
        });
    };

    const initialiseCandidateFields = (root) => {
        const alreadyReader = root.querySelector("#id_deja_lecteur");
        const letter = root.querySelector("#lettre-confirmation-wrapper");
        if (!alreadyReader || !letter) return;

        const updateLetter = () => {
            letter.hidden = !alreadyReader.checked;
        };
        alreadyReader.addEventListener("change", updateLetter);
        updateLetter();
    };

    const initialiseWizard = (form) => {
        const container = form.closest(".reader-registration__form-area");
        const panels = Array.from(form.querySelectorAll("[data-wizard-panel]"));
        const progressButtons = Array.from(container?.querySelectorAll("[data-wizard-step]") || []);
        const previous = form.querySelector("[data-wizard-previous]");
        const next = form.querySelector("[data-wizard-next]");
        const currentOutput = form.querySelector("[data-wizard-current]");
        const nameOutput = form.querySelector("[data-wizard-current-name]");
        if (!container || panels.length < 2 || progressButtons.length !== panels.length || !previous || !next) return;

        const errorPanel = panels.findIndex((panel) => panel.querySelector(".errorlist"));
        let current = errorPanel >= 0 ? errorPanel : 0;
        let furthest = current;

        const isUsableControl = (control, panel) => {
            if (control.disabled || control.type === "hidden") return false;
            const hiddenAncestor = control.closest("[hidden]");
            return !hiddenAncestor || hiddenAncestor === panel;
        };

        const validatePanel = (panel) => {
            const controls = Array.from(panel.querySelectorAll("input, select, textarea"));
            const invalid = controls.find(
                (control) => isUsableControl(control, panel) && !control.checkValidity(),
            );
            if (!invalid) return true;

            invalid.reportValidity();
            invalid.focus({ preventScroll: true });
            invalid.scrollIntoView({ behavior: "smooth", block: "center" });
            return false;
        };

        const showPanel = (index, focusHeading = true) => {
            current = Math.max(0, Math.min(index, panels.length - 1));
            furthest = Math.max(furthest, current);

            panels.forEach((panel, panelIndex) => {
                const active = panelIndex === current;
                panel.hidden = !active;
                panel.setAttribute("aria-hidden", String(!active));
            });

            progressButtons.forEach((button, buttonIndex) => {
                const active = buttonIndex === current;
                button.classList.toggle("reader-registration__progress-item--active", active);
                button.classList.toggle("reader-registration__progress-item--complete", buttonIndex < furthest && !active);
                button.toggleAttribute("disabled", buttonIndex > furthest);
                if (active) button.setAttribute("aria-current", "step");
                else button.removeAttribute("aria-current");
            });

            previous.hidden = current === 0;
            next.hidden = current === panels.length - 1;
            if (currentOutput) currentOutput.textContent = String(current + 1);
            if (nameOutput) nameOutput.textContent = panels[current].dataset.wizardName || "";
            form.dataset.currentStep = String(current + 1);

            if (focusHeading) {
                const heading = panels[current].querySelector("h2");
                if (heading) {
                    heading.setAttribute("tabindex", "-1");
                    heading.focus({ preventScroll: true });
                }
                panels[current].scrollIntoView({ behavior: "smooth", block: "start" });
            }
        };

        const goTo = (target) => {
            if (target === current) return;
            if (target < current) {
                showPanel(target);
                return;
            }

            for (let index = current; index < target; index += 1) {
                if (!validatePanel(panels[index])) {
                    showPanel(index, false);
                    return;
                }
            }
            showPanel(target);
        };

        previous.addEventListener("click", () => goTo(current - 1));
        next.addEventListener("click", () => goTo(current + 1));
        progressButtons.forEach((button, index) => {
            button.addEventListener("click", () => goTo(index));
        });

        form.addEventListener("submit", (event) => {
            if (current < panels.length - 1) {
                event.preventDefault();
                goTo(current + 1);
                return;
            }
            if (!validatePanel(panels[current])) event.preventDefault();
        });

        form.classList.add("registration-wizard--ready");
        showPanel(current, false);
    };

    document.addEventListener("DOMContentLoaded", () => {
        document.querySelectorAll("[data-registration-wizard]").forEach((form) => {
            initialisePasswordToggles(form);
            initialisePhotoPreview(form);
            initialiseCandidateFields(form);
            initialiseWizard(form);
        });
    });
})();
