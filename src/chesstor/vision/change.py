"""Change detection against the last confirmed position (BUG-024 cause 2, docs/P0-T8_findings.md fix 2).

The classical classifier asks "what is on this square?" from one frame. On a real board it answered "a
piece" for empty squares next to pieces, from the first frame on: seen from an angle, a piece leans over the
square behind it, and wood grain or glare add texture. Those misreads are static, so this module asks a
different question instead:

    "has this square changed since the last position the tracker confirmed?"

A reference image of the rectified board is kept together with the labels it showed (EMPTY / WHITE / BLACK
per square). Per frame each square gets a change score; an unchanged square reports its reference label, a
changed square reports "one of the other two labels". Which of the two is left to the colour hint (for a
square that was empty) and to the tracker's legal-move reasoning, which is where the project's contribution
lives. The tracker's input contract (``ObservationFrame``, 64x3 probabilities) does not change. This is an
established technique in camera chess projects, **not** a novelty claim.

Perspective: a tall piece leans away from the camera, over the near part of the square behind it. The change
score therefore weights each square's centre and far side and ignores a band on the near side
(``square_weights``). The "away from the camera" direction is estimated from the homography: the bottom
centre of the camera frame is taken as the point nearest the camera (true for a phone tilted down at a board
in front of it; for a top-down camera the lean is small anyway).

The reference is replaced only when the image agrees with the tracker's confirmed state: every square that
changed since the reference must be one whose confirmed label changed, and no other. So a wrong commit is
never absorbed into the reference; the detector keeps reporting evidence against it.

Raw frames are never stored: the reference is a 256 px rectified board in memory, replaced in place, dropped
with the session. Thresholds are set on synthetic renders only and are UNMEASURED on real boards (they are
vision constants, not tracker thresholds; ``configs/default.yaml`` is untouched)."""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from ..observation import BLACK, EMPTY, WHITE

WORK = 256                 # reference / comparison size of the rectified board (32 px squares)
BLUR = 5                   # Gaussian kernel: tolerates ~1-2 px of re-tracking jitter
CHANGE_THR = 14.0          # weighted mean Lab distance (8-bit units) where a square counts as changed (p=0.5)
CHANGE_SCALE = 3.0         # sigmoid width around CHANGE_THR
LEAN_SHIFT = 0.12          # weight centre moves this far (in squares) towards the square's far side
NEAR_CUT = -0.22           # ignore pixels closer to the camera than this (in squares from the centre)
DRIFT_ALPHA = 0.05         # slow update of unchanged squares (lighting drift) while nothing is pending
# A changed square reports its likelier new label with LEAD (times p_change), the other one with the rest.
# Two tracker settings bound it (configs/default.yaml; tests/test_change.py checks both). LEAD must be above
# medium_confidence (0.70), or the tracker never counts the square as changed and never sees a move (the
# bug in the first version of this module, 2026-12-21). log(LEAD / (1 - LEAD)) must stay below
# unexplained_nats (1.5), so a legal hypothesis that picks the other label (capture, en passant) still fits.
LEAD = 0.80


def _sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-x))


