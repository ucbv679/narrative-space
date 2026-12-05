"""Build the Lock, Stock and Two Smoking Barrels narrative study from its verified event index."""
import json
import math
from pathlib import Path

import bpy
from mathutils import Vector

app = Path(__file__).resolve().parents[1]
project = app / 'data/film_projects/lock-stock'
output = app / 'blender_lock_stock_narrative'
output.mkdir(exist_ok=True)
events = json.loads((project/'architecture-events-draft.json').read_text())['events']

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.name = 'Lock, Stock and Two Smoking Barrels | Narrative architecture'
scene.unit_settings.system = 'METRIC'


def group(name):
    collection = bpy.data.collections.new(name)
    scene.collection.children.link(collection)
    return collection


def material(name, tone, roughness=.75, metal=0):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (tone,tone,tone,1)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = (tone,tone,tone,1)
    shader.inputs['Roughness'].default_value = roughness
    shader.inputs['Metallic'].default_value = metal
    return mat


chalk=material('White plaster',.84)
bone=material('Fine concrete',.63)
grey=material('Grey stone',.36)
ink=material('Graphite',.065)
basalt=material('Dark concrete',.13)
site=group('Site and supports')
debt=group('Stake and debt chamber')
houses=group('Adjacent homes and shared wall')
sloane=group('Sloane court and return route')
objects=group('Parallel routes of money and guns')
office=group('Second convergence at Harry’s office')
coda=group('Return to the bar and bridge')
markers=group('Film evidence and floor numbers')
studio=group('Cameras and lighting')


def mesh(collection,name,verts,faces,mat,edge=.024,smooth=False):
    data=bpy.data.meshes.new(name)
    data.from_pydata(verts,[],faces)
    data.update()
    obj=bpy.data.objects.new(name,data)
    collection.objects.link(obj)
    obj.data.materials.append(mat)
    if smooth:
        for face in data.polygons:
            face.use_smooth=True
    if edge:
        mod=obj.modifiers.new('Cast edge','BEVEL')
        mod.width=edge
        mod.segments=2
        normal=obj.modifiers.new('Weighted normals','WEIGHTED_NORMAL')
        normal.keep_sharp=True
    return obj


def box(collection,name,x,y,z,dx,dy,dz,mat=chalk,rotation=0):
    a,b,c=dx/2,dy/2,dz/2
    obj=mesh(collection,name,[(-a,-b,-c),(a,-b,-c),(a,b,-c),(-a,b,-c),
                              (-a,-b,c),(a,-b,c),(a,b,c),(-a,b,c)],
             [(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)],mat)
    obj.location=(x,y,z)
    obj.rotation_euler.z=rotation
    return obj


def slab(collection,name,x,y,z,dx,dy,mat=chalk,depth=.36,rotation=0):
    return box(collection,name,x,y,z-depth/2,dx,dy,depth,mat,rotation)


def wall(collection,name,x,y,z,dx,dy,height,mat=chalk,rotation=0):
    return box(collection,name,x,y,z+height/2,dx,dy,height,mat,rotation)


def ribbon(collection,name,points,width,mat=bone,depth=.27):
    coords=[Vector(point) for point in points]
    side=[Vector((a.y-b.y,b.x-a.x)).normalized() for a,b in zip(coords,coords[1:])]
    verts=[]
    for i,(x,y,z) in enumerate(coords):
        before=side[max(0,i-1)]
        after=side[min(i,len(side)-1)]
        bisector=(before+after).normalized()
        off=bisector*(width/2/max(.56,bisector.dot(after)))
        verts.extend([(x+off.x,y+off.y,z+.034),(x-off.x,y-off.y,z+.034),
                      (x+off.x,y+off.y,z+.034-depth),(x-off.x,y-off.y,z+.034-depth)])
    faces=[(2,3,1,0)]
    for i in range(0,len(verts)-4,4):
        faces.extend([(i,i+1,i+5,i+4),(i+3,i+2,i+6,i+7),
                     (i+2,i,i+4,i+6),(i+1,i+3,i+7,i+5)])
    k=len(verts)-4
    faces.append((k,k+1,k+3,k+2))
    return mesh(collection,name,verts,faces,mat,.018)


def number(label,x,y,z,size=.61,mat=ink,align='CENTER'):
    curve=bpy.data.curves.new(label,'FONT')
    curve.body,curve.size,curve.align_x=label,size,align
    obj=bpy.data.objects.new(label,curve)
    markers.objects.link(obj)
    obj.location=(x,y,z+.020)
    curve.materials.append(mat)


