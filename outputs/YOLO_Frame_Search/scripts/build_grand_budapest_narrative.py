"""Build the The Grand Budapest Hotel narrative study from its verified event index."""
import json
import math
from pathlib import Path

import bpy
from mathutils import Vector

app = Path(__file__).resolve().parents[1]
project = app / 'data/film_projects/grand-budapest-hotel'
output = app / 'blender_grand_budapest_narrative'
output.mkdir(exist_ok=True)
events = json.loads((project/'architecture-events-draft.json').read_text())['events']

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.name = 'The Grand Budapest Hotel | Narrative architecture'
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
site=group('Site and cuts through the datum')
frames=group('Reader, author and the limits of each narrative frame')
hotel=group('The shared hotel axis | 1968 and 1932')
service=group('Service space and the route of the painting')
trains=group('Two railway thresholds')
prison=group('The route below the hotel')
network=group('The concierges and the telephone')
mountain=group('The route above the hotel')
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


def portal(collection,name,x,y,z,width,height,mat=chalk,section=.55,depth=.68):
    """A frame parallel to the elevation, open at the bottom."""
    for side in (-1,1):
        wall(collection,name+' | jamb',x+side*(width+section)/2,y,z,section,depth,height,mat)
    slab(collection,name+' | head',x,y,z+height,width+2*section,depth,mat,section)


def cross_portal(collection,name,x,y,z,width,height,mat=chalk,section=.42,depth=.56):
    for side in (-1,1):
        wall(collection,name+' | jamb',x,y+side*(width+section)/2,z,depth,section,height,mat)
    slab(collection,name+' | head',x,y,z+height,depth,width+section*2,mat,section)


# Model datum is cut along the route below. Snow occupies the higher platform.
slab(site,'Continuous model base',0,.2,-4.35,84,57,basalt,.75)
slab(site,'Ground floor around the hotel',2.8,-1,-1.6,45.6,51.3,basalt,2.76)
slab(site,'Left cut outer boundary',-36.1,0,-1.6,10.5,52.2,basalt,2.76)
slab(site,'Left cut at the front',-25,-21.8,-1.6,12.3,9.6,basalt,2.76)
slab(site,'Left cut at the rear',-25,20.2,-1.6,12.3,12.6,basalt,2.76)
slab(site,'Land for the upper route',33.7,0,-1.6,15.8,52.4,basalt,2.76)
slab(site,'Front inscription strip',-.1,-25.95,-1.46,77.8,1.25,grey,.12)
number('T H E   G R A N D   B U D A P E S T   H O T E L',-37.2,-26.14,-1.44,.86,chalk,'LEFT')
number('N A R R A T I V E   S P A C E',-37.2,-27.05,-1.58,.4,chalk,'LEFT')

# The frame story occupies one continuous axis, facing inward and outward.
slab(frames,'Reader’s forecourt',0,-22.3,-.86,29.4,4.8,bone,.4)
slab(frames,'Memorial plinth',-5.9,-23.25,-.71,2.8,2.05,grey,.23)
wall(frames,'Memorial silhouette',-5.9,-23.25,-.70,.9,.8,1.57,chalk)
slab(frames,'Writer’s platform',0,-14.95,.75,19.1,8.0,bone,.42)
ribbon(frames,'The story opens inward',[(0,-24.25,-.86),(0,-20.20,-.86),
       (0,-17,.75),(0,-12.65,.75),(0,-9.16,2.26),(0,-6.16,2.26)],2.54,chalk)
portal(frames,'01 | The outer frame',0,-21.25,-.86,24,6.0,bone,.72,.78)
portal(frames,'02 | The writer’s frame',0,-15.10,.75,17.30,7.65,chalk,.62,.77)
portal(frames,'03 | The inner frame',0,-8.56,2.26,12.6,9.05,chalk,.67,.92)
wall(frames,'Writer’s offset screen',-6.9,-13.2,.75,4.8,.37,2.36,grey)
wall(frames,'Writer’s offset screen',6.9,-13.2,.75,4.8,.37,2.36,grey)
slab(frames,'Writer’s table edge',4.25,-13.85,1.55,2.8,1.0,ink,.21)

# Both hotel interiors share the center and facing. One is mostly empty.
slab(hotel,'1968 | Empty lobby',0,3.1,2.26,25.8,20.9,bone,.58)
slab(hotel,'1968 | Dinner landing',0,10.9,2.52,12.3,5.0,grey,.42)
slab(hotel,'1968 | Table at the center',0,11.2,3.3,3.15,1.9,chalk,.25)
for x in (-12.55,12.55):
    wall(hotel,'1968 | Side wall',x,2.0,2.26,.43,16.6,3.46,grey)
