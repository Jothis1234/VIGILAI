"""
SleepAI - Head Pose Estimation & Head Dropping Detection
Computes Pitch, Yaw, and Roll Euler angles using OpenCV solvePnP
to detect forward head nodding/dropping (microsleep indicator).
"""
import math
import cv2
import numpy as np
from config import Config

class HeadPoseEstimator:
    def __init__(self, pitch_threshold=None):
        self.pitch_threshold = pitch_threshold or Config.HEAD_PITCH_DROOP_THRESHOLD
        
        # 3D generic anthropometric facial model coordinates (in millimeters)
        self.MODEL_POINTS_3D = np.array([
            (0.0, 0.0, 0.0),          # Nose tip
            (0.0, -330.0, -65.0),     # Chin
            (-225.0, 170.0, -135.0),  # Left eye outer corner
            (225.0, 170.0, -135.0),   # Right eye outer corner
            (-150.0, -150.0, -125.0), # Left mouth corner
            (150.0, -150.0, -125.0)   # Right mouth corner
        ], dtype=np.float64)

        # MediaPipe landmark indices corresponding to 3D model points
        # 1: Nose tip, 152: Chin, 263: Left eye outer, 33: Right eye outer, 291: Left mouth, 61: Right mouth
        self.KEY_LANDMARK_INDICES = [1, 152, 263, 33, 291, 61]

        # Temporal smoothing for angles
        self.smoothed_pitch = 0.0
        self.smoothed_yaw = 0.0
        self.smoothed_roll = 0.0
        self.smoothing_alpha = 0.25

        # Droop tracking
        self.consecutive_droop_frames = 0
        self.head_droop_detected = False

    def estimate_pose(self, landmarks_2d, frame_shape):
        """
        Estimates Pitch, Yaw, Roll Euler angles from 2D landmarks.
        Returns dictionary containing angles and head droop status.
        """
        h, w = frame_shape[:2]
        if landmarks_2d is None or len(landmarks_2d) < 468 or h == 0 or w == 0:
            return {
                "pitch": round(self.smoothed_pitch, 1),
                "yaw": round(self.smoothed_yaw, 1),
                "roll": round(self.smoothed_roll, 1),
                "head_droop": False,
                "posture": "Normal"
            }

        # Extract 2D coordinates for the 6 key facial landmarks
        image_points = np.array([
            landmarks_2d[idx] for idx in self.KEY_LANDMARK_INDICES
        ], dtype=np.float64)

        # Approximate camera intrinsic matrix
        focal_length = w
        center = (w / 2.0, h / 2.0)
        camera_matrix = np.array([
            [focal_length, 0, center[0]],
            [0, focal_length, center[1]],
            [0, 0, 1]
        ], dtype=np.float64)
        dist_coeffs = np.zeros((4, 1), dtype=np.float64)

        # Solve Perspective-n-Point
        success, rvec, tvec = cv2.solvePnP(
            self.MODEL_POINTS_3D,
            image_points,
            camera_matrix,
            dist_coeffs,
            flags=cv2.SOLVEPNP_ITERATIVE
        )

        if not success:
            return {
                "pitch": round(self.smoothed_pitch, 1),
                "yaw": round(self.smoothed_yaw, 1),
                "roll": round(self.smoothed_roll, 1),
                "head_droop": False,
                "posture": "Normal"
            }

        # Convert rotation vector to 3x3 rotation matrix
        rmat, _ = cv2.Rodrigues(rvec)
        
        # Decompose rotation matrix into Euler angles
        angles, _, _, _, _, _ = cv2.RQDecomp3x3(rmat)
        raw_pitch = float(angles[0])  # Nodding up/down (typically negative for nodding down)
        raw_yaw = float(angles[1])    # Turning left/right
        raw_roll = float(angles[2])   # Tilting left/right

        # Apply exponential moving average smoothing
        self.smoothed_pitch = (self.smoothing_alpha * raw_pitch) + ((1.0 - self.smoothing_alpha) * self.smoothed_pitch)
        self.smoothed_yaw = (self.smoothing_alpha * raw_yaw) + ((1.0 - self.smoothing_alpha) * self.smoothed_yaw)
        self.smoothed_roll = (self.smoothing_alpha * raw_roll) + ((1.0 - self.smoothing_alpha) * self.smoothed_roll)

        # Check for head droop / nodding off
        # A downward tilt exceeding threshold is a classic sign of sleepiness
        is_nodding_down = self.smoothed_pitch <= self.pitch_threshold or abs(self.smoothed_pitch) >= 30.0
        
        if is_nodding_down:
            self.consecutive_droop_frames += 1
            if self.consecutive_droop_frames >= 12:  # ~0.4s sustained droop
                self.head_droop_detected = True
        else:
            self.consecutive_droop_frames = 0
            self.head_droop_detected = False

        posture = "Head Droop" if self.head_droop_detected else ("Tilted" if abs(self.smoothed_roll) > 25 else "Upright")

        return {
            "pitch": round(self.smoothed_pitch, 1),
            "yaw": round(self.smoothed_yaw, 1),
            "roll": round(self.smoothed_roll, 1),
            "head_droop": self.head_droop_detected,
            "posture": posture
        }

    def reset(self):
        """Resets tracking state for a new session."""
        self.consecutive_droop_frames = 0
        self.head_droop_detected = False
        self.smoothed_pitch = 0.0
        self.smoothed_yaw = 0.0
        self.smoothed_roll = 0.0
