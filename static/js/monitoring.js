/**
 * SleepAI - Live Monitoring Controller
 * Coordinates camera feeds, real-time telemetry polling, audio warnings, and session management.
 */

let isMonitoringActive = false;
let sessionStartTime = null;
let timerInterval = null;
let telemetryInterval = null;
let browserCamInterval = null;
let activeSessionId = null;

let isMuted = false;
let userDismissedCurrentAlert = false;
let cameraMode = "direct"; // 'direct' or 'browser'
let localStream = null;

// 10-Second Sustained Sleep Alarm State
let sleepAlarmEndTime = 0;
let sleepAlarmDurationSecs = 10;
let sirenModalInstance = null;

function getSirenModal() {
    if (!sirenModalInstance) {
        const el = document.getElementById("sirenAlertModal");
        if (el && typeof bootstrap !== "undefined") {
            sirenModalInstance = new bootstrap.Modal(el, { backdrop: "static", keyboard: false });
        }
    }
    return sirenModalInstance;
}

function showSirenModal(reasonText) {
    const modalEl = document.getElementById("sirenAlertModal");
    if (!modalEl) return;
    const reasonEl = document.getElementById("modalSirenReasonText");
    if (reasonEl && reasonText) {
        reasonEl.textContent = reasonText;
    }
    const modal = getSirenModal();
    if (modal && !modalEl.classList.contains("show")) {
        modal.show();
    }
}

function hideSirenModal() {
    const modalEl = document.getElementById("sirenAlertModal");
    if (modalEl && modalEl.classList.contains("show")) {
        const modal = getSirenModal();
        if (modal) {
            modal.hide();
        }
        setTimeout(() => {
            document.querySelectorAll(".modal-backdrop").forEach(b => b.remove());
            document.body.classList.remove("modal-open");
            document.body.style.removeProperty("overflow");
            document.body.style.removeProperty("padding-right");
        }, 150);
    }
}

async function stopSirenAndResume() {
    userDismissedCurrentAlert = true;
    sleepAlarmEndTime = 0;
    stopAudioAlarm();
    hideAlertBanner();
    hideSirenModal();
    try {
        await fetch("/api/monitoring/dismiss_alert", { method: "POST" });
    } catch (e) {
        console.error("Error dismissing siren:", e);
    }
}

document.addEventListener("DOMContentLoaded", function () {
    initUIControls();
    initAudio();
    initThresholdSliders();
    // Start telemetry polling
    telemetryInterval = setInterval(pollTelemetry, 350);
});

function initUIControls() {
    const btnStart = document.getElementById("btnStartMonitoring");
    const btnStop = document.getElementById("btnStopMonitoring");
    const btnOverlayStart = document.getElementById("btnOverlayStart");
    const btnToggleMute = document.getElementById("btnToggleMute");
    const btnTestAlarm = document.getElementById("btnTestAlarm");
    const modeDirect = document.getElementById("modeDirect");
    const modeBrowser = document.getElementById("modeBrowser");

    btnStart.addEventListener("click", startMonitoring);
    btnStop.addEventListener("click", stopMonitoring);
    if (btnOverlayStart) btnOverlayStart.addEventListener("click", startMonitoring);

    btnToggleMute.addEventListener("click", toggleMute);
    btnTestAlarm.addEventListener("click", triggerTestAlarm);

    // Camera Mode Switching
    modeDirect.addEventListener("change", () => switchCameraMode("direct"));
    modeBrowser.addEventListener("change", () => switchCameraMode("browser"));

    // Stop Siren Buttons (Both Center Modal and Top Alert Banner)
    document.getElementById("btnStopSirenModal")?.addEventListener("click", stopSirenAndResume);
    document.getElementById("btnDismissAlert")?.addEventListener("click", stopSirenAndResume);
}

function unlockWebAudio() {
    const audio = document.getElementById("alertAudio");
    if (audio) {
        audio.play().then(() => {
            audio.pause();
            audio.currentTime = 0;
        }).catch(() => {});
    }
    try {
        if (!webAudioCtx) {
            webAudioCtx = new (window.AudioContext || window.webkitAudioContext)();
        }
        if (webAudioCtx.state === "suspended") {
            webAudioCtx.resume();
        }
    } catch (e) {}
}

