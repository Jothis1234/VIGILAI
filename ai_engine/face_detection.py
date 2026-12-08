"""
SleepAI - Face Detection & Landmark Extraction Module
Powered by MediaPipe Face Landmarker with multi-face foreground operator locking
and adaptive low-light enhancement so background TV faces and room flicker never hijack detection.
"""
import os
import sys
import time
import types
import tempfile
import importlib.util
from pathlib import Path

# Lightweight stub when matplotlib/PIL are excluded from compact Windows bundle
if importlib.util.find_spec("matplotlib") is None:
    _mpl = types.ModuleType("matplotlib")
    _plt = types.ModuleType("matplotlib.pyplot")
    _clr = types.ModuleType("matplotlib.colors")
    _mpl.pyplot = _plt
    _mpl.colors = _clr
    sys.modules.setdefault("matplotlib", _mpl)
    sys.modules.setdefault("matplotlib.pyplot", _plt)
    sys.modules.setdefault("matplotlib.colors", _clr)

if importlib.util.find_spec("PIL") is None:
    _pil = types.ModuleType("PIL")
    _pil_img = types.ModuleType("PIL.Image")
    _pil.Image = _pil_img
    sys.modules.setdefault("PIL", _pil)
    sys.modules.setdefault("PIL.Image", _pil_img)

# Ensure clean Matplotlib / cache dir in sandbox/Windows environments
os.environ.setdefault("MPLCONFIGDIR", tempfile.gettempdir())

import cv2
import numpy as np
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision


