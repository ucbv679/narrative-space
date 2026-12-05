"""Create an editable, assumption-based cabin layout and two comparison views."""
from pathlib import Path
from mathutils import Vector
import bpy
import math
import sys

ROOT = Path(__file__).resolve().parent
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.name = 'Cabin layout · Study'
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 18
scene.cycles.use_denoising = True
scene.world = bpy.data.worlds.new('Soft neutral light')
scene.world.color = (.23, .23, .23)
scene.render.image_settings.file_format = 'PNG'
scene.render.resolution_percentage = 100
scene.view_settings.view_transform = 'AgX'
scene.frame_end = 120

def material(name, color):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    return mat

floor = material('Floor · extent provisional', (.25, .22, .17))
wall = material('Wall · warm clay', (.48, .37, .26))
door = material('Entrance · amber', (.56, .29, .10))
table = material('Rectangular table · amber wood', (.59, .40, .18))
chair = material('Reference chair · russet', (.31, .09, .047))
other_chair = material('Opposite chair · leather', (.22, .15, .10))
hearth = material('Hearth · slate', (.31, .39, .42))
window = material('Window · cold light', (.35, .62, .68))
black = material('Open hearth', (.034, .033, .037))

def box(name, center, size, mat, bevel=.025):
    bpy.ops.mesh.primitive_cube_add(size=1, location=center)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(mat)
    if bevel:
        mod = obj.modifiers.new('Rounded edges', 'BEVEL')
        mod.width = bevel
        mod.segments = 2
        obj.modifiers.new('Normals', 'WEIGHTED_NORMAL')
    return obj

def label(text, x, y, size=.22):
    curve = bpy.data.curves.new(text, 'FONT')
    curve.body = text
    curve.size = size
    curve.align_x = 'CENTER'
    obj = bpy.data.objects.new(text, curve)
    obj.location = (x,y,.015)
    curve.materials.append(black)
    scene.collection.objects.link(obj)
    return obj

box('Floor extent · diagram only', (0,.15,-.15), (9,8.8,.3), floor)
# Break the entrance wall at the door and windows.
for index,(left,right) in enumerate([(-4.45,-3.35),(-2.15,-.78),(.78,2.15),(3.35,4.45)],1):
    box(f'Entrance wall bay {index}', ((left+right)/2,4.20,1.37), (right-left,.21,2.74), wall)
for x in (-2.75,2.75):
    for z,h in ((.46,.92),(2.47,.54)):
        box('Window wall infill', (x,4.2,z), (1.2,.21,h), wall)
    box('Glazing marker', (x,4.24,1.55), (1.2,.045,1.26), window)
    box('Window mullion', (x,4.10,1.55), (.06,.09,1.26), wall)
    box('Window rail', (x,4.10,1.55), (1.2,.09,.06), wall)
box('Door lintel', (0,4.2,2.52), (1.56,.21,.45), wall)
box('Entrance door', (0,4.24,1.13), (1.5,.13,2.25), door)
box('Threshold', (0,4.03,.035), (1.67,.43,.07), door)
for x in (-.54,-.27,0,.27,.54):
    box('Door board joint', (x,4.166,1.13), (.018,.018,2.23), floor, 0)

# The hearth wall faces across the open room as a working hypothesis.
box('Hearth wall · angle provisional', (0,-3.74,1.38), (5.8,.20,2.76), wall)
for x in (-.99,.99):
    box('Hearth jamb', (x,-3.41,.62), (.48,.54,1.24), hearth)
box('Hearth lintel', (0,-3.41,1.42), (2.46,.54,.36), hearth)
box('Mantel', (0,-3.38,1.62), (2.66,.7,.1), hearth)
box('Firebox', (0,-3.63,.61), (1.5,.028,1.22), black)
box('Stone hearth slab', (0,-3.20,.055), (2.56,1.04,.11), hearth)

def furniture_table(name, x,y,sx,sy,h,mat):
    box(name+' top',(x,y,h),(sx,sy,.12),mat,.045)
    for dx in (-sx/2+.13,sx/2-.13):
        for dy in (-sy/2+.13,sy/2-.13):
            box(name+' leg',(x+dx,y+dy,h/2),(.10,.10,h),mat)

furniture_table('Rectangular table', 2.02,1.12,1.78,.96,.81,table)
furniture_table('Low table by hearth', -.24,-1.76,.8,.59,.44,table)

