"""Export the architectural board and its offline interactive mesh from Blender."""
import array
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sound_facade_geometry

app = Path(__file__).resolve().parents[1]
out = app / 'static' / 'narrative-space'
study = app / 'blender_event_architecture_expanded'
evidence = json.loads((study / 'Expanded_Event_Evidence.json').read_text())
scene = bpy.data.scenes['01 · Event-driven architecture']
bpy.context.window.scene = scene
primary = bpy.data.collections.new('Primary facades')
scene.collection.children.link(primary)

def surface(name, grey, grain=False):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (grey,grey,grey,1)
    mat.use_nodes = True
    tree = mat.node_tree
    shader = tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = mat.diffuse_color
    shader.inputs['Roughness'].default_value = .82
    if grain:
        noise = tree.nodes.new('ShaderNodeTexNoise')
        noise.inputs['Scale'].default_value = 145
        bump = tree.nodes.new('ShaderNodeBump')
        bump.inputs['Distance'].default_value = .017
        bump.inputs['Strength'].default_value = .2
        tree.links.new(noise.outputs['Fac'],bump.inputs['Height'])
        tree.links.new(bump.outputs['Normal'],shader.inputs['Normal'])
    return mat

plaster = surface('White architectural plaster',.79,True)
# Coordinates are relative to each primary event. Gaps remain between the
# screens to establish entrances and retain the existing reveal sightlines.
walls = {
    1:[((-1.85,-1.56),(-.48,-1.56),2.3),((.55,1.51),(1.97,1.51),2.15)],
    2:[((-1.45,1.51),(-.51,1.32),2.15),((.50,-1.32),(1.63,-1.51),2.0)],
    3:[((-2.55,-.85),(-2.55,1.76),2.9),((2.55,-.85),(2.55,1.46),2.55),
       ((-2.55,1.76),(-1.05,1.76),2.75)],
    4:[((-1.88,-1.6),(-1.88,.85),2.28),((-.72,1.65),(1.1,1.65),1.88)],
    5:[((-2.73,-1.53),(-2.73,.72),2.45),((-1.78,2.2),(.15,2.2),2.38),
       ((1.56,2.06),(2.47,1.25),2.25)],
    6:[((-3.04,1.69),(-.48,1.69),2.36),((.42,1.69),(2.73,1.69),2.36),
       ((2.73,1.69),(2.73,.44),2.16)],
    7:[((-2.43,-2.0),(-2.43,.25),1.88),((2.49,-2.0),(2.49,.23),1.72)],
    8:[((-2.51,.77),(-2.51,1.88),2.33),((-2.51,1.88),(-.35,1.88),2.33),
       ((.60,-1.88),(2.38,-1.88),2.0)],
    9:[((-1.87,-.57),(-1.87,1.42),2.02),((-1.87,1.42),(1.80,1.42),2.02)],
}
for event in evidence['events']:
    x,y,z = event['position']
    for i,(a,b,height) in enumerate(walls[event['number']],1):
        dx,dy = b[0]-a[0],b[1]-a[1]
        bpy.ops.mesh.primitive_cube_add(size=1,location=(x+(a[0]+b[0])/2,y+(a[1]+b[1])/2,z+height/2))
        obj = bpy.context.object
        obj.name = f"Main {event['number']:02} · Screen {i}"
        obj.scale = (math.hypot(dx,dy),.14,height)
        bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
        obj.rotation_euler.z = math.atan2(dy,dx)
        for owner in list(obj.users_collection):
            owner.objects.unlink(obj)
        primary.objects.link(obj)
        obj.data.materials.append(plaster)
        edge = obj.modifiers.new('Plaster edge','BEVEL')
        edge.width = .015
        edge.segments = 2

