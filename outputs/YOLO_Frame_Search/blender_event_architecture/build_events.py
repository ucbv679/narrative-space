"""Architectural interpretation of convergence, concealment and flashback."""
from pathlib import Path
import bpy
import json
import sqlite3
from math import ceil
from mathutils import Vector, Matrix

OUT=Path(__file__).resolve().parent
bpy.ops.wm.read_factory_settings(use_empty=True)
scene=bpy.context.scene
scene.name='01 · Event-driven architecture'
scene.render.engine='CYCLES'
scene.cycles.device='CPU'
scene.cycles.samples=12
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

base=collection('Architecture · Event rooms')
gaze=collection('Viewing · Reveal and conceal')
time=collection('Time · Earlier events loop')
relationships=collection('Relationships · Paths by named role')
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


APP=OUT.parent
# Manually selected plot beats, anchored to sampled frames and existing scene
# correspondence. Roles describe the beat and can extend beyond its still.
spec=[
    (624,2,'Conditional admission','The first negotiated ride creates an uneasy group.','ABCD',(-12,-9,0),(4.7,4.1)),
    (1402,9,'A second negotiation','Another stranger asks to join the group.','ABE',(-5.7,-9,0),(4.0,4.1)),
    (2256,19,'Shared threshold','The travelers enter an already occupied enclosure.','BC',(2,-8,0),(5.7,5.4)),
    (5820,34,'Withheld action','The film returns to an overlooked action and changes what the audience knows.','CAH',(8.25,-2.0,0),(4.7,4.8)),
    (6350,36,'Shifting suspicion','The group fragments into observers and suspects.','AEFGO',(11,4.9,0),(6.5,5.4)),
    (7392,39,'Earlier arrivals','The flashback introduces the earlier group and reframes their identities.','FGKOI',(4.8,9.1,4.20),(7.3,4.4)),
    (8392,48,'Threshold revisited','The flashback reaches the same arrival from information previously withheld.','HFGO',(2,-8,4.20),(5.7,5.4)),
    (8958,51,'A competing offer','An offer tests who will align with whom.','ACE',(-3.8,1.4,0),(5.7,5)),
    (9760,51,'Closing alliance','The ending narrows the encounter to the last two allies.','AE',(-11,5.5,0),(4.7,4.2)),
]
events=[]
with sqlite3.connect(f'file:{APP}/data/frame_index.sqlite3?mode=ro',uri=True) as db, sqlite3.connect(
        f'file:{APP}/data/screenplay/alignment.sqlite3?mode=ro',uri=True) as script_db:
    flash=list(db.execute('SELECT start_seconds,end_seconds FROM narrative_flashbacks WHERE dataset_id=1').fetchone())
    for i,(t,scene_id,title,reason,roles,pos,size) in enumerate(spec,1):
        frame_id,path,top,bottom=db.execute(
            'SELECT id,image_path,active_top,active_bottom FROM frames WHERE dataset_id=1 AND time_seconds=?',(t,)).fetchone()
        recorded=dict(db.execute('SELECT role,source FROM frame_roles WHERE frame_id=?',(frame_id,)))
        link=script_db.execute('SELECT status FROM scene_links WHERE dataset_id=1 AND scene_id=? AND start_seconds<=? AND end_seconds>=?',
                               (scene_id,t,t)).fetchone()
        assert link and link[0]!='rejected',(scene_id,t)
        events.append(dict(number=i,time=t,script_scene=scene_id,alignment=link[0],title=title,reason=reason,
                           roles=list(roles),recorded_roles=recorded,position=pos,size=size,frame_id=frame_id,
                           image=path,crop=[top,bottom]))
role_info={role['id']:role for role in json.loads((APP/'blender_story_v1/story_data.json').read_text())['roles']}

floor_dark=material('Graphite plinth',(.075,.11,.115))
neutral=material('Event floor',(.28,.33,.32))
metal=material('Earlier layer · bronze',(.52,.31,.115))
joint=material('Connectors',(.33,.39,.38))
highlight=material('Threshold markers',(.86,.80,.65))
secret=material('Withheld information',(.64,.33,.064))
visible=material('Visible fragment',(.032,.38,.35))
screen_mat=material('Opaque planes',(.69,.67,.60))
risk=material('Isolation plates',(.39,.25,.29))
block('Ground datum',(0,0,-.55),(35.5,29.,.85),floor_dark)

def tube(name,coords,mat,coll,radius=.085):
    return route(name,coords,mat,coll,radius=radius)

def deck(name,a,b,width,mat,coll):
    a,b=Vector(a),Vector(b)
    direction=b-a
    direction.z=0
    normal=Vector((-direction.y,direction.x,0)).normalized()*width/2
    top=[a+normal,a-normal,b-normal,b+normal]
    verts=top+[v-Vector((0,0,.26)) for v in top]
    mesh=bpy.data.meshes.new(name)
    mesh.from_pydata(verts,[],[(0,1,2,3),(7,6,5,4),(0,4,5,1),(1,5,6,2),(2,6,7,3),(3,7,4,0)])
    mesh.update()
    mesh.materials.append(mat)
    obj=bpy.data.objects.new(name,mesh)
    coll.objects.link(obj)
    return obj

