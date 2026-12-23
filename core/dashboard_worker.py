"""
PhysioLens — Dashboard Capture Worker
========================================
Runs the SAME pipeline as main.py (camera -> face mesh -> rPPG ->
biometrics) but on a background thread, headless (no cv2.imshow),
so a Dash app on the main thread can poll it for the browser UI.

Nothing in core/camera.py, core/face_detector.py, core/signal_processor.py,
or core/biometrics.py changes — Phase 3 only adds a thread-safe shell
around Phase 1 + Phase 2.
"""

import threading
import time
import base64

import cv2
import numpy as np

from core.camera import CameraManager
from core.face_detector import FaceDetector
from core.signal_processor import extract_roi_green, highlight_roi
from core.biometrics import BiometricState
from core.landmarks import FOREHEAD, LEFT_CHEEK, RIGHT_CHEEK, LEFT_EYE, RIGHT_EYE
from core.demo_playback import DemoPlayback, IDLE_TIMEOUT_S
from core.session_recorder import SessionRecorder
from core.report_generator import generate_report
from core.stability import StabilityMonitor
from core.card_generator import generate_card
from config import AUTO_CARD_ENABLED, FEEDBACK_URL

import json
import os

_CARDS_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "output_cards")

try:
    import winsound
    _HAS_WINSOUND = True
except ImportError:
    _HAS_WINSOUND = False

MAX_CONSECUTIVE_ERRORS = 15   # trip the watchdog after this many bad frames in a row


def _compute_ear(landmarks, eye_idx, w, h):
    """Identical EAR helper to main.py — kept in sync deliberately."""
    pts = np.array(
        [[landmarks.landmark[i].x * w, landmarks.landmark[i].y * h] for i in eye_idx],
        dtype=np.float64,
    )
    A = np.linalg.norm(pts[1] - pts[5])
    B = np.linalg.norm(pts[2] - pts[4])
    C = np.linalg.norm(pts[0] - pts[3])
    return (A + B) / (2.0 * C) if C > 1e-6 else 0.30


