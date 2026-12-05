# Frame Index

A local, English-language SQLite image database and search interface, connected to your existing YOLO26n model. It now contains the full *The Hateful Eight* film: 5,033 frames sampled every 2 seconds (00:00–167:44). The original 525-frame study and its annotations are preserved.

## Open the app

Double-click **Launch Frame Index.command**. It opens the app in your default browser. Keep its Terminal window open while using the app; press Control+C there to stop. The usual address is **http://127.0.0.1:8765/**. If that port belongs to a different app, the launcher selects another available port through 8775.

The launcher reuses the existing **Workshop 2 Python environment**. No new packages or model downloads are required. The app listens on localhost only. A background instance may already be running for your first use; **Stop local server** in the app footer stops it without deleting your data. The launcher reuses an existing instance rather than starting a duplicate.

## Search

- Search filenames, timestamps, object classes and notes. Try `07:32`, `person`, or a note you have written. A single `A`, `B`, `C` or `D` is interpreted as a character filter.
- Select several character chips to find frames in which **all selected characters** were recorded as visible. This uses the frame-level visual records, not an assumption that YOLO recognises character identity.
- Filter by collection, object class, review status, time range and minimum confidence. Times accept `mm:ss` or seconds. Confidence filtering applies to actual detection scores; manually added boxes have no invented confidence score.
- Sort, paginate, switch grid/list view or hide the box overlay. Export results downloads a CSV of **all matching frames**, rather than only the visible page.

## Review a frame

Open a frame to inspect its original image, character-presence evidence, detection boxes and saved detection versions.

### Shot & track review (whole film)

**Character track groups (trial)** adds cross-shot review at `http://127.0.0.1:8765/#track-groups`. Choose **Strong face matches** and a suggested character, compare the candidate face pairs and track context with **Your reviewed references**, deselect mismatches, then **Confirm selected**. Selection covers the current page (12 tracks), with up to 48 tracks allowed per API batch. **Undo last group confirmation** restores the group together if its source frames have not been edited afterward. Group confirmations appear as confirmed tracks in the ordinary track queue; their undo is managed in the character-groups panel.

**Match using latest reviews** reuses the existing full-film InsightFace features and rebuilds candidates from current human-reviewed boxes. Automatic proposals are excluded from the reference gallery. It excludes a track's own detections when finding reference matches. Strong proposals require at least two agreeing sampled face views, sufficient similarity and separation from another character. The other queues retain limited evidence, identity conflicts and unmatched tracks for inspection. A similarity score is not an accuracy percentage. Existing labels and exclusions stay protected, and confirmation checks for source changes and duplicate identities. When automatic labeling is paused, matching only updates candidates and **Confirm selected** writes identities. When enabled, the stricter automatic policy below also applies clear matches. The first run used 547 reviewed face samples. No clothing model was added in this trial.

Matching records and face previews are retained under `data/track_match_runs`; the pre-trial backup is `data/before_cross_track_groups.sqlite3`. If matching is interrupted by an app restart, the previous completed results remain available and matching can be restarted.

Enable **Allow duplicate character boxes** to continue a group confirmation when the same character already has another box in a frame, or selected tracks contain several boxes in one frame. Other boxes remain unchanged; reviewed identity conflicts, changed sources and exclusions remain protected. The batch records this choice and still supports undo. Failed confirmations retain the selected tracks so you can enable the option and retry.

**Automatic track labeling** applies a stricter subset without individual confirmation. Use **Enable & run automatic labeling** to match against current reviewed references and apply consistent results. Later runs of **Match using latest reviews** also apply clear matches while automatic labeling is enabled. **Pause future auto labeling** keeps existing results and pauses future application.

The policy requires two distinct face frames, at least 80% of usable views with similarity ≥0.65 and margin ≥0.20, agreement of all usable votes on the same role, and median similarity ≥0.70. Duplicate character boxes, changed sources and conflicts remain for inspection. Automatic boxes use `automatic_role_match` with method `reviewed_face_track_auto_v1`; their tracks use `auto_labeled`. They remain separate from human-reviewed references. Frame observations and exclusions are retained. The **Automatically labeled** track queue and **Spot-check automatic tracks** button allow inspection. **Undo last automatic run** restores the whole run, including prior methods and notes, and pauses automation; it refuses to overwrite later edits to source frames. Full evidence and undo snapshots are stored in `auto_track_runs`.

