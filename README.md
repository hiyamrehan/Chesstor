# Chesstor (FYP F26-064)

A phone camera watches a **physical chess game**, keeps a trusted digital copy of the position, and shows Stockfish coaching over the camera view.

**Contribution:** *state integrity under visual uncertainty*. A visual change is committed to the trusted game state only if it is stable over a window
of frames **and** explained by a legal move sequence that beats every alternative by a margin; a hand over the board is treated as missing evidence, not
"empty". Board recognition and Stockfish are established work and are **not** claimed as novel.

> **Status (2026-11-29):** everything here has been verified on **simulated or synthetic** data only. Nothing has been run on a real board, real
> phone or real pieces yet. See `HANDOFF.md` section 3 for the full "not verified" list.

## Quick start
```bash
pip install -e ".[dev]"
ruff check .
pytest --cov=chesstor --cov-fail-under=85        # Stockfish tests are skipped unless `stockfish` is on PATH
chesstor evaluate --scenario special --games 18 --seed 203      # B1-B4 ablation on simulated streams
python scripts/results_to_latex.py results report/tables/results.tex
```

Run the app against the real API:
```bash
chesstor serve --port 8000                       # needs Stockfish on PATH or CHESSTOR_STOCKFISH=<path to binary>
cd app && npm install && npm run dev             # dev server; copy app/.env.example to app/.env first
```
Phone browsers only allow the camera on HTTPS (or `localhost`), so a phone needs HTTPS access to **both** the app and the API, or the Capacitor build
(`app/README.md`). Stockfish is **not** part of this repository (GPL; install it separately).

Frontend checks: `cd app && npm run typecheck && npm test && npm run build`. The e2e tests need a running server (`docs/TESTING.md`).

## Start here
`CONTEXT.md` (the project), `HANDOFF.md` (state and next steps), `AGENTS.md` (rules for AI assistants), `docs/` (details; index in `docs/README.md`),
`docs/BUGS.md` (defect register).

## Layout
| Path | Owner | What |
|---|---|---|
| `src/chesstor/vision/` | Huzaifa | rectification, square extraction, classical occupancy classifier, occlusion mask, board auto-detection and tap refinement (`detect.py`), synthetic renderer |
| `src/chesstor/tracker.py`, `candidates.py`, `observation.py`, `config.py` | Hiyam | state machine, temporal buffer, legal-hypothesis scoring, thresholds |
| `src/chesstor/evaluate.py`, `simulate.py`, `replay.py` | Hiyam | baselines B1-B4 and ablations, simulated streams, replay of recorded games |
| `src/chesstor/engine.py`, `tutor.py`, `api/analysis.py` | Madiha | Stockfish wrapper, templated feedback text, PGN review |
| `src/chesstor/store.py`, `dataset.py` | Madiha | SQLite game store with consent, real-data recording validator |
| `src/chesstor/api/` | shared | FastAPI service the app talks to |
| `app/` | shared | React 19 + Vite + Tailwind app and the AR overlay (`app/src/overlay/`); Capacitor config for Android |
| `scripts/`, `.github/workflows/` | shared | report-table generation, regression gate, calibration debugging, CI/CD |
| `configs/default.yaml` | Hiyam | frozen tracker thresholds |
| `report/`, `docs/` | all | FYP-1 report (LaTeX) and documentation |

## Honesty note
Results from `chesstor evaluate` are on **simulated** observation streams (debugging and stress evidence only).
Thresholds in `configs/default.yaml` were tuned on dev seeds 110-113 and frozen; reported results use seeds 200-207. Seeds 120-127 were used for
diagnosis (`docs/P2-T6_findings.md`) and must not be reused as a test set. Do not retune after looking at held-out results.
The classical classifier has no training: it is calibrated from the starting position and is the expected weak link on real boards.

## Licence and data
No `LICENSE` file yet (decision D-6: Stockfish and python-chess are GPL). Real recordings, frames, consent data and engine binaries never go into git.