function initAudio() {
    // Unlock Web Audio context on first user interaction
    document.body.addEventListener("click", unlockWebAudio, { once: true });
}

// -------------------------------------------------------------
// Session Lifecycle (Start / Stop)
// -------------------------------------------------------------
async function startMonitoring() {
    unlockWebAudio();
    try {
        const sessionName = `Session - ${new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}`;
        const res = await fetch("/api/monitoring/start", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ session_name: sessionName })
        });
        const data = await res.json();

        if (data.success) {
            isMonitoringActive = true;
            userDismissedCurrentAlert = false;
            activeSessionId = data.session_id;
            sessionStartTime = Date.now();

            // Update UI State
            document.getElementById("btnStartMonitoring").disabled = true;
            document.getElementById("btnStopMonitoring").disabled = false;
            document.getElementById("sessionIdDisplay").textContent = data.session_id ? `#${data.session_id}` : "#LOCAL";
            document.getElementById("videoIdleOverlay")?.classList.add("d-none");
            hideAlertBanner();

            // Start Timer
            if (timerInterval) clearInterval(timerInterval);
            timerInterval = setInterval(updateTimer, 1000);

            if (cameraMode === "browser") {
                startBrowserWebcam();
            }
        }
    } catch (e) {
        showAlertBanner("Failed to start monitoring session: " + e.message);
    }
}

async function stopMonitoring() {
    try {
        const res = await fetch("/api/monitoring/stop", { method: "POST" });
        const data = await res.json();

        isMonitoringActive = false;
        sleepAlarmEndTime = 0;
        clearInterval(timerInterval);
        stopAudioAlarm();
        hideAlertBanner();
        hideSirenModal();

        // Update UI
        document.getElementById("btnStartMonitoring").disabled = false;
        document.getElementById("btnStopMonitoring").disabled = true;
        document.getElementById("alertBanner").classList.add("d-none");

        if (cameraMode === "browser") {
            stopBrowserWebcam();
        }

        if (data.success && data.summary) {
            showSessionSavedBanner(data.summary);
        }
    } catch (e) {
        console.error("Error stopping session:", e);
    }
}

function updateTimer() {
    if (!sessionStartTime) return;
    const elapsedSecs = Math.floor((Date.now() - sessionStartTime) / 1000);
    const hrs = String(Math.floor(elapsedSecs / 3600)).padStart(2, "0");
    const mins = String(Math.floor((elapsedSecs % 3600) / 60)).padStart(2, "0");
    const secs = String(elapsedSecs % 60).padStart(2, "0");
    document.getElementById("sessionTimer").textContent = `${hrs}:${mins}:${secs}`;
}

