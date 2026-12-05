"""Replace only the coach envelope with reference-based stagecoach linework."""
import bpy,json
from pathlib import Path
ROOT=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill/outputs/YOLO_Frame_Search/blender_story_v1')
s=bpy.context.scene
before={o.get('role_id'):[tuple(p.co) for p in o.data.splines[0].points] for o in s.objects if o.get('role_id')}
old=[o for o in s.objects if any(o.name.startswith(p+'coach') for p in ['Envelope - ','Pillar - ','Time tick - '])]
material=old[0].data.materials[0]
for o in old:bpy.data.objects.remove(o,do_unlink=True)
c=bpy.data.curves.new('Stagecoach - simple reference linework','CURVE');c.dimensions='3D';c.bevel_depth=.022;c.bevel_resolution=3
edges=json.loads((ROOT/'coach_outline.json').read_text())
for edge in edges:
    spline=c.splines.new('POLY');spline.points.add(1)
    for p,v in zip(spline.points,edge):p.co=(v['x'],v['y'],v['z'],1)
o=bpy.data.objects.new('Envelope - coach - stagecoach with spoked wheels',c);s.collection.objects.link(o);c.materials.append(material)
o['reference']='User film still: enclosed stagecoach, forward driver bench, windows, roof luggage and spoked wheels'
o['style']='Simple wire outline, no opaque surfaces or characters.'
after={o.get('role_id'):[tuple(p.co) for p in o.data.splines[0].points] for o in s.objects if o.get('role_id')}
assert before==after
s['coach_shape']='Stagecoach silhouette with driver bench, windows, roof luggage, four spoked wheels. Existing footprint and 5.5 height retained.'
s.render.filepath=str(ROOT/'Cabin_Outline_v4_Preview.png')
bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'The_Hateful_Eight_Cabin_Outline_v4.blend'))
print('Stagecoach outline',len(edges),'segments; all character curve coordinates unchanged')
