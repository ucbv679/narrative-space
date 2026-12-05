"""Translate the movie's scene relationships into an architectural prototype."""
from pathlib import Path
import sqlite3
import sys
import bpy
from mathutils import Vector, Matrix

OUT=Path(__file__).resolve().parent
DB=OUT.parent/'data/frame_index.sqlite3'
with sqlite3.connect(f'file:{DB}?mode=ro',uri=True) as db:
    flash=db.execute('SELECT start_seconds,end_seconds FROM narrative_flashbacks WHERE dataset_id=1').fetchone()
    def roles(frame):
        return {row[0] for row in db.execute('SELECT role FROM frame_roles WHERE frame_id=?',(frame,))}
    assert flash==(7200,8400)
    assert {'A','B','C'}<=roles(1650) and {'E','H'}<=roles(1816)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene=bpy.context.scene
scene.name='01 · Spatial overview'
scene.render.engine='CYCLES'
scene.cycles.device='CPU'
scene.cycles.samples=14
scene.cycles.use_denoising=True
scene.render.image_settings.file_format='PNG'
scene.render.resolution_percentage=100
scene.world=bpy.data.worlds.new('Neutral daylight')
scene.world.use_nodes=True
scene.world.node_tree.nodes.get('Background').inputs[0].default_value=(.72,.79,.85,1)
scene.world.node_tree.nodes.get('Background').inputs[1].default_value=.5

def collection(name):
    group=bpy.data.collections.new(name)
    scene.collection.children.link(group)
    return group

base=collection('Architecture · Ground and openings')
gaze=collection('Viewing · Reveal and conceal')
time=collection('Time · Earlier events loop')
relationships=collection('Relationships · Meeting and separation')
text=collection('Plan annotations')
cameras=collection('Study cameras and lights')

def move_to(obj,group):
    for owner in list(obj.users_collection):
        owner.objects.unlink(obj)
    group.objects.link(obj)

def material(name,color,roughness=.8):
    mat=bpy.data.materials.new(name)
    mat.diffuse_color=(*color,1)
    mat.use_nodes=True
    bsdf=mat.node_tree.nodes.get('Principled BSDF')
    bsdf.inputs['Base Color'].default_value=(*color,1)
    bsdf.inputs['Roughness'].default_value=roughness
    return mat

plaster=material('Plaster · threshold walls',(.65,.61,.52))
ground=material('Base · cold grey',(.17,.22,.22))
paving=material('Shared floor',(.43,.45,.39))
ink=material('Plan labels',(.062,.10,.095))
amber=material('Time route · amber',(.78,.39,.075))
plum=material('Relationship routes · plum',(.42,.14,.30))
teal=material('Sightline · teal',(.036,.43,.43))
wood=material('Quiet alcove · warm wood',(.44,.24,.115))
brass=material('Sightline target',(.74,.55,.20))

def block(name,center,size,material,group=base,edge=.035):
    bpy.ops.mesh.primitive_cube_add(size=1,location=center)
    obj=bpy.context.object
    obj.name=name
    obj.dimensions=size
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    obj.data.materials.append(material)
    if edge:
        bevel=obj.modifiers.new('Soft edge','BEVEL')
        bevel.width=edge
        bevel.segments=2
        obj.modifiers.new('Face normals','WEIGHTED_NORMAL')
    move_to(obj,group)
    return obj

def wall(name,a,b,height=2.8,start=0,material=plaster,group=base):
    vx,vy=b[0]-a[0],b[1]-a[1]
    from math import atan2,hypot
    obj=block(name,((a[0]+b[0])/2,(a[1]+b[1])/2,start+height/2),(hypot(vx,vy),.25,height),material,group)
    obj.rotation_euler.z=atan2(vy,vx)
    return obj

def route(name,points,color,group,radius=.036,z=.085):
    curve=bpy.data.curves.new(name,'CURVE')
    curve.dimensions='3D'
    curve.bevel_depth=radius
    curve.bevel_resolution=2
    spline=curve.splines.new('POLY')
    spline.points.add(len(points)-1)
    for p,q in zip(spline.points,points):
        p.co=(*q,z,1)
    obj=bpy.data.objects.new(name,curve)
    group.objects.link(obj)
    curve.materials.append(color)
    return obj

def label(value,x,y,size=.27,color=ink):
    body=bpy.data.curves.new(value,'FONT')
    body.body=value
    body.align_x='CENTER'
    body.size=size
    body.materials.append(color)
    obj=bpy.data.objects.new(value,body)
    obj.location=(x,y,.107)
    text.objects.link(obj)

