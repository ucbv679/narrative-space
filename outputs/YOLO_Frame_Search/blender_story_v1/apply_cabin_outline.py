"""Reference-based cabin linework; character trajectories and snow ground are preserved."""
import bpy,json
from pathlib import Path
ROOT=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill/outputs/YOLO_Frame_Search/blender_story_v1')
source=bpy.context.scene
scene=source.copy();scene.name='The Hateful Eight - Cabin Outline v4';objects={}
for old in list(scene.collection.objects):
    obj=old.copy()
    if old.data:obj.data=old.data.copy()
    scene.collection.objects.unlink(old);scene.collection.objects.link(obj);objects[old]=obj
for old,obj in objects.items():
    if old.parent in objects:obj.parent=objects[old.parent]
scene.camera=objects.get(source.camera,source.camera);scene.world=source.world.copy();bpy.context.window.scene=scene
old_wire=[o for o in scene.objects if any(o.name.startswith(prefix+'lodge') for prefix in ['Envelope - ','Pillar - ','Time tick - '])]
material=old_wire[0].data.materials[0]
for obj in old_wire:bpy.data.objects.remove(obj,do_unlink=True)
segments=json.loads((ROOT/'cabin_outline.json').read_text())
c=bpy.data.curves.new('Cabin reference - simple linework','CURVE');c.dimensions='3D';c.bevel_depth=.024;c.bevel_resolution=3
for edge in segments:
    s=c.splines.new('POLY');s.points.add(1)
    for p,v in zip(s.points,edge):p.co=(v['x'],v['y'],v['z'],1)
obj=bpy.data.objects.new('Cabin - central gable and lower side roofs',c);scene.collection.objects.link(obj);c.materials.append(material)
obj['reference']='User film still: central high gable, lower side roofs, simple outline only'
obj['style']='Outline, ridge, doorway and upper window. No opaque walls or roof surfaces.'
scene['cabin_shape']='High central gable with lower side roofs, matching supplied reference silhouette. Diagram proportions retain the existing time-height scale.'
scene.frame_set(1200);scene.render.filepath=str(ROOT/'Cabin_Outline_v4_Preview.png')
bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'The_Hateful_Eight_Cabin_Outline_v4.blend'))
print('Saved',scene.name,'wire segments',len(segments),'character curves',len([o for o in scene.objects if o.get('role_id')]))
