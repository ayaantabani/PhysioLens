"""
PhysioLens v2 — headless tests for the new features.
Run:  python -m tests.test_v2_features   (or execute this file)
No camera, no MediaPipe, no display required.
"""

import os
import sys
import tempfile
import types

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.signal_processor import process_signal, process_respiration
from core.biometrics import BiometricState
from core.stability import StabilityMonitor
from core.face_tracker import FaceTracker
from core import accounts
from core.session_recorder import SessionRecorder, list_sessions
from core.report_generator import generate_report
from core.card_generator import generate_card


def test_cardiac_and_respiration():
    fps = 30.0
    t = np.arange(0, 25, 1 / fps)
    cardiac = np.sin(2 * np.pi * 1.2 * t)                    # 72 BPM
    resp = np.sin(2 * np.pi * 0.25 * t)                      # 15 /min
    sig = 128 + 1.5 * cardiac * (1 + 0.35 * resp) + 2.5 * resp
    bpm, sdnn, quality, _ = process_signal(list(sig), fps)
    assert bpm is not None and abs(bpm - 72) <= 4, bpm
    rr, rq = process_respiration(list(sig), fps)
    assert rr is not None and abs(rr - 15) <= 2.5, rr
    print(f"  cardiac {bpm:.1f} BPM · respiration {rr:.1f} /min · q {quality:.2f}")


def test_perclos_and_drowsiness():
    st = BiometricState()
    now = 0.0
    for _ in range(60):                       # calibration, eyes open
        st.update_ear(0.30, now=now); now += 1 / 30
    assert st.ear_calib_done
    for i in range(40 * 30):                  # 40 s, 20% closed
        closed = (i % 10) < 2
        st.update_ear(0.15 if closed else 0.30, now=now); now += 1 / 30
    assert st.perclos is not None and abs(st.perclos - 0.20) < 0.04, st.perclos
    assert st.drowsiness_alert is True
    assert st.fatigue_label[0] == "HIGH"
    print(f"  PERCLOS {st.perclos * 100:.0f}% · alert {st.drowsiness_alert}")


def test_sqi():
    st = BiometricState()
    st.quality = 0.92
    for i in range(30):
        st.update_face_quality((0.5, 0.5), 120.0)
    assert st.sqi > 0.75 and st.sqi_label[0] == "GOOD", st.sqi
    print(f"  SQI {st.sqi:.2f} ({st.sqi_label[0]})")


def test_accounts(tmp):
    accounts._DB_PATH = os.path.join(tmp, "test.db")
    ok, res = accounts.register("maaz_test", "Maaz Test",
                                "maaz@example.com", "password123")
    assert ok, res
    ok, res = accounts.register("maaz_test", "Dup",
                                "d@example.com", "password123")
    assert not ok and "taken" in res
    ok, user = accounts.authenticate("maaz_test", "password123")
    assert ok and user["display_name"] == "Maaz Test"
    ok, err = accounts.authenticate("maaz_test", "wrong-password")
    assert not ok
    ok, err = accounts.register("x", "Short", "bad-email", "short")
    assert not ok
    assert accounts.guest_user()["username"] == "guest"
    print("  register / duplicate / login / validation / guest OK")


def test_session_and_report(tmp):
    rec = SessionRecorder(owner="maaz_test", sample_sec=0.0,
                          sessions_dir=tmp)
    for i in range(12):
        rec.record(now=1000 + i, bpm=70 + i % 3, sdnn=55.0,
                   resp_rate=15.0, blink_rate=16.0, perclos=0.05,
                   ear=0.3, sqi=0.85, quality=0.9)
    jp, cp = rec.finish()
    assert jp and os.path.exists(jp) and os.path.exists(cp)
    summaries = list_sessions(owner="maaz_test", sessions_dir=tmp)
    assert len(summaries) == 1 and summaries[0]["bpm"]["avg"] == 71.0
    assert list_sessions(owner="someone_else", sessions_dir=tmp) == []
    import json
    payload = json.load(open(jp))
    rp = generate_report(payload, out_dir=tmp)
    doc = open(rp).read()
    assert "Session Report" in doc and "10.1364/OE.16.021434" in doc
    print("  session JSON/CSV + per-owner history + HTML report OK")


def test_stability():
    mon = StabilityMonitor()
    fired = [mon.feed(72 + (i % 2), 0.85, now=i * 0.5) for i in range(12)]
    assert fired.count(True) == 1, fired
    mon2 = StabilityMonitor()
    fired2 = [mon2.feed(60 if i % 2 else 95, 0.9, now=i * 0.5)
              for i in range(20)]
    assert not any(fired2)
    print("  stable reading fires once · jitter never fires")


def _fake_face(x, y):
    lm = [types.SimpleNamespace(x=x, y=y) for _ in range(2)]
    return types.SimpleNamespace(landmark=lm)


def test_face_tracker():
    tr = FaceTracker(max_faces=3)
    seen = tr.update([_fake_face(0.3, 0.4), _fake_face(0.7, 0.4)], 640, 480)
    assert len(seen) == 2
    ids = sorted(tf.face_id for tf in seen)
    seen2 = tr.update([_fake_face(0.31, 0.4), _fake_face(0.69, 0.41)], 640, 480)
    assert sorted(tf.face_id for tf in seen2) == ids
    print("  two faces tracked with stable identities")


def test_card_with_resp_and_feedback_qr():
    snap = {"bpm": 72.0, "sdnn": 58.0, "blink_rate": 15.0,
            "resp_rate": 15.0,
            "stress_label": ("LOW", None), "attention_label": ("HIGH", None),
            "fatigue_label": ("LOW", None), "ear_current": 0.3,
            "ear_baseline": 0.31, "feedback_url": "http://127.0.0.1:3000"}
    img, cid = generate_card(snap)
    assert img.size == (1000, 620) and len(cid) == 10
    print("  identity card with respiration axis + feedback QR OK")


if __name__ == "__main__":
    tmp = tempfile.mkdtemp()
    test_cardiac_and_respiration()
    test_perclos_and_drowsiness()
    test_sqi()
    test_accounts(tmp)
    test_session_and_report(tmp)
    test_stability()
    test_face_tracker()
    test_card_with_resp_and_feedback_qr()
    print("ALL TESTS PASSED")
