# Dupe Hunt: a careful, step-by-step usage guide

This guide assumes a Music.app library of roughly **50,000 tracks**, with some duplicates, and walks through how I would tackle it: start with an artist you know, learn how the recommendations work, build one reusable library snapshot, then work through playlists in small batches.

**The normal cycle is: find candidates → review → plan → preserve playlist memberships → stage copies → inspect them in Music.app → optionally delete manually → continue.**

Dupe Hunt does not delete anything from Music.app or your media folders. It can add tracks to playlists when explicitly given `--apply`. Your final manual deletion is the irreversible part of this workflow; a recommendation or a successful staging report is not proof that a track is safe to delete.

## Contents

**Prefer a visual interface? See [Using the local browser interface](#using-the-local-browser-interface).**

**For a very large library, start with [Saved sessions: clear the library a little at a time](#saved-sessions-clear-the-library-a-little-at-a-time).** This is the recommended resumable workflow. The artist/playlist walkthrough below remains useful for individual hunts.

1. [Understand what is being kept and removed](#1-understand-what-is-being-kept-and-removed)
2. [Prepare the session](#2-prepare-the-session)
3. [Start fast with one artist](#3-start-fast-with-one-artist)
4. [Review a small artist batch with playlist information](#4-review-a-small-artist-batch-with-playlist-information)
5. [Read the reports before applying anything](#5-read-the-reports-before-applying-anything)
6. [Preserve playlists, then stage the copies](#6-preserve-playlists-then-stage-the-copies)
7. [Inspect the review playlist before manual deletion](#7-inspect-the-review-playlist-before-manual-deletion)
8. [Build the full reusable cache](#8-build-the-full-reusable-cache)
9. [Move on to playlists](#9-move-on-to-playlists)
10. [Continue after deleting staged copies](#10-continue-after-deleting-staged-copies)
11. [Broaden the matching gradually](#11-broaden-the-matching-gradually)
12. [Use the one-command workflow once comfortable](#12-use-the-one-command-workflow-once-comfortable)
13. [Troubleshooting and stopping rules](#13-troubleshooting-and-stopping-rules)
14. [A practical campaign for 50,000 tracks](#14-a-practical-campaign-for-50000-tracks)

## Using the local browser interface

Start it from the project directory:

```bash
dupe-hunt gui
```

Your browser opens a local address, normally `http://127.0.0.1:8765`. The Python engine and your reports stay on your Mac. Keep the terminal open while using the interface. If the browser does not open, copy the printed URL yourself. `dupe-hunt gui --port 8766` selects another port; `--no-browser` prints the URL without launching a browser.

### Configure a hunt

1. Choose artist, playlist seeds, or the whole library. Enter the exact artist/playlist name for scoped searches.
2. Optionally select a library cache and/or playlist cache. Available scan files come from `cache/` and `reports/`. A library cache must be complete. Explicit playlist caches reuse their data as-is, including missing memberships; inspect warnings and choose a current snapshot.
3. Choose cloud inclusion and master preference. Local preference and master-file verification are the defaults. To allow cloud-only masters, select both cloud preference and the option permitting unverified local files. This disables local-path verification generally, not only for cloud entries.
4. Expand matching options if needed. Same-album matching and a three-second tolerance remain the defaults.
5. Set the maximum groups (default 20; zero means all). Every selected group is accepted automatically. For interactive per-group decisions, use CLI `hunt` or saved sessions instead.
6. Choose whether to prepare master playlist additions and copy staging. Use a unique review playlist name if your library has two review playlists with the same name.

### Preview, then inspect replacements

The cache selectors include scans saved inside `reports/gui/<run>/` as well as `cache/` and `reports/`. Use Refresh after a scan completes. Artist/playlist-scoped reports are labelled as scoped scans: they can supply captured playlist data, but cannot be used as complete library caches. An artist hunt does not create a full-library snapshot; create that with `dupe-hunt scan --include-cloud --output-dir cache --batch-size 100`.

Artist names must match exactly: `The Ramones` and `Ramones` are separate searches. Matching currently prefers album artist over track artist, so compilation credits can prevent a pair from matching even with different-album matching enabled. Investigate the captured artist and album-artist fields when broadening options still yields no candidates.

Leave **Apply playlist changes** unchecked and click **Preview hunt**. The progress panel displays engine output and errors while the hunt runs in the background. When it finishes, the new run appears in the results selector.

Each group shows the recommended **Keep** track beside its **Duplicate copy** entries, including album, format, quality-related metadata, IDs, and local paths. The action list shows proposed/applied master additions and copy staging, along with failures and shared-file warnings. Expand the details for metadata preservation candidates, planned memberships, and blockers. Search filters the displayed results; it does not change the accepted groups or execute anything.

Select older reports from the run selector to inspect prior outcomes. Displayed actions are matched to their source cleanup plan; multiple attempts can appear for the same plan. The original CLI reports remain available.

### Apply deliberately

To perform a hunt with playlist writes, select **Apply playlist changes**, check the explicit acceptance/write confirmation, and click **Run & apply playlists**. This starts a new hunt with the form's current settings; it does not execute the historical report currently selected on the right. For applying an exact earlier plan, use the separate CLI apply/stage commands.

Inspect action statuses after the run. A group appearing in the visual comparison is a recommendation, not proof that playlist changes or staging succeeded. “Keep” does not guarantee audio playback. The app still never deletes tracks, files, or metadata; final removal remains manual in Music.app.

The interface allows one hunt at a time. Reports persist under `reports/gui/`, and successful staging uses the normal `reports/dupe_hunt_state.json`. You can close the browser while a hunt runs and reconnect while the server remains active. Finish active hunts before stopping the server terminal. There is no GUI cancellation/resume control, full-cache creation screen, or progressive scanning in this first version. Create full caches using the scan commands below.

## Saved sessions: clear the library a little at a time

A saved session finds candidates across the complete cached library once, then lets you review a small number of **duplicate groups** per sitting. All copies in a group stay together. A song near the start of the library can be matched to its copy near the end; reviewing the first 100 library entries in isolation would miss that.

Sessions remember accepted, rejected, deferred, unreviewed, and successfully staged groups. They do not delete tracks or files. Their aim is to help you steadily deal with the candidates in a huge library, not to certify that every possible duplicate recording has been found.

### Step 1: create a complete, current snapshot

```bash
dupe-hunt scan --include-cloud --output-dir cache --batch-size 100
```

Allow the full scan to finish. Check track counts and playlist warnings as described in Section 8. Do not use `--limit`, artist/playlist filters, or skipped playlists. Sessions require complete playlist membership coverage and reject incomplete caches with reasons, including problematic playlists. Resolve collection errors before beginning a session; the partial Quarterflash artist reports are not full-library caches.

If you want local tracks only, omit `--include-cloud` here and in the next command.

### Step 2: create a named session once

```bash
dupe-hunt session start sessions/library-pass-1 \
  --library-cache cache/music_scan_YYYYMMDD_HHMMSS.json \
  --include-cloud --exclude-staged --prefer-local
```

Replace the timestamp with your actual complete scan filename. Choose a new directory name; an existing directory is never overwritten. The session stores the complete candidate report, the source cache path/date, matching settings, the absolute staging-state path, and subsequent progress. It does not rescan Music.app to create candidates.

The default matching is conservative and same-album. Start there. Matching settings are fixed for the session; after finishing a pass, create another named session with options such as `--allow-trailing-number-duplicates`, `--loose-title-matching`, or `--allow-different-albums` if you want to investigate broader matches. Those matches still require manual judgment.

`--exclude-staged` filters previously recorded staged copies when the session is created. Within the session, saved group status tracks subsequent progress. There is no need to add the flag to each resume command.

### Step 3: review up to 20 groups

```bash
dupe-hunt session next sessions/library-pass-1 --batch-size 20
```

Use 5 or 10 for your first sitting if you prefer. This limits review groups, not the comparison library. The normal `d`, `p`, and `m` commands show details, playlists, and metadata.

| Decision     | What the session remembers                                                       |
| ------------ | -------------------------------------------------------------------------------- |
| `a`          | Accepted, awaiting playlist application and staging.                             |
| `r`          | Rejected; excluded from later normal batches in this session.                    |
| `s` or Enter | Deferred; excluded from normal batches until explicitly revisited.               |
| `q`          | Stop review; the current group remains available and prior decisions stay saved. |

Every completed decision is saved immediately. If you quit or interrupt review, previously saved decisions remain. **This command makes no Music.app writes**, even for accepted groups. The next command handles those explicitly.

### Step 4: preview the accepted batch

```bash
dupe-hunt session apply sessions/library-pass-1
```

Without `--apply`, this generates a cleanup plan and dry-run playlist/staging reports in a unique directory under `sessions/library-pass-1/batches/`. Inspect the printed report directory, especially proposed masters, playlist additions, metadata differences, and skipped actions. Dry-running does not mark the batch staged or advance past pending accepted groups.

### Step 5: preserve playlists and stage the accepted copies

```bash
dupe-hunt session apply sessions/library-pass-1 --apply
```

This rechecks that master files exist, adds masters to missing captured editable playlists, then stages duplicate copies. Groups with failed/skipped playlist additions or missing master files are held out of staging. Successfully staged groups become `staged`; failed groups remain `accepted` for retry. Partial staging is recorded in the usual staging-state file.

Ordinary copies go to `DupeHunt Review`. Detected shared-file copies go to `DupeHunt Review - Shared File - Keep File`. The existing shared-file detection limitations still apply: it checks entries in the batch plan, not unrelated entries throughout the live library.

Read the reports after every application. Success is recorded per group only when all its staging actions succeeded or were already present. A dry-run or failed action is never treated as completed cleanup.

### Step 6: inspect in Music.app and decide on manual deletion

Follow Section 7. Confirm the master and playlist additions, resolve metadata differences, and inspect the copies. For shared-file entries, retain the physical file. **Staged means placed in a review playlist; it does not mean deleted or safe to delete without inspection.**

Do not delete partially staged/failed groups until their preservation problems are resolved. If a write run is interrupted, inspect its reports and Music.app before retrying or deleting anything: a write may have occurred before its result was saved. The program cannot provide an atomic transaction across Music.app and the session file.

### Step 7: resume next time

```bash
dupe-hunt session status sessions/library-pass-1
dupe-hunt session next sessions/library-pass-1 --batch-size 20
```

Continue the same review → preview → apply → manual inspection cycle. Successfully staged and rejected groups do not reappear in normal batches. No full-library scan is repeated by these commands. Finish the pending accepted batch before reviewing another one; this keeps outstanding work manageable.

You can quit the terminal between steps. Keep the entire session directory and the staging-state file. The session uses a lock to prevent two processes modifying that same session at once; work on one cleanup session at a time rather than applying overlapping sessions concurrently.

### Handling a blocked group without stopping your campaign

`session status` prints pending accepted group IDs. Fix transient problems and rerun `session apply --apply`, or defer a troublesome group:

```bash
dupe-hunt session defer sessions/library-pass-1 --group high-3
```

Replace `high-3` with the actual pending group ID. Deferring does not undo playlist additions or remove partially staged copies. Leave such copies in the library until you have resolved the problem. Once no accepted groups remain pending, normal review can continue.

To return specifically to deferred groups:

```bash
dupe-hunt session next sessions/library-pass-1 --revisit-deferred --batch-size 10
```

Rejected groups stay rejected in this session; a new session can reconsider them. Reports from previous sessions are not automatically imported as rejection decisions.

### When to refresh or start a new session

The session's candidates and memberships are a **fixed snapshot**. Resume normally after deleting only successfully recorded staged copies and after the playlist additions made by that session. Do not change its source JSON or hand-edit its progress to reconcile a changed library.

If you import other tracks, remove other entries, change metadata/file locations, or manually edit playlists, create a new complete cache and a new session. Automatic reconciliation of old decisions with a refreshed snapshot is not implemented. Preserve the old session for audit; `--exclude-staged` can carry the shared staged-ID exclusions into the new session, but old rejections/deferred decisions are not transferred.

No unreviewed groups remaining means you have worked through this candidate set. Check deferred and pending groups too. For more aggressive matching, start a separately named pass and review the new candidates carefully. This is how to progress through a huge library without treating thousands of recommendations as one bulk-deletion job.

## 1. Understand what is being kept and removed

Suppose one song appears three times in Music.app:

| Track | Example information                                     | Proposed role       |
| ----- | ------------------------------------------------------- | ------------------- |
| A     | Local lossless file; verified path                      | Master to keep      |
| B     | Lower-quality local copy; belongs to a driving playlist | Duplicate candidate |
| C     | Another copy; belongs to a dinner playlist              | Duplicate candidate |

If you accept this group, Dupe Hunt can add **A** to the driving and dinner playlists where needed, then add **B and C** to `DupeHunt Review`. Adding B and C to the review playlist does not move their files or remove them from their existing playlists.

You inspect B and C before deciding whether to delete them yourself. A should remain in the library and in the relevant editable playlists.

### What the recommendation means

Matching uses Music.app metadata: normalized title, artist, album, and duration. Default matching stays within the same album, with a three-second duration tolerance. Quality recommendations use format and other metadata, with an existing local file path required for the master by default.

**The program does not listen to or compare the audio.** Two similarly named tracks can still be different recordings. An existing path does not prove a file plays correctly. Listen yourself when unsure, especially for live recordings, remasters, alternate edits, and damaged files.

### What is preserved automatically

Playlist application adds the master to missing **editable user playlists** captured by the scan. It does not promise to preserve playlist order, smart-playlist results, or every aspect of Music.app's library organization. Folders and system playlists are not editable membership targets.

Ratings, favorites, comments, play counts, and other metadata differences may be reported, but **Dupe Hunt does not transfer them**. If the copy has information you want to keep, resolve that manually or leave the group alone.

## 2. Prepare the session

Run commands from this repository directory. Relative paths such as `reports/dupe_hunt_state.json` depend on your current directory; keep using the same directory across sessions.

Before manually deleting anything, have a recoverable backup of the Music library and relevant media. A JSON scan records metadata; it is **not a backup of the songs**. Dupe Hunt does not verify backups for you, and there is no backup-verification setup step in the CLI.

Connect drives holding your music and let Music.app settle before scanning. Avoid importing, reorganizing, or deleting tracks while a scan or cleanup batch is running.

**Install, if necessary:**

```bash
python3 -m pip install -e .
```

**Check that the command is available:**

```bash
dupe-hunt --help
```

If it is not on your PATH, use the repository invocation instead. Replace `dupe-hunt` in any command below with `PYTHONPATH=src python3 -m music_deduper`:

```bash
PYTHONPATH=src python3 -m music_deduper --help
```

**Run a tiny read-only connection test:**

```bash
dupe-hunt scan --limit 25 --skip-playlists
```

Allow the terminal application to control Music.app if macOS requests Automation permission. Check the resulting summary for errors.

This deliberately scans only 25 tracks and skips playlists. **Never use this report as your full library cache or as the basis for playlist-preserving cleanup.**

### Local tracks or cloud tracks?

The examples begin with local tracks, which are the default. “50,000 files” and “50,000 Music.app entries” can be different totals if cloud entries are present.

Use `--include-cloud` when you want cloud/shared/subscription entries included. It does not download them. Use it consistently when creating the full cache and running hunts that should consider those entries. A local-only cache cannot gain cloud entries merely by adding `--include-cloud` to a later hunt.

Keep default master-file verification enabled. `--prefer-cloud` does not override the requirement for a verifiable master file.

## 3. Start fast with one artist

Choose an artist whose albums and recordings you recognize. That makes incorrect matches easier to spot.

**Fast artist preview — reads metadata, skips playlist work, writes reports:**

```bash
dupe-hunt duplicates \
  --artist "Ana Torroja" \
  --skip-playlists \
  --exclude-staged \
  --prefer-local
```

This requests the artist's tracks instead of exporting the whole library. Music.app may still take time to search; there is no fixed runtime guarantee. Skipping playlist membership collection avoids a potentially expensive part of the workflow.

The artist filter matches **artist or album artist exactly, ignoring case**. It is not a substring search. A differently credited collaboration may not appear unless its artist or album artist matches.

At the end, note the printed `duplicate_candidates_...json` and summary paths. The timestamp identifies this particular run.

**Optional: show the first 20 candidate groups from that report:**

```bash
dupe-hunt review reports/duplicate_candidates_YYYYMMDD_HHMMSS.json --limit 20
```

Replace every `YYYYMMDD_HHMMSS` placeholder in this guide with the actual filename printed by your run. These are examples, not literal filenames to execute unchanged.

This preview answers: are there plausible duplicates for this artist, and do the proposed masters make sense? It does **not** establish that playlist memberships can be preserved, because you explicitly skipped that information.

If the preview finds nothing, check artist spelling, scope, and warnings before broadening matching. Zero candidates is not proof that the artist has no duplicates under every possible rule.

## 4. Review a small artist batch with playlist information

When ready to prepare an actual cleanup, rerun the artist with playlist membership collection enabled. Start with at most ten groups so you can inspect the entire result comfortably.

**Artist review and cleanup planning — no Music.app writes:**

```bash
dupe-hunt hunt \
  --artist "Ana Torroja" \
  --no-auto-playlist-cache \
  --exclude-staged \
  --prefer-local \
  --review-limit 10 \
  --apply-playlists \
  --stage-review
```

There is intentionally **no `--apply`**. The two requested playlist steps produce dry-run reports describing what they would do.

With a fresh artist scan, `--no-auto-playlist-cache` prevents silently reusing older playlist information from `reports/`. The scanner collects live playlist memberships across the library for the artist's cleanup planning. That can be slower than the preview, even though the track metadata is artist-scoped.

`--review-limit 10` limits the groups presented for decisions. It does not truncate the underlying track scan. Prefer this over `--limit` for manageable cleanup batches.

### What to do at each interactive prompt

| Key          | Meaning                                 | How I would use it                                                        |
| ------------ | --------------------------------------- | ------------------------------------------------------------------------- |
| `d`          | Details about the copies and master     | Check format, path, album, and identifying information.                   |
| `p`          | Playlist comparison                     | See where the master needs to be added.                                   |
| `m`          | Metadata comparison                     | Look for ratings, favorites, comments, and counts you could lose.         |
| `a`          | Accept the whole group's recommendation | Use only when the proposed master and all proposed copies make sense.     |
| `r`          | Reject this group for this run          | Use for genuinely distinct recordings or an unsuitable recommendation.    |
| `s` or Enter | Leave the group unresolved              | Use when unsure or when manual investigation is needed.                   |
| `q`          | End interactive review                  | Previously accepted groups still proceed to planning and requested steps. |

**`q` is not “cancel all changes.”** In the command above all steps are dry-run. In a later command containing `--apply`, previously accepted groups can still receive playlist writes after you press `q`.

Acceptance applies to the group; this prompt does not offer a master-selection or individual-copy picker. If you disagree with the recommendation, skip or reject it.

Decisions are recorded in that run's report. A new hunt does not automatically import earlier rejections or skipped decisions. Successfully staged track IDs are remembered separately when you use `--exclude-staged`.

## 5. Read the reports before applying anything

The terminal prints the generated paths. Keep the reports for this batch together and identify its exact cleanup plan. Do not choose a plan simply because its filename looks familiar.

| Report summary                         | What to inspect                                                       |
| -------------------------------------- | --------------------------------------------------------------------- |
| `music_scan_..._summary.txt`           | Expected artist/scope, warnings, and playlist coverage.               |
| `duplicate_candidates_..._summary.txt` | Candidate count and matching assumptions.                             |
| `duplicate_decisions_..._summary.txt`  | The groups you actually accepted.                                     |
| `cleanup_plan_..._summary.txt`         | Masters, copies, playlist migrations, metadata differences, blockers. |
| `plan_verification_..._summary.txt`    | Missing IDs, inconsistent migrations, and other issues.               |
| `playlist_apply_..._summary.txt`       | Proposed playlist additions; currently dry-run.                       |
| `review_stage_..._summary.txt`         | Proposed staged copies; currently dry-run.                            |

Read the JSON when you need the full per-track/per-action detail.

Verification checks the captured plan and snapshot; it is not a fresh audit of your live library. The plan includes global blockers such as unverified backup and deletion not being implemented. A `blocked` verification status therefore needs its individual reasons read; it does not mean every playlist addition is impossible, and the application does not treat it as a universal stop gate for playlist writes.

**Do not continue toward manual deletion with unexplained missing masters, missing memberships, failed reads, or metadata you still want to preserve.** A plan cannot preserve a playlist membership that was never captured.

## 6. Preserve playlists, then stage the copies

For the first batches, use the reviewed plan in separate commands. This avoids repeating your interactive decisions and gives you a checkpoint between playlist preservation and staging.

Run these soon after planning, while the library is still in the state you reviewed. Old plans do not automatically rescan and refresh themselves.

### Step A: apply missing master memberships

**Writes playlist additions to Music.app:**

```bash
dupe-hunt apply-playlists reports/cleanup_plan_YYYYMMDD_HHMMSS.json --apply
```

Open the new `playlist_apply_..._summary.txt` and inspect any failed or skipped actions. Confirm the master is present in important affected playlists in Music.app.

If there are zero planned additions, that can be correct because the masters were already in those playlists. It can also reflect incomplete playlist information. Check the scan coverage before assuming zero means safe.

### Step B: stage duplicate copies

Once the relevant playlist additions are confirmed:

**Writes copies into the review playlist and records their IDs:**

```bash
dupe-hunt stage-review reports/cleanup_plan_YYYYMMDD_HHMMSS.json --apply
```

Inspect `review_stage_..._summary.txt`. Distinguish:

- `applied`: added to the review playlist.
- `already_present`: was already in that playlist.
- `skipped`: not staged; read why, for example no verified master.
- `failed`: the write did not succeed.
- `dry_run`: a proposal only; nothing was added.

Successful staging and already-present copies are recorded in `reports/dupe_hunt_state.json` by default. Keep that file and do not use `--no-record-state` for the normal workflow.

**The one-command workflow skips staging for groups whose playlist additions failed or were skipped.** Staging also skips groups explicitly blocked for missing captured memberships. Standalone `stage-review` does not read earlier playlist-apply reports, so inspect those yourself before running it. Being in `DupeHunt Review` does not certify that all memberships were preserved, especially for entries staged by earlier versions.

## 7. Inspect the review playlist before manual deletion

### Shared-file entries have a separate playlist

Staging automatically checks whether entries captured in the cleanup plan share a physical file. Those duplicate copies go to **`DupeHunt Review - Shared File - Keep File`**, while other copies go to the ordinary review playlist. A custom review playlist name gets the same ` - Shared File - Keep File` suffix. Both destinations appear in the staging report and are remembered by `--exclude-staged`.

For the special playlist, your intent is to remove an extra **library entry**, while retaining its media file. Choose **Keep File** when Music.app offers that choice. **Do not choose Move to Bin/Trash for the shared file.** Cancel if the dialog does not clearly allow the intended operation, and confirm the retained entry still plays afterward.

The detector compares equal paths, resolved symbolic links, and device/inode identity for existing files, including hard links. It reads filesystem metadata, not audio. The check covers tracks in the cleanup plan, not every entry in the live library. Therefore the ordinary playlist is not a guarantee that files are unshared outside that plan.

This feature does not remove entries already staged into older playlists. Review those old contents separately. Playlist preservation and manual metadata checks are still required for both kinds of duplicate.

Open `DupeHunt Review` in Music.app. It may contain copies from earlier runs as well as this batch; it is not automatically cleared between hunts.

Before deleting any selected copy:

1. Match it to the reviewed batch using track details and the report identifiers where needed. Identical titles alone are ambiguous.
2. Find the intended master in the library and confirm it still exists.
3. Play the master yourself if you need to establish that it works or is the intended recording.
4. Confirm important editable playlists contain the master.
5. Resolve metadata differences you care about. Dupe Hunt has not merged them.
6. Inspect every failed or skipped action relevant to that copy.
7. Delete only a small batch you have positively checked, if you choose to proceed manually.

Read Music.app's confirmation carefully. Removing an entry from a playlist, removing it from the library, and removing a download are different operations. This guide does not prescribe a blanket keyboard shortcut or bulk-delete command. If the dialog's consequence is unclear, cancel it and investigate before proceeding.

If you decide to keep a staged copy, you can leave it in the library. However, **the state file still remembers it as staged**. Removing it from the review playlist does not automatically make it eligible for future hunts with `--exclude-staged`.

There is currently no dedicated unstage/reset-state command. For a read-only reconsideration, run `duplicates` without `--exclude-staged`, preferably against fresh data. Do not erase the whole state file just to revisit one track: that would discard the exclusions for every earlier batch.

## 8. Build the full reusable cache

After learning the workflow with an artist, create a complete library snapshot. This is the larger one-time scan that makes repeated playlist hunts practical.

**Full local-library scan, including playlist memberships:**

```bash
mkdir -p cache
dupe-hunt scan --output-dir cache --batch-size 100
```

**Alternative: include cloud entries as well:**

```bash
dupe-hunt scan --include-cloud --output-dir cache --batch-size 100
```

Choose the appropriate version; you do not need to run both. Avoid `--artist`, `--playlist`, `--limit`, `--playlist-limit`, `--skip-playlists`, and `--playlist-metadata-only` for this complete cleanup snapshot.

For 50,000 local tracks, batch size 100 means roughly 500 initial track batches, plus playlist work and any retries. There is no reliable fixed completion time: Music.app responsiveness and playlist sizes matter. A smaller batch size reduces work per call; it does not reduce the library scope.

### Check completeness before using it

Open the scan summary printed by the command:

- For local-only scans, `Tracks scanned` should match `Local file tracks reported by Music.app`.
- For cloud-inclusive scans, `Tracks scanned` should match `Tracks reported by Music.app`.
- Inspect playlist collection and membership warnings as well as track warnings. Complete track counts alone do not prove playlist coverage is complete.
- Investigate timeouts and failed batches. Missing cloud locations can be expected; missing local master files need attention.

If Music.app reports 50,000 relevant tracks and the scan collected 49,700, do not use it for real cleanup. Retry with smaller batches if needed:

```bash
dupe-hunt scan --output-dir cache --batch-size 50
```

Add `--include-cloud` again if that was your chosen scope. There is no first-class resume/repair command at present. Do not bypass rejection with `--allow-partial-library-cache` for actual cleanup.

Record the exact complete JSON path, for example `cache/music_scan_YYYYMMDD_HHMMSS.json`. Do not assume the newest file is complete merely because it is newest.

### Two cache options, two jobs

#### Reuse a cache despite unwanted broken playlists

If you deliberately accept that memberships in unreadable playlists will not be preserved:

```bash
dupe-hunt hunt --artist "Ana Torroja" \
  --use-latest-playlist-cache --allow-incomplete-playlist-cache \
  --include-cloud --exclude-staged \
  --apply-playlists --stage-review --apply
```

This selects the newest readable scan in `reports/` (or `--output-dir`) containing playlist records, even if coverage is incomplete. It prints the problems being overridden. It still skips invalid JSON and scans containing no playlists. This override applies to playlist-cache selection only; it does not bypass full-library cache validation or other staging safeguards. Saved sessions still require complete playlist data.

Playlists named `DupeHunt Review` or beginning with `DupeHunt Review - ` are ignored for per-playlist cache completeness checks and master-membership migration planning. They remain in audit data and can still be staging destinations. Custom review names outside this naming convention are not automatically recognized. Other missing playlist records and scan errors still count unless explicitly overridden.

For repeated artist hunts, you can ask Dupe Hunt to find the newest eligible playlist cache automatically, even with `--apply`:

```bash
dupe-hunt hunt --artist "Another Artist" \
  --use-latest-playlist-cache \
  --include-cloud --exclude-staged \
  --apply-playlists --stage-review --apply
```

It searches `reports/` (or your `--output-dir`) by file modification time and prints the chosen filename and scan-report age. Complete membership coverage is required. Age refers to the report timestamp, not a guarantee that reused memberships were captured then. If no eligible cache exists, a fresh hunt collects live memberships. With `--library-cache`, it stops and asks for refreshed/explicit playlist data instead. Refresh after manual playlist changes; newest does not necessarily mean current.

| Option                  | What it reuses                                          |
| ----------------------- | ------------------------------------------------------- |
| `--library-cache PATH`  | The track comparison library from a previous full scan. |
| `--playlist-cache PATH` | Playlist records and memberships from a previous scan.  |

Both can point to the same complete full scan. Using explicit paths prevents a hunt from choosing a different automatic playlist cache in `reports/`.

**A cache is a snapshot, not a live mirror.** File verification does not establish that every cached library entry or playlist membership is current. A cache can pass structural completeness validation and still be old.

## 9. Move on to playlists

Choose a familiar, moderately sized playlist first. Suppose `Mellow Drama` contains 400 tracks.

The desired search is: **take these 400 tracks as starting points and look for their duplicates throughout the cached 50,000-track library**. Both copies do not have to be in the selected playlist.

**First playlist hunt — review and dry-run only:**

```bash
dupe-hunt hunt \
  --playlist "Mellow Drama" \
  --library-cache cache/music_scan_YYYYMMDD_HHMMSS.json \
  --playlist-cache cache/music_scan_YYYYMMDD_HHMMSS.json \
  --exclude-staged \
  --prefer-local \
  --review-limit 10 \
  --apply-playlists \
  --stage-review
```

Use the same actual complete scan filename for both paths. Add `--include-cloud` if you want the cloud entries from a cloud-inclusive cache considered.

The selected playlist is read live to identify its seed tracks. Comparisons use the cached library; playlist preservation uses the specified membership snapshot. The live seed read does not refresh every playlist's membership data.

Repeat Sections 5–7: inspect the plan, apply playlist memberships from that exact plan, inspect the result, stage copies, and inspect manually.

Then run the same hunt for another playlist, replacing only its name. Use exact playlist names and quotes around names containing spaces.

**Without `--library-cache`, a playlist hunt scans the comparison library again.** A playlist is a search starting point, not a guarantee of a small metadata scan. Also, `--limit` in playlist mode limits seed tracks, not the full comparison library. Use `--review-limit` to control decision workload.

## 10. Continue after deleting staged copies

**You usually do not need a new full scan after each staged-deletion batch.** Reuse the complete cache if the only library removals were copies recorded as staged, and retain `--exclude-staged` and the same state file.

For example, a snapshot has 50,000 tracks. You stage and manually delete 30 copies. The JSON still contains 50,000 records. The next hunt can filter those 30 recorded IDs before finding duplicates. Dupe Hunt does not edit the original cache to remove them.

This is staged-ID filtering, not automatic detection of what you deleted. It excludes staged tracks even if you have not deleted them yet.

| What changed?                                                                                                     | What to do next                                                                                                |
| ----------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------- |
| Only successfully recorded staged copies were deleted                                                             | Reuse the complete cache with `--exclude-staged`.                                                              |
| Only Dupe Hunt added masters to playlists                                                                         | Usually keep the cache; inspect any repeated additions and their results.                                      |
| You imported songs, deleted other tracks, edited track metadata, moved files, or changed cloud/local availability | Build a new complete cache before further cleanup.                                                             |
| You manually changed playlists                                                                                    | Refresh playlist memberships before applying further plans.                                                    |
| State file is missing, or staging used `--no-record-state`                                                        | Old deleted copies may reappear from the cache; recover the state if available or rescan current library data. |
| You are unsure what changed                                                                                       | Build a new complete snapshot and review its warnings.                                                         |

### A straightforward refresh when playlists changed

The simplest comprehensive refresh is another full scan with playlist memberships:

```bash
dupe-hunt scan --output-dir cache --batch-size 100
```

Then point **both** cache arguments at the new complete file. Include cloud entries again if appropriate.

For a fresh artist hunt without `--library-cache`, `--no-auto-playlist-cache` forces live playlist collection. **Adding that flag to a cached hunt does not refresh all memberships already stored inside its library cache.**

You can also return to artist review using the complete cache:

```bash
dupe-hunt hunt \
  --artist "Counting Crows" \
  --library-cache cache/music_scan_YYYYMMDD_HHMMSS.json \
  --playlist-cache cache/music_scan_YYYYMMDD_HHMMSS.json \
  --exclude-staged \
  --review-limit 10 \
  --apply-playlists \
  --stage-review
```

Again, this is dry-run. Use its reviewed plan for the separate apply/stage commands.

## 11. Broaden the matching gradually

Start with the defaults. After the obvious groups are handled, try one extra matching option at a time in a read-only preview. This makes it clearer why a new candidate appeared.

**Example: preview titles that may contain trailing copy numbers:**

```bash
dupe-hunt duplicates \
  --artist "Ana Torroja" \
  --library-cache cache/music_scan_YYYYMMDD_HHMMSS.json \
  --exclude-staged \
  --allow-trailing-number-duplicates
```

| Option                               | What it broadens                                 | What to look out for                                                            |
| ------------------------------------ | ------------------------------------------------ | ------------------------------------------------------------------------------- |
| `--allow-trailing-number-duplicates` | Titles differing by trailing numbers             | Numbers can identify real parts or movements.                                   |
| `--loose-title-matching`             | Removes bracketed/parenthetical title qualifiers | Live, acoustic, radio, and alternate versions can look alike afterward.         |
| `--allow-different-albums`           | Allows matching across albums                    | Album editions, compilations, and remasters may be intentional library entries. |
| `--duration-tolerance N`             | Changes the allowed duration difference          | A larger tolerance can admit genuinely different edits. Default is 3 seconds.   |

To review the newly discovered candidates interactively, run the corresponding `hunt` with the same matching option and the current playlist cache, initially without `--apply`.

Avoid turning on every aggressive flag at the start. More candidates means more human judgment, not necessarily more genuine duplicates. Do not disable master verification just to make blocked groups pass.

## 12. Use the one-command workflow once comfortable

### Accept results without answering each prompt

Add **`--accept-all`** to `hunt` to automatically accept the selected candidate groups:

```bash
dupe-hunt hunt --artist "Ana Torroja" \
  --use-latest-playlist-cache --allow-incomplete-playlist-cache \
  --include-cloud --exclude-staged --accept-all \
  --apply-playlists --stage-review --apply
```

This performs playlist writes. Omit `--apply` for a dry-run. Remove `--allow-incomplete-playlist-cache` if you want only eligible complete playlist caches. The override still cannot preserve unknown memberships.

Automatic acceptance respects review filters and `--review-limit`; add `--review-limit 20` to accept at most 20 selected groups. Without a limit, all selected groups are accepted. The decision report explicitly records automatic acceptance. Existing master-file and staging safeguards remain active, and the app still never deletes anything.

This skips human judgment of candidates, so inspect the review playlists before manual deletion, especially with loose-title or cross-album matching. `--non-interactive` alone continues to accept nothing; if both flags are supplied, `--accept-all` enables acceptance. This option is for `hunt`, not `session next`.

After you understand the reports and have current track and playlist snapshots, you can combine interactive review, playlist application, and staging:

**Writes playlist additions after accepted decisions:**

```bash
dupe-hunt hunt \
  --playlist "Mellow Drama" \
  --library-cache cache/music_scan_YYYYMMDD_HHMMSS.json \
  --playlist-cache cache/music_scan_YYYYMMDD_HHMMSS.json \
  --exclude-staged \
  --prefer-local \
  --review-limit 10 \
  --apply-playlists \
  --stage-review \
  --apply
```

Add `--include-cloud` for a cloud-inclusive hunt. Add broader matching flags only when deliberately reviewing those cases.

This combines the operations, but you must still inspect the playlist-apply and staging reports before any manual deletion. Groups with failed or skipped playlist additions are held out of staging; other groups can proceed. Pressing `q` does not discard earlier acceptances.

For a rehearsal of the same command, omit the final `--apply`. If you then want to execute that exact reviewed plan, use the separate commands in Section 6. Rerunning `hunt` starts a new review rather than automatically replaying the prior decisions.

Do not add `--non-interactive` expecting automatic acceptance. It writes reports without prompting and does not accept groups for you.

## 13. Troubleshooting and stopping rules

### “No duplicates found”

Check scope, exact artist/playlist name, cloud inclusion, staged exclusions, scan warnings, and cache completeness. Then consider broader matching. Repeating the same search over unchanged data with unchanged settings does not uncover a new hidden layer of duplicates.

### “No verified master”

Check that the media drive is connected and the paths are valid. A group made only of cloud tracks without verifiable local paths can also have no master. Investigate rather than bypassing verification; the scanner does not download anything for you.

### Playlist additions failed, but copies were staged

Subscription playlists can deny manual additions (Music.app error -54). If a copy belongs to one and its master does not, the plan records a playlist-preservation blocker and skips staging. Preserve the tracks until an editable replacement playlist or another deliberate resolution is available. Folder nesting does not change the child playlist's editability.

If a duplicate copy has no captured playlist memberships, staging is blocked even when the keeper has memberships. An empty copy list can mean stale or missing data; it cannot establish that no additions are needed. Refresh playlist data and build a new plan. For copies already staged by an older version, confirm the keeper belongs to the original playlists before deleting anything.

Leave those copies in the library. Inspect the failed action messages and affected playlists. If the library and reviewed plan remain valid, a retry of the playlist-apply step may be appropriate; inspect its new report. If data has changed, rescan and make a new plan.

### A run was interrupted

Playlist additions and review staging now verify that the requested persistent ID is present in the destination after the operation. A verification failure can follow a partial write: inspect the actual playlist before retrying. Older successful reports did not perform this check, so use live track IDs to investigate any disagreement between reports and playlist contents.

Inspect the reports, state file, and actual playlist before retrying. Writes may have happened before reporting or state recording completed. Do not assume an interrupted run changed nothing. Repeating an old plan after deleting its copies can produce missing-track failures.

### Previously rejected groups return

Rejections and skips belong to the decision report for that run. The persistent exclusion mechanism remembers staged IDs, not every historical review decision. Keep notes on deliberately retained groups if useful.

### The report folder is getting large

Keep reports while learning and during a cleanup campaign. `--clean-history` removes generated report history; do not use it when you still need plans and audit evidence from earlier batches. Keep your complete cache and state file available across sessions.

### Minimum checkpoint before each manual deletion batch

- Correct copies identified; intended masters still present and suitable.
- Relevant playlist additions confirmed, with failures resolved.
- Metadata differences understood and any desired information preserved manually.
- Review playlist contents matched to the intended batch.
- Reports and staging state retained.
- Recoverable library/media backup available.

## 14. A practical campaign for 50,000 tracks

The numbers below are illustrative, not predicted results or runtimes.

| Stage                 | Example scope                                                     | Purpose                                                              |
| --------------------- | ----------------------------------------------------------------- | -------------------------------------------------------------------- |
| Connection test       | 25 tracks                                                         | Confirm scripting access works.                                      |
| Artist preview        | One familiar artist with perhaps 100 tracks                       | Learn the candidate output quickly without playlist collection.      |
| First artist cleanup  | Up to 10 reviewed groups, with live playlist information          | Practice the complete process and inspect every result.              |
| Full snapshot         | All 50,000 relevant tracks and playlist memberships               | Create a reusable basis for repeated hunts.                          |
| First playlist        | A familiar playlist with perhaps 400 songs                        | Search the whole cached library for duplicates of its songs.         |
| Further batches       | Additional artists and playlists, 10–20 reviewed groups at a time | Make steady progress while retaining manageable review batches.      |
| Broader pass          | Trailing-number, loose-title, then cross-album matching as needed | Investigate candidates conservative matching intentionally excluded. |
| Whole-library preview | Entire current cache                                              | Find candidates not covered by the artists/playlists you chose.      |

**Read-only whole-library preview after the targeted passes:**

```bash
dupe-hunt duplicates \
  --library-cache cache/music_scan_YYYYMMDD_HHMMSS.json \
  --exclude-staged \
  --prefer-local
```

Add `--include-cloud` if appropriate. Review the resulting report and choose the next artist or playlist to tackle; there is no need to accept thousands of groups in one session.

**The repeatable routine:** use current data, review a small batch, apply and verify playlist additions, stage and inspect the copies, delete manually only when satisfied, then keep hunting with `--exclude-staged`. Refresh the full snapshot when changes extend beyond the staged copies you removed.
