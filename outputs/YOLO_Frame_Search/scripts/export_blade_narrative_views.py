"""Export Blade Runner 2049's browser mesh and film frame references."""
import array
import json
from pathlib import Path
import sys

import bpy

root = Path(__file__).resolve().parents[1]
source = root / 'data/film_projects/blade-runner-2049/architecture-events-draft.json'
output = root / 'static/narrative-space/blade-runner-2049'
views = [
    ((-7, -9, 7), 'Offset walls delay the first view into the room.'),
    ((-4, -10, 5), 'The main route contracts to a chamber. A horizontal slit admits sound from the side.'),
    ((7, -9, 7), 'An open platform narrows to a workbench and a single point of attention.'),
    ((-7, -9, 8), 'The shared room gives way to a narrow passage and a recessed hiding place.'),
    ((5, -11, 6), 'Glazing allows a shared line of sight. A side opening leads toward the memory recess.'),
    ((-8, -10, 8), 'Two approaches cross at a shared platform.'),
    ((8, -10, 6), 'A low overhead plate gathers the group. An opening looks back toward the memory room.'),
    ((7, -10, 8), 'The walkway sinks below its surroundings and rises toward the final junction.'),
    ((-8, -10, 8), 'One branch ends at an open platform. The other continues to an interior behind glass.'),
]

def export_mesh(scene, directory=output):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    layers = {name: array.array('f') for name in ('main', 'glass')}
    for obj in scene.objects:
        if obj.type != 'MESH' or obj.name == 'Studio cyclorama':
            continue
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        transform = evaluated.matrix_world
        normal_matrix = transform.to_3x3().inverted_safe().transposed()
        try:
            mesh.calc_loop_triangles()
            for triangle in mesh.loop_triangles:
                material = mesh.materials[triangle.material_index]
                layer = 'glass' if material.diffuse_color[3] < 1 else 'main'
                tone = material.diffuse_color[0]
                for index in triangle.vertices:
                    vertex = mesh.vertices[index]
                    normal = vertex.normal if triangle.use_smooth else triangle.normal
                    layers[layer].extend((* (transform @ vertex.co), * (normal_matrix @ normal).normalized(), tone))
        finally:
            evaluated.to_mesh_clear()
    with (directory / 'mesh.bin').open('wb') as stream:
        for layer in layers.values():
            if sys.byteorder != 'little':
                layer.byteswap()
            layer.tofile(stream)
    return {name: len(values)//7 for name, values in layers.items()}

def main():
    scene = bpy.context.scene
    events = sorted(json.loads(source.read_text())['events'], key=lambda event: event['story_order'])
    nodes = []
    for event, (eye, reason) in zip(events, views, strict=True):
        code = event['id']
        group = next(collection for collection in scene.collection.children if collection.name.startswith(code + ' · '))
        marker = group.objects[code + ' | Film evidence']
        nodes.append(dict(id=code, title=group.name.split(' · ', 1)[1], reason=reason, kind='Turning point',
                          time=event['film_start'], end=event['film_end'],
                          xyz=list(marker.location), eye=eye,
                          frames=[dict(id=frame['frame_id'], time=frame['seconds']) for frame in event['evidence']]))
    counts = export_mesh(scene)
    (output / 'study.json').write_text(json.dumps(dict(
        nodes=nodes, counts=counts, view=dict(yaw=-.948, pitch=.628, zoom=1, center=[0,0,-.2], halfWidth=33, halfHeight=20)
    ), indent=2) + '\n')

if __name__ == '__main__':
    main()
