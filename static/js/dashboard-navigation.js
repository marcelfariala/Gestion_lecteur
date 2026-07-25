(() => {
    const initialiseNavigation = (shell) => {
        const toggle = shell.querySelector("[data-dashboard-menu-toggle]");
        const closeButton = shell.querySelector("[data-dashboard-menu-close]");
        const navigation = shell.querySelector(".app-dashboard__sidebar");

        if (!toggle || !closeButton || !navigation) {
            return;
        }

        const closeMenu = () => {
            shell.classList.remove("app-dashboard--menu-open");
            toggle.setAttribute("aria-expanded", "false");
            toggle.setAttribute("aria-label", "Ouvrir le menu");
        };
        const openMenu = () => {
            shell.classList.add("app-dashboard--menu-open");
            toggle.setAttribute("aria-expanded", "true");
            toggle.setAttribute("aria-label", "Fermer le menu");
        };

        shell.classList.add("app-dashboard--navigation-ready");
        toggle.addEventListener("click", () => {
            if (shell.classList.contains("app-dashboard--menu-open")) {
                closeMenu();
            } else {
                openMenu();
            }
        });
        closeButton.addEventListener("click", closeMenu);
        navigation.addEventListener("click", (event) => {
            if (event.target.closest("a")) {
                closeMenu();
            }
        });
        document.addEventListener("keydown", (event) => {
            if (event.key === "Escape") {
                closeMenu();
            }
        });

        const desktop = window.matchMedia("(min-width: 992px)");
        const handleViewportChange = (event) => {
            if (event.matches) {
                closeMenu();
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
})();
