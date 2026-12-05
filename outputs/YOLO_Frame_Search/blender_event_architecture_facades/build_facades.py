"""Develop secondary event markers into walkable architectural studies."""
import ast
import json
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

OUT = Path(__file__).resolve().parent
APP = OUT.parent
EXPANDED = APP / 'blender_event_architecture_expanded'
evidence = json.loads((EXPANDED / 'Expanded_Event_Evidence.json').read_text())
source = ast.parse((EXPANDED / 'build_expanded.py').read_text())
beats = next(ast.literal_eval(node.value) for node in source.body
             if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
             and node.targets[0].id == 'beats')
joins = {beat[0]: Vector(beat[-2]) for beat in beats}

old_layer = bpy.data.collections['Secondary events · Show or hide']
facades = bpy.data.collections.new('Facades · Show or hide')
old_layer.children.link(facades)

def subset(name):
    collection = bpy.data.collections.new('Facades · ' + name)
    facades.children.link(collection)
    return collection

def material(name, color, metallic=0):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = (*color, 1)
    shader.inputs['Roughness'].default_value = .72
    shader.inputs['Metallic'].default_value = metallic
    return mat

def solid(name, collection, mat, corners, height, bevel=.02):
    upper = [p + Vector((0,0,height)) for p in corners]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(corners+upper, [], [
        (3,2,1,0), (4,5,6,7), (0,1,5,4), (1,2,6,5), (2,3,7,6), (3,0,4,7),
    ])
    mesh.update()
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    if bevel:
        modifier = obj.modifiers.new('Softened panel edges','BEVEL')
        modifier.width = bevel
        modifier.segments = 2
    return obj

materials = {
    'Meeting': material('Glazed clay · sage', (.30,.54,.46)),
    'Separation': material('Dyed clay · rose', (.58,.31,.34)),
    'Pause': material('Matte plaster · slate', (.24,.39,.52)),
    'Reveal': material('Ochre plaster', (.60,.43,.23)),
}
porcelain = material('Pale mineral floors', (.56,.59,.56))
rest = material('Rest surface', (.47,.54,.57))
gold = material('Visible fragment · ochre', (.98,.53,.11), .2)
types = {kind: subset(kind) for kind in materials}
layouts = {
    'Meeting': [
        ('Converging wall left',(-.86,-.86),(.32,-.36),1.42),
        ('Converging wall right',(.32,.36),(-.86,.86),1.42),
    ],
    'Separation': [
        ('Central divider',(-.24,-.08),(.89,.13),1.47),
        ('Left wing',(-.51,-.86),(.67,-.97),1.02),
        ('Right wing',(.84,.85),(.20,.74),1.33),
    ],
    'Pause': [
        ('Back of recess',(.69,-.68),(.69,.68),1.39),
        ('Side of recess',(-.22,-.68),(.69,-.68),1.39),
        ('Low entry edge',(.69,.68),(.05,.68),.72),
    ],
    'Reveal': [
        ('Front screen',(-.33,-.79),(-.18,.42),1.53),
        ('Far jamb',(-.13,.80),(-.08,.97),1.53),
        ('Return wall',(.39,-.83),(.88,-.61),1.28),
        ('Offset back wall',(.88,-.61),(.88,.51),1.42),
    ],
}

class Node:
    def __init__(self, event):
        self.code = event['code']
        self.kind = event['kind']
        self.center = Vector(event['position'])
        self.join = joins[event['time']]
        self.axis = self.center - self.join
        self.axis.z = 0
        self.axis.normalize()
        self.side = Vector((-self.axis.y,self.axis.x,0))
        self.floor_scale = .89 if self.code in {'S04','S06','S09','S14','S15','S16'} else 1.0
        self.collection = types[self.kind]

    def at(self, u, v, z=0):
        return self.center + self.axis*(u*self.floor_scale) + self.side*(v*self.floor_scale) + Vector((0,0,z))

    def block(self, name, limits, z, height, mat, bevel=.017):
        left, right, lower, upper = limits
        pts = [self.at(u,v,z) for u,v in [(left,lower),(right,lower),(right,upper),(left,upper)]]
        return solid(f'{self.code} · {name}',self.collection,mat,pts,height,bevel)

    def wall(self, name, a, b, height):
        start,end = self.at(*a,.082),self.at(*b,.082)
        delta = end-start
        norm = Vector((-delta.y,delta.x,0)).normalized()*.057
        return solid(f'{self.code} · {name}',self.collection,materials[self.kind],
                     [start-norm,end-norm,end+norm,start+norm],height,.018)

nodes = {}
for event in evidence['secondary']:
    node = Node(event)
    nodes[node.code] = node
    slab = node.block('Facade floor',(-.97,.99,-1.04,1.04),-.075,.155,porcelain)
    slab['Secondary event'] = node.code
    slab['Architectural device'] = node.kind
    slab['Film seconds'] = event['time']
    slab['Frame ID'] = event['frame_id']
    for name,a,b,height in layouts[node.kind]:
        node.wall(name,a,b,height)
    if node.kind == 'Pause':
        node.block('Bench', (.35,.59,-.52,.36), .08,.36, rest)
    if node.kind == 'Reveal':
        node.block('Side viewing landing',(-1.48,-.86,-.19,1.36),-.093,.141,porcelain)
        node.block('Visible fragment',(.67,.76,.11,.29), .34,.92,gold)
    anchor = bpy.data.objects[node.code]
    anchor.location = node.at(1.19,0,.10)
    angle = anchor.rotation_euler.z
    if abs(angle) > .001:
        anchor.rotation_euler.z = 0