# An open trench is cut between the bar and the last bridge abutment.
slab(site,'Continuous foundation',0,0,-2.60,73,52,basalt,.6)
slab(site,'Occupied datum',-8.5,0,-1.35,55.5,50,basalt,1.26)
slab(site,'Far bank',32.1,-.05,-1.35,7.7,50,basalt,1.26)
slab(site,'Rear cross datum',23.8,17.6,-1.35,9.7,14.55,basalt,1.26)
slab(site,'Dark river floor',23.9,-7.9,-2.27,9.3,34.6,ink,.09)
slab(site,'Quiet street datum',-11,-20.5,-1.25,48.8,5.0,grey,.13)
number('L O C K ,  S T O C K',-33.5,-21.75,-1.07,1.06,chalk,'LEFT')
number('N A R R A T I V E   S P A C E',-33.5,-22.45,-1.06,.40,chalk,'LEFT')

# An exposed starting floor leads down into the chamber where the debt is imposed.
slab(debt,'Street platform',-28.2,-13.2,1.15,10.35,8.9,chalk)
wall(debt,'Street stall screen',-30.9,-15.25,1.15,.37,3.45,2.85,grey)
wall(debt,'Narrow escape turn',-23.25,-14.9,1.15,.40,4.75,3.9,chalk)
slab(debt,'Grocery and kitchen terrace',-27.8,-3.75,2.15,8.8,8.5,bone)
for x in (-31.7,-27.8,-23.8):
    wall(debt,'Separate rooms for the initial stake',x,-3.55,2.15,.32,6.4,2.65,chalk)
ribbon(debt,'Converging entrances to the first wager',[(-29.45,-13.3,1.15),(-25.6,-11.42,1.15),
       (-26.3,-8.25,1.62),(-26.3,-3.75,2.15),(-20.2,-3.75,1.73),(-16.2,-4.9,.68)],2.0,bone)
slab(debt,'Sunken wager chamber',-13.8,-6.0,.12,8.1,9.05,grey,.46)
wall(debt,'Chamber blank wall',-14.0,-1.64,.12,7.48,.53,5.2,chalk)
wall(debt,'Chamber narrow return',-17.7,-2.98,.12,.48,2.1,4.1,chalk)
slab(debt,'Solid table',-13.5,-6.1,.92,2.18,4.3,ink,.39)
for x,width,z in [(-19.8,4.3,1.55),(-18.1,3.5,1.30),(-16.8,2.7,.84)]:
    for y in (-4.9-width/2,-4.9+width/2):
        wall(debt,'Tapering portal pier',x,y,z,.33,.40,3.9,grey)
    slab(debt,'Tapering portal head',x,-4.9,z+4.07,.35,width+.40,chalk,.37)
ribbon(debt,'Two exits from the debt chamber',[(-13.28,-7.9,.12),(-11.84,-11.12,.53),
       (-8.2,-13.35,1.48),(-3.7,-13.5,2.52)],2.18,bone)
ribbon(debt,'The demand reaches the neighboring rooms',[(-11.2,-2.3,.12),(-8.28,-1.4,1.0),
       (-6.80,1.18,2.7)],1.62,chalk)

# Two independent houses share the same wall. Its slit and breach belong to different moments.
slab(houses,'Eddy and Bacon’s slab',-5.45,3.9,2.70,12.1,16.9,chalk,.50)
slab(houses,'Dog’s slab',7.76,3.9,2.70,12.6,16.9,bone,.50)
slab(houses,'Later convergence platform',1.0,8.6,5.7,16.5,8.2,chalk,.58)
wall(houses,'Party wall at the listening rooms | lower',1.01,-.65,2.70,.93,7.8,2.00,grey)
wall(houses,'Party wall at the listening rooms | upper',1.01,-.65,5.03,.93,7.8,4.9,chalk)
for y in (-3.94,2.69):
    wall(houses,'Closed end of sound slit',1.01,y,4.68,.93,1.2,.38,grey)
