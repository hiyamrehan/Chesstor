"""Explain a live-session trace (CHESSTOR_TRACE_DIR): why moves were, or were not, locked in.

    python scripts/trace_report.py traces/<session>.jsonl [--moves "e4 e5 Nf3"]

Prints frame rate and why frames were dropped, the live state timeline, then replays the same observations
through the real Tracker (default config) and, for every confirmation attempt, the top hypotheses with
their score, unexplained squares and the margin needed. With --moves (what was really played), it also
shows how confidently the squares of each true move were read. Diagnostic output, not evaluation metrics.
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

import chess
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from chesstor.candidates import hypothesis_set, rank  # noqa: E402
from chesstor.config import TrackerConfig  # noqa: E402
from chesstor.observation import aggregate, label_map  # noqa: E402
from chesstor.trace import load_trace  # noqa: E402
from chesstor.tracker import Tracker  # noqa: E402

NAMES = "EWB"


def drop_reasons(frames: list[dict], cfg: TrackerConfig) -> Counter:
    c: Counter = Counter()
    for r in frames:
        tr = r.get("tracking") or {}
        vis = float(np.mean(r["visible"]))
        if tr and not tr.get("ok", True):
            c["board not re-found"] += 1
        elif tr.get("moving"):
            c["camera moving fast"] += 1
        elif r["raw_quality"] < cfg.q_min:
            c[f"blur/exposure (Q < {cfg.q_min})"] += 1
        elif vis < 1 - cfg.unusable_ratio:
            c["mostly occluded"] += 1
        else:
            c["used"] += 1
    return c


def timing_report(frames: list[dict]) -> list[str]:
    """Where the time between frames goes: phone capture, upload size, server decode + processing, rest."""
    timed = [r for r in frames if "wall" in r]
    if len(timed) < 2:
        return ["timing: not in this trace (recorded since BUG-024; rebuild the app and restart the server)"]
    gap = float(np.median(np.diff([r["wall"] for r in timed]))) * 1000

    def med(key: str) -> float | None:
        v = [r[key] for r in timed if r.get(key) is not None]
        return float(np.median(v)) if v else None

    cap, dec, srv, kb = med("capture_ms"), med("decode_ms"), med("server_ms"), med("bytes")
    known = sum(x for x in (cap, dec, srv) if x is not None)
    out = [f"timing (median per frame): gap {gap:.0f} ms = phone capture {cap if cap is not None else '?'} ms"
           f" + server decode {dec if dec is not None else '?'} ms + server processing {srv} ms"
           f" + network/other ~{gap - known:.0f} ms;"
           f" upload {kb / 1024 if kb else 0:.0f} KB"]
    if cap is None:
        out.append("  (no capture_ms: the phone runs an app build from before BUG-024; rebuild + cap sync)")
    return out


def timeline(frames: list[dict]) -> list[str]:
    out, prev = [], None
    for r in frames:
        for t, kind, detail in r.get("events", []):
            out.append(f"  {t:8.2f}s  {kind:28s} {detail}")
        if r["state"] != prev and not r.get("events"):
            out.append(f"  {r['t']:8.2f}s  -> {r['state']}")
        prev = r["state"]
    return out


class Explaining(Tracker):
    """The real Tracker; every confirmation attempt also records the ranked hypotheses."""

    def __init__(self, cfg: TrackerConfig):
        super().__init__(cfg)
        self.log: list[str] = []

    def _decide(self, win):
        d = super()._decide(win)
        cfg = self.cfg
        agg = aggregate(win, cfg.use_mask)
        ranked = rank(hypothesis_set(self.board, 1), agg, cfg.unexplained_nats)[:3]
        diff = int(((agg.best != label_map(self.board)) & agg.visible).sum())
        t = win[-1].timestamp
        lines = [f"  {t:8.2f}s  decision={d.kind:7s} board-vs-trusted differs on {diff} visible squares"]
        for i, s in enumerate(ranked):
            name = " ".join(self.board.san(m) for m in s.hyp.moves) if s.hyp.moves else "(no move)"
            lines.append(f"             #{i + 1} {name:10s} score={s.score:8.2f} unexplained={s.unexplained}")
        if len(ranked) > 1:
            need = cfg.margin + cfg.unexplained_penalty * ranked[0].unexplained
            lines.append(f"             margin={ranked[0].score - ranked[1].score:.2f} need>={need:.2f}")
        self.log.extend(lines)
        return d


def square_report(obs, moves: list[str]) -> list[str]:
    """How the from/to squares of each true move were read over the whole session (median confidence)."""
    b = chess.Board()
    out = []
    probs = np.stack([f.probs for _, f in obs])
    for san in moves:
        m = b.parse_san(san)
        b.push(m)
        exp = label_map(b)
        for sq in (m.from_square, m.to_square):
            p = probs[:, sq, :]
            lab = p.argmax(1)
            share = float(np.mean(lab == exp[sq]))
            out.append(f"  {san:6s} {chess.square_name(sq)} should be {NAMES[exp[sq]]}: read as "
                       f"{NAMES[exp[sq]]} in {share:4.0%} of all frames; median max-confidence "
                       f"{float(np.median(p.max(1))):.2f} (bar {TrackerConfig().medium_confidence})")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("trace")
    ap.add_argument("--moves", default="", help='moves really played, SAN, e.g. "e4 e5 Nf3"')
    a = ap.parse_args(argv)
    records, obs = load_trace(a.trace)
    frames = [r for r in records if r.get("kind") == "frame"]
    if not frames:
        print("no frames in trace")
        return 1
    cfg = TrackerConfig()
    span = frames[-1]["t"] - frames[0]["t"]
    print(f"frames: {len(frames)} over {span:.1f}s ({len(frames) / max(span, 1e-6):.1f} fps)")
    print("frame use:", dict(drop_reasons(frames, cfg)))
    for line in timing_report(frames):
        print(line)
    conf = np.stack([np.asarray(r["probs"]).max(1) for r in frames])
    low = np.median((conf < cfg.medium_confidence).sum(1))
    print(f"squares below the {cfg.medium_confidence} confidence bar: median {low:.0f}/64 per frame")
    print("live moves:", " ".join(frames[-1].get("moves", [])) or "(none)")
    print("\nlive timeline:")
    print("\n".join(timeline(frames)))

    tr = Explaining(cfg)
    tr.start()
    for _, f in obs:
        tr.update(f)
    print("\nreplay (default config): moves", tr.board.move_stack and
          " ".join(chess.Board().variation_san(tr.board.move_stack).split()) or "(none)")
    print("confirmation attempts:")
    print("\n".join(tr.log) or "  (none: never stable for 8 frames after a change)")
    if a.moves:
        print("\ntrue-move squares:")
        print("\n".join(square_report(obs, a.moves.split())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
