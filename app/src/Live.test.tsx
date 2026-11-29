// @vitest-environment jsdom
// Live screen controls (UI only, API mocked): the "hide overlays" toggle, the collapsible coaching sheet, and the
// eval chip that is not shown before there is a number. The full-screen camera mapping is tested in lib.test.ts and
// overlay/projection.test.ts (contentRect / createProjection with fit "cover").
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Snapshot } from "./api";

const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
const snap = (over: Partial<Snapshot> = {}): Snapshot => ({
  id: "s1", simulated: true, color: "white", state: "TRACKING", status: "Tracking", uncertain: false, needs_manual: false,
  calibrated: true, board: null, fen: START, turn: "white", ply: 0, moves: [], last_move: null,
  quality: 0.9, visible_fraction: 1,
  stats: { frames: 0, dropped: 0, commits: 0, uncertain_entries: 0, manual_requests: 0 },
  analysis: { status: "pending", fen: START, lines: [] }, demo: { done: true, progress: 0, total: 1 }, ...over,
});

const ready = snap({
  analysis: {
    status: "ready", fen: START,
    lines: [{ uci: "d2d4", san: "d4", cp: 27, mate: null, pv: [], loss_cp: 0, tone: "best" }],
  },
});
let tickResult: Snapshot = ready;

vi.mock("./api", async () => {
  const actual = await vi.importActual<typeof import("./api")>("./api");
  return {
    ...actual,
    api: {
      createSession: vi.fn(async () => snap()),
      tick: vi.fn(async () => tickResult),
      end: vi.fn(async () => ({ pgn: "", moves: [] })),
      manual: vi.fn(async () => snap()),
    },
  };
});

import LiveSession from "./Live";

beforeEach(() => {
  tickResult = ready;
  Element.prototype.getBoundingClientRect = () =>
    ({ width: 400, height: 300, x: 0, y: 0, top: 0, left: 0, right: 400, bottom: 300, toJSON: () => ({}) }) as DOMRect;
});
afterEach(cleanup);

async function mount() {
  render(<LiveSession color="white" simulated onExit={() => undefined} onFinished={() => undefined} />);
  await act(async () => {
    await new Promise((r) => setTimeout(r, 450));
  });
}

describe("Live screen controls", () => {
  it("hides and shows every overlay with the eye button", async () => {
    await mount();
    const root = screen.getByTestId("live-screen");
    expect(root.className).not.toContain("hud-hidden");
    fireEvent.click(screen.getByLabelText("Hide overlays"));
    expect(root.className).toContain("hud-hidden");
    expect(screen.getByLabelText("Show overlays")).toBeTruthy();
    fireEvent.click(screen.getByLabelText("Show overlays"));
    expect(root.className).not.toContain("hud-hidden");
  });

  it("opens the coaching sheet when tracking starts and collapses it from the handle", async () => {
    await mount();
    const root = screen.getByTestId("live-screen");
    expect(root.className).not.toContain("sheet-collapsed"); // simulated feed goes straight to "running"
    fireEvent.click(screen.getByLabelText("Collapse coaching panel"));
    expect(root.className).toContain("sheet-collapsed");
    fireEvent.click(screen.getByLabelText("Expand coaching panel"));
    expect(root.className).not.toContain("sheet-collapsed");
  });

  it("shows the eval chip only once the engine has a number (no bare dash)", async () => {
    tickResult = snap(); // analysis pending, no lines
    await mount();
    expect(document.querySelector(".eval-score")).toBeNull();
    cleanup();
    tickResult = ready;
    await mount();
    // the simulated loop waits ~333 ms before applying a tick, so poll instead of relying on a fixed sleep
    await waitFor(() => expect(document.querySelector(".eval-score")?.textContent).toBe("+0.27"), { timeout: 3000 });
  });
});
