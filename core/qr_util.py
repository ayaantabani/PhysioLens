"""
PhysioLens — QR Code Helper
=============================
Thin wrapper around the `qrcode` package so the rest of the app
degrades gracefully (visitors still get a clickable link on the
dashboard itself) if it isn't installed on the exhibition laptop.

Install with:  pip install "qrcode[pil]"
"""

import socket

try:
    import qrcode
    _HAS_QRCODE = True
except ImportError:
    _HAS_QRCODE = False


def get_local_ip() -> str:
    """
    Best-effort LAN IP so a phone on the same exhibition Wi-Fi/hotspot
    can reach the laptop's Dash server to download the card.
    Falls back to 127.0.0.1 (works only on the laptop itself) if
    nothing better can be found — e.g. no network interface up yet.
    """
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


def make_qr_image(data: str):
    """
    Returns a PIL.Image of the QR code for `data`, or None if the
    qrcode package isn't available. Caller should handle None by
    showing the raw URL/text as a fallback instead.
    """
    if not _HAS_QRCODE:
        return None

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=2,
    )
    qr.add_data(data)
    qr.make(fit=True)
    return qr.make_image(fill_color="#00e0a8", back_color="#141a22").convert("RGB")


def qrcode_available() -> bool:
    return _HAS_QRCODE