class DashboardWorker:
    """
    Owns the camera + face mesh + biometric state on a dedicated thread.

    The Dash app (main thread) never touches OpenCV or MediaPipe directly —
    it only calls get_frame_jpeg() and get_snapshot(), both of which take
    a lock for a fast, consistent read.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._running = False
        self._thread = None

        self._frame_jpeg_b64 = None   # latest encoded frame, ready for <img>
        self.state = BiometricState()

        self.camera = CameraManager()
        self.detector = FaceDetector()
        self.face_detected = False

        # Optional audible heartbeat (Phase 4)
        self.sound_enabled = False
        self._sound_thread = None
        self.sound_supported = _HAS_WINSOUND

        # Phase 5 — resilience & demo mode
        self._consecutive_errors = 0
        self.last_error = None
        self.restart_count = 0
        self._last_face_time = time.time()
        self.demo = DemoPlayback()
        self.demo_active = False

        # Accounts + sessions + auto card
        self.owner = "guest"
        self.recorder = SessionRecorder(owner=self.owner)
        self.stability = StabilityMonitor()
        self.auto_card = None            # {filename, url, at} once generated
        self.last_session_files = None   # set by finish_session()
        self._last_alert_beep = 0.0

    # ── lifecycle ──────────────────────────────────────────────
    def start(self):
        if self._running:
            return
        self.camera.open()
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

        self._sound_thread = threading.Thread(target=self._beep_loop, daemon=True)
        self._sound_thread.start()

    def stop(self):
        self._running = False
        if self._thread is not None:
            self._thread.join(timeout=2.0)
        if self._sound_thread is not None:
            self._sound_thread.join(timeout=1.0)
        self.camera.release()
        self.detector.close()

    def set_sound_enabled(self, enabled: bool):
        self.sound_enabled = bool(enabled) and self.sound_supported

    def set_owner(self, username: str):
        """Attach subsequent session recording to this account/guest."""
        username = username or "guest"
        if username == self.owner:
            return
        self.owner = username
        if len(self.recorder.samples) < 5:
            self.recorder = SessionRecorder(owner=username)
        else:
            self.finish_session()
            self.recorder = SessionRecorder(owner=username)

    def finish_session(self):
        """
        Save the current session (JSON + CSV) and generate its HTML
        report, then start a fresh recorder. Returns a dict of file
        paths, or None when there was too little data to save.
        """
        json_path, csv_path = self.recorder.finish()
        self.recorder = SessionRecorder(owner=self.owner)
        if not json_path:
            return None
        with open(json_path) as f:
            payload = json.load(f)
        report_path = generate_report(payload)
        self.last_session_files = {
            "json": json_path, "csv": csv_path, "report": report_path,
        }
        return self.last_session_files

    # ── heartbeat beep loop (its own thread — never blocks capture) ──
    def _beep_loop(self):
        """
        Beeps once per detected heartbeat interval, derived from the
        live BPM estimate. Runs independently of the capture loop so a
        beep (blocking ~60ms on Windows) never stalls frame processing.
        Silently does nothing on non-Windows platforms (no winsound).
        """
        while self._running:
            if (self.sound_supported and self.state.drowsiness_alert
                    and time.time() - self._last_alert_beep > 4.0):
                self._last_alert_beep = time.time()
                try:
                    for _ in range(3):
                        winsound.Beep(1250, 130)
                        time.sleep(0.08)
                except Exception:
                    pass
                continue
            if self.sound_enabled and self.sound_supported and self.state.bpm:
                try:
                    winsound.Beep(880, 60)
                except Exception:
                    pass
                interval = max(60.0 / self.state.bpm, 0.25)
                time.sleep(interval)
            else:
                time.sleep(0.2)

    # ── main capture loop (background thread) ────────────────
    def _loop(self):
        while self._running:
            try:
                self._process_one_frame()
                self._consecutive_errors = 0
            except Exception as exc:
                self._consecutive_errors += 1
                self.last_error = f"{type(exc).__name__}: {exc}"
                print(f"[WARN] frame error ({self._consecutive_errors}/{MAX_CONSECUTIVE_ERRORS}): {self.last_error}")
                time.sleep(0.05)

                if self._consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
                    self._reinit_pipeline()

    def _reinit_pipeline(self):
        """
        Watchdog recovery: too many bad frames in a row usually means the
        camera handle or MediaPipe graph got into a bad state (USB glitch,
        webcam unplugged/replugged, app losing device focus). Tear down
        and rebuild the camera + detector rather than let the booth screen
        freeze on a stale frame for the rest of the exhibition.
        """
        print("[WATCHDOG] Too many consecutive errors — reinitialising camera + detector…")
        try:
            self.camera.release()
        except Exception:
            pass
        try:
            self.detector.close()
        except Exception:
            pass

        time.sleep(0.5)
        self.camera = CameraManager()
        self.detector = FaceDetector()
        self._consecutive_errors = 0
        self.restart_count += 1
        print(f"[WATCHDOG] Reinit #{self.restart_count} complete.")

        try:
            self.camera.open()
        except SystemExit:
            # CameraManager.open() calls sys.exit() if no webcam is found at
            # all — that's fine for main.py's one-shot startup, but this is
            # a long-running booth thread, so swallow it and keep retrying
            # instead of taking the whole Dash server down with it.
            print("[WATCHDOG] No webcam found on reinit — will retry.")

    def _process_one_frame(self):
        w, h = self.camera.width, self.camera.height
        self.state.tick()

        ret, frame = self.camera.read()
        if not ret:
            time.sleep(0.01)
            return

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = self.detector.process(rgb)
        face_detected = results.multi_face_landmarks is not None
        self.face_detected = face_detected

        now = time.time()
        if face_detected:
            self._last_face_time = now
            if self.demo_active:
                self.demo_active = False
                self.demo.reset()
        elif (now - self._last_face_time) >= IDLE_TIMEOUT_S:
            self.demo_active = True

        if face_detected:
            lms = results.multi_face_landmarks[0]

            g_vals = [
                extract_roi_green(rgb, lms, FOREHEAD, w, h),
                extract_roi_green(rgb, lms, LEFT_CHEEK, w, h),
                extract_roi_green(rgb, lms, RIGHT_CHEEK, w, h),
            ]
            valid = [v for v in g_vals if v is not None]
            if valid:
                mean_g = float(np.mean(valid))
                self.state.push_green(mean_g)
                nose = lms.landmark[1]
                self.state.update_face_quality((nose.x, nose.y), mean_g)

            ear_l = _compute_ear(lms, LEFT_EYE, w, h)
            ear_r = _compute_ear(lms, RIGHT_EYE, w, h)
            self.state.update_ear((ear_l + ear_r) / 2.0)

            if self.state.should_estimate:
                self.state.run_estimation()

            self.recorder.record(
                bpm=self.state.bpm, sdnn=self.state.sdnn,
                resp_rate=self.state.resp_rate,
                blink_rate=self.state.blink_rate,
                perclos=self.state.perclos, ear=self.state.ear_current,
                sqi=self.state.sqi, quality=self.state.quality,
            )

            if AUTO_CARD_ENABLED and not self.demo_active:
                if self.stability.feed(self.state.bpm, self.state.sqi):
                    self._generate_auto_card()

            if self.state.should_draw_tess:
                self.detector.draw_tesselation(frame, lms)

            highlight_roi(frame, lms, FOREHEAD, w, h, (0, 230, 110), 0.18)
            highlight_roi(frame, lms, LEFT_CHEEK, w, h, (0, 200, 230), 0.18)
            highlight_roi(frame, lms, RIGHT_CHEEK, w, h, (200, 100, 230), 0.18)

        # JPEG-encode for the browser (~70% quality keeps it light on CPU)
        ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
        if ok:
            b64 = base64.b64encode(buf).decode("ascii")
            with self._lock:
                self._frame_jpeg_b64 = b64

    def _generate_auto_card(self):
        """Stable reading reached — mint the visitor's card."""
        try:
            snap = self.get_snapshot()
            snap["feedback_url"] = FEEDBACK_URL or None
            img, card_id = generate_card(snap)
            os.makedirs(_CARDS_DIR, exist_ok=True)
            filename = f"{card_id}.png"
            img.save(os.path.join(_CARDS_DIR, filename))
            self.auto_card = {"filename": filename,
                              "at": time.strftime("%H:%M:%S")}
            print(f"[AUTO-CARD] Stable reading — card {filename} generated.")
        except Exception as exc:
            print(f"[AUTO-CARD] failed: {exc}")

    # ── thread-safe reads (Dash callback thread) ──────────────
    def get_frame_src(self):
        """Returns a data-URI string ready for html.Img(src=...), or None."""
        with self._lock:
            b64 = self._frame_jpeg_b64
        return f"data:image/jpeg;base64,{b64}" if b64 else None

    def get_snapshot(self) -> dict:
        """
        Returns a plain-dict snapshot of everything the dashboard needs.
        Reading plain attributes off BiometricState is safe here because
        each is written atomically by the single capture thread — the
        lock above only guards the shared JPEG buffer.

        When no visitor has been in frame for IDLE_TIMEOUT_S seconds,
        overlays synthetic demo-session values (bpm/sdnn/blink_rate/
        waveform/labels only — never face_detected) so the booth screen
        keeps moving. real self.state is untouched underneath; the
        dashboard is responsible for showing the "DEMO MODE" banner
        whenever demo_active is True.
        """
        s = self.state
        snap = {
            "face_detected": self.face_detected,
            "fps": s.fps,
            "bpm": s.bpm,
            "bpm_zone": s.bpm_zone,
            "sdnn": s.sdnn,
            "stress_label": s.stress_label,
            "blink_rate": s.blink_rate,
            "attention_label": s.attention_label,
            "fatigue_label": s.fatigue_label,
            "ear_calib_done": s.ear_calib_done,
            "ear_current": s.ear_current,
            "ear_baseline": s.ear_baseline,
            "quality": s.quality,
            "resp_rate": s.resp_rate,
            "resp_zone": s.resp_zone,
            "perclos": s.perclos,
            "sqi": s.sqi,
            "sqi_label": s.sqi_label[0],
            "drowsiness_alert": s.drowsiness_alert,
            "owner": self.owner,
            "auto_card": self.auto_card,
            "waveform": s.waveform,
            "demo_active": self.demo_active and self.demo.available,
            "restart_count": self.restart_count,
            "last_error": self.last_error,
        }

        if snap["demo_active"]:
            tick = self.demo.current_tick()
            if tick:
                snap["bpm"] = tick["bpm"]
                snap["bpm_zone"] = ("NORMAL", None)
                snap["sdnn"] = tick["sdnn"]
                snap["stress_label"] = (tick["stress_label"], None)
                snap["blink_rate"] = tick["blink_rate"]
                snap["attention_label"] = (tick["attention_label"], None)
                snap["fatigue_label"] = (tick["fatigue_label"], None)
                snap["waveform"] = tick["waveform"]
                snap["quality"] = 1.0

        return snap
