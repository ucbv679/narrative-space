"""Build the Chungking Express narrative study from its verified event index."""
import json
import math
from pathlib import Path

import bpy
from mathutils import Vector

app = Path(__file__).resolve().parents[1]
project = app / 'data/film_projects/chungking-express'
output = app / 'blender_chungking_express_narrative'
output.mkdir(exist_ok=True)
events = json.loads((project/'architecture-events-draft.json').read_text())['events']

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.name = 'Chungking Express | Narrative architecture'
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


chalk=material('Chalk plaster',.83)
bone=material('Pale cast concrete',.66)
grey=material('Sanded concrete',.36)
ink=material('Graphite',.085)
basalt=material('Basalt site plate',.16)
water=material('Reflecting court',.19,.16,.27)
site=group('Site and structural supports')
west=group('First story | Cop 223 and the blonde woman')
hub=group('Shared threshold | Midnight Express')
apartment=group('Second story | Apartment and overlapping routes')
east=group('Two Californias | The missed appointment')
paths=group('Changes of direction and level')
markers=group('Numbered events and film references')
studio=group('Cameras and lighting')
removable_roofs=[]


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


def canopy(collection,name,x,y,z,dx,dy,mat=grey):
    obj=slab(collection,name,x,y,z,dx,dy,mat,.27)
    removable_roofs.append(obj)
    return obj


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


def arc_points(x,y,radius,start,end,z1,z2=None):
    length=max(3,math.ceil(abs(end-start)/5))
    return [(x+radius*math.cos(math.radians(start+(end-start)*i/length)),
             y+radius*math.sin(math.radians(start+(end-start)*i/length)),
             z1 if z2 is None else z1+(z2-z1)*i/length) for i in range(length+1)]


def arc(collection,name,x,y,radius,start,end,z,thickness,height,mat):
    return ribbon(collection,name,arc_points(x,y,radius,start,end,z+height-.034),thickness,mat,height)


def number(label,x,y,z,size=.61,mat=ink,align='CENTER'):
    curve=bpy.data.curves.new(label,'FONT')
    curve.body,curve.size,curve.align_x=label,size,align
    obj=bpy.data.objects.new(label,curve)
    markers.objects.link(obj)
    obj.location=(x,y,z+.020)
    curve.materials.append(mat)


def supported_deck(collection,name,x,y,z,dx,dy,mat=chalk):
    height=z-.37+1.55
    if height>.1:
        wall(site,name+' | Plinth',x,y,-1.55,dx*.60,dy*.56,height,grey)
    return slab(collection,name,x,y,z,dx,dy,mat)


slab(site,'Continuous site plate',.85,.1,-2.13,63,43,basalt,.62)
slab(site,'Upper site plate',-.1,.15,-1.55,60.8,40.7,basalt,.58)
# Low bands on the long edges frame the model without blocking the view.
slab(site,'Northern coping',.1,20.0,-1.49,60.4,.54,grey,.075)
slab(site,'Southern coping',.1,-19.53,-1.49,60.4,.51,grey,.075)

# West: two near paths, a set of expired thresholds and a brief, shared pause.
supported_deck(west,'Night passage',-24.1,-10.75,.25,8.7,7.9,bone)
ribbon(paths,'223 entry',[(-29,-16,-.16),(-26,-14,.11),(-24.9,-12.1,.25),
       (-22.4,-9.2,.29),(-18.8,-8.2,.58)],1.35,chalk)
ribbon(paths,'Blonde woman | lower lane',[(-29.1,-6.55,.08),(-26.7,-8.8,.25),(-22.9,-10.38,.27),
       (-20.14,-10.2,.32),(-18,-7.8,.61)],1.30,grey)
for x,y,dx,dy,h,angle in [(-26.29,-11.18,.29,4.8,3.85,-.46),(-23.68,-10.43,.23,2.42,3.13,-.71),
                          (-21.49,-12.4,.32,3.1,3.02,-.27),(-22.70,-8.57,.31,2.67,3.63,-.60)]:
    wall(west,'Passage blade',x,y,.25,dx,dy,h,ink if x<-25 else bone,angle)
canopy(west,'Narrow overhead aperture',-24.25,-10.57,4.15,3.06,3.28,grey)

supported_deck(west,'Expiry thresholds',-24.9,-.30,.73,9,6.25)
for i,x in enumerate([-28.5,-27.15,-25.8,-24.45,-23.10,-21.75]):
    y=-.25+(i%3)*.12
    gap=1.92-i*.18
    h=2.25+i*.15
    for side in [-1,1]:
        wall(west,'Repeated jamb with decreasing clear opening',x,y+side*(gap/2+.61),.73,.28,1.17,h,
             bone if side==1 else grey)
    canopy(west,'Expiry lintel',x,y,.73+h+.15,.29,gap+2.38,ink if i==5 else chalk)