wall(houses,'Party wall north of the slit',1.01,4.52,2.70,.93,2.55,8.45,chalk)
wall(houses,'Party wall beyond the breach',1.01,11.61,5.70,.93,2.4,5.47,chalk)
slab(houses,'Head of the later opening',1.01,8.58,10.37,1.23,5.75,grey,.73)
wall(houses,'Eddy’s outer screen',-11.27,4.02,2.70,.44,11.9,4.4,chalk)
wall(houses,'Dog’s outer screen',13.75,1.00,2.70,.43,7.16,4.62,chalk)
for x,y,z,length in [(-7.9,-2.6,2.7,4.78),(-5.8,1.5,2.7,3.4),
                     (9.9,-1.9,2.7,4.2),(9.3,3.2,2.7,3.8)]:
    wall(houses,'Offset interior screen',x,y,z,length,.36,2.75,grey)
# Horizontal listening approach stays blind across the shared wall.
ribbon(houses,'Listening approach along Eddy’s side',[(-8.62,-4.0,2.7),(-8.45,.75,2.70),
       (-5.66,3.05,2.7),(-2.28,3.05,2.7),(-2.28,-.83,2.7)],1.85,bone)
ribbon(houses,'Dog’s parallel approach',[(12.15,-4.17,2.70),(12.05,1.81,2.70),
       (8.47,4.79,2.70),(4.73,4.79,2.70),(4.05,-.5,2.70)],2.10,chalk)
ribbon(houses,'Eddy’s later approach to the convergence',[(-10.9,6.78,2.7),(-9.9,10.9,3.68),
       (-7.2,11.75,5.70),(-3.85,10.95,5.70),(-3.6,8.62,5.70),(1.55,8.62,5.70)],2.0,bone)
ribbon(houses,'Crossing through the breached wall',[(11.0,5.9,2.7),(11.0,9.6,4.29),
       (9.17,11.25,5.70),(5.7,9.45,5.70),(1.55,8.62,5.70),(-3.5,8.62,5.70)],1.8,chalk)
slab(houses,'Late-arrival step',-6.6,6.6,5.93,2.32,3.2,grey,.16)
for x,y,height in [(-9.6,8.7,3.1),(-7.1,11,6.5),(6.6,11,6.5),(11.8,9.5,4.7),
                    (-5.8,4.75,3.53),(8.5,4.5,3.53),(-26,-4.6,2.70),(1,11.5,6.52)]:
    wall(site,'House support',x,y,-1.35,.77,.97,height,grey)

# The stolen goods move between the houses and a separate enclosure at the north end.
slab(sloane,'Court floor',-19.2,16.8,4.30,15.1,11.75,chalk,.59)
slab(sloane,'Court below the gallery',-18.5,17.4,.20,7.85,6.2,grey,.33)
wall(sloane,'Court rear elevation',-19.0,22.45,4.3,14.5,.45,5.6,chalk)
wall(sloane,'Court side elevation',-26.4,16.8,4.3,.46,10.7,4.65,chalk)
wall(sloane,'Screen alongside the inner court',-20.25,17.2,4.3,.40,7.3,3.92,grey)
for i in range(7):
    wall(sloane,'Open court grille',-18.2+i*.72,15.3,4.3,.17,.37,3.42,grey)
slab(sloane,'Open grille header',-16,15.3,7.72,5.08,.41,chalk,.27)
for i in range(6):
    slab(sloane,'Steps down inside the court',-14.5,18.97-i*.72,4.31-i*.33,2.7,.86,bone,.35)
ribbon(sloane,'First route around the house and to the north court',[(11.65,7,2.7),
       (14.23,10.71,3.07),(11.56,15.78,3.7),(4.80,18.74,4.05),(-7.8,19.03,4.3),(-12.7,18.82,4.3)],2.15,bone)
ribbon(sloane,'Return with the bag descends behind the house',[(-13.1,15.9,4.3),(-9.0,12.95,3.78),
       (-2.85,13.91,3.0),(3.45,14.71,2.62),(8.0,10.09,2.70),(8.0,8.24,2.70)],2.24,grey)
wall(site,'Court piers',-23.13,21.6,-1.35,1.03,1.10,5.05,grey)
wall(site,'Court piers',-13.5,21.7,-1.35,.92,1.28,5.05,grey)
wall(site,'Court piers',-23.1,12.55,-1.35,.92,1.24,5.05,grey)

