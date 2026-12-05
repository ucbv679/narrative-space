"""Build a two-storey sound envelope with through openings and a courtyard roof."""
import bisect
import json
from pathlib import Path

import bpy
from mathutils import Vector

APP = Path(__file__).resolve().parents[1]
PROFILE = APP/'data'/'screenplay'/'audio'/'sound_facade_trial.json'
# Start on the southern edge. The same closed circuit wraps both floor levels.
OUTLINE = [(0,-12.85),(14.7,-12.85),(16,-11.55),(16,11.55),(14.7,12.85),
           (-14.7,12.85),(-16,11.55),(-16,-11.55),(-14.7,-12.85),(0,-12.85)]
POINTS=[Vector(p) for p in OUTLINE]
DISTANCES=[0]
for a,b in zip(POINTS,POINTS[1:]):
    DISTANCES.append(DISTANCES[-1]+(b-a).length)
LENGTH=DISTANCES[-1]
# Door positions in metres along the perimeter. The south-west break aligns
# with the original approach and the eastern one with the ground-level loop.
DOORS=[(2.0,2.5),(DISTANCES[-2]+2.6,2.9),(DISTANCES[2]+10.5,2.7),
       (DISTANCES[4]+12.2,2.6)]

def position(distance):
    i=min(len(DISTANCES)-2,bisect.bisect_right(DISTANCES,distance)-1)
    a,b=POINTS[i:i+2]
    along=(b-a).normalized()
    point=a+along*(distance-DISTANCES[i])
    return point,along,Vector((-along.y,along.x))

def patch(name, points, faces, collection, material):
    mesh=bpy.data.meshes.new(name)
    mesh.from_pydata(points,[],faces)
    mesh.update()
    obj=bpy.data.objects.new(name,mesh)
    collection.objects.link(obj)
    obj.data.materials.append(material)
    return obj

def solid_strip(vertices,faces,a,b,lower,upper,thickness):
    """Build one wall section; clips are split at bends and opening edges."""
    tangent=(position((a+b)*.5)[1])
    normal=Vector((-tangent.y,tangent.x))*thickness*.5
    left,right=position(a)[0],position(b)[0]
    corners=[left-normal,right-normal,right+normal,left+normal]
    offset=len(vertices)
    vertices.extend((p.x,p.y,z) for elevations in (lower,upper) for p,z in
                    zip(corners,(elevations[0],elevations[1],elevations[1],elevations[0])))
    faces.extend(tuple(offset+i for i in face) for face in
                 ((3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)))

def build(scene, surface):
    collection=bpy.data.collections.new('Sound facade · Whole film')
    scene.collection.children.link(collection)
    data=json.loads(PROFILE.read_text())
    bands=data['bands']

    def band(distance,field):
        at=max(0,min(len(bands)-1,distance/LENGTH*(len(bands)-1)))
        i=int(at)
        return bands[i][field]+(bands[min(i+1,len(bands)-1)][field]-bands[i][field])*(at-i)

    def height(d):
        # The roof sits over the upper-level rooms; the sound signal profiles its edge.
        return 7.37+1.08*band(d,0)

    openings=[dict(center=d,width=w,kind='door') for d,w in DOORS]
    for hit in sorted(data['hits'],key=lambda item:item['strength'],reverse=True):
        d=hit['fraction']*LENGTH
        if hit['strength']<.32 or any(abs(d-v)<1.3 for v in DISTANCES):
            continue
        w=1.70+1.95*hit['strength']
        if any(abs(d-o['center']) < (w+o['width'])/2+1.40 for o in openings):
            continue
        openings.append(dict(center=d,width=w,kind='window',time=hit['time']))
    edges=sorted(set(DISTANCES+[i*LENGTH/216 for i in range(217)]+
        [o['center']+sign*o['width']/2 for o in openings for sign in (-1,1)]))
    wall_verts,wall_faces=[],[]
    rib_verts,rib_faces=[],[]
    roof_verts,roof_faces=[],[]
    ground=(-.12,-.12)
    for a,b in zip(edges,edges[1:]):
        if b-a<1e-6:
            continue
        mid=(a+b)*.5
        opening=next((o for o in openings if abs(mid-o['center'])<o['width']/2),None)
        top=(height(a),height(b))
        if opening is None:
            solid_strip(wall_verts,wall_faces,a,b,ground,top,.52)
        elif opening['kind']=='window':
            # Paired, deep reveals make each audio event legible on both storeys.
            sill=(.83,.83)
            lower_lintel=(2.95,2.95)
            upper_sill=(4.26,4.26)
            upper_lintel=(6.22,6.22)
            solid_strip(wall_verts,wall_faces,a,b,ground,sill,.52)
            solid_strip(wall_verts,wall_faces,a,b,lower_lintel,upper_sill,.52)
            solid_strip(wall_verts,wall_faces,a,b,upper_lintel,top,.52)
        else:
            solid_strip(wall_verts,wall_faces,a,b,(3.18,3.18),top,.52)
        solid_strip(rib_verts,rib_faces,a,b,(3.37,3.37),(3.62,3.62),.77)

        # The pitched strip starts at the facade and finishes at the central atrium.
        outer_a,outer_b=position(a)[0],position(b)[0]
        corners=[outer_a,outer_b,Vector((outer_b.x*.73,outer_b.y*.74)),
                 Vector((outer_a.x*.73,outer_a.y*.74))]
        roof_top=(top[0]-.16,top[1]-.16,top[1]+.07,top[0]+.07)
        n=len(roof_verts)
        roof_verts.extend((point.x,point.y,z-shift) for shift in (.27,0)
                          for point,z in zip(corners,roof_top))
        roof_faces.extend(tuple(n+i for i in face) for face in
                         ((3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)))
    plaster=surface('Sound envelope plaster',.77,True)
    wall=patch('Sound envelope · two storeys',wall_verts,wall_faces,collection,plaster)
    wall['Source']='Original soundtrack including dialogue, in story order.'
    wall['Doors']=len(DOORS)
    wall['Through openings']=2*(len(openings)-len(DOORS))
    d=.36
    while d<LENGTH-.14:
        a,b=d-.065,d+.065
        if not any(abs(d-o['center'])<(o['width']/2+.16) for o in openings):
            solid_strip(rib_verts,rib_faces,a,b,(.20,.20),(height(a)-.20,height(b)-.20),.83)
        d+=1.49-.72*band(d,1)
    patch('Sound envelope · expressed floor and ribs',rib_verts,rib_faces,collection,
          surface('Sound rhythm relief',.43,True))
    roof=patch('Sound envelope · atrium roof',roof_verts,roof_faces,collection,
               surface('Sound envelope roof',.50,True))
    roof['Sound roof']=True
    assert len(openings)>len(DOORS) and wall_faces and rib_faces and roof_faces
    info={k:data[k] for k in ('source','order','duration')}
    info.update(doors=len(DOORS),windows=wall['Through openings'],storeys=2,roof='atrium')
    return collection,data['clips'],info
