let salesChart, productChart, forecastChart, segmentChart;

const $ = (id) => document.getElementById(id);

function formatNumber(value) {
    return new Intl.NumberFormat("en-IN", {
        maximumFractionDigits: 0
    }).format(value || 0);
}

function formatMoney(value) {
    return "₹" + formatNumber(value);
}

function destroyChart(chart) {
    if (chart) chart.destroy();
}

function showError(message) {
    $("errorBox").textContent = message;
    $("errorBox").classList.remove("hidden");
}

function hideError() {
    $("errorBox").classList.add("hidden");
}

function setEmpty(id, show) {
    $(id).classList.toggle("hidden", !show);
}

function chartDefaults() {
    return {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
            legend: { display: false }
        }
    };
}

function renderSalesChart(data) {
    destroyChart(salesChart);
    const canvas = $("salesChart");
    const hasData = data.monthly && data.monthly.length > 0;
    setEmpty("salesEmpty", !hasData);
    canvas.style.display = hasData ? "block" : "none";
    if (!hasData) return;

    salesChart = new Chart(canvas, {
        type: "line",
        data: {
            labels: data.monthly.map(x => x.label),
            datasets: [{
                label: "Revenue",
                data: data.monthly.map(x => x.value),
                tension: 0.35,
                fill: true
            }]
        },
        options: {
            ...chartDefaults(),
            scales: {
                y: { ticks: { callback: v => "₹" + formatNumber(v) } }
            }
        }
    });
}

function renderProductChart(data) {
    destroyChart(productChart);
    const canvas = $("productChart");
    const hasData = data.products && data.products.length > 0;
    setEmpty("productEmpty", !hasData);
    canvas.style.display = hasData ? "block" : "none";
    if (!hasData) return;

    productChart = new Chart(canvas, {
        type: "bar",
        data: {
            labels: data.products.map(x => x.label),
            datasets: [{
                label: "Revenue",
                data: data.products.map(x => x.value)
            }]
        },
        options: {
            ...chartDefaults(),
            indexAxis: "y",
            scales: {
                x: { ticks: { callback: v => "₹" + formatNumber(v) } }
            }
        }
    });
}

function renderForecastChart(data) {
    destroyChart(forecastChart);
    const canvas = $("forecastChart");
    const hasData = data.forecast && data.forecast.length > 0;
    setEmpty("forecastEmpty", !hasData);
    canvas.style.display = hasData ? "block" : "none";
    if (!hasData) return;

    const history = data.monthly || [];
    const labels = [...history.map(x => x.label), ...data.forecast.map(x => x.label)];
    const historyValues = history.map(x => x.value);
    const forecastValues = new Array(Math.max(history.length - 1, 0)).fill(null)
        .concat(history.length ? [history[history.length - 1].value] : [])
        .concat(data.forecast.map(x => x.value));

    forecastChart = new Chart(canvas, {
        type: "line",
        data: {
            labels,
            datasets: [
                {
                    label: "Historical",
                    data: [...historyValues, ...new Array(data.forecast.length).fill(null)],
                    tension: 0.3,
                    fill: false
                },
                {
                    label: "Forecast",
                    data: forecastValues,
                    borderDash: [7, 5],
                    tension: 0.3,
                    fill: false
                }
            ]
        },
        options: {
            ...chartDefaults(),
            plugins: { legend: { display: true } },
            scales: {
                y: { ticks: { callback: v => "₹" + formatNumber(v) } }
            }
        }
    });
}

function renderSegments(data) {
    destroyChart(segmentChart);
    const canvas = $("segmentChart");
    const hasData = data.segments && data.segments.length > 0;
    setEmpty("segmentEmpty", !hasData);
    canvas.style.display = hasData ? "block" : "none";
    if (!hasData) return;

    segmentChart = new Chart(canvas, {
        type: "doughnut",
        data: {
            labels: data.segments.map(x => x.label),
            datasets: [{ data: data.segments.map(x => x.value) }]
        },
        options: {
            ...chartDefaults(),
            cutout: "62%",
            plugins: { legend: { display: true, position: "bottom" } }
        }
    });
}

