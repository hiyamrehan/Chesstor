// Camera frame capture for the live loop (BUG-024 cause 1: the phone sent < 1 fps).
//
// Measured on 2026-12-01 (docs/P0-T8_findings.md): grab + JPEG encode of a full 720x1280 portrait frame took ~1.2 s
// in the Android WebView, while the server needed ~40 ms and the network ~150 ms. The old grabFrame capped the
// WIDTH at 960, so a portrait frame (720 wide) was never scaled down. Three changes here:
//   1. live frames are capped by their LONG side and picked adaptively (800 .. 480 px) from the measured capture time;
//   2. one canvas is reused (no new canvas + context per frame) and encoded at JPEG quality 0.7;
//   3. Live.tsx starts encoding the next frame while the current one is uploading (capture and network overlap).
// The server scales every live frame back to the calibration frame size (sessions.py), so the homography and the
// re-tracker keyframe stay valid whatever size the phone sends. The calibration frame itself keeps its old size.
// Target: >= 5 fps reaching the server. NOT yet measured on a phone: check `capture_ms` and fps in a trace.

/** Calibration and the board-detection assist: as before (720x1280 portrait frames stay full size). */
export const CALIB_LONG_SIDE = 1280;
export const CALIB_QUALITY = 0.85;
/** Live frames: long-side steps the adaptive sizer moves between, largest first. */
export const LIVE_SIDES = [800, 720, 640, 560, 480] as const;
export const LIVE_QUALITY = 0.7;
export const TARGET_FPS = 5;
/** Never send faster than this (ms between frame starts); ~7 fps, as before. */
export const MIN_FRAME_INTERVAL_MS = 140;

export type Captured = { blob: Blob; ms: number; t: number; width: number; height: number };

/** Output size for a frame scaled so its long side is at most `longSide` (never upscaled; even numbers). */
export function fitSize(w: number, h: number, longSide: number): { width: number; height: number } {
  if (w <= 0 || h <= 0) throw new Error("video has no size yet");
  const scale = Math.min(1, longSide / Math.max(w, h));
  const even = (x: number) => Math.max(2, 2 * Math.floor((x * scale) / 2));
  return { width: even(w), height: even(h) };
}

/** Picks the live frame size from the measured capture time, so capture fits the frame budget. */
export class AdaptiveSize {
  private i = 0;
  private ema: number | null = null;
  private fastStreak = 0;
  private readonly sides: readonly number[];
  /** capture may use this much of a frame period at the target rate (network runs in parallel) */
  readonly budgetMs: number;
  private readonly upAfter: number;

  constructor(sides: readonly number[] = LIVE_SIDES, budgetMs = (1000 / TARGET_FPS) * 0.8, upAfter = 20) {
    this.sides = sides;
    this.budgetMs = budgetMs;
    this.upAfter = upAfter;
  }

  current(): number {
    return this.sides[this.i];
  }

  /** Feed one measured capture time (ms). Steps down at once when over budget; up only after a fast streak. */
  report(ms: number): void {
    this.ema = this.ema === null ? ms : 0.7 * this.ema + 0.3 * ms;
    if (this.ema > this.budgetMs && this.i < this.sides.length - 1) {
      this.i += 1;
      this.ema = null;
      this.fastStreak = 0;
      return;
    }
    if (this.ema < this.budgetMs * 0.5 && this.i > 0) {
      this.fastStreak += 1;
      if (this.fastStreak >= this.upAfter) {
        this.i -= 1;
        this.ema = null;
        this.fastStreak = 0;
      }
    } else {
      this.fastStreak = 0;
    }
  }

  /** Smoothed capture time, for the debug readout (null until the first report at this size). */
  smoothedMs(): number | null {
    return this.ema;
  }
}

/** Grabs frames from a <video> into one reused canvas and encodes them as JPEG. */
export class FrameGrabber {
  private canvas: HTMLCanvasElement | null = null;
  private ctx: CanvasRenderingContext2D | null = null;
  private readonly doc: Document;

  constructor(doc?: Document) {
    this.doc = doc ?? document;
  }

  async grab(video: HTMLVideoElement, longSide: number, quality: number): Promise<Captured> {
    const t = performance.now();
    const { width, height } = fitSize(video.videoWidth, video.videoHeight, longSide);
    if (!this.canvas) {
      this.canvas = this.doc.createElement("canvas");
      this.ctx = this.canvas.getContext("2d", { alpha: false });
    }
    const canvas = this.canvas;
    const ctx = this.ctx;
    if (!ctx) throw new Error("frame capture failed: no 2D canvas");
    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width;
      canvas.height = height;
    }
    ctx.drawImage(video, 0, 0, width, height);
    // toBlob copies the bitmap when called, so drawing the next frame cannot change this one
    const blob = await new Promise<Blob>((resolve, reject) =>
      canvas.toBlob((b) => (b ? resolve(b) : reject(new Error("frame capture failed"))), "image/jpeg", quality),
    );
    return { blob, ms: performance.now() - t, t, width, height };
  }
}

/** Frames per second over a sliding window of frame start times (debug readout). */
export class FpsMeter {
  private times: number[] = [];
  private readonly windowMs: number;

  constructor(windowMs = 3000) {
    this.windowMs = windowMs;
  }

  tick(now: number = performance.now()): number {
    this.times.push(now);
    while (this.times.length > 1 && now - this.times[0] > this.windowMs) this.times.shift();
    return this.fps();
  }

  fps(): number {
    const n = this.times.length;
    if (n < 2) return 0;
    const span = this.times[n - 1] - this.times[0];
    return span > 0 ? ((n - 1) * 1000) / span : 0;
  }
}