# The guns travel along a high path. The stolen goods use a lower approach.
slab(objects,'Isolated collection room',-27.2,5.2,6.9,9.0,6.6,bone)
wall(objects,'Collection wall with a narrow entrance',-31.47,5.35,6.9,.31,5.66,3.65,chalk)
wall(objects,'Collection screen',-28.0,7.86,6.9,6.55,.39,3.97,grey)
ribbon(objects,'Gun transfer route | high-level bypass',[(-27.4,4.2,6.9),(-24.7,1.35,7.2),
       (-19.2,2.7,7.74),(-14.0,4.51,8.48),(-10.0,6.95,9.24),(-3.8,12.9,10.44),
       (5.55,14.13,10.65),(10.15,15.25,10.65),(14.67,16.0,10.14)],2.05,chalk,.38)
ribbon(objects,'Office approach | descent beyond the houses',[(14.55,15.8,10.14),
       (19.65,15.1,9.27),(23.79,12.72,8.22),(25.7,9.2,7.72)],2.15,bone,.32)
for x,y,h in [(-25.5,5.3,7.81),(-19.6,3.2,8.6),(-10.2,6.69,10.15),(-4.0,12.75,11.35),
              (7.7,15.08,11.40),(17.48,15.45,10.67)]:
    wall(site,'Bypass support',x,y,-1.35,.8,.91,h,grey)
ribbon(objects,'Street and low return for the stolen goods',[(18.45,-5.9,.22),(14.7,-6.8,.6),
       (12.1,-7.77,.98),(9.64,-6.6,1.4),(8.82,-4.39,2.70)],2.2,bone)
slab(objects,'Street waiting pocket',17.3,-6.55,.22,6.9,4.4,grey,.30)

# A second, smaller convergence is spatially distinct from the adjacent houses.
slab(office,'Office platform',25.18,7.0,7.72,11.9,10.9,chalk,.58)
wall(office,'Office rear screen',25.50,12.16,7.72,10.65,.43,4.55,grey)
wall(office,'Office exterior side',30.68,8.31,7.72,.46,7.55,4.55,chalk)
wall(office,'Office false doorway',22.14,4.45,7.72,.31,3.46,3.3,grey)
wall(office,'Office interior plate',27.97,8.72,7.72,3.44,.36,2.97,chalk)
slab(office,'Car handover shelf',27.4,13.45,2.10,9.6,4.0,bone)
ribbon(office,'Exit carrying the bag',[(27.95,9.2,7.72),(29.63,11.9,6.33),
       (29.5,14.7,4.58),(26.0,16.2,2.30),(24.14,15.44,1.27),(16.66,14.2,.48),
       (14.94,6.0,.35),(17.76,-1.2,.28),(16.40,-10.0,.65),(12.53,-14.5,1.48),
       (9.67,-15.1,2.52)],2.0,bone)
for x,y,h in [(25.05,7.45,8.48),(21.15,3.18,8.48),(29.4,5.0,8.48),(27.12,13.85,3.09),
              (29.4,14.7,5.5),(16.9,14.48,1.37),(13.5,-14.0,2.25)]:
    wall(site,'Office and exit support',x,y,-1.35,.71,.78,h,grey)

# The destination is already present earlier in the film. The bridge remains separated by a gap.
slab(coda,'The recurring bar platform',3.24,-14.52,2.52,14.7,10.55,chalk,.54)
wall(coda,'Bar back wall',2.95,-19.50,2.52,14.25,.38,3.25,grey)
wall(coda,'Bar end wall',-3.93,-17.70,2.52,.39,3.83,2.96,chalk)
slab(coda,'Bar counter',4.0,-17.34,3.62,10.4,.75,ink,.20)
ribbon(coda,'A return from the shared wall to the bar',[(-3.7,-2.5,2.7),(-3.7,-6.2,2.67),
       (-1.2,-9.3,2.52),(1.4,-11.34,2.52)],2.05,bone)
ribbon(coda,'Tom approaches the near side of the bridge',[(8.1,-12.05,2.52),(12.71,-12.20,2.76),
       (16.48,-13.38,3.32),(20.6,-13.8,3.86),(23.8,-13.8,4.02)],2.8,chalk,.57)
ribbon(coda,'A disconnected edge across the river',[(31.91,-13.8,4.02),(28.35,-13.8,4.02)],
       2.8,chalk,.57)
