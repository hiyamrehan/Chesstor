"""Opt-in diagnostic trace of a live session: what the tracker saw on every frame, never the frame itself.

Off unless the environment variable ``CHESSTOR_TRACE_DIR`` names a folder. Then every camera session writes
``<dir>/<session id>.jsonl``: one line at calibration, then one per frame with the derived observation
(64x3 probabilities, visible mask, quality), the re-tracking result and the tracker state/events after it.
No pixels, no video, nothing leaves the machine (AGENTS.md: do not store raw frames).

``load_trace`` turns a file back into the ``(t, ObservationFrame)`` stream that ``replay.track_observations``
and ``Tracker`` consume, so a real-board problem can be replayed offline (scripts/trace_report.py).
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np

from .observation import ObservationFrame

ENV = "CHESSTOR_TRACE_DIR"


class TraceWriter:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self._fh = path.open("a", encoding="utf-8")

    @classmethod
    def from_env(cls, session_id: str) -> TraceWriter | None:
        d = os.environ.get(ENV)
        return cls(Path(d) / f"{session_id}.jsonl") if d else None

    def write(self, record: dict) -> None:
        self._fh.write(json.dumps(record, separators=(",", ":")) + "\n")
        self._fh.flush()                       # a crashed or killed server still leaves a readable file

    def frame(self, f: ObservationFrame, raw_quality: float, extra: dict) -> None:
        self.write({"kind": "frame", "t": round(f.timestamp, 4),
                    "probs": np.round(f.probs, 3).tolist(), "visible": f.visible.astype(int).tolist(),
                    "quality": round(f.quality, 3), "raw_quality": round(raw_quality, 3), **extra})

    def close(self) -> None:
        self._fh.close()


def load_trace(path: str | Path) -> tuple[list[dict], list[tuple[float, ObservationFrame]]]:
    """(all records, observation stream). Skips a half-written last line."""
    records: list[dict] = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    obs = [(r["t"], ObservationFrame(r["t"], np.asarray(r["probs"], float),
                                     np.asarray(r["visible"], bool), float(r["quality"])))
           for r in records if r.get("kind") == "frame"]
    return records, obs