for x in (-9.0,9.0):
    wall(hotel,'1968 | Low lobby bench',x,.6,2.26,2.5,.78,.55,grey)
wall(hotel,'1968 | Black rear opening left',-6.7,13.62,2.26,10.5,.48,4.4,grey)
wall(hotel,'1968 | Black rear opening right',6.7,13.62,2.26,10.5,.48,4.4,grey)

# Open U-shaped galleries expose the later lobby below. The axis stays visible through both.
slab(hotel,'1932 | Rear lobby gallery',0,9.85,8.40,26.5,7.95,chalk,.57)
for x in (-9.72,9.72):
    slab(hotel,'1932 | Gallery wing',x,1.5,8.40,7.02,16.5,chalk,.57)
    wall(hotel,'1932 | Facade cheek',x+(-3 if x<0 else 3),2.7,8.40,.47,16.5,4.85,chalk)
    for y in (-6.15,-2.72,.70,4.12,7.54,10.96):
        wall(hotel,'1932 | Repeated gallery column',x*.65,y,8.40,.54,.62,4.10,bone)
    slab(hotel,'1932 | Gallery column head',x*.65,2.4,12.5,.72,18.25,chalk,.50)
    slab(hotel,'1932 | Walking ledge along the void',x*.62,1.90,8.42,.95,16.25,grey,.20)
for y in (-6.2,5.76,12.62):
    portal(hotel,'1932 | Axial opening',0,y,8.40,11.58,4.5,chalk,.62,.78)
for x in (-10.4,-5.25,0,5.25,10.4):
    wall(hotel,'1932 | Rear screen pier',x,13.4,8.4,.68,.58,5.45,chalk)
slab(hotel,'1932 | Rear beam',0,13.4,13.85,26.2,.73,chalk,.57)
slab(hotel,'1932 | Upper viewing balcony',0,10.80,14.1,16.65,3.8,bone,.53)
for x in (-6.8,-3.4,0,3.4,6.8):
    wall(hotel,'Upper balcony mullion',x,9.08,14.1,.25,.28,1.64,chalk)
slab(hotel,'Upper balcony railing',0,9.08,15.76,15.1,.28,chalk,.21)
for x in (-11.76,11.76):
    for y in (-5.7,2.2,9.2):
        wall(site,'Hotel edge pier',x,y,2.26,.72,.80,5.65,grey)
for i in range(10):
    slab(hotel,'Double stair | left',-6.85,-5.45+i*.55,2.64+i*.56,2.16,.67,bone,.25)
    slab(hotel,'Double stair | right',6.85,-5.45+i*.55,2.64+i*.56,2.16,.67,bone,.25)
for x in (-6.85,6.85):
    ribbon(hotel,'Continuous stair stringer',[(x,-5.85,2.31),(x,-.27,7.60),(x,.90,8.37)],1.6,grey,.46)

# Return to the same 1932 lobby after the occupation. Obstructions are offset from its axis.
slab(service,'Off-axis return ledge',0,5.24,8.4,11.7,2.06,chalk,.35)
wall(service,'Occupation screen left',-4.76,4.23,8.40,3.55,.45,3.55,grey)
wall(service,'Occupation screen right',4.15,6.28,8.40,4.10,.45,2.72,grey)
slab(service,'Projection above the drop',-1.2,9.15,14.1,5.65,3.45,chalk,.43)
slab(service,'Low landing below the drop',-1.1,7.32,2.26,4.05,2.48,bone,.31)
ribbon(service,'Service route at the left of the axis',[(-14.9,12.1,8.41),(-14.3,8.4,8.41),
       (-15.55,2.4,6.95),(-15.48,-3.0,5.18),(-13.2,-7.8,3.67),(-11.0,-8.37,2.26)],1.96,bone)
slab(service,'Side platform for the bakery',-17.4,-9.00,3.62,6.6,5.05,bone)
wall(service,'Service room street screen',-19.95,-8.9,3.62,.29,4.62,2.72,chalk)
wall(service,'Service room inner screen',-17.95,-6.58,3.62,4.29,.32,2.43,grey)
slab(service,'Inheritance hall',-16.15,14.80,8.4,9.8,7.18,bone,.48)
wall(service,'Inheritance hall enclosing wall',-16.1,18.22,8.4,9.22,.42,4.04,chalk)
for x in (-19.8,-16.5,-13.2):
    wall(service,'Repeated side baffle',x,15.5,8.4,.36,3.76,3.02,grey)
