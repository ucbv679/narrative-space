from pathlib import Path
import json,re,copy
ROOT=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill')
STAGE=ROOT/'outputs/Hateful_Eight_English_Notebooks_2026-11-03'
DEST=Path('/Users/luoyongsheng/Documents/Hateful_Eight_English_Notebooks_2026-11-03')
STAGE.mkdir(exist_ok=False)
(STAGE/'assets').mkdir()
sources=[
(ROOT/'outputs/\u7535\u5f71\u62bd\u5e27_\u516b\u6076\u4eba_04\u520630\u79d2\u81f322\u5206\u949f.ipynb','01_Frame_Extraction_0430_to_2200_EN.ipynb'),
(ROOT/'outputs/\u516b\u6076\u4eba_YOLO\u6539\u8fdb\u5bf9\u6bd4_20261102_200530/YOLO\u4eba\u7269\u68c0\u6d4b_\u6539\u8fdb\u5bf9\u6bd4.ipynb','02_YOLO_Detection_Refinement_EN.ipynb'),
(ROOT/'outputs/\u516b\u6076\u4eba_\u89d2\u8272\u914d\u827224\u5f20_20261102_201108/\u89d2\u8272\u914d\u8272_24\u5f20.ipynb','03_Character_Colours_24_Frames_EN.ipynb'),
(ROOT/'outputs/\u516b\u6076\u4eba_525\u5e27\u89d2\u8272\u5019\u9009_20261102_201937/\u516b\u6076\u4eba_525\u5e27\u89c6\u89c9\u5206\u6790\u4e0e\u590d\u6838.ipynb','04_Visual_Analysis_and_Review_525_Frames_EN.ipynb'),
(ROOT/'outputs/\u516b\u6076\u4eba_\u4eba\u7269\u7ebf\u6761\u56fe_\u8bd5\u4f5c01_20261102_205531/\u4eba\u7269\u7ebf\u6761\u56fe_\u8bd5\u4f5c01.ipynb','05_Character_Line_Field_Study_01_EN.ipynb')]
markdown={
0:{0:'''# Film Frame Extraction: The Hateful Eight

Extract frames from 04:30 to 22:00, saving one image every two seconds. The end time is exclusive: the sample times run from 270 to 1318 seconds, producing 525 images. The original video is read only.

Select the existing **Python 3.12 (Workshop 2)** kernel and run the code cells in order. There is no need to download YOLO again or reinstall OpenCV. Change the video path, time range and sampling interval at the start of the second code cell.

Outputs include JPEGs at the original resolution (with lossy compression), a CSV time index and a contact sheet with time labels. Each run creates a new directory. Fixed-interval sampling can miss short shots and is useful for an initial composition survey; use the original video for continuous character tracking.
''',3:'''## View the Contact Sheet

The saved output below shows the extracted frames. Individual images are stored in the `frames` directory reported by the extraction cell; this directory can be used as input for subsequent YOLO detection.
'''},
1:{0:'''# The Hateful Eight: Refining Person Detection on 24 Frames

Reuse the existing `yolo26n.pt` model with the **Python 3.12 (Workshop 2)** kernel. This notebook compares the same 24 sample frames; it does not process all 525 extracted frames.

## Changes

1. Add a crop of the active picture area: original-image coordinates y=190–889. The upper and lower boundaries were checked visually for this footage. Subtitles lie in the black bars and are excluded by this crop. Source files are retained.
2. Run detection on both the complete image and the crop, then combine their evidence so that cropping does not discard subjects detectable in the complete image.
3. Display boxes with scores from 0.15 to below 0.25 as orange review candidates. Boxes scoring at least 0.25 are green. Green does not mean visually verified.
4. Apply an additional non-maximum suppression (NMS) step at IoU=0.40. Flag containment relationships for review instead of automatically deleting them, to protect separate people who overlap in depth.
5. Convert crop coordinates back to the complete original image. Retain suppressed boxes and raw candidates for auditing.

## Observations

| Time | Original | Refined automatic output | Visual review |
|---|---:|---|---|
| 15:06 | 2 boxes | 1 green box | Fewer duplicate boxes for the same character |
| 17:24 | 4 boxes | 3 green boxes | Consistent with three visible people |
| 18:10 | 0 boxes | 1 orange candidate, approximately 0.16 | Visually confirmed as a person; still recorded separately as a low-score candidate |
| 13:36 | 3 boxes | 2 green boxes | Actually a single-character close-up; a wall false positive remains |
| 12:04 | 0 boxes | 0 green boxes and 1 orange candidate | The orange box covers a horse and must not be counted as a person |
| 10:34 | 2 boxes | 2 green boxes | A partially visible person outside the window is still missed |
| 11:20 | 1 box | 1 green box | A foreground person facing away is still missed |

The results improve, but are not reliable enough for unattended person counting across the film. The 24 frames contain 42 green boxes and five low-score candidates. These are neither counts of distinct characters nor an accuracy measure. No independently annotated test set is available, so precision and recall are not reported.

## Supplemental Face-Detection Trial

Two Haar frontal-face detectors already installed with OpenCV were also tested, without an additional download. They produced false positives on mouths, clothing and other details, and were unstable on close-ups. Their outputs were therefore not merged into the final person counts. The trial is retained in `face_detector_trial.json` for auditing only.

## Result Files

- `key_comparisons.jpg`: before/after comparisons at 15:06, 17:24 and 18:10; original on the left and refined on the right.
- `improved_preview.jpg`: an overview of all 24 refined frames.
- `annotated/`: refined boxes at original resolution; `comparison/`: per-frame side-by-side comparisons.
- `comparison.csv`: original, refined and review-candidate counts.
- `boxes.csv`: coordinates, status, full-image/crop source and positions normalised to the active picture area.
- `candidate_audit.json`: candidate records, including suppressed boxes.
- `manual_review.csv`: visual-review findings, stored separately from automatic predictions.

Person boxes indicate image regions only. This step does not identify characters or track them across shots. Visual-review findings explain these samples and are not presented as automatic model predictions.
'''},
2:{0:'''# The Hateful Eight: Consistent Character Colours on 24 Frames

The 24 pilot frames have been assigned character labels by visual review, using costume, position and neighbouring-shot context. This does not use automatic face recognition or implement automatic tracking across shots. Temporary character IDs are A–D; descriptions and colours can be edited in `role_map.json`.

| ID | Box colour | Visual cues |
|---|---|---|
| A | Blue | Dark brimmed hat and dark military coat or cape |
| B | Orange | Grey fur hat, beard and heavy fur coat |
| C | Magenta | Dark fur hat and dark coat in the carriage scenes |
| D | Green | Driver with a brimmed hat, scarf and green coat |
| ? | Grey | The figure or identity is uncertain; the region may also be a false detection |

Each character keeps the same colour across these 24 frames. Colour represents character identity rather than detection confidence. Grey regions are excluded from counts of assigned characters.

## Visual Annotation Versus Automatic Detection

- All character assignments were made from costume and scene context; the original detector only detects the `person` class.
- Solid boxes mostly reuse YOLO positions. Dashed boxes marked `*` are approximate visible extents added or split during visual review.
- Grey dashed boxes retain uncertain regions; they do not confirm that a person is present.
- At 18:10, a low-score person candidate was visually confirmed, labelled A and marked `reviewed`.
- At 06:00, a horse false positive was removed and a foreground driver seen from behind was added. At 06:46, duplicate driver boxes and a horse detail were removed, and the nearby caped figure was added.
- Occluded people were added at 10:34 and 11:20. At 12:50, a merged box on the left was split into B and C.
- A wall false positive was removed at 13:36. At 19:40, the main characters were separated from an uncertain body on the ground; uncertain ground-level and distant regions remain grey.
- At 20:26, the identity of an occluded background figure was left unassigned and grey.

These corrections apply only to this set of 24 frames. They do not mean that the model has learned these characters and are not a new accuracy estimate. Original detections remain in the earlier result directory. Changes can be reviewed in `correction_audit.csv` and `role_map.json`.

## Files

- `role_color_preview.jpg`: an overview of all 24 colour-coded frames.
- `annotated/`: 24 images at 1920×1080, retaining the original subtitles.
- `role_annotations.csv`: each box, assigned character, colour, coordinates, source and review note.
- `frame_roles.csv`: assigned characters and uncertain-region counts for each frame.
- `role_presence_matrix.csv`: sampled character presence for subsequent co-presence diagrams.
- `role_map.json`: editable assignments, colours and boxes.
- `03_Character_Colours_24_Frames_EN.ipynb`: redraw the annotations using the existing Python 3.12 (Workshop 2) kernel.

Assigned characters appear in 15 sample frames for A, 13 for B, 11 for C and four for D. These are counts within the 24 samples and cannot be converted directly into precise screen time. Four grey regions remain unconfirmed.
'''},
3:{0:'''# The Hateful Eight, 04:30–22:00: Visual Analysis and Review of 525 Frames

This stage analyses images only. Dialogue and narrative-semantic analysis remain deferred, as requested. The original video is unchanged. Existing local YOLO and CLIP models were used without downloading new models.

## Current Status

- All 525 frames have been processed for detection, character proposals and contact-sheet reading. Sampling runs from 270 to 1318 seconds at two-second intervals.
- Frame-level character records cover all 525 frames. Costume, position and shot context are used to record at least the identifiable A–D characters.
- Another 123 frames contain distant, occluded or unidentified human regions; their identities have not been forced into a character category.
- **Box-to-character assignments have been reviewed in 54 frames**: the original 24, another 17 representative views, and 13 frames supplemented with approximate boxes after the model returned no candidates.
- **Boxes in the other 471 frames remain proposals.** Recording a character as present does not establish that every box is correctly located or coloured.

## Fixed Colours

| ID | Colour | Visual cues |
|---|---|---|
| A | Blue | Dark brimmed hat and dark military coat or cape |
| B | Orange | Grey fur hat, beard and fur coat |
| C | Magenta | Dark-fur-hat character; the hat is absent in some shots |
| D | Green | Driver with a brimmed hat, scarf and green coat |
| ? | Grey | The figure or identity is uncertain; it may also be a false detection |

Solid boxes indicate reviewed character assignments. Coloured dashed boxes with question marks retain proposed box-to-character matches. Grey boxes are uncertain regions. Some solid boxes are approximate visible extents added during review; their source is recorded in the tables. They are not model predictions or segmentation contours.

## Source of the Analysis Figures

`full_visual_timeline_and_coframes.png` is based on **frame-level visual character records for all 525 samples**, rather than directly summing automatic detection boxes.

Identifiable characters appear in at least 254 sampled frames for A, 274 for B, 220 for C and 54 for D. B–C share at least 165 frames, A–B at least 132, A–C at least 80 and A–D at least 33.

These are lower bounds on identifiable sampled co-presence. Occlusion and uncertain regions may lead to omissions; zero means only that no co-presence was recorded. These values are not independently validated model accuracy, cannot be converted directly into precise screen time, and do not establish cooperation, conflict or emotional relationships.

## Files to View First

- `overview_48.jpg`: 48 colour-coded frames sampled evenly across the interval.
- `contact_sheets/`: all 525 frames in chronological order, over 15 pages of up to 36 frames each.
- `annotated/`: all 525 frames with boxes at original resolution.
- `full_visual_timeline_and_coframes.png`: the full-interval character timeline and co-presence diagram.
- The review-page index in the original result directory links contact sheets and priority-review pages.
- `04_Visual_Analysis_and_Review_525_Frames_EN.ipynb`: open existing results, inspect data and regenerate analysis figures. It does not rerun the models by default.

## Audit Data

- `frame_presence_visual_review.csv`: at least the identifiable characters per frame, additional identity uncertainty, and the contact-sheet page and cell used as evidence.
- `visually_observed_coframes.csv` and `visually_observed_coframe_evidence.csv`: visual co-presence counts and time-stamped evidence.
- `boxes.csv`: box coordinates, assigned character, status, visual similarity and provenance. Similarity is not a probability of correct identity.
- `frame_role_matrix.csv`: reviewed box identities, proposed identities and frame-level observations are stored separately.
- `review_queue.csv`: 471 frames awaiting box-level review, including missing detections, unassigned identities and other issues.
- `manual_missing_box_additions.json`: approximate boxes added to 13 frames after zero model detections.
- `role_proposals_initial.jsonl` and `role_proposals_before_scene_review.jsonl`: earlier snapshots for comparison.
- `pipeline_scripts/`: scripts used in this analysis, dependent on the current workspace and existing local models.

Box-review status and frame-level visual reading are separate records. Coverage now extends beyond the initial 24 samples, but proposed boxes must not be used directly for precise person counts or position statistics.
''',5:'''## Optional: Regenerate the Timeline and Co-presence Statistics

The following code reads the existing visual-review records and redraws the figures. It does not rerun YOLO or CLIP. English exports are written to this package's `generated_outputs` directory, preserving the original figures.
'''},
4:{0:'''# Character Line Field: Study 01

Use the 525-frame visual records for The Hateful Eight, 04:30–22:00, to explore an abstract line drawing inspired by Workshop Exercise A2.

- Each character has one black main curve, labelled A, B, C or D at its end.
- More appearances in sampled frames produce a longer, thicker main line with a larger curvature parameter.
- Thin grey links represent co-presence. A thicker link means more shared sample frames. Pairs without recorded co-presence are not linked.
- Counts are lower bounds for identifiable characters: A ≥254, B ≥274, C ≥220 and D ≥54 frames.
- Position, orientation and bending are determined by the drawing rules and fixed random seed 22. They do not encode chronology, emotion, conflict intensity or real spatial distance. A visual crossing of curves does not itself represent an event.

PNG is provided for preview. SVG is a scalable vector drawing with text converted to paths for editing in software such as Illustrator. Parameter tables and code accompany the original drawing. Changing the random seed changes the composition without changing the underlying counts.
'''}}
# Explanatory strings and comments only; source-file paths remain valid.
replacements={
'\u590d\u7528\u4e4b\u524d YOLO \u5de5\u4f5c\u574a\u7684\u73af\u5883，\u65e0\u9700\u518d\u6b21\u4e0b\u8f7d\u6a21\u578b。':'Reuse the existing YOLO workshop environment; no model download is needed.',
'OpenCV \u7248\u672c：':'OpenCV version:',
'\u4fee\u6539\u8fd9\u91cc\u5373\u53ef\u5904\u7406\u5176\u4ed6\u89c6\u9891\u6216\u65f6\u95f4\u6bb5，\u7ed3\u675f\u65f6\u95f4\u4e0d\u5305\u542b\u5728\u5185。':'Change these settings for another video or interval. The end time is exclusive.',
'\u8bf7\u68c0\u67e5\u5f00\u59cb、\u7ed3\u675f\u65f6\u95f4\u548c\u62bd\u5e27\u95f4\u9694。':'Check the start time, end time and sampling interval.',
'\u65e0\u6cd5\u6253\u5f00\u89c6\u9891。':'Could not open the video.',
'\u65e0\u6cd5\u8bfb\u53d6\u89c6\u9891\u5e27\u7387。':'Could not read the video frame rate.',
'\u6240\u9009\u65f6\u95f4\u6bb5\u8d85\u51fa\u4e86\u89c6\u9891\u65f6\u957f。':'The selected interval is outside the video duration.',
'\u6bcf\u6b21\u8fd0\u884c\u5efa\u7acb\u65b0\u76ee\u5f55，\u4fdd\u7559\u5df2\u6709\u7ed3\u679c。':'Create a new directory for each run, preserving previous results.',
'\u65e0\u6cd5\u5b9a\u4f4d\u5230 {requested} \u79d2。':'Could not seek to {requested} seconds.',
'\u8bfb\u53d6 {requested} \u79d2\u7684\u753b\u9762\u5931\u8d25。':'Could not read the frame at {requested} seconds.',
'\u5bf9\u672c\u7247\u8bb0\u5f55\u89e3\u7801\u5668\u8fd4\u56de\u7684\u65f6\u95f4；\u8bfb\u53d6\u4e0d\u5230\u65f6\u7528\u5e27\u4f4d\u7f6e\u4f30\u7b97。':'Record the decoder timestamp; estimate from frame position if unavailable.',
'\u4fdd\u5b58\u5931\u8d25：{image_path}':'Failed to save: {image_path}',
'\u5df2\u4fdd\u5b58 {sample_index} \u5f20':'Saved {sample_index} frames',
'\u5236\u4f5c\u603b\u89c8\u56fe；\u4ec5\u603b\u89c8\u7f29\u5c0f，\u5355\u72ec\u4fdd\u5b58\u7684\u5e27\u4fdd\u7559\u539f\u89c6\u9891\u5c3a\u5bf8。':'Build a contact sheet. Only thumbnails are resized; individual frames keep the video resolution.',
'\u65e0\u6cd5\u8bfb\u56de\u5df2\u4fdd\u5b58\u7684\u56fe\u7247：':'Could not read back the saved image: ',
'\u603b\u89c8\u56fe\u4fdd\u5b58\u5931\u8d25。':'Could not save the contact sheet.',
'\u5b8c\u6210：{len(rows)} \u5f20，\u539f\u5c3a\u5bf8 {rows[0][\'width\']} × {rows[0][\'height\']}':'Finished: {len(rows)} frames at the original resolution of {rows[0][\'width\']} × {rows[0][\'height\']}',
'\u56fe\u7247\u76ee\u5f55：':'Frame directory:', '\u65f6\u95f4\u7d22\u5f15：':'Time index:', '\u603b\u89c8\u56fe：':'Contact sheet:',
'24 \u5e27\u68c0\u6d4b\u6539\u8fdb\u8bd5\u9a8c。\u4fdd\u7559\u81ea\u52a8\u7ed3\u679c\u4e0e\u5f85\u590d\u6838\u5019\u9009，\u4e0d\u628a\u6846\u6570\u5f53\u4f5c\u771f\u5b9e\u4eba\u6570。':'Detection refinement on 24 frames. Keep automatic outputs and review candidates separate; box counts are not true person counts.',
'\u5df2\u6838\u5bf9：\u672c\u7247\u5f53\u524d\u65f6\u95f4\u6bb5\u7684\u6709\u6548\u753b\u9762；\u6362\u89c6\u9891\u9700\u91cd\u65b0\u4f30\u8ba1。':'Checked for this interval. Re-estimate the active picture area for other footage.',
'\u53ea\u6309 IoU \u81ea\u52a8\u5220\u9664。\u5305\u542b\u5173\u7cfb\u53e6\u5217\u590d\u6838，\u907f\u514d\u8bef\u5220\u524d\u540e\u906e\u6321\u7684\u4e24\u4e2a\u4eba。':'Automatically suppress by IoU only. Review containment separately to protect distinct overlapping people.',
'\u539f\u56fe\u4e0e\u88c1\u5207\u56fe\u53cc\u8def\u68c0\u6d4b，\u4fdd\u7559\u88c1\u5207\u5bfc\u81f4\u6f0f\u68c0\u65f6\u7684\u539f\u56fe\u8bc1\u636e。':'Detect on both the full image and crop, retaining full-image evidence when cropping causes misses.',
'\u5df2\u6709\u4e3b\u4f53\u8986\u76d6\u7684\u4f4e\u5206\u5c40\u90e8\u6846\u4e0d\u91cd\u590d\u663e\u793a；\u53e6\u7559\u5728\u539f\u59cb\u5019\u9009 JSON。':'Do not display low-score local boxes already covered by a retained subject; keep them in the raw-candidate JSON.',
'accepted \u662f\u9608\u503c\u901a\u8fc7，\u975e\u4eba\u5de5\u786e\u8ba4；\u540c\u5e27\u6846\u53f7\u975e\u89d2\u8272\u8eab\u4efd。\u4f4e\u5206\u5019\u9009\u4e0d\u5e76\u5165\u4eba\u6570。':'Accepted means the score threshold was met, not visually confirmed. Box numbers within a frame are not character IDs. Low-score candidates are not added to person counts.',
'\u53ef\u6539\u4e3a\u672c\u6b21\u8f93\u51fa\u6587\u4ef6\u5939\u4e2d\u7684 role_map.json。':'This may be changed to role_map.json in the result directory.',
'\u753b\u9762\u9605\u8bfb\u8bb0\u5f55：':'Frame-level visual records:', '\u6846\u7ea7\u5df2\u6838\u5bf9：':'Frames with reviewed box assignments:', '\u6846\u7ea7\u5f85\u590d\u6838：':'Frames awaiting box-level review:',
'《\u516b\u6076\u4eba》04:30–22:00：525 \u5f20\u91c7\u6837\u753b\u9762\u7684\u89d2\u8272\u8bb0\u5f55':'The Hateful Eight | 04:30–22:00 | Character records from 525 sampled frames',
'\u89d2\u8272\u7ec4\u5408\u6309\u753b\u9762\u4e0e\u955c\u5934\u4e0a\u4e0b\u6587\u9605\u8bfb；\u8bb0\u5f55\u81f3\u5c11\u53ef\u8fa8\u8ba4\u7684\u89d2\u8272，\u4e0d\u80fd\u66ff\u4ee3\u6846\u4f4d\u7f6e\u590d\u6838。':'Visual and shot-context records show at least the identifiable characters; box locations require separate review.',
'\u81f3\u5c11 {counts[k]} \u5f20':'at least {counts[k]} frames',
'A \u9ed1\u793c\u5e3d／\u519b\u88c5':'A  Military coat', 'B \u7070\u6bdb\u5e3d／\u76ae\u6bdb\u5916\u5957':'B  Grey fur hat', 'C \u6df1\u8272\u6bdb\u5e3d\u89d2\u8272':'C  Dark-fur-hat character', 'D \u8f66\u592b':'D  Driver', '\u53e6\u6709\u4e0d\u786e\u5b9a\u8eab\u4efd':'Other uncertain figures',
'\u89d2\u8272\u51fa\u73b0\u65f6\u95f4\u7ebf：\u6bcf\u4e2a\u70b9\u662f\u4e00\u5f20\u91c7\u6837\u753b\u9762':'Character presence timeline: each dot represents a sampled frame',
'\u7535\u5f71\u65f6\u95f4（\u5206:\u79d2）；\u672a\u63a8\u65ad\u91c7\u6837\u70b9\u4e4b\u95f4\u8fde\u7eed\u51fa\u573a':'Film time (mm:ss); continuous presence between samples is not inferred',
'≥{c} \u5f20':'≥{c} frames',
'\u540c\u6846\u5173\u7cfb：\u53ef\u8fa8\u8ba4\u89d2\u8272\u7684\u91c7\u6837\u5171\u73b0\u4e0b\u754c':'Sampled co-presence: lower bounds for identifiable characters',
'\u540c\u6846\u4e0d\u662f\u5bf9\u8bdd\u6216\u60c5\u611f\u5173\u7cfb；\u8fc7\u5c0f、\u906e\u6321、\u5730\u9762\u4e0d\u660e\u4eba\u4f53\u53ca\u6a21\u7cca\u80cc\u666f\u4eba\u7269\u672a\u5f3a\u884c\u5206\u914d\u8eab\u4efd。\u53f0\u8bcd\u5206\u6790\u5df2\u6309\u8981\u6c42\u6682\u7f13。':'Co-presence does not establish dialogue or emotional relationships. Small, occluded and uncertain figures remain unassigned. Dialogue analysis is deferred.',
'\u4f4d\u7f6e、\u65cb\u8f6c\u548c\u968f\u673a\u79cd\u5b50\u7528\u4e8e\u6784\u56fe，\u4e0d\u7f16\u7801\u65f6\u95f4、\u60c5\u7eea\u6216\u771f\u5b9e\u7a7a\u95f4\u8ddd\u79bb。':'Position, rotation and the random seed control composition, not time, emotion or real spatial distance.',
'\u628a\u66f2\u7ebf\u5f27\u957f\u7cbe\u786e\u7f29\u653e\u5230\u9891\u6b21\u6620\u5c04\u7684\u76ee\u6807\u503c。':'Scale each curve to the target arc length mapped from its appearance count.',
'\u7ec6\u7684\u5f27\u5f62\u8fde\u7ebf\u7f16\u7801\u5171\u540c\u51fa\u73b0\u7684\u91c7\u6837\u5e27\u6570\u91cf；\u6ca1\u6709\u540c\u6846\u8bb0\u5f55\u7684\u7ec4\u5408\u4e0d\u8fde\u7ebf。':'Thin curved links encode shared sample frames. Do not link pairs without recorded co-presence.',
'≥ {counts[k]} \u5e27':'≥ {counts[k]} frames',
'\u4eba\u7269 · \u7ebf\u573a':'Character Line Field',
'《\u516b\u6076\u4eba》04:30–22:00  /  525 \u5e27\u753b\u9762\u9605\u8bfb  /  \u8bd5\u4f5c 01':'The Hateful Eight | 04:30–22:00 | 525-frame visual review | Study 01',
'\u7c97\u66f2\u7ebf：\u89d2\u8272\u51fa\u73b0\u9891\u6b21 → \u957f\u5ea6、\u7c97\u7ec6\u53ca\u5f2f\u66f2\u5e45\u5ea6     \u7ec6\u8fde\u7ebf：\u89d2\u8272\u540c\u6846\u9891\u6b21 → \u8fde\u7ebf\u7c97\u7ec6':'Main curves: appearance count → length, width and curvature     Thin links: co-presence count → width',
'A \u9ed1\u793c\u5e3d／\u519b\u88c5     B \u7070\u6bdb\u5e3d／\u76ae\u6bdb\u5916\u5957     C \u6df1\u8272\u6bdb\u5e3d\u89d2\u8272     D \u8f66\u592b':'A Military coat     B Grey fur hat     C Dark-fur-hat character     D Driver',
'\u9891\u6b21\u662f\u53ef\u8fa8\u8ba4\u89d2\u8272\u7684\u91c7\u6837\u4e0b\u754c；\u66f2\u7ebf\u4f4d\u7f6e\u4e0e\u5f2f\u66f2\u4e3a\u6784\u56fe，\u4e0d\u8868\u793a\u65f6\u95f4、\u60c5\u7eea\u6216\u771f\u5b9e\u7a7a\u95f4\u5173\u7cfb。':'Counts are sampled lower bounds. Curve position and bending are compositional, not measures of time, emotion or spatial relationships.',
'\u5b57\u4f53\u8f6c\u8def\u5f84，\u907f\u514d\u5176\u4ed6\u8f6f\u4ef6\u7f3a\u4e2d\u6587\u5b57\u4f53；\u6240\u6709\u66f2\u7ebf\u4e0e\u8fde\u7ebf\u4fdd\u6301\u77e2\u91cf。':'Convert text to paths for consistent display in other software; retain vector curves and links.',
'\u4eba\u7269\u7ebf\u6761\u56fe_\u8bd5\u4f5c01.png':'character_line_field_study_01_EN.png',
'\u4eba\u7269\u7ebf\u6761\u56fe_\u8bd5\u4f5c01.svg':'character_line_field_study_01_EN.svg',
'\u89d2\u8272\u7ebf\u6761\u53c2\u6570.csv':'character_line_parameters_EN.csv',
'\u540c\u6846\u8fde\u7ebf\u53c2\u6570.csv':'co_presence_link_parameters_EN.csv',
'\u7ed8\u56fe\u6570\u636e\u4e0e\u89c4\u5219.json':'drawing_data_and_rules_EN.json',
'\u516b\u6076\u4eba_YOLO\u6539\u8fdb\u5bf9\u6bd4_\'':'Hateful_Eight_YOLO_Refinement_\'',
'\u516b\u6076\u4eba_\u89d2\u8272\u914d\u827224\u5f20_\'':'Hateful_Eight_Character_Colours_24_\'',
'\u516b\u6076\u4eba_\u4eba\u7269\u7ebf\u6761\u56fe_\u8bd5\u4f5c01_\'':'Hateful_Eight_Line_Field_Study01_\'',
}
# Longest phrases first to preserve complete sentence translations.
def translate_code(source):
 for a,b in sorted(replacements.items(),key=lambda kv:len(kv[0]),reverse=True):source=source.replace(a,b)
 return source

