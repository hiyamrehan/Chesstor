# P0-T8 findings: first real-board runs (BUG-024). Moves never lock in on a real board

Status: diagnosed 2026-12-01 (Hiyam + assistant). **Not fixed for FYP-1** (team decision, see DECISIONS #21). Nothing in `configs/`, the tracker
thresholds or the classifier was changed. Evidence: three opt-in traces (`CHESSTOR_TRACE_DIR`, derived numbers only, no images; kept locally in
`traces/`, git-ignored) and `scripts/trace_report.py`.

## Setup
- Android app (Capacitor build from Android Studio) on a real phone, laptop server on the same Wi-Fi (`http://192.168.1.3:8000`, no tunnel).
- One physical board, standard start position, phone held in the hand (no stand), portrait (frames 720x1280), board seen sideways (`white_side: left`).
- One test move: d2-d3. Runs: trace 2 (normal angle), trace 3 (phone held more directly above the board).

## What the user saw
"Move detected", then "Not sure, suggestions paused", then "Restore the board". The move was never recorded.

## What the traces show
| | Run 2 (normal angle) | Run 3 (from above) |
|---|---|---|
| Calibration (start-position match, pass mark 60/64) | 62/64 | 60/64 |
| Frame rate reaching the server | 0.8 fps | 0.9 fps |
| Time between frames (median) | 1387 ms | 1383 ms |
| ... phone: grab + JPEG encode (`grabFrame`) | **1193 ms** | **1192 ms** |
| ... server: decode + processing | 39 ms | 40 ms |
| ... network / other | ~155 ms | ~152 ms |
| Upload per frame | 136 KB | 122 KB |
| Squares read wrongly **before any move** (conf >= 0.70) | e3, h6 as black pieces | h6 black (57/59 frames), b4, c3, e3, e4, a3 white, ... |
| Moves committed | none | none |

Two independent causes:

1. **Frame rate (phone side).** The tracker confirms a change only after 8 stable frames and gives up after `transition_timeout` = 6 s. At ~0.7 fps
   6 s holds about 4 frames, so a move can never be confirmed: TRANSITION -> UNCERTAIN (timeout) -> MANUAL_CORRECTION, exactly as in the traces.
   The time is spent on the phone (canvas draw + `toBlob` JPEG of a 720x1280 frame in the Android WebView), not on the server or the network.
   The re-tracking motion check (`moving`, 0.3 square per frame) also fires too often when frames are 1.4 s apart (21/49 and 21/59 frames).
2. **Square reading (classical classifier on a real board).** Empty squares, mostly dark ones, are read as pieces at 0.8-0.9 confidence. They are
   wrong from the first frame, so two of them are already "2 changed squares" and the tracker reports "move detected" before anything moved. After
   d2-d3 the new pawn on d3 is read correctly, but the emptied d2 and the empty d4 read as black. Replaying run 2's real readings at a simulated
   7 fps still gives no commit: before the move, "no move" and "e3" score within 0.9 of each other (the margin needed is 4.5), so the tracker goes
   UNCERTAIN. **Fixing the frame rate alone would not be enough.** Holding the phone above the board (run 3) did not remove the misreads, so a low
   camera angle alone does not explain them. The real cause is unconfirmed (candidates: the occupancy feature reacts to anything near a square's
   edge; colour is taken from the dark square's centre; lighting/board texture).

## What this means (for the report and the defence)
- The confirmation policy behaved as designed: with evidence it could not explain, it **refused to commit** and asked for help, rather than
  recording a wrong move. That is the claimed contribution (state integrity under visual uncertainty) seen on real data, and a failure case to show.
- The weak link is the one CONTEXT.md predicted: the untrained classical classifier on a real board. The tracker, legality check and engine are
  not the cause.
- This is one board, one phone, one move: anecdotal, **not** an evaluation result. Do not quote the numbers as accuracy.

## Proposed fixes (FYP-2, not done)
1. **Capture speed** (app, `Live.tsx` `grabFrame`): reuse one canvas, encode off the main thread or smaller, measure with `capture_ms` in the trace.
   Target >= 5 fps. Alternatively make the stability window a time, not a frame count (changes the tracker: re-run the frozen evaluation first).
2. **Change detection against the last confirmed position** (vision, Huzaifa to own/review): keep a per-square reference after calibration and
   after each commit; report which squares changed rather than what is on them. Static misreads (h6) then cancel out, colour is not needed (the
   side to move fixes it), and the tracker's input contract (`ObservationFrame`) and logic stay the same. Established technique in camera chess
   projects; not a novelty claim.
3. Longer term: the learned recogniser (Phase 3), which was always the plan for real boards.

## Fixes implemented 2026-12-21 (awaiting a phone re-run)
- Fix 1 (capture): live frames capped by the **long** side (the old cap was on width only, so 720x1280 portrait frames were sent full
  size), adaptive 800..480 px from the measured `capture_ms`, JPEG 0.7, one reused canvas, next frame encoded during the upload
  (`app/src/capture.ts`). The server scales frames back to the calibration size. Expected but **unmeasured**: >= 5 fps.
- Fix 2 (square reading): change detection against the last confirmed position (`vision/change.py`), with weights that ignore the near
  band of each square where the piece in front leans in. Synthetic check: with pieces leaning 0.7 square the classical classifier misreads
  empty rank-3 squares (as on the real board); change detection reads every square right. Not checked on the real board.
- Re-run: same setup and move; compare `CHESSTOR_VISION=change` (default) with `CHESSTOR_VISION=classical`.

## Reproduce
```powershell
$env:CHESSTOR_TRACE_DIR="traces"; chesstor serve --host 0.0.0.0 --port 8000
.venv\Scripts\python.exe scripts\trace_report.py traces\<session>.jsonl --moves "d3"
```
