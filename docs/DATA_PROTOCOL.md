# Real-data collection protocol (Phase 1)

Owner: Madiha. Status: **ready to use except the points marked [pending supervisor]**, which wait for the
supervisor's answer on the consent form (asked in the group chat on 2026-11-30; see `docs/DECISIONS.md` #21).
**Do not record anyone until those points are answered and the consent form is signed.**

## 1. Principles
- Record only what is needed: the board, pieces and hands from the phone's board view. **No faces.** No audio.
- Consent before recording, in writing, with the right to withdraw and have the recording deleted.
- Raw video/frames are **never** committed to git, never pasted into chats/LLM prompts, never uploaded to third-party services
  without consent. Derived data (FEN, move lists, per-square labels, metrics) may be stored.
- Split by **board and session**. Held-out boards (D2) and the final held-out set stay sealed until their phase.

## 2. Storage and retention [pending supervisor]
Proposed (the team's default until the supervisor answers):
- Raw data lives in `data/<dataset>/<REC-id>/` on **one** team member's laptop, in an encrypted folder, plus one copy on an
  encrypted external disk. No public cloud. `data/` is git-ignored (`data/.gitignore`) and the validator fails if a recording is tracked.
- Retention: until the FYP-2 final evaluation, then raw video is deleted; derived data (FEN, moves, metrics) stays.
- Minimum age 18+. Deletion requests are accepted until data collection ends; the person's recordings are deleted within 7 days.
- The mapping from participant to `consent_id` and pseudonym (`P01`, ...) is kept in one file held by one member, **outside the repository**.

## 3. Datasets
| Id | What | Split rule |
|---|---|---|
| D1 | Full games, development boards | `dev` (tuning) |
| D2 | Games on **new boards only** (glass, wood, plastic/travel) | `heldout` or `final`; never `dev` |
| D3 | Short clips for specific moves and conditions | `dev` |
| D4 | Disturbance clips (hand hover, camera nudge, ...) | `dev`; a clip may have no game |

A board used in `dev` must not appear in `heldout` or `final` (the validator checks this).

## 4. Naming and metadata
Recording ID: `REC-<board>-<yyyymmdd>-<nn>` (e.g. `REC-wood1-20261201-03`); the folder name must equal `rec_id`.
Folder contents: `meta.json`, `moves.txt`, `move_times.csv`, and the frame source (`video_file` or `frames_dir`).

```json
{
  "rec_id": "REC-wood1-20261201-03", "dataset": "D1", "split": "dev",
  "board": {"name": "wood1", "material": "wood"},
  "lighting": "normal", "angle_deg": 45,
  "player_ids": ["P01", "P02"], "consent_id": "C-001",
  "start_position": "standard",
  "final_fen": "r1bqkbnr/1ppp1ppp/p1n5/1B2p3/4P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 0 4",
  "moves_file": "moves.txt", "move_times_file": "move_times.csv",
  "video_file": "game.mp4", "fps": 30,
  "calibration": {"time_s": 0.5, "corners": [[0.12, 0.08], [0.88, 0.08], [0.9, 0.92], [0.1, 0.92]]},
  "notes": ""
}
```

| Key | Rule |
|---|---|
| `rec_id`, `dataset`, `split` | required; dataset D1-D4; split dev, heldout or final |
| `board.name`, `board.material` | required; material is wood, plastic, glass or other |
| `lighting` | required; bright, normal, dim, glare or mixed |
| `angle_deg` | recommended (warning if missing); used for the coverage counts |
| `player_ids` | required; non-empty list of pseudonymous ids |
| `consent_id` | required; no recording without consent |
| `start_position` | required; `standard`, or `custom` with `start_fen` |
| `final_fen` | recommended; the validator replays the moves and compares the board part |
| `moves_file`, `move_times_file` | required (D4 clips may have no game) |
| `video_file` **or** `frames_dir` | for replay; **not both**; the file or folder must exist |
| `fps` | positive number; **required** with `frames_dir` |
| `calibration.time_s` | seconds into the clip of the still used for calibration (start position visible) |
| `calibration.corners` | four `[x, y]` pairs normalised to 0..1, in the order a8, h8, h1, a1 |
| `disturbances`, `notes`, `camera`, `pieces` | optional free fields |

Without `calibration.corners` a replay needs `--auto-corners`, which is unmeasured on real boards (see `docs/REPLAY.md`).

`moves.txt`: one SAN move per line (PGN movetext is tolerated). `move_times.csv`: header `ply,san,time_placed_s`, the time the
piece lands, matching the latency definition in `docs/EVALUATION.md`.

## 5. Capture setup
Phone on a stand, fixed resolution/fps, auto-exposure notes recorded; the whole board and all four corners visible.
Record the start position for at least one second before the first move (this is the calibration still). Do not move the phone
after calibration unless the clip is a camera-nudge disturbance.

## 6. Coverage matrix (target; the counts come from `python scripts/validate_dataset.py data --summary`)
| Factor | Levels |
|---|---|
| Board material | wood, plastic, glass, (travel/magnetic) |
| Pieces | standard Staunton plastic, wooden, glass/similar colours |
| Lighting | normal, dim, glare/window, mixed |
| Angle | top-down, about 30, about 45 degrees |
| Players | beginner, intermediate, strong; at least 2 skin tones; sleeves and bare hands |
| Moves | normal, capture, castling both wings, en passant, promotion (including an under-promotion), illegal physical move and correction |
| Disturbances (D4) | hand hover 3 s, hand over a piece, two hands, camera nudge, board bumped, piece fallen, pause |

Target size for Phase 1: at least 20 full games on at least 3 boards, plus the disturbance clips.

## 7. Ground truth
A second person records the moves live, or the player uses a tap tool. Afterwards the validator replays the list in python-chess:
it must be legal and end in `final_fen`. Disagreements are fixed from the video and logged in `notes`.

## 8. Consent
Every participant reads and signs the participant information and consent form (purpose; what is recorded, board and hands, no faces;
storage and retention; who sees it; use of derived data in the report; voluntary, withdraw any time, deletion on request; contact;
signature and date). The form's team-only box carries the `consent_id` written into `meta.json`. The wording of the storage, retention,
age and deletion lines follows section 2 once the supervisor has answered.

## 9. Validator (P1-T7)
`python scripts/validate_dataset.py data` exits 1 if any of these hold:
metadata missing or invalid; `consent_id` missing; moves illegal; `final_fen` does not match the replayed board; D2 marked `dev`;
a board appears in both `dev` and `heldout`/`final`; duplicate `rec_id`; both `video_file` and `frames_dir`, a missing frame source
file, bad `fps` or bad `calibration`; or a recording folder is tracked by git. Run it before every commit and after every session.
