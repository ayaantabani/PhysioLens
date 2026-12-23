"""
PhysioLens — Physiological Identity Card Generator
=====================================================
Phase 4. Renders a single shareable PNG card from a biometric
snapshot: headline stats + a small radar/fingerprint chart built
from four normalised axes (Heart Rate, Calm, Focus, Freshness).

This is a fun keepsake, not a diagnostic artefact — the footer
disclaimer is intentionally always present and never suppressed.

Pure Pillow. No network calls, no external assets required
(falls back to PIL's built-in bitmap font if no TTF is found).
"""

import math
import time
import uuid

from PIL import Image, ImageDraw, ImageFont

CARD_W, CARD_H = 1000, 620
BG_TOP    = (10, 14, 20)
BG_BOTTOM = (18, 24, 33)
PANEL     = (23, 30, 40)
ACCENT    = (0, 224, 168)
TEXT      = (231, 237, 245)
SUBTEXT   = (125, 139, 160)
GRID      = (48, 58, 72)


def _font(size, bold=False):
    """Best-effort TTF lookup with a safe fallback to the default bitmap font."""
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold
        else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
    ]
    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            continue
    return ImageFont.load_default()


def _vgradient(draw, w, h, top, bottom):
    for y in range(h):
        t = y / max(h - 1, 1)
        color = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        draw.line([(0, y), (w, y)], fill=color)


def _score_heart_rate(bpm):
    if bpm is None:
        return 0.5
    return max(0.0, min(1.0, (bpm - 50.0) / (120.0 - 50.0)))


def _score_calm(sdnn):
    if sdnn is None:
        return 0.5
    return max(0.0, min(1.0, (sdnn - 20.0) / (100.0 - 20.0)))


def _score_focus(blink_rate):
    if blink_rate is None:
        return 0.5
    # Fewer blinks (within a sane band) reads as more focused for this demo.
    return max(0.0, min(1.0, 1.0 - (blink_rate - 5.0) / (25.0 - 5.0)))


def _score_breathe(resp_rate):
    if resp_rate is None:
        return 0.5
    # Closest to a calm ~16 breaths/min scores highest.
    return max(0.0, min(1.0, 1.0 - abs(resp_rate - 16.0) / 14.0))


def _score_freshness(ear_current, ear_baseline):
    if not ear_baseline:
        return 0.5
    ratio = ear_current / ear_baseline
    return max(0.0, min(1.0, (ratio - 0.7) / (1.0 - 0.7)))


