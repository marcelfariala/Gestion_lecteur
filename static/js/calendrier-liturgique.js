(() => {
    "use strict";

    const initialiser = () => {
        const panneau = document.getElementById("app-liturgical-preview");
        const champDate = document.getElementById("id_date_messe");
        if (!panneau || !champDate) {
            return;
        }

        const url = panneau.dataset.url;
        const etats = new Map(
            Array.from(panneau.querySelectorAll("[data-liturgical-state]")).map(
                (element) => [element.dataset.liturgicalState, element]
            )
        );
        const couleur = panneau.querySelector("#app-liturgical-color");
        const nom = panneau.querySelector("[data-liturgical-name]");
        const rang = panneau.querySelector("[data-liturgical-rank]");
        const temps = panneau.querySelector("[data-liturgical-season]");
        const cycle = panneau.querySelector("[data-liturgical-cycle]");
        const type = panneau.querySelector("[data-liturgical-type]");
        const lectures = panneau.querySelector("[data-liturgical-readings]");
        const messageVide = panneau.querySelector(
            "[data-liturgical-empty-message]"
        );
        const lienSource = panneau.querySelector("[data-liturgical-source]");
        let requeteActive = null;

        const afficherEtat = (etat) => {
            etats.forEach((element, cle) => {
                element.hidden = cle !== etat;
            });
            panneau.setAttribute(
                "aria-busy",
                etat === "loading" ? "true" : "false"
            );
            if (etat !== "content") {
                couleur.hidden = true;
            }
        };

        const creerLecture = (lecture) => {
            const article = document.createElement("article");
            article.className = "app-liturgical-preview__reading";

            const entete = document.createElement("div");
            const ordre = document.createElement("span");
            ordre.textContent = String(lecture.ordre);
            const titre = document.createElement("h4");
            titre.textContent = lecture.libelle;
            entete.append(ordre, titre);

            const reference = document.createElement("p");
            reference.textContent = lecture.reference_biblique;
            article.append(entete, reference);

            if (lecture.livre_biblique) {
                const livre = document.createElement("small");
                livre.textContent = lecture.livre_biblique;
                article.append(livre);
            }

            if (lecture.texte_lecture) {
                const details = document.createElement("details");
                const resume = document.createElement("summary");
                resume.textContent = "Afficher le texte";
                const texteLecture = document.createElement("p");
                texteLecture.className =
                    "app-liturgical-preview__reading-text";
                texteLecture.textContent = lecture.texte_lecture;
                details.append(resume, texteLecture);
                article.append(details);
            }

            return article;
        };

        const afficherDonnees = (donnees) => {
            const celebration = donnees.celebration;
            nom.textContent = celebration.nom;
            rang.textContent = celebration.rang;
            temps.textContent = celebration.temps_liturgique;
            cycle.textContent = celebration.cycle;
            type.textContent = celebration.type;

            couleur.className = "app-liturgical-preview__color";
            couleur.classList.add(
                `app-liturgical-preview__color--${celebration.couleur_code.toLowerCase()}`
            );
            couleur.textContent = celebration.couleur;
            couleur.hidden = false;

            lectures.replaceChildren(
                ...donnees.lectures.map(creerLecture)
            );
            if (!donnees.lectures.length) {
                const information = document.createElement("p");
                information.className =
                    "app-liturgical-preview__no-reading";
                information.textContent =
                    "Aucune lecture n’est encore associée à cette célébration.";
                lectures.append(information);
            }

            lienSource.textContent =
                celebration.source || "Source non renseignée";
            lienSource.removeAttribute("href");
            lienSource.hidden = false;
            if (celebration.reference_source) {
                try {
                    const source = new URL(
                        celebration.reference_source,
                        window.location.origin
                    );
                    if (["http:", "https:"].includes(source.protocol)) {
                        lienSource.href = source.href;
                    }
                } catch (_erreur) {
                    lienSource.removeAttribute("href");
                }
            }
            afficherEtat("content");
        };

        const charger = async () => {
            const date = champDate.value;
            if (requeteActive) {
                requeteActive.abort();
            }
            if (!date) {
                afficherEtat("idle");
                return;
            }

            requeteActive = new AbortController();
            afficherEtat("loading");
            try {
                const reponse = await fetch(
                    `${url}?date=${encodeURIComponent(date)}`,
                    {
                        headers: {Accept: "application/json"},
                        credentials: "same-origin",
                        signal: requeteActive.signal,
                    }
                );
                const donnees = await reponse.json();
                if (!reponse.ok || !donnees.trouve) {
                    messageVide.textContent =
                        donnees.message ||
                        "Les informations liturgiques sont indisponibles.";
                    afficherEtat("empty");
                    return;
                }
                afficherDonnees(donnees);
            } catch (erreur) {
                if (erreur.name === "AbortError") {
                    return;
                }
                messageVide.textContent =
                    "Impossible de charger les lectures pour le moment. " +
                    "Vous pouvez néanmoins enregistrer la messe.";
                afficherEtat("empty");
            }
        };

        champDate.addEventListener("change", charger);
        if (champDate.value) {
            charger();
        } else {
            afficherEtat("idle");
        }
    };

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", initialiser);
    } else {
        initialiser();
    }
})();
