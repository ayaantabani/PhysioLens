"""
PhysioLens — Renderer
=======================
All OpenCV drawing for the PhysioLens UI.

One public function:
    draw_frame(frame, w, h, face_detected, state)

Called once per frame from main.py.
No business logic here — only visual presentation.
"""

import cv2
import numpy as np
from config import MIN_FRAMES_BPM
from core.biometrics import BiometricState


# ─────────────────────────────────────────────────────────────
# DRAWING PRIMITIVES
# ─────────────────────────────────────────────────────────────

def _panel(frame, x1, y1, x2, y2, alpha=0.72):
    """Semi-transparent dark rectangle."""
    x1 = max(0, x1); y1 = max(0, y1)
    x2 = min(frame.shape[1], x2)
    y2 = min(frame.shape[0], y2)
    if x2 <= x1 or y2 <= y1:
        return
    region = frame[y1:y2, x1:x2]
    cv2.addWeighted(np.zeros_like(region), alpha,
                    region, 1.0 - alpha, 0, region)
    frame[y1:y2, x1:x2] = region


def _put(frame, text, x, y,
         scale=0.50, color=(200, 200, 200), bold=False):
    cv2.putText(frame, text, (x, y),
                cv2.FONT_HERSHEY_SIMPLEX, scale, color,
                2 if bold else 1, cv2.LINE_AA)


# ─────────────────────────────────────────────────────────────
# UI SECTIONS
# ─────────────────────────────────────────────────────────────

def _banner(frame, w, face_detected, state: BiometricState):
    """Top status bar: title · FPS · face status · signal quality."""
    _panel(frame, 0, 0, w, 78)

    # Title
    cv2.putText(frame, "PhysioLens",
                (18, 44), cv2.FONT_HERSHEY_SIMPLEX,
                1.10, (0, 230, 110), 2, cv2.LINE_AA)
    _put(frame, "Real-Time Biometric Monitor  |  rPPG",
         20, 67, 0.44, (75, 75, 75))

    # FPS
    fps_col = (0, 200, 70) if state.fps >= 15 else (30, 100, 230)
    _put(frame, f"FPS  {state.fps:4.1f}", w - 132, 38, 0.54, fps_col)

    # Face status
    f_col = (0, 210, 80) if face_detected else (40, 100, 230)
    _put(frame, "Face  DETECTED" if face_detected else "Face  SEARCHING",
         w - 132, 56, 0.44, f_col)

    # Signal Quality Index — 5 dots + label
    filled = int(round(state.sqi * 5))
    sqi_lbl, _ = state.sqi_label
    _put(frame, f"SQI {sqi_lbl}", w - 132, 70, 0.36, (75, 75, 75))
    for i in range(5):
        col = (0, 195, 75) if i < filled else (40, 40, 40)
        cv2.circle(frame, (w - 105 + i * 12, 65), 4, col, -1, cv2.LINE_AA)


def _roi_legend(frame, w):
    """ROI colour key — top right corner."""
    lx, ly = w - 130, 90
    _panel(frame, lx - 4, ly - 14, w - 4, ly + 60, alpha=0.68)
    _put(frame, "Active ROIs", lx, ly, 0.38, (105, 105, 105))

    for i, (name, col) in enumerate([
            ("Forehead",    (0,   230, 110)),
            ("Left cheek",  (0,   200, 230)),
            ("Right cheek", (200, 100, 230))]):
        ry = ly + 14 + i * 16
        cv2.rectangle(frame, (lx, ry - 9), (lx + 10, ry), col, -1)
        _put(frame, name, lx + 14, ry, 0.34, (145, 145, 145))


def _waveform(frame, w, h, state: BiometricState):
    """Scrolling detrended rPPG signal panel."""
    py = h - 148
    ph = 60
    _panel(frame, 0, py, w, py + ph, alpha=0.85)
    _put(frame, "rPPG  Waveform", 8, py + 13, 0.36, (45, 115, 45))

    buf = state.waveform
    if len(buf) < 4:
        return

    sig = np.array(buf, dtype=np.float64)
    rng = sig.max() - sig.min()
    if rng < 1e-8:
        return

    margin = 6
    draw_h = ph - margin * 2
    pts    = []
    for i, v in enumerate(sig):
        px  = int(i * w / len(sig))
        py_ = py + ph - margin - int((v - sig.min()) / rng * draw_h)
        py_ = int(np.clip(py_, py + 1, py + ph - 1))
        pts.append((px, py_))

    for i in range(1, len(pts)):
        bright = int(55 + 175 * (i / len(pts)))
        cv2.line(frame, pts[i - 1], pts[i],
                 (0, bright, int(bright * 0.45)), 1, cv2.LINE_AA)

    mid = py + ph // 2
    cv2.line(frame, (2, mid), (w - 2, mid), (22, 48, 22), 1)


