"""Snow-ground variant using exactly the same geometry as the web view."""
import bpy,json,math
from pathlib import Path
ROOT=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill/outputs/YOLO_Frame_Search/blender_story_v1')
geometry=json.loads((ROOT/'snow_ground_geometry.json').read_text())
source=bpy.data.scenes.get('The Hateful Eight - Film Lighting v2') or bpy.context.scene
scene=source.copy();scene.name='The Hateful Eight - Snow Ground v3';objects={}
for original in list(scene.collection.objects):
    obj=original.copy()
    if original.data:obj.data=original.data.copy()
    scene.collection.objects.unlink(original);scene.collection.objects.link(obj);objects[original]=obj
for original,obj in objects.items():
    if original.parent in objects:obj.parent=objects[original.parent]
scene.camera=objects.get(source.camera,source.camera);scene.world=source.world.copy();bpy.context.window.scene=scene
role_materials={o.get('role_id'):o.data.materials[0] for o in scene.objects if o.get('role_id') and o.type=='CURVE'}
for obj in list(scene.objects):
    if obj.get('role_id') or obj.name.startswith('Moving marker -') or any(obj.name.startswith(p+'snow') for p in ['Location base - ','Envelope - ','Pillar - ','Time tick - ','Label - ','Count - ']):
        bpy.data.objects.remove(obj,do_unlink=True)
plinth=next(o for o in scene.objects if o.name.startswith('Exhibition plinth'))
plinth.name='Snow ground - full base';plinth.location.z=-.2;plinth.dimensions=(21,18,.5)
m=bpy.data.materials.new('Snow - blue-grey powder');m.use_nodes=True;n=m.node_tree.nodes;links=m.node_tree.links
bsdf=next(q for q in n if q.type=='BSDF_PRINCIPLED');bsdf.inputs['Base Color'].default_value=(.68,.78,.85,1);bsdf.inputs['Roughness'].default_value=.88
if 'Subsurface Weight' in bsdf.inputs:bsdf.inputs['Subsurface Weight'].default_value=.035
tex=n.new('ShaderNodeTexNoise');tex.inputs['Scale'].default_value=100;tex.inputs['Detail'].default_value=2
bump=n.new('ShaderNodeBump');bump.inputs['Strength'].default_value=.13;bump.inputs['Distance'].default_value=.045
links.new(tex.outputs['Fac'],bump.inputs['Height']);links.new(bump.outputs['Normal'],bsdf.inputs['Normal']);plinth.data.materials.clear();plinth.data.materials.append(m)

def animate_linear(datablock):
    if datablock.animation_data and datablock.animation_data.action:
        for fc in datablock.animation_data.action.fcurves:
            for k in fc.keyframe_points:k.interpolation='LINEAR'

def curve(name,points,material):
    c=bpy.data.curves.new(name,'CURVE');c.dimensions='3D';c.bevel_depth=.044;c.bevel_resolution=3
    spline=c.splines.new('POLY');spline.points.add(len(points)-1)
    for p,v in zip(spline.points,points):p.co=(v['x'],v['y'],v['z'],1)
    obj=bpy.data.objects.new(name,c);scene.collection.objects.link(obj);c.materials.append(material);return obj

start,end=geometry['start'],geometry['end'];duration=max(1,end-start)
def frame(t):return max(1,min(1200,1+round(1199*(t-start)/duration)))
for role in geometry['lines']:
    points=role['points'];material=role_materials[role['id']]
    obj=curve('Character - '+role['name'],points,material)
    obj['role_id']=role['id'];obj['origin_layout_only']=True
    obj['first_film_appearance_seconds']=next(o['filmTime'] for o in geometry['origins'] if o['id']==role['id'])
    obj['source_visits']=json.dumps(json.loads((ROOT/'story_data.json').read_text())['location_timelines'][role['id']])
    obj['single_continuous_character_line']=True
    if 'SEGMENTS' in [i.identifier for i in obj.data.bl_rna.properties['bevel_factor_mapping_end'].enum_items]:obj.data.bevel_factor_mapping_end='SEGMENTS'
    keys={1:0,1200:1}
    for i,p in enumerate(points):keys[frame(p['t'])]=i/(len(points)-1)
    for f,v in sorted(keys.items()):obj.data.bevel_factor_end=v;obj.data.keyframe_insert(data_path='bevel_factor_end',frame=f)
    animate_linear(obj.data)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=12,ring_count=8,radius=.085)
    dot=bpy.context.object;dot.name='Moving marker - '+role['name'];dot.data.materials.append(material)
    keys={frame(p['t']):(p['x'],p['y'],p['z']) for p in points}
    for f,v in sorted(keys.items()):dot.location=v;dot.keyframe_insert(data_path='location',frame=f)
    animate_linear(dot)
    for f,hidden in [(1,True),(max(1,min(keys)-1),True),(max(2,min(keys)),False),(min(1200,max(keys)+1),True)]:dot.hide_render=hidden;dot.keyframe_insert(data_path='hide_render',frame=f)
ink=bpy.data.materials.new('Origin ink on snow');ink.use_nodes=True
bs=next(n for n in ink.node_tree.nodes if n.type=='BSDF_PRINCIPLED');bs.inputs['Base Color'].default_value=(.008,.018,.028,1)
for origin in geometry['origins']:
    m=role_materials[origin['id']]
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16,ring_count=8,radius=.08,location=(origin['x'],origin['y'],origin['z']))
    o=bpy.context.object;o.name='Film origin - '+origin['name'];o.data.materials.append(m);o['rank']=origin['rank'];o['film_seconds']=origin['filmTime'];o['layout_anchor_not_observation']=True;o['first_location']=origin['place']
    minute,second=divmod(int(origin['filmTime']),60)
    for suffix,body,offset,size in [('name',f"{origin['rank']:02} {origin['id']}",-.3,.3),('time',f'{minute:02}:{second:02}',-.57,.18)]:
        c=bpy.data.curves.new('Origin label '+suffix,'FONT');c.body=body;c.size=size
        o=bpy.data.objects.new('Origin label - '+origin['name']+' '+suffix,c);scene.collection.objects.link(o);o.location=(origin['x']-.35,origin['y']+offset,origin['z']+.015);c.materials.append(ink if origin['place']=='snow' else m)
for obj in scene.objects:
    if obj.type!='FONT':continue
    if obj.name.startswith('Subtitle'):obj.data.body='SNOW GROUND / THREE INTERIOR PLACES'
    if obj.name.startswith('Footnote'):obj.data.body='SNOW = GROUND / INDOOR HEIGHT = STORY TIME'
    if obj.name.startswith('Evidence note'):obj.data.body='Origins follow first indexed film appearances; same-frame appearances are tied. Origin anchors are display layout only.'
scene['snow_ground']='No snow enclosure. Only characters whose first film appearance is snow have origins on the shared snow base. Indoor origins stay in their first location. Snow observations lie on the ground.'
scene['origin_order']=json.dumps([{k:o[k] for k in ['id','name','filmTime','rank','place']} for o in geometry['origins']])
scene['origin_note']='Original film first indexed appearances, regardless of flashback traversal. Ties share source time; role id breaks layout ties. Origins are layout anchors, not inferred scenes.'
scene.frame_set(1200);scene.render.filepath=str(ROOT/'Snow_Ground_v3_Preview.png')
bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'The_Hateful_Eight_Snow_Ground_v3.blend'))
print('Saved snow-ground scene; character curves',len([o for o in scene.objects if o.get('role_id')]),'origins',len(geometry['origins']))
