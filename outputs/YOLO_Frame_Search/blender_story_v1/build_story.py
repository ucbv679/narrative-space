"""Rebuild from story_data.json in Blender's scripting workspace. No source data is edited."""
import bpy, json, math
from pathlib import Path
from mathutils import Vector
ROOT=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill/outputs/YOLO_Frame_Search/blender_story_v1')
data=json.loads((ROOT/'story_data.json').read_text())
scene=bpy.data.scenes.new('The Hateful Eight - Story Sculpture v1')
bpy.context.window.scene=scene
scene['source_data']=str(ROOT/'story_data.json')
scene['chronology']='Film 02:00:00-02:20:00 first, then 00:00:00-02:00:00, then 02:20:00 onward'
scene['interpretation']='Height = story progress; box positions are artistic. Sampled appearances do not establish continuous presence or physical travel.'
scene['proposals_included']=bool(data['include_proposals'])
scene.frame_start=1;scene.frame_end=1200;scene.render.fps=24
try:scene.render.engine='CYCLES'
except TypeError:pass
scene.cycles.samples=32
scene.cycles.use_denoising=True
scene.render.resolution_x=1600;scene.render.resolution_y=1200;scene.render.resolution_percentage=100
formats=[i.identifier for i in scene.render.image_settings.bl_rna.properties['file_format'].enum_items]
if 'PNG' in formats:scene.render.image_settings.file_format='PNG'
scene.world=bpy.data.worlds.new('Story - World');scene.world.use_nodes=True
bg=next(n for n in scene.world.node_tree.nodes if n.type=='BACKGROUND');bg.inputs[0].default_value=(.045,.055,.07,1);bg.inputs[1].default_value=.4