// -------------------------------------------------------------
// Real-Time Telemetry Polling & Gauge Updates
// -------------------------------------------------------------
async function pollTelemetry() {
    try {
        const res = await fetch("/api/monitoring/status");
        if (!res.ok) return;
        const telem = await res.json();

        // FPS
        const fpsEl = document.getElementById("fpsBadge");
        if (fpsEl) fpsEl.textContent = `FPS: ${telem.fps.toFixed(1)}`;

        // Eye Metrics
        const eyeEl = document.getElementById("eyeStatusVal");
        if (eyeEl) {
            eyeEl.textContent = telem.eye_status;
            eyeEl.className = telem.eye_status === "CLOSED" ? "metric-value text-crimson font-monospace" : "metric-value text-amber font-monospace";
        }
        document.getElementById("earVal").textContent = telem.smoothed_ear.toFixed(2);
        document.getElementById("closedDurationVal").textContent = `${telem.closed_duration.toFixed(1)}s`;

        // Eyes Visibility & 25-Second Timeout Indicator
        const eyesDetectedEl = document.getElementById("eyesDetectedVal");
        if (eyesDetectedEl) {
            if (telem.eyes_detected) {
                eyesDetectedEl.className = "text-emerald fw-bold";
                eyesDetectedEl.textContent = "Yes (Tracked)";
            } else {
                const dur = Math.round(telem.eyes_not_detected_duration || 0);
                eyesDetectedEl.className = "text-crimson fw-bold";
                eyesDetectedEl.textContent = `No (${dur}s / 25s)`;
            }
        }

        // Yawn Metrics
        const yawnEl = document.getElementById("yawnStatusVal");
        if (yawnEl) {
            yawnEl.textContent = telem.yawn_status === "Detected" ? "YAWN" : "Nominal";
            yawnEl.className = telem.yawn_status === "Detected" ? "metric-value text-crimson font-monospace" : "metric-value text-sand font-monospace";
        }
        document.getElementById("marVal").textContent = telem.mar.toFixed(2);
        document.getElementById("yawnCountVal").textContent = telem.total_yawns;

        // Head Pose
        document.getElementById("headPostureVal").textContent = telem.posture;
        document.getElementById("headPitchVal").textContent = `${telem.head_pitch.toFixed(0)}°`;
        document.getElementById("headRollVal").textContent = `${telem.head_roll.toFixed(0)}°`;

        // Blinking
        document.getElementById("blinkRateVal").textContent = telem.blink_rate_bpm.toFixed(0);
        document.getElementById("totalBlinksVal").textContent = telem.blinks;
        document.getElementById("perclosVal").textContent = `${telem.perclos.toFixed(1)}%`;

        // Drowsiness Status & Gauge Bar
        const score = telem.drowsiness_score;
        const status = telem.drowsiness_status;
        const scoreEl = document.getElementById("drowsinessScoreVal");
        const statusEl = document.getElementById("drowsinessStatusText");
        const badgeEl = document.getElementById("drowsinessBadge");
        const gaugeEl = document.getElementById("drowsinessGauge");

        if (scoreEl) scoreEl.textContent = `${score.toFixed(1)}%`;
        if (gaugeEl) gaugeEl.style.width = `${Math.min(100, Math.max(0, score))}%`;

        // Sync active state if user navigated back to /monitoring while monitoring is active in backend
        if (telem.session_active && !isMonitoringActive) {
            isMonitoringActive = true;
            document.getElementById("btnStartMonitoring").disabled = true;
            document.getElementById("btnStopMonitoring").disabled = false;
            if (telem.session_id) document.getElementById("sessionIdDisplay").textContent = `#${telem.session_id}`;
            sessionStartTime = Date.now() - ((telem.session_duration || 0) * 1000);
            if (!timerInterval) timerInterval = setInterval(updateTimer, 1000);
        }

        // RULE 1: Before Start Monitoring is clicked, NEVER sound any siren or show siren modals!
        if (!isMonitoringActive) {
            stopAudioAlarm();
            hideAlertBanner();
            hideSirenModal();
            if (statusEl) {
                statusEl.textContent = "IDLE";
                statusEl.style.color = "var(--text-sand-muted)";
            }
            if (badgeEl) {
                badgeEl.className = "badge-precision badge-precision-neutral";
                badgeEl.textContent = "CLICK START MONITORING";
            }
            return;
        }

        // Reset user dismiss flag once backend confirms alert is inactive and user is not in prolonged closure
        if (!telem.alert_active && (telem.eye_status === "OPEN" || telem.closed_duration < 1.0)) {
            userDismissedCurrentAlert = false;
        }

        // 10-Second Eye Closure Rule & Sustained Alarm Latch:
        // Once active, alarm keeps sounding and Stop Siren modal stays visible until
        // user clicks Stop (modal or desktop OK popup) or full 10s backend window clears.
        const isSleeping = !userDismissedCurrentAlert && (
            Boolean(telem.alert_active) ||
            (telem.eye_status === "CLOSED" && telem.closed_duration >= 10.0) ||
            (status === "Drowsy" && telem.closed_duration >= 10.0)
        );
        const now = Date.now();

        if (isSleeping) {
            statusEl.textContent = "DROWSY";
            statusEl.style.color = "var(--signal-crimson)";
            badgeEl.className = "badge-precision badge-precision-crimson";
            badgeEl.textContent = "CRITICAL // SLEEP DETECTED";
            gaugeEl.style.backgroundColor = "var(--signal-crimson)";

            if (now >= sleepAlarmEndTime) {
                sleepAlarmEndTime = now + (sleepAlarmDurationSecs * 1000);
            }

            const remSecs = Math.max(1, Math.ceil((telem.alarm_remaining_seconds > 0 ? telem.alarm_remaining_seconds : (sleepAlarmEndTime - now) / 1000)));
            const countBadge = document.getElementById("bannerCountdownBadge");
            if (countBadge) countBadge.textContent = `${remSecs}s Siren Active`;

            showAlertBanner(telem.alert_message || `Sleep Detected! Eyes closed for ${telem.closed_duration.toFixed(1)}s (10s threshold reached).`);
            playAudioAlarm();

            // Open Center STOP SIREN Modal
            showSirenModal(telem.alert_message || `Sleep Detected! Eyes continuously closed for ${telem.closed_duration.toFixed(1)}s (10s threshold reached).`);
        } else if (telem.eye_status === "OPEN") {
            sleepAlarmEndTime = 0;
            stopAudioAlarm();
            hideAlertBanner();
            hideSirenModal();

            if (status === "Warning" || score >= 36) {
                statusEl.textContent = "WARNING";
                statusEl.style.color = "var(--signal-amber)";
                badgeEl.className = "badge-precision badge-precision-amber";
                badgeEl.textContent = "MILD FATIGUE / INATTENTIVE";
                gaugeEl.style.backgroundColor = "var(--signal-amber)";
            } else {
                statusEl.textContent = "Nominal";
                statusEl.style.color = "var(--signal-emerald)";
                badgeEl.className = "badge-precision badge-precision-emerald";
                badgeEl.textContent = "NOMINAL ATTENTION";
                gaugeEl.style.backgroundColor = "var(--signal-emerald)";
            }
        } else if (telem.eye_status === "CLOSED" && telem.closed_duration < 10.0) {
            // Eyes closed but UNDER 10 seconds: NO SIREN!
            // Show real-time closed seconds and countdown until 10s threshold
            stopAudioAlarm();
            hideAlertBanner();
            hideSirenModal();

            statusEl.textContent = "EYES CLOSED";
            statusEl.style.color = "var(--signal-amber)";
            badgeEl.className = "badge-precision badge-precision-amber";
            const secsLeft = Math.max(0, 10.0 - telem.closed_duration).toFixed(1);
            badgeEl.textContent = `CLOSED: ${telem.closed_duration.toFixed(1)}s (${secsLeft}s TO ALARM)`;
            gaugeEl.style.backgroundColor = "var(--signal-amber)";
        } else if (telem.eyes_not_detected_alert || (telem.eyes_not_detected_duration && telem.eyes_not_detected_duration >= 25.0)) {
            // In front of camera but eyes are not detected for 25 seconds
            statusEl.textContent = "OCCLUSION";
            statusEl.style.color = "var(--signal-amber)";
            badgeEl.className = "badge-precision badge-precision-amber";
            badgeEl.textContent = "EYES NOT DETECTED (25s)";

            const countBadge = document.getElementById("bannerCountdownBadge");
            if (countBadge) countBadge.textContent = "25s Timeout Breached";

            showAlertBanner("Warning: Face detected but ocular landmarks unobserved for 25 seconds. Realign to camera.");
            if (!userDismissedCurrentAlert) playAudioAlarm();
        } else if (status === "Warning" || score >= 36) {
            statusEl.textContent = "WARNING";
            statusEl.style.color = "var(--signal-amber)";
            badgeEl.className = "badge-precision badge-precision-amber";
            badgeEl.textContent = "MILD FATIGUE / INATTENTIVE";
            gaugeEl.style.backgroundColor = "var(--signal-amber)";

            hideAlertBanner();
            hideSirenModal();
            stopAudioAlarm();
        } else {
            statusEl.textContent = "Nominal";
            statusEl.style.color = "var(--signal-emerald)";
            badgeEl.className = "badge-precision badge-precision-emerald";
            badgeEl.textContent = "NOMINAL ATTENTION";
            gaugeEl.style.backgroundColor = "var(--signal-emerald)";

            hideAlertBanner();
            hideSirenModal();
            stopAudioAlarm();
        }

        // Session Counters
        if (telem.session_active) {
            if (status === "Drowsy") {
                const el = document.getElementById("sessionDrowsyCount");
                el.textContent = parseInt(el.textContent || "0") + 1;
            }
            if (telem.eye_status === "CLOSED" && telem.closed_duration > 1.0) {
                const el = document.getElementById("sessionEyeCount");
                el.textContent = parseInt(el.textContent || "0") + 1;
            }
            document.getElementById("sessionYawnCount").textContent = telem.total_yawns;
        }
    } catch (e) {
        // Silent fail on network blip
    }
}

