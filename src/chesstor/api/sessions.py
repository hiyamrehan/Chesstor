"""Live session: glue between camera frames (or a simulated feed), the tracker and the engine."""
from __future__ import annotations

import os
import threading
import time
import uuid

import chess
import chess.pgn
import cv2
import numpy as np

from ..config import TrackerConfig
from ..observation import BLACK, WHITE, ObservationFrame, label_map
from ..piece_names import piece_names
from ..simulate import SimConfig, SimFrame, simulate_game
from ..trace import TraceWriter
from ..tracker import State, Tracker
from ..vision import pieces as piece_model
from ..vision.change import ChangeDetector, lean_directions
from ..vision.detect import PASS_MARK, diagnose, explain_failure, refine_corners
from ..vision.frame import occlusion_mask, quality_score
from ..vision.geometry import BOARD_CORNER_ORDER, homography, order_corners, rectify, white_side
from ..vision.occupancy import OccupancyModel
from ..vision.retrack import MOVING_SQUARES, BoardRetracker
from .engine_service import ENGINE, classify

STATUS = {
    State.IDLE: "Not started",
    State.CALIBRATING: "Align the board",
    State.INITIALIZING: "Reading starting position",
    State.TRACKING: "Board locked · Tracking",
    State.TRANSITION: "Move detected · confirming",
    State.CONFIRMING: "Move detected · confirming",
    State.UNCERTAIN: "Not sure · suggestions paused",
    State.LOST_BOARD: "Board lost · re-align",
    State.MANUAL_CORRECTION: "Needs your help · restore the board",
    State.ENDED: "Session ended",
}

ILLEGAL_STATUS = "Illegal move · put the piece back"

# "change" (default): squares are read as changed / unchanged against the last confirmed position
# (vision/change.py, BUG-024). "classical": the per-frame classifier alone, as before 2026-12-21 (A/B runs).
VISION_ENV = "CHESSTOR_VISION"


def vision_mode() -> str:
    return "classical" if os.environ.get(VISION_ENV, "").strip().lower() == "classical" else "change"


DEMO_SAN = "e4 e5 Nf3 Nc6 Bc4 Bc5 O-O Nf6 d3 O-O Nc3 d6 Bg5 h6 Bh4 g5 Bg3 Nh5"


def _changed_names(cres) -> list[str] | None:
    return None if cres is None else [chess.square_name(q) for q in range(64) if cres.changed[q]]


class CalibrationError(ValueError):
    pass


def demo_moves() -> list[chess.Move]:
    b, out = chess.Board(), []
    for san in DEMO_SAN.split():
        m = b.parse_san(san)
        out.append(m)
        b.push(m)
    return out