ribbon(paths,'Passage to expiry rooms',[(-18.8,-8.2,.58),(-19.25,-4.85,.72),(-20.66,-2.4,.73),
       (-23.50,-.2,.734)],1.41,bone)
ribbon(paths,'Return from the wait',[(-20.70,.44,.73),(-16.50,-.06,.78),(-11.3,-2.8,1.2),(-8.35,-2.9,1.2)],
       1.33,chalk)
ribbon(paths,'Branch toward the departure concourse',[(-25.95,2.3,.74),(-25.77,5.31,1.06),(-23.7,8.4,1.62),
       (-21.51,9.6,1.62)],1.35,grey)

supported_deck(west,'Departure concourse',-22,11.4,1.62,10.4,8.2)
for i,x in enumerate([-25.7,-23.7,-21.7,-19.7,-17.85]):
    wall(west,'Concourse screen',x,12.56,1.62,.27,4.84,3.6-i*.25,grey if i==0 else chalk)
    slab(west,'Disappearing spur',x,15.15,1.62,1.0,3.1-i*.43,bone,.24)
wall(west,'Departure facade',-22.24,8.33,1.62,7.04,.30,3.17,ink)
canopy(west,'Concourse canopy',-23.42,12.61,5.37,6.62,3.14,grey)

supported_deck(west,'Parallel seats',-13.0,5.3,1.21,7.6,7.46,bone)
wall(west,'Seat-side dividing wall',-12.82,5.50,1.21,.21,3.64,.91,ink,.18)
for y,h in [(3.18,2.99),(7.05,3.20)]:
    wall(west,'Parallel room screen',-13.80,y,1.21,4.3,.30,h,grey if y<4 else chalk,.17)
ribbon(paths,'Street to the shared pause',[(-20.7,-.26,.73),(-19.6,2.15,.85),(-16,4.30,1.21)],1.53,chalk)
ribbon(paths,'Concourse turns into the shared pause',[(-17.8,10.3,1.62),(-16.24,9.45,1.50),
       (-15.26,7.10,1.21)],1.23,grey)
ribbon(paths,'Rise toward the room',[(-10.2,6.75,1.21),(-8.5,8.8,1.67),(-8.8,11.28,2.49),
       (-10.16,12.08,2.68)],1.34,bone)
supported_deck(west,'The brief room',-10.6,14.85,2.68,8.32,6.55)
wall(west,'Acoustic enclosure',-10.8,17.5,2.68,7.43,.35,2.42,ink)
wall(west,'Room wing',-14.42,15.0,2.68,.34,4.93,2.63,bone)
wall(west,'Room wing',-7.05,15.45,2.68,.34,4.39,2.63,chalk)
slab(west,'A single low compartment',-12.42,15.14,3.23,2.39,2.52,grey,.54)
canopy(west,'Low half roof',-11.78,15.62,5.56,5.72,3.47,grey)
run=arc_points(-2.65,12.52,5.15,166,22,2.69,2.07)
ribbon(paths,'Running loop along the rim',[(-7.05,15.2,2.68),*run, (3.38,11.4,1.92),
       (2.52,8.07,1.30)],1.37,bone)
for x,y,z in [(-5.40,16.9,2.28),(-2.35,17.6,2.12),(1.0,15.9,1.93),(3.14,11.8,1.66)]:
    wall(site,'Running loop pier',x,y,-1.55,.47,.54,z+1.56,grey)

# Shared counter: a single permeable crescent with distinct arrival lines.
supported_deck(hub,'Common public platform',-.05,-.66,1.20,16.7,12.9,bone)
arc(hub,'Outer arc of the aperture wall',-.18,-.65,5.82,39,146,1.20,.32,3.15,ink)
arc(hub,'Inner counter',-.18,-.65,3.88,23,150,1.20,.47,.91,grey)
arc(hub,'Partial southern edge',-.18,-.65,5.95,206,326,1.20,.37,1.46,chalk)
arc(hub,'Handover lintel',-.18,-.65,5.5,0,27,4.04,.77,.27,chalk)
arc(hub,'Split at the west approach',-.18,-.65,4.51,157,202,1.20,.19,2.22,bone)
for x,y in [(-6.26,-3.9),(5.47,-1.60),(6.03,1.18),(-4.02,4.76)]:
    wall(hub,'Counter aperture post',x,y,1.20,.18,.21,2.84,grey)
