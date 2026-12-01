"""
SleepAI - Hybrid Multi-Factor Drowsiness Classification Engine
Combines Eye Aspect Ratio (EAR), PERCLOS, Mouth Aspect Ratio (MAR/Yawning),
and Head Pose (Pitch/Droop) with temporal smoothing to determine accurate drowsiness states.
"""
import time
from collections import deque
from config import Config

class DrowsinessClassifier:
    def __init__(self):
        # Weights from config
        self.w_ear = Config.WEIGHT_EAR_CLOSURE
        self.w_yawn = Config.WEIGHT_YAWN
        self.w_droop = Config.WEIGHT_HEAD_DROOP
        self.w_blink = Config.WEIGHT_BLINK_ANOMALY

        # Sliding window for PERCLOS (Percentage of Eye Closure over last 60 seconds)
        # Storing tuples of (timestamp, is_eye_closed: bool)
        self.eye_state_history = deque(maxlen=1800)  # ~60 seconds at 30 FPS

        # Smoothed overall drowsiness score (0.0 to 100.0)
        self.smoothed_score = 0.0
        self.smoothing_alpha = 0.20

        # State tracking
        self.status = "Awake"  # 'Awake', 'Warning', 'Drowsy'
        self.trigger_alarm = False
        self.alert_reason = ""
        self.last_event_time = 0.0
        self.event_cooldown = 4.0  # seconds between logging duplicate database events

    def update_perclos(self, is_closed):
        """Updates PERCLOS calculation sliding window."""
        now = time.time()
        self.eye_state_history.append((now, is_closed))
        
        # Purge older than 60 seconds
        while self.eye_state_history and (now - self.eye_state_history[0][0] > 60.0):
            self.eye_state_history.popleft()

        if not self.eye_state_history:
            return 0.0

        closed_count = sum(1 for _, closed in self.eye_state_history if closed)
        perclos_ratio = (closed_count / len(self.eye_state_history)) * 100.0
        return round(perclos_ratio, 1)

    def evaluate(self, eye_data, yawn_data, head_data):
        """
        Synthesizes behavioral telemetry into a robust drowsiness score and classification.
        Returns:
            drowsiness_score (float 0-100)
            status (str: 'Awake', 'Warning', 'Drowsy')
            trigger_alarm (bool)
            alert_reason (str)
            perclos (float)
        """
        now = time.time()

        # 1. Evaluate Eye Component (0 - 100)
        is_closed = (eye_data.get("eye_status") == "CLOSED")
        closed_duration = eye_data.get("closed_duration", 0.0)
        prolonged_closure = eye_data.get("prolonged_closure", False)
        perclos = self.update_perclos(is_closed)

        eye_component = 0.0
        if prolonged_closure or closed_duration >= 10.0:
            eye_component = 100.0
        elif is_closed:
            # Eyes closed under 10 seconds: scale safely within Warning range (max 55), never trigger Drowsy alarm early
            eye_component = min(55.0, (closed_duration / 10.0) * 55.0)
        else:
            # Eye is open, but factor in PERCLOS fatigue history
            eye_component = min(40.0, perclos * 1.5)

        # 2. Evaluate Yawn Component (0 - 100)
        is_yawning = yawn_data.get("is_yawning", False)
        yawn_duration = yawn_data.get("yawn_duration", 0.0)
        yawn_component = 0.0
        if is_yawning:
            yawn_component = min(100.0, 50.0 + (yawn_duration * 15.0))

        # 3. Evaluate Head Droop Component (0 - 100)
        head_droop = head_data.get("head_droop", False)
        pitch = head_data.get("pitch", 0.0)
        head_component = 0.0
        if head_droop:
            head_component = 85.0
        elif pitch < -15.0:
            head_component = min(60.0, abs(pitch) * 2.5)

        # 4. Evaluate Blink Rate Anomaly (0 - 100)
        blink_rate = eye_data.get("blink_rate_bpm", 15.0)
        blink_component = 0.0
        # Normal relaxed blink rate is typically 12-20 BPM.
        # >35 BPM indicates fatigue fighting sleep; <6 BPM indicates blank microsleep stare.
        if blink_rate > 35.0:
            blink_component = min(60.0, (blink_rate - 35.0) * 2.0)
        elif 0.0 < blink_rate < 6.0 and len(self.eye_state_history) > 300:
            blink_component = 50.0

        # Weighted combination
        raw_score = (
            (eye_component * self.w_ear) +
            (yawn_component * self.w_yawn) +
            (head_component * self.w_droop) +
            (blink_component * self.w_blink)
        )

        # High priority override: ONLY prolonged eye closure (>=10s) or (head droop + closed eyes for >=5s) triggers severe drowsiness
        if prolonged_closure or closed_duration >= 10.0 or (head_droop and is_closed and closed_duration >= 5.0):
            raw_score = max(raw_score, 85.0)

        # Temporal smoothing
        self.smoothed_score = (self.smoothing_alpha * raw_score) + ((1.0 - self.smoothing_alpha) * self.smoothed_score)
        drowsiness_score = round(max(0.0, min(100.0, self.smoothed_score)), 1)

        # Classification thresholds
        # 0-35: Awake, 36-69: Warning, 70-100: Drowsy
        # IMPORTANT: Trigger alarm ONLY if prolonged closure (>=10s) or confirmed severe fatigue
        if prolonged_closure or closed_duration >= 10.0:
            self.status = "Drowsy"
            self.trigger_alarm = True
            self.alert_reason = f"Eyes continuously closed for {closed_duration:.1f}s (10s threshold reached)!"
        elif drowsiness_score >= 70.0 and (not is_closed or head_droop):
            self.status = "Drowsy"
            self.trigger_alarm = True
            if head_droop:
                self.alert_reason = "Head drop & fatigue detected!"
            else:
                self.alert_reason = "Critical drowsiness score exceeded!"
        elif drowsiness_score >= 36.0 or (is_closed and closed_duration >= 1.5):
            self.status = "Warning"
            self.trigger_alarm = False
            if is_closed:
                self.alert_reason = f"Eyes closed ({closed_duration:.1f}s) - Monitoring vigilance"
            elif is_yawning:
                self.alert_reason = "Yawning detected - early fatigue warning"
            elif perclos > 20.0:
                self.alert_reason = "High blink/eye closure ratio (PERCLOS)"
            else:
                self.alert_reason = "Mild drowsiness indicators detected"
        else:
            self.status = "Awake"
            self.trigger_alarm = False
            self.alert_reason = "Subject is active and alert"

        return {
            "drowsiness_score": drowsiness_score,
            "status": self.status,
            "trigger_alarm": self.trigger_alarm,
            "alert_reason": self.alert_reason,
            "perclos": perclos
        }

    def reset(self):
        """Resets classification state."""
        self.eye_state_history.clear()
        self.smoothed_score = 0.0
        self.status = "Awake"
        self.trigger_alarm = False
        self.alert_reason = ""
        self.last_event_time = 0.0
