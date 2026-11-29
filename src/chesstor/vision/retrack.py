"""Re-tracking: keep the locked board corners on the board while a hand-held camera moves (BUG-007).

Calibration fixes the four board corners once. With the phone held in the hand the board then slides in
the picture, the 64 crops land on the wrong squares, the tracker sees "changed squares" that are really
camera motion, leaves TRACKING and the arrows disappear. This module follows the board instead:

1. ``goodFeaturesToTrack`` on a *keyframe*, inside the board quad (grown a little so the board's frame
   counts too). Checker corners make excellent features, so a chessboard is never short of them.
2. Pyramidal Lucas-Kanade optical flow keyframe -> current frame, kept only where the backward flow
   returns to the start point (forward-backward check).
3. One homography from the surviving matches with RANSAC. The board is a plane, so a shaking camera
   moves all of it by one homography; a hand, or a piece being moved, does not, and lands in the outliers.
4. New corners = that homography applied to the keyframe's corners. Tracking always starts from the
   keyframe, not the previous frame, so small errors do not add up while the phone stays near the same
   place. The keyframe is replaced only once the board has moved by more than ``REKEY_SQUARES``.

If any step fails the corners stay where they were and ``ok`` is False: the caller should not trust that
frame. Nothing here decides chess truth; it only says where the board is. The constants are engineering
defaults, checked on synthetic frames only (tests/test_retrack.py). Real phones are UNMEASURED.
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

MAX_SIDE = 640              # work on a frame whose longest side is at most this (speed)
MAX_FEATURES = 300
MIN_INLIERS = 15            # RANSAC matches needed to trust the homography
MIN_INLIER_RATIO = 0.4      # ... and as a fraction of the keyframe's features (a hand over most fails)
FB_MAX_ERR = 1.0            # forward-backward flow error allowed, in working-scale pixels
RANSAC_PX = 2.0
REKEY_SQUARES = 0.5         # replace the keyframe once the board moved this far from it (in squares)
MOVING_SQUARES = 0.3        # per-frame motion above this = camera moving fast; caller drops the frame
MAX_SCALE_CHANGE = 1.6      # a board that suddenly grows/shrinks by more than this is a bad fit
MAX_OUTSIDE = 0.15          # corners may leave the frame by this fraction of its size, no more


@dataclass
class RetrackResult:
    corners: np.ndarray     # 4x2 pixels, same corner order as given to BoardRetracker
    ok: bool                # the board was found this frame
    step: float             # largest corner motion since the previous frame, in squares (0 if not ok)
    reason: str             # "" | FRAME_SIZE_CHANGED | NO_FEATURES | TOO_FEW_MATCHES | BAD_FIT | OUT_OF_FRAME
    inliers: int = 0


def _square_px(c: np.ndarray) -> float:
    return float(np.mean([np.linalg.norm(c[(i + 1) % 4] - c[i]) for i in range(4)]) / 8)


def _convex(c: np.ndarray) -> bool:
    e = np.roll(c, -1, axis=0) - c
    n = np.roll(e, -1, axis=0)
    cross = e[:, 0] * n[:, 1] - e[:, 1] * n[:, 0]
    return bool(np.all(cross > 0) or np.all(cross < 0))


class BoardRetracker:
    """Follows the board's four corners through a camera stream. One instance per calibration."""

    def __init__(self, img: np.ndarray, corners: np.ndarray):
        h, w = img.shape[:2]
        self.shape = (h, w)
        self.scale = min(1.0, MAX_SIDE / max(h, w))
        self.corners = np.asarray(corners, np.float32).reshape(4, 2).copy()
        self.failures = 0                    # consecutive frames without a fix
        self._set_key(self._gray(img), self.corners)

    # ---- internals ----------------------------------------------------------------------------
    def _gray(self, img: np.ndarray) -> np.ndarray:
        g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
        if self.scale < 1.0:
            h, w = self.shape
            size = (int(round(w * self.scale)), int(round(h * self.scale)))
            g = cv2.resize(g, size, interpolation=cv2.INTER_AREA)
        return g

    def _set_key(self, gray: np.ndarray, corners: np.ndarray) -> None:
        c = corners * self.scale
        grown = (c - c.mean(axis=0)) * 1.08 + c.mean(axis=0)        # include the board's own frame
        mask = np.zeros(gray.shape, np.uint8)
        cv2.fillConvexPoly(mask, grown.astype(np.int32), 255)
        min_dist = max(3.0, _square_px(c) / 4)
        pts = cv2.goodFeaturesToTrack(gray, MAX_FEATURES, 0.01, min_dist, mask=mask, blockSize=5)
        self.key_gray = gray
        self.key_pts = pts if pts is not None else np.zeros((0, 1, 2), np.float32)
        self.key_corners = corners.copy()

    def _fail(self, reason: str) -> RetrackResult:
        self.failures += 1
        return RetrackResult(self.corners.copy(), False, 0.0, reason)

    # ---- public -------------------------------------------------------------------------------
    def update(self, img: np.ndarray) -> RetrackResult:
        if img.shape[:2] != self.shape:
            return self._fail("FRAME_SIZE_CHANGED")       # phone rotated or stream changed: recalibrate
        gray = self._gray(img)
        k0 = self.key_pts
        if len(k0) < MIN_INLIERS:
            return self._fail("NO_FEATURES")
        lk = dict(winSize=(21, 21), maxLevel=3,
                  criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 30, 0.01))
        p1, st1, _ = cv2.calcOpticalFlowPyrLK(self.key_gray, gray, k0, None, **lk)
        if p1 is None:
            return self._fail("TOO_FEW_MATCHES")
        back, st2, _ = cv2.calcOpticalFlowPyrLK(gray, self.key_gray, p1, None, **lk)
        fb = np.linalg.norm((back - k0).reshape(-1, 2), axis=1)
        good = (st1.ravel() == 1) & (st2.ravel() == 1) & (fb < FB_MAX_ERR)
        if int(good.sum()) < MIN_INLIERS:
            return self._fail("TOO_FEW_MATCHES")
        M, inl = cv2.findHomography(k0[good], p1[good], cv2.RANSAC, RANSAC_PX)
        n_in = int(inl.sum()) if inl is not None else 0
        if M is None or n_in < MIN_INLIERS or n_in < MIN_INLIER_RATIO * len(k0):
            return self._fail("TOO_FEW_MATCHES")

        key_c = (self.key_corners * self.scale).reshape(-1, 1, 2).astype(np.float32)
        new = cv2.perspectiveTransform(key_c, M).reshape(4, 2) / self.scale
        ratio = _square_px(new) / max(_square_px(self.key_corners), 1e-6)
        if not _convex(new) or not (1 / MAX_SCALE_CHANGE < ratio < MAX_SCALE_CHANGE):
            return self._fail("BAD_FIT")
        h, w = self.shape
        if (new[:, 0].min() < -MAX_OUTSIDE * w or new[:, 0].max() > (1 + MAX_OUTSIDE) * w
                or new[:, 1].min() < -MAX_OUTSIDE * h or new[:, 1].max() > (1 + MAX_OUTSIDE) * h):
            return self._fail("OUT_OF_FRAME")

        sq = _square_px(new)
        step = float(np.linalg.norm(new - self.corners, axis=1).max() / sq)
        self.corners = new.astype(np.float32)
        self.failures = 0
        if float(np.linalg.norm(new - self.key_corners, axis=1).max() / sq) > REKEY_SQUARES:
            self._set_key(gray, self.corners)
        return RetrackResult(self.corners.copy(), True, step, "", n_in)