function showSessionSavedBanner(summary) {
    const banner = document.getElementById("alertBanner");
    const reason = document.getElementById("alertBannerReason");
    const title = document.getElementById("alertBannerTitle");
    const badge = document.getElementById("bannerCountdownBadge");
    if (banner && reason) {
        banner.classList.remove("d-none");
        if (title) {
            const sid = summary.session_id ? `#${summary.session_id}` : "LOCAL";
            title.textContent = `SESSION ${sid} SAVED & COMPLETED`;
            title.style.color = "var(--signal-emerald)";
        }
        if (badge) {
            badge.className = "badge-precision badge-precision-emerald";
            badge.textContent = "SUCCESSFULLY RECORDED";
        }
        reason.textContent = `Duration: ${summary.duration_seconds}s | Drowsiness Events: ${summary.drowsiness_events} | Fatigue Average: ${summary.avg_score}% — Ready to start new session.`;
        setTimeout(() => {
            banner.classList.add("d-none");
        }, 6000);
    }
}

// -------------------------------------------------------------
// Audio & Banner Alerts
// -------------------------------------------------------------
function showAlertBanner(msg) {
    const banner = document.getElementById("alertBanner");
    const reason = document.getElementById("alertBannerReason");
    const title = document.getElementById("alertBannerTitle");
    const badge = document.getElementById("bannerCountdownBadge");
    if (banner) {
        banner.classList.remove("d-none");
        if (title) {
            title.textContent = "DROWSINESS / SLEEP DETECTED";
            title.style.color = "#ffffff";
        }
        if (badge) {
            badge.className = "badge-precision badge-precision-crimson";
        }
        if (reason) reason.textContent = msg;
    }
}

