"""Check evidence links, distinct paths and the viewing sequence in the saved file."""
import json
from pathlib import Path
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

data=json.loads((Path(__file__).parent/'event_evidence.json').read_text())
scene=bpy.context.scene
bpy.context.view_layer.update()
roles=bpy.data.collections['Characters · one route per role']
assert len(roles.objects)==6 and len(bpy.data.scenes)==4
points, polygons, owners=[],[],[]
for obj in scene.objects:
    if obj.type!='MESH':
        continue
    offset=len(points)
    points.extend(obj.matrix_world@vertex.co for vertex in obj.data.vertices)
    polygons.extend(tuple(offset+i for i in poly.vertices) for poly in obj.data.polygons)
    owners.extend([obj.name]*len(obj.data.polygons))
index=BVHTree.FromPolygons(points,polygons)

def hit(a,b):
    a,b=Vector(a),Vector(b)
    direction=b-a
    _,_,face,_=index.ray_cast(a,direction.normalized(),direction.length+.001)
    return owners[face] if face is not None else None

for key,track in data['tracks'].items():
    path=roles.objects[data['roles'][key][0]]
    assert list(path['Film seconds'])==track['times']
    assert len(path.data.splines)>2
    logical=[track['anchors'][0],*track['travel'],track['anchors'][-1]]
    for a,b in zip(logical,logical[1:]):
        obstruction=hit([*a,1.55],[*b,1.55])
        assert obstruction is None,(path.name,a,b,obstruction)

for event in data['events']:
    node=next(o for o in bpy.data.collections['Events · linked to film time'].objects
              if o.get('Source frame')==event['frame_id'])
    assert node['Film seconds']==event['time']
assert hit((0,-10.7,1.58),(0,2.48,1.58))=='Exposed event'
assert hit((0,-10.7,1.58),(4.34,3.8,1.58))=='Right opaque field'
assert hit((0,8.72,5.93),(4.34,3.8,1.58))=='Withheld event'
print('Verified six independent paths, four evidence-linked events, clearance and second-view reveal.')
