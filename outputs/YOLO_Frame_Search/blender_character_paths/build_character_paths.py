"""Place six source-linked role paths in the existing abstract narrative space."""
import json
from math import tau, sin, cos, floor
from pathlib import Path
import sqlite3
import bpy
from mathutils import Vector

OUT=Path(__file__).resolve().parent
APP=OUT.parent
SCENES=list(bpy.data.scenes)
OVERVIEW=bpy.data.scenes['01 · Abstract narrative']
PLAN=bpy.data.scenes['02 · Routes and void']
FIRST=bpy.data.scenes['03 · First encounter']
RETURN=bpy.data.scenes['04 · Return view']
EVENTS=[
    dict(key='01',time=3302,position=(0,-8.82),roles=['B','C','E'],label='Convergence'),
    dict(key='02',time=3340,position=(-4.6,-3.42),roles=['B','C'],label='Pair'),
    dict(key='03',time=3500,position=(.62,5.41),roles=['A','G'],label='Parallel group'),
    dict(key='04',time=3630,position=(4.33,4.73),roles=['E','H'],label='Reunion'),
]
ROLES={
    'A':('Marquis','#19BCEE'), 'B':('John','#E88C45'), 'C':('Daisy','#C678E6'),
    'E':('Chris','#EDCF46'), 'G':('Bob','#55D2A3'), 'H':('Old man','#9FA5F9'),
}
with sqlite3.connect(f'file:{APP}/data/frame_index.sqlite3?mode=ro',uri=True) as db:
    for event in EVENTS:
        frame=db.execute('SELECT id,image_path FROM frames WHERE dataset_id=1 AND time_seconds=?',(event['time'],)).fetchone()
        matches=dict(db.execute('SELECT role,source FROM frame_roles WHERE frame_id=?',(frame[0],)))
        event.update(frame_id=frame[0], image_path=frame[1],
                     database_evidence={role:matches.get(role) for role in event['roles']})
    flash=db.execute('SELECT start_seconds,end_seconds FROM narrative_flashbacks WHERE dataset_id=1').fetchone()

def group(name):
    coll=bpy.data.collections.new(name)
    for scene in SCENES:
        scene.collection.children.link(coll)
    return coll

paths=group('Characters · one route per role')
nodes=group('Events · linked to film time')
waypoints=group('Supporting shot anchors')
for obj in list(bpy.data.objects):
    if obj.name.startswith('Trajectory') or obj.name in ('Approach','Convergence point'):
        bpy.data.objects.remove(obj,do_unlink=True)

def color(code):
    def linear(c):
        return c/12.92 if c<=.04045 else ((c+.055)/1.055)**2.4
    return tuple(linear(int(code[i:i+2],16)/255) for i in (1,3,5))

def material(name,code):
    c=color(code)
    m=bpy.data.materials.new(name)
    m.diffuse_color=(*c,1)
    m.use_nodes=True
    bsdf=m.node_tree.nodes.get('Principled BSDF')
    bsdf.inputs['Base Color'].default_value=(*c,1)
    bsdf.inputs['Emission Color'].default_value=(*c,1)
    bsdf.inputs['Emission Strength'].default_value=.24
    return m

mats={key:material(name,hexcode) for key,(name,hexcode) in ROLES.items()}
edge=material('Event ring','#E9E5D7')
ink=material('Event number','#E9E5D7')

def curve_object(name,coll,mat,radius):
    path=bpy.data.curves.new(name,'CURVE')
    path.dimensions='3D'
    path.bevel_depth=radius
    path.bevel_resolution=3
    path.materials.append(mat)
    obj=bpy.data.objects.new(name,path)
    coll.objects.link(obj)
    return obj

def line(obj,points,cycle=False,z=.16):
    points=list(points)
    s=obj.data.splines.new('POLY')
    s.points.add(len(points)-1)
    for bp,p in zip(s.points,points):
        bp.co=(*p,z,1)
    s.use_cyclic_u=cycle

def dashed(obj,points,dash=.40,gap=.21):
    pts=[Vector(p) for p in points]
    lengths=[0.]
    for a,b in zip(pts,pts[1:]):
        lengths.append(lengths[-1]+(b-a).length)
    def sample(distance):
        for i in range(1,len(pts)):
            if distance<=lengths[i]+1e-8:
                span=lengths[i]-lengths[i-1]
                return pts[i-1].lerp(pts[i],(distance-lengths[i-1])/span)
        return pts[-1]
    start=0.
    while start<lengths[-1]-1e-6:
        stop=min(start+dash,lengths[-1])
        corners=[pts[i] for i,x in enumerate(lengths) if start<x<stop]
        line(obj,[sample(start),*corners,sample(stop)])
        start+=dash+gap

