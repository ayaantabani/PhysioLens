"""
PhysioLens
==========
Real-Time Contact-Free Biometric Monitor

Run
---
    python main.py

Measures (from a standard webcam — no hardware required)
---------------------------------------------------------
  Heart Rate    BPM   via Remote PhotoPlethysmography (rPPG)
  Stress Level        via Heart Rate Variability (HRV / SDNN)
  Attention           via Blink Rate
  Fatigue             via Eye Aspect Ratio (EAR) + PERCLOS
  Respiration   /min  via the slow modulation of the rPPG signal

Accounts
--------
On startup you may log in, create an account, or simply
"Try without login" (guest). Sessions are recorded per owner
and an HTML report is generated when you quit.

Project Structure
-----------------
  main.py                 This file — entry point and main loop
  config.py               All tunable parameters
  core/
    landmarks.py          MediaPipe ROI landmark indices (v2 corrected)
    camera.py             Webcam lifecycle manager
    face_detector.py      MediaPipe Face Mesh wrapper
    signal_processor.py   rPPG extraction + digital signal processing
    biometrics.py         Biometric state and derived labels
    renderer.py           All OpenCV drawing — zero logic here
    accounts.py           Local accounts + guest mode (SQLite)
    session_recorder.py   Per-second session recording (JSON/CSV)
    report_generator.py   Self-contained HTML session report
    stability.py          Stable-reading detector (auto card)
    face_tracker.py       Multi-face tracking for exhibition mode

Author     : Sheikh Maaz Abdullah
Program    : ADSE — Aptech
Exhibition : Aptech Vision 2025
"""

import json

import cv2
import numpy as np

from config                  import WINDOW_TITLE, MULTI_FACE, MAX_FACES
from core.camera             import CameraManager
from core.face_detector      import FaceDetector
from core.signal_processor   import extract_roi_green, highlight_roi
from core.biometrics         import BiometricState
from core.renderer           import draw_frame
from core.landmarks          import (FOREHEAD, LEFT_CHEEK, RIGHT_CHEEK,
                                     LEFT_EYE, RIGHT_EYE)
from core import accounts
from core.session_recorder   import SessionRecorder
from core.report_generator   import generate_report
from core.face_tracker       import FaceTracker


# ─────────────────────────────────────────────────────────────
# EAR HELPER  (kept in main — not part of the signal pipeline)
# ─────────────────────────────────────────────────────────────

def _compute_ear(landmarks, eye_idx: list, w: int, h: int) -> float:
    """
    Eye Aspect Ratio — Soukupova & Cech (2016).

    EAR = (||p2-p6|| + ||p3-p5||) / (2 × ||p1-p4||)

    Landmark order : [left_corner, upper_left, upper_right,
                      right_corner, lower_right, lower_left]

    Open eye  ≈ 0.28 – 0.35
    Blink     : drops below personal threshold (~76% of baseline)
    """
    pts = np.array(
        [[landmarks.landmark[i].x * w,
          landmarks.landmark[i].y * h]
         for i in eye_idx],
        dtype=np.float64
    )
    A = np.linalg.norm(pts[1] - pts[5])   # vertical — upper/lower left
    B = np.linalg.norm(pts[2] - pts[4])   # vertical — upper/lower right
    C = np.linalg.norm(pts[0] - pts[3])   # horizontal
    return (A + B) / (2.0 * C) if C > 1e-6 else 0.30


def _feed_face(state: BiometricState, rgb, lms, w: int, h: int):
    """Push one face's measurements into its biometric state."""
    g_vals = [
        extract_roi_green(rgb, lms, FOREHEAD,    w, h),
        extract_roi_green(rgb, lms, LEFT_CHEEK,  w, h),
        extract_roi_green(rgb, lms, RIGHT_CHEEK, w, h),
    ]
    valid = [v for v in g_vals if v is not None]
    if valid:
        mean_g = float(np.mean(valid))
        state.push_green(mean_g)
        nose = lms.landmark[1]
        state.update_face_quality((nose.x, nose.y), mean_g)

    ear_l = _compute_ear(lms, LEFT_EYE,  w, h)
    ear_r = _compute_ear(lms, RIGHT_EYE, w, h)
    state.update_ear((ear_l + ear_r) / 2.0)

    if state.should_estimate:
        state.run_estimation()


def _record(recorder: SessionRecorder, state: BiometricState):
    recorder.record(
        bpm=state.bpm, sdnn=state.sdnn, resp_rate=state.resp_rate,
        blink_rate=state.blink_rate, perclos=state.perclos,
        ear=state.ear_current, sqi=state.sqi, quality=state.quality,
    )


