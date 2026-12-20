# Bug and defect register

One place for every defect, limitation-that-bites and inconsistency. IDs are permanent. Update the row **and** the detail
section. LLMs: add new bugs here instead of working around them silently (see `AGENTS.md`).

## How to use
1. Search this file before reporting. 2. Add a row + a detail block (template at the bottom). 3. Branch `fix/BUG-NNN-<name>`.
4. Close only per `docs/DEFINITION_OF_DONE.md`. 5. Real-device bugs: re-check on the device before closing.

**Severity:** S1 blocks a demo/evaluation or corrupts the trusted state; S2 wrong behaviour with a workaround; S3 cosmetic or
minor; S4 idea/tech debt.
**Status:** OPEN -> IN PROGRESS -> FIXED (awaiting verification) -> CLOSED; or WONTFIX / DEFERRED (reason required).
**Type:** BUG (code wrong), LIMIT (known limitation to fix later), DOC (docs/report wrong), PROC (process/repo), RISK (unmeasured).
**Failure code** (real-data bugs only): F01-F10 from `AGENTS.md`.

## Register
| ID | Sev | Type | Status | Phase | Owner | Title |
|---|---|---|---|---|---|---|
| BUG-001 | S2 | BUG | FIXED (awaiting verification) | 0 | Huzaifa | Tracker status shown twice (legacy `tracking-label` still in `Live.tsx`); e2e fails |
| BUG-002 | S3 | BUG | FIXED (awaiting verification) | 0 | Madiha | Eval chip has no CSS; drawn under the status badge |
| BUG-003 | S2 | BUG | FIXED (awaiting verification) | 0 | Huzaifa | Real-server e2e test (single `overlay-status`) fails because of BUG-001 |
| BUG-004 | S1 | LIMIT | OPEN | 3-5 | Hiyam | B4 misses false-confirmation target (<=1/100) under persistent errors: 1.4 (F), 5.1 (G); acc 0.83 / 0.70 |
| BUG-005 | S2 | RISK | OPEN (diagnosed, simulated only) | 2 | Hiyam | B4-nomask beats B4 under persistent errors: B4 commits while the hand is still on the board; mask is needed vs a realistic hand. See `docs/P2-T6_findings.md`. Fix proposal for P4-T7; real-data half pending |
| BUG-006 | S2 | BUG | OPEN (diagnosed: duplicate of BUG-008) | 2 | Hiyam | One dim-light game (condition B) ended with a wrong final board: it is an under-promotion (`dxc8=N`, tracker assumes Q), same under normal/dim/glare. Not a lighting or tracking failure |
| BUG-007 | S2 | LIMIT | PARTLY FIXED (synthetic only) | 4 | Huzaifa | Overlay/tracking drift if camera moves after calibration: **re-tracking added 2026-11-29** (`vision/retrack.py`, optical flow + RANSAC homography; corners follow the board, fast-motion and board-not-found frames dropped). Still no `LOST_BOARD` trigger (recalibration needs the start position, BUG-020). Needs a real hand-held phone test |
| BUG-008 | S3 | LIMIT | OPEN | 3 | Huzaifa | Under-promotion not distinguishable (occupancy+colour only; queen assumed) |
| BUG-009 | S3 | LIMIT | OPEN | 6 | shared | Sessions in memory only; CORS defaults to `*` (dev) |
| BUG-010 | S3 | LIMIT | OPEN | 6 | Madiha | PGN review is synchronous; long games take tens of seconds; no job queue |
| BUG-011 | S3 | DOC | FIXED (awaiting verification) | 0 | all | `CONTEXT.md`, `HANDOFF.md`, `TESTING.md`, `OVERLAY.md`, `KNOWN_ISSUES.md` said Stage 3 is stubs / `it.todo`; refreshed in P0-T4 |
| BUG-012 | S4 | PROC | FIXED (awaiting verification) | 0 | all | `patches/` leftover and `.idea/` committed |
| BUG-013 | S3 | DOC | FIXED (awaiting verification) | 0 | all | Test counts disagree (HANDOFF 72+4 todo, report 93, rough count ~82). Measured 2026-11-16 (see SESSION_LOG): pytest 71, vitest 93 + 2 e2e = 95, no `it.todo`. Docs refreshed in P0-T4 with the 2026-11-21 measurement (pytest 122 + 4 skipped, vitest 93 + 2 e2e); the **report** still quotes 93 and must be updated |
| BUG-014 | S1 | RISK | OPEN | 0 | Huzaifa | Overlay letterboxing, portrait/landscape, `getUserMedia` in WebView never run on a real phone |
| BUG-015 | S1 | RISK | OPEN | 2 | Huzaifa | Classical classifier untrained; behaviour on real boards (glass, similar colours, glare) unknown |
| BUG-016 | S2 | RISK | OPEN | 2 | Huzaifa | Occlusion mask untested on real hands/sleeves; tall pieces may overhang neighbours and be flagged |
| BUG-017 | S3 | LIMIT | OPEN | 5 | shared | Phone browsers need HTTPS for the camera; only the Capacitor app is expected to work |
| BUG-018 | S3 | DOC | OPEN | 0 | all | Report claims/todos: 32 `\todo{}` markers counted on 2026-11-21 (34 and 37 quoted elsewhere); +1 on 2026-12-21 (torchvision licence row, ch. 9) |
| BUG-019 | S2 | LIMIT | OPEN | 6 | Madiha | Video analysis returns 501; Analytics/Profile show sample data; no accounts/DB |
| BUG-020 | S3 | LIMIT | OPEN | 4 | Hiyam | Assumes standard start position and white at the bottom of the rectified board; no mid-game join |
| BUG-021 | S3 | BUG | OPEN | 0 | Huzaifa (test) / Hiyam (found) | e2e fails with "Cannot reach the Chesstor server" when a local `app/.env` sets `VITE_API_URL`; CI is unaffected |
| BUG-022 | S2 | BUG | FIXED (awaiting verification) | 0 | Hiyam | Full-screen camera (`object-fit: cover`) cropped the frame; on a real phone calibration got much harder and the coaching sheet covered the arrows. Reverted to `contain` the same day |
| BUG-023 | S3 | RISK | OPEN | 0 | Hiyam | Responsive layout + safe-area insets (`viewport-fit=cover`, `env(safe-area-inset-*)`) checked only in desktop headless Chrome at phone sizes; not on a real phone or the Capacitor WebView |
| BUG-024 | S1 | BUG | FIXED (awaiting verification, synthetic only) | 0 | Hiyam (fps), Huzaifa (classifier) | Real board + Android app: moves never locked in (0.7-0.9 fps; empty squares read as pieces). **2026-12-21:** (1) live frames sized by long side (800..480 px, adaptive), reused canvas, capture overlapped with upload (`app/src/capture.ts`); (2) change detection vs the last confirmed position (`vision/change.py`, default; `CHESSTOR_VISION=classical` for A/B). Needs a real-phone re-run of P0-T8 (fps >= 5? e.g. d2-d3 commits?). Details: `docs/P0-T8_findings.md` |
| BUG-025 | S2 | LIMIT | OPEN | 4 | Huzaifa | Change detection flags the square **behind** a moved piece when the piece leans >= 0.8 square in the picture (tall pieces, low camera): synthetic `lean=0.9` gives e2-e4 -> e2, e3, e4, e5 changed. Strict xfail `test_very_tall_lean_does_not_flag_the_square_behind`. Mitigation: higher camera angle; the piece model (P3) |
| BUG-026 | S3 | PROC | OPEN | 2 | Hiyam | `ReplaySettings` (replay.py) still mimics the old capture (960 px **width**, JPEG 0.85); live frames are now 800..480 px on the **long** side at 0.7. Replays of real recordings should match what the phone sends |
| BUG-027 | S3 | RISK | OPEN | 3 | Huzaifa | Piece model pipeline (`vision/pieces.py`, crop + training scripts) never run with a trained model: no real crops, PyTorch training and the `cv2.dnn` ONNX load are untested here |