function hideAlertBanner() {
    const banner = document.getElementById("alertBanner");
    if (banner) banner.classList.add("d-none");
}

let webAudioCtx = null;
let webAudioOsc = null;
let webAudioOsc2 = null;
let webAudioLfo = null;

function playAudioAlarm() {
    if (isMuted || userDismissedCurrentAlert) return;

    // 1. Play High-Decibel HTML5 Audio Loop
    const audio = document.getElementById("alertAudio");
    if (audio) {
        audio.loop = true;
        audio.volume = 1.0;
        if (audio.paused) {
            audio.play().catch(() => {});
        }
    }

    // 2. Dual-Oscillator High-Penetration Web Audio Synthesizer (1500Hz - 3150Hz warble + 2780Hz harmonic)
    try {
        if (!webAudioCtx) {
            webAudioCtx = new (window.AudioContext || window.webkitAudioContext)();
        }
        if (webAudioCtx.state === "suspended") {
            webAudioCtx.resume();
        }
        if (!webAudioOsc) {
            webAudioOsc = webAudioCtx.createOscillator();
            const gainNode = webAudioCtx.createGain();

            webAudioOsc.type = "sawtooth";
            webAudioOsc.frequency.setValueAtTime(2325, webAudioCtx.currentTime);

            // Properly route LFO -> lfoGain (+/-825 Hz sweep) -> oscillator.frequency!
            webAudioLfo = webAudioCtx.createOscillator();
            const lfoGain = webAudioCtx.createGain();
            webAudioLfo.frequency.value = 8.0;
            lfoGain.gain.value = 825;
            webAudioLfo.connect(lfoGain);
            lfoGain.connect(webAudioOsc.frequency);
            webAudioLfo.start();

            // Secondary piercing square overtone
            webAudioOsc2 = webAudioCtx.createOscillator();
            const gainNode2 = webAudioCtx.createGain();
            webAudioOsc2.type = "square";
            webAudioOsc2.frequency.setValueAtTime(2780, webAudioCtx.currentTime);
            gainNode2.gain.setValueAtTime(0.45, webAudioCtx.currentTime);
            webAudioOsc2.connect(gainNode2);
            gainNode2.connect(webAudioCtx.destination);
            webAudioOsc2.start();

            gainNode.gain.setValueAtTime(0.95, webAudioCtx.currentTime);
            webAudioOsc.connect(gainNode);
            gainNode.connect(webAudioCtx.destination);
            webAudioOsc.start();
        }
    } catch (e) {
        // Native Windows PortAudio/MCI siren runs simultaneously
    }
}

