(() => {
    const initialiseLogin = () => {
        const form = document.querySelector("[data-auth-login]");
        if (!form) return;

        const username = form.querySelector("#id_username");
        const password = form.querySelector("#id_password");
        const toggle = form.querySelector("#password-toggle");

        const clearCredentials = () => {
            if (username) username.value = "";
            if (password) {
                password.value = "";
                password.type = "password";
            }
            if (toggle) {
                const icon = toggle.querySelector("i");
                if (icon) icon.className = "bi bi-eye";
                toggle.setAttribute("aria-label", "Afficher le mot de passe");
            }
        };

        if (form.dataset.clearCredentials === "true") {
            clearCredentials();
            window.addEventListener("pageshow", clearCredentials);
            window.setTimeout(clearCredentials, 50);
            window.setTimeout(clearCredentials, 250);
        }

        if (!password || !toggle) return;
        toggle.addEventListener("click", () => {
            const icon = toggle.querySelector("i");
            const reveal = password.type === "password";
            password.type = reveal ? "text" : "password";
            if (icon) icon.className = reveal ? "bi bi-eye-slash" : "bi bi-eye";
            toggle.setAttribute("aria-label", reveal ? "Masquer le mot de passe" : "Afficher le mot de passe");
        });
    };

    document.addEventListener("DOMContentLoaded", initialiseLogin);
})();
