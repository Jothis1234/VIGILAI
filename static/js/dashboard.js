/**
 * SleepAI - Analytics Dashboard Script
 * Fetches actual MySQL telemetry records and populates KPIs and Chart.js visualizations.
 * Styled with Tactical Obsidian, Signal Amber, Titanium Sand, Vigilance Sage, and Hazard Crimson.
 */

let trendsChart = null;
let distChart = null;
let durationChart = null;

document.addEventListener("DOMContentLoaded", function () {
    loadDashboardAnalytics();
    document.getElementById("btnRefreshAnalytics")?.addEventListener("click", loadDashboardAnalytics);
});

async function loadDashboardAnalytics() {
    try {
        const response = await fetch("/api/analytics/summary");
        if (!response.ok) throw new Error("Failed to load analytics summary");
        const data = await response.json();

        // 1. Update KPI Values
        updateKPIs(data);

        // 2. Render Charts
        renderSessionTrendsChart(data.recent_sessions || []);
        renderEventDistributionChart(data.event_type_distribution || {});
        renderDurationChart(data.recent_sessions || []);

        // 3. Render Recent Sessions Table
        renderRecentSessionsTable(data.recent_sessions || []);
    } catch (err) {
        console.error("[Dashboard] Error loading analytics:", err);
    }
}

function updateKPIs(data) {
    // Total Duration
    const totalSecs = data.total_duration_seconds || 0;
    const hours = Math.floor(totalSecs / 3600);
    const mins = Math.floor((totalSecs % 3600) / 60);
    const secs = totalSecs % 60;
    let durStr = "";
    if (hours > 0) durStr = `${hours}h ${mins}m`;
    else if (mins > 0) durStr = `${mins}m ${secs}s`;
    else durStr = `${secs}s`;

    document.getElementById("kpiTotalDuration").textContent = durStr;
    document.getElementById("kpiTotalSessions").textContent = `Across ${data.total_sessions || 0} recorded sessions`;

    // Drowsy Events
    document.getElementById("kpiDrowsyEvents").textContent = data.total_drowsiness_events || 0;

    // Eye Closures / Yawns
    document.getElementById("kpiEyeYawns").textContent = `${data.total_eye_closure_events || 0} / ${data.total_yawn_events || 0}`;

    // Average Score
    const avgScore = data.avg_drowsiness_level || 0.0;
    const avgEl = document.getElementById("kpiAvgScore");
    avgEl.textContent = `${avgScore.toFixed(1)}%`;
    if (avgScore > 50) {
        avgEl.className = "metric-value text-crimson font-monospace";
    } else if (avgScore > 30) {
        avgEl.className = "metric-value text-amber font-monospace";
    } else {
        avgEl.className = "metric-value text-emerald font-monospace";
    }
}

