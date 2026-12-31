/* Client-side monochrome charts and 50/30/20 allocation calculator */

function setupHiDpiCanvas(canvas, logicalWidth, logicalHeight) {
    const ratio = window.devicePixelRatio || 1;
    canvas.width = logicalWidth * ratio;
    canvas.height = logicalHeight * ratio;
    canvas.style.width = logicalWidth + "px";
    canvas.style.height = logicalHeight + "px";
    const ctx = canvas.getContext("2d");
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    return ctx;
}

function drawCategoryBarChart(summary) {
    const canvas = document.getElementById("categoryChart");
    if (!canvas) return;

    const w = 460;
    const h = 240;
    const ctx = setupHiDpiCanvas(canvas, w, h);
    ctx.clearRect(0, 0, w, h);

    const rows = summary.categories || [];
    if (rows.length === 0) {
        ctx.fillStyle = "#555555";
        ctx.font = "13px system-ui, sans-serif";
        ctx.fillText("No category data available for this month.", 20, 120);
        return;
    }

    const padLeft = 52;
    const padRight = 14;
    const padTop = 18;
    const padBottom = 56;
    const plotW = w - padLeft - padRight;
    const plotH = h - padTop - padBottom;

    let maxVal = 1000;
    for (const r of rows) {
        if (r.planned > maxVal) maxVal = r.planned;
        if (r.spent > maxVal) maxVal = r.spent;
    }
    const step = maxVal > 10000 ? 4000 : 1000;
    const yMax = Math.ceil((maxVal * 1.12) / step) * step;

    ctx.strokeStyle = "#e0e0e0";
    ctx.fillStyle = "#555555";
    ctx.font = "11px Consolas, monospace";
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";

    for (let i = 0; i <= 4; i++) {
        const val = (yMax / 4) * i;
        const y = padTop + plotH - (plotH * i) / 4;
        ctx.beginPath();
        ctx.moveTo(padLeft, y);
        ctx.lineTo(w - padRight, y);
        ctx.stroke();
        ctx.fillText(Math.round(val).toString(), padLeft - 6, y);
    }

    // Axes
    ctx.strokeStyle = "#111111";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(padLeft, padTop);
    ctx.lineTo(padLeft, padTop + plotH);
    ctx.lineTo(w - padRight, padTop + plotH);
    ctx.stroke();

    const groupW = plotW / rows.length;
    const barW = Math.min(16, Math.max(8, (groupW - 10) / 2));

    rows.forEach((r, idx) => {
        const centerX = padLeft + groupW * idx + groupW / 2;
        const plannedH = (r.planned / yMax) * plotH;
        const spentH = (r.spent / yMax) * plotH;

        // Planned bar: white fill with crisp black border
        const px = centerX - barW - 1;
        const py = padTop + plotH - plannedH;
        ctx.fillStyle = "#ffffff";
        ctx.strokeStyle = "#111111";
        ctx.lineWidth = 1;
        ctx.fillRect(px, py, barW, plannedH);
        ctx.strokeRect(px, py, barW, plannedH);

        // Spent bar: solid black if over budget, charcoal gray otherwise
        const sx = centerX + 1;
        const sy = padTop + plotH - spentH;
        ctx.fillStyle = r.status === "OVER BUDGET" ? "#000000" : "#666666";
        ctx.fillRect(sx, sy, barW, spentH);

        // Category short label
        ctx.save();
        ctx.translate(centerX, padTop + plotH + 8);
        ctx.rotate(-Math.PI / 5);
        ctx.fillStyle = "#111111";
        ctx.font = "11px system-ui, sans-serif";
        ctx.textAlign = "right";
        ctx.textBaseline = "top";
        const label = r.category.length > 10 ? r.category.slice(0, 9) + "." : r.category;
        ctx.fillText(label, 0, 0);
        ctx.restore();
    });
}

function drawIncomeSplitChart(summary) {
    const canvas = document.getElementById("splitChart");
    if (!canvas) return;

    const w = 420;
    const h = 240;
    const ctx = setupHiDpiCanvas(canvas, w, h);
    ctx.clearRect(0, 0, w, h);

    const income = Number(summary.total_income || 0);
    const expenses = Number(summary.total_expenses || 0);
    const remaining = Math.max(0, income - expenses);

    if (income <= 0 && expenses <= 0) {
        ctx.fillStyle = "#555555";
        ctx.font = "13px system-ui, sans-serif";
        ctx.fillText("Add income and expenses to view split.", 20, 120);
        return;
    }

    const total = income > 0 ? Math.max(income, expenses) : expenses;
    const expFrac = Math.min(1, expenses / total);

    const cx = 135;
    const cy = 120;
    const outerR = 76;
    const innerR = 46;
    const startAngle = -Math.PI / 2;
    const expEnd = startAngle + Math.PI * 2 * expFrac;

    // Remaining slice (light gray fill with black outline)
    ctx.beginPath();
    ctx.arc(cx, cy, outerR, 0, Math.PI * 2);
    ctx.arc(cx, cy, innerR, Math.PI * 2, 0, true);
    ctx.closePath();
    ctx.fillStyle = "#f0f0f0";
    ctx.fill();
    ctx.strokeStyle = "#111111";
    ctx.lineWidth = 1;
    ctx.stroke();

    // Expenses slice (solid black)
    if (expFrac > 0) {
        ctx.beginPath();
        ctx.arc(cx, cy, outerR, startAngle, expEnd);
        ctx.arc(cx, cy, innerR, expEnd, startAngle, true);
        ctx.closePath();
        ctx.fillStyle = "#111111";
        ctx.fill();
    }

    // Center label
    ctx.fillStyle = "#111111";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.font = "11px system-ui, sans-serif";
    ctx.fillText("Income", cx, cy - 10);
    ctx.font = "bold 13px Consolas, monospace";
    ctx.fillText("Rs. " + income.toFixed(0), cx, cy + 8);

    // Right side breakdown text
    const tx = 238;
    ctx.textAlign = "left";
    ctx.font = "bold 12px system-ui, sans-serif";
    ctx.fillText("Expenses", tx, 82);
    ctx.font = "13px Consolas, monospace";
    const expPct = income > 0 ? ((expenses / income) * 100).toFixed(1) : "0.0";
    ctx.fillText("Rs. " + expenses.toFixed(0) + " (" + expPct + "%)", tx, 100);

    ctx.font = "bold 12px system-ui, sans-serif";
    ctx.fillText("Remaining Balance", tx, 136);
    ctx.font = "13px Consolas, monospace";
    const remPct = income > 0 ? ((remaining / income) * 100).toFixed(1) : "0.0";
    ctx.fillText("Rs. " + remaining.toFixed(0) + " (" + remPct + "%)", tx, 154);
}

window.renderBudgetCharts = function (summary) {
    drawCategoryBarChart(summary);
    drawIncomeSplitChart(summary);
};

// 50/30/20 Calculator on Literacy Page
document.addEventListener("DOMContentLoaded", function () {
    const incomeInput = document.getElementById("calc-income");
    if (!incomeInput) return;

    function updateSplit() {
        const val = parseFloat(incomeInput.value);
        const income = isNaN(val) || val < 0 ? 0 : val;
        document.getElementById("calc-needs").textContent = "Rs. " + (income * 0.5).toFixed(2);
        document.getElementById("calc-wants").textContent = "Rs. " + (income * 0.3).toFixed(2);
        document.getElementById("calc-savings").textContent = "Rs. " + (income * 0.2).toFixed(2);
    }

    incomeInput.addEventListener("input", updateSplit);
    updateSplit();
});