## Details (first entries; extend as bugs are worked)

### BUG-001 Status shown twice
- **Found:** end-to-end test on 21 Oct 2026; confirmed in the 20 Oct zip: `app/src/Live.tsx` defines `STATE_TONE` (~l.11), computes
  `tone` (~l.220) and renders `<p className="tracking-label">` (~l.305). The overlay badge (`Status.tsx`) already shows the status.
- **Expected:** exactly one status display.
- **Fix plan:** remove the legacy label, `STATE_TONE` and `tone`; update `e2e.test.tsx` to assert exactly one `overlay-status`
  once the overlay has layout. Search the app for any other use of `snap.status` as text. Permitted edit of a frozen file.
- **Verify:** `CHESSTOR_E2E_URL=... npm test` passes with 2 e2e tests; screenshot of the live screen.
- **Root cause:** Stage 1-3 overlay added `Status.tsx` badge, but the pre-overlay `tracking-label` in `Live.tsx` was never removed.
- **Fix (branch `fix/BUG-001-remove-legacy-tracking-label`, commit hash: <fill in>):** removed `STATE_TONE`, `tone` and the
  `<p className="tracking-label">` from `Live.tsx`. `.tracking-label` rules in `index.css` (frozen file, ~l.199-200) are now dead CSS; left for the owner to delete.
