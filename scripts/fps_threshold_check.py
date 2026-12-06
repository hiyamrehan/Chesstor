"""Does the tracker confirm one real move at a given frame rate?  (simulated check, no engine, no camera)

Feeds identical synthetic frames of 1.e4 to a LiveSession at several frame rates and prints whether
the move is confirmed and how long it took. Used in the report (section "First Real-Board Runs") to
show why a phone delivering about 0.8 frames per second can never confirm a move.

    python scripts/fps_threshold_check.py
"""
from __future__ import annotations

import chess
import numpy as np

from chesstor.api.sessions import LiveSession
from chesstor.vision.synth import random_view, render_board

START, AFTER = chess.Board(), chess.Board()
AFTER.push_san("e4")
SEED = 3


def run(fps: float, secs_after: float = 12.0) -> str:
    img0, corners = random_view(render_board(START, seed=1), seed=SEED)
    norm = (corners / np.array([img0.shape[1], img0.shape[0]])).tolist()
    s = LiveSession()
    s._request_analysis = lambda: None  # no engine needed for this check
    s.calibrate(img0, norm)
    t, dt, k = 0.0, 1.0 / fps, 0
    while t < 2.0:  # two seconds of the unchanged start position
        s.process_frame(random_view(render_board(START, seed=10 + k), seed=SEED)[0], t)
        t, k = t + dt, k + 1
    t_move, snap = t, {}
    while t < t_move + secs_after:  # the move is made instantly and stays
        snap = s.process_frame(random_view(render_board(AFTER, seed=10 + k), seed=SEED)[0], t)
        t, k = t + dt, k + 1
        if snap["ply"] >= 1:
            return f"confirmed {snap['moves']} after {t - t_move:.2f} s"
    return f"NOT confirmed in {secs_after:.0f} s (final state {snap['state']})"


if __name__ == "__main__":
    for f in (0.8, 2, 3, 3.5, 4, 5, 7, 10):
        print(f"{f:>4} frames/s -> {run(f)}")
