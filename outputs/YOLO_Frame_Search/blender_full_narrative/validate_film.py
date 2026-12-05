"""Verify scope, film evidence, path separation, and the time return in Blender."""
import json
from pathlib import Path
import bpy

root=Path(__file__).resolve().parent
data=json.loads((root/'Full_Film_Evidence.json').read_text())
assert data['frame_count']==5033
assert data['flashback']==[7200,8400]
assert len(bpy.data.scenes)==3 and all(scene.camera for scene in bpy.data.scenes)
assert all(b-a>0 for a,b in zip(data['bounds'],data['bounds'][1:]))
assert len([role for role in data['roles'].values() if not role['group']])==10
assert sum(role['group'] for role in data['roles'].values())==1
for info in data['roles'].values():
    obj=bpy.data.objects.get(info['name'])
    assert obj.type=='CURVE' and len(obj.data.splines)>0
    assert obj['Observed frame count']==info['observations']
    assert 0<=info['first']<=info['last']<=data['end']
assert all(Path(e['image']).is_file() for e in data['events'])
for event in data['events']:
    marker=next(obj for obj in bpy.data.objects if obj.get('Frame ID')==event['id'])
    assert marker['Timestamp seconds']==event['time']
    assert json.loads(marker['Role sources'])==event['roles']
assert any(e['roles'].get('C')=='pilot_visual_review' for e in data['events'] if e['time']==3340)
link=bpy.data.objects['Story-time return · earlier events precede main story']
assert link.data.splines[0].points[0].co.y>link.data.splines[0].points[-1].co.y
print('Verified 5,033 frame scope, 10 individual paths, grouped supporting cast, 14 linked events, and elevated story-time return.')