The user-selected **both suggestion queues** policy replaces the strict threshold above: all usable **Strong face matches** and **Needs inspection** suggestions with a named role are applied directly, including same-character duplicate boxes. This policy is saved as `both_queues`, shown in the automatic-labeling panel and recorded per run. Human identity disagreements, exclusions, changed sources and unmatched tracks remain protected. The results remain automatic labels and do not become human reference examples. The same backup and batch undo behavior applies.

Open **Review shots**, or visit `http://127.0.0.1:8765/#shot-review`. The whole-film run covers 00:00–167:44.64 at 4 tracked samples per second in 22 resumable segments. The original 95:00–103:00 pilot and all its existing confirmations, exclusions, splits and undo records are retained. Progress appears above the cards; completed segments become available as processing advances. Counts describe coverage, not identity accuracy.

Use **From movie time / To movie time** and **Apply time range** to focus on an interval. The track-review page field jumps to a page within this independent review queue. **Refresh** loads newly completed tracks; progress text updates separately so it does not interrupt a review.

Each card shows a best view plus start, middle and end crops. **Preview / split** opens the moving clip with the selected track highlighted. Select a character and **Confirm track** to update its eligible linked boxes together. Reviewed identities, reviewed versions and excluded boxes are protected. Suggestions from reviewed references are shown for inspection; they are not applied automatically. Tracks with conflicting human identities require inspection or splitting. A track without linked boxes receives only a track label and adds no detections to the library.

Use **Not a person** to exclude unreviewed linked false detections. In **Reviewed tracks**, **Undo this review** restores the previous annotations unless a source frame has since been edited. In the preview, enter a movie timestamp or use the playhead and choose **Split track** to make two review cards without changing existing annotations. Include very short tracks to see brief fragments. The default queue hides tracks already covered by human review.

The preview has no audio. Track IDs reset at detected cuts and segment boundaries, do not identify characters across shots and may still contain tracking errors. `scripts/full_movie_tracks.py` runs the resumable whole-film generation; `scripts/build_shot_pilot.py` processes one segment using the existing local YOLO weights with BoT-SORT and PySceneDetect. The full run uses a float32 ONNX export of the same weights with the same input dimensions; local comparison details are in `data/tracking_model/benchmark.json`. No quantization or extra identity model is used. Optional dependencies are reused from `data/tracking_deps` and the existing face-analysis environment. Ordinary review needs no additional model inference. New segments are under `data/full_movie_tracks`; the original pilot media stays under `data/shot_review_pilot`. Review state and reversible batches are saved in SQLite.

Generation saves a checkpoint after each detected shot and a summary after each segment. Rerunning `scripts/full_movie_tracks.py` skips completed segments and resumes unfinished ones. Imports append metadata and do not change any detection identities. A backup taken before the whole-film run is saved as `data/full_movie_tracks/before_full_tracks.sqlite3`.

- Assign a character A–D to a **person** box, or leave it unassigned. YOLO object classes and character identities are separate fields.
- Exclude an incorrect box; **Restore** reverses this. Excluded boxes remain in the database and history.
- Save a frame note. It immediately becomes searchable.
- Use **Mark version reviewed** after checking the complete detection version. Editing an individual box reopens that version for review.
- Use **Use in search** to select a detection version for the grid, filters and export. Other saved versions are retained.

Imported records initially contain **525 frames, 979 boxes, 54 reviewed frame versions and 471 versions awaiting review**. Original observations, uncertain figures and approximate visually added boxes retain their provenance. A reviewed version can still contain explicitly unassigned regions; it is a recorded review, not a guarantee of perfect detection.

## Run YOLO

Click **Run YOLO** to upload an image, or open an existing frame and click **Run YOLO on this frame**.

- Supported uploads: JPEG, PNG, WebP and BMP, up to 20 MB and 50 megapixels.
- Choose a confidence threshold and inference size. Detect people only, or uncheck that option to detect the model's other object classes.
- Existing film frames can use the recorded active picture crop. New uploaded stills use the complete image.
- Jobs run on the local CPU and remain visible in **Detection jobs**. The first job also loads the model.
- A rerun creates a **new detection version**. It does not overwrite imported detections or reviewed identities. The new version is used in search only if requested, or explicitly selected afterwards.
- New YOLO results start with unassigned character identities. YOLO detects object categories; it does not identify A–D.

