"""Change detection against the last confirmed position (vision/change.py, BUG-024). Synthetic renders only.

`render_board(..., lean=L)` draws pieces leaning L squares towards rank 8, like tall pieces seen from
behind White. At L = 0.7 the classical per-frame classifier already reads empty rank-3 squares as pieces
(the BUG-024 symptom on a real board); change detection reads the same frames correctly. At L >= 0.8 the
head of a piece reaches past the middle of the square behind it and change detection flags that square
too: a known limit, kept as a strict xfail.
"""
from pathlib import Path

import chess
import numpy as np
import pytest

from chesstor.config import TrackerConfig
from chesstor.observation import BLACK, EMPTY, WHITE, label_map
from chesstor.vision.change import CHANGE_THR, LEAD, ChangeDetector, lean_directions, square_weights
from chesstor.vision.geometry import homography, rectify
from chesstor.vision.occupancy import OccupancyModel
from chesstor.vision.synth import random_view, render_board

CFG = TrackerConfig.from_yaml(Path(__file__).resolve().parents[1] / "configs" / "default.yaml")
E2, E3, E4, E5 = (chess.parse_square(n) for n in ("e2", "e3", "e4", "e5"))


def after_e4(board: chess.Board) -> chess.Board:
    """Board after White's e2-e4, built without move generation."""
    b = board.copy()
    b.set_piece_at(E4, b.remove_piece_at(E2))
    return b


def scene(lean: float, seed: int = 3):
    start = chess.Board()
    img, corners = random_view(render_board(start, seed=1, lean=lean), seed=seed)
    H = homography(corners)
    canon = rectify(img, H)
    model = OccupancyModel().calibrate(canon)
    det = ChangeDetector(canon, label_map(start))
    return start, H, img.shape, model, det


def view(board: chess.Board, H: np.ndarray, lean: float, seed: int = 3, noise: int = 2,
         gain: float = 1.0, offset: float = 0.0) -> np.ndarray:
    img, _ = random_view(render_board(board, seed=noise, lean=lean), seed=seed)
    img = np.clip(img.astype(float) * gain + offset, 0, 255).astype(np.uint8)
    return rectify(img, H)


def wrong(probs: np.ndarray, board: chess.Board) -> list[str]:
    exp = label_map(board)
    return [chess.square_name(s) for s in range(64) if int(probs[s].argmax()) != int(exp[s])]


def confident_changes(probs: np.ndarray, board: chess.Board) -> list[str]:
    """Squares the tracker counts as changed (same rule as Tracker._changed, all squares visible)."""
    lab, conf = probs.argmax(axis=1), probs.max(axis=1)
    exp = label_map(board)
    return [chess.square_name(s) for s in range(64) if lab[s] != exp[s] and conf[s] >= CFG.medium_confidence]


def test_lead_fits_the_tracker_settings():
    """Regression (first version, 2026-12-21): changed squares capped at 0.6-0.7 never reached the tracker's
    medium_confidence, so no move was ever seen. The other label must also stay within unexplained_nats."""
    assert LEAD > CFG.medium_confidence
    assert np.log(LEAD / (1 - LEAD)) < CFG.unexplained_nats


def test_lean_points_away_from_a_camera_behind_white():
    _, H, shape, _, _ = scene(0.0)
    lean = lean_directions(H, shape)
    assert lean.shape == (64, 2)
    assert np.allclose(np.linalg.norm(lean, axis=1), 1.0)
    assert (lean[:, 1] < -0.4).all()                      # away from the camera = towards rank 8 (radially)
    assert lean[:, 1].mean() < -0.7
    assert np.allclose(lean_directions(None, None), [0.0, -1.0])


