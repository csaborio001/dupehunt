# Dupe Hunt Codex Context

Last updated by Codex: 2026-09-15.

## Update: 2026-10-27

Latest explicit user instruction overrides earlier inferred roles for Baby: keep `15 Baby, I Love You 1.mp3` (ID `0E9FCDD8DA3BB5F6`), treat unsuffixed file (ID `0F02B5EBE491C025`) as copy, preserve Heavy Covers membership. Direct AppleScript attempt to add the requested keeper to Heavy Covers (`F18F238951B71CA0`, subscriptionPlaylist) was denied by Music.app with -54 File permission error. Do not claim it was migrated. Planner now records a preservation blocker when a copy has a subscription membership absent from master; staging respects that blocker. Editable replacement playlist is a possible workaround but has NOT been created or approved. Tests: 114 passed, 13 subtests passed.

Later live recheck (including independent AppleScript) found DupeHunt Review had reverted to keeper `0F02B5EBE491C025`; the prior immediate verification did not establish stable membership. Cause remains unknown; do not describe staging as fully resolved. Full live membership read found copy `0E9FCDD8DA3BB5F6` only in Library/Music, Recently Added and `Latest` (`D2F8AE4EC9389ED7`, smart=true). Keeper was in Heavy Covers under Verify (subscriptionPlaylist). A corrective attempt to add keeper to Latest was rejected by Music with File permission error; Latest is smart and cannot accept manual additions. ID-based playlist writes now explicitly reject noneditable destinations. No entries were deleted or removed. Retain both tracks pending staging investigation.

Resolved live `-1728` staging failure: Music.app throws when bulk-reading `playlist.tracks.persistentID()` on an empty playlist. `verifiedMembership` now checks track count first. Regression mocks reproduce that empty-collection error. A user-authorized live retry added only Baby copy `0E9FCDD8DA3BB5F6`; an independent read verified its ` 1.mp3` path in DupeHunt Review and keeper `0F02B5EBE491C025` with unsuffixed path in Heavy Covers. Repair staging report saved beside the original GUI plan; staging state left unchanged. I Wanna Be Sedated was not retried. Restart the GUI server to load this fix. Tests: 113 passed, 13 subtests passed.

Live read-only inspection subsequently contradicted the Baby staging report: `DupeHunt Review` and `Heavy Covers` both contained the designated master `0F02B5EBE491C025` (unsuffixed filename), while the report claimed copy `0E9FCDD8DA3BB5F6` (filename ending ` 1.mp3`) had been staged. Both library IDs currently resolve correctly; the historical cause was not reproduced. Playlist-write scripts now materialize a unique track lookup, verify its ID, and verify destination membership after adding it; an absent requested ID reports failure. Regression simulations cover adding the wrong entry for both write paths. No corrective live writes or staging-state edits were performed; reconcile this old report/state before retrying the affected group. Verification: 113 tests and 13 subtests passed.

Investigated `reports/gui/8ada4a36344440e1b3eccf5a8c37d2e9`: `Baby, I Love You` copy `0E9FCDD8DA3BB5F6` was staged while its cached memberships were empty. Master `0F02B5EBE491C025` had memberships, so the old group-level check allowed staging and proposed zero migrations. Planner now blocks staging when any duplicate copy has no captured memberships, even when the master has them. This deliberately holds ambiguous copies for refreshed playlist data. The original playlist still needs confirmation from the user; no corrective Music.app writes were performed during this investigation.

The older sections below are historical. Current source and `ReadMe.md` / `USAGE_GUIDE.md` now include a local browser GUI (`dupe-hunt gui`), resumable `session` commands, `hunt --accept-all`, playlist completeness checks, and shared-file staging protection. Consult those files before relying on older implementation descriptions or test counts.

The GUI discovers scan caches recursively under `cache/` and `reports/`, including its own `reports/gui/<run>/` output. Scoped scan labels are taken from companion summaries; backend library-cache validation remains authoritative. Restart an existing GUI server after code updates.

The October 26 UTC Ramones GUI run scanned 21 local tracks (20 on `Greates Hits`, one on a Gilmore Girls compilation) and found zero groups with default same-album matching. Two `I Wanna Be Sedated` entries differ by about two seconds but have different albums and album-artist keys (`Gilmore Girls` versus track artist `The Ramones`). Current duplicate matching prefers album artist, so enabling cross-album matching alone will not resolve that pair. A safe matching policy for compilation credits remains an open issue; no artist matching rules were changed in this update.

