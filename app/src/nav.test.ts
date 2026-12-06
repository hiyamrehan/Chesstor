import { describe, expect, it } from "vitest";
import { backTarget } from "./nav";

describe("phone back button", () => {
  it("leaves the app only from the root screens", () => {
    expect(backTarget("home")).toBeNull();
    expect(backTarget("login")).toBeNull();
  });
  it("steps back through the live-tracking flow", () => {
    expect(backTarget("live")).toBe("home");
    expect(backTarget("setup")).toBe("color");
    expect(backTarget("color")).toBe("home");
  });
  it("returns to home from tabs and analysis screens, and to login from sign-up", () => {
    for (const s of ["analytics", "profile", "pgn", "video", "loading", "result"] as const) {
      expect(backTarget(s)).toBe("home");
    }
    expect(backTarget("signup")).toBe("login");
  });
  it("ignores the back button on the splash", () => {
    expect(backTarget("splash")).toBe("ignore");
  });
});
