import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError, type DetectResult, type EngineLine, type Snapshot } from "./api";
import BoardView from "./Board";
import Overlay from "./overlay/Overlay";
import { demoCorners } from "./overlay/projection";
import { contentRect, fmtEval, normalisedToPx, speakSan, tapToNormalised, type Color, type MediaFit } from "./lib";
import { Back, Icon, Pressable, Glass } from "./ui";
import {
  AdaptiveSize,
  CALIB_LONG_SIDE,
  CALIB_QUALITY,
  FrameGrabber,
  LIVE_QUALITY,
  MIN_FRAME_INTERVAL_MS,
  type Captured,
} from "./capture";

type Phase = "starting" | "calibrate" | "running" | "error";

// The camera is shown WHOLE (letterboxed, CSS object-fit: contain on .live-video) in the space between the top bar and
// the coaching sheet. "cover" (full-screen, cropped) was tried on 2026-11-29 and reverted the same day: on a real phone
// it cropped the board edges, made calibration hard, and the sheet covered the arrows (BUG-022). Every px <-> frame
// mapping (taps, the detected-board outline, the overlay projection) must use this same fit.
const VIDEO_FIT: MediaFit = "contain";

// One reused canvas for every capture (capture.ts, BUG-024). Calibration and the detect assist keep full-size frames;
// the live loop sends smaller frames, sized from the measured capture time.
let grabber: FrameGrabber | null = null;
function frameGrabber(): FrameGrabber {
  grabber ??= new FrameGrabber();
  return grabber;
}

async function grabFrame(video: HTMLVideoElement): Promise<Blob> {
  return (await frameGrabber().grab(video, CALIB_LONG_SIDE, CALIB_QUALITY)).blob;
}

// The calibration-check grid (64 dots) is a developer/QA tool: always available in dev builds, in production
// builds only with ?overlayDebug=1 or VITE_OVERLAY_DEBUG=1.
const DEBUG_AVAILABLE =
  import.meta.env.DEV ||
  import.meta.env.VITE_OVERLAY_DEBUG === "1" ||
  (typeof location !== "undefined" && new URLSearchParams(location.search).has("overlayDebug"));

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

function speak(text: string) {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
  window.speechSynthesis.cancel();
  window.speechSynthesis.speak(new SpeechSynthesisUtterance(text));
}

function lineRows(snap: Snapshot): { label: string; line: EngineLine; copy: string; tone: string }[] {
  const lines = snap.analysis.lines;
  return lines.map((l, i) => {
    const e = fmtEval(l.cp, l.mate, snap.turn, snap.color);
    const label = i === 0 ? "Best move" : l.tone === "best" ? "Also strong" : l.tone === "amber" ? "Suboptimal" : "Avoid";
    const copy = i === 0 ? `Engine evaluation ${e}` : `${e} · loses ${(l.loss_cp / 100).toFixed(1)} pawns vs best`;
    return { label, line: l, copy, tone: l.tone };
  });
}

