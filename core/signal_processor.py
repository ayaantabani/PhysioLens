"""
PhysioLens — Signal Processor
================================
All rPPG digital signal processing:

  1. ROI green channel extraction from an RGB frame
  2. ROI polygon highlight overlay
  3. DC removal → Butterworth bandpass filter → FFT → BPM
  4. Peak detection → RR intervals → SDNN (HRV proxy)
  5. Signal quality ratio

The green channel is used because oxyhaemoglobin absorbs
green light (~550 nm) most strongly. Each heartbeat causes
~0.3–0.5% variation in reflected green intensity — too small
to see but measurable across hundreds of frames.
"""

import numpy as np
import cv2
from scipy.signal import butter, filtfilt, find_peaks
from config import (HR_LOW_HZ, HR_HIGH_HZ, MIN_FRAMES_BPM, HRV_MIN_PEAKS,
                    RESP_LOW_HZ, RESP_HIGH_HZ, RESP_MIN_SECONDS)


# ─────────────────────────────────────────────────────────────
# ROI EXTRACTION
# ─────────────────────────────────────────────────────────────

def extract_roi_green(frame_rgb: np.ndarray,
                      landmarks,
                      idx_list:  list,
                      w: int,
                      h: int):
    """
    Extract mean GREEN channel intensity from a facial ROI polygon.

    Parameters
    ----------
    frame_rgb : np.ndarray  RGB frame (after cv2.cvtColor)
    landmarks : MediaPipe NormalizedLandmarkList
    idx_list  : list[int]   landmark indices forming the polygon
    w, h      : int         frame width and height

    Returns
    -------
    float — mean green intensity (0–255), or None if ROI too small
    """
    pts = np.array(
        [[int(landmarks.landmark[i].x * w),
          int(landmarks.landmark[i].y * h)]
         for i in idx_list],
        dtype=np.int32
    )

    # Reject ROIs with bounding box smaller than 8 px
    xmin, ymin = pts.min(axis=0)
    xmax, ymax = pts.max(axis=0)
    if (xmax - xmin) < 8 or (ymax - ymin) < 8:
        return None

    mask   = np.zeros((h, w), dtype=np.uint8)
    cv2.fillPoly(mask, [pts], 255)
    pixels = frame_rgb[:, :, 1][mask == 255]   # G channel = index 1 in RGB

    return float(np.mean(pixels)) if pixels.size >= 30 else None


def highlight_roi(frame: np.ndarray,
                  landmarks,
                  idx_list: list,
                  w: int,
                  h: int,
                  color:  tuple = (0, 230, 110),
                  alpha:  float = 0.18):
    """
    Draw a semi-transparent polygon + solid border over a facial ROI.
    Gives visual confirmation of which skin regions are being analysed.
    """
    pts = np.array(
        [[int(landmarks.landmark[i].x * w),
          int(landmarks.landmark[i].y * h)]
         for i in idx_list],
        dtype=np.int32
    )
    overlay = frame.copy()
    cv2.fillPoly(overlay, [pts], color)
    cv2.addWeighted(overlay, alpha, frame, 1.0 - alpha, 0, frame)
    cv2.polylines(frame, [pts], True, color, 1)


# ─────────────────────────────────────────────────────────────
# SIGNAL PROCESSING
# ─────────────────────────────────────────────────────────────

def _build_bandpass(fps: float):
    """
    4th-order zero-phase Butterworth bandpass filter.

    Why Butterworth  — maximally flat passband, no ripple
    Why filtfilt     — zero phase shift, peak timing preserved for HRV
    Why 0.7–3.0 Hz   — cardiac range: 42 BPM to 180 BPM
    """
    nyq  = fps / 2.0
    low  = float(np.clip(HR_LOW_HZ  / nyq, 0.02, 0.48))
    high = float(np.clip(HR_HIGH_HZ / nyq, low + 0.02, 0.98))
    return butter(4, [low, high], btype='band')