def translate_text(source):
 source=translate_code(source)
 source=re.sub(r'\u5df2\u4fdd\u5b58 (\d+) \u5f20',r'Saved \1 frames',source)
 source=re.sub(r'\u5b8c\u6210：(\d+) \u5f20，\u539f\u5c3a\u5bf8 ',r'Finished: \1 frames at the original resolution of ',source)
 source=source.replace('525 \u5e27','525 frames').replace('54 \u5e27','54 frames').replace('471 \u5e27','471 frames')
 for a,b in [('24 \u5f20\u89d2\u8272\u56fa\u5b9a\u914d\u8272\u603b\u89c8','Consistent character colours across 24 frames'),('\u6539\u8fdb\u540e 24 \u5f20\u68c0\u6d4b\u9884\u89c8','Refined detection overview: 24 frames'),('\u89d2\u8272\u51fa\u573a\u65f6\u95f4\u7ebf\u548c\u540c\u6846\u9891\u6b21','Character presence timeline and co-presence counts'),('\u89d2\u8272\u51fa\u573a\u65f6\u95f4\u7ebf\u4e0e\u540c\u6846\u56fe','Character presence timeline and co-presence diagram'),('24 \u5f20\u4eba\u7269\u68c0\u6d4b\u9884\u89c8','Person detection overview: 24 frames'),('\u62bd\u5e27\u603b\u89c8\u56fe','Extracted-frame contact sheet'),('\u4eba\u7269\u7ebf\u6761\u56fe · \u8bd5\u4f5c01','Character Line Field: Study 01')]:source=source.replace(a,b)
 return source

