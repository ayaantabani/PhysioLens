"""
PhysioLens — Configuration
===========================
Every tunable parameter lives here.
Change values here only — never scatter numbers through the codebase.
"""

# ── Camera ────────────────────────────────────────────────────
CAMERA_INDEX  = 0       # try 1 if webcam does not open
CAMERA_WIDTH  = 640
CAMERA_HEIGHT = 480
CAMERA_FPS    = 30

# ── rPPG Signal ───────────────────────────────────────────────
BUFFER_SIZE       = 300   # rolling buffer (~20 s at 15 fps)
MIN_FRAMES_BPM    = 75    # minimum frames before first BPM estimate
HR_LOW_HZ         = 0.7   # cardiac band lower bound  (42 BPM)
HR_HIGH_HZ        = 3.0   # cardiac band upper bound  (180 BPM)
ESTIMATE_INTERVAL = 10    # re-estimate BPM every N frames
BPM_SMOOTHING     = 8     # smooth over N recent estimates

# ── Eye / Blink ───────────────────────────────────────────────
EAR_CALIB_FRAMES  = 60    # frames to build personal EAR baseline
BLINK_CONSEC      = 2     # consecutive below-threshold frames = blink
BLINK_WINDOW_SEC  = 60.0  # sliding window for blink rate (seconds)

# ── HRV ───────────────────────────────────────────────────────
HRV_MIN_PEAKS     = 5     # minimum peaks needed to compute SDNN

# ── Waveform ──────────────────────────────────────────────────
WAVEFORM_LEN      = 220   # data points shown in scrolling waveform

# ── Window ────────────────────────────────────────────────────
WINDOW_TITLE = "PhysioLens  |  Real-Time Biometric Monitor  |  Press Q to quit"
# ── Respiration ───────────────────────────────────────────────
RESP_LOW_HZ       = 0.1   # breathing band lower bound  (6 /min)
RESP_HIGH_HZ      = 0.5   # breathing band upper bound  (30 /min)
RESP_MIN_SECONDS  = 12    # seconds of signal before first estimate
RESP_SMOOTHING    = 6     # smooth over N recent estimates

# ── PERCLOS / Drowsiness ──────────────────────────────────────
PERCLOS_WINDOW_SEC = 60.0  # sliding window for eye-closure percentage
PERCLOS_MIN_SEC    = 20.0  # observation needed before PERCLOS is shown
PERCLOS_ALERT      = 0.15  # >=15% closure over the window = drowsy

# ── Signal Quality Index (SQI) ────────────────────────────────
SQI_GOOD = 0.70           # >= this: GOOD, 0.45–0.70 FAIR, below: POOR

# ── Sessions & Reports ────────────────────────────────────────
SESSION_SAMPLE_SEC = 1.0  # record one sample per second

# ── Auto Card (exhibition mode) ───────────────────────────────
AUTO_CARD_ENABLED    = True
AUTO_CARD_STABLE_SEC = 4.0   # reading must hold this long
AUTO_CARD_BPM_TOL    = 3.0   # BPM may drift at most this much
AUTO_CARD_MIN_SQI    = 0.60  # minimum signal quality to auto-generate
AUTO_CARD_COOLDOWN   = 30.0  # seconds between auto cards

# ── Multi-Face (exhibition window, main.py) ───────────────────
MULTI_FACE = False        # set True to measure up to MAX_FACES people
MAX_FACES  = 3            # Poh et al. (2010) demonstrated 3 simultaneous

# ── Feedback ──────────────────────────────────────────────────
# URL of the feedback form (feedback/ Node app). When set, generated
# identity cards embed a QR code linking here. Empty = no QR on card.
FEEDBACK_URL = ""
