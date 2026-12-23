"""
PhysioLens — Session Recorder
================================
Records one sample per second during a measurement session and
persists it to data/sessions/ as JSON (with an embedded summary)
plus a CSV twin for spreadsheet analysis.

A session belongs to an owner: an account username, or "guest"
for the try-without-login flow. The dashboard history and the
HTML report both read these files — nothing is re-derived.
"""

import csv
import json
import os
import time

_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SESSIONS_DIR = os.path.join(_BASE, "data", "sessions")

_FIELDS = ["t", "bpm", "sdnn", "resp_rate", "blink_rate",
           "perclos", "ear", "sqi", "quality"]


def _stats(values):
    vals = [v for v in values if v is not None]
    if not vals:
        return {"avg": None, "min": None, "max": None}
    return {"avg": round(sum(vals) / len(vals), 2),
            "min": round(min(vals), 2),
            "max": round(max(vals), 2)}


class SessionRecorder:
    """Accumulates throttled samples; finish() writes JSON + CSV."""

    def __init__(self, owner: str = "guest", sample_sec: float = 1.0,
                 sessions_dir: str = None):
        self.owner = owner or "guest"
        self.sample_sec = sample_sec
        self.dir = sessions_dir or SESSIONS_DIR
        self.started_at = time.time()
        self.session_id = time.strftime("%Y%m%d-%H%M%S",
                                        time.localtime(self.started_at))
        self.samples = []
        self._last = 0.0

    def record(self, now: float = None, **metrics):
        """Add a sample if the throttle interval has elapsed."""
        now = now if now is not None else time.time()
        if now - self._last < self.sample_sec:
            return False
        self._last = now
        row = {"t": round(now - self.started_at, 1)}
        for f in _FIELDS[1:]:
            v = metrics.get(f)
            row[f] = round(float(v), 3) if v is not None else None
        self.samples.append(row)
        return True

    def summary(self) -> dict:
        return {
            "session_id": self.session_id,
            "owner": self.owner,
            "started_at": time.strftime(
                "%Y-%m-%d %H:%M:%S", time.localtime(self.started_at)),
            "duration_sec": round(
                (self.samples[-1]["t"] if self.samples else 0.0), 1),
            "samples": len(self.samples),
            "bpm": _stats([s["bpm"] for s in self.samples]),
            "sdnn": _stats([s["sdnn"] for s in self.samples]),
            "resp_rate": _stats([s["resp_rate"] for s in self.samples]),
            "blink_rate": _stats([s["blink_rate"] for s in self.samples]),
            "perclos": _stats([s["perclos"] for s in self.samples]),
            "sqi": _stats([s["sqi"] for s in self.samples]),
        }

    def finish(self):
        """
        Write the session files. Returns (json_path, csv_path),
        or (None, None) when there is nothing worth saving.
        """
        if len(self.samples) < 5:
            return None, None
        os.makedirs(self.dir, exist_ok=True)
        base = f"session-{self.session_id}-{self.owner}"
        json_path = os.path.join(self.dir, base + ".json")
        csv_path = os.path.join(self.dir, base + ".csv")

        payload = {"summary": self.summary(), "samples": self.samples}
        with open(json_path, "w") as f:
            json.dump(payload, f, indent=1)
        with open(csv_path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=_FIELDS)
            w.writeheader()
            w.writerows(self.samples)
        return json_path, csv_path


def list_sessions(owner: str = None, sessions_dir: str = None) -> list:
    """
    Summaries of all saved sessions, newest first. When owner is
    given, only that owner's sessions are returned.
    """
    d = sessions_dir or SESSIONS_DIR
    out = []
    if not os.path.isdir(d):
        return out
    for name in sorted(os.listdir(d), reverse=True):
        if not (name.startswith("session-") and name.endswith(".json")):
            continue
        try:
            with open(os.path.join(d, name)) as f:
                summary = json.load(f).get("summary", {})
        except Exception:
            continue
        if owner and summary.get("owner") != owner:
            continue
        summary["file"] = name
        out.append(summary)
    return out


def load_session(filename: str, sessions_dir: str = None) -> dict:
    d = sessions_dir or SESSIONS_DIR
    with open(os.path.join(d, filename)) as f:
        return json.load(f)
