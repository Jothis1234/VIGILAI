"""
SleepAI - Video Streaming & Unified AI Pipeline Orchestrator
Coordinates decoupled background camera capture, computer vision pipeline, HUD drawing,
sound alerts, and real-time database session telemetry logging.
Decoupling the capture/AI loop from HTTP /video_feed guarantees sleep detection runs
at full speed even when the desktop window is minimized or in the background.
"""
import sys
import math
import time
import cv2
import numpy as np
import threading
from config import Config
from ai_engine.face_detection import FaceMeshDetector
from ai_engine.eye_detection import EyeDetector
from ai_engine.yawn_detection import YawnDetector
from ai_engine.head_pose import HeadPoseEstimator
from ai_engine.drowsiness_classifier import DrowsinessClassifier
from utils.alerts import alert_manager
from utils.database import db_manager


class VideoStreamManager:
    _instance = None
    _lock = threading.Lock()

    def __new__(cls, *args, **kwargs):
        if not cls._instance:
            with cls._lock:
                if not cls._instance:
                    cls._instance = super(VideoStreamManager, cls).__new__(cls)
                    cls._instance._init_streamer()
        return cls._instance

    def _init_streamer(self):
        self.camera = None
        self.is_monitoring = False
        self.session_id = None
        self.session_start_time = None
        self.camera_index = Config.CAMERA_INDEX
        self.camera_available = False
        self.camera_mode = "direct"  # 'direct' (OpenCV) or 'browser' (HTML5 canvas)

        # Background capture / inference worker state
        self._worker_started = False
        self._worker_lock = threading.Lock()
        self._frame_condition = threading.Condition()
        self._latest_jpeg_bytes = None
        self._frame_seq = 0

        # Submodules
        self.face_detector = FaceMeshDetector()
        self.eye_detector = EyeDetector()
        self.yawn_detector = YawnDetector()
        self.head_pose = HeadPoseEstimator()
        self.classifier = DrowsinessClassifier()

        # Connect alarm acknowledgment hook so desktop popup OK cleanly resets eye closure timer
        alert_manager.on_acknowledge = self.acknowledge_sleep_alarm

        # Telemetry Cache (strict native Python primitives for safe JSON serialization)
        self.current_fps = 0.0
        self.last_frame_time = time.time()
        self.last_db_log_time = 0.0
        self.db_log_cooldown = 3.5

        # Cumulative Session Counters
        self.total_drowsiness_events = 0
        self.total_eye_closure_events = 0
        self.total_yawn_events = 0
        self.score_samples = []

        self.latest_telemetry = {
            "session_active": False,
            "session_id": None,
            "session_duration": 0,
            "fps": 0.0,
            "face_detected": False,
            "eye_status": "Open",
            "eyes_detected": True,
            "eyes_not_detected_duration": 0.0,
            "eyes_not_detected_timeout": float(Config.EYES_NOT_DETECTED_TIMEOUT),
            "eyes_not_detected_alert": False,
            "ear": 0.30,
            "smoothed_ear": 0.30,
            "blinks": 0,
            "blink_rate_bpm": 0.0,
            "closed_duration": 0.0,
            "yawn_status": "Not Detected",
            "mar": 0.20,
            "total_yawns": 0,
            "head_pitch": 0.0,
            "head_roll": 0.0,
            "head_droop": False,
            "posture": "Upright",
            "drowsiness_score": 0.0,
            "drowsiness_status": "Awake",
            "alert_active": False,
            "alarm_remaining_seconds": 0.0,
            "sleep_alarm_duration": float(Config.SLEEP_ALARM_DURATION),
            "alert_message": "System Ready",
            "alert_muted": False,
            "perclos": 0.0,
            "database_engine": db_manager.engine_type,
        }

    def acknowledge_sleep_alarm(self):
        """Called when user dismisses alarm via Desktop Popup or Web Modal."""
        self.eye_detector.acknowledge_alarm()
        self.latest_telemetry["alert_active"] = False
        self.latest_telemetry["alarm_remaining_seconds"] = 0.0
        self.latest_telemetry["closed_duration"] = 0.0

    def set_camera_mode(self, mode):
        """Switches cleanly between Direct OpenCV and HTML5 Browser webcam modes."""
        mode = "browser" if mode == "browser" else "direct"
        self.camera_mode = mode
        if mode == "browser" and self.camera is not None:
            try:
                self.camera.release()
            except Exception:
                pass
            self.camera = None
        elif mode == "direct":
            self.ensure_worker_running()

    def ensure_worker_running(self):
        """Starts single dedicated background capture + AI worker thread if not yet started."""
        with self._worker_lock:
            if not self._worker_started:
                self._worker_started = True
                t = threading.Thread(target=self._camera_worker_loop, daemon=True)
                t.start()

    def start_monitoring(self, session_name=None):
        """Starts monitoring session and creates database session record."""
        self.ensure_worker_running()
        with self._lock:
            self.eye_detector.reset()
            self.yawn_detector.reset()
            self.head_pose.reset()
            self.classifier.reset()
            self.score_samples = []
            self.total_drowsiness_events = 0
            self.total_eye_closure_events = 0
            self.total_yawn_events = 0
            alert_manager.clear_alert(force=True)
            alert_manager.snooze_until = 0.0

            self.session_start_time = time.time()
            self.is_monitoring = True

            self.session_id = db_manager.create_session(session_name=session_name)
            self.latest_telemetry["session_active"] = True
            self.latest_telemetry["session_id"] = int(self.session_id) if self.session_id is not None else None
            print(f"[VideoStreamManager] Monitoring started. Session ID: {self.session_id}")
            return self.session_id

    def stop_monitoring(self):
        """Finalizes monitoring session, updates database, and keeps live camera preview active."""
        with self._lock:
            if not self.is_monitoring:
                return None

            duration = int(time.time() - (self.session_start_time or time.time()))
            avg_score = 0.0
            if self.score_samples:
                avg_score = float(round(sum(self.score_samples) / len(self.score_samples), 2))

            if self.session_id:
                db_manager.update_session(
                    session_id=self.session_id,
                    duration_seconds=duration,
                    drowsiness_events=self.total_drowsiness_events,
                    eye_closures=self.total_eye_closure_events,
                    yawns=self.total_yawn_events,
                    avg_drowsiness=avg_score,
                    status="completed",
                    notes="Session completed normally",
                )

            self.is_monitoring = False
            finished_session_id = self.session_id
            self.session_id = None
            self.latest_telemetry["session_active"] = False
            self.latest_telemetry["session_id"] = None
            self.latest_telemetry["alert_active"] = False
            self.latest_telemetry["alarm_remaining_seconds"] = 0.0
            self.latest_telemetry["closed_duration"] = 0.0
            self.eye_detector.reset()
            self.classifier.reset()
            alert_manager.clear_alert(force=True)

            # Hardware camera intentionally stays open in background worker
            # so live video preview NEVER turns black on Stop & Save!
            print(f"[VideoStreamManager] Monitoring stopped for Session {finished_session_id}. Duration: {duration}s")
            return {
                "session_id": int(finished_session_id) if finished_session_id is not None else None,
                "duration_seconds": int(duration),
                "drowsiness_events": int(self.total_drowsiness_events),
                "avg_score": float(avg_score),
            }

    def open_camera(self):
        """Initializes OpenCV VideoCapture across Windows (DSHOW) and macOS (AVFoundation)."""
        if self.camera is None or not self.camera.isOpened():
            try:
                if sys.platform == "win32":
                    self.camera = cv2.VideoCapture(self.camera_index, cv2.CAP_DSHOW)
                elif sys.platform == "darwin":
                    self.camera = cv2.VideoCapture(self.camera_index, cv2.CAP_AVFOUNDATION)
                else:
                    self.camera = cv2.VideoCapture(self.camera_index)
                if not self.camera.isOpened():
                    self.camera = cv2.VideoCapture(self.camera_index)

                if self.camera.isOpened():
                    self.camera.set(cv2.CAP_PROP_FRAME_WIDTH, Config.FRAME_WIDTH)
                    self.camera.set(cv2.CAP_PROP_FRAME_HEIGHT, Config.FRAME_HEIGHT)
                    self.camera.set(cv2.CAP_PROP_FPS, Config.FPS)
                    self.camera_available = True
                    return True
                else:
                    self.camera_available = False
                    return False
            except Exception as e:
                print(f"[VideoStreamManager] Camera open exception: {e}")
                self.camera_available = False
                return False
        return True

    def _build_offline_placeholder(self):
        """Creates clean diagnostic placeholder frame if webcam hardware is offline or in browser mode."""
        blank = np.zeros((480, 640, 3), dtype=np.uint8)
        blank[:] = (20, 15, 10)
        if self.camera_mode == "browser":
            cv2.putText(blank, "HTML5 BROWSER WEBCAM MODE ACTIVE", (95, 220), cv2.FONT_HERSHEY_DUPLEX, 0.70, (41, 139, 229), 2, cv2.LINE_AA)
            cv2.putText(blank, "Frames processed directly via HTML5 Canvas", (125, 265), cv2.FONT_HERSHEY_SIMPLEX, 0.54, (200, 220, 255), 1, cv2.LINE_AA)
        else:
            cv2.putText(blank, "HARDWARE WEBCAM OFFLINE", (120, 210), cv2.FONT_HERSHEY_DUPLEX, 0.75, (0, 180, 255), 2, cv2.LINE_AA)
            cv2.putText(blank, "Switch to 'HTML5 Client' mode in toolbar", (110, 260), cv2.FONT_HERSHEY_SIMPLEX, 0.56, (200, 220, 255), 1, cv2.LINE_AA)
            cv2.putText(blank, "or connect a USB webcam and reload", (145, 295), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (150, 170, 200), 1, cv2.LINE_AA)
        _, buffer = cv2.imencode(".jpg", blank, [cv2.IMWRITE_JPEG_QUALITY, 80])
        return buffer.tobytes()

    def _camera_worker_loop(self):
        """
        Continuous background capture & AI inference loop.
        Runs independently of browser UI rendering so drowsiness detection & siren alarms
        always execute at full speed even when minimized or on Desktop.
        """
        print("[VideoStreamManager] Dedicated background AI capture worker started.")
        while True:
            try:
                if self.camera_mode == "browser":
                    jpeg = self._build_offline_placeholder()
                    with self._frame_condition:
                        self._latest_jpeg_bytes = jpeg
                        self._frame_seq += 1
                        self._frame_condition.notify_all()
                    time.sleep(0.25)
                    continue

                if not self.open_camera():
                    jpeg = self._build_offline_placeholder()
                    with self._frame_condition:
                        self._latest_jpeg_bytes = jpeg
                        self._frame_seq += 1
                        self._frame_condition.notify_all()
                    time.sleep(0.4)
                    continue

                success, frame = self.camera.read()
                if not success or frame is None:
                    time.sleep(0.05)
                    continue

                frame = cv2.flip(frame, 1)
                annotated_frame = self.process_frame(frame)
                ret, buffer = cv2.imencode(".jpg", annotated_frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
                if ret:
                    with self._frame_condition:
                        self._latest_jpeg_bytes = buffer.tobytes()
                        self._frame_seq += 1
                        self._frame_condition.notify_all()
            except Exception as e:
                print(f"[VideoStreamManager] Worker loop warning: {e}")
                time.sleep(0.1)

    def process_frame(self, frame):
        """
        Runs the complete AI computer vision pipeline on any BGR frame.
        Annotates HUD and updates telemetry & database logs.
        """
        now = time.time()
        dt = now - self.last_frame_time
        self.last_frame_time = now
        if dt > 0:
            self.current_fps = float(round((0.9 * self.current_fps) + (0.1 * (1.0 / dt)), 1))

        duration = 0
        if self.is_monitoring and self.session_start_time:
            duration = int(now - self.session_start_time)

        # 1. Primary Foreground Face & Landmark Detection (TV background faces automatically ignored)
        face_detected, landmarks_2d, landmarks_norm, h, w = self.face_detector.process_frame(frame)

        if face_detected and landmarks_2d is not None:
            # 2. Eye Aspect Ratio & Blinking
            eye_data = self.eye_detector.process(landmarks_2d, fps=max(10.0, self.current_fps))

            # 3. Yawning / MAR
            yawn_data = self.yawn_detector.process(landmarks_2d, fps=max(10.0, self.current_fps))

            # 4. Head Pose Estimation
            head_data = self.head_pose.estimate_pose(landmarks_2d, frame.shape)

            # 5. Drowsiness Classifier Synthesis
            classification = self.classifier.evaluate(eye_data, yawn_data, head_data)

            # Alert synchronization - ONLY active after Start Monitoring is clicked!
            if self.is_monitoring:
                if classification["trigger_alarm"]:
                    alert_manager.trigger_sleep_alarm(
                        duration=Config.SLEEP_ALARM_DURATION,
                        message=classification["alert_reason"] or f"Sleep detected! Warning siren sounding for {int(Config.SLEEP_ALARM_DURATION)}s",
                    )
                elif eye_data.get("eyes_not_detected_alert"):
                    alert_manager.trigger_alert(
                        level="WARNING",
                        message=f"Eyes not detected for {int(eye_data['eyes_not_detected_duration'])}s! Face the camera directly.",
                    )
                else:
                    # Do NOT prematurely force-cancel an active 10s sleep alarm on a single flicker frame;
                    # only clear naturally when the full alarm window expires (or user clicks Stop).
                    alert_manager.clear_alert(force=False)
            else:
                alert_manager.clear_alert(force=True)

            alarm_remaining = float(alert_manager.get_remaining_alarm_seconds())
            is_alarm_ringing = bool(alert_manager.is_active or (alarm_remaining > 0))

            if self.is_monitoring:
                self.score_samples.append(float(classification["drowsiness_score"]))

                if (now - self.last_db_log_time >= self.db_log_cooldown) and self.session_id:
                    if eye_data["prolonged_closure"]:
                        self.total_eye_closure_events += 1
                        self.total_drowsiness_events += 1
                        self.last_db_log_time = now
                        db_manager.log_detection_event(
                            session_id=self.session_id,
                            event_type="prolonged_eye_closure",
                            severity="HIGH",
                            ear_val=eye_data["smoothed_ear"],
                            mar_val=yawn_data["smoothed_mar"],
                            pitch=head_data["pitch"],
                            roll=head_data["roll"],
                            drowsiness_score=classification["drowsiness_score"],
                            details=f"Eyes closed for {eye_data['closed_duration']}s",
                        )
                    elif yawn_data["is_yawning"] and yawn_data["yawn_frames"] == Config.YAWN_CONSECUTIVE_FRAMES:
                        self.total_yawn_events += 1
                        self.last_db_log_time = now
                        db_manager.log_detection_event(
                            session_id=self.session_id,
                            event_type="yawn_detected",
                            severity="MEDIUM",
                            ear_val=eye_data["smoothed_ear"],
                            mar_val=yawn_data["smoothed_mar"],
                            pitch=head_data["pitch"],
                            roll=head_data["roll"],
                            drowsiness_score=classification["drowsiness_score"],
                            details=f"Sustained yawn detected (MAR {yawn_data['smoothed_mar']})",
                        )
                    elif head_data["head_droop"]:
                        self.total_drowsiness_events += 1
                        self.last_db_log_time = now
                        db_manager.log_detection_event(
                            session_id=self.session_id,
                            event_type="head_drop",
                            severity="CRITICAL",
                            ear_val=eye_data["smoothed_ear"],
                            mar_val=yawn_data["smoothed_mar"],
                            pitch=head_data["pitch"],
                            roll=head_data["roll"],
                            drowsiness_score=classification["drowsiness_score"],
                            details=f"Head nodding droop detected (Pitch {head_data['pitch']} deg)",
                        )

            self.latest_telemetry = {
                "session_active": bool(self.is_monitoring),
                "session_id": int(self.session_id) if self.session_id is not None else None,
                "session_duration": int(duration),
                "fps": float(self.current_fps),
                "face_detected": True,
                "eye_status": str(eye_data["eye_status"]),
                "eyes_detected": bool(eye_data.get("eyes_detected", True)),
                "eyes_not_detected_duration": float(eye_data.get("eyes_not_detected_duration", 0.0)),
                "eyes_not_detected_timeout": float(Config.EYES_NOT_DETECTED_TIMEOUT),
                "eyes_not_detected_alert": bool(eye_data.get("eyes_not_detected_alert", False)),
                "ear": float(eye_data["avg_ear"]),
                "smoothed_ear": float(eye_data["smoothed_ear"]),
                "blinks": int(eye_data["blinks"]),
                "blink_rate_bpm": float(eye_data["blink_rate_bpm"]),
                "closed_duration": float(eye_data["closed_duration"]),
                "yawn_status": str(yawn_data["yawn_status"]),
                "mar": float(yawn_data["smoothed_mar"]),
                "total_yawns": int(yawn_data["total_yawns"]),
                "head_pitch": float(head_data["pitch"]),
                "head_roll": float(head_data["roll"]),
                "head_droop": bool(head_data["head_droop"]),
                "posture": str(head_data["posture"]),
                "drowsiness_score": float(classification["drowsiness_score"]),
                "drowsiness_status": str(classification["status"]),
                "alert_active": bool(is_alarm_ringing),
                "alarm_remaining_seconds": float(alarm_remaining),
                "sleep_alarm_duration": float(Config.SLEEP_ALARM_DURATION),
                "alert_message": str(alert_manager.alert_message or classification["alert_reason"]),
                "alert_muted": bool(alert_manager.muted),
                "perclos": float(classification["perclos"]),
                "database_engine": str(db_manager.engine_type),
            }

            annotated = self.face_detector.draw_landmarks(frame, landmarks_2d)
            annotated = self._draw_hud(annotated, self.latest_telemetry)
            return annotated
        else:
            # Face not found or brief dropout
            eye_data = self.eye_detector.process(None, fps=max(10.0, self.current_fps))

            if self.is_monitoring:
                if eye_data.get("prolonged_closure"):
                    # Closed-eye dropout tolerance triggered 10s sleep threshold!
                    alert_manager.trigger_sleep_alarm(
                        duration=Config.SLEEP_ALARM_DURATION,
                        message=f"Sleep detected! Eyes closed for {eye_data['closed_duration']:.1f}s (head/nod tracked).",
                    )
                elif eye_data.get("eyes_not_detected_alert"):
                    alert_manager.trigger_alert(
                        level="WARNING",
                        message="Eyes not detected for 25 seconds! Please face camera.",
                    )
                else:
                    alert_manager.clear_alert(force=False)
            else:
                alert_manager.clear_alert(force=True)

            alarm_remaining = float(alert_manager.get_remaining_alarm_seconds())
            is_alarm_ringing = bool(alert_manager.is_active or (alarm_remaining > 0))
            eye_not_det_dur = float(eye_data.get("eyes_not_detected_duration", 0.0))

            self.latest_telemetry.update({
                "session_active": bool(self.is_monitoring),
                "session_id": int(self.session_id) if self.session_id is not None else None,
                "session_duration": int(duration),
                "fps": float(self.current_fps),
                "face_detected": False,
                "eye_status": str(eye_data.get("eye_status", "Not Detected")),
                "eyes_detected": False,
                "closed_duration": float(eye_data.get("closed_duration", 0.0)),
                "eyes_not_detected_duration": eye_not_det_dur,
                "eyes_not_detected_timeout": float(Config.EYES_NOT_DETECTED_TIMEOUT),
                "eyes_not_detected_alert": bool(eye_data.get("eyes_not_detected_alert", False)),
                "yawn_status": "Not Detected",
                "drowsiness_status": "Drowsy" if eye_data.get("prolonged_closure") else ("Eyes Not Detected" if eye_data.get("eyes_not_detected_alert") else "Searching..."),
                "alert_active": bool(is_alarm_ringing),
                "alarm_remaining_seconds": float(alarm_remaining),
                "alert_message": str(alert_manager.alert_message if is_alarm_ringing else ("Eyes not detected: align face with camera" if eye_not_det_dur > 0 else "Align face within camera frame")),
            })
            annotated = self.face_detector.draw_landmarks(frame, None)
            annotated = self._draw_no_face_hud(annotated)
            return annotated

    def _draw_hud(self, frame, telem):
        """Draws clean, high-precision telemetry HUD on the video frame."""
        h, w = frame.shape[:2]
        status = telem["drowsiness_status"]

        status_colors = {
            "Awake": (129, 185, 16),
            "Warning": (41, 139, 229),
            "Drowsy": (72, 29, 225),
        }
        accent = status_colors.get(status, (41, 139, 229))

        overlay = frame.copy()
        cv2.rectangle(overlay, (0, 0), (w, 55), (17, 13, 12), -1)
        cv2.rectangle(overlay, (0, h - 45), (w, h), (17, 13, 12), -1)
        cv2.addWeighted(overlay, 0.80, frame, 0.20, 0, frame)

        cv2.putText(frame, f"VIGIL//AI OPTICAL TELEMETRY | FPS: {telem['fps']}", (16, 26), cv2.FONT_HERSHEY_DUPLEX, 0.48, (196, 208, 214), 1, cv2.LINE_AA)

        if telem["session_active"]:
            mins, secs = divmod(telem["session_duration"], 60)
            dur_str = f"SESSION ACTIVE: {mins:02d}:{secs:02d}"
            cv2.putText(frame, dur_str, (16, 46), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (41, 139, 229), 1, cv2.LINE_AA)
            badge_text = f"STATE: {status.upper()}"
            cv2.putText(frame, badge_text, (w - 230, 32), cv2.FONT_HERSHEY_DUPLEX, 0.60, accent, 1, cv2.LINE_AA)
        else:
            cv2.putText(frame, "STANDBY // READY FOR NEW SESSION", (16, 46), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (129, 185, 16), 1, cv2.LINE_AA)
            cv2.putText(frame, "MODE: STANDBY", (w - 210, 32), cv2.FONT_HERSHEY_DUPLEX, 0.56, (129, 185, 16), 1, cv2.LINE_AA)

        stat_line = f"EAR: {telem['smoothed_ear']:.2f} ({telem['eye_status']}) | CLOSED: {telem['closed_duration']:.1f}s | MAR: {telem['mar']:.2f} | FATIGUE: {telem['drowsiness_score']:.0f}%"
        cv2.putText(frame, stat_line, (16, h - 16), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (196, 208, 214), 1, cv2.LINE_AA)

        # Critical Drowsiness Alert Overlay Banner (ONLY when actively monitoring!)
        rem = telem.get("alarm_remaining_seconds", 0.0)
        if telem["session_active"] and (telem["alert_active"] or status == "Drowsy" or rem > 0):
            alert_bar = frame.copy()
            cv2.rectangle(alert_bar, (0, int(h * 0.35)), (w, int(h * 0.65)), (40, 15, 140), -1)
            cv2.addWeighted(alert_bar, 0.82, frame, 0.18, 0, frame)

            if rem > 0:
                header_text = f"! SLEEP DETECTED - ALARM ACTIVE ({int(math.ceil(rem))}s) !"
            else:
                header_text = "! FATIGUE / DROWSINESS ALERT !"

            msg = telem.get("alert_message", "PROLONGED EYE CLOSURE DETECTED").upper()
            cv2.putText(frame, header_text, (int(w * 0.06), int(h * 0.47)), cv2.FONT_HERSHEY_DUPLEX, 0.70, (255, 255, 255), 2, cv2.LINE_AA)
            cv2.putText(frame, msg, (int(w * 0.06), int(h * 0.56)), cv2.FONT_HERSHEY_SIMPLEX, 0.46, (214, 208, 196), 1, cv2.LINE_AA)

        return frame

    def _draw_no_face_hud(self, frame):
        """Draws targeting crosshair and searching prompt when face is out of frame."""
        h, w = frame.shape[:2]
        overlay = frame.copy()
        cv2.rectangle(overlay, (0, 0), (w, 55), (17, 13, 12), -1)
        cv2.rectangle(overlay, (0, h - 40), (w, h), (17, 13, 12), -1)
        cv2.addWeighted(overlay, 0.80, frame, 0.20, 0, frame)

        cv2.putText(frame, f"VIGIL//AI OPTICAL TELEMETRY | FPS: {self.current_fps}", (16, 26), cv2.FONT_HERSHEY_DUPLEX, 0.48, (196, 208, 214), 1, cv2.LINE_AA)
        if not self.is_monitoring:
            cv2.putText(frame, "STANDBY // READY FOR NEW SESSION", (16, 46), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (129, 185, 16), 1, cv2.LINE_AA)

        cx, cy = int(w / 2), int(h / 2)
        cv2.circle(frame, (cx, cy), 70, (41, 139, 229), 1, cv2.LINE_AA)
        cv2.line(frame, (cx - 90, cy), (cx + 90, cy), (41, 139, 229), 1, cv2.LINE_AA)
        cv2.line(frame, (cx, cy - 90), (cx, cy + 90), (41, 139, 229), 1, cv2.LINE_AA)
        cv2.putText(frame, "ALIGN FACE IN RETICLE", (cx - 105, cy + 115), cv2.FONT_HERSHEY_SIMPLEX, 0.50, (41, 139, 229), 1, cv2.LINE_AA)

        rem = self.latest_telemetry.get("alarm_remaining_seconds", 0.0)
        not_det_dur = self.latest_telemetry.get("eyes_not_detected_duration", 0.0)
        if self.is_monitoring and (self.latest_telemetry.get("alert_active") or rem > 0):
            alert_bar = frame.copy()
            cv2.rectangle(alert_bar, (0, int(h * 0.35)), (w, int(h * 0.65)), (40, 15, 140), -1)
            cv2.addWeighted(alert_bar, 0.82, frame, 0.18, 0, frame)
            cv2.putText(frame, f"! SLEEP DETECTED - ALARM ACTIVE ({int(math.ceil(max(1.0, rem)))}s) !", (int(w * 0.06), int(h * 0.47)), cv2.FONT_HERSHEY_DUPLEX, 0.70, (255, 255, 255), 2, cv2.LINE_AA)
            cv2.putText(frame, self.latest_telemetry.get("alert_message", "CLICK STOP SIREN POPUP").upper(), (int(w * 0.06), int(h * 0.56)), cv2.FONT_HERSHEY_SIMPLEX, 0.46, (214, 208, 196), 1, cv2.LINE_AA)
        elif self.is_monitoring and self.latest_telemetry.get("eyes_not_detected_alert"):
            alert_bar = frame.copy()
            cv2.rectangle(alert_bar, (0, int(h * 0.35)), (w, int(h * 0.65)), (40, 15, 140), -1)
            cv2.addWeighted(alert_bar, 0.82, frame, 0.18, 0, frame)
            cv2.putText(frame, "! WARNING: EYES NOT DETECTED (25s) !", (int(w * 0.06), int(h * 0.47)), cv2.FONT_HERSHEY_DUPLEX, 0.70, (255, 255, 255), 2, cv2.LINE_AA)
            cv2.putText(frame, "PLEASE RE-ALIGN FACE TOWARDS CAMERA", (int(w * 0.10), int(h * 0.56)), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (214, 208, 196), 1, cv2.LINE_AA)
            cv2.putText(frame, f"Status: WARNING - Eyes not detected for {int(not_det_dur)}s (Limit: 25s)", (16, h - 14), cv2.FONT_HERSHEY_SIMPLEX, 0.44, (72, 29, 225), 1, cv2.LINE_AA)
        elif not self.is_monitoring:
            cv2.putText(frame, "Standby preview active - Click START MONITORING when ready", (16, h - 14), cv2.FONT_HERSHEY_SIMPLEX, 0.44, (129, 185, 16), 1, cv2.LINE_AA)
        elif not_det_dur > 0:
            cv2.putText(frame, f"Status: Eyes not detected ({int(not_det_dur)}s / 25s) - Align face with reticle", (16, h - 14), cv2.FONT_HERSHEY_SIMPLEX, 0.44, (41, 139, 229), 1, cv2.LINE_AA)
        else:
            cv2.putText(frame, "Status: Monitoring active - Waiting for facial landmark acquisition...", (16, h - 14), cv2.FONT_HERSHEY_SIMPLEX, 0.44, (140, 145, 155), 1, cv2.LINE_AA)
        return frame

    def generate_frames(self):
        """Non-blocking consumer generator for Flask MJPEG /video_feed stream."""
        self.ensure_worker_running()
        last_seen_seq = -1

        while True:
            jpeg_bytes = None
            with self._frame_condition:
                if self._frame_seq == last_seen_seq:
                    self._frame_condition.wait(timeout=0.5)
                if self._latest_jpeg_bytes is not None:
                    jpeg_bytes = self._latest_jpeg_bytes
                    last_seen_seq = self._frame_seq

            if jpeg_bytes is not None:
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n\r\n" + jpeg_bytes + b"\r\n"
                )
            else:
                time.sleep(0.05)


# Global video stream manager
stream_manager = VideoStreamManager()