wall(hub,'Exchange slot west pier',2.49,2.84,1.20,.30,.29,2.88,bone)
wall(hub,'Exchange slot east pier',4.12,2.84,1.20,.30,.29,2.88,bone)
wall(hub,'Exchange slot lower apron',3.31,2.84,1.20,1.92,.25,.79,grey)
canopy(hub,'Exchange slot upper edge',3.31,2.84,3.92,2.05,.39,ink)
ribbon(paths,'Two sides of the same threshold', [(-8.35,-2.86,1.20),(-6.88,-2.83,1.209),
       (-5.02,-2.22,1.209),(-3.73,-1.39,1.21),(.05,-1.31,1.21),
       (3.90,-.91,1.211),(7.88,1.0,1.211)],1.31,chalk)
ribbon(paths,'Public return to the threshold',[(2.55,8.1,1.30),(3.98,5.38,1.20),
       (5.7,4.08,1.20),(6.12,1.6,1.209)],1.37,bone)

# One apartment footprint, two registrations of who occupies it.
supported_deck(apartment,'Existing apartment outline',14.8,9.6,2.12,11.9,9.1,grey)
slab(apartment,'Aligned upper apartment outline',14.8,9.6,4.34,11.9,9.1,chalk,.38)
for z in (2.12,4.34):
    wall(apartment,'Apartment back elevation',14.65,13.70,z,10.79,.32,2.05 if z<3 else 3.07,
         grey if z<3 else ink)
    wall(apartment,'Original partition',11.30,9.45,z,.31,4.33,1.87 if z<3 else 2.79,bone)
    wall(apartment,'Aperture pier',18.96,10.5,z,.35,2.22,1.86 if z<3 else 2.63,chalk)
for x,y,h in [(14.50,8.02,2.58),(16.21,10.88,2.43),(18.82,7.67,2.91)]:
    wall(apartment,'Shifted partition',x,y,4.34,.26,2.88,h,bone)
canopy(apartment,'Apartment interrupted roof',16.46,12.46,7.56,7.38,2.53,grey)
wall(apartment,'Vertical light well',9.31,11.62,2.12,.22,2.64,4.93,ink)
ribbon(paths,'663 approach to the original apartment',[(7.0,1.16,1.22),(9.20,2.02,1.38),
       (11.65,3.85,1.94),(11.90,6.6,2.12)],1.42,grey)
ribbon(paths,'Faye enters from the other side',[(6.18,4.2,1.21),(7.50,7.35,1.62),(7.68,13.98,2.86),
       (11.32,16.55,3.62),(15.9,16.55,3.96),(16.65,13.7,4.346)],1.35,chalk)
# Tall back wall leaves an entry cut in the same footprint at the upper level.
original=apartment.objects['Apartment back elevation.001']
original.dimensions.x=5.08
original.location.x=11.78
wall(apartment,'Upper aperture right return',19.75,13.70,4.34,1.81,.32,3.07,ink)
supported_deck(apartment,'Meeting shelf by the threshold',19.5,3.25,1.06,8.70,5.66,bone)
slab(apartment,'Sunken water surface',19.51,2.88,1.08,4.14,2.76,water,.06)
for x,y,dx,dy in [(19.5,1.42,4.8,.24),(19.5,4.34,4.8,.23),(17.28,2.89,.24,2.69),(21.75,2.89,.24,2.69)]:
    wall(apartment,'Basin lip',x,y,1.06,dx,dy,.20,grey)
ribbon(paths,'Upper route toward the meeting shelf',[(19.8,10.25,4.345),(22.3,9.07,3.66),
       (23.3,6.75,2.23),(22.25,4.77,1.065)],1.33,bone)
ribbon(paths,'Lower route toward the meeting shelf',[(16.3,6.64,2.123),(16.62,5.18,1.75),
       (16.3,3.7,1.063)],1.37,grey)

# The matching apertures face one another across a gap without a walkway.
supported_deck(east,'California restaurant | Waiting',11.35,-11.39,1.21,8.64,7.75,bone)
supported_deck(east,'California | Distant landing',25.03,-12.08,3.26,7.65,7.72,grey)
for x,y,z,sign in [(14.99,-11.4,1.21,1),(21.43,-12.0,3.26,-1)]:
    wall(east,'California | Long jamb',x,y-2.13,z,.45,2.12,4.04,chalk)
    wall(east,'California | Short jamb',x,y+2.18,z,.45,2.02,3.45,ink)
    canopy(east,'California | Lintel',x,y,z+4.08,1.22,6.40,bone)
    wall(east,'California | Return wing',x-sign*1.19,y-3.17,z,2.7,.33,2.65,grey)