- **Regression test:** `e2e.test.tsx` now asserts exactly one `overlay-status` and no `.tracking-label`. Test was *strengthened*, not weakened.
  Checked: with the old `Live.tsx` restored the guest e2e test fails; with the fix both e2e tests pass.
- **Verified by / where:** simulated demo feed in jsdom against a real server + Stockfish 16 (Linux sandbox, 16 Nov) and again by Hiyam on Windows (21 Nov, 95/95). **Not verified on a real phone**; close only after P0-T6/T7 re-check (DoD).

### BUG-002 Eval chip placement
- **Found:** Figure 6.2(a) screenshot. `EvalChip.tsx` renders `<div className="ov-eval-chip" data-testid="eval-chip">` with inline
  colours only; the "Stage 3 (Madiha)" block in `overlay/overlay.css` has no rules, so the chip stacks under the badge at top-left.
- **Fix plan:** add `.ov-eval-chip` rules (own corner, e.g. top-right; pointer-events none; readable on light and dark boards);
  keep the gate behaviour. Check on a real phone in portrait and landscape.
- **Verify:** screenshot on a phone; `EvalChip.test.tsx` still green.

### BUG-004 Persistent errors
- **Data:** `docs/EVALUATION.md` table rows F and G (simulated): move accuracy 0.826 and 0.699; false confirmations 1.4 and 5.1 per
  100 moves; target <= 1. Desync 0.11 and 0.30.
- **Plan:** do not retune on held-out seeds. Study on real data first (Phase 2), then fix with dev data and re-freeze (Phase 7).

### BUG-006 Condition B desync = under-promotion
- **Diagnosed 2026-11-21 (P2-T6):** `--seed 201 --lighting dim`, game 9: 30/30 moves correct by from/to, 0 false confirmations, final board differs only on c8 (truth N, tracker Q) because of `dxc8=N`. Identical under normal, dim and glare. The other desyncs in F and G are wrong-legal-move commits under persistent errors (BUG-004), with no promotion involved.
- **Open:** the harness's `move_accuracy` ignores the promotion piece while `desync` does not; decide how to score promotions (record before the P7-T1 freeze). Close together with BUG-008.

### BUG-005 No-mask ablation beats B4
- **Data:** F: 0.847/0.0 vs 0.826/1.4; G: 0.757/1.7 vs 0.699/5.1.
- **Original hypotheses (rejected):** mask removes real evidence; mask-miss handling over-penalises. Not supported.
- **Diagnosed 2026-11-21 (P2-T6, simulated; `docs/P2-T6_findings.md`):** replicated on 80 + 144 new games (no-mask +2.3 / +2.7 points, CI excludes 0). Only the masking inside the temporal
  aggregate matters. With the mask on, B4 commits while the hand is still on the board (34% of first commits in the retreat phase; 46 in the motion phase, 45 of them wrong; none without the mask). Forcing
  B4 to wait until the window is fully visible (S5) removes all wrong commits (cost: ~0.3-0.7 s latency). The simulator's occluded squares flicker (averaged away); with a hand that keeps its colour,
  no-mask loses 7 points (0.927 vs 1.000) and B4 stays perfect, so **the mask is needed**. Do not report the mask as a win or as harmful.
- **Next:** P4-T7 tries a softer wait rule on dev data (S5 may never confirm on real boards if the mask over-flags, BUG-016), then re-freeze; real-data half after Phase 1.

### BUG-021 e2e bypassed by local `VITE_API_URL`
- **Found:** 2026-11-21 by Hiyam during P0-T1 on Windows. `app/.env` (git-ignored) contains `VITE_API_URL=http://localhost:8000`.
- **Root cause:** `api.ts` builds `API_BASE` from `VITE_API_URL`; `e2e.test.tsx` only rewrites fetches whose URL starts with `/api`, so with a non-empty
  base the app calls `http://localhost:8000/...` (nothing listening) and shows "Cannot reach the Chesstor server".
- **Reproduced:** sandbox with that `.env`: both e2e fail; with `VITE_API_URL` pointing at the test server the guest e2e passes. The PGN e2e needs Stockfish
  (the sandbox has none, so that one was not seen passing).
