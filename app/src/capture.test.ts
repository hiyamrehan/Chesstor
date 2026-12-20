import { describe, expect, it } from "vitest";
import { AdaptiveSize, CALIB_LONG_SIDE, FpsMeter, FrameGrabber, LIVE_SIDES, fitSize } from "./capture";

describe("fitSize", () => {
  it("caps the LONG side, so a portrait 720x1280 frame is scaled down (BUG-024)", () => {
    expect(fitSize(720, 1280, 800)).toEqual({ width: 450, height: 800 });
    expect(fitSize(1280, 720, 800)).toEqual({ width: 800, height: 450 });
  });

  it("never upscales and keeps even sizes", () => {
    expect(fitSize(640, 480, 800)).toEqual({ width: 640, height: 480 });
    const odd = fitSize(1281, 721, 641);
    expect(odd.width % 2).toBe(0);
    expect(odd.width).toBeLessThanOrEqual(641);
  });

  it("keeps the calibration frame of a 720p camera at full size, as before", () => {
    expect(fitSize(720, 1280, CALIB_LONG_SIDE)).toEqual({ width: 720, height: 1280 });
  });

  it("refuses a video that has no size yet", () => {
    expect(() => fitSize(0, 0, 800)).toThrow();
  });
});

describe("AdaptiveSize", () => {
  it("starts at the largest live size and steps down while capture is over budget", () => {
    const a = new AdaptiveSize(LIVE_SIDES, 160);
    expect(a.current()).toBe(800);
    a.report(400);
    expect(a.current()).toBe(720);
    a.report(300);
    a.report(250);
    a.report(200);
    a.report(180);
    expect(a.current()).toBe(480);
    a.report(999);
    expect(a.current()).toBe(480); // smallest size is the floor
  });

  it("stays put inside the budget and steps up only after a streak of fast captures", () => {
    const a = new AdaptiveSize(LIVE_SIDES, 160, 5);
    a.report(400); // -> 720
    for (let i = 0; i < 4; i++) a.report(100);
    expect(a.current()).toBe(720); // 100 ms is inside the budget but not < half of it
    for (let i = 0; i < 4; i++) a.report(30);
    expect(a.current()).toBe(720);
    a.report(30);
    expect(a.current()).toBe(800);
  });

  it("smooths single spikes", () => {
    const a = new AdaptiveSize(LIVE_SIDES, 160);
    a.report(60);
    a.report(250); // ema = 0.7*60 + 0.3*250 = 117 < 160
    expect(a.current()).toBe(800);
    expect(a.smoothedMs()).toBeCloseTo(117, 0);
  });
});

describe("FpsMeter", () => {
  it("reports frames per second over the window", () => {
    const m = new FpsMeter(3000);
    expect(m.tick(0)).toBe(0);
    for (let t = 200; t <= 2000; t += 200) m.tick(t);
    expect(m.fps()).toBeCloseTo(5, 5);
    m.tick(10_000); // old frames fall out of the window
    expect(m.fps()).toBe(0);
  });
});

describe("FrameGrabber", () => {
  function fakeDoc() {
    const calls = { created: 0, draws: [] as number[][], quality: [] as number[] };
    const canvas = {
      width: 0,
      height: 0,
      getContext: () => ({ drawImage: (_v: unknown, x: number, y: number, w: number, h: number) => calls.draws.push([x, y, w, h]) }),
      toBlob: (cb: (b: Blob | null) => void, _type: string, q: number) => {
        calls.quality.push(q);
        cb(new Blob(["jpeg"], { type: "image/jpeg" }));
      },
    };
    const doc = {
      createElement: () => {
        calls.created += 1;
        return canvas;
      },
    } as unknown as Document;
    return { doc, calls, canvas };
  }
  const video = { videoWidth: 720, videoHeight: 1280 } as HTMLVideoElement;

  it("reuses one canvas and encodes at the requested size and quality", async () => {
    const { doc, calls, canvas } = fakeDoc();
    const g = new FrameGrabber(doc);
    const a = await g.grab(video, 800, 0.7);
    const b = await g.grab(video, 480, 0.7);
    expect(calls.created).toBe(1);
    expect([a.width, a.height]).toEqual([450, 800]);
    expect([b.width, b.height]).toEqual([270, 480]);
    expect([canvas.width, canvas.height]).toEqual([270, 480]);
    expect(calls.draws).toEqual([
      [0, 0, 450, 800],
      [0, 0, 270, 480],
    ]);
    expect(calls.quality).toEqual([0.7, 0.7]);
    expect(a.blob.type).toBe("image/jpeg");
    expect(a.ms).toBeGreaterThanOrEqual(0);
  });

  it("fails clearly when the encoder returns nothing", async () => {
    const { doc, canvas } = fakeDoc();
    canvas.toBlob = (cb: (b: Blob | null) => void) => cb(null);
    await expect(new FrameGrabber(doc).grab(video, 800, 0.7)).rejects.toThrow("frame capture failed");
  });
});