class FaceMeshDetector:
    def __init__(self, model_path=None):
        if model_path is None:
            candidate = Path(__file__).resolve().parent / "face_landmarker.task"
            if not candidate.exists() and hasattr(sys, "_MEIPASS"):
                candidate = Path(sys._MEIPASS) / "ai_engine" / "face_landmarker.task"
            model_path = candidate
        self.model_path = str(model_path)
        self.detector = None

        # Foreground operator lock state (prevents background TV actors from hijacking tracking)
        self._locked_cx = None
        self._locked_cy = None
        self._locked_width = None
        self._last_lock_time = 0.0
        self.last_ignored_boxes = []

        # Fast gamma LUT cache for dim/TV-lit room stabilization
        self._gamma_luts = {}
        self._init_mediapipe_landmarker()

    def _init_mediapipe_landmarker(self):
        """Initializes the MediaPipe Face Landmarker with CPU delegate and multi-face tracking."""
        try:
            if os.path.exists(self.model_path):
                base_options = python.BaseOptions(model_asset_path=self.model_path)
                options = vision.FaceLandmarkerOptions(
                    base_options=base_options,
                    running_mode=vision.RunningMode.IMAGE,
                    num_faces=5,  # Detect up to 5 faces so we lock ONLY onto the foreground user and ignore background TV faces
                    min_face_detection_confidence=0.35,
                    min_face_presence_confidence=0.35,
                    min_tracking_confidence=0.35,
                    output_face_blendshapes=False,
                )
                self.detector = vision.FaceLandmarker.create_from_options(options)
                print(f"[FaceMeshDetector] MediaPipe Face Landmarker loaded (multi-face TV-filter active) from {self.model_path}")
            else:
                print(f"[FaceMeshDetector] Model file not found at {self.model_path}. MediaPipe disabled.")
        except Exception as e:
            print(f"[FaceMeshDetector] Failed to initialize MediaPipe Face Landmarker: {e}")
            self.detector = None

    def _get_gamma_lut(self, gamma):
        """Returns cached 256-entry uint8 lookup table for fast (<0.3ms) low-light enhancement."""
        key = round(gamma, 2)
        if key not in self._gamma_luts:
            table = np.array([((i / 255.0) ** key) * 255.0 for i in range(256)], dtype=np.uint8)
            self._gamma_luts[key] = table
        return self._gamma_luts[key]

    def _stabilize_low_light(self, frame_bgr):
        """
        Subsamples frame brightness; if room lighting is dim or backlit by a TV,
        lifts shadow luminance on the detection copy so eyelids & eye corners stay sharp.
        """
        sample = frame_bgr[::4, ::4]
        luma = float(0.114 * sample[:, :, 0].mean() + 0.587 * sample[:, :, 1].mean() + 0.299 * sample[:, :, 2].mean())
        if luma < 85.0:
            gamma = 0.55 if luma < 45.0 else 0.72
            return cv2.LUT(frame_bgr, self._get_gamma_lut(gamma))
        return frame_bgr

    def _select_primary_face(self, all_face_landmarks, h, w):
        """
        Evaluates all detected faces and returns the primary foreground operator face,
        ignoring smaller/distant faces on a background TV screen.
        """
        now = time.time()
        candidates = []
        frame_area = float(max(1, h * w))
        frame_diag = float(np.hypot(w, h))

        for face_lms in all_face_landmarks:
            xs = [lm.x * w for lm in face_lms]
            ys = [lm.y * h for lm in face_lms]
            min_x, max_x = min(xs), max(xs)
            min_y, max_y = min(ys), max(ys)
            bw = max(1.0, max_x - min_x)
            bh = max(1.0, max_y - min_y)
            area_ratio = (bw * bh) / frame_area
            cx = (min_x + max_x) * 0.5
            cy = (min_y + max_y) * 0.5

            candidates.append({
                "lms": face_lms,
                "bbox": (int(min_x), int(min_y), int(max_x), int(max_y)),
                "bw": bw,
                "bh": bh,
                "area_ratio": area_ratio,
                "cx": cx,
                "cy": cy,
            })

        if not candidates:
            return None, []

        # If lock is stale (> 4s without seeing primary user), clear lock
        has_recent_lock = (self._locked_cx is not None) and ((now - self._last_lock_time) <= 4.0)

        # Reject faces that are clearly tiny background TV faces (< 5% of frame width) when larger faces exist
        max_bw = max(c["bw"] for c in candidates)
        filtered = [c for c in candidates if c["bw"] >= max(w * 0.045, max_bw * 0.42)]
        if not filtered:
            filtered = candidates

        # If previously locked onto foreground operator, filter out tiny distant faces compared to locked user width
        if has_recent_lock and len(filtered) > 1:
            near_locked = [c for c in filtered if c["bw"] >= self._locked_width * 0.50]
            if near_locked:
                filtered = near_locked

        # Score remaining candidates: strongly favor largest area (closest foreground user) + center + spatial continuity
        best = None
        best_score = -1.0
        for c in filtered:
            center_dist = abs(c["cx"] / max(1, w) - 0.5)
            center_weight = max(0.55, 1.0 - 0.5 * center_dist)
            score = c["area_ratio"] * center_weight

            if has_recent_lock:
                dist = float(np.hypot(c["cx"] - self._locked_cx, c["cy"] - self._locked_cy))
                if dist <= 0.25 * frame_diag and c["bw"] >= 0.60 * self._locked_width:
                    score *= 1.85  # Strong foreground continuity lock

            if score > best_score:
                best_score = score
                best = c

        # Guard against single isolated tiny background TV face pretending to be sleeping user
        if best is not None:
            if has_recent_lock and best["bw"] < (self._locked_width * 0.45):
                # Sudden switch to a distant TV face while user bent down out of frame
                ignored = [c["bbox"] for c in candidates]
                return None, ignored

            self._locked_cx = best["cx"]
            self._locked_cy = best["cy"]
            self._locked_width = (0.7 * self._locked_width + 0.3 * best["bw"]) if self._locked_width else best["bw"]
            self._last_lock_time = now

        ignored = [c["bbox"] for c in candidates if c is not best]
        return best["lms"], ignored

    def process_frame(self, frame_bgr):
        """
        Processes a BGR video frame and returns extracted 2D landmarks and status
        for the primary foreground operator (ignoring background TV faces).
        Returns:
            face_detected (bool)
            landmarks_2d (np.ndarray of shape (N, 2) in pixel space)
            landmarks_norm (list of raw landmark objects with x, y, z)
            h, w (frame dimensions)
        """
        if frame_bgr is None:
            self.last_ignored_boxes = []
            return False, None, None, 0, 0

        h, w = frame_bgr.shape[:2]
        self.last_ignored_boxes = []

        if self.detector is not None:
            try:
                detect_bgr = self._stabilize_low_light(frame_bgr)
                frame_rgb = cv2.cvtColor(detect_bgr, cv2.COLOR_BGR2RGB)
                mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=frame_rgb)
                detection_result = self.detector.detect(mp_image)

                if detection_result and detection_result.face_landmarks and len(detection_result.face_landmarks) > 0:
                    primary_lms, ignored_boxes = self._select_primary_face(detection_result.face_landmarks, h, w)
                    self.last_ignored_boxes = ignored_boxes

                    if primary_lms is not None:
                        landmarks_2d = np.array([
                            [int(lm.x * w), int(lm.y * h)] for lm in primary_lms
                        ], dtype=np.int32)
                        return True, landmarks_2d, primary_lms, int(h), int(w)
            except Exception:
                pass

        return False, None, None, int(h), int(w)

    def draw_landmarks(self, frame, landmarks_2d, draw_mesh=True):
        """
        Draws HUD overlay on the video frame for primary operator and marks any ignored background/TV faces.
        """
        annotated = frame.copy()

        # Mark ignored background / TV faces subtly so operator confirms TV is ignored
        for (x1, y1, x2, y2) in getattr(self, "last_ignored_boxes", []):
            cv2.rectangle(annotated, (x1, y1), (x2, y2), (105, 110, 120), 1)
            cv2.putText(annotated, "BG/TV IGNORED", (x1, max(18, y1 - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.40, (140, 145, 155), 1, cv2.LINE_AA)

        if landmarks_2d is None or len(landmarks_2d) < 468:
            return annotated

        left_eye_indices = [362, 382, 381, 380, 374, 373, 390, 249, 263, 466, 388, 387, 386, 385, 384, 398]
        right_eye_indices = [33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246]
        lips_indices = [61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291, 308, 324, 318, 402, 317, 14, 87, 178, 88, 95]

        left_eye_pts = landmarks_2d[left_eye_indices]
        right_eye_pts = landmarks_2d[right_eye_indices]
        lips_pts = landmarks_2d[lips_indices]

        cv2.polylines(annotated, [left_eye_pts], isClosed=True, color=(41, 139, 229), thickness=1, lineType=cv2.LINE_AA)
        cv2.polylines(annotated, [right_eye_pts], isClosed=True, color=(41, 139, 229), thickness=1, lineType=cv2.LINE_AA)
        cv2.polylines(annotated, [lips_pts], isClosed=True, color=(196, 208, 214), thickness=1, lineType=cv2.LINE_AA)
        cv2.circle(annotated, tuple(landmarks_2d[1]), 2, (129, 185, 16), -1)

        return annotated
