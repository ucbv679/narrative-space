"""Architectural interpretation of convergence, concealment and flashback."""
from pathlib import Path
import bpy
import json
import sqlite3
from math import sin, cos, pi, ceil
from mathutils import Vector, Matrix

OUT=Path(__file__).resolve().parent
bpy.ops.wm.read_factory_settings(use_empty=True)
scene=bpy.context.scene
scene.name='01 · Full film axonometric'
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


# Model coordinate follows screening order. The separate return is story order.
APP=OUT.parent
DB=APP/'data/frame_index.sqlite3'
role_reference=json.loads((APP/'blender_story_v1/story_data.json').read_text())['roles']
role_info={r['id']:(r['name'],r['color']) for r in role_reference}
with sqlite3.connect(f'file:{DB}?mode=ro',uri=True) as db:
    frames={t:dict(id=i,time=t,image=path,roles={}) for i,t,path in db.execute(
        'SELECT id,time_seconds,image_path FROM frames WHERE dataset_id=1 ORDER BY time_seconds')}
    for t,role,source in db.execute(
        'SELECT f.time_seconds,r.role,r.source FROM frame_roles r JOIN frames f ON f.id=r.frame_id WHERE f.dataset_id=1 ORDER BY f.time_seconds'):
        if role in role_info:
            frames[t]['roles'][role]=source
    flash=tuple(db.execute('SELECT start_seconds,end_seconds FROM narrative_flashbacks WHERE dataset_id=1').fetchone())
# Reuse visual checks made for the four-frame pilot while retaining provenance.
pilot_manifest=json.loads((APP/'blender_character_paths/event_evidence.json').read_text())
for event in pilot_manifest['events']:
    frame=frames[event['time']]
    assert frame['id']==event['frame_id']
    for role in event['roles']:
        frame['roles'].setdefault(role,'pilot_visual_review')
assert len(frames)>1 and flash[0]<flash[1]<=max(frames)
END=max(frames)
BOUNDS=(min(frames),1800.,3600.,5400.,*flash,END)
SPAN=28.
PITCH=7.2
TURN_TIME=105.

def axis(t):
    index=next((i for i in range(len(BOUNDS)-1) if t<BOUNDS[i+1]),len(BOUNDS)-2)
    start,stop=BOUNDS[index:index+2]
    sign=1 if index%2==0 else -1
    y=(index-2.5)*PITCH
    z=.46 + index*.32
    corner=stop-TURN_TIME if index<len(BOUNDS)-2 else stop
    if t<=corner:
        p=max(0,min(1,(t-start)/(corner-start)))
        return Vector((sign*(-SPAN/2+SPAN*p), y, z)),Vector((0,sign,0))
    u=(t-corner)/(stop-corner)
    theta=pi*u
    center=Vector((sign*(SPAN/2+PITCH/2*sin(theta)), y+(PITCH/2)*(1-cos(theta)), z+u*.32))
    return center,Vector((-sin(theta),sign*cos(theta),0))

def points(name,values,mat,group,radius):
    crv=bpy.data.curves.new(name,'CURVE')
    crv.dimensions='3D'
    crv.bevel_depth=radius
    crv.bevel_resolution=2
    crv.materials.append(mat)
    obj=bpy.data.objects.new(name,crv)
    group.objects.link(obj)
    polyline(obj,values)
    return obj

def polyline(obj,values):
    spline=obj.data.splines.new('POLY')
    spline.points.add(len(values)-1)
    for p,v in zip(spline.points,values):
        p.co=(*v,1)

def deck(name,a,b,finish):
    steps=ceil((b-a)/12)
    vertices=[]
    for i in range(steps+1):
        c,n=axis(a+(b-a)*i/steps)
        left,right=c-2.55*n,c+2.55*n
        vertices.extend([left,right,right-Vector((0,0,.25)),left-Vector((0,0,.25))])
    faces=[(3,2,1,0)]
    for i in range(steps):
        j=i*4
        for k in range(4):
            h=(k+1)%4
            faces.append((j+k,j+h,j+4+h,j+4+k))
    faces.append(tuple(range(steps*4,steps*4+4)))
    mesh=bpy.data.meshes.new(name)
    mesh.from_pydata(vertices,[],[tuple(reversed(face)) for face in faces])
    mesh.update()
    obj=bpy.data.objects.new(name,mesh)
    base.objects.link(obj)
    mesh.materials.append(finish)

def rgb(code):
    def lin(v):return v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4
    return tuple(lin(int(code[i:i+2],16)/255) for i in (1,3,5))