class LiveSession:
    def __init__(self, color: str = "white", simulated: bool = False, cfg: TrackerConfig | None = None,
                 sim_seed: int = 7):
        self.id = uuid.uuid4().hex[:12]
        self.color = color if color in ("white", "black") else "white"
        self.simulated = simulated
        self.created = time.time()
        self.lock = threading.RLock()
        self.tracker = Tracker(cfg)
        self.model: OccupancyModel | None = None
        self.H: np.ndarray | None = None
        self.retrack: BoardRetracker | None = None     # follows the board while the camera moves (BUG-007)
        self.change: ChangeDetector | None = None      # square changes vs last confirmed position (BUG-024)
        self.pieces: piece_model.PieceClassifier | None = None   # 13-class model (CHESSTOR_PIECE_MODEL)
        self.trace: TraceWriter | None = None          # opt-in diagnostics (CHESSTOR_TRACE_DIR), no pixels
        self.san: list[str] = []
        self.last_move: dict | None = None
        self.last_quality = 1.0
        self.last_visible = 1.0
        self.board_info: dict | None = None      # geometry the app needs to draw the overlay
        self.analysis: dict = {"status": "idle", "fen": None, "lines": []}
        self._frames: list[SimFrame] = []
        self._i = 0
        self._t0 = time.monotonic()
        if simulated:
            self._frames, _ = simulate_game(chess.Board(), demo_moves(),
                                            SimConfig(seed=sim_seed, persist_prob=0.0, hover_prob=0.4))
            self.tracker.start()
            self._request_analysis()

    # ---- camera path ---------------------------------------------------------------------------
    @staticmethod
    def _best_rotation(img: np.ndarray, ordered: np.ndarray):
        """Try the 4 rotations of the corners; best is (score, H, model, k, corners), or None."""
        best = None
        for k in range(4):
            c = np.roll(ordered, -k, axis=0)
            H = homography(c, reorder=False)
            canon = rectify(img, H)
            try:
                model = OccupancyModel().calibrate(canon)
            except ValueError:
                continue
            score = model.start_position_matches(canon)
            if best is None or score > best[0]:
                best = (score, H, model, k, c)
        return best

    def calibrate(self, img: np.ndarray, corners_norm: list[list[float]]) -> dict:
        """Manual four-corner calibration (spec s.8 POC strategy). Board orientation is detected by trying
        all four rotations and keeping the one in which the standard starting position is recognised."""
        if self.simulated:
            raise CalibrationError("simulated session needs no calibration")
        if len(corners_norm) != 4:
            raise CalibrationError("exactly four corners are required")
        h, w = img.shape[:2]
        pts = np.asarray(corners_norm, dtype=np.float32) * np.array([w, h], dtype=np.float32)
        ordered = order_corners(pts)
        best = self._best_rotation(img, ordered)
        refined = False
        if best is None or best[0] < PASS_MARK:
            # taps are rarely exact: snap them onto the board edge; keep that only if it scores better
            alt = self._best_rotation(img, order_corners(refine_corners(img, ordered)))
            if alt is not None and (best is None or alt[0] > best[0]):
                best, refined = alt, True
        if best is None or best[0] < PASS_MARK:
            raise CalibrationError(explain_failure(diagnose(img, corners_norm)))
        try:
            pieces = piece_model.from_env()
        except (OSError, ValueError, cv2.error) as e:
            raise CalibrationError(f"piece model ({piece_model.MODEL_ENV}) could not be loaded: {e}") from e
        with self.lock:
            self.pieces = pieces
            score, self.H, self.model, k, c = best
            # `c` is the winning rotation of the tapped corners, in canonical order a8, h8, h1, a1
            # (pixel -> normalised again so the app can project squares onto its own video element).
            norm = (c / np.array([w, h], dtype=np.float32)).astype(float)
            self.board_info = {
                "corners": [[round(float(x), 5), round(float(y), 5)] for x, y in norm],
                "order": list(BOARD_CORNER_ORDER),
                "orientation": {"rotation": int(k), "white_side": white_side(norm)},
                "frame": {"width": int(w), "height": int(h)},
                "calibration": {"start_match": int(score), "refined": refined},
                "pieces": None,
                "tracking": {"ok": True, "moving": False, "lost_frames": 0},
            }
            if self.pieces is not None:                # informational: can see a king/queen swap (not a gate)
                p13 = self.pieces.predict(rectify(img, self.H), lean_directions(self.H, img.shape))
                check = piece_model.start_position_check(p13)
                self.board_info["pieces"] = {"model": self.pieces.name, **check}
            self.retrack = BoardRetracker(img, c)
            self.change = (ChangeDetector(rectify(img, self.H), label_map(self.tracker.board))
                           if vision_mode() == "change" else None)
            self.trace = self.trace or TraceWriter.from_env(self.id)
            if self.trace:
                self.trace.write({"kind": "calibrate", "color": self.color, **self.board_info})
            if self.tracker.state == State.IDLE:
                self.tracker.start()
            elif self.tracker.state == State.LOST_BOARD:
                self.tracker.board_recovered()
            self._request_analysis()
        return self.snapshot()

    def process_frame(self, img: np.ndarray, t: float | None = None, timing: dict | None = None) -> dict:
        """One camera frame. ``timing`` (bytes, capture/decode ms) only goes into the opt-in trace."""
        t_start = time.perf_counter()
        with self.lock:
            if self.model is None or self.H is None:
                raise CalibrationError("not calibrated")
            t = (time.monotonic() - self._t0) if t is None else t
            frame_in = [int(img.shape[1]), int(img.shape[0])]
            img, same_view = self._to_calibration_size(img)
            trusted = self._retrack(img) if same_view else False
            canon = rectify(img, self.H)
            # a frame taken while the board could not be located, or while the camera moved fast, is missing
            # evidence (quality 0, so the tracker drops it), never a "change" of the position
            raw_q = quality_score(canon)
            self.last_quality = raw_q if trusted else 0.0
            vis = occlusion_mask(canon)
            self.last_visible = float(vis.mean())
            lean = lean_directions(self.H, img.shape)
            probs = (piece_model.to_observation(self.pieces.predict(canon, lean)) if self.pieces is not None
                     else self.model.predict(canon))
            cres = None
            if self.change is not None:
                mover = WHITE if self.tracker.board.turn == chess.WHITE else BLACK
                probs, cres = self.change.predict(canon, probs, vis, lean,
                                                  label_map(self.tracker.board), mover)
            frame = ObservationFrame(t, probs, vis, self.last_quality)
            n_events = len(self.tracker.events)
            commits = self.tracker.stats.commits
            self._feed(frame)
            upkeep = ""
            if self.change is not None and cres is not None:
                if self.tracker.stats.commits != commits:
                    self.change.mark_state_changed()
                if trusted:
                    upkeep = self.change.maintain(canon, cres, label_map(self.tracker.board), vis,
                                                  self.tracker.state == State.TRACKING)
            if self.trace:
                ev = [[round(e.t, 3), e.kind, e.detail] for e in self.tracker.events[n_events:]]
                self.trace.frame(frame, raw_q, {"state": self.tracker.state.value, "events": ev,
                                                "tracking": (self.board_info or {}).get("tracking"),
                                                "moves": list(self.san), "wall": round(time.time(), 3),
                                                "server_ms": round((time.perf_counter() - t_start) * 1000, 1),
                                                "changed": _changed_names(cres),
                                                "reference": upkeep, "frame_in": frame_in,
                                                **(timing or {})})
            return self.snapshot()

    def _to_calibration_size(self, img: np.ndarray) -> tuple[np.ndarray, bool]:
        """Scale a live frame to the calibration frame's size (the phone sends smaller live frames, BUG-024).

        The homography and the re-tracker's keyframe are in calibration pixels, so every frame must be too. A
        frame with a different aspect ratio (phone rotated after calibration) cannot be mapped: (img, False),
        and the caller drops it as missing evidence.
        """
        cal = (self.board_info or {}).get("frame")
        h, w = img.shape[:2]
        if not cal or (h, w) == (cal["height"], cal["width"]):
            return img, True
        if abs(w / h - cal["width"] / cal["height"]) > 0.02 * cal["width"] / cal["height"]:
            return img, False
        return cv2.resize(img, (cal["width"], cal["height"]), interpolation=cv2.INTER_LINEAR), True

    def _retrack(self, img: np.ndarray) -> bool:
        """Move the locked corners with the board (hand-held phone). True if this frame can be trusted."""
        if self.retrack is None or self.board_info is None:
            return True
        r = self.retrack.update(img)
        moving = r.ok and r.step > MOVING_SQUARES
        if r.ok:
            h, w = img.shape[:2]
            self.H = homography(r.corners, reorder=False)       # canonical order a8, h8, h1, a1
            norm = (r.corners / np.array([w, h], dtype=np.float32)).astype(float)
            self.board_info["corners"] = [[round(float(x), 5), round(float(y), 5)] for x, y in norm]
            self.board_info["orientation"]["white_side"] = white_side(norm)
        self.board_info["tracking"] = {"ok": r.ok, "moving": moving, "lost_frames": self.retrack.failures}
        return r.ok and not moving

    # ---- simulated path ------------------------------------------------------------------------
    def tick(self, n: int = 5) -> dict:
        with self.lock:
            for _ in range(n):
                if self._i >= len(self._frames):
                    break
                sf = self._frames[self._i]
                self._i += 1
                self.last_quality, self.last_visible = sf.frame.quality, sf.frame.visible_fraction
                self._feed(sf.frame)
            return self.snapshot()

    # ---- shared --------------------------------------------------------------------------------
    def _feed(self, frame: ObservationFrame) -> None:
        board_before = self.tracker.board.copy()
        commit = self.tracker.update(frame)
        if commit is None:
            return
        b = board_before
        for m, s in zip(commit.moves, commit.san, strict=True):
            self.san.append(s)
            self.last_move = {"san": s, "uci": m.uci(), "from": chess.square_name(m.from_square),
                              "to": chess.square_name(m.to_square), "color": "white" if b.turn else "black"}
            b.push(m)
        self._request_analysis()

    def _request_analysis(self) -> None:
        board = self.tracker.board
        self.analysis = {"status": "pending", "fen": board.fen(), "lines": []}

        def done(fen: str, lines: list[dict] | None) -> None:
            with self.lock:
                if self.analysis.get("fen") != fen:        # state moved on: discard stale result
                    return
                if lines is None:
                    self.analysis = {"status": "unavailable", "fen": fen, "lines": [],
                                     "reason": ENGINE.error or "engine unavailable"}
                else:
                    self.analysis = {"status": "ready", "fen": fen, "lines": classify(lines)}

        ENGINE.submit(board, done)

    def manual(self, fen: str | None = None) -> dict:
        with self.lock:
            board = chess.Board(fen) if fen else self.tracker.board.copy()
            if not board.is_valid():
                raise ValueError("invalid position")
            if self.tracker.state in (State.TRACKING, State.UNCERTAIN, State.TRANSITION,
                                      State.MANUAL_CORRECTION):
                self.tracker.manual_set(board)
                if self.change is not None:
                    self.change.mark_state_changed()
            self._request_analysis()
            return self.snapshot()

    def pgn(self) -> str:
        game = chess.pgn.Game()
        game.headers["Event"] = "Chesstor live session"
        game.headers["Site"] = "Chesstor"
        node = game
        b = chess.Board()
        # rebuild from SAN history so the PGN is always legal and consistent with the trusted state
        for s in self.san:
            try:
                m = b.parse_san(s)
            except ValueError:
                break
            node = node.add_variation(m)
            b.push(m)
        return str(game)

    def snapshot(self) -> dict:
        tr = self.tracker
        board = tr.board
        s = tr.stats
        uncertain = tr.state in (State.UNCERTAIN, State.MANUAL_CORRECTION, State.LOST_BOARD)
        return {
            "id": self.id, "simulated": self.simulated, "color": self.color,
            "state": tr.state.value, "uncertain": uncertain,
            "status": ILLEGAL_STATUS if tr.illegal and tr.state != State.LOST_BOARD else STATUS[tr.state],
            "illegal_move": tr.illegal,
            "needs_manual": tr.state == State.MANUAL_CORRECTION,
            "calibrated": self.simulated or self.model is not None,
            "board": self.board_info,
            "fen": board.fen(), "turn": "white" if board.turn else "black",
            "pieces": piece_names(board),     # square -> "White king's knight", from the confirmed moves
            "ply": len(self.san), "moves": list(self.san), "last_move": self.last_move,
            "quality": round(self.last_quality, 3), "visible_fraction": round(self.last_visible, 3),
            "stats": {"frames": s.frames, "dropped": s.dropped, "commits": s.commits,
                      "uncertain_entries": s.uncertain_entries, "manual_requests": s.manual_requests},
            "analysis": self.analysis if not uncertain else {**self.analysis, "status": "paused"},
            "demo": {"done": self._i >= len(self._frames), "progress": self._i, "total": len(self._frames)}
            if self.simulated else None,
        }
