"""Opt-in session trace (CHESSTOR_TRACE_DIR) and its report: synthetic frames only."""
import importlib.util
import json
from pathlib import Path

import chess
import numpy as np

from chesstor.api.sessions import LiveSession
from chesstor.trace import ENV, load_trace
from chesstor.tracker import Tracker
from chesstor.vision.synth import random_view, render_board

ROOT = Path(__file__).resolve().parents[1]


def _play_e4(tmp_path, monkeypatch) -> Path:
    monkeypatch.setenv(ENV, str(tmp_path))
    view, corners = random_view(render_board(chess.Board(), seed=1), seed=3)
    h, w = view.shape[:2]
    s = LiveSession("white")
    s.calibrate(view, (corners / [w, h]).tolist())
    b = chess.Board()
    b.push_san("e4")
    after, _ = random_view(render_board(b, seed=2), seed=3)
    t = 0.0
    for img in [view] * 8 + [after] * 14:
        snap = s.process_frame(img, t, timing={"bytes": 70000, "capture_ms": 30.0, "decode_ms": 5.0})
        t += 1 / 7
    assert snap["moves"] == ["e4"]
    return tmp_path / f"{s.id}.jsonl"


def test_trace_is_off_without_the_env_var(monkeypatch):
    monkeypatch.delenv(ENV, raising=False)
    view, corners = random_view(render_board(chess.Board(), seed=1), seed=3)
    h, w = view.shape[:2]
    s = LiveSession("white")
    s.calibrate(view, (corners / [w, h]).tolist())
    assert s.trace is None


def test_trace_holds_derived_data_only_and_replays_to_the_same_moves(tmp_path, monkeypatch):
    path = _play_e4(tmp_path, monkeypatch)
    records, obs = load_trace(path)
    assert records[0]["kind"] == "calibrate" and len(records[0]["corners"]) == 4
    assert len(obs) == 22
    first = json.loads(path.read_text(encoding="utf-8").splitlines()[1])
    assert set(first) >= {"t", "probs", "visible", "quality", "raw_quality", "state", "tracking", "events"}
    assert np.asarray(first["probs"]).shape == (64, 3)                 # no pixels anywhere in the record
    assert records[-1]["moves"] == ["e4"]
    tr = Tracker()
    tr.start()
    for _, f in obs:
        tr.update(f)
    assert [m.uci() for m in tr.board.move_stack] == ["e2e4"]


def test_trace_report_explains_the_commit(tmp_path, monkeypatch, capsys):
    path = _play_e4(tmp_path, monkeypatch)
    spec = importlib.util.spec_from_file_location("trace_report", ROOT / "scripts" / "trace_report.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.main([str(path), "--moves", "e4"]) == 0
    out = capsys.readouterr().out
    assert "live moves: e4" in out
    assert "decision=commit" in out and "#1 e4" in out
    assert "e2 should be E" in out
    assert "phone capture 30.0 ms" in out and "upload 68 KB" in out