slab(site,'Deep separation between the two platforms',18.22,-11.88,-1.49,4.85,8.90,ink,.115)
ribbon(paths,'Approach to the waiting platform',[(6.54,-5.3,1.2),(7.49,-7.22,1.21),
       (8.60,-9.44,1.216),(12.63,-11.38,1.219)],1.48,bone)
ribbon(paths,'The diverted approach',[(21.80,2.23,1.06),(24.76,.84,1.43),(27.71,-3.04,2.20),
       (28.0,-7.32,3.12),(26.26,-8.81,3.26)],1.32,grey)
ribbon(paths,'A later return to the shop',[(24.84,-15.43,3.263),(26.0,-17.44,2.97),
       (22.64,-18.30,2.32),(14.23,-18.3,1.54),(7.9,-15.95,1.20),
       (4.59,-10.3,1.20),(3.74,-6.52,1.202),(2.85,-4.84,1.218)],1.50,chalk)
for x,y,z in [(23.6,7.7,2.35),(27.5,-2.9,1.93),(27.8,-6.6,2.68),(24.8,-17.4,2.43),
              (18.9,-18.35,1.82),(10.05,-16.76,1.10),(5.76,-12.4,.94),(8.1,11.9,2.20)]:
    wall(site,'Walkway pier',x,y,-1.55,.45,.55,z+1.56,grey)

positions=[
 (-24.45,-11.1,.25),(-5.80,-4.37,1.20),(-20.22,11.03,1.62),(-24.84,-.25,.73),
 (-14.47,5.28,1.21),(-10.38,14.54,2.68),(-1.38,17.43,2.37),(-5.61,.56,1.21),
 (.55,-2.70,1.21),(3.29,2.15,1.21),(12.89,7.68,2.13),(15.63,8.60,4.35),
 (19.52,2.89,1.08),(11.58,-11.15,1.22),(19.31,-18.24,2.01),(4.36,-3.90,1.21),
]
for event,(x,y,z) in zip(events,positions,strict=True):
    code=event['id']
    obj=bpy.data.objects.new(code+' | Film evidence',None)
    markers.objects.link(obj)
    obj.location=(x,y,z+.16)
    obj.empty_display_size=.24
    obj.hide_set(True)
    for field in ('title','film_start','film_end','story_order','location','spatial_action'):
        obj[field]=event[field]
    obj['frames']='; '.join(f"{r['seconds']} s / Frame Index {r['frame_id']}" for r in event['evidence'])
    floor_x,floor_y,floor_z={'E11':(10.57,6.44,2.12),'E13':(19.55,1.92,1.105),
                             'E15':(19.31,-18.27,2.08)}.get(code,(x,y,z))
    number(code[1:],floor_x,floor_y,floor_z,mat=chalk if code in {'E11','E13'} else ink)
number('C H U N G K I N G   E X P R E S S',-28.7,-18.46,-1.52,.80,chalk,'LEFT')
number('N A R R A T I V E   S P A C E',-28.7,-19.26,-1.52,.41,chalk,'LEFT')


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
 ('Axonometric',camera('01 · Axonometric',(44,-61,48),(.35,.0,1.55),80.7),(1720,1100)),
 ('Plan',camera('02 · Plan',(.40,.22,90),(.40,.22,0),68.5,True),(1550,1090)),
 ('Midnight_Express',camera('03 · Midnight Express',(-5,-21,24),(-.10,-.27,1.60),24.5),(1320,925)),
 ('Two_Californias',camera('04 · Two Californias',(30,-30,20),(18.0,-11.84,2.8),23.0),(1320,925)),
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
scene.cycles.samples=15
scene.cycles.use_denoising=True
scene.render.film_transparent=True
scene.render.image_settings.file_format='PNG'
scene.render.image_settings.color_mode='RGBA'
scene.view_settings.view_transform='AgX'
scene.camera=views[0][1]
scene.render.resolution_x,scene.render.resolution_y=views[0][2]
scene.render.filepath='//Chungking_Express_Axonometric.png'
light_from((.42,.55,-.72))
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type=='VIEW_3D':
            area.spaces.active.region_3d.view_perspective='CAMERA'
            area.spaces.active.overlay.show_overlays=False
assert len(events)==16 and all(scene.objects.get(event['id']+' | Film evidence') for event in events)
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(output/'Chungking_Express_Narrative.blend'))
for name,view,size in views:
    for roof in removable_roofs:
        roof.hide_render=name=='Plan'
    if name=='Plan':
        light_from((.16,.25,-.92))
    else:
        light_from((.42,.55,-.72))
    scene.camera=view
    scene.render.resolution_x,scene.render.resolution_y=size
    scene.render.filepath='//Chungking_Express_'+name+'.png'
    bpy.ops.render.render(write_still=True)