def path_between(a,b,waypoints,mat,coll,width=1.50):
    for j,(start,end) in enumerate(zip(waypoints,waypoints[1:]),1):
        if (Vector(end)-Vector(start)).length>1e-5:
            # Drop connectors slightly below platform faces to keep overlapping meshes distinct.
            offset=Vector((0,0,.036+.003*j))
            deck(f'{a:02} → {b:02} · span {j}',Vector(start)-offset,Vector(end)-offset,width,mat,coll)
    tube(f'{a:02} → {b:02} · viewer direction',[(x,y,z+.09) for x,y,z in waypoints],
         amber if coll==time else highlight,coll,.054)

positions={n['number']:n['position'] for n in events}
for event in events:
    i=event['number']
    x,y,z=event['position']
    w,d=event['size']
    # The upper threshold has an open edge above the old viewing plane.
    platform_y,platform_depth=(y-.52,d-1.04) if i==7 else (y,d)
    obj=block(f"{i:02} · {event['title']}",(x,platform_y,z-.14),(w,platform_depth,.28),
              metal if i in (6,7) else risk if i==5 else neutral,time if i in (6,7) else base)
    obj['Frame ID']=event['frame_id']
    obj['Film seconds']=event['time']
    obj['Script scene proposal']=event['script_scene']
    obj['Rationale']=event['reason']
    obj['Roles in the beat']=json.dumps(event['roles'])
    obj['Roles in the source frame']=json.dumps(event['recorded_roles'])
    label(f'{i:02}',x,y+(1.18 if i==7 else 1.53),.46,highlight)
    # Existing label helper places new text at grade.
    bpy.data.objects[f'{i:02}'].location.z=z+.048

# Distinct geometries follow the relation changes: gates, compression,
# withholding, radial partitions, the layered threshold, and paired endings.
for x,y in [(-12,-9),(-5.7,-9)]:
    for dy in (-1.15,1.15):
        block('Admission gate side',(x,y+dy,1.22),(.32,.32,2.44),screen_mat)
    block('Admission gate header',(x,y,2.44),(.32,2.64,.20),screen_mat)
for x in (-.09,4.09):
    block('Threshold opaque field',(x,-9.03,1.50),(1.48,.28,3.0),screen_mat,gaze)
block('Slit below',(2,-9.03,.45),(2.72,.28,.9),screen_mat,gaze)
block('Slit above',(2,-9.03,2.51),(2.72,.28,.98),screen_mat,gaze)
for x in (.94,3.06):
    block('Slit narrowed jamb',(x,-9.07,1.49),(1.03,.28,1.22),screen_mat,gaze)
block('First fragment',(2,-7.30,.98),(.36,.42,1.96),visible,gaze)
block('Withheld fragment',(3.56,-6.99,.89),(.44,.46,1.78),secret,gaze)
wall('Withholding screen',(7.0,-2.74),(8.98,-2.74),2.8,material=screen_mat,group=gaze)
block('Hidden element at reveal node',(8.4,-.9,1),(.54,.54,2),secret,gaze)
for name,a,b in [('Separation screen A',(9.1,4.0),(9.1,6.3)),
                 ('Separation screen B',(11.2,4.9),(12.25,6.12)),
                 ('Separation screen C',(11.75,3.36),(13.19,4.05))]:
    wall(name,a,b,2.45,material=screen_mat,group=gaze)
for x in (2.35,7.15, .25,3.95):
    y=8.5 if x in (2.35,7.15) else -7.65
    block('Earlier layer support',(x,y,1.98),(.37,.37,3.96),joint,time)
block('Offset viewing balcony',(5.38,-4.50,4.07),(2.3,1.46,.26),metal,time)
deck('Access to offset viewpoint',(2,-4.22,4.20),(5.38,-4.22,4.20),1.22,metal,time)
for x,y in [(-6.0,2.10),(-2.2,.45)]:
    block('Opposing offer plane',(x,y,1.13),(.26,1.4,2.26),risk)
for x in (-11.6,-10.4):
    block('Final paired volumes',(x,5.68,.82),(.82,1.29,1.64),screen_mat)

for a,b,via in [
    (1,2,[]),(2,3,[]),(3,4,[(5.0,-7.3,0),(7.09,-5.2,0)]),
    (4,5,[(10.15,-.4,0),(11.02,2.15,0)]),
    (5,6,[(11.8,7.55,1.25),(9.35,9.1,3.05)]),
    (6,7,[(2,9.1,4.20),(2,2.75,4.20),(2,-4.88,4.20)]),
    (7,8,[(-.15,-5.65,3.65),(-2.10,-2.32,1.33)]),
    (8,9,[(-8,1.4,0),(-9.7,3.32,0)]),
]:
    path_between(a,b,[positions[a],*via,positions[b]],metal if a in (5,6,7) else joint,
                 time if a in (5,6,7) else base)