def _metric_block(frame, x, y, bw, bh,
                  label, value, sub, color):
    """One labelled metric block (BPM / Stress / Attention / Fatigue)."""
    _panel(frame, x + 1, y + 1, x + bw - 1, y + bh - 1)
    cv2.line(frame, (x + 2, y + 1), (x + bw - 2, y + 1),
             (38, 38, 38), 1)
    _put(frame, label, x + 7, y + 16,       0.35, (88, 88, 88))
    _put(frame, value, x + 7, y + bh - 20,  0.68, color, bold=True)
    _put(frame, sub,   x + 7, y + bh - 6,   0.33, (65, 65, 65))


def _metrics_strip(frame, w, h, state: BiometricState):
    """Bottom strip: five metric blocks side by side."""
    my = h - 88
    mh = 88
    bw = w // 5

    # ── BPM ──────────────────────────────────────────────────
    zone_lbl, zone_col = state.bpm_zone
    if state.bpm is not None:
        _metric_block(frame, 0, my, bw, mh,
                      "Heart Rate",
                      f"{state.bpm:.0f} BPM",
                      zone_lbl or "",
                      zone_col or (0, 210, 80))
    else:
        pct     = int(min(state.buf_len / max(MIN_FRAMES_BPM, 1), 1.0) * 100)
        _panel(frame, 1, my + 1, bw - 1, my + mh - 1)
        _put(frame, "Heart Rate",           8, my + 16,       0.35, (88, 88, 88))
        _put(frame, f"Calibrating  {pct}%", 8, my + mh - 20,
             0.50, (45, 135, 45), bold=True)
        bar_w = int((bw - 20) * pct / 100)
        cv2.rectangle(frame, (8, my + mh - 12), (bw - 10, my + mh - 6),
                      (32, 32, 32), -1)
        if bar_w > 0:
            cv2.rectangle(frame,
                          (8, my + mh - 12),
                          (8 + bar_w, my + mh - 6),
                          (0, 175, 75), -1)

    # ── Stress ────────────────────────────────────────────────
    s_lbl, s_col = state.stress_label
    _metric_block(frame, bw, my, bw, mh,
                  "Stress  (HRV)",
                  s_lbl or "---",
                  f"SDNN {state.sdnn:.0f} ms" if state.sdnn
                  else "acquiring...",
                  s_col or (52, 52, 52))

    # ── Respiration ───────────────────────────────────────────
    r_lbl, r_col = state.resp_zone
    _metric_block(frame, bw * 2, my, bw, mh,
                  "Respiration",
                  f"{state.resp_rate:.0f} /min" if state.resp_rate
                  else "---",
                  r_lbl or "acquiring...",
                  r_col or (52, 52, 52))

    # ── Attention ─────────────────────────────────────────────
    a_lbl, a_col = state.attention_label
    if not state.ear_calib_done:
        hint = "calibrating..."
    elif state.blink_rate is None:
        hint = "need 15 s"
    else:
        hint = f"{state.blink_rate:.0f} blink/min"

    _metric_block(frame, bw * 3, my, bw, mh,
                  "Attention",
                  a_lbl or "---",
                  hint,
                  a_col or (52, 52, 52))

    # ── Fatigue ───────────────────────────────────────────────
    f_lbl, f_col = state.fatigue_label
    if state.perclos is not None:
        sub = f"PERCLOS {state.perclos * 100:.0f}%"
    else:
        sub = f"EAR {state.ear_current:.3f}"
    _metric_block(frame, bw * 4, my, bw, mh,
                  "Fatigue",
                  f_lbl or "---",
                  sub,
                  f_col or (52, 52, 52))


def _blink_flash(frame, w, state: BiometricState):
    """Brief 'BLINK' flash on screen for 12 frames after each blink."""
    if state.blink_flash > 0:
        a = state.blink_flash / 12.0
        cv2.putText(frame, "BLINK",
                    (w // 2 - 38, 56),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.65,
                    (int(30 * a), int(230 * a), int(120 * a)),
                    2, cv2.LINE_AA)


# ─────────────────────────────────────────────────────────────
# PUBLIC INTERFACE
# ─────────────────────────────────────────────────────────────

def draw_frame(frame:         np.ndarray,
               w:             int,
               h:             int,
               face_detected: bool,
               state:         BiometricState):
    """
    Render the complete PhysioLens UI onto one BGR video frame.
    The only drawing function called from main.py.
    """
    _banner(frame, w, face_detected, state)
    if state.drowsiness_alert and (state.frame_idx // 15) % 2 == 0:
        _panel(frame, w // 2 - 190, 92, w // 2 + 190, 128, alpha=0.85)
        cv2.putText(frame, "DROWSINESS ALERT",
                    (w // 2 - 150, 118), cv2.FONT_HERSHEY_SIMPLEX,
                    0.72, (60, 60, 235), 2, cv2.LINE_AA)
    _roi_legend(frame, w)
    _waveform(frame, w, h, state)
    _metrics_strip(frame, w, h, state)
    _blink_flash(frame, w, state)

    # Bottom hint strip
    _put(frame, "Face the light  |  Stay still  |  Q = quit",
         w // 2 - 155, h - 90, 0.37, (42, 42, 42))