export default function LiveSession({
  color,
  simulated,
  onExit,
  onFinished,
}: {
  color: Color;
  simulated: boolean;
  onExit: () => void;
  onFinished: (pgn: string, moves: string[]) => void;
}) {
  const [voice, setVoice] = useState(true);
  const [phase, setPhase] = useState<Phase>("starting");
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [taps, setTaps] = useState<{ px: [number, number]; n: [number, number] }[]>([]);
  const [busy, setBusy] = useState(false);
  const [grid, setGrid] = useState(false);
  const [det, setDet] = useState<DetectResult | null>(null);
  const [hud, setHud] = useState(true); // false = hide every panel/drawing over the camera for a clear view
  const [sheetOpen, setSheetOpen] = useState(false); // coaching sheet: collapsed while calibrating, opened when tracking starts
  const tapsRef = useRef(taps);
  const videoRef = useRef<HTMLVideoElement>(null);
  const boxRef = useRef<HTMLDivElement>(null);
  const sidRef = useRef<string | null>(null);
  const aliveRef = useRef(true);
  const spokenRef = useRef<string | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const screenRef = useRef<HTMLElement>(null);
  const sheetRef = useRef<HTMLElement>(null);

  // ---- layout: publish the coaching sheet's visible height so the overlay HUD and demo board stay above it -----
  useEffect(() => {
    const el = sheetRef.current;
    const root = screenRef.current;
    if (!el || !root) return;
    const measure = () => {
      const visible = hud ? el.getBoundingClientRect().height : 0;
      root.style.setProperty("--sheet-h", `${Math.round(visible)}px`);
    };
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, [hud, sheetOpen]);

  // open the coaching sheet once tracking starts (it only says "align the board" before that)
  useEffect(() => {
    if (phase === "running") setSheetOpen(true);
  }, [phase]);

  // ---- session + camera lifecycle ---------------------------------------------------------------
  useEffect(() => {
    aliveRef.current = true;
    (async () => {
      try {
        const s = await api.createSession(color, simulated);
        if (!aliveRef.current) return;
        sidRef.current = s.id;
        setSnap(s);
        if (simulated) return setPhase("running");
        if (!navigator.mediaDevices?.getUserMedia) {
          throw new Error(
            "Camera not available here (browsers only allow it on HTTPS or localhost). Use the phone app, an HTTPS tunnel, or the simulated demo feed.",
          );
        }
        const stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: { ideal: "environment" }, width: { ideal: 1280 }, height: { ideal: 720 } },
          audio: false,
        });
        streamRef.current = stream;
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          await videoRef.current.play().catch(() => undefined);
        }
        setPhase("calibrate");
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e));
        setPhase("error");
      }
    })();
    return () => {
      aliveRef.current = false;
      streamRef.current?.getTracks().forEach((t) => t.stop());
      window.speechSynthesis?.cancel();
    };
  }, [color, simulated]);

  // ---- main loops ---------------------------------------------------------------------------------
  useEffect(() => {
    if (phase !== "running" || !sidRef.current) return;
    const sid = sidRef.current;
    let stop = false;
    (async () => {
      let failures = 0;
      const sizer = new AdaptiveSize();
      // the next frame is grabbed and encoded while the current one is uploading (capture and network overlap)
      let next: Promise<Captured> | null = null;
      while (!stop && aliveRef.current) {
        const t0 = performance.now();
        try {
          let s: Snapshot;
          if (simulated) {
            s = await api.tick(sid, 5);
            await sleep(Math.max(0, 333 - (performance.now() - t0)));
          } else {
            const v = videoRef.current;
            if (!v || !v.videoWidth) {
              await sleep(100);
              continue;
            }
            const cap = await (next ?? frameGrabber().grab(v, sizer.current(), LIVE_QUALITY));
            sizer.report(cap.ms);
            next = frameGrabber().grab(v, sizer.current(), LIVE_QUALITY);
            next.catch(() => undefined); // a failed early grab is retried on the next turn
            s = await api.frame(sid, cap.blob, cap.t / 1000, cap.ms);
            await sleep(Math.max(0, MIN_FRAME_INTERVAL_MS - (performance.now() - t0)));
          }
          failures = 0;
          if (!stop) setSnap(s);
          if (simulated && s.demo?.done) break;
        } catch (e) {
          next = null;
          failures += 1;
          if (failures >= 5) {
            setError(e instanceof ApiError ? e.message : "Lost connection to the Chesstor server.");
            setPhase("error");
            return;
          }
          await sleep(400);
        }
      }
    })();
    return () => {
      stop = true;
    };
  }, [phase, simulated]);

  // ---- live calibration help: outline the board (no taps yet) or judge the four taps (once placed) -----
  useEffect(() => {
    tapsRef.current = taps;
  }, [taps]);

  useEffect(() => {
    if (phase !== "calibrate") return;
    let stop = false;
    (async () => {
      while (!stop && aliveRef.current) {
        const v = videoRef.current;
        const sid = sidRef.current;
        if (v?.videoWidth && sid) {
          try {
            const t = tapsRef.current;
            const r = await api.detect(sid, await grabFrame(v), t.length === 4 ? t.map((x) => x.n) : undefined);
            if (!stop) setDet(r);
          } catch {
            /* a missed poll is harmless: keep showing the last result */
          }
        }
        await sleep(900);
      }
    })();
    return () => {
      stop = true;
    };
  }, [phase]);

  // ---- voice: speak the engine's best move once per new position, only on the user's turn -----------
  useEffect(() => {
    if (!voice || !snap || snap.analysis.status !== "ready" || snap.turn !== snap.color) return;
    if (spokenRef.current === snap.analysis.fen) return;
    spokenRef.current = snap.analysis.fen;
    const best = snap.analysis.lines[0];
    if (best) speak(`Best move: ${speakSan(best.san)}`);
  }, [snap, voice]);

  // ---- calibration ------------------------------------------------------------------------------------
  const onTap = (ev: React.PointerEvent<HTMLDivElement>) => {
    const box = boxRef.current;
    const v = videoRef.current;
    if (phase !== "calibrate" || !box || !v?.videoWidth || taps.length >= 4) return;
    const r = box.getBoundingClientRect();
    const px: [number, number] = [ev.clientX - r.left, ev.clientY - r.top];
    const n = tapToNormalised(px[0], px[1], contentRect(r.width, r.height, v.videoWidth, v.videoHeight, VIDEO_FIT));
    if (n) setTaps([...taps, { px, n }]);
  };

  const confirmCalibration = useCallback(async () => {
    const v = videoRef.current;
    if (!v || !sidRef.current) return;
    setBusy(true);
    setError(null);
    try {
      const s = await api.calibrate(sidRef.current, await grabFrame(v), taps.map((t) => t.n));
      setSnap(s);
      setPhase("running");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }, [taps]);

  // only trust a result that matches what the user is doing now (4 taps -> "check", otherwise "detect")
  const detNow = det && (taps.length === 4) === (det.mode === "check") ? det : null;

  const useDetected = () => {
    const box = boxRef.current;
    const v = videoRef.current;
    if (!detNow?.corners || !box || !v?.videoWidth) return;
    const r = box.getBoundingClientRect();
    const rect = contentRect(r.width, r.height, v.videoWidth, v.videoHeight, VIDEO_FIT);
    setError(null);
    setTaps(detNow.corners.map((n) => ({ px: normalisedToPx(n, rect), n })));
  };

  const resync = async () => {
    if (!sidRef.current) return;
    try {
      setSnap(await api.manual(sidRef.current));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  const end = async () => {
    const sid = sidRef.current;
    aliveRef.current = false;
    streamRef.current?.getTracks().forEach((t) => t.stop());
    if (!sid) return onExit();
    try {
      const r = await api.end(sid);
      onFinished(r.pgn, r.moves);
    } catch {
      onExit();
    }
  };

  // ---- render --------------------------------------------------------------------------------------------
  const rows = snap && snap.analysis.status === "ready" && snap.turn === snap.color ? lineRows(snap) : [];
  const first = snap?.analysis.lines[0];
  // no chip at all until there is a number: a "—" chip looked like a minimise button
  const evalLabel = first && snap ? fmtEval(first.cp, first.mate, snap.turn, snap.color) : null;
  const lm = snap?.last_move;

  return (
    <main
      ref={screenRef}
      className={`screen live-screen ${hud ? "" : "hud-hidden"} ${sheetOpen ? "" : "sheet-collapsed"}`}
      data-testid="live-screen"
    >
      <div className="camera-field">
        <div className="live-top">
          <Back onClick={() => void end()} />
          <div className="live-top-centre">
            <span className="live-pill"><i /> {simulated ? "DEMO" : "LIVE"}</span>
            <p>Move {snap ? Math.floor(snap.ply / 2) + 1 : 1}</p>
          </div>
          <div className="live-top-actions">
            <Pressable className={`voice-toggle glass ${voice ? "on" : ""}`} onClick={() => setVoice(!voice)} ariaLabel="AI voice">
              <Icon name="sound" size={16} /><span>AI Voice</span>
            </Pressable>
            <Pressable
              className={`hud-toggle glass ${hud ? "" : "off"}`}
              onClick={() => setHud(!hud)}
              ariaLabel={hud ? "Hide overlays" : "Show overlays"}
            >
              <Icon name={hud ? "eye" : "eyeOff"} size={18} />
            </Pressable>
          </div>
        </div>

        {simulated ? (
          <div className="live-stage sim">
            {snap && (
              <div className="live-boardview-wrap">
                <BoardView fen={snap.fen} orientation={color} lastMove={lm} className="live-boardview" />
                <Overlay
                  snapshot={snap}
                  board={{
                    corners: demoCorners(color),
                    order: ["a8", "h8", "h1", "a1"],
                    orientation: { rotation: color === "white" ? 0 : 2, white_side: color === "white" ? "bottom" : "top" },
                    frame: { width: 1, height: 1 },
                  }}
                  media={{ w: 1, h: 1 }}
                  debug={grid}
                />
              </div>
            )}
            <p className="sim-tag">Simulated camera feed · hand occlusion injected</p>
          </div>
        ) : (
          <div className="live-stage camera" ref={boxRef} onPointerDown={onTap}>
            <video ref={videoRef} className="live-video" playsInline muted autoPlay />
            {phase === "calibrate" && (
              <>
                {detNow?.corners && (() => {
                  const box = boxRef.current;
                  const v = videoRef.current;
                  if (!box || !v?.videoWidth) return null;
                  const r = box.getBoundingClientRect();
                  const rect = contentRect(r.width, r.height, v.videoWidth, v.videoHeight, VIDEO_FIT);
                  const good = detNow.mode === "check" ? !!detNow.ready : !!detNow.found;
                  return (
                    <svg style={{ position: "absolute", inset: 0, width: "100%", height: "100%", pointerEvents: "none" }}>
                      <polygon
                        data-testid="detected-board"
                        points={detNow.corners.map((n) => normalisedToPx(n, rect).join(",")).join(" ")}
                        fill={good ? "rgba(52,211,153,0.12)" : "rgba(251,191,36,0.10)"}
                        stroke={good ? "#34d399" : "#fbbf24"}
                        strokeWidth={2.5}
                        strokeDasharray={good ? undefined : "6 5"}
                      />
                    </svg>
                  );
                })()}
                {taps.map((t, i) => {
                  const box = boxRef.current;
                  const v = videoRef.current;
                  const r = box?.getBoundingClientRect();
                  const [x, y] = r && v?.videoWidth
                    ? normalisedToPx(t.n, contentRect(r.width, r.height, v.videoWidth, v.videoHeight, VIDEO_FIT))
                    : t.px;
                  return <span key={i} className="corner-dot" style={{ left: x, top: y }}>{i + 1}</span>;
                })}
                <div className="calib-hint glass" onPointerDown={(e) => e.stopPropagation()}>
                  <strong>
                    {taps.length < 4
                      ? detNow?.found ? "Board found" : `Tap board corner ${taps.length + 1} of 4`
                      : detNow?.ready ? "Ready to lock" : "Corners set"}
                  </strong>
                  <span>
                    {detNow?.hints.length
                      ? detNow.hints.slice(0, 2).join(" ")
                      : "Set up all 32 pieces first. Tap the four outer corners of the board, in any order."}
                  </span>
                  <div className="calib-actions">
                    <Pressable className="mini-button" onClick={() => { setTaps([]); setError(null); }} disabled={!taps.length}>Reset</Pressable>
                    {taps.length < 4 && detNow?.found && (
                      <Pressable className="mini-button confirm" onClick={useDetected}>Use detected board</Pressable>
                    )}
                    <Pressable className="mini-button confirm" onClick={() => void confirmCalibration()} disabled={taps.length !== 4 || busy}>
                      {busy ? "Checking…" : "Lock board"}
                    </Pressable>
                  </div>
                </div>
              </>
            )}
            {phase === "running" && (
              <Overlay
                snapshot={snap}
                board={snap?.board ?? null}
                media={{ w: videoRef.current?.videoWidth ?? 0, h: videoRef.current?.videoHeight ?? 0 }}
                debug={grid}
                fit={VIDEO_FIT}
              />
            )}
          </div>
        )}
        {DEBUG_AVAILABLE && phase === "running" && (
          <Pressable className={`overlay-debug-toggle ${grid ? "on" : ""}`} onClick={() => setGrid(!grid)}>
            Grid
          </Pressable>
        )}
        {simulated && <div className="ar-frame"><i className="tl" /><i className="tr" /><i className="bl" /><i className="br" /></div>}

        {phase === "error" && (
          <div className="live-error glass">
            <Icon name="shield" size={18} />
            <p>{error}</p>
            <Pressable className="mini-button" onClick={onExit}>Back</Pressable>
          </div>
        )}
        {phase === "calibrate" && error && <p className="calib-error">{error}</p>}
      </div>

      <section ref={sheetRef} className="feedback-sheet glass" aria-hidden={!hud}>
        <Pressable
          className="sheet-handle"
          onClick={() => setSheetOpen(!sheetOpen)}
          ariaLabel={sheetOpen ? "Collapse coaching panel" : "Expand coaching panel"}
        >
          <i />
        </Pressable>
        <div className="feedback-title">
          <div>
            <p className="eyebrow">{lm ? (lm.color === color ? "You played" : "Opponent played") : "Waiting for the first move"}</p>
            <h2>{lm ? <strong>{lm.san}</strong> : "Make a move on the board"}</h2>
          </div>
          {evalLabel && <span className="eval-score">{evalLabel}</span>}
        </div>
        <div className="feedback-list">
          {!snap || phase === "calibrate" || phase === "starting" ? (
            <Glass className="feedback-note">Align the board to begin tracking.</Glass>
          ) : snap.analysis.status === "paused" ? (
            <div className="feedback-row danger"><i className="eval-bar" /><span className="feedback-mark"><Icon name="close" size={14} /></span>
              <div><p>Not sure</p><h3>Suggestions paused</h3><span>The board reading is ambiguous, so advice would be unreliable.</span></div></div>
          ) : snap.analysis.status === "unavailable" ? (
            <Glass className="feedback-note">Engine unavailable on the server. Tracking continues without advice.</Glass>
          ) : snap.analysis.status === "pending" ? (
            <Glass className="feedback-note">Analyzing the new position…</Glass>
          ) : snap.turn !== snap.color ? (
            <Glass className="feedback-note">Opponent to move. Engine expects <strong>{first?.san}</strong>.</Glass>
          ) : (
            rows.map((r) => (
              <div className={`feedback-row ${r.tone}`} key={r.line.uci}>
                <i className="eval-bar" />
                <span className="feedback-mark"><Icon name={r.tone === "best" ? "check" : r.tone === "amber" ? "spark" : "close"} size={14} /></span>
                <div><p>{r.label}</p><h3>{r.line.san}</h3><span>{r.copy}</span></div>
              </div>
            ))
          )}
        </div>
        <div className="session-actions">
          {snap?.needs_manual ? (
            <Pressable className="mini-button confirm" onClick={() => void resync()}>I restored the board</Pressable>
          ) : (
            <Pressable className="mini-button" onClick={() => first && speak(`Best move: ${speakSan(first.san)}`)}>
              <Icon name="sound" size={16} /> Replay voice
            </Pressable>
          )}
          <Pressable className="mini-button end-button" onClick={() => void end()}>End Session</Pressable>
        </div>
      </section>
    </main>
  );
}