# Every role has a named curve. Solid stubs mark sampled event membership;
# dotted links make the inferred narrative transition visible.
for i,(key,role) in enumerate(role_info.items()):
    appearances=[n for n in events if key in n['roles']]
    if not appearances:
        continue
    code=role['color']
    mat=material(role['name'],tuple(int(code[j:j+2],16)/255 for j in (1,3,5)))
    name=role['name']+(' · group' if key=='I' else '')
    crv=bpy.data.curves.new(name,'CURVE')
    crv.dimensions='3D'
    crv.bevel_depth=.045
    crv.bevel_resolution=2
    crv.materials.append(mat)
    obj=bpy.data.objects.new(name,crv)
    relationships.objects.link(obj)

    def spline(points):
        s=crv.splines.new('POLY')
        s.points.add(len(points)-1)
        for p,v in zip(s.points,points):
            p.co=(*v,1)

    anchors=[]
    for beat in appearances:
        x,y,z=beat['position']
        lane=(beat['roles'].index(key)-(len(beat['roles'])-1)/2)*.30
        at=Vector((x+lane,y-1.48,z+.15))
        spline([at-Vector((0,.18,0)),at+Vector((0,.18,0))])
        anchors.append(at)
    for a,b in zip(anchors,anchors[1:]):
        delta=b-a
        for j in range(1,max(2,ceil(delta.length/.80))):
            u=j/max(2,ceil(delta.length/.80))
            v=min(1.,u+.38/delta.length)
            mid=lambda t:a+delta*t+Vector((0,0,(1.05+i*.13)*4*t*(1-t)))
            spline([mid(u),mid(v)])
    obj['Event numbers']=[e['number'] for e in appearances]
    obj['Interpretation']='Event membership across a selected scene range. Dotted connectors represent narrative relations.'

def make_camera(name,location,target,ortho=None,lens=39):
    data=bpy.data.cameras.new(name)
    data.lens=lens
    if ortho:
        data.type='ORTHO'
        data.ortho_scale=ortho
    obj=bpy.data.objects.new(name,data)
    cameras.objects.link(obj)
    v=Vector(location)
    obj.matrix_world=Matrix.LocRotScale(v,(Vector(target)-v).to_track_quat('-Z','Y'),None)
    return obj

overview=make_camera('Event architecture',(33,-43,38),(0,0,1.4),44)
plan=make_camera('Event positions',(0,0,50),(0,0,0),36)
plan.matrix_world=Matrix.Translation(Vector((0,0,50)))
first=make_camera('03 · First threshold',(2,-13.8,1.53),(2,-7.30,1.48))
later=make_camera('07 · Threshold revisited',(5.4,-4.7,6.00),(2.7,-7.3,1.05),lens=28)
for name,position,power in [('Soft light',(-9,-11,18),5800),('Edge light',(9,13,14),3550)]:
    data=bpy.data.lights.new(name,'AREA')
    data.energy=power
    data.size=14
    obj=bpy.data.objects.new(name,data)
    cameras.objects.link(obj)
    obj.location=position
    obj.rotation_euler=(-obj.location).to_track_quat('-Z','Y').to_euler()

scene.camera=overview
scene['Story sequence']=[6,7,1,2,3,4,5,8,9]
scene['Flashback interval']=flash
scene['Method']='Scenes are selected for relational or informational change. Event roles are contextual, with frame records stored separately.'
views=[(scene,overview,'01_Event_Architecture.png',(1200,920))]
for title,cam,file,size in [
    ('02 · Event plan',plan,'02_Event_Plan.png',(1080,920)),
    ('03 · First threshold',first,'03_First_Threshold.png',(900,560)),
    ('04 · Threshold revisited',later,'04_Threshold_Revisited.png',(900,560)),
]:
    view=scene.copy()
    view.name=title
    view.use_fake_user=True
    view.camera=cam
    views.append((view,cam,file,size))
(OUT/'Event_Architecture_Evidence.json').write_text(json.dumps(dict(events=events,flashback=flash,roles=role_info),indent=2))
for view,cam,file,size in views:
    bpy.context.window.scene=view
    view.render.resolution_x,view.render.resolution_y=size
    view.render.filepath=str(OUT/file)
    bpy.context.view_layer.update()
    bpy.ops.render.render(scene=view.name,write_still=True)
bpy.context.window.scene=scene
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type=='VIEW_3D':
            area.spaces.active.region_3d.view_perspective='CAMERA'
            area.spaces.active.shading.color_type='MATERIAL'
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'Event_Driven_Narrative_Space.blend'))
