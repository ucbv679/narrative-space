"""Synchronize cabin shape, architectural scale and trajectories with the web model."""
import bpy,json
from pathlib import Path
from mathutils import Vector
root=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill/outputs/YOLO_Frame_Search/blender_story_v1')
s=bpy.context.scene
g=json.loads((root/'cabin_geometry_v4.json').read_text());edges=json.loads((root/'cabin_outline.json').read_text())
obj=next(o for o in s.objects if o.name.startswith('Cabin - central'))
for spline,edge in zip(obj.data.splines,edges):
    for p,v in zip(spline.points,edge):p.co=(v['x'],v['y'],v['z'],1)
layouts={b['location']:b['layout'] for b in g['boxes']}
for place,height in [('stable',8),('coach',5.5)]:
    curves=[o for o in s.objects if any(o.name.startswith(prefix+place) for prefix in ['Envelope - ','Pillar - ','Time tick - '])]
    oldheight=max(p.co.z for o in curves for spline in o.data.splines for p in spline.points)
    base=next(o for o in s.objects if o.name.startswith('Location base - '+place));dx=layouts[place][0]-base.location.x;dy=layouts[place][1]-base.location.y
    for o in curves:
        for spline in o.data.splines:
            for p in spline.points:p.co.x+=dx;p.co.y+=dy;p.co.z*=height/oldheight
for place,layout in layouts.items():
    x,y,w,d=layout;base=next(o for o in s.objects if o.name.startswith('Location base - '+place));base.location.x=x;base.location.y=y;base.dimensions=(w,d,base.dimensions.z)
    for o in s.objects:
        if o.name.startswith('Label - '+place):o.location.x=x-w/2;o.location.y=y-d/2-.6
        if o.name.startswith('Count - '+place):o.location.x=x-w/2;o.location.y=y-d/2-.97
byrole={r['id']:r for r in g['lines']}
for o in s.objects:
    role=o.get('role_id')
    if role in byrole:
        points=byrole[role]['points'];assert len(o.data.splines[0].points)==len(points)
        for bp,p in zip(o.data.splines[0].points,points):bp.co=(p['x'],p['y'],p['z'],1)
for r in g['lines']:
    dot=next(o for o in s.objects if o.name.startswith('Moving marker - '+r['name']))
    dot.animation_data_clear();keys={max(1,min(1200,1+round(1199*(p['t']-g['start'])/max(1,g['end']-g['start'])))):(p['x'],p['y'],p['z']) for p in r['points']}
    for frame,co in sorted(keys.items()):dot.location=co;dot.keyframe_insert(data_path='location',frame=frame)
    if dot.animation_data and dot.animation_data.action:
        for fc in dot.animation_data.action.fcurves:
            for k in fc.keyframe_points:k.interpolation='LINEAR'
    for f,hidden in [(1,True),(max(1,min(keys)-1),True),(max(2,min(keys)),False),(min(1200,max(keys)+1),True)]:dot.hide_render=hidden;dot.keyframe_insert(data_path='hide_render',frame=f)
for origin in g['origins']:
    marker=next(o for o in s.objects if o.name.startswith('Film origin - '+origin['name']))
    marker.location=(origin['x'],origin['y'],origin['z'])
    for o in s.objects:
        if o.name.startswith('Origin label - '+origin['name']+' '):o.location=(origin['x']-.35,origin['y']+(-.3 if ' name' in o.name else -.57),origin['z']+.015)
s['cabin_footprint_fraction']=.25;s['architectural_dimensions']='Snow base 21x18; cabin 10.5x9; stable ridge 8, eaves 6.7; coach height 5.5; cabin eaves 11.3, ridge 13.8'
s['cabin_shape']='Low central gable and lower side roofs, simple wire outline from user reference. Original shared indoor time-height scale restored.'
s.camera.rotation_euler=(Vector((0,0,4.8))-s.camera.location).to_track_quat('-Z','Y').to_euler()
s.camera.data.ortho_scale=34.2
s.frame_set(1200);s.render.filepath=str(root/'Cabin_Outline_v4_Preview.png')
bpy.ops.wm.save_as_mainfile(filepath=str(root/'The_Hateful_Eight_Cabin_Outline_v4.blend'))
print('Cabin footprint',10.5*9,'base',21*18,'ratio',.25,'stable ridge',8,'coach height',5.5)
