// @vitest-environment jsdom
// Tap-a-piece names and the illegal-move banner.
import { act, cleanup, fireEvent, render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { BoardGeometry, Snapshot } from "../api";
import { buildOverlay, pieceAt, suggestionsAllowed } from "./model";
import Overlay, { PIECE_TAG_MS } from "./Overlay";
import { demoCorners } from "./projection";

const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
const PIECES: Record<string, string> = { g1: "White king's knight", e2: "White e-pawn", e8: "Black king" };

function snap(over: Partial<Snapshot> = {}): Snapshot {
  return {
    id: "s1", simulated: true, color: "white", state: "TRACKING", status: "Board locked · Tracking",
    uncertain: false, needs_manual: false, calibrated: true, board: null, fen: START, turn: "white", ply: 0, moves: [],
    last_move: null, quality: 0.9, visible_fraction: 0.95,
    stats: { frames: 0, dropped: 0, commits: 0, uncertain_entries: 0, manual_requests: 0 },
    analysis: { status: "ready", fen: START, lines: [{ uci: "e2e4", san: "e4", cp: 30, mate: null, pv: ["e2e4"], loss_cp: 0, tone: "best" }] },
    demo: null, pieces: PIECES,
    ...over,
  };
}

describe("pieceAt", () => {
  it("names the piece on a square, or says the square is empty", () => {
    expect(pieceAt(snap(), "g1")).toEqual({ square: "g1", name: "White king's knight" });
    expect(pieceAt(snap(), "e4")).toEqual({ square: "e4", name: "Empty square" });
  });
  it("says nothing without names, for a non-square, or while the board is lost or being repaired", () => {
    expect(pieceAt(snap({ pieces: undefined }), "g1")).toBeNull();
    expect(pieceAt(snap(), "z9")).toBeNull();
    expect(pieceAt(snap(), null)).toBeNull();
    expect(pieceAt(null, "g1")).toBeNull();
    for (const state of ["LOST_BOARD", "MANUAL_CORRECTION", "ENDED", "IDLE"]) expect(pieceAt(snap({ state }), "g1")).toBeNull();
    for (const state of ["TRACKING", "TRANSITION", "CONFIRMING", "UNCERTAIN"]) expect(pieceAt(snap({ state }), "g1")).not.toBeNull();
  });
});

describe("illegal move", () => {
  it("closes the suggestion gate and shows a put-it-back banner", () => {
    expect(suggestionsAllowed(snap())).toBe(true);
    const m = buildOverlay(snap({ illegal_move: true }));
    expect(m.suggestionsAllowed).toBe(false);
    expect(m.arrows).toEqual([]);
    expect(m.evalChip).toBeNull();
    expect(m.status?.text).toBe("Illegal move");
    expect(m.banner).toEqual({ text: "That move isn't legal", action: "put-back" });
  });
  it("keeps the restore-board action when the tracker already asked for help", () => {
    const m = buildOverlay(snap({ state: "MANUAL_CORRECTION", illegal_move: true }));
    expect(m.banner).toEqual({ text: "That move isn't legal", action: "restore-board" });
    expect(m.status?.tone).toBe("error");
  });
  it("is not claimed when the board is lost", () => {
    const m = buildOverlay(snap({ state: "LOST_BOARD", illegal_move: true }));
    expect(m.banner?.text).toBe("Board lost");
  });
});

const geometry: BoardGeometry = {
  corners: demoCorners("white"),
  order: ["a8", "h8", "h1", "a1"],
  orientation: { rotation: 0, white_side: "bottom" },
  frame: { width: 1, height: 1 },
};

describe("<Overlay> tap a piece", () => {
  beforeEach(() => {
    Element.prototype.getBoundingClientRect = () =>
      ({ width: 400, height: 400, x: 0, y: 0, top: 0, left: 0, right: 400, bottom: 400, toJSON: () => ({}) }) as DOMRect;
  });
  afterEach(() => {
    cleanup();
    vi.useRealTimers();
  });
  // 400px board, 50px squares, white at the bottom: g1 is column 7, bottom row
  const G1 = { clientX: 6 * 50 + 25, clientY: 7 * 50 + 25 };
  const E4 = { clientX: 4 * 50 + 25, clientY: 4 * 50 + 25 };

  it("shows the tapped piece's name, and hides it on a second tap", () => {
    const { container, getByTestId, queryByTestId } = render(<Overlay snapshot={snap()} board={geometry} media={{ w: 1, h: 1 }} />);
    fireEvent.click(getByTestId("overlay-tap"), G1);
    expect(getByTestId("piece-tag").textContent).toBe("White king's knightg1");
    expect(container.querySelector('[data-testid="piece-selected"]')).not.toBeNull();
    fireEvent.click(getByTestId("overlay-tap"), G1);
    expect(queryByTestId("piece-tag")).toBeNull();
  });
  it("says when a square is empty", () => {
    const { getByTestId } = render(<Overlay snapshot={snap()} board={geometry} media={{ w: 1, h: 1 }} />);
    fireEvent.click(getByTestId("overlay-tap"), E4);
    expect(getByTestId("piece-tag").textContent).toBe("Empty squaree4");
  });
  it("hides the name by itself after a few seconds", () => {
    vi.useFakeTimers();
    const { getByTestId, queryByTestId } = render(<Overlay snapshot={snap()} board={geometry} media={{ w: 1, h: 1 }} />);
    fireEvent.click(getByTestId("overlay-tap"), G1);
    expect(queryByTestId("piece-tag")).not.toBeNull();
    act(() => vi.advanceTimersByTime(PIECE_TAG_MS + 10));
    expect(queryByTestId("piece-tag")).toBeNull();
  });
  it("offers no tap target when names are not available", () => {
    const { queryByTestId } = render(<Overlay snapshot={snap({ state: "LOST_BOARD" })} board={geometry} media={{ w: 1, h: 1 }} />);
    expect(queryByTestId("overlay-tap")).toBeNull();
  });
});
