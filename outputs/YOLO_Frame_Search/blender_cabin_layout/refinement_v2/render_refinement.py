"""Apply the two-view placement study to the editable 55:00 validation file."""
import json
from pathlib import Path
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

ROOT=Path(__file__).resolve().parent
data=json.loads((ROOT/'refinement.json').read_text())
wide=bpy.data.scenes['55:00 · Wide validation']
entrance=bpy.data.scenes['60:00 · Entrance view']
plan=bpy.data.scenes['Cabin layout · Study']
for scene, record in zip((wide,entrance),data['views']):
    center=Vector(data['table_before'])
    x,y,_=world_to_camera_view(scene,scene.camera,center)
    screen=Vector((x*960,(1-y)*350))
    assert (screen-Vector(record['before'])).length<.15, (scene.name, screen, record['before'])

displacement=Vector(data['table_after'])-Vector(data['table_before'])
legs=[obj for obj in bpy.data.objects if obj.name.startswith('Rectangular table leg')]
assert len(legs)==4
for obj in [bpy.data.objects['Rectangular table top'],*legs,bpy.data.objects['RECTANGULAR TABLE']]:
    obj.location+=displacement

def material(name,color):
    mat=bpy.data.materials.new(name)
    mat.diffuse_color=(*color,1)
    return mat

wood=material('New fixtures · observed in 55:00',(.32,.22,.13))
band=material('Counter barrel band',(.18,.16,.13))
plan_ink=bpy.data.materials.get('Open hearth')

def mesh_object(name,location,builder,mat):
    builder()
    obj=bpy.context.object
    obj.name=name
    obj.location=location
    obj.data.materials.append(mat)
    for scene in bpy.data.scenes:
        if obj.name not in scene.objects:
            scene.collection.objects.link(obj)
    return obj

bpy.context.window.scene=plan
px,py,_=data['fixtures']['Entrance post']['point']
cx,cy,_=data['fixtures']['Barrel counter']['point']
mesh_object('Rope-side column · depth provisional',(px,py,1.40),
            lambda: bpy.ops.mesh.primitive_cube_add(size=1),wood).scale=(.29,.29,2.8)
mesh_object('Barrel counter · top',(cx,cy,.92),
            lambda: bpy.ops.mesh.primitive_cube_add(size=1),wood).scale=(1.62,.65,.08)
for dx in (-.49,.49):
    mesh_object('Barrel counter · base',(cx+dx,cy,.445),
                lambda: bpy.ops.mesh.primitive_cylinder_add(vertices=24,radius=.31,depth=.89),wood)
    for height in (.18,.72):
        mesh_object('Barrel counter · band',(cx+dx,cy,height),
                    lambda: bpy.ops.mesh.primitive_cylinder_add(vertices=24,radius=.319,depth=.043),band)

for name, x,y in [('POST',px,py-.42),('COUNTER',cx,cy-.49)]:
    curve=bpy.data.curves.new(name,'FONT')
    curve.body=name
    curve.size=.18
    curve.align_x='CENTER'
    curve.materials.append(plan_ink)
    obj=bpy.data.objects.new(name,curve)
    obj.location=(x,y,.017)
    plan.collection.objects.link(obj)

wide['Refinement']='Table XY fit jointly to marked tabletop centers at 55:00 and 60:00 with both cameras fixed. Column depth and counter dimensions provisional.'
for scene, filename in [(wide,'Cabin_55m00_Refined.png'),(entrance,'Cabin_60m00_Refined.png'),(plan,'Cabin_Plan_Refined.png')]:
    bpy.context.window.scene=scene
    scene.render.filepath=str(ROOT/filename)
    bpy.ops.render.render(scene=scene.name,write_still=True)
bpy.context.window.scene=plan
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'Cabin_Layout_Refined.blend'))