The bundled database contains one successful connection-check run on the existing 07:32 frame. That new version has two person boxes and remains separate from the original, reviewed B/C version. The original version is still current.

## Files and local dependencies

| File or directory | Purpose |
|---|---|
| `data/frame_index.sqlite3` | The persistent database, including notes, versions and review history |
| `data/uploads/` | New images uploaded through the app |
| `data/thumbnails/` | Regenerable preview cache |
| `server.py` | Local HTTP API, image serving and actual YOLO job worker |
| `database.py` | SQLite schema, source import, search and review operations |
| `static/` | English HTML, CSS and JavaScript interface |
| `launcher.py` | Server startup, port selection and browser launch |
| `tests/` | Database and HTTP integration tests using isolated temporary databases |

Existing film images are referenced at their original locations under the parent `outputs` directory, rather than duplicating the film or all frames. Keep the source frame directory in place. Its original CSV/JSON research files are imported once; later launches do not reset your edits.

Configured local dependencies:

```text
Python: /Users/luoyongsheng/Documents/Codex/2026-10-20/ban/.venv/bin/python
Model: local yolo26n.pt weights (see MODEL_PATH in server.py)
```

The interface and application messages are English. Original film subtitles, source filenames and imported free-text annotation notes retain their original content.

## Back up the database

Close the app, then copy the `data` directory to a safe location. To back it up while the server is running, use SQLite's backup API rather than copying only the main database file: WAL files may contain recent changes. Source movie frames are separate dependencies and should also be retained.

## Run from a terminal

```bash
cd "/Users/luoyongsheng/Documents/ChatGPT/coding skill/outputs/YOLO_Frame_Search"
/Users/luoyongsheng/Documents/Codex/2026-10-20/ban/.venv/bin/python launcher.py
```

## Verification

Nine database tests cover imported counts, multi-character intersections, time validation, indexed note search, parameterised queries, missing confidence scores, preserved detection versions, reversible exclusions and role reassignment. Six HTTP tests cover search, write protection, CSV export, real image upload/decoding, safe media routing and explicit server shutdown. Tests use temporary databases and do not alter the bundled study data.

```bash
/Users/luoyongsheng/Documents/Codex/2026-10-20/ban/.venv/bin/python -m unittest discover -s tests -v
```

Opening a test server requires permission to bind to localhost in restricted execution environments. The production app was also checked through the browser, including an actual local YOLO run.

Shot scale: move right to require a larger person box in the active picture. Zero includes all shots; full requires at least one person to cover 50% of picture area. Black bars, excluded boxes, other classes and inactive versions are ignored. This estimates apparent shot size, not physical camera distance. It combines with other filters and CSV export and persists in the URL.

Whole-film import (3 November 2026): 4,508 additional images, automatic YOLO26n person detections at 960 px and confidence 0.25, with identities left Unassigned. All 5,033 images were decoded and verified; no timestamp gaps or duplicates were found. The original records were compared with a SQLite backup and preserved. Frame index and verification are in `data/full_movie/`. `scripts/import_full_movie.py` resumes safely and skips frames with existing detection versions.

Character matching: the offline local CLIP pipeline cached features for 9,608 active person boxes and added 792 identity proposals across 719 frames. It uses user-named reference identities and visually compared alternate appearances; all new matches remain unreviewed. Self comparisons are excluded. Dashed boxes and question marks indicate proposals. Character filters include proposals; CSV separates observed_roles from proposed_roles. Evidence, crop features, contact sheets, thresholds, audit details and a pre-match backup are in data/character_matching/. No film-wide accuracy rate is claimed.

Live line field: selecting characters automatically updates an A2-inspired abstract SVG. The line-data endpoint aggregates the complete non-character search scope, independently of pagination and the gallery's character intersection. Width, length and curl encode relative sampled presence; grey links encode shared frames. Identity proposals can be toggled independently, with observed and proposed-only counts kept separate. Supporting cast counts once per frame as a grouped category. Colour mode, deterministic new layouts, standalone SVG and 2000×1520 PNG downloads are supported. Layout is artistic, not chronological or causal.

## Identity review groups