def walk_output(obj):
 if isinstance(obj,dict):
  return {k:(v if k in ['image/png','image/jpeg','image/svg+xml'] else walk_output(v)) for k,v in obj.items()}
 if isinstance(obj,list):return [walk_output(v) for v in obj]
 if isinstance(obj,str):return translate_text(obj)
 return obj

manifest=[]
for index,(path,name) in enumerate(sources):
 n=json.loads(path.read_text())
 for ci,c in enumerate(n['cells']):
  if c['cell_type']=='markdown':
   assert ci in markdown[index],(index,ci)
   c['source']=markdown[index][ci].splitlines(True)
  else:
   s=translate_code(''.join(c['source']))
   # Keep all source-data and model references. Redirect only generated English exports.
   if ci==1:
    package=f"PACKAGE_DIR = Path({str(DEST)!r})\nEXPORT_ROOT = PACKAGE_DIR / 'generated_outputs'\n"
    if index==0:s=s.replace('from pathlib import Path\n','from pathlib import Path\n'+package)
    else:
     s=s.replace('from pathlib import Path\n','from pathlib import Path\n'+package,1)
     if index==3:s=s.replace('from pathlib import Path\n','from pathlib import Path\n'+package,1) if 'PACKAGE_DIR =' not in s else s
   if index==0 and ci==2:
    s=s.replace('OUTPUT_ROOT = Path("/Users/luoyongsheng/Documents/ChatGPT/coding skill/outputs")','OUTPUT_ROOT = EXPORT_ROOT')
   if index in [1,2,4]:s=s.replace("RUN=ROOT/'outputs'/(","RUN=EXPORT_ROOT/(")
   if index==3 and ci==2:s=s.replace('RUN / "full_visual_timeline_and_coframes.png"','PACKAGE_DIR / "assets" / "full_visual_timeline_and_coframes_EN.png"')
   if index==3 and ci==6:
    s=s.replace("from pathlib import Path\n","from pathlib import Path\n"+f"PACKAGE_DIR = Path({str(DEST)!r})\nEXPORT_DIR = PACKAGE_DIR / 'generated_outputs' / 'visual_analysis'\nEXPORT_DIR.mkdir(parents=True, exist_ok=True)\n",1)
    for filename in ['visually_observed_coframes.csv','visually_observed_coframe_evidence.csv']:
     s=s.replace("RUN/'"+filename+"'","EXPORT_DIR/'"+filename+"'")
    s=s.replace("RUN/'full_visual_timeline_and_coframes.png'","EXPORT_DIR/'full_visual_timeline_and_coframes_EN.png'")
    s=s.replace("[.12,.58,.78,.27]","[.17,.58,.73,.27]")
    s=s.replace("fig.text(.05,.025,","fig.text(.05,.025,")
   c['source']=s.splitlines(True)
   c['outputs']=walk_output(c.get('outputs',[]))
 n['metadata']['translation']={'language':'en','source_notebook':str(path),'note':'Narrative, comments, messages and chart labels translated; source paths, film images and burned-in subtitles preserved. Generated exports redirected to this package.'}
 # Explain dependencies without executing any embedded installation or processing instructions.
 note='''\n> English edition: explanations, code comments, messages and chart labels have been translated. Existing source-data and model paths are retained. Original film images and burned-in subtitles are unchanged. New exports go to `generated_outputs` in this package. Saved results are preserved; the extraction and detection workflows were not rerun for translation.\n'''
 n['cells'][0]['source']+=note.splitlines(True)
 target=STAGE/name;target.write_text(json.dumps(n,ensure_ascii=False,indent=1))
 manifest.append({'order':index+1,'source':str(path),'english_notebook':name,'cells':len(n['cells'])})
(STAGE/'translation_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
(ROOT/'work/english_notebook_package.json').write_text(json.dumps({'stage':str(STAGE),'destination':str(DEST),'manifest':manifest},ensure_ascii=False,indent=2))
print(STAGE)
