// ── State ───────────────────────────────────────────────

let pollInterval = null;
let isCapturing = true;

// ── Init ────────────────────────────────────────────────

document.addEventListener("DOMContentLoaded", () => {
    loadConfig();
    loadStatus();
    loadHistory();
    pollInterval = setInterval(() => {
        loadConfig();
        loadStatus();
        loadHistory();
    }, 5000);
});

// ── API Helpers ─────────────────────────────────────────

async function apiGet(url) {
    const res = await fetch(url);
    return res.json();
}

async function apiPost(url, body) {
    const res = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
    });
    return { ok: res.ok, data: await res.json() };
}

// ── Config ──────────────────────────────────────────────

async function loadConfig() {
    try {
        const config = await apiGet("/api/config");
        document.getElementById("period-input").value = config.period || 60;
        updateCapturingUI(config.capturing !== false);
        setStatusOnline(true);
    } catch {
        setStatusOnline(false);
    }
}

async function updatePeriod() {
    const input = document.getElementById("period-input");
    const period = parseInt(input.value, 10);
    const hint = document.getElementById("config-status");

    if (isNaN(period) || period < 10) {
        hint.textContent = "Period must be at least 10 seconds.";
        hint.className = "config-hint error";
        return;
    }

    try {
        const { ok, data } = await apiPost("/api/config", { period });
        if (ok) {
            hint.textContent = "Period updated successfully.";
            hint.className = "config-hint success";
        } else {
            hint.textContent = data.error || "Failed to update.";
            hint.className = "config-hint error";
        }
    } catch {
        hint.textContent = "Connection error.";
        hint.className = "config-hint error";
    }

    setTimeout(() => { hint.textContent = ""; }, 3000);
}

// ── Capturing Toggle ────────────────────────────────────

async function toggleCapturing() {
    const newState = !isCapturing;
    const hint = document.getElementById("config-status");

    try {
        const { ok, data } = await apiPost("/api/config", { capturing: newState });
        if (ok) {
            updateCapturingUI(newState);
            hint.textContent = newState ? "Capturing resumed." : "Capturing stopped.";
            hint.className = "config-hint success";
        } else {
            hint.textContent = data.error || "Failed to update.";
            hint.className = "config-hint error";
        }
    } catch {
        hint.textContent = "Connection error.";
        hint.className = "config-hint error";
    }

    setTimeout(() => { hint.textContent = ""; }, 3000);
}

function updateCapturingUI(capturing) {
    isCapturing = capturing;
    const btn = document.getElementById("btn-toggle");
    if (capturing) {
        btn.textContent = "Stop Capturing";
        btn.className = "btn btn-danger";
    } else {
        btn.textContent = "Start Capturing";
        btn.className = "btn btn-success";
    }
}

// ── Status / Diagnosis ──────────────────────────────────

async function loadStatus() {
    try {
        const status = await apiGet("/api/status");
        setStatusOnline(true);

        if (status.diagnosis) {
            renderDiagnosis(status.diagnosis);
        }
        if (status.last_capture_time) {
            const el = document.getElementById("last-capture-time");
            el.textContent = "Last capture: " + formatTime(status.last_capture_time);
        }
    } catch {
        setStatusOnline(false);
    }
}

function renderDiagnosis(d) {
    const container = document.getElementById("diagnosis-content");
    const severityClass = "severity-" + (d.severity || "unknown").toLowerCase();

    let recsHtml = "";
    if (d.recommendations && d.recommendations.length > 0) {
        recsHtml = `
            <div class="diagnosis-field">
                <div class="label">Recommendations</div>
                <ul class="recommendations-list">
                    ${d.recommendations.map(r => `<li>${escapeHtml(r)}</li>`).join("")}
                </ul>
            </div>`;
    }

    container.innerHTML = `
        <div class="diagnosis-field">
            <div class="label">Plant</div>
            <div class="value">${escapeHtml(d.plant || "Unknown")}</div>
        </div>
        <div class="diagnosis-field">
            <div class="label">Disease</div>
            <div class="value">${escapeHtml(d.disease || "Unknown")}</div>
        </div>
        <div class="diagnosis-field">
            <div class="label">Severity</div>
            <div class="value"><span class="severity-badge ${severityClass}">${escapeHtml(d.severity || "Unknown")}</span></div>
        </div>
        <div class="diagnosis-field">
            <div class="label">Summary</div>
            <div class="value">${escapeHtml(d.summary || "")}</div>
        </div>
        ${recsHtml}
    `;
}

// ── History ─────────────────────────────────────────────

async function loadHistory() {
    try {
        const history = await apiGet("/api/history");
        renderHistory(history);
    } catch {
        // Silently ignore polling errors
    }
}

function renderHistory(entries) {
    const container = document.getElementById("history-list");

    if (!entries || entries.length === 0) {
        container.innerHTML = '<p class="placeholder-text">No captures yet.</p>';
        return;
    }

    container.innerHTML = entries.map(entry => {
        const d = entry.diagnose || {};
        const summary = typeof d === "string" ? d : (d.summary || d.disease || "No diagnosis");
        const disease = typeof d === "object" ? (d.disease || "") : "";
        const time = entry.timestamp ? formatTime(entry.timestamp) : "Unknown time";

        return `
            <div class="history-entry">
                <img class="history-thumb" src="${escapeAttr(entry.image || "")}" alt="Capture" loading="lazy">
                <div class="history-info">
                    <div class="history-summary">${escapeHtml(summary)}</div>
                    ${disease ? `<div class="history-disease">${escapeHtml(disease)}</div>` : ""}
                    <div class="history-time">${escapeHtml(time)}</div>
                </div>
            </div>
        `;
    }).join("");
}

// ── Manual Capture ──────────────────────────────────────

async function manualCapture() {
    const btn = document.getElementById("btn-capture");
    btn.disabled = true;
    btn.textContent = "Analysing...";

    try {
        const { ok, data } = await apiPost("/api/capture", {});
        if (ok) {
            renderDiagnosis(data);
            loadHistory();
        }
    } catch {
        // Ignore
    } finally {
        btn.disabled = false;
        btn.textContent = "Capture & Analyse Now";
    }
}

// ── Utilities ───────────────────────────────────────────

function setStatusOnline(online) {
    const dot = document.getElementById("status-indicator");
    dot.className = "status-dot " + (online ? "online" : "offline");
    dot.title = online ? "Connected" : "Disconnected";
}

function formatTime(isoString) {
    try {
        const d = new Date(isoString);
        return d.toLocaleString();
    } catch {
        return isoString;
    }
}

function escapeHtml(str) {
    const div = document.createElement("div");
    div.textContent = str;
    return div.innerHTML;
}

function escapeAttr(str) {
    return str.replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/'/g, "&#39;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}
