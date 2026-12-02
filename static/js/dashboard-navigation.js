(() => {
    const initialiseNavigation = (shell) => {
        const toggles = Array.from(shell.querySelectorAll("[data-dashboard-menu-toggle]"));
        const closeButton = shell.querySelector("[data-dashboard-menu-close]");
        const navigation = shell.querySelector(".app-dashboard__sidebar");

        if (!toggles.length || !closeButton || !navigation) {
            return;
        }

        let previouslyFocused = null;
        const focusableSelector = "a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex='-1'])";

        const closeMenu = (restoreFocus = true) => {
            shell.classList.remove("app-dashboard--menu-open");
            document.body.classList.remove("ui-navigation-locked");
            toggles.forEach((button) => {
                button.setAttribute("aria-expanded", "false");
                button.setAttribute("aria-label", button.closest(".app-dashboard-mobile-nav") ? "Ouvrir le menu complet" : "Ouvrir le menu");
            });
            if (restoreFocus && previouslyFocused) {
                previouslyFocused.focus();
            }
        };
        const openMenu = () => {
            previouslyFocused = document.activeElement;
            shell.classList.add("app-dashboard--menu-open");
            document.body.classList.add("ui-navigation-locked");
            toggles.forEach((button) => {
                button.setAttribute("aria-expanded", "true");
                button.setAttribute("aria-label", "Fermer le menu");
            });
            const firstFocusable = navigation.querySelector(focusableSelector);
            if (firstFocusable) {
                window.setTimeout(() => firstFocusable.focus(), 0);
            }
        };

        shell.classList.add("app-dashboard--navigation-ready");
        toggles.forEach((button) => {
            button.addEventListener("click", () => {
                if (shell.classList.contains("app-dashboard--menu-open")) {
                    closeMenu();
                } else {
                    openMenu();
                }
            });
        });
        closeButton.addEventListener("click", closeMenu);
        navigation.addEventListener("click", (event) => {
            if (event.target.closest("a")) {
                closeMenu(false);
            }
        });
        document.addEventListener("keydown", (event) => {
            if (event.key === "Escape") {
                closeMenu();
            }

            if (event.key === "Tab" && shell.classList.contains("app-dashboard--menu-open")) {
                const focusable = Array.from(navigation.querySelectorAll(focusableSelector));
                if (!focusable.length) return;
                const first = focusable[0];
                const last = focusable[focusable.length - 1];
                if (event.shiftKey && document.activeElement === first) {
                    event.preventDefault();
                    last.focus();
                } else if (!event.shiftKey && document.activeElement === last) {
                    event.preventDefault();
                    first.focus();
                }
            }
        });

        const desktop = window.matchMedia("(min-width: 992px)");
        const handleViewportChange = (event) => {
            if (event.matches) {
                closeMenu(false);
            }
        };
        if (desktop.addEventListener) {
            desktop.addEventListener("change", handleViewportChange);
        } else {
            desktop.addListener(handleViewportChange);
        }
    };

    document.querySelectorAll("[data-dashboard-shell]").forEach(
        initialiseNavigation,
    );

    document.querySelectorAll("[data-dashboard-auto-refresh]").forEach((dashboard) => {
        const delai = Number.parseInt(
            dashboard.dataset.dashboardAutoRefresh,
            10,
        );
        if (!Number.isFinite(delai) || delai < 5000) return;

        const actualiser = () => {
            if (document.visibilityState === "visible") {
                window.location.reload();
            }
        };

        window.setInterval(actualiser, delai);
    });
})();
