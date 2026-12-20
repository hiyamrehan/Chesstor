"""Cut labelled square crops for the piece model from dev recordings (Phase 3: P3-T2/P3-T3 input).

    python scripts/make_piece_crops.py data --out data/crops [--fps 2] [--empty-keep 0.25]

For every recording in the **dev** split (held-out and final recordings are refused: freeze protocol,
docs/EVALUATION.md) that has calibration corners, frames are sampled while the board is still (not from
``--before`` s before a move is placed until ``--settle`` s after it), the board is followed with the same
re-tracker as the live app, and each visible square is cut with ``vision.pieces.square_crops``. The label
comes from replaying the ground-truth move list, so no square is hand-labelled.

Output, one folder per recording so training can split by board and session without leakage:

    <out>/<rec_id>/<class>/<time_ms>_<square>.png
    <out>/index.csv   rec_id, board, material, lighting, class, path

Crops are image data of the board taken from consented recordings: they stay under ``data/`` (git-ignored,
docs/DATA_PROTOCOL.md) and are never committed or uploaded. Squares the occlusion mask flags (a hand) are
skipped, so crops of hands are not kept on purpose; check a sample by eye before training.
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

import cv2
import numpy as np

from chesstor.replay import ReplaySettings, find_recordings, iter_frames, load_recording
from chesstor.vision.change import lean_directions
from chesstor.vision.frame import occlusion_mask, quality_score
from chesstor.vision.geometry import homography, rectify
from chesstor.vision.pieces import CLASSES, labels_13, square_crops
from chesstor.vision.retrack import MOVING_SQUARES, BoardRetracker

SQUARE_NAMES = [f"{'abcdefgh'[s % 8]}{s // 8 + 1}" for s in range(64)]


def truth_at(rec, t: float):
    b = rec.start.copy()
    for mv, tp in zip(rec.moves, rec.t_place or [], strict=False):
        if tp <= t:
            b.push(mv)
    return b


def still(rec, t: float, before: float, settle: float) -> bool:
    """False while a hand is likely over the board (``before`` s before a placement to ``settle`` after)."""
    return not any(tp - before <= t <= tp + settle for tp in (rec.t_place or []))


def cut_recording(rec, out: Path, args, rng: np.random.Generator) -> list[list[str]]:
    rows: list[list[str]] = []
    tracker: BoardRetracker | None = None
    H = None
    meta = rec.meta
    board_name = str((meta.get("board") or {}).get("name", ""))
    material = str((meta.get("board") or {}).get("material", ""))
    lighting = str(meta.get("lighting", ""))
    for t, img in iter_frames(rec, ReplaySettings(fps=args.fps)):
        h, w = img.shape[:2]
        if tracker is None:
            if t + 1e-9 < rec.calib_time:
                continue
            corners = np.asarray(rec.corners, np.float32) * np.array([w, h], np.float32)   # a8, h8, h1, a1
            tracker = BoardRetracker(img, corners)
            H = homography(corners, reorder=False)
        else:
            r = tracker.update(img)
            if not r.ok or r.step > MOVING_SQUARES:
                continue
            H = homography(r.corners, reorder=False)
        if not still(rec, t, args.before, args.settle):
            continue
        canon = rectify(img, H)
        if quality_score(canon) < args.min_quality:
            continue
        vis = occlusion_mask(canon)
        crops = square_crops(canon, lean_directions(H, img.shape))
        labels = labels_13(truth_at(rec, t))
        for sq in np.flatnonzero(vis):
            cls = CLASSES[labels[sq]]
            if cls == "empty" and rng.random() > args.empty_keep:
                continue
            folder = out / rec.rec_id / cls
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / f"{int(round(t * 1000)):08d}_{SQUARE_NAMES[sq]}.png"
            cv2.imwrite(str(path), crops[sq])
            rows.append([rec.rec_id, board_name, material, lighting, cls, str(path.relative_to(out))])
    return rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("root", help="data folder holding D1..D4 recordings")
    ap.add_argument("--out", required=True)
    ap.add_argument("--dataset", default=None, help="only this dataset (D1..D4)")
    ap.add_argument("--fps", type=float, default=2.0, help="frames sampled per second of video")
    ap.add_argument("--before", type=float, default=1.5, help="s before a placement treated as hand-on-board")
    ap.add_argument("--settle", type=float, default=0.8, help="s after a placement treated as hand-on-board")
    ap.add_argument("--empty-keep", type=float, default=0.25, help="fraction of empty-square crops kept")
    ap.add_argument("--min-quality", type=float, default=0.5)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args(argv)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(args.seed)
    rows: list[list[str]] = []
    sealed = [p for p in find_recordings(args.root, dataset=args.dataset)
              if p not in find_recordings(args.root, dataset=args.dataset, split="dev")]
    if sealed:
        print(f"skipped {len(sealed)} held-out/final recording(s): never used for training", file=sys.stderr)
    for rec_dir in find_recordings(args.root, dataset=args.dataset, split="dev"):
        rec = load_recording(rec_dir)
        if not rec.corners:
            print(f"{rec.rec_id}: no calibration corners, skipped", file=sys.stderr)
            continue
        if not rec.t_place:
            print(f"{rec.rec_id}: no move times, skipped (labels need them)", file=sys.stderr)
            continue
        got = cut_recording(rec, out, args, rng)
        print(f"{rec.rec_id}: {len(got)} crops")
        rows += got
    with open(out / "index.csv", "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f)
        wr.writerow(["rec_id", "board", "material", "lighting", "class", "path"])
        wr.writerows(rows)
    counts = {c: sum(1 for r in rows if r[4] == c) for c in CLASSES}
    print("per class:", ", ".join(f"{c}={n}" for c, n in counts.items()))
    return 0 if rows else 1


if __name__ == "__main__":
    raise SystemExit(main())