def test_weights_ignore_the_near_band_and_sum_to_one():
    w = square_weights(lean_directions(None, None))
    assert np.allclose(w.sum(axis=(1, 2)), 1.0)
    n = w.shape[1]
    assert w[:, -n // 5:, :].sum() == 0.0                 # bottom rows = near side when pieces lean up


def test_unchanged_board_reports_the_reference_labels():
    start, H, shape, model, det = scene(0.7)
    canon = view(start, H, 0.7)
    probs, r = det.predict(canon, model.predict(canon), lean=lean_directions(H, shape))
    assert wrong(probs, start) == []
    assert not r.changed.any()
    assert probs.shape == (64, 3) and np.all(probs > 0)


@pytest.mark.parametrize("seed", [3, 5, 8])
def test_leaning_pieces_fool_the_classical_classifier_but_not_change_detection(seed):
    start, H, shape, model, det = scene(0.7, seed)
    board = after_e4(start)
    canon = view(board, H, 0.7, seed)
    assert wrong(model.predict(canon), board) != []      # synthetic reproduction of the BUG-024 misreads
    probs, r = det.predict(canon, model.predict(canon), lean=lean_directions(H, shape))
    assert wrong(probs, board) == []
    assert sorted(np.flatnonzero(r.changed)) == [E2, E4]
    assert probs[E2, EMPTY] > probs[E2, BLACK]           # a square a piece left: "empty" over "captured"
    assert probs[E4, WHITE] > probs[E4, BLACK]           # colour hint from the classical model
    probs, _ = det.predict(canon, None, lean=lean_directions(H, shape), labels=label_map(start), mover=WHITE)
    assert confident_changes(probs, start) == ["e2", "e4"]  # what makes the tracker start a transition


def test_after_a_commit_the_old_reference_still_agrees_with_the_new_state():
    """Between the commit and the reference refresh the image differs from the reference at e2/e4: the
    evidence must follow the confirmed state, not suggest a black move (Black is now to move)."""
    start, H, shape, model, det = scene(0.5)
    board = after_e4(start)
    canon = view(board, H, 0.5)
    probs, r = det.predict(canon, None, lean=lean_directions(H, shape), labels=label_map(board), mover=BLACK)
    assert r.changed[E2] and r.changed[E4]
    assert confident_changes(probs, board) == []
    assert wrong(probs, board) == []


def test_a_capture_square_leans_to_the_mover():
    start, H, shape, model, det = scene(0.0)
    det.ref_labels = label_map(start)
    det.ref_labels[E4] = BLACK                     # pretend a black piece stood on e4 in the reference
    probs, _ = det.predict(view(after_e4(start), H, 0.0), None, lean=lean_directions(H, shape),
                           labels=det.ref_labels, mover=WHITE)
    assert probs[E4].argmax() == WHITE and probs[E4, EMPTY] > 1e-2     # capture likelier, "left" still open
    assert probs[E2].argmax() == EMPTY


def test_global_lighting_change_is_not_a_change():
    start, H, shape, model, det = scene(0.5)
    for gain, offset in ((1.0, 25.0), (1.0, -25.0), (0.85, 0.0)):
        canon = view(start, H, 0.5, gain=gain, offset=offset)
        _, r = det.predict(canon, model.predict(canon), lean=lean_directions(H, shape))
        assert not r.changed.any(), (gain, offset, r.score.max())


def test_reference_refreshes_only_when_the_image_agrees_with_the_confirmed_state():
    start, H, shape, model, det = scene(0.5)
    lean = lean_directions(H, shape)
    board = after_e4(start)
    canon = view(board, H, 0.5)
    _, r = det.predict(canon, lean=lean)
    vis = np.ones(64, bool)
    det.mark_state_changed()
    wrong_state = start.copy()                            # pretend the tracker had committed e2-e3 instead
    wrong_state.set_piece_at(E3, wrong_state.remove_piece_at(E2))
    assert det.maintain(canon, r, label_map(wrong_state), vis, tracking=True) == ""
    assert det.pending and det.refreshes == 0
    hidden = vis.copy()
    hidden[E5] = False                                    # a hand over the board: wait
    assert det.maintain(canon, r, label_map(board), hidden, tracking=True) == ""
    assert det.maintain(canon, r, label_map(board), vis, tracking=False) == ""
    assert det.maintain(canon, r, label_map(board), vis, tracking=True) == "refresh"
    assert not det.pending and np.array_equal(det.ref_labels, label_map(board))
    _, r2 = det.predict(view(board, H, 0.5, noise=4), lean=lean)
    assert not r2.changed.any()


def test_slow_lighting_drift_is_absorbed():
    start, H, shape, model, det = scene(0.5)
    lean = lean_directions(H, shape)
    labels = label_map(start)
    vis = np.ones(64, bool)
    for step in range(1, 41):                              # +1 grey level per frame, +40 in all
        canon = view(start, H, 0.5, offset=float(step))
        _, r = det.predict(canon, lean=lean)
        assert not r.changed.any(), step
        assert det.maintain(canon, r, labels, vis, tracking=True) == "drift"
    for _ in range(60):                                   # the light then stays: the reference catches up
        _, r = det.predict(canon, lean=lean)
        det.maintain(canon, r, labels, vis, tracking=True)
    assert r.score.max() < CHANGE_THR / 2


@pytest.mark.xfail(strict=True, reason="known limit: a 0.9-square lean covers the square behind (BUG-025)")
def test_very_tall_lean_does_not_flag_the_square_behind():
    start, H, shape, model, det = scene(0.9)
    board = after_e4(start)
    canon = view(board, H, 0.9)
    _, r = det.predict(canon, model.predict(canon), lean=lean_directions(H, shape))
    assert sorted(np.flatnonzero(r.changed)) == [E2, E4]


# ---- session level (needs the tracker and python-chess move generation) ------------------------------------
def _session_e4(monkeypatch, mode: str, lean: float):
    from chesstor.api.sessions import VISION_ENV, LiveSession
    monkeypatch.setenv(VISION_ENV, mode)
    start = chess.Board()
    img0, corners = random_view(render_board(start, seed=1, lean=lean), seed=3)
    h, w = img0.shape[:2]
    s = LiveSession("white")
    s.calibrate(img0, (corners / [w, h]).tolist())
    b = chess.Board()
    b.push_san("e4")
    img1, _ = random_view(render_board(b, seed=2, lean=lean), seed=3)
    snap, t = None, 0.0
    for img in [img0] * 8 + [img1] * 14:
        snap = s.process_frame(img, t)
        t += 1 / 7
    return s, snap


def test_session_with_leaning_pieces_commits_e4(monkeypatch):
    s, snap = _session_e4(monkeypatch, "change", 0.7)
    assert s.change is not None
    assert snap["moves"] == ["e4"]
    assert s.change.refreshes >= 1 and not s.change.pending
    assert np.array_equal(s.change.ref_labels, label_map(s.tracker.board))


def test_classical_mode_is_still_available(monkeypatch):
    s, snap = _session_e4(monkeypatch, "classical", 0.0)
    assert s.change is None
    assert snap["moves"] == ["e4"]
