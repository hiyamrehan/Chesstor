"""Why does a real move not get detected?  (diagnostic only; not used by the app)

Runs the normal Chesstor server, unchanged, with a per-frame trace around the tracker. Use the app as usual
(guest -> Live -> lock the board -> make a move), then stop the server with Ctrl+C.

    python scripts/live_debug.py                  # same defaults as `chesstor serve` (port 8000)
    python scripts/live_debug.py --port 8000 --static app/dist --csv live_trace.csv
    python scripts/live_debug.py --host 0.0.0.0     # needed for a PHONE (127.0.0.1 = this laptop only)

What it prints (one line about every 2 s, plus one line whenever the tracker state changes):
    fps       frames per second that actually reach the tracker (server clock). The tracker needs 8 frames
              inside a 2 s buffer, so roughly 3.5 fps or more; below that a move can never be confirmed.
    cfps      the same rate measured with the browser's frame timestamps (this is what the tracker uses).
    proc_ms   server time to rectify + classify + mask one frame.
    seen      squares the classifier sees differently from the trusted board (visible squares only).
    conf>=.70 the subset of those the tracker counts as a confident change (2 start a TRANSITION).
    drop      frames dropped so far because of low quality or too much hidden board.
and, when it changes, which squares differ: "e2:W->. (0.91)" = trusted white piece, classifier says empty,
91% sure.
Frames are NOT saved; only numbers go to the CSV. Nothing is uploaded.
"""
from __future__ import annotations

import argparse
import csv
import math
import time

import chess
import numpy as np

from chesstor.observation import label_map
from chesstor.tracker import Tracker

NAMES = {0: ".", 1: "W", 2: "B"}


def install(csv_path: str, report_every: float = 2.0) -> dict:
    """Wrap Tracker.update with a trace. Returns the shared summary dict (for tests and the exit report)."""
    orig = Tracker.update
    t0 = time.monotonic()
    fh = open(csv_path, "w", newline="", encoding="utf-8")  # noqa: SIM115 (kept open for the whole run)
    w = csv.writer(fh)
    w.writerow(["wall_s", "client_t", "state_before", "state_after", "quality", "visible_frac", "seen",
                "seen_conf", "mean_conf_seen", "dropped_total", "commit", "diff_squares"])
    st = {"frames": 0, "last_report": t0, "last_n": 0, "max_seen_conf": 0, "states": [], "commits": 0,
          "first": None, "fh": fh}

    def update(self: Tracker, fr):
        now = time.monotonic() - t0
        before = self.state.value
        exp = label_map(self.board)
        lab, conf = fr.probs.argmax(1), fr.probs.max(1)
        diff = (lab != exp) & fr.visible
        n_seen = int(diff.sum())
        n_conf = int((diff & (conf >= self.cfg.medium_confidence)).sum())
        mean_c = float(conf[diff].mean()) if n_seen else float("nan")
        commit = orig(self, fr)
        after = self.state.value
        names = " ".join(f"{chess.square_name(s)}:{NAMES[int(exp[s])]}->{NAMES[int(lab[s])]} ({conf[s]:.2f})"
                         for s in np.flatnonzero(diff)[:12])
        mc = "" if math.isnan(mean_c) else f"{mean_c:.3f}"
        w.writerow([f"{now:.3f}", f"{fr.timestamp:.3f}", before, after, f"{fr.quality:.3f}",
                    f"{fr.visible_fraction:.3f}", n_seen, n_conf, mc, self.stats.dropped,
                    ",".join(commit.san) if commit else "", names])
        fh.flush()
        st["frames"] += 1
        st["max_seen_conf"] = max(st["max_seen_conf"], n_conf)
        st["first"] = st["first"] or now
        if commit:
            st["commits"] += 1
        if before != after or commit:
            st["states"].append((round(now, 1), before, after))
            tag = f"  COMMIT {','.join(commit.san)}" if commit else ""
            print(f"[{now:7.1f}s] STATE {before} -> {after}{tag}" + (f"   seen: {names}" if names else ""))
        if now - (st["last_report"] - t0) >= report_every:
            dn = st["frames"] - st["last_n"]
            dt = (time.monotonic() - st["last_report"]) or 1e-9
            dc = (fr.timestamp - st.get("last_ct", fr.timestamp)) or float("nan")
            print(f"[{now:7.1f}s] fps={dn / dt:4.1f} cfps={dn / dc:4.1f} state={after:<12} Q={fr.quality:.2f}"
                  f" vis={fr.visible_fraction:.2f} seen={n_seen:2d} conf>=.70={n_conf:2d}"
                  f" drop={self.stats.dropped} proc_ms={st.get('proc_ms', float('nan')):.0f}")
            st["last_report"], st["last_n"], st["last_ct"] = time.monotonic(), st["frames"], fr.timestamp
        return commit

    Tracker.update = update  # type: ignore[method-assign]

    from chesstor.api.sessions import LiveSession
    orig_pf = LiveSession.process_frame

    def process_frame(self, img, t=None, **kwargs):          # pass through e.g. timing= from the API
        a = time.perf_counter()
        out = orig_pf(self, img, t, **kwargs)
        st["proc_ms"] = (time.perf_counter() - a) * 1000
        return out

    LiveSession.process_frame = process_frame  # type: ignore[method-assign]
    st["t0"] = t0
    return st


def summary(st: dict) -> str:
    dur = time.monotonic() - st["t0"]
    active = dur - (st["first"] or dur)
    fps = st["frames"] / active if active > 0 else float("nan")
    return (f"\n== summary: {st['frames']} frames over {active:.0f} s of tracking (mean {fps:.1f} fps), "
            f"{st['commits']} commits, most confident changed squares in one frame: "
            f"{st['max_seen_conf']} ==\n"
            f"state changes: {st['states'][-12:]}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--static", help="directory of the built web app (app/dist)")
    ap.add_argument("--csv", default="live_trace.csv", help="per-frame numbers (numbers only, no images)")
    args = ap.parse_args()
    st = install(args.csv)
    import uvicorn

    from chesstor.api.app import create_app
    try:
        uvicorn.run(create_app(args.static), host=args.host, port=args.port)
    finally:
        print(summary(st))
        st["fh"].close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
