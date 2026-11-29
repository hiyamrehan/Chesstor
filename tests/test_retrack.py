"""Re-tracking (BUG-007): the locked corners follow the board while a hand-held camera moves.

Synthetic frames only: a rendered board, then the whole picture moved by a small homography, the way a shaking
phone moves a flat board. Real phones are not covered by these tests.
"""
import chess
import cv2
import numpy as np
import pytest

from chesstor.api.sessions import LiveSession
from chesstor.vision.retrack import MOVING_SQUARES, BoardRetracker
from chesstor.vision.synth import random_view, render_board


def shake(img: np.ndarray, dx: float, dy: float, deg: float = 0.0, zoom: float = 1.0) -> np.ndarray:
    """3x3 matrix of a camera shake: rotation + zoom about the image centre, then a shift."""
    h, w = img.shape[:2]
    A = cv2.getRotationMatrix2D((w / 2, h / 2), deg, zoom)
    A[:, 2] += (dx, dy)
    return np.vstack([A, [0, 0, 1]])


def apply(img: np.ndarray, S: np.ndarray) -> np.ndarray:
    h, w = img.shape[:2]
    return cv2.warpPerspective(img, S, (w, h), borderMode=cv2.BORDER_CONSTANT, borderValue=(90, 90, 90))


def moved(corners: np.ndarray, S: np.ndarray) -> np.ndarray:
    return cv2.perspectiveTransform(corners.reshape(-1, 1, 2).astype(np.float32), S).reshape(4, 2)


@pytest.fixture(scope="module")
def scene():
    view, corners = random_view(render_board(chess.Board(), seed=1), seed=3)
    return view, corners


def test_follows_a_shaking_camera(scene):
    view, corners = scene
    rt = BoardRetracker(view, corners)
    rng = np.random.default_rng(0)
    S = np.eye(3)
    for _ in range(25):
        # a random walk of hand shake: a few px and a fraction of a degree per frame
        S = shake(view, *rng.normal(0, 4, 2), deg=rng.normal(0, 0.4), zoom=1 + rng.normal(0, 0.005)) @ S
        r = rt.update(apply(view, S))
        assert r.ok, r.reason
        assert np.abs(r.corners - moved(corners, S)).max() < 2.0


def test_large_drift_is_followed_by_re_keying(scene):
    """The phone wanders more than two squares away in small steps: the keyframe is replaced on the way."""
    view, corners = scene
    rt = BoardRetracker(view, corners)
    sq = float(np.linalg.norm(corners[1] - corners[0]) / 8)
    for i in range(1, 21):
        S = shake(view, i * 0.12 * sq, -i * 0.05 * sq, deg=i * 0.15)
        r = rt.update(apply(view, S))
        assert r.ok, (i, r.reason)
    assert np.abs(r.corners - moved(corners, S)).max() < 3.0


def test_fresh_sensor_noise_every_frame(scene):
    """Each frame is re-rendered with new noise (seed), as a real sensor would give."""
    _, corners = scene
    first, _ = random_view(render_board(chess.Board(), seed=1), seed=3)
    rt = BoardRetracker(first, corners)
    S = shake(first, 9, -6, deg=1.0)
    for seed in range(2, 8):
        img, _ = random_view(render_board(chess.Board(), seed=seed), seed=3)
        r = rt.update(apply(img, S))
        assert r.ok and np.abs(r.corners - moved(corners, S)).max() < 2.0


def test_hand_over_part_of_the_board_does_not_break_the_fit(scene):
    view, corners = scene
    rt = BoardRetracker(view, corners)
    S = shake(view, 7, 5, deg=0.8)
    img = apply(view, S)
    c = moved(corners, S)
    hand = np.array([c[2], (c[2] + c[1]) / 2, c.mean(axis=0), (c[2] + c[3]) / 2], np.int32)
    cv2.fillConvexPoly(img, hand, (60, 110, 170))      # any flat colour: no skin threshold involved
    r = rt.update(img)
    assert r.ok, r.reason
    assert np.abs(r.corners - c).max() < 2.5