ribbon(service,'The painting leaves by the side',[
    (-16.05,13.4,8.4),(-14.35,12.5,8.4),(-11.8,11.25,8.4),(-9.75,11,8.4)],1.48,chalk)
for x,y in [(-19.2,16.6),(-13.8,16.5)]:
    wall(site,'Inheritance hall pier',x,y,-1.6,.7,.78,9.52,grey)

# Identical train sections, reached at different beats, have different thresholds.
for x,y,level,closed in [(-27.8,-14.2,1.55,False),(27.8,-14.2,1.55,True)]:
    slab(trains,'Compartment floor',x,y,level,12.9,5.3,bone,.51)
    for side in (-1,1):
        wall(trains,'Compartment side',x,y+side*2.49,level,12.48,.33,2.48,grey)
    for dx in (-5.72,-2.8,.05,2.91,5.77):
        cross_portal(trains,'Repeated carriage rib',x+dx,y,level,4.75,3.9,bone,.34,.46)
    if closed:
        wall(trains,'Second check | sealed threshold',x+2.88,y,level,.60,5.06,3.83,ink)
    else:
        wall(trains,'First check | partly open threshold',x+2.88,y+1.63,level,.61,1.58,3.45,grey)
    for offset in (-4.6,4.6):
        wall(site,'Carriage stand',x+offset,y,-1.55,.62,.78,2.61,grey)
ribbon(trains,'Outbound on the left rail',[(-9.3,-15.18,.75),(-15.6,-14.95,1.55),(-22.5,-14.2,1.55)],1.78,chalk)
ribbon(trains,'Return to the second rail',[(10.1,-15.2,.75),(16.72,-14.99,1.55),(22.48,-14.2,1.55)],1.78,chalk)

# West: the floor descends through an open slot then returns by an outer ramp.
slab(prison,'Prison low datum',-25.35,1.55,-3.94,11.4,30.69,grey,.35)
slab(prison,'Visiting platform',-25.1,-5.66,-2.9,10.64,6.9,bone,.37)
for y,z in [(-8.2,-2.9),(-4.5,-2.9),(-.92,-3.28),(3.8,-3.72),(8.12,-3.87)]:
    portal(prison,'Thick threshold in the prison trench',-25.7,y,z,5.8,3.75,grey,.67,1.2)
for x in (-29.9,-21.19):
    wall(prison,'Cut side of the prison',x,1.34,-3.91,.47,21.9,2.28,bone)
for x in (-26.65,-25.6,-24.55):
    wall(prison,'Visiting grille',x,-3.93,-2.9,.10,.2,2.49,ink)
ribbon(prison,'Down from the hotel to the cell block',[(-17.15,-9.1,3.62),(-20.0,-10.9,2.14),
       (-23.65,-11.10,.3),(-25.28,-8.6,-1.86),(-25.35,-6.32,-2.9),
       (-25.62,.37,-3.47),(-25.71,7.24,-3.87),(-26.21,11.3,-3.90)],2.06,chalk)
ribbon(prison,'Escape | climb back to outside',[(-26.21,11.3,-3.9),(-27.9,13.65,-3.12),
       (-27.0,16.65,-1.23),(-25.75,18.7,.12),(-22.1,20.25,1.46),(-18.05,18.9,2.56)],1.88,bone)

# Communication bridges gaps between rooms while the physical route remains discontinuous.
for i,(x,y,z) in enumerate([(-12.1,21,2.56),(-4.15,22.25,3.58),(4.1,22.25,4.43),(12.2,21.0,5.27)]):
    slab(network,'Conjoined only by the call',x,y,z,5.2,5.35,bone,.44)
    portal(network,'An opening at each concierge desk',x,y+.94,z,3.45,3.29,chalk,.49,.65)
    wall(network,'Concierge counter',x,y-.14,z,2.72,.62,1,grey)
    wall(site,'Telephone platform support',x,y,-1.6,.91,1.15,z+1.25,grey)
ribbon(network,'Lead to the next station',[(13.4,20.04,5.27),(17.75,17.65,5.12),
       (20.61,16.15,5.53),(25.25,15.7,6.54)],2.17,bone)