## 1. Project Overview

Dupe Hunt is a safety-first Python CLI utility for macOS Music.app duplicate cleanup. The installed command is `dupe-hunt`; the Python package is still `music_deduper`.

The application scans Music.app metadata through local `osascript` / JavaScript for Automation, finds likely duplicate tracks, recommends a master copy, plans playlist-safe cleanup, can add missing playlist memberships, and can stage duplicate copies into a Music.app playlist named `DupeHunt Review`.

Deletion is intentionally not implemented. Final removal is manual in Music.app.

## 2. Source-Of-Truth Hierarchy

Use this priority order when facts conflict:

1. Current source code under `src/music_deduper/`.
2. Tests under `tests/`, especially when they describe expected safety behavior.
3. `pyproject.toml` for package name, entry point, Python version, and test configuration.
4. `ReadMe.md` for user-facing workflows and safety documentation.
5. Generated JSON reports in `reports/` and `cache/` for historical run facts only.
6. `fuckup/` is an old copied/restored project tree from a prior recovery incident; do not treat it as active source.
7. Chat history is lower priority than files, except for recent user intent not yet reflected in code/docs.

`pyproject.toml` points at `ReadMe.md`; `rg --files` shows only `ReadMe.md` as the tracked README. On this macOS volume, `README.md` may appear equivalent due case-insensitive filesystem behavior.

## 3. Current State / Already Done

Implemented CLI commands:

- `dupe-hunt scan`
- `dupe-hunt duplicates`
- `dupe-hunt review`
- `dupe-hunt decide`
- `dupe-hunt plan`
- `dupe-hunt apply-playlists`
- `dupe-hunt stage-review`
- `dupe-hunt hunt`

Current behavior:

- Scans Music.app track metadata and playlist memberships.
- Ignores cloud/non-local tracks by default; `--include-cloud` includes all Music.app tracks exposed by scripting.
- Duplicate detection is same-album by default.
- `--allow-different-albums` enables cross-album matching.
- `--allow-trailing-number-duplicates` handles titles that only differ by trailing copy numbers.
- `--loose-title-matching` removes parenthetical/bracketed qualifiers for more aggressive title matching.
- Matching normalizes case, accents/diacritics, common feature markers, audio filename extensions, and leading track/disc prefixes.
- Duration tolerance defaults to 3 seconds.
- Master selection considers format family, lossless markers, AAC/MP3 markers, bitrate, sample rate, file size, local/cloud preference, favorite status, rating, and file path availability.
- By default, the recommended master must have an existing local file path on disk. `--no-verify-master-files` disables that.
- Playlist folders are scanned for audit but not treated as editable track memberships.
- Cleanup planning records playlist migrations and metadata preservation candidates.
- `apply-playlists --apply` and `hunt --apply-playlists --apply` can add the recommended master to missing editable playlists.
- `stage-review --apply` and `hunt --stage-review --apply` can add duplicate copies to a review playlist.
- `reports/dupe_hunt_state.json` records successfully staged duplicates; `--exclude-staged` filters them from future duplicate detection.
- Full library cache support exists via `--library-cache`.
- Partial/scoped/timed-out library caches are rejected by default; `--allow-partial-library-cache` is only for deliberate testing.
- Scanner retries slow/timed-out track batches by splitting them into smaller chunks.

Tests currently pass: `python3 -m pytest` reported 80 passing tests on 2026-09-15.

## 4. Key Decisions And Constraints

User-confirmed decisions:

- The app must be called `dupe-hunt`, not `music-deduper`.
- Safety is the highest priority.
- No deletion should be implemented without explicit future approval.
- The app should be dry-run-first.
- The user wants one command for the normal workflow; `hunt` is that command.
- The user wants duplicate copies staged into `DupeHunt Review` rather than deleted by the app.
- The user then manually decides whether to delete those staged tracks from Music.app.
- For playlist mode, the desired behavior is: for every song in the selected playlist, search the whole library for duplicates of it. It is not enough to find duplicates where both copies are inside the selected playlist.
- Same-album duplicate matching should be the default. Cross-album matching must be opt-in.
- Cloud inclusion should be optional via `--include-cloud`; master choice can prefer local or cloud with `--prefer-local` / `--prefer-cloud`.
- The user does not want backup verification added as a required implemented feature right now, though cleanup plans still include a global blocker saying backup has not been verified.

Hard safety constraints:

