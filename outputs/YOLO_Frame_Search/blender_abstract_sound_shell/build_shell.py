"""Draft a film-driven, porous wire shell around the existing narrative rooms."""
import ast
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

OUT = Path(__file__).resolve().parent
APP = OUT.parent
HYBRID = "--hybrid" in sys.argv
ALONG_ROUTE = HYBRID or "--along-route" in sys.argv
DATA = json.loads((APP/'data/screenplay/audio/sound_facade_trial.json').read_text())
bands = DATA['bands']
scene = bpy.data.scenes['01 · Event-driven architecture']
scene.name = '01 · Abstract sound shell'
bpy.context.window.scene = scene

def material(name, rgb, flat=False):
    mat=bpy.data.materials.new(name)
    mat.diffuse_color=(*rgb,1)
    mat.use_nodes=True
    if flat:
        tree=mat.node_tree
        tree.nodes.clear()
        emission=tree.nodes.new('ShaderNodeEmission')
        emission.inputs['Color'].default_value=(*rgb,1)
        tree.links.new(emission.outputs[0],tree.nodes.new('ShaderNodeOutputMaterial').inputs['Surface'])
    else:
        shader=mat.node_tree.nodes.get('Principled BSDF')
        shader.inputs['Base Color'].default_value=(*rgb,1)
        shader.inputs['Roughness'].default_value=.85
    return mat

def group(name):
    col=bpy.data.collections.new(name)
    scene.collection.children.link(col)
    return col

interior_mat=material('Interior · chalk',(.78,.78,.77))
inside=group('Interior · Existing narrative architecture')
# Bring over the same primary additions used by the web model.
tree=ast.parse((APP/'scripts/export_narrative_space.py').read_text())
walls=next(ast.literal_eval(node.value) for node in tree.body if isinstance(node,ast.Assign)
           and any(isinstance(t,ast.Name) and t.id=='walls' for t in node.targets))
main=json.loads((APP/'blender_event_architecture_expanded/Expanded_Event_Evidence.json').read_text())['events']
for e in main:
    x,y,z=e['position']
    for i,(a,b,h) in enumerate(walls[e['number']],1):
        dx,dy=b[0]-a[0],b[1]-a[1]
        bpy.ops.mesh.primitive_cube_add(size=1,location=(x+(a[0]+b[0])/2,y+(a[1]+b[1])/2,z+h/2))
        obj=bpy.context.object
        obj.name=f"Main {e['number']:02} · Screen {i}"
        obj.scale=(math.hypot(dx,dy),.14,h)
        obj.rotation_euler.z=math.atan2(dy,dx)
        for owner in list(obj.users_collection):owner.objects.unlink(obj)
        inside.objects.link(obj)
        obj.data.materials.append(interior_mat)

for obj in list(scene.objects):
    if obj.type in {'LIGHT','CURVE','FONT'}:
        obj.hide_render=True
        obj.hide_set(True)
        continue
    if obj.type!='MESH':
        continue
    # Keep the large original plinth out of the drawing so the shell reads as
    # a volume. Other rooms and spans remain visible as a pale spatial datum.
    if obj.name=='Ground datum':
        obj.hide_render=True
        obj.hide_set(True)
    if not obj.material_slots:obj.data.materials.append(interior_mat)
    for slot in obj.material_slots:
        slot.link='OBJECT'
        slot.material=interior_mat

layers=group('Sound shell · Open folds' if HYBRID else 'Sound shell · Three mesh surfaces')
graphs=group('Draft guides · Hidden')
graphs.hide_render=True
graphs.hide_viewport=True
primary=material('Wire · warm graphite',(.064,.054,.046),True)
secondary=material('Wire · mineral grey',(.146,.154,.149),True)
echo=material('Wire · pale zinc',(.25,.242,.22),True)

def smooth_sample(u,k):
    f=(u%1.0)*len(bands)
    i=int(f)
    return (1-f%1)*bands[i][k]+(f%1)*bands[(i+1)%len(bands)][k]

# Smoothed values remain in the shared story order. Folds have a wider temporal
# support than local deflections so the geometry is readable at the whole-building scale.
def amp(u,width=.028,k=0):
    return sum(smooth_sample(u+i*width/3,k)*w for i,w in zip(range(-3,4),(1,2,3,4,3,2,1)))/16

