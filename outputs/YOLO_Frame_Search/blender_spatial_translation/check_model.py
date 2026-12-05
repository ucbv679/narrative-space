"""Check saved views, line of sight, and clearance along marked walking routes."""
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

assert len(bpy.data.scenes)==5 and all(scene.camera for scene in bpy.data.scenes)
bpy.context.view_layer.update()
scene=bpy.context.scene
vertices=[]
faces=[]
owners=[]
for obj in scene.objects:
    if obj.type!='MESH':
        continue
    offset=len(vertices)
    vertices.extend(obj.matrix_world@v.co for v in obj.data.vertices)
    faces.extend(tuple(offset+i for i in poly.vertices) for poly in obj.data.polygons)
    owners.extend([obj.name]*len(obj.data.polygons))
mesh=BVHTree.FromPolygons(vertices,faces)

def hit(start,end):
    start,end=Vector(start),Vector(end)
    delta=end-start
    _,_,index,_=mesh.ray_cast(start,delta.normalized(),delta.length+.001)
    return owners[index] if index is not None else None

seen=hit((.15,.63,1.48),(5.55,.63,1.48))
hidden=hit((.15,.63,1.48),(6.15,2.30,1.48))
revealed=hit((6.60,-2.15,1.56),(6.15,2.30,1.48))
assert seen and seen.startswith('Visible marker'),seen
assert hidden and hidden.startswith('Viewing wall north jamb'),hidden
assert revealed and revealed.startswith('Concealed marker'),revealed
print('Sightlines verified:',seen,hidden,revealed)

walks=[obj for obj in scene.objects if obj.type=='CURVE' and (
       obj.name.startswith('Film order path') or ' to ' in obj.name)]
assert len(walks)==4
for obj in walks:
    points=[(p.co.x,p.co.y,1.45) for p in obj.data.splines[0].points]
    for a,b in zip(points,points[1:]):
        obstruction=hit(a,b)
        assert obstruction is None,(obj.name,a,b,obstruction)
print('Four walking centerlines clear at eye height')
