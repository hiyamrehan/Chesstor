"""scripts/live_debug.py wraps the live server; the wrapped calls must accept what the API passes."""
import importlib.util
from pathlib import Path

import chess

from chesstor.api.sessions import LiveSession
from chesstor.tracker import Tracker
from chesstor.vision.synth import random_view, render_board

ROOT = Path(__file__).resolve().parents[1]


def test_wrapped_process_frame_accepts_the_api_timing_argument(tmp_path):
    spec = importlib.util.spec_from_file_location("live_debug", ROOT / "scripts" / "live_debug.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    orig_update, orig_pf = Tracker.update, LiveSession.process_frame
    try:
        st = mod.install(str(tmp_path / "trace.csv"))
        view, corners = random_view(render_board(chess.Board(), seed=1), seed=3)
        h, w = view.shape[:2]
        s = LiveSession("white")
        s.calibrate(view, (corners / [w, h]).tolist())
        timing = {"bytes": 1, "capture_ms": 1.0, "decode_ms": 1.0}            # what app.py passes
        snap = s.process_frame(view, 0.0, timing=timing)
        assert snap["state"] == "TRACKING"
        assert st["frames"] == 1 and st["proc_ms"] > 0
        st["fh"].close()
    finally:
        Tracker.update, LiveSession.process_frame = orig_update, orig_pf
