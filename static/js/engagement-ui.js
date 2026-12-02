(() => {
    const normalise = (value) => value
        .normalize("NFD")
        .replace(/[\u0300-\u036f]/g, "")
        .toLocaleLowerCase("fr-FR")
        .trim();

    const initialiseLiveSearch = (root) => {
        const input = root.querySelector("[data-live-search-input]");
        const clear = root.querySelector("[data-live-search-clear]");
        const status = root.querySelector("[data-live-search-status]");
        const empty = root.querySelector("[data-live-search-empty]");
        const selector = root.dataset.liveSearchItems;
        if (!input || !selector) return;

        const items = Array.from(root.querySelectorAll(selector));
        const update = () => {
            const query = normalise(input.value);
            let visible = 0;
            items.forEach((item) => {
                const matches = !query || normalise(item.textContent).includes(query);
                item.hidden = !matches;
                if (matches) visible += 1;
            });
            if (status) status.textContent = `${visible} résultat${visible === 1 ? "" : "s"}`;
            if (empty) empty.hidden = visible !== 0;
            if (clear) clear.hidden = !input.value;
            root.classList.toggle("is-search-empty", visible === 0 && Boolean(query));
        };

        input.addEventListener("input", update);
        clear?.addEventListener("click", () => {
            input.value = "";
            input.focus();
            update();
        });
        update();
    };

    const initialiseRecipients = () => {
        const select = document.querySelector("[data-message-recipient-select]");
        const buttons = Array.from(document.querySelectorAll("[data-message-recipient]"));
        if (!select || !buttons.length) return;

        const update = () => {
            buttons.forEach((button) => {
                const selected = button.dataset.messageRecipient === select.value;
                button.classList.toggle("is-selected", selected);
                button.setAttribute("aria-pressed", String(selected));
            });
        };
        buttons.forEach((button) => {
            button.addEventListener("click", () => {
                select.value = button.dataset.messageRecipient;
                select.dispatchEvent(new Event("change", { bubbles: true }));
                select.scrollIntoView({ behavior: "smooth", block: "center" });
            });
        });
        select.addEventListener("change", update);
        update();
    };

    const initialisePhotoPreview = () => {
        document.querySelectorAll("input[type='file'][name='photo']").forEach((input) => {
            let objectUrl = null;
            input.addEventListener("change", () => {
                const file = input.files?.[0];
                if (!file?.type.startsWith("image/")) return;
                if (objectUrl) URL.revokeObjectURL(objectUrl);
                objectUrl = URL.createObjectURL(file);
                const page = input.closest("main") || document;
                page.querySelectorAll(".app-profile__avatar img, .app-candidate-profile__avatar img, .app-candidate-profile__photo-preview img, .app-candidate-documents__hero img").forEach((image) => {
                    image.src = objectUrl;
                });
            });
        });
    };

    const formatDate = (date) => {
        const year = date.getFullYear();
        const month = String(date.getMonth() + 1).padStart(2, "0");
        const day = String(date.getDate()).padStart(2, "0");
        return `${year}-${month}-${day}`;
    };

    const shiftMonth = (date, offset) => {
        const day = date.getDate();
        const shifted = new Date(date.getFullYear(), date.getMonth() + offset, 1, 12);
        const lastDay = new Date(shifted.getFullYear(), shifted.getMonth() + 1, 0).getDate();
        shifted.setDate(Math.min(day, lastDay));
        return shifted;
    };

    const initialiseCalendar = () => {
        const navigation = document.querySelector("[data-calendar-navigation]");
        if (!navigation) return;
        const form = document.querySelector(".app-mass-calendar__filters");
        const dateInput = form?.querySelector("#id_date_reference");
        const viewInput = form?.querySelector("#id_vue");
        const scrollArea = document.querySelector("[data-calendar-scroll]");
        if (!form || !dateInput || !viewInput) return;

        const submitDate = (date) => {
            dateInput.value = formatDate(date);
            form.requestSubmit();
        };

        navigation.querySelectorAll("[data-calendar-shift]").forEach((button) => {
            button.addEventListener("click", () => {
                const offset = Number(button.dataset.calendarShift);
                const current = dateInput.value
                    ? new Date(`${dateInput.value}T12:00:00`)
                    : new Date();
                const shifted = viewInput.value === "semaine"
                    ? new Date(current.getFullYear(), current.getMonth(), current.getDate() + (offset * 7), 12)
                    : shiftMonth(current, offset);
                submitDate(shifted);
            });
        });

        navigation.querySelector("[data-calendar-today]")?.addEventListener("click", () => submitDate(new Date()));

        const today = scrollArea?.querySelector(".app-messes-calendar__today");
        if (today && scrollArea && scrollArea.scrollWidth > scrollArea.clientWidth) {
            window.setTimeout(() => {
                scrollArea.scrollTo({
                    left: Math.max(0, today.offsetLeft - ((scrollArea.clientWidth - today.clientWidth) / 2)),
                    behavior: "smooth",
                });
            }, 120);
        }
    };

    document.addEventListener("DOMContentLoaded", () => {
        document.querySelectorAll("[data-live-search]").forEach(initialiseLiveSearch);
        initialiseRecipients();
        initialisePhotoPreview();
        initialiseCalendar();
    });
})();