- Do not delete Music.app tracks.
- Do not delete media files.
- Do not move or rename files.
- Do not modify track metadata.
- Do not download cloud items.
- Do not decode/read audio files; use Music.app metadata only.
- Playlist writes require explicit `--apply`.

## 5. Important Files

- `pyproject.toml`: package metadata. Project name is `dupe-hunt`; entry point is `dupe-hunt = "music_deduper.cli:main"`; Python `>=3.11`; no runtime dependencies.
- `ReadMe.md`: user-facing documentation and workflows.
- `src/music_deduper/cli.py`: command definitions, validation, report orchestration, cache handling, `hunt` workflow.
- `src/music_deduper/music_client.py`: Music.app JXA/osascript bridge. Read methods plus narrow playlist-add write methods.
- `src/music_deduper/scanner.py`: scanner, playlist scoping, cached playlist membership attachment, batch splitting retry logic.
- `src/music_deduper/models.py`: dataclasses for tracks, playlists, scan reports, duplicate reports, cleanup plans, apply/stage reports, decisions.
- `src/music_deduper/duplicate_detector.py`: duplicate grouping and normalization logic.
- `src/music_deduper/quality.py`: quality scoring and local/cloud helpers.
- `src/music_deduper/planner.py`: cleanup plan builder, playlist migration detection, metadata preservation candidates, global blockers.
- `src/music_deduper/playlist_applier.py`: builds/applies missing playlist membership actions.
- `src/music_deduper/review_stager.py`: builds/applies review playlist staging actions.
- `src/music_deduper/state.py`: mutable state file support for staged duplicate persistent IDs.
- `src/music_deduper/playlist_rules.py`: editable playlist and playlist folder rules.
- `tests/`: regression coverage for scanner, duplicate detection, CLI, planner, apply/stage behavior, reports, review, decisions, verification.
- `reports/`: generated reports. Treat as historical output, not source code.
- `cache/`: generated scan caches. Large JSON files are intentionally untracked.
- `fuckup/`: older recovered copy of source tree; ignore unless explicitly doing forensic recovery.

## 6. External Dependencies / Accounts / Services / Tools

Runtime dependencies:

- macOS with Music.app.
- `/usr/bin/osascript` with JavaScript for Automation.
- Terminal/iTerm/VS Code/etc. must have macOS Automation permission to control Music.app.
- Python 3.11+.
- `pytest` for tests.

No external web API, Apple Music web API, credentials, OAuth tokens, cloud service keys, or third-party accounts are used by the current app.

Permissions:

- macOS may prompt for Automation access on first Music.app scripting use.
- Permission can be checked/reset in `System Settings -> Privacy & Security -> Automation`.

## 7. Commands / Setup / Workflows

Install from repo:

```bash
python3 -m pip install -e .
```

If `dupe-hunt` is not found:

```bash
export PATH="$HOME/Library/Python/3.12/bin:$PATH"
```

Run from repo without installing:

```bash
PYTHONPATH=src python3 -m music_deduper scan
```

Smoke test:

```bash
dupe-hunt scan --limit 25 --skip-playlists
```

Build a full cache, cloud included:

```bash
mkdir -p cache
dupe-hunt scan --include-cloud --output-dir cache --batch-size 100
```

Build a local-only cache:

```bash
dupe-hunt scan --output-dir cache --batch-size 100
```

A real cache should not use `--limit`. For `--include-cloud`, `Tracks scanned` in the summary must match `Tracks reported by Music.app`. For local-only, it must match `Local file tracks reported by Music.app`.

One-command playlist hunt:

```bash
dupe-hunt hunt --exclude-staged --include-cloud --prefer-local --allow-trailing-number-duplicates --loose-title-matching --apply-playlists --stage-review --apply --playlist "Mellow Drama" --library-cache cache/music_scan_YYYYMMDD_HHMMSS.json
```

Artist hunt:

```bash
dupe-hunt hunt --artist "Ana Torroja" --include-cloud --prefer-local --allow-trailing-number-duplicates --loose-title-matching --apply-playlists --stage-review --apply
```

After manually deleting staged duplicates from Music.app:

- If only staged duplicate tracks were deleted, reuse the same complete cache and keep `--exclude-staged`.
- If broader library contents changed, rebuild the library cache.
- If playlists changed manually, refresh playlist membership data before applying playlist changes.

Clean generated report history:

```bash
dupe-hunt hunt ... --clean-history
```

Run tests:

```bash
python3 -m pytest
```

## 8. Open Questions, Risks, And TODOs

Open questions / risks:

- The latest known full cache, `cache/music_scan_20260907_074527.json`, was complete for Music.app 1.6.5 with 55,107 tracks on 2026-09-07. A later smoke scan on 2026-09-14 reported Music.app 1.7 with 84,253 tracks and 59,345 local file tracks, so the September 7 full cache is likely stale.
- The user said on 2026-09-15 that duplicates had been staged to a playlist and manually deleted. That manual deletion is not verifiable from repo files.
- `reports/dupe_hunt_state.json` records 47 staged duplicate persistent IDs from 2026-09-07. If user manually deleted additional tracks not recorded there, `--exclude-staged` will not filter those stale cache entries.
- `reports/music_scan_20260914_225432.json` is only a 25-track local smoke scan, not a usable full cache.
- Generated reports contain many track warnings/location errors when cloud items have missing locations. This is expected with `--include-cloud`, but future agents should distinguish expected cloud missing paths from true local file path failures.
- Some review staging was skipped because groups had no verified master track; the app should continue to block/stage carefully in these cases.
- `review_stage_20260907_083246` had 1 failed action; inspect that report before assuming all accepted duplicates were staged.

TODO ideas:

- Add a first-class cache repair/resume command instead of ad hoc repair scripts.
- Improve reporting around stale caches when Music.app reported counts change substantially.
- Consider a clearer distinction between library cache and playlist membership cache in CLI output.
- Consider a GUI later, after the engine remains stable.
- Future destructive deletion remains explicitly out of scope unless the user gives a new approval and a full safety design is completed.

## 9. Guidance For Future Agents

- Read `ReadMe.md`, `pyproject.toml`, then `src/music_deduper/cli.py` first.
- Treat safety constraints as project requirements, not suggestions.
- Do not implement deletion or metadata mutation without explicit user approval in that future session.
- Be careful with generated report/cache files. They are evidence from a specific Music.app state and can go stale.
- Prefer `rg` / `rg --files` for search.
- Use `apply_patch` for manual file edits.
- Do not revert unrelated dirty worktree changes.
- Run `python3 -m pytest` after code changes.
- If testing live Music.app access, prefer read-only commands first. Avoid `--apply` unless the user explicitly wants playlist changes.
- If using `--library-cache`, make sure it is complete and current. The known complete-but-likely-stale cache is `cache/music_scan_20260907_074527.json`.
- Do not use these bad/partial caches for real hunts:
  - `cache/music_scan_20260906_111725.json`: 107 / 55,107 tracks, 110 warnings.
  - `cache/music_scan_20260907_025743.json`: 54,707 / 55,107 tracks, 4 timeout warnings.

## 10. Recent Conversation Context Not Obvious From Files

- The user originally requested a macOS Music.app dedupe tool with dry-run-first architecture and detailed audit reports.
- The user asked to ignore non-local/cloud files by default and make cloud inclusion optional.
- The user wanted the app renamed from `music-deduper` to `dupe-hunt`.
- The user wanted the flow streamlined into one interactive command instead of running scan/duplicates/review/plan/apply/stage separately.
- The user wanted duplicate detection scoped so playlist mode searches the entire library for duplicates of songs in the chosen playlist.
- The user asked for loose title matching after missed examples like `Corazones (con Miguel Bosé)` vs `Corazones (feat. Miguel Bosé)` and leading disc/track prefixes like `02 Veinte mariposas` vs `1-02 Veinte Mariposas`.
- A confusing zero-duplicate result was diagnosed as a bad partial library cache. That led to validation that rejects partial/scoped/timed-out library caches and scanner retry splitting for slow batches.
- On 2026-09-07, a repaired complete cache was created: `cache/music_scan_20260907_074527.json`.
- A non-interactive Mellow Drama test with the repaired cache found 207 duplicate groups and 247 extra copies.
- An interactive run accepted 207 Mellow Drama groups and generated `cleanup_plan_20260907_082003.json`.
- Playlist apply later reported 9 applied playlist membership additions.
- Review staging later reported 414 actions, 47 applied, 366 skipped, and 1 failed; state recorded 47 staged IDs.
- On 2026-09-15, the user said the duplicates were placed on a playlist and manually deleted, then asked how to find more duplicates. Guidance: use the usual hunt with `--exclude-staged`, but rebuild the full library cache if the Music.app library changed beyond those staged deletions.