def _choose_user() -> dict:
    """
    Startup account flow: guest (try without login), login, or
    register — backed by core/accounts.py. Any input problem
    falls back to guest so the app always starts.
    """
    print("─" * 58)
    print("  [1] Try without login (guest)")
    print("  [2] Log in")
    print("  [3] Create account")
    try:
        choice = input("  Choose 1 / 2 / 3 [1]: ").strip() or "1"
        if choice == "2":
            u = input("  Username: ").strip()
            p = input("  Password: ").strip()
            ok, res = accounts.authenticate(u, p)
            if ok:
                print(f"  Welcome back, {res['display_name']}!")
                return res
            print(f"  [WARN] {res} — continuing as guest.")
        elif choice == "3":
            name = input("  Your name: ").strip()
            u = input("  Choose a username: ").strip()
            e = input("  Email: ").strip()
            p = input("  Password (min 8 chars): ").strip()
            ok, res = accounts.register(u, name, e, p)
            if ok:
                print(f"  Account created — welcome, {name}!")
                return {"username": res, "display_name": name, "email": e}
            print(f"  [WARN] {res} — continuing as guest.")
    except EOFError:
        pass
    return accounts.guest_user()


# ─────────────────────────────────────────────────────────────
# MAIN LOOP
# ─────────────────────────────────────────────────────────────

def run():
    print("=" * 58)
    print("  PhysioLens  —  Real-Time Biometric Monitor")
    print("=" * 58)

    user     = _choose_user()
    camera   = CameraManager()
    detector = FaceDetector(max_faces=MAX_FACES if MULTI_FACE else 1)
    state    = BiometricState()
    tracker  = FaceTracker(max_faces=MAX_FACES) if MULTI_FACE else None
    recorder = SessionRecorder(owner=user["username"])

    camera.open()
    w = camera.width
    h = camera.height

    cv2.namedWindow(WINDOW_TITLE, cv2.WINDOW_NORMAL)
    cv2.setWindowProperty(WINDOW_TITLE, cv2.WND_PROP_FULLSCREEN,
                          cv2.WINDOW_FULLSCREEN)

    print(f"[INFO] Signed in as: {user['username']}")
    print("[INFO] Desk lamp ON, pointing at your face = best accuracy")
    print("[INFO] Sit still for ~5 seconds during calibration")
    print("[INFO] Press Q to quit — session + report are saved")
    print("─" * 58)

    while True:
        state.tick()

        ret, frame = camera.read()
        if not ret:
            continue

        rgb           = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results       = detector.process(rgb)
        face_detected = results.multi_face_landmarks is not None

        primary = state
        if face_detected and tracker is not None:
            # Exhibition multi-face mode: one state per person
            seen = tracker.update(results.multi_face_landmarks, w, h)
            for tf in seen:
                _feed_face(tf.state, rgb, tf.landmarks, w, h)
                if tf.state.should_draw_tess:
                    detector.draw_tesselation(frame, tf.landmarks)
                highlight_roi(frame, tf.landmarks, FOREHEAD, w, h,
                              (0, 230, 110), 0.18)
                nose = tf.landmarks.landmark[1]
                label = (f"P{tf.face_id}  "
                         f"{tf.state.bpm:.0f} BPM" if tf.state.bpm
                         else f"P{tf.face_id}  ...")
                cv2.putText(frame, label,
                            (int(nose.x * w) - 40,
                             max(int(nose.y * h) - 90, 20)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                            (0, 230, 110), 2, cv2.LINE_AA)
            if seen:
                primary = seen[0].state
                _record(recorder, primary)

        elif face_detected:
            lms = results.multi_face_landmarks[0]
            _feed_face(state, rgb, lms, w, h)

            if state.should_draw_tess:
                detector.draw_tesselation(frame, lms)

            highlight_roi(frame, lms, FOREHEAD,    w, h,
                          (0, 230, 110),   0.18)
            highlight_roi(frame, lms, LEFT_CHEEK,  w, h,
                          (0, 200, 230),   0.18)
            highlight_roi(frame, lms, RIGHT_CHEEK, w, h,
                          (200, 100, 230), 0.18)

            _record(recorder, state)

        draw_frame(frame, w, h, face_detected, primary)
        cv2.imshow(WINDOW_TITLE, frame)

        if cv2.waitKey(1) & 0xFF == ord('q'):
            print("\n[INFO] Session ended cleanly.")
            if primary.bpm:
                print(f"       Heart Rate  : {primary.bpm:.0f} BPM")
            if primary.resp_rate:
                print(f"       Respiration : {primary.resp_rate:.0f} /min")
            if primary.sdnn:
                print(f"       Stress SDNN : {primary.sdnn:.1f} ms")
            if primary.blink_rate:
                print(f"       Blink Rate  : {primary.blink_rate:.1f} / min")
            break

    json_path, csv_path = recorder.finish()
    if json_path:
        with open(json_path) as f:
            payload = json.load(f)
        report_path = generate_report(payload)
        print(f"[OK]  Session saved : {json_path}")
        print(f"[OK]  Report saved  : {report_path}")

    camera.release()
    detector.close()


# ─────────────────────────────────────────────────────────────
# ENTRY POINT
# ─────────────────────────────────────────────────────────────

if __name__ == "__main__":
    run()
