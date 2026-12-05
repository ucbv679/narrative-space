"""Export the Fight Club model and its original film frame references for Frame Index."""
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector

app = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(app/'scripts'))
from export_blade_narrative_views import export_mesh

project = app/'blender_fight_club_narrative'
output = app/'static/narrative-space/fight-club'
camera_directions = [
    (13,-15,9), (7,-12,8), (7,-11,7), (8,-14,8), (9,-12,7),
    (9,-10,8), (5,-9,7), (6,-11,8), (9,-11,8), (11,-12,7),
]
marker_offsets = {'E01':[.9,.35,2.1], 'E10':[-1.25,-1,-.35]}


def main():
    output.mkdir(exist_ok=True)
    scene = bpy.context.scene
    index = json.loads((project/'Fight_Club_Event_Index.json').read_text())
    events = sorted(index['events'],key=lambda event:event['film_order'])
    nodes = []
    for event,eye in zip(events,camera_directions,strict=True):
        code = event['id']
        marker = scene.objects[code+' | Film evidence']
        frames = [dict(id=frame['frame_id'],time=frame['seconds']) for frame in event['frames']]
        nodes.append(dict(id=code,title=event['title'],reason=event['spatial_action'],kind='Turning point',
                          time=frames[0]['time'],end=frames[-1]['time'],xyz=list(marker.location),
                          eye=eye,markerOffset=marker_offsets.get(code),frames=frames))
    counts = export_mesh(scene,output)
    (output/'study.json').write_text(json.dumps(dict(
        nodes=nodes,counts=counts,view=dict(yaw=-.937,pitch=.557,zoom=1,center=[1,0,.7],halfWidth=32,halfHeight=19)
    ),indent=2)+'\n')

    scene.camera = bpy.data.objects['03 · Shared window']
    scene.camera.data.ortho_scale = 21.75
    scene.camera.location += scene.camera.rotation_euler.to_matrix() @ Vector((0,.4,0))
    scene.render.resolution_x,scene.render.resolution_y = 1050,680
    scene.render.filepath = str(project/'Fight_Club_Shared_Window.png')
    bpy.ops.render.render(write_still=True)


if __name__ == '__main__':
    main()