def phase(u):
    return 2*math.pi*u-math.pi*.56

def base_point(u,v):
    a=phase(u)
    profile=amp(u)
    rh=amp(u,.017,1)
    roll=math.sin(math.pi*v)
    bend=.57*math.sin(3*a+.8)+.31*math.cos(5*a-.4)
    crown=max(0,(v-.49)/.51)
    tuck=math.sin(crown*math.pi/2)**1.65
    swell=1+(.11*(profile-.47)+.052*bend)*roll+.05*bend*(1-v)
    sway=.92*math.sin(a+1.06)*roll
    rx=(17.2-7.4*tuck)*swell
    ry=(13.7-5.6*tuck)*swell
    exponent=.69+.14*math.sin(2*a-.4)*roll
    cx,cy=math.cos(a),math.sin(a)
    x=math.copysign(abs(cx)**exponent,cx)*rx + sway-.48*v
    y=math.copysign(abs(cy)**exponent,cy)*ry + .58*math.cos(2*a-.25)*roll
    z=.51+v*(9.6+3.3*(profile-.37)+1.34*bend)
    z+=.48*roll*math.sin(4*a+2.2*v)+.25*rh*math.sin(9*a)*roll
    return Vector((x,y,z))

candidates=sorted(DATA['hits'],key=lambda h:h['strength'],reverse=True)
voids=[(.965,.19,.041,.27),(.19,.45,.041,.24),(.66,.56,.060,.22),(.42,.25,.029,.23)]
for hit in candidates:
    u=hit['fraction']
    if all(min(abs(u-a),1-abs(u-a))>r+.070 for a,_,r,_ in voids):
        voids.append((u,.51+.05*math.sin(u*14),.018+.012*hit['strength'],.116))
    if len(voids)>=8:break

def is_open(u,v):
    for a,b,r,s in voids:
        du=(u-a+.5)%1-.5
        ripple=1+.16*math.sin(13*v+47*a)
        if (du/(r*ripple))**2+((v-b)/s)**2<1:return True
    return False

def samples(a,b,n):
    # Arc sampling density tracks the original mix's rate of change.
    step=(b-a)/n
    values=[a]
    for i in range(n*2):
        x=values[-1]
        if x>=b-.6*step:break
        values.append(min(b,x+step*(1.19-.44*amp(x,.012,1))))
    if values[-1]<b-1e-6:values.append(b)
    return values

def cage(name, us, vs, coordinate, hole, mat, radius):
    verts=[coordinate(u,v) for u in us for v in vs]
    nv=len(vs)
    faces=[]
    for i,(a,b) in enumerate(zip(us,us[1:])):
        for j,(low,high) in enumerate(zip(vs,vs[1:])):
            if not hole((a+b)*.5,(low+high)*.5):
                k=i*nv+j
                faces.append((k,k+nv,k+nv+1,k+1))
    mesh=bpy.data.meshes.new(name+' surface')
    mesh.from_pydata(verts,[],faces)
    mesh.update()
    model=bpy.data.objects.new(name+' · Editable surface',mesh)
    graphs.objects.link(model)
    lines=bpy.data.curves.new(name,'CURVE')
    lines.dimensions='3D'
    lines.bevel_depth=radius
    lines.bevel_resolution=0
    lines.resolution_u=1
    lines.materials.append(mat)
    for edge in mesh.edges:
        a,b=edge.vertices
        s=lines.splines.new('POLY')
        s.points.add(1)
        s.points[0].co=(*verts[a],1)
        s.points[1].co=(*verts[b],1)
    obj=bpy.data.objects.new(name,lines)
    layers.objects.link(obj)
    obj['Source']='Full original film mix, ordered by story chronology.'
    obj['Mesh faces']=len(faces)
    return obj

if ALONG_ROUTE:
    sys.path.insert(0,str(OUT))
    import route_shell
    route_shell.build(scene,main,DATA,amp,cage,(primary,secondary,echo),hybrid=HYBRID)
    if HYBRID:
        # A pair of perimeter fragments set back from the interior wraps.
        # Their ends curl upward and leave the front and two corners open.
        for i,(start,stop,base) in enumerate(((.235,.380,.25),(.510,.755,.19)),5):
            def outer(u,v):
                end=math.sin(math.pi*(u-start)/(stop-start))
                cross=base+.12*(1-end)+v*(.44+.17*end)
                return base_point(u,cross)+Vector((0,0,.42+1.02*(1-end)))
            cage(f'{i:02} · Outer sweep',samples(start,stop,35),[j/18 for j in range(19)],
                 outer,lambda u,v:is_open(u,base+v*.58),secondary if i==5 else echo,.011)
        scene['Outer sweeps']=2
