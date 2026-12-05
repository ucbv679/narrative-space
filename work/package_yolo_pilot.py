from pathlib import Path
import json,base64,csv
root=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill')
r=json.loads((root/'work/yolo_pilot_result.json').read_text())
out=Path(r['run_dir'])
intro='''# The Hateful Eight: 24-frame YOLO pilot

Sample 24 frames from 04:30 to 22:00. YOLO26n detects people on the full-size frames at 0.25 confidence and 1280 px on CPU. The cyan lines mark estimated letterbox boundaries. Inspect the flagged missed detections and duplicate boxes.'''
source=(root/'work/yolo_pilot.py').read_text()
log=(root/'work/yolo_pilot.log').read_text()
n={'nbformat':4,'nbformat_minor':5,'metadata':{'kernelspec':{'display_name':'Python 3.12 (Workshop 2)','language':'python','name':'workshop2-py312'},'language_info':{'name':'python','version':'3.12.10'}},'cells':[
{'id':'intro','cell_type':'markdown','metadata':{},'source':intro.splitlines(True)},
{'id':'pilot','cell_type':'code','metadata':{},'execution_count':1,'source':source.splitlines(True),'outputs':[{'output_type':'stream','name':'stdout','text':log.splitlines(True)}]},
{'id':'preview','cell_type':'code','metadata':{},'execution_count':2,'source':['from IPython.display import display, Image\n','display(Image(filename=str(PREVIEW_PATH)))\n'],'outputs':[{'output_type':'display_data','metadata':{},'data':{'image/jpeg':base64.b64encode(Path(r['preview']).read_bytes()).decode(),'text/plain':['Person detection preview for 24 frames']}}]}
]}
(out/'YOLO\u4eba\u7269\u68c0\u6d4b_24\u5f20\u8bd5\u8dd1.ipynb').write_text(json.dumps(n,ensure_ascii=False,indent=1))
(out/'\u7ed3\u679c\u8bf4\u660e.md').write_text(intro+'''\n## \u6587\u4ef6\n\n- `detection_preview.jpg`：24 \u5f20\u5e26\u6846\u603b\u89c8。\n- `annotated/`：24 \u5f20\u539f\u5c3a\u5bf8\u5e26\u6846\u56fe。\n- `frame_summary.csv`：\u6bcf\u5f20\u68c0\u6d4b\u6570\u548c\u65f6\u95f4\u6233。\n- `person_boxes.csv`：45 \u4e2a\u5019\u9009\u6846\u7684\u4f4d\u7f6e、\u7f6e\u4fe1\u5ea6\u53ca\u76f8\u5bf9\u753b\u9762\u5750\u6807。\n- `manual_review.csv`：\u521d\u6b65\u4eba\u5de5\u76ee\u89c6\u68c0\u67e5\u95ee\u9898。\n- `YOLO\u4eba\u7269\u68c0\u6d4b_24\u5f20\u8bd5\u8dd1.ipynb`：\u53ef\u91cd\u590d\u8fd0\u884c\u7684\u4ee3\u7801\u4e0e\u672c\u6b21\u8f93\u51fa。\n\n\u672c\u6b21 24 \u5f20\u4e2d，21 \u5f20\u6709\u68c0\u51fa，3 \u5f20\u65e0\u68c0\u51fa；\u65e0\u68c0\u51fa\u5206\u522b\u4e3a 04:30 \u9ed1\u753b\u9762、12:04 \u9a6c\u5339\u753b\u9762、18:10 \u4eba\u7269\u9762\u90e8\u8fd1\u666f。\u524d\u4e24\u5f20\u5c5e\u4e8e\u5408\u7406\u7a7a\u7ed3\u679c，\u6700\u540e\u4e00\u5f20\u662fClear miss。\u68c0\u6d4b\u662f\u5426\u5b8c\u6574\u4ecd\u9700\u9010\u56fe\u6838\u5bf9。\n''')
with (out/'manual_review.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.writer(f);w.writerow(['time_label','issue','review_status'])
 for row in [('04:30','Black frame. Zero boxes is expected.','Initial visual check'),('11:20','The foreground figure facing away appears to be missed.','Needs review'),('12:04','Horse close-up. Zero person boxes is expected.','Initial visual check'),('13:36','Multiple boxes appear in a single-person close-up. Some overlap or cover partial regions.','Needs review'),('17:24','Overlapping candidates may be duplicate detections.','Needs review'),('18:10','A visible face produced no detection.','Clear miss')]:w.writerow(row)
rows=list(csv.DictReader((out/'frame_summary.csv').open(encoding='utf-8-sig')))
boxes=list(csv.DictReader((out/'person_boxes.csv').open(encoding='utf-8-sig')))
assert len(rows)==24 and len(boxes)==45
assert sum(int(x['person_count']) for x in rows)==45
assert all(Path(x['annotated_image']).is_file() for x in rows)
print('Verified 24 annotated images and 45 detections. Saved the notebook and visual review notes.')
print(out)
