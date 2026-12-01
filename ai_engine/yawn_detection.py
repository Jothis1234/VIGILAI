"""
SleepAI - Yawning Detection & Mouth Aspect Ratio (MAR) Analysis
Computes MAR, filters out short talking/mouth gestures,
and detects sustained yawning events.
"""
import time
import numpy as np
from config import Config

class YawnDetector:
    def __init__(self, mar_threshold=None, consecutive_frames_threshold=None):
        self.mar_threshold = mar_threshold or Config.MAR_YAWN_THRESHOLD
        self.consecutive_frames_threshold = consecutive_frames_threshold or Config.YAWN_CONSECUTIVE_FRAMES

        # MediaPipe landmark indices for inner lip MAR computation
        # m1: left corner (78), m5: right corner (308)
        # m2 (81) - m8 (178), m3 (13) - m7 (14), m4 (311) - m6 (402)
        self.INNER_LIP_INDICES = {
            "corner_left": 78,
            "corner_right": 308,
            "top_left": 81,
            "bottom_left": 178,
            "top_center": 13,
            "bottom_center": 14,
            "top_right": 311,
            "bottom_right": 402
        }

        # State tracking
        self.consecutive_yawn_frames = 0
        self.total_yawns = 0
        self.is_yawning = False
        self.yawn_in_progress = False
        self.yawn_start_time = None
        self.current_yawn_duration = 0.0

        # Temporal smoothing
        self.smoothed_mar = 0.20
        self.smoothing_alpha = 0.30

    @staticmethod
    def calculate_mar(landmarks_2d, indices):
        """
        Calculates Mouth Aspect Ratio (MAR):
        MAR = (||top_left - bot_left|| + ||top_ctr - bot_ctr|| + ||top_rt - bot_rt||) / (2.0 * ||corner_left - corner_rt||)
        """
        p_cl = landmarks_2d[indices["corner_left"]]
        p_cr = landmarks_2d[indices["corner_right"]]
        p_tl = landmarks_2d[indices["top_left"]]
        p_bl = landmarks_2d[indices["bottom_left"]]
        p_tc = landmarks_2d[indices["top_center"]]
        p_bc = landmarks_2d[indices["bottom_center"]]
        p_tr = landmarks_2d[indices["top_right"]]
        p_br = landmarks_2d[indices["bottom_right"]]

        v1 = np.linalg.norm(p_tl - p_bl)
        v2 = np.linalg.norm(p_tc - p_bc)
        v3 = np.linalg.norm(p_tr - p_br)
        h = np.linalg.norm(p_cl - p_cr)

        if h == 0:
            return 0.0
        mar = (v1 + v2 + v3) / (2.0 * h)
        return float(mar)

    def process(self, landmarks_2d, fps=30.0):
        """
        Processes facial landmarks to detect yawning.
        Returns a dictionary of mouth and yawn telemetry.
        """
        now = time.time()
        if landmarks_2d is None or len(landmarks_2d) < 468:
            return {
                "yawn_status": "Not Detected",
                "is_yawning": False,
                "mar": 0.0,
                "smoothed_mar": self.smoothed_mar,
                "total_yawns": self.total_yawns,
                "yawn_duration": 0.0
            }

        raw_mar = self.calculate_mar(landmarks_2d, self.INNER_LIP_INDICES)

        # Temporal smoothing
        self.smoothed_mar = (self.smoothing_alpha * raw_mar) + ((1.0 - self.smoothing_alpha) * self.smoothed_mar)

        # Check threshold
        mouth_wide_open = self.smoothed_mar >= self.mar_threshold

        if mouth_wide_open:
            self.consecutive_yawn_frames += 1
            if self.yawn_start_time is None:
                self.yawn_start_time = now
            self.current_yawn_duration = now - self.yawn_start_time

            # Once sustained frames cross threshold, register as true yawn
            if self.consecutive_yawn_frames >= self.consecutive_frames_threshold:
                self.is_yawning = True
                if not self.yawn_in_progress:
                    self.total_yawns += 1
                    self.yawn_in_progress = True
        else:
            # Mouth closed / normal: reset counters
            self.consecutive_yawn_frames = 0
            self.is_yawning = False
            self.yawn_in_progress = False
            self.yawn_start_time = None
            self.current_yawn_duration = 0.0

        yawn_status = "Detected" if self.is_yawning else "Not Detected"

        return {
            "yawn_status": yawn_status,
            "is_yawning": self.is_yawning,
            "mar": round(raw_mar, 3),
            "smoothed_mar": round(self.smoothed_mar, 3),
            "total_yawns": self.total_yawns,
            "yawn_frames": self.consecutive_yawn_frames,
            "yawn_duration": round(self.current_yawn_duration, 2)
        }

    def reset(self):
        """Resets tracking state for a new session."""
        self.consecutive_yawn_frames = 0
        self.total_yawns = 0
        self.is_yawning = False
        self.yawn_in_progress = False
        self.yawn_start_time = None
        self.current_yawn_duration = 0.0