wall(coda,'Bridge railing west',21.65,-12.25,3.98,4.95,.19,.91,grey)
wall(coda,'Bridge railing east',30.9,-12.25,4.02,4.6,.19,.91,grey)
slab(coda,'Shelf below the bridge edge',23.2,-14.46,2.21,3.0,2.35,grey,.31)
for x,y,h in [(3.2,-14.6,3.32),(14.31,-12.55,3.83),(19.0,-13.8,4.50),(30.8,-13.75,4.72)]:
    wall(site,'Bridge or bar support',x,y,-1.35,.90,.94,h,grey)

positions=[
 (-29.25,-13.00,1.15),(-26.32,-3.70,2.15),(-4.2,1.0,2.70),(-22.65,19.10,4.3),
 (-2.45,-13.25,2.52),(-28.30,5.30,6.9),(-12.62,-6.0,.12),(-8.9,-12.98,1.33),
 (-2.28,-.78,2.7),(-7.72,4.2,2.7),(-13.56,4.78,8.58),(-15.8,17.5,4.3),
 (-8.8,13.1,3.75),(7.96,8.09,2.7),(13.6,15.72,10.3),(17.15,-6.91,.22),
 (1.0,8.57,5.70),(-4.9,8.15,5.7),(25.2,7.4,7.72),(20.2,15.0,.88),
 (5.85,-14.52,2.52),(22.20,-13.80,3.98),
]
for event,(x,y,z) in zip(events,positions,strict=True):
    code=event['id']
    item=bpy.data.objects.new(code+' | Film evidence',None)
    markers.objects.link(item)
    item.location=(x,y,z+.14)
    item.hide_set(True)
    for field in ('title','film_start','film_end','story_order','location','spatial_action'):
        item[field]=event[field]
    item['frames']='; '.join(f"{row['seconds']} s / Frame Index {row['frame_id']}" for row in event['evidence'])
    number(code[1:],x,y,z,.59,chalk if code in {'E07','E13','E16'} else ink)

def camera(name,where,target,scale,top=False):
    data=bpy.data.cameras.new(name)
    data.type='ORTHO'
    data.ortho_scale=scale
    obj=bpy.data.objects.new(name,data)
    studio.objects.link(obj)
    obj.location=where
    if not top:
        obj.rotation_euler=(Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()
    return obj


views=[
 ('Axonometric',camera('01 · Axonometric',(55,-79,61),(0,0,3.8),92.5),(1720,1120)),
 ('Plan',camera('02 · Plan',(0,0,98),(0,0,0),81,True),(1550,1100)),
 ('Party_Wall',camera('03 · Party Wall',(25,-34,22),(.8,5,5.1),26.4),(1320,925)),
 ('Bridge',camera('04 · Bridge',(30,-38,18),(20.1,-13.5,2.4),28.0),(1320,925)),
]
world=bpy.data.worlds.new('Neutral studio')
world.use_nodes=True
world.node_tree.nodes.get('Background').inputs[0].default_value=(.30,.30,.30,1)
world.node_tree.nodes.get('Background').inputs[1].default_value=.67
scene.world=world
sun=bpy.data.lights.new('Diagonal daylight','SUN')
sun.energy=2.57
sun.angle=math.radians(5.5)
light=bpy.data.objects.new('Diagonal daylight',sun)
studio.objects.link(light)


def light_from(direction):
    light.rotation_euler=Vector(direction).to_track_quat('-Z','Y').to_euler()


scene.render.engine='CYCLES'
scene.cycles.samples=12
scene.cycles.use_denoising=True
scene.render.film_transparent=True
scene.render.image_settings.file_format='PNG'
scene.render.image_settings.color_mode='RGBA'
scene.view_settings.view_transform='AgX'
scene.camera=views[0][1]
scene.render.resolution_x,scene.render.resolution_y=views[0][2]
scene.render.filepath='//Lock_Stock_Axonometric.png'
light_from((.42,.55,-.72))
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type=='VIEW_3D':
            area.spaces.active.region_3d.view_perspective='CAMERA'
            area.spaces.active.overlay.show_overlays=False
assert len(events)==22 and all(scene.objects.get(event['id']+' | Film evidence') for event in events)
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(output/'Lock_Stock_Narrative.blend'))
for name,view,size in views:
    if name=='Plan':
        light_from((.16,.25,-.92))
    else:
        light_from((.42,.55,-.72))
    scene.camera=view
    scene.render.resolution_x,scene.render.resolution_y=size
    scene.render.filepath='//Lock_Stock_'+name+'.png'
    bpy.ops.render.render(write_still=True)
