# PhysioLens — Research Basis

PhysioLens is an engineering implementation of published, peer-reviewed
science. This document records, for each method used, **what the paper
actually did, what it found (with numbers), what PhysioLens takes from
it, and where PhysioLens differs** — including the differences that make
PhysioLens less accurate than the research systems. That honesty is
deliberate: it is what separates a research-grounded project from a
demo.

---

## 1. The founding demonstration — Verkruysse, Svaasand & Nelson (2008)

**Citation.** Verkruysse, W., Svaasand, L. O., & Nelson, J. S. (2008).
Remote plethysmographic imaging using ambient light. *Optics Express*,
16(26), 21434–21445. https://doi.org/10.1364/OE.16.021434
**Full text (open access):** https://pmc.ncbi.nlm.nih.gov/articles/PMC2717852/

**What they did.** Recorded faces with consumer Canon PowerShot cameras
(< $200) in ordinary daylight/fluorescent light, 15–30 fps at 640×480,
subjects 1–2 m away. They spatially averaged pixel values over a region
of interest (ROI), removed the DC component, applied a **4th-order
Butterworth band-pass filter with forward–reverse (zero-phase)
filtering**, and Fourier-transformed the result.

**What they found.**
- The **green channel carries the strongest plethysmographic signal**,
  consistent with the (oxy-)haemoglobin absorption peak; red and blue
  also contain pulse information.
- Heart rate and **respiration rate are both recoverable** — respiration
  appears as a slow baseline/amplitude modulation of the cardiac signal.
- Up to the **4th harmonic** of the heart rate was visible, i.e. the
  waveform shape, not just the rate. A heartbeat changes reflectance by
  roughly **1%**.
- Extracted heart rate was in **excellent agreement** with a commercial
  pressure-cuff device.
- Averaging over an ROI matters: a single pixel carries the same heart
  signal but far more camera noise. ROI choice itself is not critical —
  even the whole face worked.
- The two stated limits: **movement artefacts** and camera (CCD) noise.

**What PhysioLens takes.** The core pipeline is this paper's: green
channel → ROI spatial averaging (forehead + both cheeks instead of one
rectangular ROI) → DC removal → 4th-order zero-phase Butterworth
band-pass (0.7–3.0 Hz) → FFT peak. The v2 respiration channel is also
theirs: the 0.1–0.5 Hz band of the same signal.

---

## 2. Validation against a medical reference — Poh, McDuff & Picard (2010)

**Citation.** Poh, M.-Z., McDuff, D. J., & Picard, R. W. (2010).
Non-contact, automated cardiac pulse measurements using video imaging
and blind source separation. *Optics Express*, 18(10), 10762–10774.
https://doi.org/10.1364/OE.18.010762

**What they did.** A built-in laptop webcam (15 fps, 640×480), 12
participants of varying ages and skin colours, compared against an
**FDA-approved finger blood-volume-pulse (BVP) sensor** using
Bland–Altman agreement analysis (372 measurement pairs). Their method
adds ICA (blind source separation) over the RGB channels.

**What they found — and why it matters for PhysioLens.**
- **The raw green channel alone** (i.e. the Verkruysse/PhysioLens
  approach, no ICA): mean bias **0.09 BPM**, RMSE **6.00 BPM**, r = 0.89
  at rest. With ICA: bias −0.05 BPM, RMSE **2.29 BPM**, r = 0.98.
- Under deliberate head motion, raw green degrades badly (RMSE 19.36
  BPM, r = 0.15); ICA recovers it (RMSE 4.63 BPM, r = 0.95).
- **Three participants measured simultaneously** in one webcam frame:
  RMSE 2.23 / 2.66 / 4.56 BPM — the precedent for PhysioLens's
  multi-face exhibition mode.
- A < $40, 1.3 MP webcam is sufficient; performance held across ROI
  luminance 61–125 and is expected to degrade in dim light.

**Where PhysioLens differs — stated plainly.** PhysioLens uses the
**raw green channel, not ICA**. Its realistic accuracy class is
therefore the paper's raw-green numbers (≈6 BPM RMSE at rest, worse
in motion), not the ICA numbers. PhysioLens compensates partially —
MediaPipe landmark-tracked ROIs (their tracker was a Haar cascade),
multi-ROI averaging, BPM smoothing, and a live Signal Quality Index
that warns when a reading is unreliable — but it does not claim ICA
accuracy. Adding a channel-separation stage (ICA, or the later
CHROM/POS methods) is the clearest future upgrade.

---

## 3. Multiparameter measurement + HRV — Poh, McDuff & Picard (2011)