else:
    cage('01 · Full sound envelope',samples(0,1,128),[i/27 for i in range(28)],
         base_point,is_open,primary,.013)

    def fold(u,v):
        t=(u-.64)/.36
        x=base_point(u,v*.83+.07)
        lift=(math.sin(math.pi*t)**.55)
        a=phase(u)
        return x+Vector((math.cos(a)*(1.05+lift*1.6),
                         math.sin(a)*(1.05+lift*1.2),(-.36+1.7*v)*lift))
    cage('02 · Detached fold',samples(.64,1,48),[i/21 for i in range(22)],
         fold,lambda u,v:is_open(u,v*.83+.07) or (v>.66 and u<.692),secondary,.012)

    def inner(u,v):
        t=(u-.18)/.42
        x=base_point(u,v*.81+.14)
        lift=math.sin(math.pi*t)**.65
        a=phase(u)
        return x+Vector((-math.cos(a)*.62*lift,-math.sin(a)*1.44*lift,.95*lift-.32))
    cage('03 · Fold under the crown',samples(.18,.60,55),[i/18 for i in range(19)],
         inner,lambda u,v:is_open(u,v*.81+.14) or (u>.563 and v<.22),echo,.011)

world=bpy.data.worlds.new('Paper white')
world.use_nodes=True
world.node_tree.nodes.get('Background').inputs[0].default_value=(.96,.96,.96,1)
world.node_tree.nodes.get('Background').inputs[1].default_value=.85
scene.world=world
scene.view_settings.view_transform='Standard'
scene.render.engine='CYCLES'
scene.cycles.device='CPU'
scene.cycles.samples=16
scene.cycles.use_denoising=True
scene.render.film_transparent=False
scene.render.resolution_percentage=100
scene.render.image_settings.file_format='PNG'
scene['Sound envelope']='Original film mix. Amplitude shifts crest and radius; spectral change varies grid spacing.'
scene['Openings']='Sound peaks and large passages interrupt the mesh.'
if ALONG_ROUTE:
    scene.name='01 · Open sound shell' if HYBRID else '01 · Route-wrapped sound shell'
scene['Deployment']='Standalone review draft'
def camera(name,loc,target,scale):
    data=bpy.data.cameras.new(name)
    data.type='ORTHO'
    data.ortho_scale=scale
    ob=bpy.data.objects.new(name,data)
    scene.collection.objects.link(ob)
    ob.location=loc
    ob.rotation_euler=(Vector(target)-Vector(loc)).to_track_quat('-Z','Y').to_euler()
    return ob

overall=camera('01 · Whole envelope',(35,-45,40),(0,-.8,3.75),41 if HYBRID else 38.5 if ALONG_ROUTE else 46.5)
detail=camera('02 · Mesh and openings',(27,-41,23),(4,-4,4.0),24 if ALONG_ROUTE else 29)
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type=='VIEW_3D':
            area.spaces.active.region_3d.view_perspective='CAMERA'
scene.camera=overall
scene.render.resolution_x,scene.render.resolution_y=1480,1040
prefix='Open_Shell' if HYBRID else 'Route_Shell' if ALONG_ROUTE else 'Sound_Shell'
scene.render.filepath=str(OUT/(prefix+'_Overview.png'))
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(OUT/('Open_Sound_Shell_Draft.blend' if HYBRID else 'Route_Wrapped_Sound_Shell.blend' if ALONG_ROUTE else 'Abstract_Sound_Shell_Draft.blend')))
print(f'Actual wire geometry: {len(layers.objects)} surfaces; {scene.get("Shell openings",len(voids))} apertures in the primary surface.',flush=True)
bpy.ops.render.render(write_still=True)
scene.camera=detail
scene.render.resolution_x,scene.render.resolution_y=1240,940
scene.render.filepath=str(OUT/(prefix+'_Detail.png'))
bpy.ops.render.render(write_still=True)