# East: a broad open fall and a narrow crossing distinguish the alpine episodes.
slab(mountain,'Lower snow platform',29.9,1.7,1.88,18.6,19.4,chalk,.62)
slab(mountain,'First alpine shelf',31.23,6.35,4.9,15.95,7.8,bone,.62)
slab(mountain,'Second alpine shelf',31.95,12.75,8.4,13.81,8.78,chalk,.60)
slab(mountain,'Observatory platform',28.28,17.53,11.3,8.55,7.7,bone,.60)
slab(mountain,'Monastery platform',34.35,3.00,12.8,9.0,8.95,chalk,.59)
for x,y,z,h in [(25.85,17.6,11.3,4.1),(30.6,17.6,11.3,4.1),(36.6,3.25,12.8,3.92)]:
    wall(mountain,'Alpine tower wall',x,y,z,.53,4.6,h,grey if x<29 else chalk)
slab(mountain,'Observation lintel',28.28,17.6,15.4,5.40,4.6,chalk,.48)
slab(mountain,'Monastery inner divider',34.4,3.35,13.95,4.8,.35,grey,1.15)
wall(mountain,'Monastery rear face',34.35,7.15,12.8,8.93,.46,3.60,chalk)
ribbon(mountain,'Bent ascent to the observatory',[(23.42,16.3,6.13),(24.6,14.00,7.22),
       (30.0,12.20,8.4),(32.77,13.58,8.4),(31.3,16.92,10.65),(28.99,17.8,11.3)],2.18,bone)
ribbon(mountain,'Narrow crossing across the high void',[(29.4,15.15,11.3),(30.6,11.12,11.80),
       (32.08,7.68,12.68),(33.15,5.61,12.8)],1.18,grey)
ribbon(mountain,'The snow path at the edge',[(35.45,1.46,12.8),(38.8,.13,12.65),(38.76,-3.44,10.01),
       (35.95,-6.4,7.2),(32.56,-5.88,5.23),(30.15,-3.63,3.60),(26.1,-4.33,2.95)],2.00,chalk,.44)
for x,y,z in [(28.2,18.2,10.7),(34.4,3.6,12.28),(37.4,1.03,12.33),
              (31.72,12.7,7.8),(35.95,-5.72,6.50),(26.2,15.5,6.64)]:
    wall(site,'Alpine support',x,y,-1.6,1.05,1.1,z+1.51,grey)

positions=[
 (-3.1,-22.21,-.86),(4.2,-12.26,.75),(-3.15,-3.48,2.26),(0,11.2,3.3),
 (-3.72,8.1,8.4),(-9.82,1.8,8.4),(-17.22,-9.03,3.62),(-29.7,-14.0,1.55),
 (-15.92,16.81,8.4),(-14.2,8.77,8.4),(-26.0,-5.75,-2.9),(-25.63,.60,-3.48),
 (-19.65,13.65,8.4),(-26.17,14.9,-2.27),(-4.15,21.65,3.58),(19.2,16.85,5.24),
 (29.98,12.30,11.72),(35.75,-6.0,7.2),(4.41,5.26,8.4),(-1.35,8.65,14.1),
 (30.20,-1.25,1.88),(28.1,-14.24,1.55),(4.33,10.06,2.52),(3.63,-22.3,-.86),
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
    number(code[1:],x,y,z,.63,chalk if code in {'E04','E12','E14'} else ink)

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
 ('Axonometric',camera('01 · Axonometric',(52,-89,65),(0,0,4.6),104),(1760,1170)),
 ('Plan',camera('02 · Plan',(0,.2,115),(0,0,0),90,True),(1600,1120)),
 ('Narrative_Axis',camera('03 · Narrative Axis',(0,-82,28),(0,-.4,5.8),41),(1320,925)),
 ('Levels',camera('04 · Levels',(41,-73,9),(2,3,4.9),91),(1600,838)),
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
scene.render.filepath='//Grand_Budapest_Axonometric.png'
light_from((.42,.55,-.72))
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type=='VIEW_3D':
            area.spaces.active.region_3d.view_perspective='CAMERA'
            area.spaces.active.overlay.show_overlays=False
assert len(events)==24 and all(scene.objects.get(event['id']+' | Film evidence') for event in events)
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(output/'Grand_Budapest_Narrative.blend'))
for name,view,size in views:
    if name in {'Plan','Narrative_Axis'}:
        light_from((.16,.25,-.92))
    else:
        light_from((.42,.55,-.72))
    scene.camera=view
    scene.render.resolution_x,scene.render.resolution_y=size
    scene.render.filepath='//Grand_Budapest_'+name+'.png'
    bpy.ops.render.render(write_still=True)
