# Dupe Hunt

`dupe-hunt` is a safety-first macOS Music.app duplicate workflow. Scanning, duplicate detection, decisions, and planning are read-only. Explicit apply commands can make playlist-only changes.

It does not delete files, modify track metadata, move media, rename media, download cloud items, or decode audio.

**New to the workflow? Read the [step-by-step usage guide](USAGE_GUIDE.md)** for a worked 50,000-track example: quick artist previews, full-library caching, playlist hunts, careful review, playlist preservation, and continuing after manual deletion.

## Requirements

- macOS with Music.app
- Python 3.11+
- Automation permission allowing your terminal app to control Music.app

On first run, macOS may prompt for Automation access. You can review or reset permissions in:

`System Settings -> Privacy & Security -> Automation`

The scanner communicates with Music.app through its local scripting interface (`osascript` / JXA) and only uses read accessors. Playlist apply/stage commands require `--apply` before they write to Music.app playlists.

## Usage

### Local browser interface

```bash
dupe-hunt gui
```

Open the printed `http://127.0.0.1:8765` address if your browser does not open automatically. Keep the terminal running. Use `--port 8766` for a different port or `--no-browser` to suppress browser launch.

The interface configures individual hunts and displays historical/new cleanup plans as master-versus-copy comparisons, with playlist additions, staging outcomes, metadata differences, and warnings. Preview is the default. Runs automatically accept the selected groups (20 by default); actual playlist writes require selecting Apply and explicitly confirming. There is no deletion feature. No external hosting or runtime dependencies are required.

Run from this project directory so it finds `reports/` and `cache/`. GUI runs are stored under `reports/gui/`; the normal staging state is shared at `reports/dupe_hunt_state.json`. Finish active hunts before closing the server terminal. The initial GUI does not provide per-group decisions, scan cancellation, or progressive scanning; use the existing CLI for those supported workflows.

### Resumable whole-library cleanup

For large libraries, build a complete cache once and review small saved batches:

```bash
dupe-hunt scan --include-cloud --output-dir cache --batch-size 100
dupe-hunt session start sessions/library-pass-1 --library-cache cache/music_scan_YYYYMMDD_HHMMSS.json --include-cloud --exclude-staged
dupe-hunt session next sessions/library-pass-1 --batch-size 20
dupe-hunt session apply sessions/library-pass-1
dupe-hunt session apply sessions/library-pass-1 --apply
dupe-hunt session status sessions/library-pass-1
```

Replace the scan placeholder with a complete current scan. Review the dry-run reports before applying; inspect staged copies manually afterward. Repeat `session next` and `session apply` for subsequent batches. Decisions persist, rejected/staged groups stay out of normal batches, and deferred groups can be revisited with `session next ... --revisit-deferred`. Pending failures can be retried or deferred using `session defer ... --group GROUP_ID`.

