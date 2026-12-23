"""
PhysioLens — Demo Playback (Phase 5)
=======================================
If nobody has sat down for a while, the booth screen would otherwise
show flat "--" placeholders, which reads as broken to a passer-by.

This module cycles through a small bundled JSON of SYNTHETIC sample
data (data/demo_session.json — generated, not a recorded person) so
the screen stays lively between visitors. It is always paired with an
explicit "DEMO MODE" banner in the UI — this data must never be shown
as if it were a live reading.
"""

import json
import os
import time

_DATA_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "demo_session.json"
)

IDLE_TIMEOUT_S = 20.0     # no face for this long -> demo mode kicks in
TICK_SECONDS = 1.0        # how long each sample tick is shown for


class DemoPlayback:
    def __init__(self):
        self._ticks = []
        self._loaded = False
        self._start_time = None
        self._load()

    def _load(self):
        try:
            with open(_DATA_PATH, "r") as f:
                payload = json.load(f)
            self._ticks = payload.get("ticks", [])
            self._loaded = len(self._ticks) > 0
        except Exception:
            self._ticks = []
            self._loaded = False

    @property
    def available(self) -> bool:
        return self._loaded

    def current_tick(self) -> dict:
        """Returns the synthetic sample dict for 'now', looping forever."""
        if not self._loaded:
            return {}
        if self._start_time is None:
            self._start_time = time.time()
        elapsed = time.time() - self._start_time
        idx = int(elapsed / TICK_SECONDS) % len(self._ticks)
        return self._ticks[idx]

    def reset(self):
        """Call when a real visitor is detected again, so the next idle
        period restarts the loop from tick 0 rather than mid-sequence."""
        self._start_time = None
