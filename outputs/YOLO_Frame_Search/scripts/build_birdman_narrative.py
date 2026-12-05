"""Build the Birdman narrative study from its verified event index."""
import json
import math
from pathlib import Path

import bpy
from mathutils import Vector

app = Path(__file__).resolve().parents[1]
project = app / 'data/film_projects/birdman'
output = app / 'blender_birdman_narrative'
output.mkdir(exist_ok=True)
events = json.loads((project/'architecture-events-draft.json').read_text())['events']

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.name = 'Birdman | Narrative architecture'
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
core=group('Stage and shared void')
private=group('Rehearsal and backstage circuit')
public=group('Public detour and auditorium')
air=group('Rooftop and subjective flight')
ward=group('Hospital aperture')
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


# The base connects the two settings as one study. The floor gap separates them.
slab(site,'Site plinth',0,0,-1.5,68,46,basalt,.65)
slab(site,'Site datum',-.1,.1,-.95,66.7,44.7,basalt,.55)
slab(site,'West edge',-33,0,-.89,.26,44.2,grey,.06)
slab(site,'Street datum',-7,-17.6,-.86,47,8.0,grey,.1)
number('B I R D M A N',-30.7,-20.3,-.75,1.32,chalk,'LEFT')
number('N A R R A T I V E   S P A C E',-30.7,-21.05,-.76,.43,chalk,'LEFT')

# One dark void joins the wings across successive levels of the same stage.
slab(core,'Floor of the stage void',-3,0,-.74,11,16,ink,.26)
slab(core,'Stage downstage platform',-3,-5.0,2.1,12,6.4,chalk,.52)
slab(core,'Stage upstage platform',-2.10,5.60,2.1,12.6,3.3,chalk,.52)
slab(core,'Stage-left spine',-10.65,.8,2.1,3.8,17.0,bone,.55)
slab(core,'Stage-right spine',4.75,1.75,2.1,3.5,18.0,bone,.55)
slab(core,'Narrow rehearsal bridge',-2.8,.8,2.1,11.9,1.82,bone,.32)
wall(core,'High stage wall',-.4,7.35,2.1,7.8,.43,10.65,chalk)
wall(core,'Left proscenium pier',-8.82,-7.9,2.1,.68,.78,9.55,chalk)
wall(core,'Right proscenium pier',2.82,-7.9,2.1,.68,.78,9.55,chalk)
slab(core,'Proscenium header',-3,-7.9,11.60,12.35,.77,chalk,.67)
for x in (-4.75,-2.0,.75):
    wall(core,'Rear wall blade',x,7.72,2.1,.32,.92,10.2,grey)
# Narrow stage slabs terminate independently before the void's center.
slab(core,'Final approach slab',-7.6,3.25,6.65,7.7,3.0,chalk,.48)
slab(core,'Far lip across the break',3.52,3.25,6.65,5.58,3.0,chalk,.48)
wall(core,'Far lip screen',4.6,4.6,6.65,3.1,.34,2.62,grey)
for x,y,h in [(-12,-6,2.55),(-12,8.2,7.25),(-4,6.8,2.65),(6.1,-7,3.03),
              (6.1,7,7.05),(-20,5.2,6.8),(-20,-9.5,3.3),(-23,8.2,5.4)]:
    wall(site,'Structural pier',x,y,-.94,.75,.75,h,grey)

# The backstage circuit rises incrementally while returning to shared places.
ribbon(private,'Lower loop | through the wings',[(-25,-8.0,.65),(-18.4,-8.0,.65),
       (-15,-5.7,1.15),(-12,-5.7,2.10),(-10.5,-3.4,2.10),(-10.5,7.1,2.10),
       (-14.7,8.1,2.8),(-22.4,8.1,2.8),(-25.0,4.6,1.55),(-25.0,-8,.65)],2.35,bone)
ribbon(private,'Second loop | return above the first',[(-24.0,-5.65,.65),(-22.3,-1.7,2.45),
       (-22.3,3.3,4.65),(-19.8,6.4,5.30),(-13.9,6.4,5.30),(-9.18,4.75,6.65),
       (-9.18,3.5,6.65)],2.00,chalk)
ribbon(private,'Roof route | gradual rise',[(-22.3,3.2,4.65),(-23.4,8.2,5.4),(-21.4,13.0,7.2),
       (-17.8,16.0,9.1),(-15.3,16.0,10.9),(-12.1,13.30,12.2)],2.15,bone)
ribbon(private,'Upper return | re-enter the same wings',[(-9.5,13.25,12.2),(-5.6,12.9,11.10),
       (-2.36,9.85,9.05),(-5.0,9.0,7.6),(-9.20,4.95,6.65)],1.72,grey)
