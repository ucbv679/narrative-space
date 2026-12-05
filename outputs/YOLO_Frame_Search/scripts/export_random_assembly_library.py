"""Export separate native-size, path-free modules for the browser assembly tool."""
from array import array
import json
from pathlib import Path
import sys

import bpy

APP = Path(__file__).resolve().parents[1]
SOURCE = APP / 'blender_nine_film_assembly_no_paths'
OUTPUT = APP / 'static/narrative-space/random-assembly'


def main():
    rows = json.loads((SOURCE/'Assembly_Index.json').read_text())['nodes']
    library = []
    packed = array('f')
    scene = bpy.context.scene
    for row in rows:
        code = row['module']
        anchor = scene.objects[code]
        geometry = scene.objects[code+' | Original geometry']
        start = len(packed)//7
        # Children use module-local coordinates in the Blender source.
        for obj in (child for child in anchor.children if child.type == 'MESH'):
            mesh = obj.data
            mesh.calc_loop_triangles()
            for tri in mesh.loop_triangles:
                tone = mesh.materials[tri.material_index].diffuse_color[0]
                for index in tri.vertices:
                    vertex = mesh.vertices[index]
                    normal = vertex.normal if tri.use_smooth else tri.normal
                    packed.extend((*vertex.co, *normal, tone))
        highest = max(v.co.z for v in geometry.data.vertices)
        tips = [v.co for v in geometry.data.vertices if abs(v.co.z-highest)<1e-6]
        x = sum(v.x for v in tips)/len(tips)
        y = sum(v.y for v in tips)/len(tips)
        bearing = min(tips,key=lambda v:(v.x-x)**2+(v.y-y)**2)
        library.append(dict(id=code, film=row['film'], title=row['event'], frame=row['frame_id'],
                            time=row['film_time'], start=start, count=len(packed)//7-start,
                            width=row['width'], depth=row['depth'], apex=list(bearing)))
    assert len(library)==169 and all(node['count'] for node in library)
    if sys.byteorder != 'little':
        packed.byteswap()
    OUTPUT.mkdir(exist_ok=True, parents=True)
    (OUTPUT/'modules.bin').write_bytes(packed.tobytes())
    (OUTPUT/'modules.json').write_text(json.dumps(library,ensure_ascii=False,separators=(',',':'))+'\n')


if __name__ == '__main__':
    main()