def armchair(name, x, y, angle, finish):
    rotate = math.radians(angle)
    parts = [
        ('base',(0,0,.29),(.79,.79,.30)),
        ('seat',(0,.055,.51),(.67,.67,.17)),
        ('wing back',(0,-.34,.91),(.83,.23,1.10)),
        ('left arm',(-.37,.02,.68),(.17,.72,.23)),
        ('right arm',(.37,.02,.68),(.17,.72,.23)),
    ]
    for part,(dx,dy,z),size in parts:
        obj=box(f'{name} · {part}',(x+dx*math.cos(rotate)-dy*math.sin(rotate),y+dx*math.sin(rotate)+dy*math.cos(rotate),z),size,finish,.075)
        obj.rotation_euler.z=rotate

armchair('Reference armchair',-1.88,-2.39,-26,chair)
armchair('Opposite chair',1.61,-2.39,23,other_chair)

def camera(name, position, target, lens=36):
    data=bpy.data.cameras.new(name)
    data.lens=lens
    obj=bpy.data.objects.new(name,data)
    scene.collection.objects.link(obj)
    obj.location=position
    obj.rotation_euler=(Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()
    return obj

entrance=camera('60:00 | From behind chair to entrance',(-1.77,-3.04,1.49),(.70,3.95,1.10),25)
fireplace=camera('60:30 | Facing fireplace',(.19,2.30,1.55),(-.1,-3.35,1.01),31)
plan=camera('Plan | Hypothesis', (0,.15,13), (0,.15,0))
plan.rotation_euler=(0,0,0)
plan.data.type='ORTHO'
plan.data.ortho_scale=10.0

for name,pos,power,size in [('Room fill',(0,0,6),1600,7),('Entrance light',(0,3,3),270,4),('Hearth fill',(0,-2,3.8),400,3)]:
    light=bpy.data.lights.new(name,'AREA')
    light.energy=power
    light.shape='DISK'
    light.size=size
    obj=bpy.data.objects.new(name,light)
    scene.collection.objects.link(obj)
    obj.location=pos

labels=[
    label('ENTRANCE',0,3.64,.24),
    label('RECTANGULAR TABLE',2.02,1.84),
    label('REFERENCE CHAIR',-1.9,-1.5),
    label('HEARTH',0,-2.56),
    label('WALL ORIENTATION AND SCALE ARE PROVISIONAL',0,-4.03,.19),
]

for frame,obj in ((1,plan),(60,entrance),(120,fireplace)):
    marker=scene.timeline_markers.new(obj.name,frame=frame)
    marker.camera=obj

scene['Study scope']='Relative layout from movie frames at 60:00 and 60:30. All dimensions and camera settings are illustrative.'
scene['Open question']='Hearth wall angle, room depth, and exact camera positions require more visual references.'
for frame,cam,name,dimensions in [
    (1,plan,'Cabin_Plan',(950,950)),
    (60,entrance,'Cabin_60m00',(1100,400)),
    (120,fireplace,'Cabin_60m30',(1100,400)),
]:
    scene.frame_set(frame)
    scene.camera=cam
    for obj in labels:
        obj.hide_render=cam!=plan
        obj.hide_viewport=cam!=plan
    scene.render.resolution_x,scene.render.resolution_y=dimensions
    scene.render.filepath=str(ROOT/(name+'.png'))
    if '--save-only' not in sys.argv and ('--entrance-only' not in sys.argv or frame==60):
        bpy.ops.render.render(write_still=True)

for obj in labels:
    # Plan captions stay out of perspective views in the editable file.
    for frame in (1,60,120):
        obj.hide_render=frame!=1
        obj.hide_viewport=frame!=1
        obj.keyframe_insert(data_path='hide_render',frame=frame)
        obj.keyframe_insert(data_path='hide_viewport',frame=frame)
scene.frame_set(1)
scene.camera=plan
scene.render.resolution_x=scene.render.resolution_y=950
scene.render.filepath=str(ROOT/'Cabin_Plan.png')
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type=='VIEW_3D':
            area.spaces.active.region_3d.view_perspective='CAMERA'
            area.spaces.active.shading.color_type='MATERIAL'
# The scene menu preserves each view's aspect ratio while sharing the geometry.
for frame, cam, name in [(60, entrance, '60:00 · Entrance view'), (120, fireplace, '60:30 · Hearth view')]:
    view_scene=scene.copy()
    view_scene.name=name
    view_scene.use_fake_user=True
    view_scene.frame_set(frame)
    view_scene.camera=cam
    view_scene.render.resolution_x=1100
    view_scene.render.resolution_y=400
    view_scene.render.filepath=str(ROOT/('Cabin_60m00.png' if frame==60 else 'Cabin_60m30.png'))
scene.frame_set(1)
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'Cabin_Layout_Study.blend'))
