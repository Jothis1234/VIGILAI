"""
SleepAI - Eye Detection & Eye Aspect Ratio (EAR) Analysis
Computes EAR, detects normal blinks, computes blink frequency (BPM),
and measures prolonged eye closure duration using hysteresis + time-based flicker immunity.
"""
import time
import numpy as np
from collections import deque
from config import Config


class EyeDetector:
    def __init__(self, ear_threshold=None, consecutive_frames_threshold=None):
        self.ear_threshold = float(ear_threshold or Config.EAR_THRESHOLD)
        self.consecutive_frames_threshold = int(consecutive_frames_threshold or Config.CONSECUTIVE_FRAMES_CLOSED)
        self.closure_alarm_seconds = float(getattr(Config, "EYE_CLOSURE_ALARM_SECONDS", 10.0))

        # Landmark indices for EAR calculation (MediaPipe 468/478 mesh)
        self.LEFT_EYE_LANDMARKS = [362, 385, 387, 263, 373, 380]
        self.RIGHT_EYE_LANDMARKS = [33, 160, 158, 133, 153, 144]

        # State tracking
        self.consecutive_closed_frames = 0
        self.consecutive_open_frames = 0
        self.blink_frame_counter = 0
        self.total_blinks = 0
        self.blink_timestamps = deque(maxlen=100)

        # Temporal smoothing & hysteresis state
        self.smoothed_ear = 0.30
        self.smoothing_alpha = 0.45
        self._currently_closed = False

        # Prolonged closure tracking (immune to brief TV flicker / low-light frame drops)
        self.prolonged_closure_detected = False
        self.closure_start_time = None
        self.current_closure_duration = 0.0
        self._open_since_time = None
        self.open_confirm_seconds = 0.65  # Require >=0.65s continuous open eye confirmation before resetting timer
        self.last_valid_landmarks_time = 0.0
        self.dropout_tolerance_seconds = 2.5  # Keep counting if user nods or TV flashes briefly (<2.5s)

        # Eyes Not Detected tracking (25-second alert threshold)
        self.eyes_not_detected_timeout = float(getattr(Config, "EYES_NOT_DETECTED_TIMEOUT", 25.0))
        self.eyes_not_detected_start_time = None
        self.eyes_not_detected_duration = 0.0
        self.eyes_not_detected_alert = False

    @staticmethod
    def calculate_ear(eye_points):
        """
        Calculates Eye Aspect Ratio (EAR) given 6 (x, y) coordinates.
        """
        p1, p2, p3, p4, p5, p6 = eye_points
        v1 = float(np.linalg.norm(p2 - p6))
        v2 = float(np.linalg.norm(p3 - p5))
        h = float(np.linalg.norm(p1 - p4))

        if h <= 1e-6:
            return 0.0
        return float((v1 + v2) / (2.0 * h))

    def process(self, landmarks_2d, fps=30.0):
        """
        Processes facial landmarks to compute eye metrics.
        Returns native Python JSON-serializable telemetry dict.
        """
        now = time.time()

        # Handle dropped landmarks gracefully
        if landmarks_2d is None or len(landmarks_2d) < 468:
            # If user ALREADY had eyes closed and dropped tracking briefly (nodding off or TV flash <= 2.5s),
            # preserve and advance their closure duration instead of losing progress!
            if self.closure_start_time is not None and (now - self.last_valid_landmarks_time) <= self.dropout_tolerance_seconds:
                self.current_closure_duration = float(now - self.closure_start_time)
                self.prolonged_closure_detected = bool(self.current_closure_duration >= self.closure_alarm_seconds)
                return {
                    "eyes_detected": False,
                    "eye_status": "CLOSED",
                    "left_ear": 0.0,
                    "right_ear": 0.0,
                    "avg_ear": 0.0,
                    "smoothed_ear": float(round(self.smoothed_ear, 3)),
                    "blinks": int(self.total_blinks),
                    "blink_rate_bpm": float(self.get_blink_rate()),
                    "closed_frames": int(self.consecutive_closed_frames),
                    "closed_duration": float(round(self.current_closure_duration, 2)),
                    "prolonged_closure": bool(self.prolonged_closure_detected),
                    "eyes_not_detected_duration": float(round(self.eyes_not_detected_duration, 1)),
                    "eyes_not_detected_alert": bool(self.eyes_not_detected_alert),
                }

            # Otherwise track occlusion / away timeout
            self._currently_closed = False
            self.closure_start_time = None
            self.current_closure_duration = 0.0
            self.prolonged_closure_detected = False
            self._open_since_time = None

            if self.eyes_not_detected_start_time is None:
                self.eyes_not_detected_start_time = now
            self.eyes_not_detected_duration = float(now - self.eyes_not_detected_start_time)
            if self.eyes_not_detected_duration >= self.eyes_not_detected_timeout:
                self.eyes_not_detected_alert = True

            return {
                "eyes_detected": False,
                "eye_status": "UNKNOWN",
                "left_ear": 0.0,
                "right_ear": 0.0,
                "avg_ear": 0.0,
                "smoothed_ear": float(round(self.smoothed_ear, 3)),
                "blinks": int(self.total_blinks),
                "blink_rate_bpm": float(self.get_blink_rate()),
                "closed_frames": int(self.consecutive_closed_frames),
                "closed_duration": 0.0,
                "prolonged_closure": False,
                "eyes_not_detected_duration": float(round(self.eyes_not_detected_duration, 1)),
                "eyes_not_detected_alert": bool(self.eyes_not_detected_alert),
            }

        self.last_valid_landmarks_time = now

        # Extract 6 points for each eye
        left_eye_pts = np.array([landmarks_2d[idx] for idx in self.LEFT_EYE_LANDMARKS])
        right_eye_pts = np.array([landmarks_2d[idx] for idx in self.RIGHT_EYE_LANDMARKS])

        left_w = float(np.linalg.norm(landmarks_2d[362] - landmarks_2d[263]))
        right_w = float(np.linalg.norm(landmarks_2d[33] - landmarks_2d[133]))

        left_ear = self.calculate_ear(left_eye_pts)
        right_ear = self.calculate_ear(right_eye_pts)
        raw_avg_ear = float((left_ear + right_ear) / 2.0)

        # Native Python bool strictly required for Flask jsonify!
        eyes_visible = bool(left_w >= 4.0 and right_w >= 4.0)

        if not eyes_visible:
            if self.eyes_not_detected_start_time is None:
                self.eyes_not_detected_start_time = now
            self.eyes_not_detected_duration = float(now - self.eyes_not_detected_start_time)
            if self.eyes_not_detected_duration >= self.eyes_not_detected_timeout:
                self.eyes_not_detected_alert = True
        else:
            self.eyes_not_detected_start_time = None
            self.eyes_not_detected_duration = 0.0
            self.eyes_not_detected_alert = False

        # Temporal smoothing (EMA)
        self.smoothed_ear = float((self.smoothing_alpha * raw_avg_ear) + ((1.0 - self.smoothing_alpha) * self.smoothed_ear))

        # Dual-threshold Schmitt trigger hysteresis:
        # Once eyes close below ear_threshold, require EAR to rise cleanly above (ear_threshold + 0.022) to register open.
        if self._currently_closed:
            is_closed = bool(self.smoothed_ear < (self.ear_threshold + 0.022))
        else:
            is_closed = bool(self.smoothed_ear < self.ear_threshold)

        self._currently_closed = is_closed
        eye_status = "CLOSED" if is_closed else "OPEN"

        if is_closed:
            self.consecutive_closed_frames += 1
            self.consecutive_open_frames = 0
            self._open_since_time = None
            self.blink_frame_counter += 1

            if self.closure_start_time is None:
                self.closure_start_time = now
            self.current_closure_duration = float(now - self.closure_start_time)
            self.prolonged_closure_detected = bool(self.current_closure_duration >= self.closure_alarm_seconds)
        else:
            self.consecutive_open_frames += 1
            if self._open_since_time is None:
                self._open_since_time = now
            open_elapsed = now - self._open_since_time

            # Continue updating active closure timer while waiting for stable open confirmation
            # Require BOTH >= 0.65s continuous open time AND >= 6 frames so low-light TV flashes never reset progress
            if self.closure_start_time is not None:
                if open_elapsed >= self.open_confirm_seconds and self.consecutive_open_frames >= 6:
                    if Config.BLINK_MIN_FRAMES <= self.blink_frame_counter <= Config.BLINK_MAX_FRAMES:
                        self.total_blinks += 1
                        self.blink_timestamps.append(now)
                    self.blink_frame_counter = 0
                    self.consecutive_closed_frames = 0
                    self.closure_start_time = None
                    self.current_closure_duration = 0.0
                    self.prolonged_closure_detected = False
                else:
                    # Momentary flicker while still mostly closed: preserve counter smoothly
                    self.current_closure_duration = float(now - self.closure_start_time)
                    self.prolonged_closure_detected = bool(self.current_closure_duration >= self.closure_alarm_seconds)
            else:
                if Config.BLINK_MIN_FRAMES <= self.blink_frame_counter <= Config.BLINK_MAX_FRAMES:
                    self.total_blinks += 1
                    self.blink_timestamps.append(now)
                self.blink_frame_counter = 0
                self.consecutive_closed_frames = 0

        return {
            "eyes_detected": bool(eyes_visible),
            "eye_status": str(eye_status),
            "left_ear": float(round(left_ear, 3)),
            "right_ear": float(round(right_ear, 3)),
            "avg_ear": float(round(raw_avg_ear, 3)),
            "smoothed_ear": float(round(self.smoothed_ear, 3)),
            "blinks": int(self.total_blinks),
            "blink_rate_bpm": float(self.get_blink_rate()),
            "closed_frames": int(self.consecutive_closed_frames),
            "closed_duration": float(round(self.current_closure_duration, 2)),
            "prolonged_closure": bool(self.prolonged_closure_detected),
            "eyes_not_detected_duration": float(round(self.eyes_not_detected_duration, 1)),
            "eyes_not_detected_alert": bool(self.eyes_not_detected_alert),
        }

    def acknowledge_alarm(self):
        """Resets active prolonged-closure timer cleanly when user clicks Stop Siren."""
        self.consecutive_closed_frames = 0
        self.consecutive_open_frames = 0
        self.blink_frame_counter = 0
        self._currently_closed = False
        self.closure_start_time = None
        self.current_closure_duration = 0.0
        self.prolonged_closure_detected = False
        self._open_since_time = None
        self.eyes_not_detected_start_time = None
        self.eyes_not_detected_duration = 0.0
        self.eyes_not_detected_alert = False

    def get_blink_rate(self):
        """Calculates blinks per minute over a sliding 60-second window."""
        now = time.time()
        while self.blink_timestamps and (now - self.blink_timestamps[0] > 60.0):
            self.blink_timestamps.popleft()

        count = len(self.blink_timestamps)
        if not self.blink_timestamps:
            return 0.0

        time_span = max(10.0, now - self.blink_timestamps[0])
        bpm = (count / time_span) * 60.0
        return float(round(bpm, 1))

    def reset(self):
        """Resets tracking state for a new session."""
        self.acknowledge_alarm()
        self.total_blinks = 0
        self.blink_timestamps.clear()
        self.smoothed_ear = 0.30