def fmt(t):
    t=int(t)
    return f'{t//3600:02}:{t//60%60:02}:{t%60:02}'

normal_deck=material('Film sequence · grey stone',(.18,.24,.25))
earlier_deck=material('Flashback · warm stone',(.43,.28,.13))
node_mat=material('Evidence nodes · pale stone',(.84,.80,.64))
unseen_mat=material('Visibility screens',(.61,.66,.63))
block('Basement plane',(0,0,-.46),(40,46,.75),ground)
for idx,(a,b) in enumerate(zip(BOUNDS,BOUNDS[1:])):
    deck(f'{fmt(a)} – {fmt(b)}',a,b,earlier_deck if (a,b)==flash else normal_deck)

# Four reference nodes from the pilot plus time-spaced comparisons across the film.
pilot=[3302.,3340.,3500.,3630.]
searches=[(300,450),(980,1200),(2250,2540),(4560,4950),(5860,6260),
          (6920,7160),(7680,8070),(8290,8370),(8740,9080),(9300,9670)]
def choose(lo,hi):
    return max((f for t,f in frames.items() if lo<=t<=hi),
               key=lambda f:(len(set(f['roles'])-{'I'}),sum(s.startswith('user_') for s in f['roles'].values()),-abs(f['time']-(lo+hi)/2)))['time']
event_times=sorted(set(pilot+[choose(*bounds) for bounds in searches]))
events=[]
for t in event_times:
    c,n=axis(t)
    f=frames[t]
    number=len(events)+1
    marker=block(f'{number:02} | {fmt(t)} | '+', '.join(role_info[k][0] for k in f['roles']),
                 c+Vector((0,0,.055)),(.14,5.05,.11),node_mat,relationships)
    marker.rotation_euler.z=__import__('math').atan2(-n.x,n.y)
    marker['Timestamp seconds']=t
    marker['Frame ID']=f['id']
    marker['Role sources']=json.dumps(f['roles'])
    events.append(dict(number=number,**f,center=list(c)))

for a in BOUNDS[:-1]:
    c,n=axis(a)
    at=c+n*2.78
    body=bpy.data.curves.new('Film time label','FONT')
    body.body=fmt(a)
    body.size=.43
    body.materials.append(node_mat)
    obj=bpy.data.objects.new(fmt(a),body)
    obj.location=(*at[:2],-.065)
    text.objects.link(obj)

# Dashes are slot-derived lengths in seconds, so density is consistent
# across the thousands of two-second observations.
role_counts={}
ordered=list(role_info)
for i,key in enumerate(ordered):
    timestamps=[t for t,f in frames.items() if key in f['roles']]
    if not timestamps:
        continue
    name,hexcode=role_info[key]
    mat=material(name,rgb(hexcode))
    shader=mat.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Emission Color'].default_value=(*rgb(hexcode),1)
    shader.inputs['Emission Strength'].default_value=.23
    offset=(i-(len(ordered)-1)/2)*.42

    membership=[t for t in event_times if key in frames[t]['roles']]
    def track(t):
        c,n=axis(t)
        distance=min((abs(t-e) for e in membership),default=50.)
        contraction=.56+.44*min(1.,distance/42.)
        return c+n*offset*contraction+Vector((0,0,.21+(.05 if key=='I' else 0)))

    def interval(a,b):
        steps=max(1,ceil((b-a)/8))
        return [track(a+(b-a)*j/steps) for j in range(steps+1)]

    crv=bpy.data.curves.new(name,'CURVE')
    crv.dimensions='3D'
    crv.bevel_depth=.036 if key=='I' else .075
    crv.bevel_resolution=2
    crv.materials.append(mat)
    obj=bpy.data.objects.new(name,crv)
    relationships.objects.link(obj)
    # Solid stretches are supported by neighboring observations at 2-second sampling.
    spans=[]
    start=last=timestamps[0]
    for t in timestamps[1:]:
        if t-last>2.01:
            spans.append((start,last))
            start=t
        last=t
    spans.append((start,last))
    for idx,(a,b) in enumerate(spans):
        polyline(obj,interval(max(0,a-.75),min(END,b+.75)))
        if idx+1==len(spans):
            continue
        end=spans[idx+1][0]
        d=b+6.
        while d+6.<end:
            polyline(obj,interval(d,min(d+11.,end-2.)))
            d+=26.
    obj['Observed frame count']=len(timestamps)
    obj['First and last film seconds']=[timestamps[0],timestamps[-1]]
    obj['Stroke']='Solid: successive sampled identity records. Dashes: no supported intermediate identity. Spatial coordinates are schematic.'
    obj['Source counts']=json.dumps({s:sum(frames[t]['roles'][key]==s for t in timestamps) for s in sorted({frames[t]['roles'][key] for t in timestamps})})
    if key=='I':
        obj['Group']='Supporting cast is a shared label, not one character.'
    role_counts[key]=dict(name=name,color=hexcode,observations=len(timestamps),first=timestamps[0],last=timestamps[-1],group=key=='I')

