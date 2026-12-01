/**
 * SleepAI - Global Main Script
 * Manages system diagnostics and navbar telemetry status badges.
 */
document.addEventListener("DOMContentLoaded", function () {
    checkSystemStatus();
    // Poll system health every 15 seconds
    setInterval(checkSystemStatus, 15000);
});

async function checkSystemStatus() {
    try {
        const response = await fetch("/api/system_info");
        if (!response.ok) return;
        const data = await response.json();

        // Update Database Badge
        const dbBadge = document.getElementById("dbStatusBadge");
        const dbText = document.getElementById("dbStatusText");
        if (dbBadge && dbText && data.database) {
            if (data.database.is_mysql) {
                dbBadge.innerHTML = `<span class="status-dot online"></span><span>MySQL (${data.database.database_name})</span>`;
            } else {
                dbBadge.innerHTML = `<span class="status-dot warning"></span><span>SQLite (MySQL Offline)</span>`;
            }
        }

        // Update AI Engine Badge
        const aiBadge = document.getElementById("aiStatusBadge");
        if (aiBadge && data.ai_engine) {
            if (data.ai_engine.mediapipe) {
                aiBadge.innerHTML = `<span class="status-dot active"></span><span>MediaPipe AI</span>`;
            } else {
                aiBadge.innerHTML = `<span class="status-dot warning"></span><span>OpenCV Core</span>`;
            }
        }
    } catch (err) {
        console.warn("[SleepAI] Health check error:", err);
    }
}
