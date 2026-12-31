/* Client-side Dribbble-inspired charts, search filter, status tabs, and 50/30/20 calculator */

function setupHiDpiCanvas(canvas, defaultWidth, logicalHeight) {
    const parentW = canvas.parentElement ? canvas.parentElement.clientWidth : defaultWidth;
    const logicalWidth = Math.max(240, Math.floor(parentW || defaultWidth));
    const ratio = window.devicePixelRatio || 1;
    canvas.width = logicalWidth * ratio;
    canvas.height = logicalHeight * ratio;
    canvas.style.width = logicalWidth + "px";
    canvas.style.height = logicalHeight + "px";
    const ctx = canvas.getContext("2d");
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    return { ctx: ctx, w: logicalWidth, h: logicalHeight };
}

function fillRoundRect(ctx, x, y, w, h, r) {
    if (w <= 0 || h <= 0) return;
    const radius = Math.min(r, w / 2, h / 2);
    ctx.beginPath();
    ctx.moveTo(x + radius, y);
    ctx.arcTo(x + w, y, x + w, y + h, radius);
    ctx.arcTo(x + w, y + h, x, y + h, radius);
    ctx.arcTo(x, y + h, x, y, radius);
    ctx.arcTo(x, y, x + w, y, radius);
    ctx.closePath();
    ctx.fill();
}

function strokeRoundRect(ctx, x, y, w, h, r) {
    if (w <= 0 || h <= 0) return;
    const radius = Math.min(r, w / 2, h / 2);
    ctx.beginPath();
    ctx.moveTo(x + radius, y);
    ctx.arcTo(x + w, y, x + w, y + h, radius);
    ctx.arcTo(x + w, y + h, x, y + h, radius);
    ctx.arcTo(x, y + h, x, y, radius);
    ctx.arcTo(x, y, x + w, y, radius);
    ctx.closePath();
    ctx.stroke();
}