function stopAudioAlarm() {
    const audio = document.getElementById("alertAudio");
    if (audio) {
        audio.pause();
        audio.currentTime = 0;
    }
    if (webAudioOsc) {
        try {
            webAudioOsc.stop();
            webAudioOsc.disconnect();
        } catch (e) {}
        webAudioOsc = null;
    }
    if (webAudioOsc2) {
        try {
            webAudioOsc2.stop();
            webAudioOsc2.disconnect();
        } catch (e) {}
        webAudioOsc2 = null;
    }
    if (webAudioLfo) {
        try {
            webAudioLfo.stop();
            webAudioLfo.disconnect();
        } catch (e) {}
        webAudioLfo = null;
    }
}

async function toggleMute() {
    try {
        const res = await fetch("/api/monitoring/toggle_mute", { method: "POST" });
        const data = await res.json();
        isMuted = data.muted;

        const icon = document.getElementById("muteIcon");
        const label = document.getElementById("muteBtnText");
        if (isMuted) {
            stopAudioAlarm();
            icon.className = "bi bi-volume-mute-fill text-danger";
            label.textContent = "AUDIO: MUTED";
        } else {
            icon.className = "bi bi-volume-up-fill text-amber";
            label.textContent = "AUDIO: ACTIVE";
        }
    } catch (e) {
        console.error("Mute toggle failed:", e);
    }
}

async function triggerTestAlarm() {
    unlockWebAudio();
    userDismissedCurrentAlert = false;
    try {
        await fetch("/api/monitoring/test_alarm", { method: "POST" });
        playAudioAlarm();
        const badge = document.getElementById("bannerCountdownBadge");
        if (badge) badge.textContent = "3s TEST SIREN";
        showAlertBanner("Test Siren Active (3s) - Verifying speaker volume over background noise...");
        setTimeout(() => {
            if (!isMonitoringActive) {
                stopAudioAlarm();
                hideAlertBanner();
            }
        }, 3000);
    } catch (e) {
        console.error(e);
    }
}

// -------------------------------------------------------------
// Dual Camera Mode Handler: Direct Feed vs Browser WebCam
// -------------------------------------------------------------
function switchCameraMode(mode) {
    cameraMode = mode;
    fetch("/api/monitoring/camera_mode", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mode })
    }).catch(() => {});

    const directImg = document.getElementById("directVideoFeed");
    const browserCanvas = document.getElementById("browserCanvas");
    const statusLabel = document.getElementById("cameraStatusLabel");

    if (mode === "direct") {
        stopBrowserWebcam();
        browserCanvas.style.display = "none";
        directImg.style.display = "block";
        directImg.src = "/video_feed?t=" + Date.now();
        statusLabel.textContent = "Direct OpenCV Feed";
    } else {
        directImg.style.display = "none";
        browserCanvas.style.display = "block";
        statusLabel.textContent = "Browser WebCam Capture";
        startBrowserWebcam();
    }
}

