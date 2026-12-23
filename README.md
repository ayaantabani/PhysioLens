# PhysioLens — Real-Time Contact-Free Biometric Monitor

**PhysioLens measures heart rate, stress, attention, fatigue and breathing from an ordinary webcam — no sensors, no contact, nothing worn.**

Point a camera at a face and PhysioLens extracts the pulse from the skin itself, using **remote photoplethysmography (rPPG)**: with every heartbeat, blood volume in the facial skin changes, subtly modulating the green light it reflects. The change is invisible to the eye (~0.3–0.5%) but measurable across hundreds of video frames.

Built and exhibited by **Sheikh Maaz Abdullah** at **Aptech Vision 2025**, and demonstrated live at the Vision Grand Finale.

![Sample Physiological Identity Card](docs/sample-card.png)

> For fun and self-awareness only — not a medical device, diagnosis, or reading.

---

## What it measures

| Channel | How |
|---|---|
| **Heart rate** | rPPG green-channel signal → Butterworth bandpass (0.7–3.0 Hz) → FFT peak → BPM |
| **Stress** | Heart-rate variability — SDNN of RR intervals from signal peaks |
| **Respiration** | The breathing band (0.1–0.5 Hz) of the same rPPG signal — breaths/min |
| **Attention** | Blink rate (blinks/min) from Eye Aspect Ratio |
| **Fatigue / drowsiness** | EAR vs a personal calibrated baseline + **PERCLOS** (eye-closure % over a sliding minute), with an audible drowsiness alert |
| **Signal quality (SQI)** | Composite index: FFT peak dominance + head stability + illumination — every reading shows how trustworthy it is |

## Scientific basis

None of this is guesswork — each method comes from published, peer-reviewed research:

