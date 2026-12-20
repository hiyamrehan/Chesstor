# HANDOFF: state at `main` 53870a6 (2026-11-29). Real-device work and FYP-1 Final paperwork are next

> Written for the next person or LLM. Read `CONTEXT.md` first for the project; this file is "where we are and what to do next".
> Update it at the end of every task. Rules: `AGENTS.md`. Plan: `docs/ROADMAP.md` (the phase files and `WORK_DIVISION.md` are
> **not in the repo yet**, see section 0).
> Snapshot basis: `main` at commit `53870a6` (2026-11-27, "added a few new test cases"), read from a fresh clone on 2026-11-29.

## 0. Repo housekeeping
- Repo is on GitHub (`hiyamrehan/Chesstor`, formerly `Chestor`) and **stays public** (team decision, 2026-11-29). Because it is public: never commit
  raw frames/video, faces, consent data, keys or the Stockfish binary. Licence is still undecided (D-6: Stockfish and python-chess are GPL; no
  `LICENSE` file yet).
- **History was rewritten twice with `git filter-repo`** (2026-11-22, 2026-11-23) to remove a committed Stockfish binary and a scratch frame.
  Verified on a fresh clone 2026-11-29: those paths appear in 0 commits, pack size 1.56 MiB. **Never push or merge from a clone made before
  2026-11-23**: it re-introduces the old history. Add files by name; do not use `git add .`.
- Still to tidy: branch `chore/untrack-stockfish` is unmerged and 2 commits ahead of `main` (delete it on GitHub, do not merge); the other
  remote branches are merged and can be deleted. Branch protection on `main` is unconfirmed.
- Cleanup PR `chore/cleanup-stray-files` (if merged, this line can go): removes root `src/Live.tsx` (an **old** copy, without the calibration
  assist), root `src/e2e.test.tsx`, root `overlay_geometry.png`, the two `SESSION_LOG_ROW*.md` fragments, and creates `docs/SESSION_LOG.md` from them.
- **Docs the repo points to that are NOT in the repo** (they exist only in the Claude Project): `docs/phases/*`, `WORK_DIVISION.md`,
  `docs/DATA_PROTOCOL.md`, `docs/REPORT_TODO.md`, `docs/DEFINITION_OF_DONE.md`. Copy them in (separate commit).
- `app/.env` (git-ignored) overrides the e2e target (BUG-021). `app/AGENTS.md` is Figma-Make boilerplate; ignore it.

## 1. Where we are, by component
| Component | State | Caveat |
|---|---|---|
| Tracker, candidates, state machine | done, **simulated only** | B4 misses the false-confirmation target under persistent errors (BUG-004) |
| Vision front-end (`vision/`) | done on synthetic images | classical classifier, calibrated at session start |
| Calibration assist (`vision/detect.py`, `POST /api/sessions/{id}/detect`) | done on synthetic images, 16 tests | **P4-T1 pulled forward**; unmeasured on real boards; `corner_drift` has no `LOST_BOARD` caller (BUG-007) |
| Evaluation harness B1-B4 | done | simulated; held-out seeds 200-207 frozen; diagnostic seeds 120-127 are now "seen" |
| Replay harness (`replay.py`, P2-T1) | merged | no real recordings exist to replay yet |
| Dataset validator + card (`dataset.py`, `docs/DATASET_CARD.md`) | merged | card has placeholder counts; no real data |
| SQLite game store with consent (`store.py`, P6-T2) | merged | not wired into the app yet |
| Tutor text (`tutor.py`, P6-T4), review speed (P6-T6) | merged | templated from engine numbers only |
| API (`api/`) | done | sessions in memory, CORS `*` (BUG-009); `/api/analyze/video` returns 501 |
| App: guest login, Live, Review | done in jsdom | never run on a real phone |
| Overlay Stages 1-3 | code complete, tests pass | never seen on a real camera or phone (BUG-014) |
| Android build | config only | never built or run on a device |
| Video analysis, analytics from stored games, accounts | not implemented | analytics = sample data (BUG-019) |
| Report | compiles | **32 `\todo{}` markers** (counted 2026-11-21; re-count, see section 6) |

