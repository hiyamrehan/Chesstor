"""scripts/make_piece_crops.py on a synthetic recording (labels come from the replayed move list)."""
import csv
import importlib.util
from pathlib import Path

import cv2

from chesstor.vision.pieces import CROP_H, CROP_W

from .test_replay import build_recording

ROOT = Path(__file__).resolve().parents[1]


def _script():
    path = ROOT / "scripts" / "make_piece_crops.py"
    spec = importlib.util.spec_from_file_location("make_piece_crops", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_crops_are_labelled_from_the_move_list_and_split_by_recording(tmp_path):
    build_recording(tmp_path / "data" / "REC-T1-20261221-01")
    build_recording(tmp_path / "data" / "REC-T1-20261221-02", split="heldout")
    out = tmp_path / "crops"
    rc = _script().main([str(tmp_path / "data"), "--out", str(out), "--fps", "2", "--before", "0.3",
                         "--settle", "0.3", "--empty-keep", "1.0"])
    assert rc == 0
    rows = list(csv.DictReader(open(out / "index.csv", encoding="utf-8")))
    assert rows and {r["rec_id"] for r in rows} == {"REC-T1-20261221-01"}    # held-out never cut
    assert {r["board"] for r in rows} == {"T1"}
    classes = {r["class"] for r in rows}
    assert {"empty", "wP", "bP", "wK", "bQ", "wN"} <= classes                  # Nf3 was played
    e4_after = [r for r in rows if r["path"].endswith("_e4.png")]
    assert e4_after and all(r["class"] in ("empty", "wP") for r in e4_after)
    assert any(r["class"] == "wP" for r in e4_after)
    img = cv2.imread(str(out / rows[0]["path"]))
    assert img.shape == (CROP_H, CROP_W, 3)
