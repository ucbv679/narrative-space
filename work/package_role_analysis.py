from pathlib import Path
import json,base64,csv
root=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill')
r=json.loads((root/'work/role_analysis_result.json').read_text());out=Path(r['run_dir'])
intro='''# The Hateful Eight: Character Presence and Co-Presence

This study uses 24 manually annotated frames sampled from 04:30 to 22:00. Its counts describe those samples.

- `role_timeline.png` marks individual samples and flags unresolved regions.
- `coframe_network.png` links characters who share a frame. Link widths and labels encode shared sample counts.
- `role_analysis_overview.png` combines both views.

| Pair | Shared sampled frames |
|---|---:|
| A–B | 9 |
| A–C | 6 |
| A–D | 2 |
| B–C | 10 |
| B–D | 0 |
| C–D | 0 |

The four roles appear in 15, 13, 11 and 4 frames respectively. Four unresolved regions remain unassigned. The CSV exports provide the presence matrix, pair counts and timestamped evidence.
'''
(out/'\u5206\u6790\u8bf4\u660e.md').write_text(intro)
source=(root/'work/analyse_role_presence.py').read_text()
(out/'analyse_role_presence.py').write_text(source)
nb={'nbformat':4,'nbformat_minor':5,'metadata':{'kernelspec':{'display_name':'Python 3.12 (Workshop 2)','language':'python','name':'workshop2-py312'},'language_info':{'name':'python','version':'3.12.10'}},'cells':[
{'id':'intro','cell_type':'markdown','metadata':{},'source':intro.splitlines(True)},
{'id':'analyse','cell_type':'code','metadata':{},'execution_count':1,'source':source.splitlines(True),'outputs':[{'output_type':'stream','name':'stdout','text':(root/'work/role_analysis.log').read_text().splitlines(True)}]},
{'id':'preview','cell_type':'code','metadata':{},'execution_count':2,'source':['from IPython.display import display, Image\n','display(Image(filename=str(RUN / "role_analysis_overview.png")))\n'],'outputs':[{'output_type':'display_data','metadata':{},'data':{'image/png':base64.b64encode((out/'role_analysis_overview.png').read_bytes()).decode(),'text/plain':['\u89d2\u8272\u51fa\u573a\u65f6\u95f4\u7ebf\u548c\u540c\u6846\u9891\u6b21']}}]}
]}
(out/'\u89d2\u8272\u65f6\u95f4\u7ebf\u4e0e\u540c\u6846.ipynb').write_text(json.dumps(nb,ensure_ascii=False,indent=1))
rows=list(csv.DictReader((out/'role_presence_matrix.csv').open(encoding='utf-8-sig')))
evidence=list(csv.DictReader((out/'coframe_evidence.csv').open(encoding='utf-8-sig')))
assert len(rows)==24
lookup={x['filename']:x for x in rows}
for e in evidence:
 frame=lookup[e['source_filename']]
 assert frame[e['role_1']]=='1' and frame[e['role_2']]=='1'
 assert frame['time_label']==e['time_label']
for e in r['coframes']:
 actual=sum(x['role_1']==e['role_1'] and x['role_2']==e['role_2'] for x in evidence)
 assert actual==e['sampled_coframes']
print('Verified character IDs and timestamps for all 24 frames and their co-presence evidence.')
print(out)