Sessions never delete anything. They require complete playlist memberships and do not refresh snapshots automatically. After broader library or manual playlist changes, start a new session from a refreshed full cache. See the [detailed saved-session walkthrough](USAGE_GUIDE.md#saved-sessions-clear-the-library-a-little-at-a-time).

### Individual commands

From the repository root:

```bash
python3 -m pip install -e .
dupe-hunt scan
```

If `dupe-hunt` is not found after installation, add Python's user script directory to your shell PATH:

```bash
export PATH="$HOME/Library/Python/3.12/bin:$PATH"
```

You can also run the app from the repo without changing PATH:

```bash
PYTHONPATH=src python3 -m music_deduper scan
```

## Getting Started: Beginning To End

Start with a small read-only smoke test. This confirms Music.app Automation permission works and does not scan playlists:

```bash
dupe-hunt scan --limit 25 --skip-playlists
```

Then create a reusable full-library snapshot. This can take a while, but it gives Dupe Hunt a JSON representation of your Music.app library and playlist memberships:

```bash
mkdir -p cache
dupe-hunt scan --include-cloud --output-dir cache
```

Do not use `--limit` when creating a real library cache. If Music.app times out while scanning, try a smaller batch size:

```bash
dupe-hunt scan --include-cloud --output-dir cache --batch-size 100
dupe-hunt scan --include-cloud --output-dir cache --batch-size 50
```

The cache is usable when the summary's `Tracks scanned` count matches the relevant reported count: `Tracks reported by Music.app` when using `--include-cloud`, or `Local file tracks reported by Music.app` for a local-only scan. Dupe Hunt refuses incomplete `--library-cache` files by default because partial caches can produce bogus “0 duplicates” results.

If you only care about local files, leave off `--include-cloud`:

```bash
dupe-hunt scan --output-dir cache
```

Find the newest scan JSON in `cache/`. It will look like:

```text
cache/music_scan_YYYYMMDD_HHMMSS.json
```

Now run a complete interactive hunt using that library snapshot. This scans the selected playlist live only to identify seed tracks, compares those tracks against the cached library, asks you to accept/reject duplicate groups, applies missing playlist memberships for accepted groups, and stages duplicate copies into `DupeHunt Review`:

```bash
dupe-hunt hunt --exclude-staged --include-cloud --prefer-local --allow-trailing-number-duplicates --loose-title-matching --apply-playlists --stage-review --apply --playlist "Mellow Drama" --library-cache cache/music_scan_YYYYMMDD_HHMMSS.json
```

During review:

To accept candidates without pressing `a` for each group, add `--accept-all` to `hunt`. It accepts only groups selected by your review filters and `--review-limit`, if supplied. Without a review limit it accepts all matching groups. Decisions are recorded as automatic acceptance. `--apply` is still required for playlist writes, and master/staging checks still apply. If combined with `--non-interactive`, `--accept-all` explicitly enables acceptance; `--non-interactive` alone accepts nothing.

```bash
dupe-hunt hunt --artist "Ana Torroja" --accept-all --review-limit 20 --apply-playlists --stage-review
```

This example is a dry-run. Add `--apply` to perform the requested playlist additions and staging. Automatic acceptance does not establish that recordings are identical; inspect staged copies before manual deletion. Saved `session next` reviews remain interactive.

```text
[a]ccept, [r]eject, [s]kip, [d]etails, [p]laylists, [m]etadata, [q]uit
```

What this command can modify:

- It can add the chosen master track to editable playlists where an accepted duplicate appeared.
- It can create/use the `DupeHunt Review` playlist.
- It can add accepted duplicate copies to `DupeHunt Review`.

What this command will not do:

- It will not delete tracks.
- It will not delete files.
- It will not move or rename media.
- It will not modify track metadata.
- It will not download cloud items.

After the run, inspect these reports in `reports/`:

- `duplicate_candidates_YYYYMMDD_HHMMSS_summary.txt`
- `duplicate_decisions_YYYYMMDD_HHMMSS_summary.txt`
- `cleanup_plan_YYYYMMDD_HHMMSS_summary.txt`
- `playlist_apply_YYYYMMDD_HHMMSS_summary.txt`
- `review_stage_YYYYMMDD_HHMMSS_summary.txt`

Then open Music.app and review the `DupeHunt Review` playlist manually. If you delete a track from the library in Music.app, Music.app removes that track from playlists too. Dupe Hunt leaves that final deletion decision entirely to you.

After you manually delete staged duplicates from Music.app, you can keep hunting. The most important thing is cache freshness:

- If you only deleted tracks that Dupe Hunt staged into `DupeHunt Review`, you can usually run the next hunt with the same complete library cache and keep `--exclude-staged`.
- If you deleted, moved, renamed, downloaded, or otherwise changed other library tracks, refresh the library cache before the next serious run.
- If you changed playlists manually, refresh playlist membership data before applying playlist changes.

For a quick next pass after deleting staged duplicates:

```bash
dupe-hunt hunt --playlist "Mellow Drama" --library-cache cache/music_scan_YYYYMMDD_HHMMSS.json --exclude-staged --include-cloud --prefer-local --allow-trailing-number-duplicates --loose-title-matching --apply-playlists --stage-review --apply
```

For the safest next pass after library changes, rebuild the cache first and use the newest complete cache:

```bash
dupe-hunt scan --include-cloud --output-dir cache --batch-size 100
dupe-hunt hunt --playlist "Mellow Drama" --library-cache cache/music_scan_YYYYMMDD_HHMMSS.json --exclude-staged --include-cloud --prefer-local --allow-trailing-number-duplicates --loose-title-matching --apply-playlists --stage-review --apply
```

For the next run, reuse the same cache and keep `--exclude-staged`. Dupe Hunt records staged tracks in `reports/dupe_hunt_state.json`, so already-staged duplicate copies are ignored:

```bash
dupe-hunt hunt --playlist "Another Playlist" --library-cache cache/music_scan_YYYYMMDD_HHMMSS.json --exclude-staged --include-cloud --prefer-local --allow-trailing-number-duplicates --loose-title-matching --apply-playlists --stage-review --apply
```

Refresh the library snapshot whenever your Music.app library has changed enough that the cache may be stale:

```bash
dupe-hunt scan --include-cloud --output-dir cache
```

For artist-based cleanup instead of playlist-seeded cleanup:

```bash
dupe-hunt hunt --artist "Ana Torroja" --include-cloud --prefer-local --allow-trailing-number-duplicates --loose-title-matching --apply-playlists --stage-review --apply
```

Add `--clean-history` when you want a clean `reports/` folder for a run. Selected cache files are preserved:

```bash
dupe-hunt hunt --playlist "Mellow Drama" --library-cache cache/music_scan_YYYYMMDD_HHMMSS.json --exclude-staged --include-cloud --prefer-local --allow-trailing-number-duplicates --loose-title-matching --apply-playlists --stage-review --apply --clean-history
```

The guided workflow is the easiest way to go from scan to duplicate report to manual decisions to cleanup plan verification:

```bash
dupe-hunt hunt --artist "Counting Crows" --allow-different-albums
```

To start a hunt with a clean report folder, add `--clean-history`. It removes only generated Dupe Hunt reports from `--output-dir`, leaving files such as `.gitkeep` or unrelated notes alone:

```bash
dupe-hunt hunt --artist "Counting Crows" --allow-different-albums --clean-history
```

Playlist membership scanning can be slow on large libraries. After you have one recent full scan that includes playlists, Dupe Hunt automatically reuses the newest usable `music_scan_*.json` from `--output-dir` for `hunt` and fresh `duplicates` runs. It still scans current track metadata fresh, but it skips live playlist scanning and attaches playlist memberships from the cached scan:

```bash
dupe-hunt scan
dupe-hunt hunt --artist "Ana Torroja"
```

Automatic playlist-cache selection rejects incomplete playlist coverage, missing membership IDs, and playlist warnings. Write-enabled hunts without an explicit library or playlist cache collect live playlist memberships instead of automatically selecting a cache. This prevents an old single-playlist scan from silently supplying memberships for an artist cleanup.

The combined hunt skips staging for groups with failed or skipped playlist additions. Staging also skips groups explicitly blocked because playlist memberships were not captured. Inspect reports before manual deletion; standalone staging does not inspect previous playlist-apply results.

To force a specific cache file, use `--playlist-cache`:

```bash
dupe-hunt hunt --artist "Ana Torroja" --playlist-cache reports/music_scan_YYYYMMDD_HHMMSS.json
```

To select the newest eligible playlist cache without typing a filename, including for write-enabled hunts:

Add `--allow-incomplete-playlist-cache` alongside `--use-latest-playlist-cache` to explicitly reuse the newest readable cache with playlist records despite membership/coverage errors. The terminal lists the overridden problems; unknown memberships cannot be preserved. This does not bypass library-cache or staging safety checks. DupeHunt review playlists (the exact name `DupeHunt Review` and names beginning `DupeHunt Review - `) are excluded from per-playlist completeness checks and master playlist migrations.

When a candidate cache is rejected, the terminal lists its filename and reasons, including problematic playlist names/IDs, Music.app scan errors, and missing membership counts. This diagnostic output respects `--quiet`.

```bash
dupe-hunt hunt --artist "Another Artist" --use-latest-playlist-cache --include-cloud --exclude-staged --apply-playlists --stage-review --apply
```

This searches `--output-dir` (default `reports/`), selecting by file modification time, and prints the selected path and scan-report age. It rejects incomplete playlist caches, but cannot verify that memberships are still current. A newer report may itself contain older cached memberships. If no eligible cache exists, a fresh hunt collects live memberships; with `--library-cache`, it stops instead of silently using that snapshot's memberships. Do not combine this option with an explicit playlist cache, disabled automatic caching, or skipped/metadata-only playlist scanning.

To force live playlist scanning during a hunt even when a cache exists, use `--no-auto-playlist-cache`:

```bash
dupe-hunt hunt --artist "Ana Torroja" --no-auto-playlist-cache
```

This is useful when you are tuning duplicate matching and do not need playlist memberships to be perfectly current. The generated scan summary records the cache file used. If `--clean-history` is enabled, the selected cache JSON is preserved. Do not use a stale playlist cache for final playlist migration if you recently changed playlists in Music.app.

For the fastest repeated playlist hunts, create a reusable full-library scan snapshot and use it as the comparison library:

```bash
dupe-hunt scan --include-cloud --output-dir cache
dupe-hunt hunt --playlist "Mellow Drama" --library-cache cache/music_scan_YYYYMMDD_HHMMSS.json --include-cloud --prefer-local --allow-trailing-number-duplicates --loose-title-matching
```

With `--library-cache`, Dupe Hunt scans the selected playlist live only to identify the seed tracks, then compares those tracks against the cached library snapshot. The cache JSON is treated as immutable audit evidence; Dupe Hunt does not remove tracks from it.

When duplicate copies are staged into the review playlist with `--stage-review --apply`, Dupe Hunt records those staged persistent IDs in `reports/dupe_hunt_state.json`. Add `--exclude-staged` to future hunts to ignore copies already staged for review:

```bash
dupe-hunt hunt --playlist "Mellow Drama" --library-cache cache/music_scan_YYYYMMDD_HHMMSS.json --exclude-staged --include-cloud --prefer-local --allow-trailing-number-duplicates --loose-title-matching --apply-playlists --stage-review --apply
```

Use `--state-file PATH` if you want a different state file. Add `--no-record-state` if you want staging to leave no state record. If `--clean-history` is enabled, the selected `--library-cache` and selected playlist cache are preserved.

To use one Music.app playlist as the starting point for duplicate hunting, use `--playlist`. The name must match exactly. For `hunt` and `duplicates`, Dupe Hunt scans the playlist to identify seed tracks, then scans the library and reports duplicate groups where at least one copy is from that playlist:

```bash
dupe-hunt duplicates --playlist "80's Drinks" --loose-title-matching
dupe-hunt hunt --playlist "80's Drinks" --loose-title-matching
```

With a playlist seed, `--limit` limits how many playlist tracks are used as seeds. It does not limit the library comparison scan, because that would miss duplicates elsewhere in the library.

By default this captures membership in the selected playlist only, not every playlist in the library. If you want playlist-seeded duplicate detection while still using a previous full-library playlist membership snapshot, combine it with `--playlist-cache`:

```bash
dupe-hunt hunt --playlist "80's Drinks" --playlist-cache reports/music_scan_YYYYMMDD_HHMMSS.json
```

For example:

```bash
dupe-hunt hunt --allow-different-albums --include-cloud --skip-playlists --artist="Quarterflash"
```

For the full safe workflow in one command, review each duplicate interactively, apply missing playlist memberships for accepted groups, and stage the duplicate copies into `DupeHunt Review`:

```bash
dupe-hunt hunt --artist "Quarterflash" --allow-different-albums --include-cloud --apply-playlists --stage-review --apply
```

This still does not delete anything. The only Music.app writes are playlist additions requested by `--apply-playlists` and `--stage-review`, and they only happen when `--apply` is present. Leave off `--apply` to generate dry-run reports for the same end-to-end workflow.

By default, duplicate detection verifies that the recommended master has a local file path that exists on disk. If the highest-quality candidate has a stale/missing path, Dupe Hunt moves down to the next candidate whose file exists. If no candidate file can be verified, the group is reported with no master and later cleanup/staging is blocked for that group.

`hunt` scans, writes the normal scan report, runs duplicate detection, writes the normal duplicate candidate report, prompts for each group, writes the decision report, writes the decision-gated cleanup plan, then verifies the plan against the captured scan snapshot. If requested, it then writes playlist apply and review stage reports:

```text
[a]ccept, [r]eject, [s]kip, [d]etails, [p]laylists, [m]etadata, [q]uit
```

Use `--non-interactive` to write the scan, duplicate, decision, cleanup plan, and verification reports without prompting.

For a quick smoke test:

```bash
dupe-hunt scan --limit 25 --skip-playlists
dupe-hunt scan --limit 25 --playlist-limit 5
dupe-hunt scan --artist "Counting Crows" --skip-playlists
dupe-hunt duplicates --artist "Counting Crows" --allow-different-albums
```

By default, scans ignore non-local/cloud/shared/subscription tracks and read from Music.app's local `fileTracks` collection. To include everything Music.app exposes, use:

```bash
dupe-hunt scan --include-cloud
```

To scan one artist from the local library, use `--artist`. It matches `artist` or `album artist` exactly, ignoring case:

```bash
dupe-hunt scan --artist "Counting Crows"
```

Useful scan options:

- `--skip-playlists`: scan track metadata only. This does not read playlist metadata and does not attach playlist memberships to tracks, so the scan is faster but is not sufficient for future playlist-safe cleanup planning.
- `--playlist-metadata-only`: read playlist records without reading each playlist's track memberships.
- `--playlist-limit N`: scan only the first `N` playlists, useful for smoke tests.

Playlist note: Music.app can report playlist folders as playlists whose `tracks` include items from child playlists. Dupe Hunt scans playlist records for audit, but it does not attach folder playlists to tracks as memberships. Cleanup planning only targets normal editable user playlists: not folder playlists, not smart playlists, and not system/library playlists such as Library, Music, or Recently Added.

Reports are written to `reports/` by default:

- `music_scan_YYYYMMDD_HHMMSS.json`
- `music_scan_YYYYMMDD_HHMMSS_summary.txt`
- `duplicate_candidates_YYYYMMDD_HHMMSS.json`
- `duplicate_candidates_YYYYMMDD_HHMMSS_summary.txt`
- `duplicate_decisions_YYYYMMDD_HHMMSS.json`
- `duplicate_decisions_YYYYMMDD_HHMMSS_summary.txt`
- `cleanup_plan_YYYYMMDD_HHMMSS.json`
- `cleanup_plan_YYYYMMDD_HHMMSS_summary.txt`
- `plan_verification_YYYYMMDD_HHMMSS.json`
- `plan_verification_YYYYMMDD_HHMMSS_summary.txt`
- `playlist_apply_YYYYMMDD_HHMMSS.json`
- `playlist_apply_YYYYMMDD_HHMMSS_summary.txt`
- `review_stage_YYYYMMDD_HHMMSS.json`
- `review_stage_YYYYMMDD_HHMMSS_summary.txt`

## Duplicate Candidates

Phase 2 duplicate detection is still read-only. It can analyze an existing scan:

```bash
dupe-hunt duplicates --input reports/music_scan_YYYYMMDD_HHMMSS.json
```

Or run a fresh read-only scan first:

```bash
dupe-hunt duplicates --artist "Counting Crows"
```

Candidate groups are deliberately conservative:

- `high`: same normalized name, artist/album artist, album, and duration

The default duration tolerance is `3` seconds. This catches common encoder/import padding differences while still avoiding large edit/version mismatches. You can tighten or loosen it explicitly:

```bash
dupe-hunt duplicates --artist "Ana Torroja" --duration-tolerance 2
dupe-hunt duplicates --artist "Ana Torroja" --duration-tolerance 4
```

Tracks from different albums are not identified as duplicates by default.

To allow duplicate candidates across different albums, add `--allow-different-albums`:

```bash
dupe-hunt duplicates --artist "Counting Crows" --allow-different-albums
```

This is intentionally more aggressive. Cross-album groups are labeled with lower-confidence values such as `cross-album-high`, include the albums in the report key, and carry a warning that the tracks came from different albums.

Title matching normalizes common parenthetical featured-artist markers. For example, `Corazones (con Miguel Bosé)` and `Corazones (feat. Miguel Bosé)` are treated as the same title key.

Title matching also ignores obvious leading track/disc prefixes. For example, `02 Veinte mariposas` and `1-02 Veinte Mariposas` are treated as the same title key. This is conservative: non-padded numeric titles such as `99 Luftballons` are not stripped.

Matching is diacritic-insensitive, so `Bosé`, `Bosé`, and `Bose` normalize together. It also ignores common audio filename extensions at the end of title text, such as `.mp3` or `.m4a`, in case a track title was imported from a filename.

For a more aggressive review pass, add `--loose-title-matching`. This removes parenthetical/bracketed title qualifiers before matching, so titles such as `No Me Canso` and `No me canso (Inédito)` can be grouped when the artist, album, and duration are close enough. Review these carefully because alternate edits, remasters, live versions, and radio edits can be legitimate different tracks.

```bash
dupe-hunt duplicates --artist "Ana Torroja" --loose-title-matching
dupe-hunt hunt --artist "Ana Torroja" --loose-title-matching
```

Some libraries contain duplicate-looking names with a trailing copy number, such as `Lesson 201 1` and `Lesson 201 2`. This is not enabled by default because trailing numbers can also mean legitimate parts. To opt into this same-album rule:

```bash
dupe-hunt duplicates --artist "Radio Lingua Network" --allow-trailing-number-duplicates
```

To apply the trailing-number rule across albums too, use both opt-in flags:

```bash
dupe-hunt duplicates --artist "Radio Lingua Network" --allow-trailing-number-duplicates --allow-different-albums
```

The duplicate report recommends a master copy for review only. It prefers likely lossless formats, then AAC/M4A, then MP3/MPEG, with bitrate, sample rate, file size, local path availability, favorite status, and rating used as secondary signals. By default, the recommended master must also have a local file path that exists on disk.

By default, duplicate analysis prefers local file tracks when choosing the recommended master. To include cloud tracks in a fresh duplicate scan and prefer the cloud/non-local copy when candidates are otherwise comparable, use:

```bash
dupe-hunt duplicates --artist "Counting Crows" --include-cloud --prefer-cloud
```

Because master file verification is on by default, cloud/non-local tracks without a verifiable file path will not be selected as the master unless you explicitly add `--no-verify-master-files`.

You can also analyze an existing scan that already included cloud tracks:

```bash
dupe-hunt duplicates --input reports/music_scan_YYYYMMDD_HHMMSS.json --prefer-cloud
```

Use `--prefer-local` to make the default explicit. The `--prefer-cloud` and `--prefer-local` options only affect duplicate master recommendation; they do not modify the library.

Review a duplicate candidate report in the terminal:

```bash
dupe-hunt review reports/duplicate_candidates_YYYYMMDD_HHMMSS.json
dupe-hunt review reports/duplicate_candidates_YYYYMMDD_HHMMSS.json --group trailing-number-12
dupe-hunt review reports/duplicate_candidates_YYYYMMDD_HHMMSS.json --only-warnings
dupe-hunt review reports/duplicate_candidates_YYYYMMDD_HHMMSS.json --confidence high --limit 20
dupe-hunt review reports/duplicate_candidates_YYYYMMDD_HHMMSS.json --confidence cross-album-high
dupe-hunt review reports/duplicate_candidates_YYYYMMDD_HHMMSS.json --has-playlists
dupe-hunt review reports/duplicate_candidates_YYYYMMDD_HHMMSS.json --missing-location
dupe-hunt review reports/duplicate_candidates_YYYYMMDD_HHMMSS.json --cloud
dupe-hunt review reports/duplicate_candidates_YYYYMMDD_HHMMSS.json --search "Round Here"
dupe-hunt review reports/duplicate_candidates_YYYYMMDD_HHMMSS.json --format markdown
dupe-hunt review reports/duplicate_candidates_YYYYMMDD_HHMMSS.json --format csv
```

Review filters can be combined. `--confidence` can be repeated or comma-separated. In `hunt`, the same filters are available before the interactive prompts; use `--review-limit` instead of `--limit` because `hunt --limit` controls scan size:

```bash
dupe-hunt hunt --artist "Counting Crows" --allow-different-albums --confidence cross-album-high --review-limit 10
```

Record manual decisions after review:

```bash
dupe-hunt decide reports/duplicate_candidates_YYYYMMDD_HHMMSS.json --accept high-1
dupe-hunt decide reports/duplicate_candidates_YYYYMMDD_HHMMSS.json --accept high-1 --reject cross-album-high-2
dupe-hunt decide reports/duplicate_candidates_YYYYMMDD_HHMMSS.json --accept high-1,trailing-number-4 --note "reviewed manually"
```

The decision command writes a separate read-only audit file. It validates group IDs against the duplicate report, records accepted/rejected/unresolved groups, and exits with code `2` if any group ID is invalid or both accepted and rejected.

Build a read-only cleanup plan from a duplicate candidate report:

```bash
dupe-hunt plan reports/duplicate_candidates_YYYYMMDD_HHMMSS.json
```

After recording decisions, use the decision report as a gate:

```bash
dupe-hunt plan reports/duplicate_candidates_YYYYMMDD_HHMMSS.json --decisions reports/duplicate_decisions_YYYYMMDD_HHMMSS.json
```

When `--decisions` is provided, only accepted groups are included in the plan. Rejected and unresolved groups are excluded. The plan summary records the decision file, accepted/rejected/unresolved counts, and warnings if the decision file does not appear to match the duplicate report.

To test playlist-safe replacement planning, make sure the scan captured playlist memberships. Do not use `--skip-playlists` for this test:

```bash
dupe-hunt hunt --artist "Counting Crows" --allow-different-albums
dupe-hunt plan reports/duplicate_candidates_YYYYMMDD_HHMMSS.json --decisions reports/duplicate_decisions_YYYYMMDD_HHMMSS.json
```

In the cleanup plan summary, inspect `Required editable playlist memberships before any future removal`. These are the editable playlists where the recommended master would need to be added before a duplicate copy could ever be removed.

The plan does not delete anything. It records the recommended master, copies that would eventually be removable, playlist migrations needed before removal, metadata worth preserving, and blockers such as missing playlist memberships, missing backup verification, and the fact that duplicate removal is not implemented.

## Playlist Apply

The first write-capable operation is playlist-only. It can add the recommended master track to playlists where an accepted duplicate copy appears but the master is missing.

Dry-run is the default:

```bash
dupe-hunt apply-playlists reports/cleanup_plan_YYYYMMDD_HHMMSS.json
```

To actually add the missing playlist memberships in Music.app, use the explicit apply flag:

```bash
dupe-hunt apply-playlists reports/cleanup_plan_YYYYMMDD_HHMMSS.json --apply
```

This command does not delete tracks, move files, change metadata, download cloud items, or decode audio. It writes a playlist apply JSON/text report for every attempted or skipped action.

## Review Staging

**Shared-file protection:** when different entries in the cleanup plan point to the same physical file, duplicate copies are automatically staged into **`DupeHunt Review - Shared File - Keep File`** instead of the ordinary review playlist. Matching and playlist preservation otherwise work as usual. With a custom `--playlist-name`, the special playlist uses that name plus ` - Shared File - Keep File`. No extra flag is needed; writes still require `--apply`.

For these entries, remove only the unwanted library entry and choose **Keep File** if Music.app offers the choice. Never move the shared media file to the Bin/Trash. Cancel if the consequence is unclear. Reports mark shared-file actions and record the actual destination playlist in staging history.

Detection compares paths, resolved symbolic links, and filesystem identity (including hard links), without reading audio. It checks entries captured in the cleanup plan, so it cannot guarantee that no other library entry outside that plan shares a file. Existing entries in older review playlists are not removed or relocated; inspect those manually before deletion.

After playlist memberships have been handled, you can stage the duplicate copies in a Music.app playlist for final manual review. This does not delete anything. It adds the copies that the cleanup plan marks as duplicate copies to a playlist named `DupeHunt Review` by default.

Dry-run is the default:

```bash
dupe-hunt stage-review reports/cleanup_plan_YYYYMMDD_HHMMSS.json
```

To actually create/use the review playlist and add the duplicate copies:

```bash
dupe-hunt stage-review reports/cleanup_plan_YYYYMMDD_HHMMSS.json --apply
```

Use a different playlist name with:

```bash
dupe-hunt stage-review reports/cleanup_plan_YYYYMMDD_HHMMSS.json --playlist-name "DupeHunt Review - Quarterflash" --apply
```

The command checks whether each track is already present in the review playlist before adding it, so repeated runs should not create repeated entries. It does not delete tracks, move files, change metadata, download cloud items, or decode audio. Final removal remains a manual Music.app decision.

## Phase 1 Scope

Collected for local file tracks when Music.app exposes it:

- persistent ID
- database ID and AppleScript object ID
- name, artist, album, album artist, composer, genre, grouping, work
- year, track/disc counts and numbers
- duration, time string, size
- bit rate, sample rate
- track class, media kind, kind text, cloud status
- file location for local `fileTrack` items
- date added, modification/release/play/skip dates
- play count, skip count, rating, rating kind
- favorite/disliked states for tracks and albums
- comments and selected sorting fields
- playlist metadata
- playlist memberships by track persistent ID/database ID

Not exposed by the Music.app scripting dictionary on this machine:

- audio bit depth
- a normalized codec field separate from Music.app's `kind` text
- detailed download/local availability beyond `cloud status`, track class, and whether a file location is available

## Safety Notes

Phase 1 deliberately contains no write operations. The Music.app integration layer does not call scripting commands such as `add`, `delete`, `duplicate`, `download`, `move`, `refresh`, or setters.

Cloud-only/subscription/shared tracks are ignored by default. If `--include-cloud` is used, those tracks may not expose a file path; they are then scanned with `location = null` and a warning is recorded instead of aborting the scan. The older `--include-non-local` flag is still accepted as a compatibility alias.

## Project Layout

```text
src/music_deduper/
  __init__.py
  __main__.py
  cli.py
  models.py
  music_client.py
  scanner.py
  report.py
tests/
reports/
```
-Added playlist and artistsupport and warning messages