// -------------------------------------------------------------
// Chart 1: Fatigue Score Trend Across Recent Sessions
// -------------------------------------------------------------
function renderSessionTrendsChart(sessions) {
    const ctx = document.getElementById("sessionTrendsChart")?.getContext("2d");
    if (!ctx) return;

    // Sort chronologically for trend chart (oldest to newest)
    const sorted = [...sessions].reverse();
    const labels = sorted.map(s => `Session #${s.id}`);
    const scores = sorted.map(s => parseFloat(s.avg_drowsiness_level || 0));
    const events = sorted.map(s => parseInt(s.drowsiness_events_count || 0));

    if (trendsChart) trendsChart.destroy();

    trendsChart = new Chart(ctx, {
        type: "line",
        data: {
            labels: labels.length > 0 ? labels : ["No Sessions Yet"],
            datasets: [
                {
                    label: "Mean Fatigue Score (%)",
                    data: scores.length > 0 ? scores : [0],
                    borderColor: "#e58b29",
                    backgroundColor: "rgba(229, 139, 41, 0.08)",
                    borderWidth: 2,
                    pointBackgroundColor: "#e58b29",
                    pointBorderColor: "#14161c",
                    pointRadius: 4,
                    pointHoverRadius: 6,
                    fill: true,
                    tension: 0.25,
                    yAxisID: "y"
                },
                {
                    label: "Drowsiness Incidents",
                    data: events.length > 0 ? events : [0],
                    borderColor: "#e11d48",
                    backgroundColor: "rgba(225, 29, 72, 0.55)",
                    borderWidth: 1,
                    borderRadius: 2,
                    type: "bar",
                    yAxisID: "y1"
                }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            interaction: { mode: "index", intersect: false },
            scales: {
                x: {
                    grid: { color: "rgba(255, 255, 255, 0.04)" },
                    ticks: { color: "#8b949e", font: { family: "JetBrains Mono", size: 11 } }
                },
                y: {
                    type: "linear",
                    display: true,
                    position: "left",
                    min: 0,
                    max: 100,
                    grid: { color: "rgba(255, 255, 255, 0.04)" },
                    ticks: { color: "#e58b29", font: { family: "JetBrains Mono", size: 11 } }
                },
                y1: {
                    type: "linear",
                    display: true,
                    position: "right",
                    grid: { drawOnChartArea: false },
                    ticks: { color: "#e11d48", stepSize: 1, font: { family: "JetBrains Mono", size: 11 } }
                }
            },
            plugins: {
                legend: {
                    labels: {
                        color: "#d6d0c4",
                        font: { family: "Plus Jakarta Sans", size: 12 },
                        boxWidth: 12,
                        padding: 14
                    }
                }
            }
        }
    });
}

// -------------------------------------------------------------
// Chart 2: Event Type Distribution (Doughnut)
// -------------------------------------------------------------
function renderEventDistributionChart(dist) {
    const ctx = document.getElementById("eventDistributionChart")?.getContext("2d");
    if (!ctx) return;

    const labels = Object.keys(dist);
    const dataValues = Object.values(dist);
    const total = dataValues.reduce((a, b) => a + b, 0);

    if (distChart) distChart.destroy();

    distChart = new Chart(ctx, {
        type: "doughnut",
        data: {
            labels: labels,
            datasets: [{
                data: total > 0 ? dataValues : [1, 1, 1, 1],
                backgroundColor: [
                    "rgba(229, 139, 41, 0.85)",  // Eye Closure (Amber)
                    "rgba(214, 208, 196, 0.75)", // Yawn (Sand)
                    "rgba(180, 83, 9, 0.85)",    // Head Droop (Ochre)
                    "rgba(225, 29, 72, 0.85)"    // High Score (Crimson)
                ],
                borderColor: "#14161c",
                borderWidth: 2
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: {
                    position: "bottom",
                    labels: {
                        color: "#8b949e",
                        boxWidth: 10,
                        padding: 12,
                        font: { family: "Plus Jakarta Sans", size: 11 }
                    }
                }
            },
            cutout: "68%"
        }
    });
}

// -------------------------------------------------------------
// Chart 3: Session Duration Distribution (Bar)
// -------------------------------------------------------------
function renderDurationChart(sessions) {
    const ctx = document.getElementById("sessionDurationChart")?.getContext("2d");
    if (!ctx) return;

    const sorted = [...sessions].reverse();
    const labels = sorted.map(s => `#${s.id}`);
    const durationsMins = sorted.map(s => (s.duration_seconds / 60.0).toFixed(1));

    if (durationChart) durationChart.destroy();

    durationChart = new Chart(ctx, {
        type: "bar",
        data: {
            labels: labels.length > 0 ? labels : ["None"],
            datasets: [{
                label: "Duration (Minutes)",
                data: durationsMins.length > 0 ? durationsMins : [0],
                backgroundColor: "rgba(16, 185, 129, 0.7)",
                borderColor: "#10b981",
                borderWidth: 1,
                borderRadius: 2
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            scales: {
                x: {
                    grid: { color: "rgba(255, 255, 255, 0.04)" },
                    ticks: { color: "#8b949e", font: { family: "JetBrains Mono", size: 11 } }
                },
                y: {
                    grid: { color: "rgba(255, 255, 255, 0.04)" },
                    ticks: { color: "#10b981", font: { family: "JetBrains Mono", size: 11 } },
                    beginAtZero: true
                }
            },
            plugins: {
                legend: {
                    labels: {
                        color: "#d6d0c4",
                        font: { family: "Plus Jakarta Sans", size: 12 },
                        boxWidth: 12
                    }
                }
            }
        }
    });
}

// -------------------------------------------------------------
// Recent Sessions Table
// -------------------------------------------------------------
function renderRecentSessionsTable(sessions) {
    const tbody = document.getElementById("dashboardRecentBody");
    if (!tbody) return;

    if (!sessions || sessions.length === 0) {
        tbody.innerHTML = `<tr><td colspan="5" class="text-center py-4 text-sand-muted font-monospace">No sessions recorded in database yet.</td></tr>`;
        return;
    }

    tbody.innerHTML = sessions.slice(0, 5).map(s => `
        <tr>
            <td class="font-monospace text-amber fw-semibold">#${s.id}</td>
            <td class="text-sand-muted small font-monospace">${s.start_time}</td>
            <td class="font-monospace text-white">${formatDurationSeconds(s.duration_seconds)}</td>
            <td>
                ${s.drowsiness_events_count > 0 
                    ? `<span class="badge-precision badge-precision-crimson">${s.drowsiness_events_count} INCIDENTS</span>` 
                    : `<span class="badge-precision badge-precision-emerald">NOMINAL</span>`}
            </td>
            <td>
                <span class="badge-precision badge-precision-neutral">${(s.status || "completed").toUpperCase()}</span>
            </td>
        </tr>
    `).join("");
}

function formatDurationSeconds(seconds) {
    if (!seconds) return "0s";
    const s = parseInt(seconds);
    const m = Math.floor(s / 60);
    const rem = s % 60;
    return m > 0 ? `${m}m ${rem}s` : `${rem}s`;
}