function renderInventory(data) {
    const target = $("inventoryTable");
    if (!data.inventory || !data.inventory.length) {
        target.innerHTML = '<div class="empty">Upload data containing Product and Stock/Inventory columns to see inventory insights.</div>';
        return;
    }

    target.innerHTML = `
        <table>
            <thead>
                <tr>
                    <th>Product</th>
                    <th>Current Stock</th>
                    <th>Recent Demand</th>
                    <th>Estimated Days</th>
                </tr>
            </thead>
            <tbody>
                ${data.inventory.map(item => `
                    <tr>
                        <td><strong>${escapeHtml(item.product)}</strong></td>
                        <td>${formatNumber(item.stock)}</td>
                        <td>${formatNumber(item.demand)}</td>
                        <td>${item.days_estimate == null ? "—" : item.days_estimate + " days"}</td>
                    </tr>
                `).join("")}
            </tbody>
        </table>
    `;
}

function renderInsights(data) {
    const target = $("insightsList");
    if (!data.insights || !data.insights.length) {
        target.innerHTML = '<div class="empty">No insights available.</div>';
        return;
    }

    target.innerHTML = data.insights.map(item => `
        <article class="insight ${item.type}">
            <h4>${escapeHtml(item.title)}</h4>
            <p>${escapeHtml(item.text)}</p>
        </article>
    `).join("");
}

function renderDetected(data) {
    const names = {
        date: "Date",
        sales: "Sales / Revenue",
        quantity: "Quantity",
        product: "Product",
        customer: "Customer",
        profit: "Profit",
        stock: "Stock / Inventory"
    };

    $("columnsDetected").innerHTML = Object.entries(names).map(([key, label]) => {
        const value = data.columns_detected[key] || "Not detected";
        return `
            <div class="detected">
                <span>${label}</span>
                <strong>${escapeHtml(value)}</strong>
            </div>
        `;
    }).join("");

    $("warnings").innerHTML = (data.warnings || []).map(w =>
        `<div class="warning-item">⚠ ${escapeHtml(w)}</div>`
    ).join("");
}

function escapeHtml(value) {
    return String(value)
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#039;");
}

function renderDashboard(data) {
    $("filenameBadge").textContent = data.filename || "Dataset loaded";
    $("revenue").textContent = formatMoney(data.kpis.revenue);

    $("profit").textContent = data.kpis.profit == null
        ? "—"
        : formatMoney(data.kpis.profit);

    $("orders").textContent = formatNumber(data.kpis.orders);
    $("customers").textContent = formatNumber(data.kpis.customers);
    $("quality").textContent = data.quality + "%";

    renderSalesChart(data);
    renderProductChart(data);
    renderForecastChart(data);
    renderSegments(data);
    renderInventory(data);
    renderInsights(data);
    renderDetected(data);
}

async function uploadFile(file) {
    hideError();
    $("loading").classList.remove("hidden");
    $("fileStatus").textContent = `Processing ${file.name}...`;

    const formData = new FormData();
    formData.append("file", file);

    try {
        const response = await fetch("/api/upload", {
            method: "POST",
            body: formData
        });

        const data = await response.json();

        if (!response.ok || !data.success) {
            throw new Error(data.error || "Upload failed.");
        }

        renderDashboard(data);
        $("fileStatus").textContent = `${file.name} processed successfully`;
        $("dashboard").scrollIntoView({ behavior: "smooth" });
    } catch (error) {
        showError(error.message);
        $("fileStatus").textContent = "Upload failed";
    } finally {
        $("loading").classList.add("hidden");
    }
}

$("chooseFile").addEventListener("click", () => $("fileInput").click());

$("fileInput").addEventListener("change", (event) => {
    const file = event.target.files[0];
    if (file) uploadFile(file);
});