def ray_world(scene, start, end):
    verts, faces, owners = [], [], []
    for obj in scene.objects:
        if obj.type != 'MESH':
            continue
        n = len(verts)
        verts.extend(obj.matrix_world@vert.co for vert in obj.data.vertices)
        faces.extend(tuple(n+i for i in poly.vertices) for poly in obj.data.polygons)
        owners.extend([obj.name]*len(obj.data.polygons))
    delta = end-start
    _, _, hit, _ = BVHTree.FromPolygons(verts,faces).ray_cast(start,delta.normalized(),delta.length+.005)
    return owners[hit] if hit is not None else None

overview = bpy.data.scenes['01 · Event-driven architecture']
bpy.context.window.scene = overview
bpy.context.view_layer.update()
daisy = nodes['S09']
look = daisy.at(.72,.20,1.02)
approach = daisy.at(-2.05,0,1.02)
offset = daisy.at(-1.03,1.2,1.02)
blocked, revealed = (ray_world(overview, eye, look) for eye in (approach,offset))
assert blocked == 'S09 · Front screen', blocked
assert revealed == 'S09 · Visible fragment', revealed
# The original pair of threshold views should also preserve their visibility.
for a,b,wanted in [
    ((2,-13.8,1.53),(2,-7.30,1.50),'First fragment'),
    ((2,-13.8,1.53),(3.56,-6.99,1.50),'Slit narrowed jamb.001'),
    ((5.4,-4.7,6),(3.56,-6.99,1.50),'Withheld fragment'),
]:
    assert ray_world(overview,Vector(a),Vector(b)) == wanted, wanted
overview['Facade study'] = 'All 19 secondary events. Solid walls correspond to gathering, separation, pause and reveal.'
overview['Daisy sightline'] = f'Straight approach: {blocked}. Side approach: {revealed}.'

def camera(scene, name, location, target, lens=39, ortho=None):
    data = bpy.data.cameras.new(name)
    data.lens = lens
    if ortho:
        data.type = 'ORTHO'
        data.ortho_scale = ortho
    obj = bpy.data.objects.new(name,data)
    scene.collection.objects.link(obj)
    obj.location = location
    obj.rotation_euler = (target-location).to_track_quat('-Z','Y').to_euler()
    return obj

def view(name, eye, target, *, template=overview, lens=39, ortho=None):
    scene = template.copy()
    scene.name = name
    scene.use_fake_user = True
    scene.camera = camera(scene,name,eye,target,lens,ortho)
    return scene

def study_scene(node, name):
    # Keep the original room and routes in the installed model. The detail
    # sheets isolate a copy of one built node and retain its actual geometry.
    scene = bpy.data.scenes.new(name)
    scene.world = overview.world
    for obj in bpy.data.collections['Study cameras and lights'].objects:
        if obj.type == 'LIGHT':
            scene.collection.objects.link(obj)
    for obj in node.collection.objects:
        if obj.name.startswith(node.code+' · '):
            scene.collection.objects.link(obj)
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.use_denoising = True
    scene.render.image_settings.file_format = 'PNG'
    scene.view_settings.view_transform = overview.view_settings.view_transform
    scene.use_fake_user = True
    return scene

views = [(overview,'Facade_Overview',1380,980)]
examples = [('S02','Meeting'),('S06','Separation'),('S07','Pause'),('S09','Reveal')]
for i,(code,kind) in enumerate(examples,5):
    node = nodes[code]
    scene = study_scene(node,f'{i:02} · {kind} detail')
    scene.camera = camera(scene,kind,node.at(-4.5,3.55,4.1),node.at(.02,0,.63),ortho=3.55)
    views.append((scene,kind,680,490))
for j,(eye,suffix) in enumerate([(approach,'Hidden'),(offset,'Visible')],9):
    scene = view(f'{j:02} · Daisy / {suffix.lower()}',eye,daisy.at(.65,.22,.89),lens=26 if j==9 else 20)
    role_layer = scene.view_layers[0].layer_collection.children.get('Relationships · Paths by named role')
    if role_layer is not None:
        role_layer.exclude = True
    views.append((scene,'Daisy_'+suffix,790,550))

for scene,filename,w,h in views:
    scene.cycles.samples = 18 if scene == overview else 12
    scene.render.resolution_x = w
    scene.render.resolution_y = h
    scene.render.resolution_percentage = 100
    scene.render.filepath = str(OUT/(filename+'.png'))

for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type == 'VIEW_3D':
            area.spaces.active.region_3d.view_perspective = 'CAMERA'
bpy.context.window.scene = overview
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'Narrative_Space_Facades.blend'))
print(f'Verified {len(nodes)} study nodes and Daisy sightline: {blocked} → {revealed}',flush=True)
for scene, *_ in views:
    bpy.ops.render.render(scene=scene.name,write_still=True)
