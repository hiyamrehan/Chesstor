"""Live frames smaller than the calibration frame (BUG-024 capture speed-up). Synthetic frames only."""
import chess
import cv2
import numpy as np

from chesstor.api.sessions import LiveSession
from chesstor.vision.synth import random_view, render_board


def _calibrated(shape=(1280, 960)):
    view, corners = random_view(render_board(chess.Board(), seed=1), out_size=shape, seed=3)
    h, w = view.shape[:2]
    s = LiveSession("white")
    s.calibrate(view, (corners / [w, h]).tolist())
    return s, view


def _shrink(img: np.ndarray, long_side: int) -> np.ndarray:
    h, w = img.shape[:2]
    k = long_side / max(h, w)
    size = (int(round(w * k)) // 2 * 2, int(round(h * k)) // 2 * 2)
    return cv2.resize(img, size, interpolation=cv2.INTER_AREA)


def test_frames_at_the_live_sizes_still_commit_a_move():
    for long_side in (800, 480):
        s, view = _calibrated()
        b = chess.Board()
        b.push_san("e4")
        after, _ = random_view(render_board(b, seed=2), out_size=(1280, 960), seed=3)
        t, snap = 0.0, None
        for img in [view] * 8 + [after] * 14:
            snap = s.process_frame(_shrink(img, long_side), t)
            t += 1 / 7
        assert snap["moves"] == ["e4"], long_side
        assert snap["board"]["frame"] == {"width": 1280, "height": 960}     # overlay geometry unchanged


def test_a_rotated_frame_is_dropped_not_misread():
    s, view = _calibrated()
    before = s.tracker.stats.dropped
    portrait = np.ascontiguousarray(np.rot90(view))          # phone turned after a landscape calibration
    snap = s.process_frame(portrait, 0.0)
    assert snap["quality"] == 0.0
    assert s.tracker.stats.dropped == before + 1
    assert snap["moves"] == []
