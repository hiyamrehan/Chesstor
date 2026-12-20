"""Piece-recognition module (vision/pieces.py): crop geometry, model contract, helpers. No trained model here:
the classifier is driven by a stand-in backend, so these tests check plumbing, not accuracy."""
import json

import chess
import cv2
import numpy as np
import pytest

from chesstor.observation import BLACK, EMPTY, WHITE, label_map
from chesstor.vision.pieces import (
    CLASSES,
    CROP_H,
    CROP_VERSION,
    CROP_W,
    ModelMeta,
    PieceClassifier,
    class_of,
    labels_13,
    promotion_piece,
    square_crops,
    start_position_check,
    to_observation,
)
from chesstor.vision.synth import PIECE, render_board

BASE_Y = round(CROP_H * 1.75 / 2.5)        # patch row of the square centre


def one_hot(labels: np.ndarray, sure: float = 0.97) -> np.ndarray:
    p = np.full((64, 13), (1 - sure) / 12)
    p[np.arange(64), labels] = sure
    return p


def test_classes_are_folder_safe_and_map_to_python_chess_symbols():
    assert len(CLASSES) == 13 and len({c.lower() for c in CLASSES}) == 13      # case-insensitive file systems
    assert class_of(None) == 0 and CLASSES[class_of("Q")] == "wQ" and CLASSES[class_of("k")] == "bK"
    lab = labels_13(chess.Board())
    assert CLASSES[lab[chess.parse_square("e1")]] == "wK"
    assert CLASSES[lab[chess.parse_square("d8")]] == "bQ"
    assert (lab[16:48] == 0).all()


def test_to_observation_matches_the_tracker_labels():
    board = chess.Board()
    obs = to_observation(one_hot(labels_13(board)))
    assert obs.shape == (64, 3)
    assert np.allclose(obs.sum(axis=1), 1.0, atol=1e-3)
    assert (obs.argmax(axis=1) == label_map(board)).all()
    assert obs[0, WHITE] > 0.9 and obs[63, BLACK] > 0.9 and obs[30, EMPTY] > 0.9


