from pathlib import Path
import json,csv,base64
root=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill')
r=json.loads((root/'work/yolo_refine_result.json').read_text())
out=Path(r['run_dir'])
intro='''# The Hateful Eight: Refining Person Detection on 24 Frames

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

> English edition: explanations, code comments, messages and chart labels have been translated. Existing source-data and model paths are retained. Original film images and burned-in subtitles are unchanged. New exports go to `generated_outputs` in this package. Saved results are preserved; the extraction and detection workflows were not rerun for translation.
'''
(out/'\u6539\u8fdb\u8bf4\u660e.md').write_text(intro)
review=[
['06:00','low_confidence','reject','The new orange box is part of the horse. Keep nested boxes for the two overlapping people.'],
['06:46','accepted','needs_review','The tiny green box at the right edge may be part of a horse. It remains in the automatic output.'],
['10:34','missing','unresolved','The partially visible person outside the window is still missed.'],
['11:20','missing','unresolved','The foreground figure facing away is still missed.'],
['12:04','low_confidence','reject','A low-score candidate marks the horse as a person.'],
['12:50','missing','unresolved','One of the two partially visible people at left was missed.'],
['13:36','accepted','reject_left_wall','The wall at left is a false positive. The single-person close-up still has two automatic boxes.'],
['15:06','deduplication','improved','Two boxes reduced to one, consistent with the single-person close-up.'],
['15:52','low_confidence','uncertain','The region at right is ambiguous and excluded from the count.'],
['16:38','low_confidence','reject_duplicate','The left orange box duplicates part of an existing person detection.'],
['17:24','deduplication','improved','Four boxes reduced to three, preserving both overlapping people at left.'],
['18:10','low_confidence','confirmed_person','The orange candidate at about 0.16 is visually confirmed as a person. The automatic table keeps its review status.']]
with (out/'manual_review.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.writer(f);w.writerow(['time_label','candidate_type','visual_review_decision','note']);w.writerows(review)
(out/'face_detector_trial.json').write_text((root/'work/face_trial.json').read_text())
source=(root/'work/yolo_refine.py').read_text()
(out/'yolo_refine.py').write_text(source)
nb={'nbformat':4,'nbformat_minor':5,'metadata':{'kernelspec':{'display_name':'Python 3.12 (Workshop 2)','language':'python','name':'workshop2-py312'},'language_info':{'name':'python','version':'3.12.10'}},'cells':[
{'id':'intro','cell_type':'markdown','metadata':{},'source':intro.splitlines(True)},
{'id':'analysis','cell_type':'code','metadata':{},'source':source.splitlines(True),'execution_count':1,'outputs':[{'output_type':'stream','name':'stdout','text':(root/'work/yolo_refine.log').read_text().splitlines(True)}]},
{'id':'preview','cell_type':'code','metadata':{},'source':['from IPython.display import display, Image\n','display(Image(filename=str(RUN / "improved_preview.jpg")))\n'],'execution_count':2,'outputs':[{'output_type':'display_data','metadata':{},'data':{'image/jpeg':base64.b64encode((out/'improved_preview.jpg').read_bytes()).decode(),'text/plain':['Refined detection preview for 24 frames']}}]}
]}
(out/'YOLO\u4eba\u7269\u68c0\u6d4b_\u6539\u8fdb\u5bf9\u6bd4.ipynb').write_text(json.dumps(nb,ensure_ascii=False,indent=1))
print(out)
