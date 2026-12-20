"""Piece recognition: 13 classes per square (empty + 6 white + 6 black), from an ONNX model (Phase 3, P3-T4).

Why: occupancy + colour (EMPTY/WHITE/BLACK) cannot tell a queen from a knight. The rules usually supply the
piece identity, but not for under-promotion (BUG-008) or a king/queen swap at the start. A learned model is
also the long-term answer to real-board misreads (BUG-015).

Contract (P3-T4): ``PieceClassifier.predict`` gives (64, 13) probabilities; ``to_observation`` sums them into
the tracker's (64, 3) EMPTY/WHITE/BLACK, so the tracker and the evaluation harness do not change. Square
recognition with a CNN is established work (e.g. Wölflein & Arandjelović); it is **not** claimed as novel.

Crops: each square is cut out as an upright 64x96 (w x h) patch, rotated so that the direction the pieces lean
in (away from the camera, ``change.lean_directions``) points up. The patch runs from 0.75 square below the
square's centre to 1.75 squares above it and is 1.5 squares wide, so a tall piece's head is inside its own
patch. The same function cuts the training crops (scripts/make_piece_crops.py), so training and inference see
identical patches.

Runtime: OpenCV's DNN module reads the ONNX file (no new runtime dependency). The model and its sidecar
``<model>.json`` (classes, input size, normalisation, crop version) are produced by
scripts/train_piece_classifier.py. Set ``CHESSTOR_PIECE_MODEL=<path to .onnx>`` to use one in live sessions.
No model ships with the repo, and none has been trained on real data yet: accuracy is UNMEASURED.
"""
from __future__ import annotations

import json
import os
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from ..observation import BLACK, EMPTY, WHITE

# Folder-safe names (Windows file systems ignore case, so "P" and "p" cannot both be folders).
CLASSES = ("empty", "wP", "wN", "wB", "wR", "wQ", "wK", "bP", "bN", "bB", "bR", "bQ", "bK")
SYMBOLS = (None, "P", "N", "B", "R", "Q", "K", "p", "n", "b", "r", "q", "k")
CROP_W, CROP_H = 64, 96
CROP_VERSION = 1                 # bump when the crop geometry changes; models record the version they saw
MODEL_ENV = "CHESSTOR_PIECE_MODEL"
_BELOW, _ABOVE, _WIDTH = 0.75, 1.75, 1.5     # patch extent in squares (see module docstring)


def class_of(symbol: str | None) -> int:
    """'P' -> 1, 'k' -> 12, None (empty square) -> 0."""
    return SYMBOLS.index(symbol)


def labels_13(board) -> np.ndarray:
    """(64,) class index per square for a python-chess board (a1=0)."""
    out = np.zeros(64, dtype=np.int64)
    for sq, piece in board.piece_map().items():
        out[sq] = class_of(piece.symbol())
    return out


def to_observation(p13: np.ndarray) -> np.ndarray:
    """(64, 13) -> (64, 3) EMPTY / WHITE / BLACK, the tracker's input."""
    p13 = np.asarray(p13, dtype=float).reshape(64, 13)
    out = np.empty((64, 3))
    out[:, EMPTY] = p13[:, 0]
    out[:, WHITE] = p13[:, 1:7].sum(axis=1)
    out[:, BLACK] = p13[:, 7:13].sum(axis=1)
    return np.clip(out / out.sum(axis=1, keepdims=True), 1e-4, 1.0)


def square_crops(canon: np.ndarray, lean: np.ndarray | None = None) -> np.ndarray:
    """(64, CROP_H, CROP_W, 3) upright patches from a rectified board (a8 top-left, white at the bottom)."""
    n = canon.shape[0] / 8
    if lean is None:
        lean = np.tile(np.array([0.0, -1.0]), (64, 1))
    out = np.empty((64, CROP_H, CROP_W, 3), dtype=np.uint8)
    img = canon if canon.ndim == 3 else cv2.cvtColor(canon, cv2.COLOR_GRAY2BGR)
    for sq in range(64):
        cx, cy = (sq % 8 + 0.5) * n, (7 - sq // 8 + 0.5) * n
        u = np.asarray(lean[sq], dtype=float)
        u = u / max(float(np.linalg.norm(u)), 1e-9)           # "up" in the patch
        v = np.array([-u[1], u[0]])                           # "right" in the patch
        span = _BELOW + _ABOVE
        # patch pixel (x, y) -> board point c + perp * v + along * u (inverse map for warpAffine)
        M = np.array([
            [_WIDTH * n / CROP_W * v[0], -span * n / CROP_H * u[0],
             cx - 0.5 * _WIDTH * n * v[0] + _ABOVE * n * u[0]],
            [_WIDTH * n / CROP_W * v[1], -span * n / CROP_H * u[1],
             cy - 0.5 * _WIDTH * n * v[1] + _ABOVE * n * u[1]],
        ])
        out[sq] = cv2.warpAffine(img, M, (CROP_W, CROP_H), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                                 borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0))
    return out