sound, sound_clips, sound_info = sound_facade_geometry.build(scene, surface)
paths = set(bpy.data.collections['Relationships · Paths by named role'].all_objects)
details = set(bpy.data.collections['Secondary events · Show or hide'].all_objects)
sound_objects = set(sound.all_objects)
role_data = {
    role['name'] + (' · group' if key == 'I' else ''): role
    for key, role in evidence['roles'].items()
}
levels = {}
for obj in scene.objects:
    if obj.type not in {'MESH','CURVE','FONT'}:
        continue
    is_path = obj in paths or obj.get('Character path') in role_data
    grey = .64 if is_path else .83
    name = obj.name.lower()
    if obj.name == 'Ground datum':
        grey = .28
    elif 'fragment' in name or 'hidden element' in name:
        grey = .92
    elif 'support' in name or 'span' in name or 'access' in name or 'branch' in name:
        grey = .49
    elif obj.type == 'FONT':
        grey = .10
    elif 'floor' in name or '→' in name or obj.get('Frame ID'):
        grey = .69
    if obj in sound_objects:
        layer = 'sound_roof' if obj.get('Sound roof') else 'sound_facade'
        levels[obj.name] = (layer,obj.data.materials[0].diffuse_color[0])
        continue
    levels[obj.name] = ('paths' if is_path else 'details' if obj in details else 'main',grey)
    # Object-linked slots prevent changes to shared material data.
    mat_name = f'Exhibition grey {grey:.2f}'
    mat = bpy.data.materials.get(mat_name) or surface(mat_name,grey,obj.type=='MESH')
    if not obj.material_slots:
        obj.data.materials.append(mat)
    for slot in obj.material_slots:
        slot.link = 'OBJECT'
        slot.material = mat

bpy.context.view_layer.update()
vertices,faces,owners = [],[],[]
for obj in scene.objects:
    if obj.type=='MESH':
        offset=len(vertices)
        vertices.extend(obj.matrix_world@v.co for v in obj.data.vertices)
        faces.extend(tuple(offset+i for i in poly.vertices) for poly in obj.data.polygons)
        owners.extend([obj.name]*len(obj.data.polygons))
bvh=BVHTree.FromPolygons(vertices,faces)
def first(a,b):
    direction=b-a
    _,_,i,_=bvh.ray_cast(a,direction.normalized(),direction.length+.01)
    return owners[i] if i is not None else None
for eye, point, expected in [
    ((2,-13.8,1.53),(2,-7.3,1.50),'First fragment'),
    ((2,-13.8,1.53),(3.56,-6.99,1.5),'Slit narrowed jamb.001'),
    ((5.4,-4.7,6),(3.56,-6.99,1.5),'Withheld fragment'),
]:
    assert first(Vector(eye),Vector(point)) == expected, expected
daisy = next(node for node in evidence['secondary'] if node['code']=='S09')
center=Vector(daisy['position'])
axis=(center-Vector((9.55,-.91,0))).normalized()
side=Vector((-axis.y,axis.x,0))
target=center+(.72*axis+.20*side)*.89+Vector((0,0,1.02))
for name,expected in [('09 · Daisy / hidden','S09 · Front screen'),('10 · Daisy / visible','S09 · Visible fragment')]:
    eye=bpy.data.scenes[name].camera.location
    assert first(eye,target)==expected,(name,first(eye,target))