1. **Verkruysse, W., Svaasand, L. O., & Nelson, J. S. (2008).** *Remote plethysmographic imaging using ambient light.* Optics Express, 16(26), 21434–21445. [doi:10.1364/OE.16.021434](https://doi.org/10.1364/OE.16.021434) — the foundational rPPG paper: heart **and respiration** rates from a consumer camera in ambient light; the green channel carries the strongest signal (oxyhaemoglobin absorption peak). PhysioLens's green-channel method and its respiration channel both come from here.
2. **Poh, M.-Z., McDuff, D. J., & Picard, R. W. (2010).** *Non-contact, automated cardiac pulse measurements using video imaging and blind source separation.* Optics Express, 18(10), 10762–10774. [doi:10.1364/OE.18.010762](https://doi.org/10.1364/OE.18.010762) — webcam pulse validated against an FDA-approved finger BVP sensor (agreement within ~3 BPM), including **simultaneous measurement of three people** — the basis of PhysioLens's multi-face exhibition mode.
3. **Poh, M.-Z., McDuff, D. J., & Picard, R. W. (2011).** *Advancements in noncontact, multiparameter physiological measurements using a webcam.* IEEE Transactions on Biomedical Engineering, 58(1), 7–11. [doi:10.1109/TBME.2010.2086456](https://doi.org/10.1109/TBME.2010.2086456) — HR, respiration and HRV from one webcam signal, validated against FDA-approved BVP and chest-belt sensors.
4. **Soukupová, T., & Čech, J. (2016).** *Real-Time Eye Blink Detection using Facial Landmarks.* 21st Computer Vision Winter Workshop — the Eye Aspect Ratio (EAR) method used for blink, attention and fatigue.
5. **Dinges, D. F., Mallis, M. M., Maislin, G., & Powell, J. W. IV (1998).** *Evaluation of Techniques for Ocular Measurement as an Index of Fatigue and the Basis for Alertness Management.* NHTSA Final Report DOT HS 808 762 — PERCLOS (eyes ≥80% closed, per Wierwille et al. 1994) validated as the most reliable alertness measure against psychomotor-vigilance lapses; the drowsiness metric used by the fatigue channel.

> **Deep dive:** [docs/RESEARCH.md](docs/RESEARCH.md) annotates each paper — what it did, its measured results, what PhysioLens takes from it, and where PhysioLens is deliberately simpler (e.g. raw green channel instead of ICA, with the accuracy difference stated in numbers).

What PhysioLens deliberately does **not** claim: blood pressure or SpO2 from a webcam. Those cannot be measured reliably this way, and inventing them would be dishonest.

## Features

- **Two interfaces, one pipeline**
  - `main.py` — fullscreen OpenCV exhibition window
  - `dashboard.py` — browser dashboard (Dash/Plotly): live feed, gauges, waveform, identity-card generation with QR download
- **Accounts, professionally** — register / log in, or **Try without login** (guest). Passwords are hashed with PBKDF2-HMAC-SHA256 in a local SQLite database; nothing leaves the machine. Sessions and reports belong to their owner.
- **Sessions & reports** — every session is recorded (JSON + CSV in `data/sessions/`) and can be exported as a self-contained **HTML report** with summary statistics and charts (`data/reports/`), including the scientific-basis section.
- **Exhibition mode**
  - **Multi-face** — measure up to 3 people in frame at once, each with their own calibration and readings (set `MULTI_FACE = True` in `config.py`)
  - **Auto-card** — when a reading holds stable at good signal quality, the visitor's Physiological Identity Card generates itself
  - **Feedback loop** — cards can embed a QR code to the bundled feedback app (`feedback/`, Node.js + SQL Server); set `FEEDBACK_URL` in `config.py`
  - **Demo mode** — after 20 s with no face, the dashboard plays clearly-labelled synthetic data so a booth screen never looks broken
  - **Watchdog** — the dashboard worker auto-recovers from camera/MediaPipe failures
- **Drowsiness alert** — PERCLOS crossing 15% triggers an on-screen banner and an audible alert (Windows)
- **Config-driven** — every threshold, band and toggle lives in `config.py`

## Quick start

```bash
pip install -r requirements.txt
python main.py          # desktop window
python dashboard.py     # browser dashboard → http://127.0.0.1:8050
```

Python 3.10+. A desk lamp pointing at the face and sitting still for the first seconds give the best readings.

For the feedback app (optional): see `feedback/README.md` (Node.js + SQL Server, `npm install && npm start`, port 3000).

## Project structure

```
main.py                  Desktop entry point + account prompt
dashboard.py             Browser dashboard (Dash)
config.py                Every tunable parameter
core/
  camera.py              Webcam lifecycle
  face_detector.py       MediaPipe Face Mesh wrapper
  landmarks.py           ROI landmark indices (forehead, cheeks, eyes)
  signal_processor.py    rPPG DSP: BPM/HRV + respiration extraction
  biometrics.py          Per-person state: all channels + SQI + PERCLOS
  renderer.py            OpenCV overlay UI
  dashboard_worker.py    Threaded pipeline behind the dashboard
  accounts.py            Local accounts + guest mode (SQLite, PBKDF2)
  session_recorder.py    Session recording (JSON/CSV)
  report_generator.py    HTML session reports
  stability.py           Stable-reading detector for auto-card
  face_tracker.py        Multi-face identity tracking
  card_generator.py      Physiological Identity Card (PNG)
  qr_util.py             QR codes + LAN helpers
  demo_playback.py       Labelled synthetic demo mode
data/demo_session.json   Synthetic demo data (not a real person)
feedback/                Visitor feedback web app (Node + SQL Server)
tests/                   Headless tests for the DSP and v2 logic
```

## Tests

```bash
python tests/test_v2_features.py
```

Headless (no camera needed): verifies BPM and respiration extraction from a synthetic signal, PERCLOS/drowsiness, SQI, the account system, session recording + report generation, the stability detector, multi-face tracking, and card generation.

## Author

**Sheikh Maaz Abdullah** — ADSE, Aptech · Exhibited at Aptech Vision 2025


---

## Repository Note

This repository is maintained by **Ayaan Tabani (AT Tech)**, Karachi, Pakistan. Original author and team credits in this README and the project license are preserved as provided with the source. Large binary assets (images, PDFs and similar media) from the original project archive are not included in this source snapshot; see the project documentation for asset details. Never commit real API keys or passwords — use environment variables (see any `.env.example` file).
