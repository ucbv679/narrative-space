"""Architectural interpretation of convergence, concealment and flashback."""
from pathlib import Path
import bpy
from mathutils import Vector, Matrix

OUT=Path(__file__).resolve().parent
bpy.ops.wm.read_factory_settings(use_empty=True)
scene=bpy.context.scene
scene.name='01 · Abstract narrative'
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

plaster=material('Plaster · threshold walls',(.73,.70,.63))
ground=material('Base · cold grey',(.09,.12,.14))
paving=material('Shared floor',(.27,.32,.34))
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
        p.co=(*q,1) if len(q)==3 else (*q,z,1)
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


recess=material('Recess · charcoal',(.05,.075,.08))
second=material('Second path · mulberry',(.58,.28,.41))
return_deck=material('Memory bridge · burnished bronze',(.48,.30,.125))
cool_light=material('Exposed event · deep cyan',(.025,.32,.35))
warm_light=material('Withheld event · ochre',(.68,.32,.075))

# Ground plates leave an actual void. The bottom is visible from the bridge.
block('Recess floor',(0,0,-1.92),(34,26,.35),ground)
for name, center, dims in [
    ('Entry field',(0,-7.4,-.81),(33,10.2,1.62)),
    ('North convergence field',(0,8.5,-.81),(33,8.,1.62)),
    ('West plate',(-10.1,1.1,-.81),(12.8,6.8,1.62)),
    ('East plate',(10.1,1.1,-.81),(12.8,6.8,1.62)),
]:
    block(name,center,dims,paving)
block('Shared threshold band',(0,5.13,.028),(16,1.56,.056),plaster)
block('Low slot in the event void',(0,.92,-1.67),(5.32,1.65,.16),recess)

# A thick screen with a genuinely empty slit, surrounded by offset planes.
for name,x,width in [('Left opaque field',-2.48,3.9),('Right opaque field',2.48,3.9)]:
    block(name,(x,-6.40,2.55),(width,.72,5.10),plaster,gaze)
block('Slit sill',(0,-6.40,.51),(1.06,.72,1.02),plaster,gaze)
block('Slit head',(0,-6.40,3.70),(1.06,.72,2.80),plaster,gaze)
wall('Left offset plane',(-8.3,-5.5),(-5.25,-2.2),3.9,group=gaze)
wall('Right offset plane',(7.7,-5.15),(5.15,-1.25),4.5,group=gaze)
wall('Rear partial screen',(-6.1,4.40),(-2.6,6.65),3.2,group=gaze)
wall('Tall staggered plane',(5.05,2.6),(7.35,5.2),3.75,group=gaze)
block('Exposed event',(0,2.48,.69),(.43,1.04,4.62),cool_light,gaze)
block('Withheld event',(4.34,3.80,1.38),(.54,1.14,2.76),warm_light,gaze)
block('Counterweight plane',(-2.3,.50,-.53),(.55,2.48,2.45),recess,gaze)

# Two route families emerge from one split and meet on a shared platform.
split=(0,-9.50)
meet=(0,5.15)
west=[split,(-5.1,-8.22),(-5.05,-6.35),(-4.57,-4.2),(-4.77,2.65),(-3.48,4.98),meet]
east=[split,(5.36,-8.28),(8.55,-6.05),(8.55,5.95),(5.15,5.95),meet]
route('Approach',[(0,-12.45),split],plaster,relationships,.077,z=.12)
route('Trajectory A · split to convergence',west,plum,relationships,.095,z=.12)
route('Trajectory B · split to convergence',east,second,relationships,.095,z=.12)
block('Convergence point',(0,5.15,.075),(1.34,.69,.05),plum,relationships)

# A walkable upper return crosses the same event void. Mesh vertices set
# the top of each ramp exactly flush with the adjoining platform.
def walk_deck(name,x,y0,y1,z0,z1,width,finish):
    half=width/2
    upper=[(x-half,y0,z0),(x+half,y0,z0),(x+half,y1,z1),(x-half,y1,z1)]
    coords=upper+[(a,b,c-.25) for a,b,c in upper]
    faces=[(0,1,2,3),(7,6,5,4),(0,4,5,1),(1,5,6,2),(2,6,7,3),(3,7,4,0)]
    mesh=bpy.data.meshes.new(name)
    mesh.from_pydata(coords,[],faces)
    mesh.update()
    obj=bpy.data.objects.new(name,mesh)
    time.objects.link(obj)
    mesh.materials.append(finish)