dep = bpy.context.evaluated_depsgraph_get()
counts = {}
path_ranges = {}
with (out/'mesh.bin').open('wb') as stream:
    for layer in ('main','details','paths','sound_facade','sound_roof'):
        packed = array.array('f')
        for obj in scene.objects:
            if obj.name not in levels or levels[obj.name][0]!=layer:
                continue
            start = len(packed) // 7
            evaluated = obj.evaluated_get(dep)
            mesh = evaluated.to_mesh()
            transform = obj.matrix_world
            normal_matrix = transform.to_3x3().inverted_safe().transposed()
            mesh.calc_loop_triangles()
            grey = levels[obj.name][1]
            for tri in mesh.loop_triangles:
                for vertex_index in tri.vertices:
                    v=mesh.vertices[vertex_index]
                    n=tri.normal if not tri.use_smooth else v.normal
                    packed.extend((* (transform@v.co),*(normal_matrix@n).normalized(),grey))
            evaluated.to_mesh_clear()
            if layer == 'paths':
                role_name = obj.name if obj in paths else obj['Character path']
                path_ranges.setdefault(role_name, []).append([start, len(packed) // 7 - start])
        if sys.byteorder!='little':
            packed.byteswap()
        packed.tofile(stream)
        counts[layer]=len(packed)//7

def data_node(event,index,major):
    name = event.get('code',f'{index:02}')
    return dict(id=name,title=event['title'],reason=event['reason'] if major else event['rationale'],
                kind='Turning point' if major else event['kind'], time=event['time'],frame=event['frame_id'],
                xyz=event['position'],early=evidence['flashback'][0]<=event['time']<evidence['flashback'][1])
nodes = [data_node(e,i,True) for i,e in enumerate(evidence['events'],1)]
nodes += [data_node(e,i,False) for i,e in enumerate(evidence['secondary'],1)]
path_roles = [
    dict(name=role['name'], color=role['color'], ranges=path_ranges[name])
    for name, role in role_data.items() if name in path_ranges
]
assert sum(count for role in path_roles for _, count in role['ranges']) == counts['paths']
(out/'study.json').write_text(json.dumps(
    dict(nodes=sorted(nodes,key=lambda n:n['time']), counts=counts, path_roles=path_roles,
         sound_facade=sound_clips, sound_info=sound_info)
))

def render_boards():
    # The presentation plates show architectural geometry; path curves remain
    # in the interactive export, which is written before this render pass.
    for obj in scene.objects:
        if obj.type == 'CURVE' or levels.get(obj.name, (None,))[0] == 'paths':
            obj.hide_render = True
    # A hard key, faint fill and a transparent stage give the web board the
    # high-contrast relief and drafting background of a monochrome model photograph.
    for obj in bpy.data.collections['Study cameras and lights'].objects:
        if obj.type=='LIGHT':
            obj.hide_render=True
    world=scene.world
    world.node_tree.nodes['Background'].inputs[0].default_value=(.24,.24,.24,1)
    world.node_tree.nodes['Background'].inputs[1].default_value=.28
    sun_data=bpy.data.lights.new('Raking white light','SUN')
    sun_data.energy=2.7
    sun_data.angle=math.radians(4)
    sun=bpy.data.objects.new('Raking white light',sun_data)
    scene.collection.objects.link(sun)
    sun.rotation_euler=Vector((.55,.45,-.72)).to_track_quat('-Z','Y').to_euler()
    def view(name,eye,target,scale,w,h):
        camera_data=bpy.data.cameras.new(name)
        camera_data.type='ORTHO'
        camera_data.ortho_scale=scale
        cam=bpy.data.objects.new(name,camera_data)
        scene.collection.objects.link(cam)
        cam.location=eye
        cam.rotation_euler=(Vector(target)-Vector(eye)).to_track_quat('-Z','Y').to_euler()
        scene.camera=cam
        scene.render.resolution_x,scene.render.resolution_y=w,h
        scene.render.filepath=str(Path('/tmp')/f'narrative-board-{name}.png')
        bpy.ops.render.render(write_still=True)
    scene.render.film_transparent=True
    scene.render.resolution_percentage=100
    scene.cycles.samples=16
    if '--sound-only' in sys.argv:
        view('sound-facade',(28,-40,33),(0,0,3.18),47.0,1360,880)
        return
    sound.hide_render = True
    if '--plan-only' not in sys.argv:
        view('axon',(27,-38,31),(0,0,.9),46.5,1580,960)
        view('threshold',(9,-15,8.6),(2,-7.9,1.5),9.1,940,760)
    floor = bpy.data.objects['Ground datum']
    floor.material_slots[0].material = surface('Plan paper',.94)
    sun.rotation_euler = Vector((.16,.26,-.94)).to_track_quat('-Z','Y').to_euler()
    sun_data.angle = math.radians(7)
    scene.render.use_freestyle = True
    settings = scene.view_layers[0].freestyle_settings
    lines = settings.linesets[0] if settings.linesets else settings.linesets.new('Plan outlines')
    if lines.linestyle is None:
        lines.linestyle = bpy.data.linestyles.new('Plan ink')
    lines.linestyle.color = (.15,.15,.15)
    lines.linestyle.alpha = .8
    lines.linestyle.thickness = .7
    view('plan',(0,0,55),(0,0,0),38,1010,850)

if '--mesh-only' not in sys.argv:
    render_boards()
print(f'Exported {counts}, {len(nodes)} nodes and verified both reveal sequences.')
