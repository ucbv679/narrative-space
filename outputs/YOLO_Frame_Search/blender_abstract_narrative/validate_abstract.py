"""Validate the saved viewpoints and the three main spatial moves."""
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

scene=bpy.context.scene
bpy.context.view_layer.update()
assert len(bpy.data.scenes)==4 and scene.camera.name=='Axonometric'
vertices, faces, owners=[],[],[]
for obj in scene.objects:
    if obj.type!='MESH':
        continue
    offset=len(vertices)
    vertices.extend(obj.matrix_world@v.co for v in obj.data.vertices)
    faces.extend(tuple(offset+i for i in poly.vertices) for poly in obj.data.polygons)
    owners.extend([obj.name]*len(obj.data.polygons))
bvh=BVHTree.FromPolygons(vertices,faces)

def hit(start,end):
    a,b=Vector(start),Vector(end)
    delta=b-a
    _,_,index,_=bvh.ray_cast(a,delta.normalized(),delta.length+.001)
    return owners[index] if index is not None else None

eye=(0,-10.7,1.58)
assert hit(eye,(0,2.48,1.58))=='Exposed event'
assert hit(eye,(4.34,3.80,1.58))=='Right opaque field'
assert hit((0,8.72,5.93),(4.34,3.80,1.58))=='Withheld event'
for obj in scene.objects:
    if not (obj.name.startswith('Trajectory') or obj.name.startswith('Flashback')):
        continue
    path=[Vector((p.co.x,p.co.y,p.co.z+1.42)) for p in obj.data.splines[0].points]
    for a,b in zip(path,path[1:]):
        assert not hit(a,b),(obj.name,list(a),list(b),hit(a,b))
print('Verified 4 scenes, visible fragment, withheld fragment, return reveal and unobstructed route centerlines.')
