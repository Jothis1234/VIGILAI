"""
SleepAI - Alert Management System
Handles high-decibel compressed multi-tone audio alarms across redundant OS audio backends
(PortAudio sounddevice + Windows MCI wave/mpegvideo + winsound fallback) plus native Windows
top-most desktop popups so the alarm pierces loud TV/room noise and works even when minimized.
"""
import os
import sys
import math
import struct
import wave
import time
import threading
import subprocess
import numpy as np
from pathlib import Path
from config import Config

# Optional PortAudio (sounddevice) for unblockable direct hardware output
try:
    import sounddevice as sd
    HAS_SOUNDDEVICE = True
except Exception:
    HAS_SOUNDDEVICE = False

# Optional winsound for fallback Windows sound playback
try:
    import winsound
    HAS_WINSOUND = True
except ImportError:
    HAS_WINSOUND = False


class AlertManager:
    _instance = None
    _lock = threading.Lock()

    def __new__(cls, *args, **kwargs):
        if not cls._instance:
            with cls._lock:
                if not cls._instance:
                    cls._instance = super(AlertManager, cls).__new__(cls)
                    cls._instance._init_manager()
        return cls._instance

    def _init_manager(self):
        self.muted = False
        self.is_active = False
        self.last_alert_time = 0.0
        self.cooldown_period = 1.8
        self.alert_message = ""
        self.alert_level = "NORMAL"
        self.sound_file = Path(Config.STATIC_FOLDER) / "sounds" / "alert.wav"
        self.on_acknowledge = None  # Optional callback (e.g. resets eye closure timer)
        self.on_restore_window = None  # Optional callback registered by desktop launcher for thread-safe GUI restore

        # 10-Second Sustained Alarm State
        self.alarm_duration = float(getattr(Config, "SLEEP_ALARM_DURATION", 10.0))
        self.alarm_end_time = 0.0
        self.alarm_thread_running = False
        self._stop_event = threading.Event()
        self.snooze_until = 0.0
        self.dialog_active = False
        self._mac_dialog_proc = None
        self._pcm_float32 = None
        self._sample_rate = 44100

        # Ensure ultra-high-penetration alert.wav and in-memory PCM buffer exist
        self.ensure_alert_sound()

    def ensure_alert_sound(self):
        """Synthesizes a compressed high-decibel emergency siren WAV + PCM buffer."""
        try:
            self.sound_file.parent.mkdir(parents=True, exist_ok=True)
            self._generate_alert_wav(self.sound_file)
        except Exception as e:
            print(f"[AlertManager] Error ensuring alert sound: {e}")

    def _generate_alert_wav(self, file_path):
        """
        Generates an industrial-grade dual-band sweeping emergency siren (1500Hz - 3200Hz)
        with dissonant overtone and soft-clip saturation (tanh) for maximal perceived loudness
        over loud television audio, music, or room noise.
        """
        sr = self._sample_rate
        duration = 1.5  # seconds per seamless cycle
        num_samples = int(sr * duration)

        t = np.arange(num_samples, dtype=np.float64) / sr
        # Urgent 8.0 Hz warble sweep across peak human hearing band (1500 Hz - 3150 Hz)
        sweep_freq = 2325.0 + 825.0 * np.sin(2.0 * np.pi * 8.0 * t)
        phase1 = np.cumsum(2.0 * np.pi * sweep_freq / sr)

        # Piercing beating harmonic overtone at 2750 Hz + 3100 Hz pulse
        tone1 = np.sin(phase1)
        tone_sq = np.where(tone1 >= 0.0, 1.0, -1.0)
        tone2 = np.sin(2.0 * np.pi * 2780.0 * t)

        raw_mix = (0.50 * tone1) + (0.30 * tone_sq) + (0.35 * tone2)
        # Soft-clip saturation boosts average RMS loudness dramatically (+6-8 dB perceived volume)
        compressed = np.tanh(2.4 * raw_mix)
        compressed /= max(1e-6, float(np.max(np.abs(compressed))))

        # Tiny fade at boundaries to avoid clicks
        fade_len = int(0.008 * sr)
        if fade_len > 0 and num_samples > 2 * fade_len:
            fade = np.linspace(0.0, 1.0, fade_len)
            compressed[:fade_len] *= fade
            compressed[-fade_len:] *= fade[::-1]

        self._pcm_float32 = (compressed * 0.98).astype(np.float32)
        int16_data = np.clip(compressed * 32700.0, -32768, 32767).astype("<i2")

        try:
            with wave.open(str(file_path), "wb") as wav_file:
                wav_file.setnchannels(1)
                wav_file.setsampwidth(2)
                wav_file.setframerate(sr)
                wav_file.writeframes(int16_data.tobytes())
            print(f"[AlertManager] Synthesized high-RMS emergency siren at {file_path}")
        except Exception as e:
            if not Path(file_path).exists():
                import tempfile
                fallback_wav = Path(tempfile.gettempdir()) / "vigilai_alert.wav"
                with wave.open(str(fallback_wav), "wb") as wav_file:
                    wav_file.setnchannels(1)
                    wav_file.setsampwidth(2)
                    wav_file.setframerate(sr)
                    wav_file.writeframes(int16_data.tobytes())
                self.sound_file = fallback_wav
                print(f"[AlertManager] Using temp alert WAV at {fallback_wav} ({e})")

    def trigger_sleep_alarm(self, duration=None, message="Sleep detected! Warning siren sounding for 10s", show_popup=True):
        """
        Triggers a sustained ultra-loud warning siren for `duration` seconds
        and launches a native top-most Windows desktop popup centered on screen.
        """
        now = time.time()
        if now < self.snooze_until:
            return

        if duration is None:
            duration = self.alarm_duration

        self.is_active = True
        self.alert_level = "DROWSY"
        self.alert_message = message

        if now + duration > self.alarm_end_time:
            self.alarm_end_time = now + duration

        # 1. Start multi-channel acoustic alarm thread
        if not self.muted and not self.alarm_thread_running:
            self._stop_event.clear()
            threading.Thread(target=self._sustained_alarm_worker, daemon=True).start()

        # 2. Launch native Windows Top-Most Desktop Popup on top of all apps/Desktop
        if show_popup and not self.dialog_active:
            threading.Thread(target=self._show_desktop_topmost_dialog, daemon=True).start()

    def trigger_test_alarm(self, duration=3.0):
        """Fires a real-world audible siren test so operator can verify loudness against TV/ambient noise."""
        self.snooze_until = 0.0
        self.trigger_sleep_alarm(
            duration=duration,
            message=f"TEST SIREN ACTIVE ({int(duration)}s) - Verifying speaker penetration",
            show_popup=False,
        )

    def trigger_alert(self, level="DROWSY", message="Prolonged eye closure detected!"):
        """Triggers audio and visual alert."""
        if level in ("DROWSY", "CRITICAL"):
            self.trigger_sleep_alarm(duration=self.alarm_duration, message=message)
        elif level == "TEST":
            self.trigger_test_alarm(duration=3.0)
        else:
            now = time.time()
            if now < self.snooze_until:
                return
            self.is_active = True
            self.alert_level = level
            self.alert_message = message
            if now + 4.0 > self.alarm_end_time:
                self.alarm_end_time = now + 4.0
            if not self.muted and not self.alarm_thread_running:
                self._stop_event.clear()
                threading.Thread(target=self._sustained_alarm_worker, daemon=True).start()

    def _focus_main_app_window(self):
        """Restores and brings the main VIGIL AI window to the foreground cleanly."""
        if callable(self.on_restore_window):
            try:
                self.on_restore_window()
                return
            except Exception as e:
                print(f"[AlertManager] Restore callback warning: {e}")

        if sys.platform == "darwin":
            try:
                subprocess.run(
                    ["osascript", "-e", 'tell application "System Events" to set frontmost of process "VIGILAI" to true'],
                    check=False,
                    capture_output=True,
                )
            except Exception:
                pass
            return

        if sys.platform != "win32":
            return

        try:
            import ctypes
            user32 = ctypes.windll.user32

            found_hwnd = None
            for win_title in [
                "VIGIL//AI — Sleep & Drowsiness Detection System",
                "Optical Telemetry & Live Vigilance Stream — VIGIL//AI",
                "SleepAI",
            ]:
                hwnd = user32.FindWindowW(None, win_title)
                if hwnd:
                    found_hwnd = hwnd
                    break

            # EnumWindows substring fallback in case title varies
            if not found_hwnd:
                WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
                matches = []

                def enum_cb(hwnd, lparam):
                    if user32.IsWindowVisibleW(hwnd):
                        length = user32.GetWindowTextLengthW(hwnd)
                        if length > 0:
                            buf = ctypes.create_unicode_buffer(length + 1)
                            user32.GetWindowTextW(hwnd, buf, length + 1)
                            if "VIGIL//AI" in buf.value or "SleepAI" in buf.value:
                                matches.append(hwnd)
                    return True

                user32.EnumWindows(WNDENUMPROC(enum_cb), 0)
                if matches:
                    found_hwnd = matches[0]

            if found_hwnd:
                user32.ShowWindow(found_hwnd, 9)  # SW_RESTORE
                user32.SetForegroundWindow(found_hwnd)
        except Exception as e:
            print(f"[AlertManager] Window focus notice: {e}")

    def _show_desktop_topmost_dialog(self):
        """
        Displays a native system-modal top-most alert dialog in the center of the user's screen.
        Appears ON TOP of whatever the user is doing (Word, Chrome, TV/Desktop, VS Code, etc.).
        Clicking OK or pressing Enter immediately silences the siren and brings back monitoring.
        """
        if self.dialog_active:
            return
        self.dialog_active = True
        try:
            if sys.platform == "darwin":
                mac_script = (
                    'display alert "VIGIL AI - EMERGENCY SLEEP ALERT" '
                    'message "DROWSINESS / SLEEP DETECTED! Click STOP SIREN to silence the alarm and return to Monitoring." '
                    'buttons {"STOP SIREN"} default button "STOP SIREN" as critical'
                )
                self._mac_dialog_proc = subprocess.Popen(["osascript", "-e", mac_script])
                self._mac_dialog_proc.wait()
                self._mac_dialog_proc = None
                self.clear_alert(force=True)
                if callable(self.on_acknowledge):
                    try:
                        self.on_acknowledge()
                    except Exception:
                        pass
                self._focus_main_app_window()
                return

            if sys.platform != "win32":
                return

            import ctypes
            user32 = ctypes.windll.user32

            # System-Modal Top-Most Alert Dialog centered on primary screen
            # 0x00040000: MB_TOPMOST (Always on top of all windows on desktop)
            # 0x00001000: MB_SYSTEMMODAL
            # 0x00000010: MB_ICONSTOP (Note: PortAudio/MCI audio runs independently so chime won't cut siren!)
            # 0x00010000: MB_SETFOREGROUND
            flags = 0x00040000 | 0x00001000 | 0x00000010 | 0x00010000 | 0x00000000
            dialog_title = "VIGIL//AI - EMERGENCY SLEEP ALERT"
            dialog_text = (
                "DROWSINESS / SLEEP DETECTED!\n\n"
                "The emergency sleep siren is sounding in the background.\n\n"
                "Click 'OK' or press Enter / Space to STOP SIREN\n"
                "and return to the Monitoring window."
            )
            ret = user32.MessageBoxW(0, dialog_text, dialog_title, flags)

            print(f"[AlertManager] Desktop Top-Most Dialog closed (ret={ret}). Stopping siren.")
            self.clear_alert(force=True)
            if callable(self.on_acknowledge):
                try:
                    self.on_acknowledge()
                except Exception:
                    pass
            # Bring main app window up onto monitoring view
            self._focus_main_app_window()
        except Exception as e:
            print(f"[AlertManager] Top-most dialog error: {e}")
        finally:
            self.dialog_active = False

    def _boost_process_wave_volume(self):
        """Ensures Windows per-process waveOut volume is maximized (100%)."""
        if sys.platform != "win32":
            return
        try:
            import ctypes
            ctypes.windll.winmm.waveOutSetVolume(0, 0xFFFFFFFF)
        except Exception:
            pass

    def _play_with_sounddevice(self):
        """Streams PCM directly via PortAudio so MessageBoxW / autoplay cannot stop it."""
        if not HAS_SOUNDDEVICE or self._pcm_float32 is None:
            return False
        stream = None
        try:
            # Query output sample rate cleanly (handle 44100 or 48000 hardware)
            try:
                dev_info = sd.query_devices(kind="output")
                hw_sr = int(dev_info.get("default_samplerate", 44100))
            except Exception:
                hw_sr = 44100

            samples = self._pcm_float32
            if hw_sr != self._sample_rate and hw_sr > 8000:
                # Linearly resample in numpy so frequency pitch stays exact on 48kHz devices
                old_idx = np.linspace(0.0, 1.0, len(samples), endpoint=False)
                new_len = int(len(samples) * (hw_sr / float(self._sample_rate)))
                new_idx = np.linspace(0.0, 1.0, new_len, endpoint=False)
                samples = np.interp(new_idx, old_idx, samples).astype(np.float32)
            else:
                hw_sr = self._sample_rate

            chunk_size = 2048
            total_len = len(samples)
            pos = 0
            stream = sd.OutputStream(samplerate=hw_sr, channels=1, dtype="float32", blocksize=chunk_size)
            stream.start()

            while time.time() < self.alarm_end_time and self.is_active and not self.muted and not self._stop_event.is_set():
                end = pos + chunk_size
                if end <= total_len:
                    chunk = samples[pos:end]
                    pos = 0 if end == total_len else end
                else:
                    rem = total_len - pos
                    chunk = np.concatenate([samples[pos:], samples[:chunk_size - rem]])
                    pos = chunk_size - rem
                stream.write(chunk.reshape(-1, 1))
            return True
        except Exception as e:
            print(f"[AlertManager] sounddevice playback fallback ({e})")
            return False
        finally:
            if stream is not None:
                try:
                    stream.stop()
                    stream.close()
                except Exception:
                    pass

    def _play_with_mci(self):
        """Plays WAV at max MCI volume (1000) on independent mpegvideo device channel (Windows) or afplay (macOS)."""
        if not self.sound_file.exists():
            return False
        if sys.platform == "darwin":
            try:
                while time.time() < self.alarm_end_time and self.is_active and not self.muted and not self._stop_event.is_set():
                    proc = subprocess.Popen(["afplay", str(self.sound_file)])
                    while proc.poll() is None:
                        if time.time() >= self.alarm_end_time or not self.is_active or self.muted or self._stop_event.is_set():
                            proc.terminate()
                            break
                        time.sleep(0.1)
                return True
            except Exception as e:
                print(f"[AlertManager] macOS afplay fallback warning ({e})")
                return False
        if sys.platform != "win32":
            return False
        try:
            import ctypes
            winmm = ctypes.windll.winmm
            alias = f"sleepai_siren_{threading.get_ident()}"
            wav_str = str(self.sound_file)
            r_open = winmm.mciSendStringW(f'open "{wav_str}" type mpegvideo alias {alias}', None, 0, 0)
            if r_open != 0:
                return False
            try:
                winmm.mciSendStringW(f"setaudio {alias} volume to 1000", None, 0, 0)
                winmm.mciSendStringW(f"play {alias} repeat", None, 0, 0)
                while time.time() < self.alarm_end_time and self.is_active and not self.muted and not self._stop_event.is_set():
                    if self._stop_event.wait(timeout=0.1):
                        break
            finally:
                winmm.mciSendStringW(f"stop {alias}", None, 0, 0)
                winmm.mciSendStringW(f"close {alias}", None, 0, 0)
            return True
        except Exception as e:
            print(f"[AlertManager] MCI playback warning ({e})")
            return False

    def _sustained_alarm_worker(self):
        """Worker thread executing reliable multi-tier audio siren."""
        self.alarm_thread_running = True
        try:
            if self.muted:
                return
            self._boost_process_wave_volume()

            # Tier 1: Direct PortAudio (sounddevice) - immune to MessageBoxW & WebView restrictions
            played = self._play_with_sounddevice()

            # Tier 2: Windows MCI mpegvideo at max 1000 volume (if sounddevice unavailable/failed)
            if not played and not self._stop_event.is_set() and time.time() < self.alarm_end_time and not self.muted:
                played = self._play_with_mci()

            # Tier 3: Classic winsound fallback
            if not played and HAS_WINSOUND and self.sound_file.exists() and not self._stop_event.is_set():
                winsound.PlaySound(str(self.sound_file), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_LOOP)
                while time.time() < self.alarm_end_time and self.is_active and not self.muted and not self._stop_event.is_set():
                    if self._stop_event.wait(timeout=0.1):
                        break
        except Exception as e:
            print(f"[AlertManager] Sustained alarm error: {e}")
        finally:
            try:
                if HAS_WINSOUND:
                    winsound.PlaySound(None, winsound.SND_PURGE)
            except Exception:
                pass
            self.alarm_thread_running = False

    def clear_alert(self, force=False):
        """Clears alert state and immediately silences siren audio and desktop popup."""
        now = time.time()
        if force or now >= self.alarm_end_time:
            self.is_active = False
            self.alarm_end_time = 0.0
            self._stop_event.set()
            self.alert_level = "NORMAL"
            self.alert_message = "Awake and Alert"
            if force:
                self.snooze_until = now + 5.5

            try:
                if HAS_WINSOUND:
                    winsound.PlaySound(None, winsound.SND_PURGE)
            except Exception:
                pass

            if force:
                if self._mac_dialog_proc is not None:
                    try:
                        self._mac_dialog_proc.terminate()
                    except Exception:
                        pass
                    self._mac_dialog_proc = None
                if sys.platform == "win32":
                    try:
                        import ctypes
                        user32 = ctypes.windll.user32
                        hwnd = user32.FindWindowW(None, "VIGIL//AI - EMERGENCY SLEEP ALERT")
                        if hwnd:
                            user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
                    except Exception:
                        pass

    def mute(self):
        self.muted = True
        self.clear_alert(force=True)

    def unmute(self):
        self.muted = False

    def toggle_mute(self):
        self.muted = not self.muted
        if self.muted:
            self.clear_alert(force=True)
        return self.muted

    def get_remaining_alarm_seconds(self):
        """Returns remaining seconds for active alarm, or 0.0 if inactive."""
        now = time.time()
        if self.is_active and self.alarm_end_time > now:
            return float(round(self.alarm_end_time - now, 1))
        return 0.0

    def get_state(self):
        remaining = self.get_remaining_alarm_seconds()
        return {
            "active": bool(self.is_active),
            "muted": bool(self.muted),
            "level": str(self.alert_level),
            "message": str(self.alert_message),
            "alarm_duration": float(self.alarm_duration),
            "remaining_seconds": float(remaining),
            "timestamp": float(time.time()),
        }


# Global singleton
alert_manager = AlertManager()