def _draw_radar(draw, cx, cy, r, scores, labels):
    """scores: list[float 0..1], labels: list[str] — same length (4 or 5)."""
    n = len(scores)
    angle_step = 2 * math.pi / n
    start = -math.pi / 2

    # grid rings
    for ring in (0.25, 0.5, 0.75, 1.0):
        pts = []
        for i in range(n):
            a = start + i * angle_step
            pts.append((cx + r * ring * math.cos(a), cy + r * ring * math.sin(a)))
        pts.append(pts[0])
        draw.line(pts, fill=GRID, width=1)

    # spokes + labels
    font = _font(15)
    for i in range(n):
        a = start + i * angle_step
        x, y = cx + r * math.cos(a), cy + r * math.sin(a)
        draw.line([(cx, cy), (x, y)], fill=GRID, width=1)
        lx, ly = cx + (r + 34) * math.cos(a), cy + (r + 34) * math.sin(a)
        bbox = draw.textbbox((0, 0), labels[i], font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        draw.text((lx - tw / 2, ly - th / 2), labels[i], fill=SUBTEXT, font=font)

    # data polygon
    poly = []
    for i in range(n):
        a = start + i * angle_step
        val = max(0.06, scores[i])  # keep a visible dot even at 0
        poly.append((cx + r * val * math.cos(a), cy + r * val * math.sin(a)))
    draw.polygon(poly, fill=(0, 224, 168, 70), outline=ACCENT)
    for p in poly:
        draw.ellipse([p[0] - 4, p[1] - 4, p[0] + 4, p[1] + 4], fill=ACCENT)


def generate_card(snapshot: dict, card_id: str = None) -> tuple:
    """
    Build the identity card PNG from a worker snapshot dict
    (same shape as DashboardWorker.get_snapshot()).

    Returns
    -------
    (PIL.Image, card_id)
    """
    card_id = card_id or uuid.uuid4().hex[:10]

    img = Image.new("RGB", (CARD_W, CARD_H), BG_TOP)
    draw = ImageDraw.Draw(img, "RGBA")
    _vgradient(draw, CARD_W, CARD_H, BG_TOP, BG_BOTTOM)

    # header
    draw.text((40, 34), "PhysioLens", font=_font(34, bold=True), fill=TEXT)
    draw.text((40, 76), "Physiological Identity Card", font=_font(16), fill=SUBTEXT)
    ts = time.strftime("%d %b %Y  ·  %H:%M")
    draw.text((CARD_W - 260, 40), ts, font=_font(14), fill=SUBTEXT)
    draw.text((CARD_W - 260, 60), f"ID  {card_id}", font=_font(14), fill=SUBTEXT)

    draw.line([(40, 118), (CARD_W - 40, 118)], fill=GRID, width=1)

    # left: big stat readouts
    bpm = snapshot.get("bpm")
    sdnn = snapshot.get("sdnn")
    blink_rate = snapshot.get("blink_rate")
    stress_label = (snapshot.get("stress_label") or (None,))[0]
    attn_label = (snapshot.get("attention_label") or (None,))[0]
    fatigue_label = (snapshot.get("fatigue_label") or (None,))[0]

    resp_rate = snapshot.get("resp_rate")
    rows = [
        ("HEART RATE", f"{bpm:.0f} BPM" if bpm else "--"),
        ("RESPIRATION", f"{resp_rate:.0f} /min" if resp_rate else "--"),
        ("STRESS (HRV)", f"{stress_label or '--'}  ·  SDNN {sdnn:.0f} ms" if sdnn else (stress_label or "--")),
        ("ATTENTION", f"{attn_label or '--'}  ·  {blink_rate:.0f} bpm-blink" if blink_rate is not None else (attn_label or "--")),
        ("FATIGUE", fatigue_label or "--"),
    ]
    y = 150
    for label, value in rows:
        draw.text((40, y), label, font=_font(13), fill=SUBTEXT)
        draw.text((40, y + 20), value, font=_font(26, bold=True), fill=TEXT)
        y += 66

    # right: radar / fingerprint chart
    cx, cy, r = 700, 322, 132
    scores = [
        _score_heart_rate(bpm),
        _score_calm(sdnn),
        _score_focus(blink_rate),
        _score_freshness(snapshot.get("ear_current", 0.0), snapshot.get("ear_baseline")),
        _score_breathe(resp_rate),
    ]
    labels = ["Heart Rate", "Calm", "Focus", "Freshness", "Breathe"]
    draw.text((cx - 90, cy - r - 60), "YOUR FINGERPRINT", font=_font(13), fill=SUBTEXT)
    _draw_radar(draw, cx, cy, r, scores, labels)

    # feedback QR — links to the feedback form when configured
    fb_url = snapshot.get("feedback_url")
    if fb_url:
        try:
            from core.qr_util import make_qr_image
            qr_img = make_qr_image(fb_url)
        except Exception:
            qr_img = None
        if qr_img is not None:
            qr_img = qr_img.resize((96, 96))
            img.paste(qr_img, (CARD_W - 136, 392))
            draw.text((CARD_W - 136, 492), "Share feedback",
                      font=_font(11), fill=SUBTEXT)

    # footer disclaimer — always present
    draw.line([(40, CARD_H - 64), (CARD_W - 40, CARD_H - 64)], fill=GRID, width=1)
    draw.text(
        (40, CARD_H - 46),
        "For fun and self-awareness only — not a medical device, diagnosis, or reading.",
        font=_font(13),
        fill=SUBTEXT,
    )
    draw.text(
        (40, CARD_H - 28),
        "Generated locally on-device via webcam rPPG · PhysioLens · Aptech Vision 2025",
        font=_font(12),
        fill=SUBTEXT,
    )

    return img, card_id