### 1a. UI change 2026-11-29 (Hiyam + assistant), **not yet test-run**
Responsive app shell (fills phones, centred 640px column on wide screens), fake phone status bar removed, home tools in a plain 2x2 grid,
small text enlarged, live camera shown whole between the top bar and the coaching sheet (full-screen `cover` was tried and reverted after a real-phone test, BUG-022), landscape layout with a side panel, eye button hides all overlays,
coaching sheet collapses from its handle, eval chip hidden until there is a number. Frozen files edited at the owner's (Hiyam's) request; Huzaifa
to review `Overlay.tsx` / `projection.ts` (new optional `fit`, default unchanged) (DECISIONS #19). **Before merging run** `npm run typecheck && npm test
&& npm run build` in `app/` (new tests: `Live.test.tsx`, cover cases in `lib.test.ts` and `projection.test.ts`). Open risks: BUG-023; BUG-022 needs a re-test on the phone.

### 1b. Re-tracking for a hand-held phone, 2026-11-29 (Hiyam + assistant), BUG-007, **synthetic only**
New `src/chesstor/vision/retrack.py` (`BoardRetracker`: optical flow from a keyframe + RANSAC homography). `LiveSession` builds one at calibrate
and moves `H` and `snapshot.board.corners` with the board every frame, so the arrows follow the board. Frames where the board is not found, or
the corners moved more than 0.3 square since the last frame, get quality 0 (dropped, no state change). `snapshot.board.tracking` = {ok, moving,
lost_frames} is new (not yet typed in `api.ts`, not shown in the UI). Edits frozen `sessions.py` (owner Hiyam, DECISIONS #20). **Next:** test on a
real phone held in the hand; if frames are dropped too often, look at `moving`/`lost_frames` before touching constants; consider a UI hint
"hold still" when `tracking.moving`; decide what to do after many `lost_frames` (BUG-007 still has no `LOST_BOARD` trigger).

### 1c. First real-board runs, 2026-12-01 (Hiyam + assistant): **moves never lock in** (BUG-024, `docs/P0-T8_findings.md`)
Android app on a real phone, same Wi-Fi, one board, move d2-d3, three traced runs: no commit. Causes: the phone sends < 1 fps (`grabFrame` ~1.2 s per
frame) and the classical classifier reads empty squares as pieces from the first frame. The tracker correctly refused to commit (failure case for
the report). **Decision (DECISIONS #21): not fixed before FYP-1**; demo the simulated feed, labelled. New tooling: `CHESSTOR_TRACE_DIR` trace
(`src/chesstor/trace.py`, derived data only) + `scripts/trace_report.py`; the app now sends `capture_ms`. **FYP-2 start:** faster capture, then
change detection against the last confirmed position (Huzaifa), then re-run P0-T8.

### 1d. FYP-2 start, 2026-12-21 (Hiyam + assistant): BUG-024 fixes + piece model module, **synthetic only, not run on a phone**
Branch `fyp2/bug-024-board-fps-pieces` (3 code commits + this docs commit, delivered as `git am` patches):
1. **Square reading** (`vision/change.py`, DECISIONS #22): change detection vs the last confirmed position, on by default
   (`CHESSTOR_VISION=classical` = old path). Synthetic overhang test: classical misreads rank 3, change detection reads it right. Limit: BUG-025.
2. **Capture speed** (`app/src/capture.ts`, `Live.tsx`, `sessions._to_calibration_size`, DECISIONS #23): adaptive 800..480 px long side,
   reused canvas, capture overlapped with upload; target >= 5 fps is **unmeasured**.
3. **Piece model** (`vision/pieces.py`, `scripts/make_piece_crops.py`, `scripts/train_piece_classifier.py`, DECISIONS #24): 13 classes via
   ONNX + OpenCV DNN, opt-in `CHESSTOR_PIECE_MODEL`. **No model exists yet**: it needs dev recordings with move times (Phase 1, D1/D3).
**Checks in the assistant's sandbox** (no python-chess/FastAPI/npm packages there): `ruff check .` pass; the vision tests that do not need
move generation (`test_change.py` 9 + 1 xfail, `test_pieces.py` 10) pass against a minimal stand-in for `chess`; `capture.ts` type-checks
(`tsc --strict`, DOM lib) and all changed TS/TSX files parse (esbuild). **Not run:** full `pytest`, `npm run typecheck/test/build`, the session-level
tests, the crop and training scripts, anything on a phone. **Before merging:** run the full checks (section 2), then the phone check in BUG-024.
**Measured on Hiyam's laptop (2026-12-21 ~01:35, Windows, Python 3.12.10), first 4 commits:** `ruff check .` all passed;
`pytest --cov`: 13 failed, 220 passed, 4 skipped, 2 xfailed, coverage 92.52%; `npm test`: 129 passed, 2 skipped (incl. 10
`capture.test.ts`); `npm run typecheck` and `npm run build` failed on a missing `@capacitor/app` package (in `package.json`,
not installed locally: run `npm install` in `app/`; not caused by this branch). **Cause of the 13 failures (all "no move
committed"):** `change.py` capped a changed square at 0.6-0.7, below the tracker's `medium_confidence` 0.70, so the tracker never
counted a change. **Fixed in commit 5** (`LEAD` = 0.80, side to move and confirmed labels decide the likelier label; new
regression tests tie `LEAD` to `configs/default.yaml`).
**Measured after commit 5 (Hiyam's laptop, 2026-12-21 ~02:00):** `ruff check .` all passed; `pytest --cov`: 236 passed, 4 skipped,
2 xfailed, coverage 93.08%; after `npm install`: `npm run typecheck` clean, `npm test` 129 passed / 2 skipped, `npm run build` ok.
Warnings only: Node v24.14.0 is below what jsdom 30 asks for (^24.15.0); `npm audit` reports 10 advisories (not triaged; do not run
`npm audit fix --force` blindly). **Still synthetic only:** nothing on this branch has been run on a phone or a real board.
**Next:** (a) P0-T8 re-run on the phone with a trace (fps, `changed`, commit); (b) record dev games with move times (P1-T3/T4) and cut crops;
(c) train a first model, measure it per board; (d) BUG-026 (replay capture settings), BUG-025; (e) `LOST_BOARD` trigger (BUG-007) still open.

## 2. Measurements
### 2a. Measured 2026-11-29 on `main` 53870a6 (sandbox: Linux, Python 3.12.3, Node 22.23.5, **Stockfish NOT installed**)
- `ruff check .`: all checks passed.
- `pytest --cov=chesstor --cov-fail-under=85`: **175 passed, 4 skipped, 1 xfailed**, coverage **91.96%** (54 s). The 4 skips are the Stockfish tests;
  the 1 xfail is `test_underpromotion_to_knight_is_recognised`, a **strict** xfail documenting BUG-008. `engine.py` (52%) and `engine_service.py` (73%)
  are under-covered only because Stockfish is absent.
- `app/`: `npm run typecheck` clean; `npm test` **94 passed, 2 skipped** (the e2e, no server running); `npm run build` ok.
### 2a'. Measured 2026-11-29 on `main` 53870a6, Windows (Python 3.12.10), pytest started in a shell **without** Stockfish on PATH
- `pytest --cov=chesstor --cov-fail-under=85`: **175 passed, 4 skipped, 1 xfailed**, coverage **92.90%** (209 s). Same as the sandbox run: the 4 skips are the Stockfish tests.
- With `D:\FYP\tools\stockfish` added to PATH, `pytest -rs -q tests/test_api.py tests/test_evaluate_and_cli.py`: **23 passed, 0 skipped** (58 s). So the 4 skipped
  tests pass with Stockfish. The tests only look for `stockfish` on PATH; `CHESSTOR_STOCKFISH` is honoured by the server only.
- A **full** run with Stockfish on PATH is still pending (expected 179 passed, 1 xfailed, from 175 + 4).
### 2a''. Measured 2026-11-29 after re-tracking (Windows, Python 3.15.2 venv, Stockfish on PATH), working tree on `main` 6c0ef70 + uncommitted UI work
- `ruff check .` pass; `pytest --cov=chesstor --cov-fail-under=85`: **189 passed, 1 xfailed**, coverage **95.30%** (139 s) = 179 + 10 new in `tests/test_retrack.py`.
- `app/`: `npm run typecheck` clean; `npm test` **101 passed, 2 skipped** (e2e, no server); `npm run build` ok. This also covers the 1a UI work.
- Seen: a script that calibrates a `LiveSession` with Stockfish on PATH does not exit (the engine worker thread / process is never closed). Pre-existing,
  not caused by re-tracking; pytest itself exited normally in this run.
### 2a'''. Measured 2026-12-01 after the BUG-024 tooling (Windows, Python 3.15.2 venv, Stockfish on PATH)
- `ruff check .` pass; `pytest -v`: **192 passed, 1 xfailed** (124 s) = 189 + 3 in `tests/test_trace.py`. Coverage **not** measured in this run: a
  `--cov` run the same evening did not finish in 20 min (stopped; pytest + a Stockfish child still alive, CPU mostly idle). Probably the
  intermittent engine-not-closed hang (see 2a''); not reproduced in the plain run. Re-run with `--cov` before quoting coverage.
- `app/`: `npm run typecheck` clean; `npm test` 101 passed, 2 skipped; `npm run build` ok (after the `capture_ms` change).
### 2b. Measured 2026-11-23 on a clean Windows clone (Python 3.12.10, Node 24.14, Stockfish on PATH), `main` a4bcf9d, before test_robustness.py
- `ruff` clean; `pytest`: **167 passed, 0 skipped**, coverage **95.08%** (~3.5 min); `npm test` 94 passed + 2 skipped; typecheck and build clean.
- 175 + 4 skipped = 179 = 167 + 12 (the 12 passing tests added in `tests/test_robustness.py`). So with Stockfish expect **179 passed, 1 xfailed**,
  but that exact run has **not** been done. Re-run on Windows with Stockfish before quoting it in the report.
### 2c. Not re-run since the earlier measurements
- e2e against a live server (95 passed incl. 2 e2e on 2026-11-21 with Stockfish; 96/96 on an earlier tree). Needs the server on port 8000 because
  `app/.env` pins `VITE_API_URL=http://localhost:8000`: run `chesstor serve --port 8000`, then in `app/`:
  `$env:CHESSTOR_E2E_URL="http://127.0.0.1:8000"; npm test`.
- Regression gate (`chesstor evaluate --scenario special --games 12 --seed 103` then `scripts/check_regression.py`): PASS on 2026-11-21; not re-run.
- Everything above is **simulated or synthetic**. Nothing has run on a real board, real phone or real pieces.

## 3. NOT verified (say this out loud in the report and the defence)
Real board, real camera, real phone, real hands, other piece materials, lighting variety, phone latency/fps/battery, Android build, WebView
`getUserMedia`, browser pixel rendering of the overlay, overlay drift after the camera moves, the calibration assist on real frames, any user study.
- **One real data point (BUG-015):** a webcam pointed at a second screen gave "board found, only 46/64 squares match". The geometry was fine; the
  classical classifier failed on that picture. The `calib_debug.py --auto` grid (m = piece not seen, p = phantom, x = wrong colour) has not been
  captured, so the cause (contrast, colour, glare) is unknown. **Do not lower the 60/64 pass mark.** A physical board is the better test.

## 4. Plan status
- **Phase 0:** P0-T1..T4 done; P0-T5 done once the cleanup PR merges. **Open: P0-T6/T7/T8** (real-phone run, overlay check on a phone, one full
  real game) = the blocker. A webcam overlay check with screenshots is in progress (2026-11-29). P0-T9 (report todos), P0-T10 (supervisor: React +
  Capacitor vs Flutter, D-1; calendar, D-7), P0-T11 (licence table) open.
- **Phase 1:** tooling only (validator, dataset card). No real recordings. Protocol text exists only in the Claude Project.
- **Phase 2:** P2-T1 merged. P2-T6 simulated half done (`docs/P2-T6_findings.md`): BUG-006 is a duplicate of BUG-008 (under-promotion, not lighting);
  BUG-005's "no-mask wins" is a simulator artefact (B4 commits while the hand is still on the board). The real-data half and P2-T2..T5, T7 wait for recordings.
- **Phase 4 (early):** P4-T1 calibration assist merged, with a deliberate edit of the frozen `Live.tsx` (owner approved: Huzaifa).
- **Phase 6 (early, Madiha):** P6-T2 store, P6-T4 tutor text, P6-T6 review speed.
- **Hiyam, 27 Nov:** `tests/test_robustness.py` (+147 lines), including the strict xfail for BUG-008.

## 5. FYP-1 Final: what remains (from the 2026-11-27 planning chat; **check against the handbook before relying on it**)
The remaining deadline is the FYP-1 Final, an "integration readiness gate" needing about 60% of the committed scope, a demo that works beyond the
happy path, a poster, and a report that matches the real system. Everything in Phases 2-9 beyond what is merged is FYP-2 work.
1. Poster: **done** (reported 2026-11-29).
2. Real or webcam overlay check with screenshots (P0-T7), then, if the setup works within a day, one partial real-board run (P0-T6/T8). Say plainly in
   the demo when the feed is simulated.
3. Report: clear the 32 `\todo{}` markers (each member their own); replace the old test counts (the report still quotes 93) with measured ones;
   add the requirements traceability table (implemented / pending / descoped, with the acceptance check); close the mid-evaluation action register;
   write the AI and tool disclosure honestly (a missing disclosure scores 0); write the FYP-2 evaluation plan (`docs/EVALUATION.md` has most of it).
4. Formally revise the scope with the supervisor: video analysis, database wiring and the learned recogniser as FYP-2 items. Do not leave it silent.
5. One rehearsal of the 15-minute demo; no module owner reads from the code.
6. Report status 2026-12-06 (branch `report/fyp1-diagrams`): use-case, architecture, class, state and UC-04 sequence diagrams and
   the FYP-2 Gantt are generated from text in `report/figures/src/` (`build.ps1`, Graphviz); the four detailed use-case tables are in
   Ch. 4; Ch. 10 and the conclusion follow the supervisor-approved split. **Not compiled locally (no LaTeX here): build on Overleaf
   and upload `report/figures/`.** Still open: Ch. 9 todos (Hiyam/Huzaifa contribution and AI-use rows, repo screenshots, tags);
   tutor feedback and the game store are not yet connected to the app (Ch. 5 says so; update it when they are).
7. App polish 2026-12-06 (branch `feature/app-splash-logo-back`): the splash now splits in the middle (left half slides left,
   right half right) to reveal the login screen; new knight logo (`app/design/chesstor-logo-source.png`; icons, favicon and the
   Android launcher icons/launch screen are generated by `app/scripts/make-icons.ps1`; `app/android/` is gitignored, so re-run the
   script on each machine); the phone back button now steps back inside the app (`app/src/nav.ts`, via the new dependency
   `@capacitor/app`, MIT; **add it to the licence table in Ch. 9**). Game store wiring is left for FYP-2 (Iteration 3).
   Back button and icons **not yet checked on a real phone**.

## 6. Paperwork still owed (not yet written into the repo)
- `docs/DECISIONS.md` (last entry is #18): P4-T1 pulled forward and the frozen `Live.tsx` edit (owner approval); the history rewrite of
  2026-11-22/23; Stockfish kept out of the repo (GPL, D-6); repo stays public.
- `docs/BUGS.md`: BUG-001/003 are FIXED but need a real-device check before closing; BUG-007 is partly addressed (`corner_drift` exists, no `LOST_BOARD`
  caller); add an S3 RISK "detector unmeasured on real frames"; add S4 PROC items (Node 24 jsdom `FormData` workaround in the e2e fetch wrapper, e2e needs
  port 8000, stray files). BUG-015 stays open.
- `docs/API.md` and `docs/ARCHITECTURE.md` do not mention `POST /api/sessions/{id}/detect` or `vision/detect.py`.
- `docs/SESSION_LOG.md`: rows for the calibration assist, the screen test, the history rewrite/migration, and this hand-off rewrite.
- Re-count report todos: `grep -rno 'todo{' report/chapters | wc -l` (an earlier `grep -rn ... | wc -l` gave 29 lines, the `-o` count 32: use one method everywhere).

## 7. Pitfalls already hit (do not repeat)
- A stability window longer than N frames at the camera FPS never confirms (0.5 s vs 8 frames @15 fps). Derive windows from frame rate.
- A classifier right on every square but only ~0.65 confident on white-on-light was below the tracker's 0.70 bar, so no move was seen. When a pipeline
  "detects nothing", check confidences, not just labels.
- Simulator noise independent per frame is far too easy; persistent errors are the realistic stress test.
- jsdom has no `ResizeObserver`/layout: stub `getBoundingClientRect` and dispatch `resize`. Node 24's `fetch` does not serialise jsdom `FormData`.
- `python-chess` squares: a1=0. UI board plane: y = 8 - rank. Always go through `projection.ts` / `BOARD_CORNER_ORDER`.
- When a stage replaces something in a frozen file, search for the old thing and remove it in the same PR (the double status label).
- `git add .` committed junk before; `src/` (Python is `src/chesstor/`) is not `app/src/` (web): check with `Select-String` after copying files.
- PowerShell deletes a variable set to an empty string, so `$env:VITE_API_URL=""` does not override `app/.env`.
- Phone browsers need HTTPS for the camera (BUG-017), and an HTTPS page cannot call an `http://` API: use tunnels for both, or the Capacitor build.
- `results/` is git-ignored; `report/tables/results.tex` is committed. Long jobs: run in the foreground, chunked.
- Windows says a folder is "in use" while a terminal, editor or server has it open.

## 8. Open decisions (owner: team + supervisor)
| # | Decision | Needed by | Status |
|---|---|---|---|
| D-1 | Flutter (proposal) vs React + Capacitor (built) | now | assumed React; **get supervisor confirmation in writing** |
| D-2 | DBMS | before Phase 6 | decided in the log (#18): SQLite; confirm in the report |
| D-3 | On-device vs server inference | gate G5 | server for now; state honestly |
| D-4 | Learned recogniser type | Phase 3 | open |
| D-5 | Re-detect board automatically | Phase 4 | calibration assist exists; no mid-game re-detection |
| D-6 | Licences (Stockfish/python-chess GPL; datasets; repo `LICENSE`) | before any distribution | unverified |
| D-7 | FYP-2 calendar dates (assumed start 1 Feb 2027) | now | TBC with FYP office |

## 9. Ownership
Huzaifa: CV pipeline, board reconstruction, phone capture, overlay geometry. Hiyam: state tracking, move inference, evaluation; owns the GitHub repo.
Madiha: Stockfish/tutoring, data layer, dataset tooling, licences. Everyone: integration, testing, evaluation. Each member must be able to explain
and modify their modules in the defence. Frozen shared files (`Live.tsx`, `api.ts`, `sessions.py`, `app.py`, `App.tsx`, `index.css`): ask the owner.

## 10. Change log of this file
| Date | Who | Change |
|---|---|---|
| 2026-11-11 | (assistant draft) | rewritten for Iteration 2 |
| 2026-11-21 | Hiyam + assistant | state after P0-T4 |
| 2026-11-29 | Huzaifa + assistant | rewritten for `main` 53870a6: new modules, history rewrite, re-measured checks (2a), FYP-1 Final list, owed paperwork |
| 2026-11-29 | Hiyam + assistant | added 1a (responsive UI / full-screen camera change, untested) |
| 2026-12-06 | Hiyam + assistant | section 5 item 6: report diagrams, use-case tables, Ch. 10 rewrite |
| 2026-12-06 | Hiyam + assistant | section 5 item 7: splash split, new logo, phone back button |
| 2026-12-08 | Hiyam + assistant | calibration messages (`vision/detect.py`) shortened to a headline + 1-2 bullet points, no list of wrong squares; `white-space: pre-line` on `.calib-hint span` and `.calib-error` (frozen `index.css`, one property, asked for by the owner) |
| 2026-12-09 | Hiyam + assistant | server address set in the app (Board setup -> Server -> Change, saved in localStorage; `app/src/server.ts`, `ServerSetting.tsx`), so a new laptop IP needs no rebuild; `chesstor serve --host 0.0.0.0` prints the LAN address(es) to type. Frozen `api.ts`/`App.tsx` touched (fetch base + one component), asked for by the owner |
| 2026-12-13 | Hiyam + assistant | branch `feature/start-check-illegal-move-piece-names`: (1) calibration says what is wrong in counts ("2 pieces look missing"), also when the board passes 60/64 but is not exact (`detect.what_is_wrong`); (2) illegal-move flag in the tracker (`Tracker.illegal`, move-shaped change no legal move explains) shown as "Illegal move · put the piece back" (snapshot `illegal_move`, overlay banner, gate closed); decisions unchanged; (3) tap a square to see the piece's name (`piece_names.py`, snapshot `pieces`, `overlay/PieceTag.tsx`). King/queen swap at the start is NOT detectable without piece-type recognition (FYP-2 learned recogniser). Frozen `sessions.py`/`api.ts` touched at the owner's request, and Huzaifa's `Overlay.tsx` (tap target only). Simulated only; not tried on a real board or phone |
| 2026-12-21 | Hiyam + assistant | section 1d: BUG-024 fixes (change detection, faster capture) and the piece-model module; synthetic only, full checks not run by the assistant |
