"""Replace the web model's sound facade layers with the approved Blender draft."""
import array
import json
from pathlib import Path
import sys

import bpy

APP = Path(__file__).resolve().parents[1]
WEB = APP/'static'/'narrative-space'
STRIDE = 7
META = WEB/'study.json'
MESH = WEB/'mesh.bin'

def floats_le(values):
    if sys.byteorder!='little':
        values.byteswap()
    return values.tobytes()

model=json.loads(META.read_text())
counts={name:model['counts'][name] for name in ('main','details','paths')}
original=MESH.read_bytes()
base_size=sum(counts.values())*STRIDE*4
assert len(original)>=base_size
original=original[:base_size]
wire=array.array('f')
lines=sorted(bpy.data.collections['Sound shell · Three mesh surfaces'].objects,key=lambda o:o.name)
for obj,tone in zip(lines,(.94,.76,.63)):
    for spline in obj.data.splines:
        assert spline.type=='POLY' and len(spline.points)==2
        for point in spline.points:
            world=obj.matrix_world@point.co.to_3d()
            wire.extend((*world,0,0,1,tone))
counts['sound_wire']=len(wire)//STRIDE

concrete=array.array('f')
surfaces=sorted(bpy.data.collections['Draft guides · Hidden'].objects,key=lambda o:o.name)
assert len(lines)==len(surfaces)==3
for obj,tone in zip(surfaces,(.69,.74,.64)):
    mesh=obj.data
    mesh.calc_loop_triangles()
    matrix=obj.matrix_world
    normals=matrix.to_3x3().inverted_safe().transposed()
    for tri in mesh.loop_triangles:
        for index in tri.vertices:
            vertex=mesh.vertices[index]
            concrete.extend((*(matrix@vertex.co),*(normals@vertex.normal).normalized(),tone))
counts['sound_concrete']=len(concrete)//STRIDE
assert counts['sound_wire']%2==0 and counts['sound_concrete']%3==0
model['counts']=counts
model['sound_info']={k:model['sound_info'][k] for k in ('source','order','duration')}
model['sound_info'].update(surfaces=len(surfaces))
mesh_temp=MESH.with_suffix('.new')
mesh_temp.write_bytes(original+floats_le(wire)+floats_le(concrete))
meta_temp=META.with_suffix('.new')
meta_temp.write_text(json.dumps(model)+'\n')
mesh_temp.replace(MESH)
meta_temp.replace(META)
print('Exported approved wire and translucent meshes:',counts)
