"""
PhysioLens — Reading Stability Monitor
=========================================
Exhibition mode: watches the live reading and decides when it is
stable enough to auto-generate a visitor's identity card — BPM
holding within a small tolerance and signal quality above a floor
for a continuous stretch, with a cooldown so one visitor does not
trigger a pile of cards.
"""

import time
from collections import deque

from config import (AUTO_CARD_STABLE_SEC, AUTO_CARD_BPM_TOL,
                    AUTO_CARD_MIN_SQI, AUTO_CARD_COOLDOWN)


class StabilityMonitor:
    def __init__(self):
        self._window = deque()          # (t, bpm)
        self._last_trigger = -1e18      # no card generated yet

    def reset(self):
        self._window.clear()

    def feed(self, bpm, sqi, now: float = None) -> bool:
        """
        Feed one reading. Returns True exactly once when the reading
        becomes stable (the caller should generate the card), then
        stays False until the cooldown passes and stability re-occurs
        after a break.
        """
        now = now if now is not None else time.time()

        if bpm is None or sqi is None or sqi < AUTO_CARD_MIN_SQI:
            self._window.clear()
            return False

        self._window.append((now, float(bpm)))
        cutoff = now - AUTO_CARD_STABLE_SEC
        while self._window and self._window[0][0] < cutoff:
            self._window.popleft()

        span = self._window[-1][0] - self._window[0][0] if self._window else 0.0
        if span < AUTO_CARD_STABLE_SEC - 1e-9 or len(self._window) < 3:
            return False

        values = [v for _, v in self._window]
        if max(values) - min(values) > AUTO_CARD_BPM_TOL:
            return False

        if now - self._last_trigger < AUTO_CARD_COOLDOWN:
            return False

        self._last_trigger = now
        self._window.clear()
        return True
