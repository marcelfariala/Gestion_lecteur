(() => {
    "use strict";

    const monthsNode = document.getElementById("finance-months");
    const evolutionNode = document.getElementById("finance-evolution");
    if (!monthsNode || !evolutionNode || typeof window.Chart === "undefined") {
        return;
    }

    const months = JSON.parse(monthsNode.textContent);
    const evolution = JSON.parse(evolutionNode.textContent);
    const draw = (elementId, currency) => {
        const canvas = document.getElementById(elementId);
        if (!canvas) {
            return;
        }

        new window.Chart(canvas, {
            type: "bar",
            data: {
                labels: months,
                datasets: [
                    { label: "Cotisations", data: evolution.cotisations[currency], backgroundColor: "#0d6efd" },
                    { label: "Autres recettes", data: evolution.recettes[currency], backgroundColor: "#198754" },
                    { label: "Dépenses", data: evolution.depenses[currency], backgroundColor: "#dc3545" },
                ],
            },
            options: {
                responsive: true,
                plugins: { legend: { position: "bottom" } },
                scales: { x: { stacked: false }, y: { beginAtZero: true } },
            },
        });
    };

    draw("chart-cdf", "CDF");
    draw("chart-usd", "USD");
})();
