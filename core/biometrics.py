"""
PhysioLens — Biometric State Manager
======================================
Maintains all rolling state for the five measurement channels.

  Channel          Source
  ───────────────  ──────────────────────────────────
  Heart Rate       rPPG signal → FFT
  Stress Level     HRV (SDNN from RR intervals)
  Attention Score  Blink rate (blinks per minute)
  Fatigue Index    EAR (Eye Aspect Ratio) vs baseline
  Signal Quality   FFT peak dominance ratio

main.py calls state.tick() and state.push_green() each frame,
then reads state.bpm, state.stress_label, etc. for rendering.
"""

import numpy as np
import time
from collections import deque
from config import (
    BUFFER_SIZE, ESTIMATE_INTERVAL, BPM_SMOOTHING,
    EAR_CALIB_FRAMES, BLINK_CONSEC, BLINK_WINDOW_SEC,
    WAVEFORM_LEN, RESP_SMOOTHING, PERCLOS_WINDOW_SEC,
    PERCLOS_MIN_SEC, PERCLOS_ALERT, SQI_GOOD
)
from core.signal_processor import process_signal, process_respiration


class BiometricState:
    """
    Central store for all PhysioLens biometric measurements.
    All raw buffers are private. All outputs are public properties.
    """

    def __init__(self):
        # rPPG buffers
        self._signal_buf = deque(maxlen=BUFFER_SIZE)
        self._bpm_hist   = deque(maxlen=BPM_SMOOTHING)
        self._waveform   = deque(maxlen=WAVEFORM_LEN)

        # EAR / blink buffers
        self._ear_calib   = []
        self._blink_times = deque()
        self._blink_ctr   = 0
        self._session_t   = time.time()

        # Respiration buffer
        self._resp_hist   = deque(maxlen=RESP_SMOOTHING)

        # PERCLOS — (timestamp, eyes_closed) samples
        self._perclos_samples = deque()

        # SQI components (smoothed): head motion + illumination
        self._nose_prev   = None
        self._motion_ema  = 0.0
        self._light_ema   = None

        # FPS measurement
        self._fps_buf = deque(maxlen=30)
        self._prev_t  = time.time()

        # Frame counter
        self._frame_idx = 0

        # ── Public state ──────────────────────────────────────
        self.bpm            = None
        self.sdnn           = None
        self.quality        = 0.0
        self.fps            = 0.0
        self.resp_rate      = None
        self.resp_quality   = 0.0
        self.perclos        = None
        self.frame_idx      = 0

        self.ear_current    = 0.30
        self.ear_baseline   = None
        self.ear_threshold  = 0.21
        self.ear_calib_done = False
        self.blink_rate     = None
        self.blink_flash    = 0     # countdown frames for flash indicator

    # ─────────────────────────────────────────────────────────
    # PER-FRAME UPDATES
    # ─────────────────────────────────────────────────────────

    def tick(self):
        """
        Advance the frame counter and update FPS.
        Must be the first call at the top of every frame.
        """
        now = time.time()
        self._fps_buf.append(1.0 / max(now - self._prev_t, 1e-6))
        self.fps       = float(np.mean(self._fps_buf))
        self._prev_t   = now
        self._frame_idx += 1
        self.frame_idx = self._frame_idx
        if self.blink_flash > 0:
            self.blink_flash -= 1

    def push_green(self, value: float):
        """
        Append one averaged green channel sample to the rPPG buffer.
        Also updates the waveform display buffer every 5 frames.
        """
        self._signal_buf.append(value)

        if self._frame_idx % 5 == 0 and len(self._signal_buf) >= 10:
            raw = np.array(list(self._signal_buf)[-WAVEFORM_LEN:],
                           dtype=np.float64)
            raw -= np.mean(raw)
            self._waveform.clear()
            for v in raw:
                self._waveform.append(float(v))

    def run_estimation(self):
        """
        Run the BPM and HRV estimation pipeline.
        Called every ESTIMATE_INTERVAL frames (see should_estimate property).
        """
        if len(self._signal_buf) < 10:
            return

        bpm, sdnn, quality, _ = process_signal(
            list(self._signal_buf), self.fps
        )

        self.quality = quality

        if bpm is not None and 42.0 <= bpm <= 180.0:
            self._bpm_hist.append(bpm)
            self.bpm = float(np.mean(self._bpm_hist))

        if sdnn is not None:
            self.sdnn = sdnn

        resp, resp_q = process_respiration(list(self._signal_buf), self.fps)
        self.resp_quality = resp_q
        if resp is not None and 5.0 <= resp <= 35.0:
            self._resp_hist.append(resp)
            self.resp_rate = float(np.mean(self._resp_hist))

    def update_ear(self, avg_ear: float, now: float = None):
        """
        Process one averaged EAR reading.
        Phases: calibration → threshold → blink detection → rate.
        """
        # Reject physiologically impossible EAR values
        if not (0.08 <= avg_ear <= 0.55):
            return

        if now is None:
            now = time.time()
        self.ear_current = avg_ear

        if not self.ear_calib_done:
            # Collect personal open-eye baseline
            self._ear_calib.append(avg_ear)
            if len(self._ear_calib) >= EAR_CALIB_FRAMES:
                self.ear_baseline  = float(np.median(self._ear_calib))
                # Threshold = 76% of personal baseline
                self.ear_threshold = self.ear_baseline * 0.76
                self.ear_calib_done = True
        else:
            # PERCLOS sample — eyes closed below the personal threshold
            self._perclos_samples.append((now, avg_ear < self.ear_threshold))
            cutoff_p = now - PERCLOS_WINDOW_SEC
            while self._perclos_samples and self._perclos_samples[0][0] < cutoff_p:
                self._perclos_samples.popleft()
            span = (self._perclos_samples[-1][0] - self._perclos_samples[0][0]
                    if len(self._perclos_samples) > 1 else 0.0)
            if span >= PERCLOS_MIN_SEC:
                closed = sum(1 for _, c in self._perclos_samples if c)
                self.perclos = closed / len(self._perclos_samples)

            # Blink detection
            if avg_ear < self.ear_threshold:
                self._blink_ctr += 1
            else:
                if self._blink_ctr >= BLINK_CONSEC:
                    self._blink_times.append(now)
                    self.blink_flash = 12
                self._blink_ctr = 0

            # Prune blinks outside the sliding window
            cutoff = now - BLINK_WINDOW_SEC
            while self._blink_times and self._blink_times[0] < cutoff:
                self._blink_times.popleft()

            # Blink rate — requires at least 15 seconds of observation
            elapsed = min(now - self._session_t, BLINK_WINDOW_SEC)
            if elapsed >= 15.0:
                self.blink_rate = len(self._blink_times) / elapsed * 60.0

    # ─────────────────────────────────────────────────────────
    # LOOP CONTROL PROPERTIES
    # ─────────────────────────────────────────────────────────

    @property
    def should_estimate(self) -> bool:
        """True every ESTIMATE_INTERVAL frames."""
        return self._frame_idx % ESTIMATE_INTERVAL == 0

    @property
    def should_draw_tess(self) -> bool:
        """True every other frame — halves tesselation draw cost."""
        return self._frame_idx % 2 == 0

    @property
    def buf_len(self) -> int:
        return len(self._signal_buf)

    @property
    def waveform(self) -> list:
        return list(self._waveform)

    def update_face_quality(self, nose_xy, brightness: float):
        """
        Feed the non-FFT components of the Signal Quality Index:
        head motion (nose-tip displacement per frame, normalised by
        frame width) and ROI illumination (mean green value 0–255).
        Called once per frame when a face is present.
        """
        if nose_xy is not None:
            if self._nose_prev is not None:
                d = float(np.hypot(nose_xy[0] - self._nose_prev[0],
                                   nose_xy[1] - self._nose_prev[1]))
                self._motion_ema = 0.9 * self._motion_ema + 0.1 * d
            self._nose_prev = nose_xy
        if brightness is not None:
            self._light_ema = (brightness if self._light_ema is None
                               else 0.9 * self._light_ema + 0.1 * brightness)

    @property
    def sqi(self) -> float:
        """
        Composite Signal Quality Index (0.0–1.0):
          50% FFT peak dominance (is there a clean pulse?)
          25% head stability     (is the subject still?)
          25% illumination       (is the face lit in the usable band?)
        """
        motion_score = max(0.0, 1.0 - self._motion_ema / 0.012)
        if self._light_ema is None:
            light_score = 0.5
        elif 70.0 <= self._light_ema <= 200.0:
            light_score = 1.0
        elif self._light_ema < 70.0:
            light_score = max(0.0, self._light_ema / 70.0)
        else:
            light_score = max(0.0, 1.0 - (self._light_ema - 200.0) / 55.0)
        return float(0.5 * self.quality + 0.25 * motion_score
                     + 0.25 * light_score)

    @property
    def sqi_label(self):
        v = self.sqi
        if v >= SQI_GOOD:  return "GOOD", (0, 210, 80)
        elif v >= 0.45:    return "FAIR", (0, 185, 230)
        else:              return "POOR", (40, 80, 230)

    @property
    def drowsiness_alert(self) -> bool:
        """True when PERCLOS crosses the drowsiness threshold."""
        return self.perclos is not None and self.perclos >= PERCLOS_ALERT

    @property
    def resp_zone(self):
        """(label, BGR colour) for respiratory rate. Normal adult: 12–20/min."""
        if self.resp_rate is None:
            return None, None
        if   self.resp_rate < 12: return "LOW",    (40, 100, 230)
        elif self.resp_rate > 20: return "HIGH",   (30,  80, 230)
        else:                     return "NORMAL", (0,  210,  80)

    # ─────────────────────────────────────────────────────────
    # DERIVED LABELS  (used by renderer)
    # ─────────────────────────────────────────────────────────

    @property
    def bpm_zone(self):
        """(label, BGR colour) based on physiological zones."""
        if self.bpm is None:
            return None, None
        if   self.bpm < 60:  return "LOW",      (40,  100, 230)
        elif self.bpm > 100: return "ELEVATED",  (30,   80, 230)
        else:                return "NORMAL",    (0,   210,  80)

    @property
    def stress_label(self):
        """
        (label, BGR colour) mapped from SDNN.
        Published HRV reference ranges:
          SDNN > 50 ms  → low stress / good autonomic health
          SDNN 30–50 ms → moderate stress
          SDNN < 30 ms  → high stress / fatigue
        """
        if self.sdnn is None:
            return None, None
        if   self.sdnn > 50: return "LOW",    (0,  210,  80)
        elif self.sdnn > 30: return "MEDIUM", (0,  165, 230)
        else:                return "HIGH",   (40,  60, 230)

    @property
    def attention_label(self):
        """
        (label, BGR colour) mapped from blink rate.
        Normal resting blink rate: 15–20 blinks/min.
        Reduced rate → concentration. Elevated rate → stress/fatigue.
        """
        if self.blink_rate is None:
            return None, None
        r = self.blink_rate
        if   10 <= r <= 22: return "HIGH",    (0,  210,  80)
        elif  6 <= r < 10:  return "FOCUSED", (0,  185, 120)
        elif  r < 6:        return "LOW",     (0,  165, 230)
        elif  r <= 30:      return "MEDIUM",  (0,  165, 230)
        else:               return "LOW",     (40,  60, 230)

    @property
    def fatigue_label(self):
        """
        (label, BGR colour) mapped from EAR vs personal baseline.
        A sustained >15% drop from baseline indicates progressive fatigue.
        """
        if self.perclos is not None:
            # PERCLOS (Dinges & Grace, 1998) — the validated standard:
            # proportion of the last minute with eyes >=80% closed.
            if   self.perclos < 0.08: return "LOW",    (0, 210, 80)
            elif self.perclos < 0.15: return "MEDIUM", (0, 165, 230)
            else:                     return "HIGH",   (40, 60, 230)
        if self.ear_baseline is None or self.ear_baseline < 0.01:
            return None, None
        ratio = self.ear_current / self.ear_baseline
        if   ratio >= 0.92: return "LOW",    (0,  210,  80)
        elif ratio >= 0.84: return "LOW",    (0,  185, 120)
        elif ratio >= 0.76: return "MEDIUM", (0,  165, 230)
        else:               return "HIGH",   (40,  60, 230)