def process_signal(signal_buffer: list, fps: float):
    """
    Full rPPG signal processing pipeline.

    Steps
    -----
    1. Remove DC component (subtract mean) — eliminates lighting drift
    2. Butterworth bandpass filter at 0.7–3.0 Hz
    3. Real-valued FFT — dominant peak frequency — BPM
    4. Peak detection on filtered signal — RR intervals — SDNN (HRV)
    5. Signal quality = peak power / total band power (0.0 to 1.0)

    Parameters
    ----------
    signal_buffer : list[float]  rolling green channel values
    fps           : float        measured frames per second

    Returns
    -------
    bpm      : float or None
    sdnn     : float or None   (ms — stress proxy)
    quality  : float           (0.0 to 1.0)
    filtered : np.ndarray or None
    """
    n = len(signal_buffer)
    if n < MIN_FRAMES_BPM:
        return None, None, 0.0, None

    sig = np.array(signal_buffer, dtype=np.float64)
    sig -= np.mean(sig)

    # Bandpass filter
    try:
        b, a     = _build_bandpass(fps)
        filtered = filtfilt(b, a, sig)
    except Exception:
        filtered = sig.copy()

    # FFT
    power = np.abs(np.fft.rfft(filtered, n=n))
    freqs = np.fft.rfftfreq(n, d=1.0 / fps)

    band = (freqs >= HR_LOW_HZ) & (freqs <= HR_HIGH_HZ)
    if not np.any(band):
        return None, None, 0.0, filtered

    band_power = power[band]
    band_freqs = freqs[band]
    peak_idx   = np.argmax(band_power)
    bpm        = band_freqs[peak_idx] * 60.0

    # Signal quality
    total_bp = np.sum(band_power)
    quality  = float(band_power[peak_idx] / total_bp) if total_bp > 0 else 0.0

    # HRV — RR intervals from peak detection
    sdnn     = None
    min_dist = max(int(fps * 0.4), 1)
    prom_val = max((filtered.max() - filtered.min()) * 0.25, 1e-8)
    peaks, _ = find_peaks(filtered, distance=min_dist, prominence=prom_val)

    if len(peaks) >= HRV_MIN_PEAKS:
        # RR intervals in milliseconds (333 ms = 180 BPM, 1500 ms = 40 BPM)
        rr_ms = np.diff(peaks) / fps * 1000.0
        valid = rr_ms[(rr_ms >= 333) & (rr_ms <= 1500)]
        if len(valid) >= 3:
            sdnn = float(np.std(valid))

    return bpm, sdnn, quality, filtered

# ─────────────────────────────────────────────────────────────
# RESPIRATION  (Verkruysse et al., 2008 — the same ambient-light
# signal carries respiration as a slow modulation of the pulse
# wave's baseline and amplitude)
# ─────────────────────────────────────────────────────────────

def process_respiration(signal_buffer: list, fps: float):
    """
    Estimate respiratory rate from the rPPG buffer.

    Steps
    -----
    1. Detrend the raw green signal (remove slow lighting drift)
    2. Butterworth bandpass at 0.1–0.5 Hz  (6–30 breaths/min)
    3. FFT — dominant peak frequency — breaths per minute
    4. Quality = peak power / total band power (0.0 to 1.0)

    Returns
    -------
    resp_rate : float or None   breaths per minute
    quality   : float           0.0 to 1.0
    """
    n = len(signal_buffer)
    if fps <= 0 or n < int(RESP_MIN_SECONDS * fps):
        return None, 0.0

    sig = np.array(signal_buffer, dtype=np.float64)
    # Detrend: subtract a slow moving average (~4 s window)
    win = max(int(fps * 4), 1)
    kernel = np.ones(win) / win
    trend = np.convolve(sig, kernel, mode="same")
    sig = sig - trend

    nyq = fps / 2.0
    low  = float(np.clip(RESP_LOW_HZ  / nyq, 0.01, 0.48))
    high = float(np.clip(RESP_HIGH_HZ / nyq, low + 0.02, 0.98))
    try:
        b, a = butter(4, [low, high], btype="band")
        filtered = filtfilt(b, a, sig)
    except Exception:
        filtered = sig

    power = np.abs(np.fft.rfft(filtered, n=n))
    freqs = np.fft.rfftfreq(n, d=1.0 / fps)
    band = (freqs >= RESP_LOW_HZ) & (freqs <= RESP_HIGH_HZ)
    if not np.any(band):
        return None, 0.0

    band_power = power[band]
    band_freqs = freqs[band]
    peak_idx = int(np.argmax(band_power))
    total = float(np.sum(band_power))
    quality = float(band_power[peak_idx] / total) if total > 0 else 0.0
    return float(band_freqs[peak_idx] * 60.0), quality