slab(private,'First dressing room floor',-24.3,-9.3,.65,9.15,6.5,chalk)
wall(private,'Dressing room back',-24.3,-12.38,.65,8.7,.38,3.3,grey)
wall(private,'Dressing room turning wall',-28.83,-9.73,.65,.38,5.1,3.3,chalk)
wall(private,'Mirror wall',-21.1,-8.20,.65,.29,2.86,2.95,chalk)
slab(private,'Dressing room lintel',-24.3,-10.90,4.15,9.18,3.05,chalk,.24)
slab(private,'Costume and side rooms',-18.3,10.05,2.8,9.7,5.60,chalk)
wall(private,'Service wall',-18.3,12.75,2.8,9.6,.38,4.25,grey)
for x in (-22.8,-19.8,-16.8,-13.8):
    wall(private,'Service room divider',x,10.9,2.8,.33,3.38,3.65,chalk)
slab(private,'Upper dressing room deck',-19.6,5.05,5.30,7.6,6.15,chalk)
wall(private,'Upper dressing room screen',-19.6,1.80,5.30,7.5,.40,3.35,chalk)
wall(private,'Upper interior return',-23.5,3.75,5.30,.39,4.0,3.35,grey)
slab(private,'Green room',-26.8,2.3,1.75,6.15,5.1,bone,.46)
wall(private,'Green room enclosure',-29.78,2.3,1.75,.40,4.95,2.9,chalk)
wall(private,'Green room enclosure return',-28.1,4.68,1.75,3.4,.37,2.48,grey)
ribbon(private,'Green room threshold',[(-24.9,3.2,1.25),(-26.75,3.2,1.75)],1.80,bone)

# Short exit blocked. The route turns out into the street and back through the audience.
ribbon(public,'Public detour from the closed side door to the front',[(-15.4,-6.3,1.16),(-14.6,-10.2,.48),
       (-17.4,-14.05,.14),(-16.4,-17.4,.09),(-9.9,-19.1,.09),(1.9,-19.1,.09),
       (10.7,-17.0,.13),(12.65,-13.1,.66),(10.75,-9.4,1.93),(6.06,-8.5,2.10),(3.05,-6.35,2.10)],2.55,chalk)
wall(public,'Blind face at the side door',-15.35,-11.0,.34,.47,4.9,3.65,chalk,.16)
wall(public,'Return screen',-17.38,-12.52,.2,2.4,.32,2.25,grey)
slab(public,'Bar recess',-22,-15.15,.30,8.8,4.9,bone)
wall(public,'Bar wall',-22,-16.95,.3,8.2,.37,2.85,grey)
slab(public,'Bar table edge',-22.0,-15.5,1.23,6.2,.56,chalk,.20)
ribbon(public,'Reversible access to the bar',[(-16.3,-15.1,.09),(-19.15,-15.1,.30),(-21.65,-14.5,.30)],1.57,bone)
slab(public,'Front hall platform',12.40,-12.73,.72,7.7,6.42,bone,.38)
wall(public,'Front hall screen',15.68,-12.55,.72,.43,5.4,3.15,chalk)
for i in range(8):
    height=.72+i*.17
    slab(public,'Auditorium terrace',11.75-i*.92,-5.8,height,1.1,6.8,bone,.23)
    slab(public,'Terrace riser',11.5-i*.92,-5.8,height+.15,.19,5.95,grey,.15)
wall(public,'Audience side wall',9.2,-2.33,.80,8.7,.4,4.50,grey)
wall(public,'Entrance portal',13.60,-9.32,.72,.55,.60,4.18,chalk)
slab(public,'Front hall lintel',12.38,-9.32,4.88,3.06,.61,chalk,.52)

# Daylight reaches the shared rooftop. The separate flight is shown by a suspended route.
slab(air,'Rooftop shared by both visits',-10.65,13.3,12.20,10.8,5.4,chalk,.61)
wall(air,'Rooftop service wall',-14.56,15.74,12.2,2.5,.39,4.15,grey)
wall(air,'Rooftop side wall',-16,14.15,12.2,.42,3.42,4.15,chalk)
wall(air,'Low rooftop edge',-10.3,16,12.2,7.8,.31,.67,chalk)
for x in (-13.2,-8.25):
    wall(site,'Tall rooftop support',x,13.3,-.92,.79,1.15,12.47,grey)
ribbon(air,'Subjective flight | open-ended span',[(-10.8,13.25,12.2),(-6.15,14.76,13.45),
       (-.95,16.6,15.83),(4.8,17.1,17.7),(9.7,14.47,18.75),(12.2,10.8,18.92)],2.4,chalk,.39)