def test_lost_board_keeps_last_corners_then_reacquires(scene):
    view, corners = scene
    rt = BoardRetracker(view, corners)
    S = shake(view, 5, 3)
    assert rt.update(apply(view, S)).ok
    held = rt.corners.copy()
    blank = np.full_like(view, 90)
    for _ in range(3):
        r = rt.update(blank)
        assert not r.ok and r.reason == "TOO_FEW_MATCHES"
        assert np.array_equal(r.corners, held)
    assert rt.failures == 3
    r = rt.update(apply(view, S))                                  # camera back on the board
    assert r.ok and rt.failures == 0
    assert np.abs(r.corners - moved(corners, S)).max() < 2.0


def test_frame_size_change_is_refused(scene):
    view, corners = scene
    rt = BoardRetracker(view, corners)
    r = rt.update(cv2.rotate(view, cv2.ROTATE_90_CLOCKWISE))      # phone turned from landscape to portrait
    assert not r.ok and r.reason == "FRAME_SIZE_CHANGED"


def test_fast_motion_reports_a_large_step(scene):
    view, corners = scene
    rt = BoardRetracker(view, corners)
    sq = float(np.linalg.norm(corners[1] - corners[0]) / 8)
    r = rt.update(apply(view, shake(view, 0.8 * sq, 0)))
    assert r.ok and r.step > MOVING_SQUARES
    r = rt.update(apply(view, shake(view, 0.8 * sq + 1, 0)))
    assert r.ok and r.step < MOVING_SQUARES


# ---- through the live session ----------------------------------------------------------------------
def _session(view, corners):
    h, w = view.shape[:2]
    s = LiveSession("white")
    s.calibrate(view, (corners / [w, h]).tolist())
    assert s.tracker.state.value == "TRACKING"
    return s


def test_session_stays_tracking_while_the_camera_shakes_and_still_sees_the_move(scene):
    """Without re-tracking, a shift of 0.6 square puts every crop between two squares: the tracker leaves
    TRACKING (the arrows vanish) and can never confirm a move. With it, nothing changes but the corners."""
    view, corners = scene
    s = _session(view, corners)
    before = np.array(s.board_info["corners"])
    sq = float(np.linalg.norm(corners[1] - corners[0]) / 8)
    t, states = 0.0, []
    for i in range(1, 7):                                          # drift to 0.6 square in small steps
        snap = s.process_frame(apply(view, shake(view, i * 0.1 * sq, 0, deg=i * 0.1)), t)
        states.append(snap["state"])
        t += 1 / 7
    S = shake(view, 0.6 * sq, 0, deg=0.6)
    for _ in range(8):
        snap = s.process_frame(apply(view, S), t)
        states.append(snap["state"])
        t += 1 / 7
    assert set(states) == {"TRACKING"}, states
    assert snap["board"]["tracking"]["ok"]
    h, w = view.shape[:2]
    shift_x = (np.array(snap["board"]["corners"]) - before)[:, 0].mean() * w
    assert shift_x == pytest.approx(0.6 * sq, abs=4)

    b = chess.Board()
    b.push_san("e4")
    after, _ = random_view(render_board(b, seed=2), seed=3)
    for _ in range(16):
        snap = s.process_frame(apply(after, S), t)
        t += 1 / 7
    assert snap["moves"] == ["e4"], snap["state"]


def test_session_drops_frames_while_the_camera_moves_fast(scene):
    view, corners = scene
    s = _session(view, corners)
    sq = float(np.linalg.norm(corners[1] - corners[0]) / 8)
    dropped = s.tracker.stats.dropped
    snap = s.process_frame(apply(view, shake(view, 0.9 * sq, 0)), 0.0)
    assert snap["board"]["tracking"]["moving"]
    assert s.tracker.stats.dropped == dropped + 1      # no authority: missing evidence, not a move
    assert snap["state"] == "TRACKING"


def test_session_does_not_trust_frames_when_the_board_cannot_be_found(scene):
    view, corners = scene
    s = _session(view, corners)
    dropped = s.tracker.stats.dropped
    snap = s.process_frame(np.full_like(view, 90), 0.0)
    assert not snap["board"]["tracking"]["ok"]
    assert snap["board"]["tracking"]["lost_frames"] == 1
    assert s.tracker.stats.dropped == dropped + 1
    assert snap["state"] == "TRACKING"                             # LOST_BOARD would force a recalibration