- **Workaround:** run the e2e with `VITE_API_URL` set to the test server, e.g. `VITE_API_URL=http://127.0.0.1:8123` (checked in a sandbox with the
  bad `.env` present: guest e2e passes). **`$env:VITE_API_URL=""` in PowerShell does not work** (it deletes the variable, `.env` wins again; confirmed
  on 2026-11-21, both e2e still failed on Windows). Or rename `app/.env` while testing.
- **Fix plan (not done; `e2e.test.tsx` is Huzaifa's, ask first):** also rewrite URLs that start with `API_BASE`, or set `import.meta.env.VITE_API_URL=""`
  via `vitest` `test.env` in `vite.config.ts`. Add a note to `app/.env.example`.
- **Verify:** with the local `.env` present and Stockfish installed, `CHESSTOR_E2E_URL=... npm test` shows 95 passed. **Status 2026-11-21: workaround confirmed on Windows
  (95 of 95 pass with the server using Stockfish).** The test itself is still not fixed, so the bug stays OPEN for Huzaifa.

### BUG-014 Real-phone overlay unverified
- Checklist lives in `docs/phases/PHASE_00_cleanup_and_smoke_test.md` (P0-T6..P0-T8).

### BUG-022 Full-screen camera crops the frame edges
- **Reported by / date:** Hiyam + assistant, 2026-11-29 (found while making the live camera full screen).
- **Type / Severity / Phase / Owner:** RISK / S2 / 0 / Huzaifa (overlay geometry).
- **What:** the live video now uses `object-fit: cover` (`VIDEO_FIT` in `Live.tsx`). Taps, the detected-board outline and the overlay projection use the
  same fit (`contentRect(..., "cover")`), so drawings stay on the board, but parts of the frame outside the screen are not visible. If the phone delivers
  a landscape stream (we ask for 1280x720) in portrait, the left/right edges are cropped and a board near the edge cannot be tapped.
- **Seen:** headless Chrome fake camera (640x480 landscape) on a 393x873 viewport: the locked board outline extends past both screen edges (simulated).
- **Confirmed on a real phone (Hiyam, 2026-11-29 21:53):** board much harder to set up in portrait; arrows hidden under the coaching sheet.
- **Fix (2026-11-29):** `VIDEO_FIT = "contain"` again; the camera box now sits between the top bar and the sheet (`.live-stage.camera` uses
  `--top-h` / `--sheet-h`), so the whole frame and all arrows are visible. Corner dots are redrawn from the normalised tap through the current
  rect, so they stay put if the box resizes. New landscape layout: sheet and calibration card in a right-hand column.
- **Not done:** a "fit / fill" toggle. **Verify:** real phone, both orientations: corner taps on the board corners, Grid dots on square centres.

### BUG-024 Moves never lock in on a real board (fix 2026-12-21, awaiting verification)
- **Fix (branch `fyp2/bug-024-board-fps-pieces`):** capture: `app/src/capture.ts` + `Live.tsx` loop; server scales live frames back to the
  calibration size (`sessions._to_calibration_size`). Square reading: `vision/change.py` (DECISIONS #22, #23).
- **Regression tests:** `tests/test_change.py` (synthetic overhang `lean=0.7`: classical misreads rank 3, change detection does not; session
  commits e4), `tests/test_frame_size.py`, `app/src/capture.test.ts`.
- **Verify on the phone:** `CHESSTOR_TRACE_DIR=traces`, same board and move (d2-d3), then `scripts/trace_report.py`: fps >= 5, `capture_ms`,
  `frame_in`, `changed` should list only d2 and d3 around the move, and the move should commit. Then repeat with `CHESSTOR_VISION=classical` (A/B).

### BUG-025 Square behind a tall leaning piece is flagged as changed
- **What:** a piece whose head reaches past the middle of the square behind it (lean >= 0.8 square in the rectified board) changes that
  square too when it moves; the tracker then sees four changed squares for one move and may go UNCERTAIN.
- **Seen:** synthetic only (`render_board(lean=0.9)`); the real lean depends on piece height and camera angle (unmeasured).
- **Ideas:** treat "the square behind a changed square" as weak evidence; the piece model's taller patches (P3).

## Template (copy below the register)
```
### BUG-NNN <short title>
- **Reported by / date:**
- **Type / Severity / Phase / Owner:**
- **Environment:** commit hash, OS, device, browser/app build, board, lighting, camera angle, REC id (if real data)
- **Steps to reproduce:** 1. 2. 3.
- **Expected:**   **Actual:**   (attach screenshot / log / recording id; never attach raw video to the repo)
- **Failure code (F01-F10), if any:**
- **Root cause (when known):**
- **Fix (commit/PR):**   **Regression test:**   **Verified by / date / where (device?):**
```
