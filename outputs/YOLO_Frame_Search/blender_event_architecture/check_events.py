import bpy,json
from pathlib import Path
from mathutils import Vector
from mathutils.bvhtree import BVHTree

data=json.loads((Path(__file__).parent/'Event_Architecture_Evidence.json').read_text())
scene=bpy.context.scene
bpy.context.view_layer.update()
assert len(data['events'])==9 and len(bpy.data.scenes)==4
assert len(bpy.data.collections['Relationships · Paths by named role'].objects)==11
assert tuple(scene['Story sequence'])==(6,7,1,2,3,4,5,8,9)
a,b=(data['events'][i]['position'] for i in (2,6))
assert a[:2]==b[:2] and b[2]>a[2]
for event in data['events']:
    obj=next(obj for obj in scene.objects if obj.get('Frame ID')==event['frame_id'])
    assert obj['Film seconds']==event['time'] and Path(event['image']).is_file()

vertices,faces,owners=[],[],[]
for obj in scene.objects:
    if obj.type!='MESH':
        continue
    offset=len(vertices)
    vertices.extend(obj.matrix_world@v.co for v in obj.data.vertices)
    faces.extend(tuple(offset+i for i in poly.vertices) for poly in obj.data.polygons)
    owners.extend([obj.name]*len(obj.data.polygons))
bvh=BVHTree.FromPolygons(vertices,faces)
def hit(a,b):
    a,b=Vector(a),Vector(b)
    vector=b-a
    _,_,i,_=bvh.ray_cast(a,vector.normalized(),vector.length+.01)
    return owners[i] if i is not None else None
assert hit((2,-13.8,1.53),(2,-7.30,1.5))=='First fragment'
assert hit((2,-13.8,1.53),(3.56,-6.99,1.5))=='Slit narrowed jamb.001'
target=hit((5.4,-4.7,6),(3.56,-6.99,1.5))
assert target=='Withheld fragment',target
print('Verified nine original film references, layered threshold, named role paths and the first/return sightline test.')