def lean_directions(H: np.ndarray | None, frame_shape: tuple[int, ...] | None,
                    canon_size: int = 512) -> np.ndarray:
    """(64, 2) unit vectors, per square: the direction pieces lean in the rectified image (x right, y down).

    Squares are indexed like python-chess (a1=0); the rectified image has a8 top-left and white at the bottom.
    Without a homography the default is "up" (camera behind White, at the bottom of the rectified board).
    """
    n = canon_size / 8
    centres = np.array([[(sq % 8 + 0.5) * n, (7 - sq // 8 + 0.5) * n] for sq in range(64)])
    if H is None or frame_shape is None:
        return np.tile(np.array([0.0, -1.0]), (64, 1))
    h, w = frame_shape[:2]
    p = H @ np.array([w / 2.0, float(h), 1.0])
    if abs(p[2]) < 1e-9:                       # camera point at infinity in the board plane: fall back
        return np.tile(np.array([0.0, -1.0]), (64, 1))
    near = p[:2] / p[2]
    d = centres - near
    norm = np.linalg.norm(d, axis=1, keepdims=True)
    return np.where(norm > 1e-6, d / np.maximum(norm, 1e-6), np.array([0.0, -1.0]))


def square_weights(lean: np.ndarray, n: int = WORK // 8) -> np.ndarray:
    """(64, n, n) weights per square: centre + far side; the near band (the piece in front leans in) is 0."""
    ax = (np.arange(n) + 0.5) / n - 0.5                     # -0.5 .. 0.5 square units
    xx, yy = np.meshgrid(ax, ax)
    out = np.empty((64, n, n))
    for sq in range(64):
        ux, uy = lean[sq]
        along = xx * ux + yy * uy
        perp = -xx * uy + yy * ux
        w = np.exp(-((along - LEAN_SHIFT) ** 2) / (2 * 0.28 ** 2) - perp ** 2 / (2 * 0.30 ** 2))
        w[along < NEAR_CUT] = 0.0
        out[sq] = w / w.sum()
    return out


def _lab(canon: np.ndarray) -> np.ndarray:
    small = cv2.resize(canon, (WORK, WORK), interpolation=cv2.INTER_AREA)
    if small.ndim == 2:
        small = cv2.cvtColor(small, cv2.COLOR_GRAY2BGR)
    small = cv2.GaussianBlur(small, (BLUR, BLUR), 0)
    return cv2.cvtColor(small, cv2.COLOR_BGR2LAB).astype(np.float32)


def _squares(img: np.ndarray) -> np.ndarray:
    """(H, W, C) -> (64, n, n, C), python-chess order (a1=0), rank 1 at the bottom of the image."""
    n = img.shape[0] // 8
    blocks = img.reshape(8, n, 8, n, -1).transpose(0, 2, 1, 3, 4)   # (row, col, n, n, C), row 0 = rank 8
    return blocks[::-1].reshape(64, n, n, -1)


@dataclass
class ChangeResult:
    score: np.ndarray        # (64,) weighted Lab distance to the reference
    p_change: np.ndarray     # (64,) probability that the square changed
    changed: np.ndarray      # (64,) bool, p_change > 0.5


class ChangeDetector:
    """Per-square change against a reference image of the last confirmed position."""

    def __init__(self, canon: np.ndarray, labels: np.ndarray):
        self.ref = _lab(canon)
        self.ref_labels = np.asarray(labels, dtype=np.int8).copy()
        self.pending = False              # the confirmed state moved on; replace the reference when it agrees
        self.refreshes = 0
        self._lean_key: bytes | None = None
        self._weights = square_weights(lean_directions(None, None))

    # ---------------------------------------------------------------------------------------------- scoring
    def _set_lean(self, lean: np.ndarray | None) -> None:
        if lean is None:
            return
        q = np.round(np.asarray(lean, dtype=float), 2)          # recompute only when the view really changed
        key = q.tobytes()
        if key != self._lean_key:
            self._lean_key = key
            self._weights = square_weights(q / np.maximum(np.linalg.norm(q, axis=1, keepdims=True), 1e-6))

    def compare(self, canon: np.ndarray, visible: np.ndarray | None = None,
                lean: np.ndarray | None = None) -> ChangeResult:
        self._set_lean(lean)
        cur = _lab(canon)
        d = _squares(cur - self.ref)                                         # (64, n, n, 3)
        w = self._weights[..., None]
        mean_d = (d * w).sum(axis=(1, 2))                       # (64, 3) per-square mean difference
        vis = np.ones(64, bool) if visible is None else np.asarray(visible, bool)
        offset = np.median(mean_d[vis], axis=0) if vis.any() else np.zeros(3)  # global lighting shift
        dist = np.linalg.norm(d - offset, axis=3)
        score = (dist * self._weights).sum(axis=(1, 2))
        p = _sigmoid((score - CHANGE_THR) / CHANGE_SCALE)
        return ChangeResult(score, p, p > 0.5)

    # ---------------------------------------------------------------------------------------------- evidence
    def predict(self, canon: np.ndarray, colour_probs: np.ndarray | None = None,
                visible: np.ndarray | None = None, lean: np.ndarray | None = None,
                labels: np.ndarray | None = None,
                mover: int | None = None) -> tuple[np.ndarray, ChangeResult]:
        """(64, 3) probabilities for the tracker, plus the raw change result.

        Unchanged square -> its reference label. Changed square -> the other two labels, the likelier one
        with ``LEAD``:
        * the confirmed label (``labels``), if the tracker already moved on from the reference there;
        * else, a square that was empty: the side to move (``mover``; pieces only arrive on the mover's
          turn), or without ``mover`` the colour ``colour_probs`` (classical or piece model, 64x3) prefers;
        * else, a square of the side to move: empty (the piece left); of the other side: the mover.
        The legal-move reasoning in the tracker makes the final call.
        """
        r = self.compare(canon, visible, lean)
        out = np.zeros((64, 3))
        for sq in range(64):
            ref = int(self.ref_labels[sq])
            pc = float(r.p_change[sq])
            out[sq, ref] = 1.0 - pc
            others = [k for k in (EMPTY, WHITE, BLACK) if k != ref]
            if labels is not None and int(labels[sq]) != ref:
                lead = int(labels[sq])
            elif ref == EMPTY:
                if mover is not None:
                    lead = int(mover)
                elif colour_probs is not None:
                    lead = WHITE if colour_probs[sq, WHITE] >= colour_probs[sq, BLACK] else BLACK
                else:
                    lead = WHITE
            elif mover is not None and ref != mover:
                lead = int(mover)
            else:
                lead = EMPTY
            other = others[1] if others[0] == lead else others[0]
            out[sq, lead] = pc * LEAD
            out[sq, other] = pc * (1 - LEAD)
        return np.clip(out, 1e-4, 1.0), r

    # ---------------------------------------------------------------------------------------------- upkeep
    def mark_state_changed(self) -> None:
        """Call after a commit or a manual correction: the reference is now out of date."""
        self.pending = True

    def agrees(self, r: ChangeResult, labels: np.ndarray, visible: np.ndarray) -> bool:
        """True if what changed in the image is exactly what changed in the confirmed state (all visible)."""
        if not np.asarray(visible, bool).all():
            return False
        return bool(np.array_equal(r.changed, np.asarray(labels) != self.ref_labels))

    def maintain(self, canon: np.ndarray, r: ChangeResult, labels: np.ndarray, visible: np.ndarray,
                 tracking: bool) -> str:
        """Keep the reference current. Returns "refresh", "drift" or "" (for traces and tests).

        * refresh: the image agrees with the confirmed state -> it becomes the new reference.
        * drift: nothing pending, the tracker is TRACKING and no square changed -> blend unchanged, visible
          squares slowly into the reference so slow lighting changes do not pile up into false changes.
        """
        labels = np.asarray(labels, dtype=np.int8)
        if not tracking:
            return ""
        if (self.pending or not np.array_equal(labels, self.ref_labels)) and self.agrees(r, labels, visible):
            self.ref = _lab(canon)
            self.ref_labels = labels.copy()
            self.pending = False
            self.refreshes += 1
            return "refresh"
        if self.pending or not np.array_equal(labels, self.ref_labels) or r.changed.any():
            return ""
        cur = _lab(canon)
        n = WORK // 8
        mask = np.asarray(visible, bool) & (r.score < 0.75 * CHANGE_THR)
        alpha = np.zeros((8, 8))
        for sq in np.flatnonzero(mask):
            alpha[7 - sq // 8, sq % 8] = DRIFT_ALPHA
        a = np.kron(alpha, np.ones((n, n)))[..., None].astype(np.float32)
        self.ref = (1 - a) * self.ref + a * cur
        return "drift"