block('Model plinth',(0,.5,-.28),(20.,15.,.54),ground)
block('Interior pavement',(0,.5,.032),(19.4,14.4,.07),paving)
block('Court floor',(0,-.60,.072),(6.6,6.1,.028),plaster)
wall('West perimeter',(-8.2,-3.9),(-8.2,3.2),2.35)
wall('West wing upper edge',(-8.2,3.2),(-3.2,3.2),2.35)
wall('East perimeter',(8.2,-3.9),(8.2,3.2),2.35)
wall('East wing upper edge',(3.2,3.2),(8.2,3.2),2.35)
wall('West court partition',(-3.2,-2.45),(-3.2,3.2),2.55)
wall('Entry left cheek',(-2.9,-5.65),(-.78,-5.65),2.7)
wall('Entry right cheek',(.78,-5.65),(2.9,-5.65),2.7)
wall('Entry lintel',(-.78,-5.65),(.78,-5.65),.42,2.28)
wall('South wing partition west',(-8.2,-3.9),(-5.6,-3.9),2.25)
wall('South wing partition east',(5.6,-3.9),(8.2,-3.9),2.25)
wall('Viewing wall below opening',(3.2,.23),(3.2,1.05),1.04,group=gaze)
wall('Viewing wall above opening',(3.2,.23),(3.2,1.05),.82,1.90,group=gaze)
wall('Viewing wall south jamb',(3.2,-2.45),(3.2,.23),2.72,group=gaze)
wall('Viewing wall north jamb',(3.2,1.05),(3.2,3.2),2.72,group=gaze)
wall('Depth screen behind aperture',(5.18,1.10),(5.18,2.94),2.18,material=wood,group=gaze)
block('Visible marker through the opening',(5.55,.63,.78),(.39,.39,1.56),teal,gaze)
block('Concealed marker behind the wall',(6.15,2.30,.78),(.39,.39,1.56),brass,gaze)
block('Viewing station',(0.15,.63,.083),(.48,.48,.04),teal,gaze)
route('Direct view through the aperture',[(.50,.63),(5.35,.63)],teal,gaze,z=1.48)
route('Blocked view stops at the partition',[(.50,.73),(3.05,1.44)],teal,gaze,z=1.48)

# The return branch repeats two portals around the same court.
wall('North loop boundary',(-8.2,6.9),(8.2,6.9),2.35,group=time)
wall('Archive inner wall',(-2.9,5.22),(2.9,5.22),1.9,group=time)
for x, name in [(-5.15,'Earlier'),(5.15,'Return')]:
    block(name+' portal left',(x-.72,4.49,1.25),(.27,.38,2.5),amber,time)
    block(name+' portal right',(x+.72,4.49,1.25),(.27,.38,2.5),amber,time)
    block(name+' portal top',(x,4.49,2.43),(1.69,.38,.23),amber,time)
route('Film order path · enters the earlier events and returns',
      [(0,1.55),(0,3.72),(-5.15,3.72),(-5.15,6.12),(5.15,6.12),(5.15,3.72),(1.0,3.72),(1.0,1.55)],amber,time,.095,.12)
for x,y,angle in [(-5.15,5.5,0),(0,6.12,-90),(5.15,4.9,180)]:
    import math
    for sign in (-1,1):
        a=math.radians(angle)
        dx,dy=sign*.20,-.27
        route('Loop direction arrow',[(x+dx*math.cos(a)-dy*math.sin(a),y+dx*math.sin(a)+dy*math.cos(a)),(x,y)],amber,time,.075,.12)

route('Main approach to meeting court',[(0,-6.55),(0,-2.9),(0,-1.15)],plum,relationships,.083,.13)
route('Shared court to west alcove',[(0,-1.15),(-1.8,-1.15),(-1.8,-2.98),(-5.55,-2.98),(-5.55,.55)],plum,relationships,.083,.13)
route('Shared court to east alcove',[(0,-1.15),(1.8,-1.15),(1.8,-2.98),(6.45,-2.98),(6.45,-.65)],plum,relationships,.083,.13)
for x,y,name in [(-5.45,.65,'John and Daisy'),(6.45,-.78,'Chris and old man')]:
    block(name+' alcove seating A',(x-.98,y,.26),(.68,1.05,.39),wood,relationships)
    block(name+' alcove seating B',(x+.98,y,.26),(.68,1.05,.39),wood,relationships)
    block(name+' shared table',(x,y,.35),(.69,.59,.14),plum,relationships)