slab(air,'Blind end below the upper span',8.35,7.1,6.65,3.95,4.55,bone)
wall(air,'Vertical face beneath flight',8.4,7.4,6.65,2.32,1.01,7.82,chalk)
# Cross-section mark in the building: repeated balconies stop short of the window motif.
slab(core,'Overhead technical gallery',-3.24,9.35,9.0,10.8,2.02,grey)
for x in (-8.65,-5.75,-2.85,.05,2.95):
    wall(core,'Technical gallery mullion',x,9.94,9,.20,.24,1.38,chalk)

# Final room seen as a detached section with an uninterrupted void at the window.
slab(ward,'Hospital footing',24.2,3.82,-.28,14.45,13.1,grey,.44)
slab(ward,'Hospital room deck',24.9,4.9,8.9,12.0,10.2,chalk,.54)
slab(ward,'Arrival shelf',24.9,-2.35,6.95,12.0,3.2,bone,.39)
ribbon(ward,'Arrival through a different doorway',[(21.4,-3.85,6.95),(21.4,-.76,6.95),
       (23.5,1.0,8.90),(24.1,3.65,8.90)],2.08,chalk)
wall(ward,'Hospital near return',19.11,4.8,8.9,.39,9.9,4.15,chalk)
wall(ward,'Hospital far wall',24.9,9.82,8.9,11.95,.39,4.15,bone)
wall(ward,'Window left jamb',30.72,1.05,8.9,.39,2.55,4.16,chalk)
wall(ward,'Window right jamb',30.72,8.72,8.9,.39,2.20,4.16,chalk)
slab(ward,'Wide window lintel',30.72,5.16,13.08,.46,9.93,chalk,.58)
slab(ward,'Window lower threshold',30.73,4.84,9.10,.48,5.14,bone,.20)
wall(ward,'Lower aperture left wall',30.70,1.15,-.2,.44,2.03,7.1,grey)
wall(ward,'Lower aperture right wall',30.70,8.70,-.2,.44,1.85,7.1,grey)
slab(ward,'Lower aperture header',30.7,4.80,6.96,.48,9.6,grey,.47)
for x,y in [(19.55,1.4),(19.55,8.2),(28.90,8.6),(28.9,1.4)]:
    wall(ward,'Hospital structural support',x,y,-.28,.66,.81,8.65,grey)
slab(ward,'Interior wall return',24.9,8.85,12.14,4.1,1.8,chalk,.28)

positions=[
 (-25.9,-9.85,.65),(-14.1,-5.65,1.53),(-4.1,-4.42,2.1),(-26.2,-7.4,.65),
 (-3.25,.77,2.1),(-20.1,10,2.80),(-8.40,-4.35,2.1),(-19.5,-14.63,.3),
 (-27.4,2.4,1.75),(-4.6,5.9,2.10),(-13.1,13.55,12.20),(-8.3,13.2,12.20),
 (-14.61,-10.06,.47),(7.75,-17.7,.12),(-23.1,-14.63,.3),(5.2,17.0,17.79),
 (-20.14,4.90,5.3),(-5.39,3.23,6.65),(24.0,4.67,8.9),(29.6,4.85,8.90),
]
for event,(x,y,z) in zip(events,positions,strict=True):
    code=event['id']
    item=bpy.data.objects.new(code+' | Film evidence',None)
    markers.objects.link(item)
    item.location=(x,y,z+.14)
    item.hide_set(True)
    for field in ('title','film_start','film_end','story_order','location','spatial_action'):
        item[field]=event[field]
    item['frames']='; '.join(f"{r['seconds']} s / Frame Index {r['frame_id']}" for r in event['evidence'])
    number(code[1:],x,y,z,.58,ink)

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
 ('Axonometric',camera('01 · Axonometric',(61,-83,65),(0,0,5.8),91.5),(1720,1130)),
 ('Plan',camera('02 · Plan',(0,0,98),(0,0,0),75,True),(1550,1090)),
 ('Street_Return',camera('03 · Street Return',(24,-49,25),(-2.0,-8.0,3.8),38),(1320,925)),
 ('Window_Section',camera('04 · Window Section',(54,-14,15),(24.4,4.25,6.7),20.7),(1320,925)),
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
scene.render.filepath='//Birdman_Axonometric.png'
light_from((.42,.55,-.72))
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type=='VIEW_3D':
            area.spaces.active.region_3d.view_perspective='CAMERA'
            area.spaces.active.overlay.show_overlays=False
assert len(events)==20 and all(scene.objects.get(event['id']+' | Film evidence') for event in events)
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(output/'Birdman_Narrative.blend'))
for name,view,size in views:
    if name=='Plan':
        light_from((.16,.25,-.92))
    else:
        light_from((.42,.55,-.72))
    scene.camera=view
    scene.render.resolution_x,scene.render.resolution_y=size
    scene.render.filepath='//Birdman_'+name+'.png'
    bpy.ops.render.render(write_still=True)