**Citation.** Poh, M.-Z., McDuff, D. J., & Picard, R. W. (2011).
Advancements in noncontact, multiparameter physiological measurements
using a webcam. *IEEE Transactions on Biomedical Engineering*, 58(1),
7–11. https://doi.org/10.1109/TBME.2010.2086456
**Full text (authors' PDF):** https://dam-prod.media.mit.edu/x/files/pdfs/11.Poh-etal-TBME.pdf

**What they did.** Extended the 2010 method from heart rate alone to
**heart rate, respiratory rate and heart-rate variability** in one
webcam pipeline. 12 participants at 0.5 m, 15 fps, validated against
an FDA-approved finger BVP sensor **and a chest-belt respiration
sensor** (both 256 Hz). HRV was computed from inter-beat intervals via
the Lomb periodogram (LF 0.04–0.15 Hz, HF 0.15–0.4 Hz); respiration
was read from the centre frequency of the HF peak (respiratory sinus
arrhythmia) — their worked example: HF peak at 0.23 Hz → 14
breaths/min, matching the chest belt.

**What they found.** High agreement with both reference sensors across
all parameters; the first demonstration of noncontact HRV measurement
with a simple, low-cost setup.

**What PhysioLens takes.** The multiparameter concept itself — HR,
HRV and respiration from one signal — and the validation framing.
PhysioLens's HRV is time-domain **SDNN** of peak intervals (a standard
HRV statistic) rather than their frequency-domain LF/HF, and its
respiration is extracted from the signal's low band directly (the
Verkruysse route) rather than from the HRV HF peak. Both are
simplifications, recorded here as such.

---

## 4. Eye Aspect Ratio — Soukupová & Čech (2016)

**Citation.** Soukupová, T., & Čech, J. (2016). Real-Time Eye Blink
Detection using Facial Landmarks. *21st Computer Vision Winter
Workshop*, Rimske Toplice, Slovenia.
**Full text:** https://cmp.felk.cvut.cz/ftp/articles/cech/Soukupova-CVWW-2016.pdf

**What they did.** From facial landmarks, they derive a single scalar
per frame — the **Eye Aspect Ratio**,
EAR = (‖p₂−p₆‖ + ‖p₃−p₅‖) / (2·‖p₁−p₄‖) — which is roughly constant
while the eye is open and falls toward zero as it closes (a blink
lasts ~100–400 ms). An SVM over a 13-frame temporal window of EAR
values detects blinks, outperforming the then state of the art on two
standard datasets.

**What PhysioLens takes.** The EAR formula itself, computed from
MediaPipe Face Mesh landmarks (the code credits this paper inline).
PhysioLens replaces their trained SVM with **personal-baseline
thresholding** — each user's open-eye EAR is calibrated for ~2 s and
the blink threshold is set at 76% of it — which needs no training data
and adapts to the individual, at some cost in robustness.

---

## 5. PERCLOS — Dinges, Mallis, Maislin & Powell (1998)

**Citation.** Dinges, D. F., Mallis, M. M., Maislin, G., & Powell,
J. W. IV (1998). Evaluation of Techniques for Ocular Measurement as
an Index of Fatigue and the Basis for Alertness Management. *NHTSA
Final Report DOT HS 808 762*; summarised in FHWA Tech Brief
FHWA-MCRT-98-006, "PERCLOS: A Valid Psychophysiological Measure of
Alertness As Assessed by Psychomotor Vigilance" (Oct 1998).
**Full text:** https://rosap.ntl.bts.gov/view/dot/2518/dot_2518_DS1.pdf

**What they did.** In a controlled **42-hour sleep-deprivation**
study, ocular measures were validated against lapses on the
Psychomotor Vigilance Task (PVT). **PERCLOS** — defined by Wierwille
et al. (1994) as the **proportion of time in a minute that the eyes
are at least 80% closed** — was found to be **the most reliable and
valid** measure of alertness of everything tested, ahead of EEG
algorithms, blink monitors and head-position sensing.

**What PhysioLens takes.** The metric and its one-minute window.
Implementation note: PhysioLens approximates "≥80% closed" by EAR
below the personal blink threshold sustained across the window —
an approximation of the scored-eyelid definition, not the laboratory
measurement. The alert threshold (15%) sits in the range the applied
literature associates with emerging fatigue.

---

## Summary — method map

| PhysioLens channel | Source | PhysioLens simplification |
|---|---|---|
| Heart rate (green channel, Butterworth + FFT) | Verkruysse et al. 2008 | Landmark ROIs instead of manual ROI |
| Accuracy expectations / multi-face | Poh et al. 2010 | No ICA — raw-green accuracy class |
| HRV + respiration from one signal | Poh et al. 2011 | Time-domain SDNN; direct low-band respiration |
| Blink / attention / fatigue (EAR) | Soukupová & Čech 2016 | Personal threshold instead of trained SVM |
| Drowsiness (PERCLOS) | Dinges et al. 1998 (def. Wierwille 1994) | EAR-based approximation of 80% closure |

**Known limitations (from the papers themselves):** movement is the
dominant error source; dim light lowers SNR; no webcam method in
these papers measures blood pressure or SpO2 — and neither does
PhysioLens.
