# Chesstor (FYP F26-064)

A phone camera watches a **physical chess game**, keeps a trusted digital copy of the position, and shows Stockfish coaching over the camera view.

**Contribution:** _state integrity under visual uncertainty_. A visual change is committed to the trusted game state only if it is stable over a window
of frames **and** explained by a legal move sequence that beats every alternative by a margin; a hand over the board is treated as missing evidence, not
"empty". Board recognition and Stockfish are established work and are **not** claimed as novel.

> **Status (2026-12-06, tag `v1.0.0-fyp1-final`):** the results in `docs/EVALUATION.md` are on **simulated** data. The Android app has been built and
> run on one real phone with one real board: the board locked and advice was shown, but no move was confirmed (BUG-024, `docs/P0-T8_findings.md`).
> See `HANDOFF.md` section 3 for the full "not verified" list.

## Quick start

```bash
pip install -e ".[dev]"
ruff check .
pytest --cov=chesstor --cov-fail-under=85        # Stockfish tests are skipped unless `stockfish` is on PATH
chesstor evaluate --scenario special --games 18 --seed 203      # B1-B4 ablation on simulated streams
python scripts/results_to_latex.py results report/tables/results.tex
```

## Run it

The Live screen uses **one camera per session** (laptop webcam, phone camera, or the built-in simulated demo feed). Stockfish must be installed
separately and on PATH (or `CHESSTOR_STOCKFISH=<path to the binary>` for the server). All commands below run from the repo root unless stated.

### A. Laptop (web UI; laptop webcam or demo feed)

```bash
chesstor serve --host 0.0.0.0 --port 8000        # terminal 1: API
cd app && cp .env.example .env && npm install    # first time only (Windows: copy .env.example .env)
npm run dev                                      # terminal 2: UI on http://localhost:8443 (proxies /api -> :8000)
```

Server switches (environment variables): `CHESSTOR_VISION=classical` reads squares frame by frame as before 2026-12-21 (default `change`:
changes against the last confirmed position, BUG-024); `CHESSTOR_PIECE_MODEL=models/pieces.onnx` uses a trained piece model
(`scripts/train_piece_classifier.py`; none ships with the repo); `CHESSTOR_TRACE_DIR=traces` writes a derived-data trace per session.

`localhost` counts as a secure context, so the laptop camera works over plain http. The simulated demo feed needs no camera.

### B. Phone browser (camera works only over HTTPS): one tunnel

The server can serve the app and the API from one port, so one HTTPS tunnel is enough.

```powershell
# Windows PowerShell. VITE_API_URL must be EMPTY for this build (same origin): move a local app\.env out of the way.
cd app
if (Test-Path .env) { Rename-Item .env .env.laptop }
npm run build
if (Test-Path .env.laptop) { Rename-Item .env.laptop .env }
cd ..
chesstor serve --port 8000 --static app/dist     # terminal 1: app + API on :8000
winget install Cloudflare.cloudflared            # first time; reopen the terminal afterwards
cloudflared tunnel --url http://localhost:8000   # terminal 2: prints https://<random>.trycloudflare.com
```

Open the printed URL on the phone, allow the camera, tap the four board corners. (Do not set `$env:VITE_API_URL=""`: PowerShell deletes an empty
variable, so `.env` still applies.) While the tunnel runs, anyone with the URL can reach your server: close it when done, and keep faces out of frame.
Rebuild (`npm run build`) after any UI change; the server serves the last build.

### C. Android app (Capacitor)

Steps and troubleshooting are in `app/README.md` ("Phone app"). Short version (first two app commands once per clone):

```powershell
chesstor serve --host 0.0.0.0 --port 8000   # laptop, same Wi-Fi as the phone
cd app
npx cap add android                         # first time only
node scripts/android-prepare.mjs            # first time only: camera permission
npm run cap:phone                           # builds with .env.phone (set VITE_API_URL to the laptop's IPv4), opens Android Studio
```

Built and run on one Android phone so far (see the status note above).

Frontend checks: `cd app && npm run typecheck && npm test && npm run build`. The e2e tests need a running server (`docs/TESTING.md`).

## Start here

`CONTEXT.md` (the project), `HANDOFF.md` (state and next steps), `AGENTS.md` (rules for AI assistants), `docs/` (details; index in `docs/README.md`),
`docs/BUGS.md` (defect register).

## Layout

| Path                                                                      | Owner   | What                                                                                                                                                        |
| ------------------------------------------------------------------------- | ------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `src/chesstor/vision/`                                                    | Huzaifa | rectification, square extraction, classical occupancy classifier, occlusion mask, board auto-detection and tap refinement (`detect.py`), synthetic renderer |
| `src/chesstor/tracker.py`, `candidates.py`, `observation.py`, `config.py` | Hiyam   | state machine, temporal buffer, legal-hypothesis scoring, thresholds                                                                                        |
| `src/chesstor/evaluate.py`, `simulate.py`, `replay.py`                    | Hiyam   | baselines B1-B4 and ablations, simulated streams, replay of recorded games                                                                                  |
| `src/chesstor/engine.py`, `tutor.py`, `api/analysis.py`                   | Madiha  | Stockfish wrapper, templated feedback text, PGN review                                                                                                      |
| `src/chesstor/store.py`, `dataset.py`                                     | Madiha  | SQLite game store with consent, real-data recording validator                                                                                               |
| `src/chesstor/api/`                                                       | shared  | FastAPI service the app talks to                                                                                                                            |
| `app/`                                                                    | shared  | React 19 + Vite + Tailwind app and the AR overlay (`app/src/overlay/`); Capacitor config for Android                                                        |
| `scripts/`, `.github/workflows/`                                          | shared  | report-table generation, regression gate, calibration debugging, CI/CD                                                                                      |
| `configs/default.yaml`                                                    | Hiyam   | frozen tracker thresholds                                                                                                                                   |
| `report/`, `docs/`                                                        | all     | FYP-1 report (LaTeX) and documentation                                                                                                                      |

## Honesty note

Results from `chesstor evaluate` are on **simulated** observation streams (debugging and stress evidence only).
Thresholds in `configs/default.yaml` were tuned on dev seeds 110-113 and frozen; reported results use seeds 200-207. Seeds 120-127 were used for
diagnosis (`docs/P2-T6_findings.md`) and must not be reused as a test set. Do not retune after looking at held-out results.
The classical classifier has no training: it is calibrated from the starting position and is the expected weak link on real boards.

## Licence and data

No `LICENSE` file yet (decision D-6: Stockfish and python-chess are GPL). Real recordings, frames, consent data and engine binaries never go into git.