height=4.35
walk_deck('East rise',11.55,-7.0,7.75,0.,height,2.4,return_deck)
walk_deck('West descent',-11.55,-7.0,7.75,0.,height,2.4,return_deck)
block('Crossing over the event field',(0,8.70,height-.125),(25.5,1.90,.25),return_deck,time)
for x in (-11.55,11.55):
    for y in (-1.1,4.3,8.35):
        h=height-.25 if y>7.75 else height*(y+7.)/14.75-.27
        block('Bridge support',(x,y,h/2),(.43,.49,h),recess,time)
for x in (-6.5,6.5):
    block('Crossing support',(x,8.7,(height-.25)/2),(.43,.49,height-.25),recess,time)
for x, tag in [(-7.2,'Repeated frame A'),(7.2,'Repeated frame B')]:
    for y in (7.90,9.50):
        block(tag+' upright',(x,y,height+1.24),(.25,.19,2.48),plaster,time)
    block(tag+' header',(x,8.70,height+2.48),(.25,1.80,.22),plaster,time)
route('Flashback · return across the same event',
      [(11.55,-7,.12),(11.55,7.75,height+.12),(11.55,8.70,height+.12),
       (-11.55,8.70,height+.12),(-11.55,7.75,height+.12),(-11.55,-7,.12)],
      amber,time,.09)
for x in (-11.55,11.55):
    route('Return loop ground connection',[(x,-7),(x,-9.15),(2 if x>0 else -2,-9.15),split],amber,time,.06,z=.12)
route('Visible fragment from viewing station',[(0,-10.4,1.58),(0,1.95,1.58)],teal,gaze,.025)
route('View cut off by the screen',[(.18,-10.38,1.58),(1.21,-6.80,1.58)],teal,gaze,.025)
block('Viewing station',(0,-10.7,.06),(.86,.86,.05),teal,gaze)

def camera(name,loc,target,lens=35,ortho=None):
    data=bpy.data.cameras.new(name)
    data.lens=lens
    if ortho:
        data.type='ORTHO'
        data.ortho_scale=ortho
    obj=bpy.data.objects.new(name,data)
    cameras.objects.link(obj)
    location=Vector(loc)
    obj.matrix_world=Matrix.LocRotScale(location,(Vector(target)-location).to_track_quat('-Z','Y'),None)
    return obj

overview=camera('Axonometric',(26,-34,28),(0,0,1.0),ortho=43)
diagram=camera('Plan',(0,0,50),(0,0,0),ortho=35.8)
diagram.matrix_world=Matrix.Translation(Vector((0,0,50)))
first=camera('First encounter',(0,-10.7,1.58),(0,2.48,1.58),45)
return_view=camera('Return across the void',(0,8.72,5.93),(1.8,1.0,.45),28)

for name,pos,power,size in [('Window light',(-12,-10,18),3600,13),('Opposite fill',(11,8,14),2100,10)]:
    light=bpy.data.lights.new(name,'AREA')
    light.energy=power
    light.shape='DISK'
    light.size=size
    obj=bpy.data.objects.new(name,light)
    obj.location=pos
    obj.rotation_euler=(-obj.location).to_track_quat('-Z','Y').to_euler()
    cameras.objects.link(obj)

scene['Design logic']='Projected view through a slit, two trajectories around an event void, and the elevated return over it.'
scene['Time reference']='The confirmed 02:00:00–02:20:00 flashback is interpreted as a second encounter from another height.'
scene['Geometry']='Concept dimensions in Blender units. Route centerlines and character branches are architectural interpretations.'
scene.camera=overview
views=[(scene,overview,'01_Abstract_Overview.png',(1200,935))]
for title,cam,file,size in [
    ('02 · Routes and void',diagram,'02_Abstract_Plan.png',(1050,830)),
    ('03 · First encounter',first,'03_First_Encounter.png',(920,576)),
    ('04 · Return view',return_view,'04_Return_View.png',(920,576)),
]:
    item=scene.copy()
    item.name=title
    item.use_fake_user=True
    item.camera=cam
    views.append((item,cam,file,size))

for item,cam,file,size in views:
    item.render.resolution_x,item.render.resolution_y=size
    item.render.filepath=str(OUT/file)
    for obj in gaze.objects:
        if obj.type=='CURVE':
            obj.hide_render=cam in (first,return_view)
    bpy.context.window.scene=item
    bpy.context.view_layer.update()
    bpy.ops.render.render(scene=item.name,write_still=True)

for obj in gaze.objects:
    obj.hide_render=False
bpy.context.window.scene=scene
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type=='VIEW_3D':
            area.spaces.active.region_3d.view_perspective='CAMERA'
            area.spaces.active.shading.color_type='MATERIAL'
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'Abstract_Narrative_Space.blend'))