def test_square_crops_put_the_piece_base_at_the_same_patch_position():
    canon = cv2.resize(render_board(chess.Board()), (512, 512), interpolation=cv2.INTER_AREA)
    crops = square_crops(canon)
    assert crops.shape == (64, CROP_H, CROP_W, 3) and crops.dtype == np.uint8
    white_fill = np.array(PIECE[chess.WHITE][0])
    black_fill = np.array(PIECE[chess.BLACK][0])
    e2, e7 = chess.parse_square("e2"), chess.parse_square("e7")
    assert np.abs(crops[e2, BASE_Y, CROP_W // 2].astype(int) - white_fill).max() < 12
    assert np.abs(crops[e7, BASE_Y, CROP_W // 2].astype(int) - black_fill).max() < 12
    a1 = chess.parse_square("a1")
    assert (crops[a1, :, :4] == 0).all()          # outside the board is black padding


def test_crops_follow_the_lean_direction():
    """A board whose pieces lean right (camera on the left): the patch is rotated so the lean points up."""
    canon = cv2.resize(render_board(chess.Board()), (512, 512), interpolation=cv2.INTER_AREA)
    turned = np.ascontiguousarray(np.rot90(canon, k=-1))            # rotate 90 degrees clockwise
    up = square_crops(canon)
    right_lean = np.tile(np.array([1.0, 0.0]), (64, 1))
    # the square that was e2 now sits where (row, col) were rotated; find it by its rectified position
    sq_up = chess.parse_square("e2")
    row, col = 7 - sq_up // 8, sq_up % 8
    new_row, new_col = col, 7 - row
    sq_turned = (7 - new_row) * 8 + new_col
    turned_crops = square_crops(turned, right_lean)
    assert np.abs(turned_crops[sq_turned].astype(int) - up[sq_up].astype(int)).mean() < 6


class FakeNet:
    def __init__(self, labels: np.ndarray):
        self.labels = labels
        self.seen: list[tuple[int, ...]] = []

    def __call__(self, batch: np.ndarray) -> np.ndarray:
        self.seen.append(batch.shape)
        logits = np.zeros((64, 13), np.float32)
        logits[np.arange(64), self.labels] = 8.0
        return logits


def test_classifier_contract_batch_shape_and_softmax():
    canon = cv2.resize(render_board(chess.Board()), (512, 512), interpolation=cv2.INTER_AREA)
    net = FakeNet(labels_13(chess.Board()))
    clf = PieceClassifier(net)
    p = clf.predict(canon)
    assert net.seen == [(64, 3, CROP_H, CROP_W)]
    assert p.shape == (64, 13) and np.allclose(p.sum(axis=1), 1.0)
    assert start_position_check(p) == {"match": 64, "wrong": []}


def test_start_check_sees_a_king_queen_swap_that_occupancy_cannot():
    lab = labels_13(chess.Board())
    d1, e1 = chess.parse_square("d1"), chess.parse_square("e1")
    lab[d1], lab[e1] = lab[e1], lab[d1]
    p = one_hot(lab)
    assert (to_observation(p).argmax(axis=1) == label_map(chess.Board())).all()   # occupancy: looks fine
    r = start_position_check(p)
    assert r["match"] == 62
    assert r["wrong"] == ["d1: wK (expected wQ)", "e1: wQ (expected wK)"]


def test_promotion_piece_picks_the_most_likely_type():
    p = np.full((64, 13), 0.01)
    c8 = chess.parse_square("c8")
    p[c8, class_of("N")] = 0.6
    p[c8, class_of("Q")] = 0.3
    assert promotion_piece(p, c8, white=True) == "n"
    p[c8, class_of("r")] = 0.9
    assert promotion_piece(p, c8, white=False) == "r"


def test_model_meta_round_trip_and_version_check(tmp_path):
    good = {"classes": list(CLASSES), "input_w": CROP_W, "input_h": CROP_H, "mean": [0.5] * 3,
            "std": [0.25] * 3, "crop_version": CROP_VERSION, "val_accuracy": 0.9}
    f = tmp_path / "m.onnx.json"
    f.write_text(json.dumps(good), encoding="utf-8")
    meta = ModelMeta.load(f)
    assert meta.mean == (0.5, 0.5, 0.5) and meta.extra == {"val_accuracy": 0.9}
    f.write_text(json.dumps({**good, "crop_version": CROP_VERSION + 1}), encoding="utf-8")
    with pytest.raises(ValueError, match="crop version"):
        ModelMeta.load(f)
    f.write_text(json.dumps({**good, "classes": list(reversed(CLASSES))}), encoding="utf-8")
    with pytest.raises(ValueError, match="classes"):
        ModelMeta.load(f)


def test_load_needs_the_sidecar(tmp_path):
    with pytest.raises(FileNotFoundError, match="train_piece_classifier"):
        PieceClassifier.load(tmp_path / "missing.onnx")


def test_from_env_is_off_by_default(monkeypatch):
    from chesstor.vision import pieces

    monkeypatch.delenv(pieces.MODEL_ENV, raising=False)
    assert pieces.from_env() is None


def test_session_uses_the_piece_model_when_one_is_configured(monkeypatch):
    """Live path with a stand-in model that reads the colour at the piece base (synthetic frames)."""
    from chesstor.api import sessions
    from chesstor.vision import pieces
    from chesstor.vision.synth import random_view

    def colour_net(batch: np.ndarray) -> np.ndarray:
        meta = ModelMeta()
        rgb = batch[:, :, BASE_Y, CROP_W // 2] * np.array(meta.std)[None] + np.array(meta.mean)[None]
        spread, level = rgb.max(axis=1) - rgb.min(axis=1), rgb.mean(axis=1)
        logits = np.zeros((64, 13), np.float32)
        logits[:, 0] = 4.0
        logits[(spread < 0.08) & (level > 0.8), class_of("P")] = 8.0
        logits[(spread < 0.08) & (level < 0.25), class_of("p")] = 8.0
        return logits

    monkeypatch.setattr(pieces, "from_env", lambda: PieceClassifier(colour_net, name="colour-stand-in"))
    view, corners = random_view(render_board(chess.Board(), seed=1), seed=3)
    h, w = view.shape[:2]
    s = sessions.LiveSession("white")
    snap = s.calibrate(view, (corners / [w, h]).tolist())
    assert snap["board"]["pieces"]["model"] == "colour-stand-in"
    assert snap["board"]["pieces"]["match"] == 48          # stand-in sees pawns only: back ranks differ
    b = chess.Board()
    b.push_san("e4")
    after, _ = random_view(render_board(b, seed=2), seed=3)
    t = 0.0
    for img in [view] * 8 + [after] * 14:
        snap = s.process_frame(img, t)
        t += 1 / 7
    assert snap["moves"] == ["e4"]
