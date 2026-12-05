# Location analysis

The Location filter applies to frame search and the live line field. Characters & locations uses scattered location rectangles and exactly one continuous path per character. Its visits follow the selected chronology, including returns to earlier locations. Story chronology is the default; Film playback order restores the original editing order. Reveal through progressively reveals the path in that selected order, while curve labels and tooltips retain original film timestamps. Start dots and endpoint arrows indicate direction; hovering a character curve lists timed visits. Each character's consecutive observations at the same location are grouped, even across gaps where that character is not recorded; this does not establish continuous presence or physical travel. Positions and sizes of boxes are artistic and have no temporal or geographic scale. Unknown location is retained explicitly. Locations only keeps the scattered boxes without character lines; Characters only keeps the original abstract character field. PNG and SVG exports preserve the current reveal time.

Location labels use the existing offline CLIP checkpoint, two image views, and visually checked reference frames from this film. Conservative similarity and margin thresholds retain Unknown location for ambiguous frames. Stable predictions require stronger evidence. Cellar predictions require strong separate textual evidence. This is an initial automatic classification, not a guarantee of correct scene identification.

Open any frame, change Location and click Save location to correct it. Manual location edits survive future automatic refreshes. Place labels and their edit history are separate from detection boxes, character identities, and human review flags.

Reproduce locally with the workshop Python environment:
1. `python scripts/classify_locations.py` extracts resumable frame features and initial text-based predictions.
2. `python scripts/refine_locations.py --apply` applies the film-specific references. This requires `data/location_analysis/prototypes.npy` (the text prototypes associated with the prompts); generated alongside the feature analysis.

The feature cache, prompts, reference timestamps, predictions, and quality contact sheets are in `data/location_analysis`. The database backup before classification is `data/location_analysis/before_locations.sqlite3`.


The current named location taxonomy has four categories: Snow (outdoors), Wooden cabin (indoors), Stable, and Stagecoach interior. Unclassified is a review state, not a fifth place. Titles and uncertain images remain unclassified. Cellar has been removed at the user’s request. Uncertain scene assignments require user confirmation before they are used as place references.


A frame may now have multiple manual location tags. The frame viewer provides checkboxes for all visible places, plus an individual location selector for each recorded character. A multi-location frame without an individual placement leaves that character's location unclassified; it never places everyone in every visible setting. The initial 08:12–08:16 user-confirmed example preserves both Stagecoach interior and Snow (outdoors), with Marquis outdoors and John/Daisy in the carriage. Manual tags and placements survive automatic single-location prediction refreshes.


Unclassified locations are hidden in the line-field boxes, legend, SVG and PNG exports. The database and frame-review filter retain them. Each character remains one SVG path; dashed connectors indicate hidden unknown episodes between classified visits. Unknown-only scopes display an empty state.


User-confirmed narrative order for The Hateful Eight: film 02:00:00–02:20:00 is an earlier flashback, preceding every other storyline. The interval is half-open [7200,8400): story traversal is 7200–8400, then 0–7200, then 8400 onward. This rule is stored per dataset in narrative_flashbacks. Location episodes split at chronology boundaries even when the location is unchanged. Frame search times, frame records, character identities and location labels keep their original film timestamps. The slider shows story progress together with the corresponding film time.


The web line field now includes an offline 3D story sculpture. Drag or arrow keys rotate; wheel or +/- zoom; Reset view restores the camera. Play/Pause reveals the scoped timeline over about 50 seconds. Scrubbing, changing filters or changing modes stops playback. Both chronology orders and identity proposal options feed the same line-data endpoint. Height is selected timeline progress; location positions are artistic. Faint links are interpolated connections and dashed links bridge unknown episodes. PNG saves the current canvas view; SVG remains available for the 2D modes. No Blender installation or network library is required to view it. The separate editable Blender prototype and data export scripts are in blender_story_v1.


3D snow-ground revision: the snow envelope is removed and the whole plinth represents snow. Snow observations are on the ground; indoor height follows selected timeline progress. Origins use each character's first indexed film time and actual first location, independent of flashback traversal and chart cropping. Only first-snow characters originate on the snow base; indoor debuts originate in the corresponding box. Unknown or ambiguous first locations do not get invented origins. Same-frame debuts share a timestamp, with role id as a stable layout tie-breaker. Origin anchors are layout metadata and never alter frame/place/identity evidence.


Architectural proportions: cabin footprint 10.5×9 on 21×18 snow base (25%). Cabin wire follows the user film still: a high central gable and lower side roofs, with only doorway/window outlines. Stable envelope height is 3.3 and coach envelope height 2.7. Curves, origins and animated markers use per-location time-height normalization to fit the architecture. Time ordering and evidence stay unchanged; height is comparable only within each location.


Final user revision: restore original indoor heights (stable/coach 11.5; cabin shoulder 11.3 and roof ridge 13.8) and shared indoor time-height scaling. Keep the reference cabin outline, 25% footprint, rear cabin / front-left stable / front-right coach arrangement, full snow ground and debut-location origins. Lowered per-location height normalization is superseded.

Latest enclosure-only adjustment from the user's marked screenshot: front stable now has a simple triangular roof (eaves 6.7, ridge 8), coach top is 5.5. This trims unused envelope height only; character curve coordinates, origins, animation, cabin and placement remain unchanged. Web and Blender share stable_outline.json.

Coach reference revision: replace the coach box with a simple enclosed stagecoach silhouette, side windows, forward driver bench, roof luggage and four spoked wheels. Footprint and maximum height remain unchanged. Character coordinates and chronology are not altered. Web/Blender use coach_outline.json.