/* Segmented stacked rounded bars on the pink-magenta gradient card */
function drawCategorySegmentedChart(summary) {
    const canvas = document.getElementById("categoryChart");
    if (!canvas) return;

    const sized = setupHiDpiCanvas(canvas, 560, 215);
    const ctx = sized.ctx;
    const w = sized.w;
    const h = sized.h;
    ctx.clearRect(0, 0, w, h);

    const rows = summary.categories || [];
    if (rows.length === 0) {
        ctx.fillStyle = "rgba(255, 255, 255, 0.85)";
        ctx.font = "13px DM Sans, system-ui, sans-serif";
        ctx.fillText("No category data for this month yet.", 12, 110);
        return;
    }

    const compact = w < 440;
    const shortLabels = compact
        ? {
              Food: "Food",
              Housing: "Hous",
              Utilities: "Util",
              Transport: "Tran",
              Healthcare: "Hlth",
              Education: "Edu",
              Personal: "Pers",
              Miscellaneous: "Misc"
          }
        : {
              Food: "Food",
              Housing: "Housing",
              Utilities: "Util.",
              Transport: "Transp.",
              Healthcare: "Health",
              Education: "Edu.",
              Personal: "Person.",
              Miscellaneous: "Misc."
          };

    function formatShortAmt(val) {
        if (!compact) return Math.round(val).toLocaleString("en-IN");
        if (val >= 1000) {
            const k = val / 1000;
            return (k % 1 === 0 ? k.toFixed(0) : k.toFixed(1)) + "k";
        }
        return Math.round(val).toString();
    }

    let maxVal = 1000;
    for (const r of rows) {
        if (r.planned > maxVal) maxVal = r.planned;
        if (r.spent > maxVal) maxVal = r.spent;
    }

    const padX = compact ? 4 : 8;
    const topSpace = 24;
    const bottomSpace = 26;
    const plotH = h - topSpace - bottomSpace;
    const colW = (w - padX * 2) / rows.length;
    const barW = Math.min(48, Math.max(16, colW - (compact ? 10 : 14)));

    rows.forEach((r, idx) => {
        const cx = padX + colW * idx + colW / 2;
        const bx = cx - barW / 2;

        // Soft translucent cap box representing planned limit
        const capH = r.planned > 0 ? Math.max(16, (r.planned / maxVal) * plotH) : 0;
        if (capH > 0) {
            ctx.strokeStyle = "rgba(255, 255, 255, 0.35)";
            ctx.lineWidth = 1.25;
            strokeRoundRect(ctx, bx, topSpace + plotH - capH, barW, capH, 9);
        }

        // Stacked rounded rectangular segments for spent amount
        const totalSpentH = r.spent > 0 ? Math.max(14, (r.spent / maxVal) * plotH) : 0;
        if (totalSpentH > 0) {
            const segments = r.spent >= 3000 ? 4 : 3;
            const gap = 3;
            const segH = Math.max(4, (totalSpentH - gap * (segments - 1)) / segments);
            const opacities = r.status === "OVER BUDGET"
                ? [0.98, 0.85, 0.68, 0.52]
                : [0.96, 0.62, 0.42, 0.28];

            let currentBottom = topSpace + plotH;
            for (let s = 0; s < segments; s++) {
                const sy = currentBottom - segH;
                ctx.fillStyle = "rgba(255, 255, 255, " + opacities[s % opacities.length] + ")";
                fillRoundRect(ctx, bx, sy, barW, segH, 6);
                currentBottom = sy - gap;
            }
        }

        // Spent amount cleanly above the taller of planned/spent
        const topBarH = Math.max(capH, totalSpentH);
        const labelY = Math.max(14, topSpace + plotH - topBarH - 6);
        ctx.fillStyle = "rgba(255, 255, 255, 0.94)";
        ctx.font = (compact ? "500 9.5px" : "500 11px") + " DM Sans, system-ui, sans-serif";
        ctx.textAlign = "center";
        ctx.textBaseline = "bottom";
        ctx.fillText(formatShortAmt(r.spent), cx, labelY);

        // Category label cleanly underneath each bar
        ctx.fillStyle = "rgba(255, 255, 255, 0.88)";
        ctx.font = (compact ? "500 9.5px" : "500 11px") + " DM Sans, system-ui, sans-serif";
        ctx.textBaseline = "top";
        ctx.fillText(shortLabels[r.category] || r.category, cx, topSpace + plotH + 7);
    });
}

/* Smooth curved white line + floating tooltip pill on the dark plum card */
function drawSavingsCurveChart(summary) {
    const canvas = document.getElementById("splitChart");
    if (!canvas) return;

    const sized = setupHiDpiCanvas(canvas, 300, 165);
    const ctx = sized.ctx;
    const w = sized.w;
    const h = sized.h;
    ctx.clearRect(0, 0, w, h);

    const income = Number(summary.total_income || 0);
    const expenses = Number(summary.total_expenses || 0);
    const savRate = Number(summary.savings_rate_pct || 0);

    const cats = summary.categories || [];
    const baseOffsets = [0.62, 0.30, 0.42, 0.72, 0.56, 0.64];
    const pts = [];
    const count = 6;
    for (let i = 0; i < count; i++) {
        const x = (w / (count - 1)) * i;
        let ratio = baseOffsets[i];
        if (cats[i]) {
            const util = Math.min(120, Math.max(20, cats[i].utilization_pct || 50));
            ratio = (baseOffsets[i] * 0.55) + ((120 - util) / 100) * 0.45;
        }
        pts.push({ x: x, y: 42 + ratio * 84 });
    }

    ctx.beginPath();
    ctx.moveTo(pts[0].x, pts[0].y);
    for (let i = 0; i < pts.length - 1; i++) {
        const midX = (pts[i].x + pts[i + 1].x) / 2;
        const midY = (pts[i].y + pts[i + 1].y) / 2;
        ctx.quadraticCurveTo(pts[i].x, pts[i].y, midX, midY);
    }
    ctx.lineTo(pts[pts.length - 1].x, pts[pts.length - 1].y);
    ctx.strokeStyle = "rgba(255, 255, 255, 0.9)";
    ctx.lineWidth = 2;
    ctx.stroke();

    const focusPt = pts[3];
    ctx.beginPath();
    ctx.arc(focusPt.x, focusPt.y, 4.5, 0, Math.PI * 2);
    ctx.fillStyle = "#FFFFFF";
    ctx.fill();

    const badgeText = income > 0 ? savRate.toFixed(1) + "% saved" : "Rs. " + expenses.toFixed(0);
    ctx.font = "600 12px DM Sans, system-ui, sans-serif";
    const textW = ctx.measureText(badgeText).width;
    const pillW = textW + 24;
    const pillH = 28;
    const pillX = Math.min(w - pillW - 10, Math.max(10, focusPt.x - pillW / 2));
    const pillY = Math.max(6, focusPt.y - pillH - 14);

    ctx.fillStyle = "#FFFFFF";
    fillRoundRect(ctx, pillX, pillY, pillW, pillH, 10);

    ctx.beginPath();
    ctx.moveTo(focusPt.x - 5, pillY + pillH);
    ctx.lineTo(focusPt.x + 5, pillY + pillH);
    ctx.lineTo(focusPt.x, pillY + pillH + 5);
    ctx.closePath();
    ctx.fill();

    ctx.fillStyle = "#18181B";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(badgeText, pillX + pillW / 2, pillY + pillH / 2 + 0.5);
}