# Keep the flashback in screening position, then connect it above the film
# sequence to the beginning of the main story.
before,_=axis(BOUNDS[0])
past,_=axis(flash[0])
after,_=axis(flash[1])
block('Flashback entry',(past.x,past.y,past.z+.79),(.35,5.,1.57),earlier_deck,time)
block('Return lands at start',(before.x,before.y,before.z+.47),(.32,5.,.9),earlier_deck,time)
return_points=[past+Vector((0,0,.18)),Vector((-16.8,past.y,3.0)),
               Vector((-19.0,past.y,4.6)),Vector((-19.0,before.y,4.6)),
               Vector((-16.8,before.y,2.9)),before+Vector((0,0,.19))]
points('Story-time return · earlier events precede main story',return_points,amber,time,.19)
for y in (past.y,before.y,0):
    block('Return support',(-19,y,2.14),(.28,.28,4.27),paving,time)
# Three offset screens establish what can be seen from the lower route.
for name,t,side in [('Partial view',2310,1),('A delayed view',6080,-1),('Second reading',7930,1)]:
    c,n=axis(t)
    at=c+n*2.30+Vector((0,0,1.17))
    obj=block(name,at,(2.7,.16,2.36),unseen_mat,gaze)
    obj.rotation_euler.z=__import__('math').atan2(-n.x,n.y)

def camera(name,loc,target,ortho):
    data=bpy.data.cameras.new(name)
    data.type='ORTHO'
    data.ortho_scale=ortho
    obj=bpy.data.objects.new(name,data)
    cameras.objects.link(obj)
    location=Vector(loc)
    obj.matrix_world=Matrix.LocRotScale(location,(Vector(target)-location).to_track_quat('-Z','Y'),None)
    return obj

overview=camera('Axonometric',(44,-59,63),(0,0,0),65)
plan=camera('Film order plan',(0,0,55),(0,0,0),49)
plan.matrix_world=Matrix.Translation(Vector((0,0,55)))
close=camera('Flashback and return',(-37,35,30),(-8,10,1.7),34)
for name,location,power in [('Broad key',(-12,-14,28),9700),('Soft fill',(14,11,25),4000)]:
    data=bpy.data.lights.new(name,'AREA')
    data.energy=power
    data.shape='DISK'
    data.size=18
    obj=bpy.data.objects.new(name,data)
    cameras.objects.link(obj)
    obj.location=location
    obj.rotation_euler=(-obj.location).to_track_quat('-Z','Y').to_euler()

scene['Evidence']='Frame Index dataset 1, two-second sample. Identity records include automatic proposals and user assignments.'
scene['Flashback']='The orange return carries 02:00:00–02:20:00 back to the beginning of the main story.'
scene['Scale']='Abstract geometry; spatial distances and paths represent film structure.'
scene.camera=overview
views=[(scene,overview,'01_Full_Film_Overview.png',(1300,1080))]
for title,cam,filename,res in [
    ('02 · Film chronology',plan,'02_Film_Chronology.png',(1120,1120)),
    ('03 · Flashback return',close,'03_Flashback_Return.png',(1100,820)),
]:
    other=scene.copy()
    other.name=title
    other.use_fake_user=True
    other.camera=cam
    views.append((other,cam,filename,res))
manifest=dict(frame_count=len(frames),recorded_frames=sum(bool(f['roles']) for f in frames.values()),
              start=min(frames),end=END,flashback=flash,roles=role_counts,events=events,bounds=BOUNDS)
(OUT/'Full_Film_Evidence.json').write_text(json.dumps(manifest,indent=2))
for view,cam,file,res in views:
    view.render.resolution_x,view.render.resolution_y=res
    view.render.filepath=str(OUT/file)
    bpy.context.window.scene=view
    bpy.context.view_layer.update()
    bpy.ops.render.render(scene=view.name,write_still=True)
bpy.context.window.scene=scene
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type=='VIEW_3D':
            area.spaces.active.region_3d.view_perspective='CAMERA'
            area.spaces.active.shading.color_type='MATERIAL'
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'Full_Film_Narrative_Space.blend'))
