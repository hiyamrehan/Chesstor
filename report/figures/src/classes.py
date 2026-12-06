"""Writes classes.dot: the UML class diagram of the FYP-1 code (Chapter 5). Names and fields are taken from
src/chesstor/ (only the members that matter for the design; private helpers are left out).

    python classes.py classes.dot      (build.ps1 does this)
"""
from html import escape

CLASSES = {
    "LiveSession": ("api/sessions.py", ["id, color, simulated", "tracker: Tracker", "model: OccupancyModel",
                                        "H: homography", "retrack: BoardRetracker", "trace: TraceWriter",
                                        "san: list[str]", "analysis: dict"],
                    ["calibrate(img, corners)", "process_frame(img, t)", "manual(fen)", "pgn(): str",
                     "snapshot(): dict"]),
    "Tracker": ("tracker.py", ["cfg: TrackerConfig", "state: State", "board: chess.Board (trusted)",
                               "buffer: deque[ObservationFrame]", "stats, events"],
                ["start(board)", "update(frame): Commit | None", "manual_set(board)",
                 "board_lost()", "board_recovered()", "end()"]),
    "TrackerConfig": ("config.py", ["q_min = 0.5", "min_stable_frames = 8", "change_threshold = 2",
                                    "medium_confidence = 0.70", "margin = 2.5", "transition_timeout = 6 s",
                                    "uncertain_timeout = 8 s", "use_temporal, use_legal, use_mask"], []),
    "State": ("tracker.py", ["IDLE, CALIBRATING, INITIALIZING,", "TRACKING, TRANSITION, CONFIRMING,",
                             "UNCERTAIN, LOST_BOARD,", "MANUAL_CORRECTION, ENDED"], []),
    "ObservationFrame": ("observation.py", ["timestamp: float", "probs: 64 x 3 (empty, white, black)",
                                            "visible: 64 x bool", "quality: float"],
                         ["visible_fraction(): float"]),
    "Hypothesis": ("candidates.py", ["moves: 0-2 plies", "labels: 64 predicted"], ["is_null(): bool"]),
    "Scored": ("candidates.py", ["hyp: Hypothesis", "score: float", "unexplained: int"], []),
    "Commit": ("tracker.py", ["t, moves, san", "fen: str", "score, margin"], []),
    "Event": ("tracker.py", ["t: float", "kind: str", "detail: str"], []),
    "OccupancyModel": ("vision/occupancy.py", ["occ_thr, occ_scale", "col_thr, col_scale"],
                       ["calibrate(start_image)", "predict(canon): 64 x 3", "start_position_matches(canon)"]),
    "BoardRetracker": ("vision/retrack.py", ["failures: int"], ["update(img): RetrackResult"]),
    "RetrackResult": ("vision/retrack.py", ["corners, ok, step", "reason, inliers"], []),
    "EngineService": ("api/engine_service.py", ["time_ms"], ["lines(board): list", "submit(board, callback)",
                                                             "close()"]),
    "StockfishAnalyzer": ("engine.py", [], ["analyse(board): EngineResult", "close()"]),
    "EngineResult": ("engine.py", ["fen, best_move", "score_cp, mate_in", "pv, latency_ms"], []),
    "TraceWriter": ("trace.py", ["path"],
                    ["from_env(session_id)", "frame(frame, quality, extra)", "close()"]),
    "GameStore": ("store.py", ["SQLite file"],
                  ["set_consent(granted)", "save_game(...)", "save_review(...)",
                   "list_games(), get_game(id)", "delete_game(id), delete_all()"]),
}
STEREO = {"State": "«enumeration»", "TrackerConfig": "«dataclass»"}

# (from, to, kind, label at the "to" end)
LINKS = [
    ("LiveSession", "Tracker", "composition", "1"),
    ("LiveSession", "OccupancyModel", "aggregation", "0..1"),
    ("LiveSession", "BoardRetracker", "aggregation", "0..1"),
    ("LiveSession", "TraceWriter", "aggregation", "0..1"),
    ("LiveSession", "EngineService", "use", ""),
    ("Tracker", "TrackerConfig", "aggregation", "1"),
    ("Tracker", "State", "use", ""),
    ("Tracker", "ObservationFrame", "aggregation", "buffer 0..*"),
    ("Tracker", "Commit", "create", ""),
    ("Tracker", "Event", "composition", "0..*"),
    ("Tracker", "Scored", "use", "ranks"),
    ("Scored", "Hypothesis", "assoc", "1"),
    ("OccupancyModel", "ObservationFrame", "create", "probs"),
    ("BoardRetracker", "RetrackResult", "create", ""),
    ("EngineService", "StockfishAnalyzer", "aggregation", "0..1"),
    ("StockfishAnalyzer", "EngineResult", "create", ""),
]
STYLE = {
    "composition": 'dir=back, arrowtail=diamond',
    "aggregation": 'dir=back, arrowtail=odiamond',
    "assoc": 'arrowhead=vee',
    "use": 'style=dashed, arrowhead=vee',
    "create": 'style=dashed, arrowhead=vee, label=" «create»"',
}


def box(name: str) -> str:
    src, attrs, ops = CLASSES[name]
    head = (f'<TR><TD BGCOLOR="#e8e8e8"><FONT POINT-SIZE="8">{escape(STEREO.get(name, ""))}</FONT>'
            if name in STEREO else '<TR><TD BGCOLOR="#e8e8e8">')
    if name in STEREO:
        head += "<BR/>"
    head += f'<B>{name}</B><BR/><FONT POINT-SIZE="8">{escape(src)}</FONT></TD></TR>'
    a = "<BR ALIGN=\"LEFT\"/>".join(escape(x) for x in attrs) + ('<BR ALIGN="LEFT"/>' if attrs else " ")
    rows = head + f'<TR><TD ALIGN="LEFT" BALIGN="LEFT">{a}</TD></TR>'
    if ops or name not in STEREO:
        o = "<BR ALIGN=\"LEFT\"/>".join(escape(x) for x in ops) + ('<BR ALIGN="LEFT"/>' if ops else " ")
        rows += f'<TR><TD ALIGN="LEFT" BALIGN="LEFT">{o}</TD></TR>'
    return (f'  {name} [label=<<TABLE BORDER="0" CELLBORDER="1" CELLSPACING="0" CELLPADDING="3">'
            f"{rows}</TABLE>>];")


def main() -> None:
    print("// Generated by classes.py; do not edit by hand.")
    print("digraph classes {")
    print('  graph [rankdir=LR, fontname="serif", nodesep=0.15, ranksep=0.45];')
    print('  node [shape=plaintext, fontname="serif", fontsize=10];')
    print('  edge [fontname="serif", fontsize=8, arrowsize=0.7];')
    for n in CLASSES:
        print(box(n))
    for a, b, kind, lab in LINKS:
        extra = f', headlabel="{lab}", labeldistance=1.6' if lab and kind != "create" else ""
        if kind == "create" and lab:
            extra = f', headlabel="{lab}", labeldistance=1.6'
        print(f"  {a} -> {b} [{STYLE[kind]}{extra}];")
    print('  note [shape=note, fontsize=9, '
          'label="GameStore: built and tested;\\nnot yet connected to the API"];')
    print("  note -> GameStore [style=dotted, arrowhead=none];")
    print("}")


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:                      # write UTF-8 directly (PowerShell redirection breaks « »)
        with open(sys.argv[1], "w", encoding="utf-8", newline="\n") as fh:
            sys.stdout = fh
            main()
    else:
        main()