window.renderBudgetCharts = function (summary) {
    window._lastBudgetSummary = summary;
    drawCategorySegmentedChart(summary);
    drawSavingsCurveChart(summary);
};

window.addEventListener("resize", function () {
    if (window._lastBudgetSummary) {
        drawCategorySegmentedChart(window._lastBudgetSummary);
        drawSavingsCurveChart(window._lastBudgetSummary);
    }
});

document.addEventListener("DOMContentLoaded", function () {
    // 50/30/20 Calculator on Literacy Page
    const incomeInput = document.getElementById("calc-income");
    if (incomeInput) {
        function updateSplit() {
            const val = parseFloat(incomeInput.value);
            const income = isNaN(val) || val < 0 ? 0 : val;
            document.getElementById("calc-needs").textContent = "Rs. " + (income * 0.5).toFixed(2);
            document.getElementById("calc-wants").textContent = "Rs. " + (income * 0.3).toFixed(2);
            document.getElementById("calc-savings").textContent = "Rs. " + (income * 0.2).toFixed(2);
        }
        incomeInput.addEventListener("input", updateSplit);
        updateSplit();
    }

    // Segmented Filter Tabs on Dashboard Table
    const tabs = document.querySelectorAll("[data-filter-group]");
    let activeStatusFilter = "all";
    let searchTerm = "";

    function applyTableFilters() {
        const rows = document.querySelectorAll("table.fleet-table tbody tr");
        rows.forEach((row) => {
            const text = (row.textContent || "").toLowerCase();
            const rowGroup = row.getAttribute("data-status-group") || "all";
            const matchesSearch = !searchTerm || text.includes(searchTerm);
            const matchesTab =
                activeStatusFilter === "all" ||
                !row.hasAttribute("data-status-group") ||
                rowGroup === activeStatusFilter;
            row.style.display = matchesSearch && matchesTab ? "" : "none";
        });
    }

    tabs.forEach((btn) => {
        btn.addEventListener("click", function () {
            tabs.forEach((t) => t.classList.remove("active"));
            btn.classList.add("active");
            activeStatusFilter = btn.getAttribute("data-filter-group") || "all";
            applyTableFilters();
        });
    });

    // Global Search Pill live table filter
    const searchInput = document.getElementById("global-search");
    if (searchInput) {
        searchInput.addEventListener("input", function () {
            searchTerm = searchInput.value.trim().toLowerCase();
            applyTableFilters();
        });
    }
});
