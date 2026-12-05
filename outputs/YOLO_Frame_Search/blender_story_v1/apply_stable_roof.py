"""Apply the simple stable gable, leaving all character curves and animation intact."""
import bpy,json
from pathlib import Path
ROOT=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill/outputs/YOLO_Frame_Search/blender_story_v1')
s=bpy.context.scene
old=[o for o in s.objects if any(o.name.startswith(p+'stable') for p in ['Envelope - ','Pillar - ','Time tick - '])]
material=old[0].data.materials[0]
for obj in old:bpy.data.objects.remove(obj,do_unlink=True)
c=bpy.data.curves.new('Stable - simple gable outline','CURVE');c.dimensions='3D';c.bevel_depth=.024;c.bevel_resolution=3
for edge in json.loads((ROOT/'stable_outline.json').read_text()):
    spline=c.splines.new('POLY');spline.points.add(1)
    for p,v in zip(spline.points,edge):p.co=(v['x'],v['y'],v['z'],1)
obj=bpy.data.objects.new('Envelope - stable - triangle roof',c);s.collection.objects.link(obj);c.materials.append(material)
s['stable_shape']='Simple triangular double-pitched roof, ridge 8 / eaves 6.7, wire outline only.'