def mat(name,hexcode,metal=0,emission=0):
    rgb=tuple(int(hexcode.lstrip('#')[i:i+2],16)/255 for i in (0,2,4))
    m=bpy.data.materials.new('Story - '+name);m.diffuse_color=(*rgb,1);m.use_nodes=True
    n=next(n for n in m.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
    n.inputs['Base Color'].default_value=(*rgb,1);n.inputs['Metallic'].default_value=metal;n.inputs['Roughness'].default_value=.35
    if emission and 'Emission Color' in n.inputs:
        n.inputs['Emission Color'].default_value=(*rgb,1);n.inputs['Emission Strength'].default_value=emission
    return m
white=mat('Ivory','#eadfc8',0,.5);muted=mat('Muted','#9aabb8',0,.25);floor=mat('Charcoal','#101921',.2);edge=mat('Frame','#718184',.45)

def curve(name,points,material,radius=.025):
    c=bpy.data.curves.new(name,'CURVE');c.dimensions='3D';c.resolution_u=12;c.bevel_depth=radius;c.bevel_resolution=3
    s=c.splines.new('POLY');s.points.add(len(points)-1)
    for p,co in zip(s.points,points):p.co=(*co,1)
    o=bpy.data.objects.new(name,c);scene.collection.objects.link(o);o.data.materials.append(material);return o

def cube(name,pos,size,material,bevel=0):
    bpy.ops.mesh.primitive_cube_add(size=1,location=pos);o=bpy.context.object;o.name=name;o.dimensions=size;bpy.ops.object.transform_apply(location=False,rotation=False,scale=True);o.data.materials.append(material)
    if bevel:
        mod=o.modifiers.new('Soft edges','BEVEL');mod.width=bevel;mod.segments=3
        o.modifiers.new('Weighted normals','WEIGHTED_NORMAL')
    return o

def text(name,body,pos,size,material,rotation=None):
    c=bpy.data.curves.new(name,'FONT');c.body=body;c.size=size;c.extrude=.0008
    o=bpy.data.objects.new(name,c);scene.collection.objects.link(o);o.location=pos;o.data.materials.append(material)
    if rotation:o.rotation_euler=rotation
    return o

# Four spatial envelopes; no Unknown box is created.
layout={'lodge':(-5.1,1.1,5,4),'coach':(3.1,5,4,2.8),'snow':(4,-4.2,4.5,4),'stable':(-4.5,-5,3.3,2.8)}
places={p['location']:p for p in data['locations'] if p['location'] in layout}
height=11.5
cube('Exhibition plinth',(0,0,-.35),(21,18,.55),floor,.22)
for key,(x,y,w,h) in layout.items():
    p=places[key];m=mat(p['name'],p['color'],.2,.12)
    cube('Location base - '+key,(x,y,0),(w,h,.12),m,.09)
    corners=[(x-w/2,y-h/2),(x+w/2,y-h/2),(x+w/2,y+h/2),(x-w/2,y+h/2)]
    for z in [.12,height]:curve('Envelope - '+key,[(a,b,z) for a,b in corners+[corners[0]]],m,.025)
    for a,b in corners:curve('Pillar - '+key,[(a,b,.12),(a,b,height)],m,.018)
    for z in [height*.25,height*.5,height*.75]:
        # Discrete ticks rather than opaque walls keep every character visible.
        for a,b in corners:curve('Time tick - '+key,[(a-.09,b,z),(a+.09,b,z)],m,.013)
    label=text('Label - '+key,p['name'],(x-w/2,y-h/2-.6,.13),.28,white)
    text('Count - '+key,str(p['count'])+' sampled frames',(x-w/2,y-h/2-.97,.13),.19,muted)

# Camera: an oblique exhibition view, with a readable editorial overlay.
camera_data=bpy.data.cameras.new('Story camera');camera=bpy.data.objects.new('Story camera',camera_data);scene.collection.objects.link(camera)
camera.location=(24,-32,29);target=Vector((0,0,4.8));camera.rotation_euler=(target-camera.location).to_track_quat('-Z','Y').to_euler();camera_data.type='ORTHO';camera_data.ortho_scale=31;scene.camera=camera

def overlay(name,body,x,y,size,material):
    o=text(name,body,(0,0,0),size,material);o.parent=camera;o.location=(x,y,-35);return o

overlay('Title','THE HATEFUL EIGHT',-14.4,10.1,.57,white)
overlay('Subtitle','A STORY IN FOUR PLACES',-14.4,9.4,.3,muted)
overlay('Order caption','STORY ORDER / FLASHBACK FIRST',-14.4,8.8,.22,muted)
overlay('Footnote','HEIGHT = STORY TIME  /  POSITION = ARTISTIC LAYOUT',-14.4,-10.5,.21,muted)
overlay('Evidence note','Sampled appearances + identity proposals. Connections do not establish continuous presence.',-14.4,-10.95,.19,muted)

# Smooth a passage through each actual location episode. Segment keys preserve film references.
roles=[r for r in data['roles'] if r['count'] and r['id']!='U']
duration=data['timeline_end_seconds'] or 1

def catmull(points,sub=5):
    out=[]
    for i in range(len(points)-1):
        p0=Vector(points[max(0,i-1)][:3]);p1=Vector(points[i][:3]);p2=Vector(points[i+1][:3]);p3=Vector(points[min(len(points)-1,i+2)][:3])
        t1,t2=points[i][3],points[i+1][3]
        for j in range(sub):
            u=j/sub
            # Smooth spatially, keep z/time monotone by interpolating height separately.
            v=.5*((2*p1)+(-p0+p2)*u+(2*p0-5*p1+4*p2-p3)*u*u+(-p0+3*p1-3*p2+p3)*u*u*u)
            v.z=p1.z+(p2.z-p1.z)*u
            out.append((*v,t1+(t2-t1)*u))
    out.append(points[-1]);return out

for idx,r in enumerate(roles):
    episodes=data['location_timelines'][r['id']];kn=[e for e in episodes if e['location'] in layout]
    if not kn:continue
    points=[];visits=[]
    slot=(idx+1)/(len(roles)+1)
    for e in kn:
        x,y,w,h=layout[e['location']];start=e['timeline_start_seconds'];end=e['timeline_end_seconds']
        # Character-specific lanes let repeated visits share an envelope without sharing one path.
        lx=x-w*.32+slot*w*.64;ly=y-h*.29+slot*h*.58
        span=max(0,end-start)
        passage=[(lx-w*.11,ly-h*.1,start),(lx+w*.17,ly+h*.12,start+span*.5),(lx-w*.06,ly+h*.2,end)]
        for px,py,t in passage:points.append((px,py,.3+height*.94*t/duration,t))
        visits.append({'location':e['location'],'film_start':e['start_seconds'],'film_end':e['end_seconds'],'story_start':start,'story_end':end})
    sampled=catmull(points,6);material=mat(r['name'],r['color'],.2,.35)
    o=curve('Character - '+r['name'],[p[:3] for p in sampled],material,.044)
    o['role_id']=r['id'];o['source_visits']=json.dumps(visits);o['single_continuous_character_line']=True
    o['unknown_episodes_omitted']=sum(e['location']=='unknown' for e in episodes)
    o['connections']='Interpolated visual links, not confirmed travel or continuous presence'
    # SEGMENTS maps reveal to sampled-point count; each key uses the real story clock.
    if 'SEGMENTS' in [i.identifier for i in o.data.bl_rna.properties['bevel_factor_mapping_end'].enum_items]:o.data.bevel_factor_mapping_end='SEGMENTS'
    keys={1:0.,1200:1.}
    for i,p in enumerate(sampled):keys[max(1,min(1200,1+round(1199*p[3]/duration)))]=i/(len(sampled)-1)
    for frame,factor in sorted(keys.items()):o.data.bevel_factor_end=factor;o.data.keyframe_insert(data_path='bevel_factor_end',frame=frame)
    if o.data.animation_data and o.data.animation_data.action:
        for fc in o.data.animation_data.action.fcurves:
            for key in fc.keyframe_points:key.interpolation='LINEAR'
    # One moving marker per character, on the same sampled path.
    bpy.ops.mesh.primitive_uv_sphere_add(segments=12,ring_count=8,radius=.085,location=sampled[0][:3]);dot=bpy.context.object;dot.name='Moving marker - '+r['name'];dot.data.materials.append(material)
    marker_keys={max(1,min(1200,1+round(1199*p[3]/duration))):p[:3] for p in sampled}
    for frame,pos in sorted(marker_keys.items()):dot.location=pos;dot.keyframe_insert(data_path='location',frame=frame)
    if dot.animation_data and dot.animation_data.action:
        for fc in dot.animation_data.action.fcurves:
            for key in fc.keyframe_points:key.interpolation='LINEAR'
    first=1+round(1199*sampled[0][3]/duration);last=1+round(1199*sampled[-1][3]/duration)
    for f,hidden in [(1,True),(max(1,first-1),True),(max(2,first),False),(min(1200,last+1),True)]:
        dot.hide_render=hidden;dot.keyframe_insert(data_path='hide_render',frame=f)
    overlay('Legend - '+r['name'],r['name'],-14.25,7.6-idx*.45,.27,material)

for name,frame in [('Earlier flashback begins',1),('Main story begins (film 00:00)',1+round(1199*1200/duration)),('Main story resumes (film 02:20)',1+round(1199*8400/duration)),('End',1200)]:scene.timeline_markers.new(name,frame=frame)
for name,loc,power,size in [('Key',(0,-5,22),2300,12),('Fill',(-12,-2,10),1500,10),('Rim',(5,12,15),2600,9)]:
    ld=bpy.data.lights.new(name,'AREA');lo=bpy.data.objects.new(name,ld);scene.collection.objects.link(lo);lo.location=loc;lo.rotation_euler=(Vector((0,0,5))-lo.location).to_track_quat('-Z','Y').to_euler();ld.energy=power;ld.shape='DISK';ld.size=size
scene.frame_set(1200)
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type=='VIEW_3D':
            area.spaces.active.region_3d.view_perspective='CAMERA'
            area.spaces.active.overlay.show_overlays=False
scene.render.filepath=str(ROOT/'Story_Sculpture_Preview.png')
bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'The_Hateful_Eight_Story_Sculpture_v1.blend'))
print(json.dumps({'scene':scene.name,'objects':len(scene.objects),'characters':len(roles),'frames':scene.frame_end,'file':bpy.data.filepath}))