def _softmax(x: np.ndarray) -> np.ndarray:
    z = x - x.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


@dataclass
class ModelMeta:
    classes: tuple[str, ...] = CLASSES
    input_w: int = CROP_W
    input_h: int = CROP_H
    mean: tuple[float, float, float] = (0.485, 0.456, 0.406)     # RGB, on 0..1 pixels
    std: tuple[float, float, float] = (0.229, 0.224, 0.225)
    crop_version: int = CROP_VERSION
    extra: dict = field(default_factory=dict)

    @staticmethod
    def load(path: Path) -> ModelMeta:
        d = json.loads(path.read_text(encoding="utf-8"))
        known = {"classes", "input_w", "input_h", "mean", "std", "crop_version"}
        meta = ModelMeta(**{k: (tuple(v) if isinstance(v, list) else v) for k, v in d.items() if k in known},
                         extra={k: v for k, v in d.items() if k not in known})
        if tuple(meta.classes) != CLASSES:
            raise ValueError(f"model classes {meta.classes} differ from {CLASSES}")
        if meta.crop_version != CROP_VERSION:
            raise ValueError(f"model saw crop version {meta.crop_version}, runtime is {CROP_VERSION}")
        return meta


class PieceClassifier:
    """(64, 13) probabilities per rectified board. ``backend`` maps an NCHW float32 batch to logits."""

    def __init__(self, backend: Callable[[np.ndarray], np.ndarray], meta: ModelMeta | None = None,
                 name: str = "custom"):
        self.backend = backend
        self.meta = meta or ModelMeta()
        self.name = name

    @staticmethod
    def load(model_path: str | Path) -> PieceClassifier:
        path = Path(model_path)
        meta_path = path.with_suffix(path.suffix + ".json")
        if not meta_path.exists():
            raise FileNotFoundError(f"{meta_path} (written by scripts/train_piece_classifier.py) is missing")
        meta = ModelMeta.load(meta_path)
        net = cv2.dnn.readNetFromONNX(str(path))

        def run(batch: np.ndarray) -> np.ndarray:
            net.setInput(batch)
            return np.asarray(net.forward())

        return PieceClassifier(run, meta, name=path.name)

    def batch(self, crops: np.ndarray) -> np.ndarray:
        """uint8 BGR crops (N, H, W, 3) -> normalised NCHW float32 RGB batch."""
        m = self.meta
        x = crops[..., ::-1].astype(np.float32) / 255.0
        if x.shape[1:3] != (m.input_h, m.input_w):
            x = np.stack([cv2.resize(c, (m.input_w, m.input_h), interpolation=cv2.INTER_AREA) for c in x])
        x = (x - np.asarray(m.mean, np.float32)) / np.asarray(m.std, np.float32)
        return np.ascontiguousarray(x.transpose(0, 3, 1, 2))

    def predict(self, canon: np.ndarray, lean: np.ndarray | None = None) -> np.ndarray:
        logits = np.asarray(self.backend(self.batch(square_crops(canon, lean))), dtype=float).reshape(64, 13)
        return _softmax(logits)


_CACHE: dict[str, PieceClassifier] = {}


def from_env() -> PieceClassifier | None:
    """The classifier named by CHESSTOR_PIECE_MODEL (loaded once per path), or None when unset."""
    path = os.environ.get(MODEL_ENV, "").strip()
    if not path:
        return None
    if path not in _CACHE:
        _CACHE[path] = PieceClassifier.load(path)
    return _CACHE[path]


def start_position_check(p13: np.ndarray) -> dict:
    """How well a (64, 13) reading matches the standard start, with the squares that differ.

    Occupancy alone cannot see a swapped king and queen; this can. Informational only (not a gate) until the
    model is measured on real boards.
    """
    import chess

    exp = labels_13(chess.Board())
    got = np.asarray(p13).argmax(axis=1)
    wrong = [f"{chess.square_name(s)}: {CLASSES[got[s]]} (expected {CLASSES[exp[s]]})"
             for s in range(64) if got[s] != exp[s]]
    return {"match": int(64 - len(wrong)), "wrong": wrong}


def promotion_piece(p13: np.ndarray, square: int, white: bool) -> str:
    """Most likely promotion piece ('q', 'r', 'b', 'n') on ``square`` for the side that promoted (BUG-008)."""
    idx = {"q": 5, "r": 4, "b": 3, "n": 2}
    base = 0 if white else 6
    return max(idx, key=lambda k: float(p13[square, base + idx[k]]))