async function startBrowserWebcam() {
    const video = document.getElementById("webcamElement");
    const canvas = document.getElementById("browserCanvas");
    const ctx = canvas.getContext("2d");

    try {
        localStream = await navigator.mediaDevices.getUserMedia({
            video: { width: { ideal: 640 }, height: { ideal: 480 }, frameRate: { ideal: 30 } }
        });
        video.srcObject = localStream;
        await video.play();

        canvas.width = 640;
        canvas.height = 480;

        // Process frame loop
        if (browserCamInterval) clearInterval(browserCamInterval);
        browserCamInterval = setInterval(async () => {
            if (!video.videoWidth) return;

            // Draw webcam frame onto temp canvas
            ctx.drawImage(video, 0, 0, 640, 480);
            const dataUrl = canvas.toDataURL("image/jpeg", 0.75);

            try {
                const res = await fetch("/api/process_frame", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ image: dataUrl })
                });
                const result = await res.json();
                if (result.success && result.annotated_image) {
                    const img = new Image();
                    img.onload = () => ctx.drawImage(img, 0, 0, 640, 480);
                    img.src = result.annotated_image;
                }
            } catch (err) {
                // Ignore transient frame loss
            }
        }, 80); // ~12-15 FPS processing
    } catch (err) {
        alert("Browser webcam access error: " + err.message + "\nPlease check browser camera permissions.");
        switchCameraMode("direct");
    }
}

function stopBrowserWebcam() {
    if (browserCamInterval) {
        clearInterval(browserCamInterval);
        browserCamInterval = null;
    }
    if (localStream) {
        localStream.getTracks().forEach(track => track.stop());
        localStream = null;
    }
}

// -------------------------------------------------------------
// Threshold Calibration Modal Handlers
// -------------------------------------------------------------
function initThresholdSliders() {
    const inEar = document.getElementById("inputEar");
    const inFrames = document.getElementById("inputFrames");
    const inMar = document.getElementById("inputMar");
    const inPitch = document.getElementById("inputPitch");
    const inDuration = document.getElementById("inputDuration");
    const inEyesTimeout = document.getElementById("inputEyesTimeout");

    inEar?.addEventListener("input", e => document.getElementById("lblEarVal").textContent = e.target.value);
    inFrames?.addEventListener("input", e => document.getElementById("lblFramesVal").textContent = e.target.value);
    inMar?.addEventListener("input", e => document.getElementById("lblMarVal").textContent = e.target.value);
    inPitch?.addEventListener("input", e => document.getElementById("lblPitchVal").textContent = `${e.target.value}°`);
    inDuration?.addEventListener("input", e => {
        sleepAlarmDurationSecs = parseInt(e.target.value) || 10;
        document.getElementById("lblDurationVal").textContent = `${e.target.value}s`;
    });
    inEyesTimeout?.addEventListener("input", e => {
        document.getElementById("lblEyesTimeoutVal").textContent = `${e.target.value}s`;
    });

    document.getElementById("btnSaveThresholds")?.addEventListener("click", async () => {
        const payload = {
            ear_threshold: parseFloat(inEar.value),
            consecutive_frames: parseInt(inFrames.value),
            mar_threshold: parseFloat(inMar.value),
            pitch_threshold: parseFloat(inPitch.value),
            sleep_alarm_duration: inDuration ? parseFloat(inDuration.value) : 10.0,
            eyes_not_detected_timeout: inEyesTimeout ? parseFloat(inEyesTimeout.value) : 25.0
        };
        try {
            const res = await fetch("/api/monitoring/thresholds", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload)
            });
            const data = await res.json();
            if (data.success) {
                const saveBtn = document.getElementById("btnSaveThresholds");
                if (saveBtn) {
                    const prev = saveBtn.textContent;
                    saveBtn.textContent = "SAVED!";
                    setTimeout(() => { saveBtn.textContent = prev; }, 1200);
                }
                bootstrap.Modal.getInstance(document.getElementById("thresholdsModal"))?.hide();
            }
        } catch (e) {
            alert("Error saving thresholds: " + e.message);
        }
    });
}