# Marks are evidence locations in the design diagram. Across cuts, the route
# remains one named object per person and its continuation is dashed.
tracks={
    'B':dict(times=[3302,3340],anchors=[(-.30,-8.91),(-4.58,-3.58)],
             travel=[(-.66,-8.85),(-5.45,-7.55),(-5.25,-5.83),(-4.58,-3.84)]),
    'C':dict(times=[3302,3340],anchors=[(-.20,-8.56),(-4.36,-3.28)],
             travel=[(-.61,-8.50),(-5.04,-7.30),(-4.94,-5.81),(-4.36,-3.56)]),
    'E':dict(times=[3302,3390,3630],anchors=[(.37,-8.78),(8.50,1.27),(4.19,4.79)],
             travel=[(.72,-8.69),(5.30,-8.20),(8.20,-6.30),(8.50,1.27),
                     (8.51,5.85),(5.20,5.86),(4.51,5.02)]),
    'H':dict(times=[3390,3620,3630],anchors=[(8.86,1.05),(6.70,6.24),(4.49,4.62)],
             travel=[(8.89,1.40),(8.89,6.24),(6.70,6.24),(5.29,6.24),(4.81,4.93)]),
    'A':dict(times=[3440,3500],anchors=[(-3.37,5.06),(.36,5.37)],
             travel=[(-3.02,5.08),(-1.41,5.27),(.12,5.34)]),
    'G':dict(times=[3480,3500],anchors=[(-2.72,6.18),(.91,5.52)],
             travel=[(-2.38,6.14),(-.95,5.94),(.67,5.56)]),
}

def dot(name,position,mat,collection=nodes,radius=.12,z=.18):
    x,y=position
    obj=curve_object(name,collection,mat,.024)
    line(obj,[(x+.99*radius*cos(tau*k/24),y+.99*radius*sin(tau*k/24)) for k in range(24)],True,z=z)
    return obj

for key,spec in tracks.items():
    name,hexcode=ROLES[key]
    obj=curve_object(name,paths,mats[key],.053)
    start,*rest=spec['anchors']
    finish=rest[-1]
    line(obj,[start,spec['travel'][0]])
    dashed(obj,spec['travel'])
    line(obj,[spec['travel'][-1],finish])
    obj['Film seconds']=spec['times']
    obj['Meaning']='Solid marks indicate selected evidence nodes. Dashes indicate designed links across footage gaps.'
    for index,(position,t) in enumerate(zip(spec['anchors'],spec['times'])):
        coll=nodes if t in {event['time'] for event in EVENTS} else waypoints
        marker=dot(f'{name} · {t//60:02}:{t%60:02}',position,mats[key],coll)
        marker['Film time seconds']=t

for event in EVENTS:
    x,y=event['position']
    obj=curve_object(event['key']+' · '+event['label'],nodes,edge,.027)
    line(obj,[(x+.66*cos(tau*k/48),y+.66*sin(tau*k/48)) for k in range(48)],True,z=.15)
    obj['Source frame']=event['frame_id']
    obj['Film seconds']=event['time']
    obj['Roles']=', '.join(ROLES[r][0] for r in event['roles'])
    font=bpy.data.curves.new('Event '+event['key'],'FONT')
    font.body=event['key']
    font.size=.42
    font.align_x='CENTER'
    font.materials.append(ink)
    label=bpy.data.objects.new('Event '+event['key'],font)
    label.location=(x,y+.78,.075)
    nodes.objects.link(label)

for scene in SCENES:
    scene['Path reading']='Six sampled characters. Paths are independent from the amber audience route.'
    scene['Timeline reading']='Film playback order inside the selected excerpt. Abstract reveal uses the earlier-events mechanism.'
    scene['Prior events seconds']=list(flash)
FIRST['Reveal']='04 is hidden behind the viewing plane. The teal fragment can be seen through the slit.'
RETURN['Reveal']='The visitor sees the withheld amber element and the later conversation node from the elevated return.'
OVERVIEW['Event evidence']=json.dumps([{k:v for k,v in e.items() if k!='image_path'} for e in EVENTS])
(OUT/'event_evidence.json').write_text(json.dumps(dict(events=EVENTS,roles=ROLES,tracks=tracks,flashback=flash),indent=2))

for scene,file in [(OVERVIEW,'01_Character_Paths.png'),(PLAN,'02_Character_Plan.png'),
                   (FIRST,'03_First_Encounter.png'),(RETURN,'04_Revealed_Node.png')]:
    bpy.context.window.scene=scene
    scene.cycles.samples=12
    scene.render.filepath=str(OUT/file)
    for obj in bpy.data.collections['Viewing · Reveal and conceal'].objects:
        if obj.type=='CURVE':
            obj.hide_render=scene in (FIRST,RETURN)
    bpy.context.view_layer.update()
    bpy.ops.render.render(scene=scene.name,write_still=True)

for obj in bpy.data.collections['Viewing · Reveal and conceal'].objects:
    obj.hide_render=False
bpy.context.window.scene=OVERVIEW
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'Abstract_Narrative_Character_Paths.blend'))