Open **Review groups** above the line field. The whole-film queue contains 1,005 conservative appearance groups (3,511 crops); it is independent of gallery search filters. Each group has 2–24 crops from distinct frames. Inspect the crops, select matching members (or select all after checking), choose a character, and click **Confirm selected**. Use **Inspect frame** for context. **Supporting cast** is the shared category for extras. **Next group** skips a group without changing its identities.

Confirmation updates only selected, still-unassigned active person boxes in unreviewed versions. Existing character assignments and rejected boxes are preserved. The character cannot already have another active box in the same frame, except for the Supporting cast group. Search and the live line field refresh after confirmation. The entire batch is transactional and audited. **Undo last batch** restores the prior assignments and presence records; if a frame was edited afterwards, undo is blocked to preserve the later edit.

Groups reuse local CLIP crop features, with seed similarity ≥0.94 and minimum pair similarity ≥0.92; these are appearance scores, not identity probabilities. Low-quality crops are excluded (YOLO confidence <0.45 or width <50 / height <80 pixels). Grouping itself changes no identities. Other unassigned boxes remain in the frame library. Build script: `scripts/build_identity_groups.py`; snapshot report: `data/character_matching/group_summary.json`.

## Propagation from reviewed references

`scripts/propagate_reviewed.py --out data/reviewed_propagation/NEW_BATCH` generates a batch using named human-reviewed boxes or named boxes in user-reviewed active versions. It retrieves candidates with cached CLIP features, checks face identity with local buffalo_l, and only uses near-identical temporal propagation for faceless crops with strict time, geometry and pixel checks. Unreviewed automatic proposals never seed propagation. Review the generated contact sheets and create `quality_review.json` with approved IDs before using `--apply` with the original application Python. Apply is audited, backed up, and revalidates reference and target state under a transaction; results remain automatic proposals. This is a manual batch workflow, not an automatic background service.

## Full-film face scan

`scripts/full_movie_faces.py --out data/full_movie_faces/NEW_RUN --workers 2` scans every extracted movie frame, detects faces on the full active picture, and checks unresolved body regions without CLIP preselection. Per-frame JSON, aligned faces and vector files provide resumable checkpoints. Matching uses the frozen reviewed-reference snapshot; results remain proposals. Human annotations and reviewed versions are protected. Optional `--phase reconcile` only applies explicitly approved, stable old automatic identity conflicts, with separate backups and audit records. `scripts/verify_full_movie_faces.py --out RUN` checks frame coverage, vectors, provenance and intended database changes. The completed run is under `data/full_movie_faces/run_20261113`.

## Direct box editing

In the frame detail view, click a detection rectangle or its label to select it. The left pane exposes an autosaving character selector and Delete box action. Both panes show the same box ID and highlight the selected region; only the right box list scrolls to reveal its matching entry. Small overlapping boxes receive pointer priority. Enter and Space select a focused box. Deletion reuses reversible exclusion: the overlay disappears, while Undo last deletion, Restore box, and the sidebar Restore action remain available. Selection survives saves; changing a box does not certify its whole detection version. UI mutations were exercised on a database copy.

## Rematching after more reviews

`scripts/rematch_reviewed_faces.py --source data/full_movie_faces/run_20261113 --out NEW_ROUND` takes a fresh review snapshot, validates unchanged frame geometry/model hashes, reuses immutable face vectors, and reassociates them against current active non-rejected boxes. It then matches against the updated reviewed gallery and considers tightly constrained near-identical temporal pairs. The second round is under `data/full_movie_faces/review_round_20261113_02`; searching **Reviewed round 2** isolates its suggestions. Matching suggestions remain unreviewed.

## Reject an entire review group as false detections

**None of these are people** rejects every currently displayed eligible crop in the group, regardless of checkbox selection. The action is transactional, token protected, and audited with reason `not_person`. Named boxes, reviewed versions, stale members and previously rejected regions are protected. **Undo last batch** supports both identity assignments and false-detection rejection batches, including older assignment payloads. Browser verification on a database copy confirmed exact restoration after rejecting all 11 crops of a group.

The latest rematch is under `data/full_movie_faces/review_round_20261113_03`. Use `--batch-label 'Reviewed round 3'` when generating a new batch with `rematch_reviewed_faces.py`. Search queries of the form **Reviewed round N** are treated as an exact batch phrase.