label('ENTRY',1.05,-6.07,.36)
label('MEETING COURT',0,-.64,.34)
label('54:58   MARQUIS / JOHN / DAISY',0,-.98,.19)
label('JOHN / DAISY',-5.45,1.96,.30)
label('55:00',-5.45,1.56,.23)
label('CHRIS / OLD MAN',5.95,-1.78,.29)
label('60:30',5.95,-2.14,.23)
label('EARLIER EVENTS',.0,5.70,.38)
label('02:00:00–02:20:00',.0,5.38,.27)
label('RETURN LOOP',.0,6.50,.29)
label('LOOKING POINT',.15,.27,.22,teal)
label('SCREENED AREA',6.40,2.70,.24)

def camera(name,loc,target,lens=40,ortho=None):
    data=bpy.data.cameras.new(name)
    data.lens=lens
    data.clip_end=100
    if ortho:
        data.type='ORTHO'
        data.ortho_scale=ortho
    obj=bpy.data.objects.new(name,data)
    cameras.objects.link(obj)
    location=Vector(loc)
    obj.matrix_world=Matrix.LocRotScale(location,(Vector(target)-location).to_track_quat('-Z','Y'),None)
    return obj

overview=camera('Architecture axonometric',(17,-24,24),(0,.4,0),ortho=26.5)
plan=camera('Reading plan',(0,.5,22),(0,.5,0),ortho=20.85)
plan.matrix_world=Matrix.Translation(Vector((0,.5,22)))
eye=camera('Eye at the opening',(.15,.63,1.48),(5.55,.63,1.48),34)
inside=camera('Walk around the screen',(6.60,-2.15,1.56),(6.15,2.30,1.28),30)
loop=camera('Loop threshold',(-5.15,3.75,1.58),(-4.75,6.4,1.35),28)
for name,pos,power,size in [('Soft daylight',(1,1,14),2800,11),('Entry fill',(-5,-7,8),1300,7)]:
    light=bpy.data.lights.new(name,'AREA')
    light.energy=power
    light.shape='DISK'
    light.size=size
    obj=bpy.data.objects.new(name,light)
    obj.location=pos
    cameras.objects.link(obj)

scene['Film interpretation']='Viewing, time and character relationships from The Hateful Eight. Architectural design study with schematic scale.'
scene['Viewing evidence']='55:00 framing and occlusion inspired a direct view, an opening and a screened area.'
scene['Time evidence']='User-confirmed 02:00:00–02:20:00 flashback precedes other events. A return loop repeats the threshold in film viewing order.'
scene['Character evidence']='Frame Index proposals at 54:58, 55:00 and 60:30 inform symbolic branches and a meeting court. Floor lines represent design routes.'
scene.camera=overview
scene.render.resolution_x,scene.render.resolution_y=1200,920

views=[
    (scene, overview, '01_Overview.png',(1200,920)),
]
for name,cam,file,res in [
    ('02 · Reading plan',plan,'02_Plan.png',(1100,875)),
    ('03 · Through the opening',eye,'03_Through_Opening.png',(960,600)),
    ('04 · Around the screen',inside,'04_Around_Screen.png',(960,600)),
    ('05 · Earlier events threshold',loop,'05_Return_Loop.png',(960,600)),
]:
    view=scene.copy()
    view.name=name
    view.use_fake_user=True
    view.camera=cam
    views.append((view,cam,file,res))

for view,cam,file,res in views:
    if cam in (eye,inside):
        # Individual lines remain editable in the overview; use a clean sight test at eye level.
        for obj in gaze.objects:
            if obj.type=='CURVE':
                obj.hide_render=True
    else:
        for obj in gaze.objects:
            if obj.type=='CURVE':
                obj.hide_render=False
    view.render.resolution_x,view.render.resolution_y=res
    view.render.filepath=str(OUT/file)
    bpy.context.window.scene=view
    bpy.context.view_layer.update()
    if '--plan-only' not in sys.argv or cam==plan:
        bpy.ops.render.render(scene=view.name,write_still=True)

bpy.context.window.scene=scene
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type=='VIEW_3D':
            area.spaces.active.region_3d.view_perspective='CAMERA'
            area.spaces.active.shading.color_type='MATERIAL'
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'Hateful_Eight_Spatial_Translation.blend'))
