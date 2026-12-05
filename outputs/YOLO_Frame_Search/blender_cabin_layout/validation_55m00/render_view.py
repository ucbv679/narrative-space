"""Add a third view to a copy of the original study and render it."""
import json
from pathlib import Path
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Vector

OUT = Path(__file__).resolve().parent
data = json.loads((OUT/'camera_fit.json').read_text())
original = bpy.context.scene
scene = original.copy()
scene.name = '55:00 · Wide validation'
scene.use_fake_user = True
scene.timeline_markers.clear()
scene.frame_set(60)
camera_data = bpy.data.cameras.new('55:00 | Wide validation')
camera_data.lens = data['focal_length_mm']
camera_data.sensor_fit = 'HORIZONTAL'
camera = bpy.data.objects.new(camera_data.name,camera_data)
scene.collection.objects.link(camera)
location = Vector(data['location'])
rotation = (Vector(data['target'])-location).to_track_quat('-Z','Y')
camera.matrix_world = Matrix.LocRotScale(location,rotation,None)
scene.camera=camera
scene.render.resolution_x,scene.render.resolution_y=data['resolution']
scene.render.filepath=str(OUT/'Cabin_55m00_Render.png')
reference=bpy.data.images.load(str(OUT/'Cabin_55m00_Film.jpg'))
reference.pack()
camera_data.show_background_images=True
background=camera_data.background_images.new()
background.image=reference
background.alpha=.5
background.frame_method='FIT'
background.display_depth='FRONT'
scene['Fit']='Two window centers and approximate door threshold. Table excluded from fit. Camera height reached the trial limit.'
bpy.context.window.scene=scene
bpy.context.view_layer.update()
for name, screen in [('Table projection',data['landmarks'][-1]['predicted'])]:
    x,y,_=world_to_camera_view(scene,camera,Vector((2.02,1.12,.87)))
    u,v=x*data['resolution'][0],(1-y)*data['resolution'][1]
    assert abs(u-screen[0])<.05 and abs(v-screen[1])<.05, (u,v,screen)
bpy.ops.render.render(scene=scene.name,write_still=True)
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'Cabin_Layout_55m00_Validation.blend'))
