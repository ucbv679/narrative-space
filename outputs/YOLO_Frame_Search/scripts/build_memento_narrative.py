"""Build the Memento architectural model and its monochrome views."""
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector

APP = Path(__file__).resolve().parents[1]
OUTPUT = APP / 'blender_memento_narrative'
STUDY = json.loads((APP / 'data/film_projects/memento/architecture-events-draft.json').read_text())
EVENTS = {event['id']: event for event in STUDY['events']}

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.name = 'MEMENTO | Narrative Architecture'
scene.unit_settings.system = 'METRIC'


def collection(name):
    group = bpy.data.collections.new(name)
    scene.collection.children.link(group)
    return group


def material(name, value, grain=0):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (value, value, value, 1)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    shader = nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = mat.diffuse_color
    shader.inputs['Roughness'].default_value = .78
    if grain:
        noise = nodes.new('ShaderNodeTexNoise')
        noise.inputs['Scale'].default_value = 5.8
        noise.inputs['Detail'].default_value = 3
        bump = nodes.new('ShaderNodeBump')
        bump.inputs['Strength'].default_value = grain
        bump.inputs['Distance'].default_value = .055
        mat.node_tree.links.new(noise.outputs['Fac'], bump.inputs['Height'])
        mat.node_tree.links.new(bump.outputs['Normal'], shader.inputs['Normal'])
    return mat


chalk = material('Cast white concrete', .72, .18)
warm = material('Pale aggregate', .47, .20)
dark = material('Graphite concrete', .062, .18)
asphalt = material('Ground / charcoal', .036, .12)
silver = material('Lettering / silver', .9)
ink = material('Lettering / ink', .019)
site = collection('Site and archive cut')
north = collection('Black-and-white | forward sequence')
south = collection('Color | reverse-ordered sequences')
hinges = collection('Development, testimony and decision')
memories = collection('Sammy | disputed memory branch')
routes = collection('The main story route')
diagram = collection('Screening sequence | optional diagram')
labels = collection('Event numbers and evidence')
studio = collection('Cameras and light')
event_groups = {'bw': north, 'color': south, 'hinge': hinges, 'memory': memories}


def mesh(group, name, vertices, faces, mat, bevel=.04):
    data = bpy.data.meshes.new(name)
    data.from_pydata(vertices, [], faces)
    data.update()
    obj = bpy.data.objects.new(name, data)
    group.objects.link(obj)
    data.materials.append(mat)
    if bevel:
        edges = obj.modifiers.new('Soft cast edge', 'BEVEL')
        edges.width = bevel
        edges.segments = 2
        obj.modifiers.new('Weighted normals', 'WEIGHTED_NORMAL')
    return obj


def block(group, name, x, y, z, width, depth, height, mat, angle=0):
    a, b, c = width / 2, depth / 2, height / 2
    obj = mesh(group, name,
               [(-a,-b,-c),(a,-b,-c),(a,b,-c),(-a,b,-c),
                (-a,-b,c),(a,-b,c),(a,b,c),(-a,b,c)],
               [(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)], mat)
    obj.location = x, y, z + c
    obj.rotation_euler.z = angle
    return obj


def slab(group, name, x, y, z, w, d, mat, h=.40):
    return block(group, name, x,y,z-h,w,d,h,mat)


def deck(group, name, points, width, depth, mat):
    """Extrude a walkable polyline in section, joining corners without overlaps."""
    tangents = [(Vector(b[:2]) - Vector(a[:2])).normalized() for a,b in zip(points, points[1:])]
    perpendiculars = [Vector((-t.y, t.x)) for t in tangents]
    verts, faces = [], [(0,1,3,2)]
    for i,(x,y,z) in enumerate(points):
        prev, following = perpendiculars[max(0,i-1)], perpendiculars[min(i,len(perpendiculars)-1)]
        cross = (prev + following).normalized()
        reach = cross * (width / 2 / max(.55, cross.dot(following)))
        lx,ly,rx,ry = x+reach.x,y+reach.y,x-reach.x,y-reach.y
        top = z - .052
        verts.extend([(lx,ly,top),(rx,ry,top),(lx,ly,top-depth),(rx,ry,top-depth)])
        if i:
            a = (i-1)*4
            faces.extend([(a+1,a,a+4,a+5),(a+2,a+3,a+7,a+6),
                          (a,a+2,a+6,a+4),(a+3,a+1,a+5,a+7)])
    j = len(verts)-4
    faces.append((j,j+2,j+3,j+1))
    return mesh(group,name,verts,faces,mat,.035)


def type_on(group, text, x, y, z, size=.65, mat=silver, center=False):
    font = bpy.data.curves.new(text, 'FONT')
    font.body = text
    font.size = size
    font.align_x = 'CENTER' if center else 'LEFT'
    font.space_character = 1.12
    obj = bpy.data.objects.new(text, font)
    group.objects.link(obj)
    obj.location = (x,y,z)
    font.materials.append(mat)
    return obj


def stroke(group, name, points, radius, mat):
    data = bpy.data.curves.new(name, 'CURVE')
    data.dimensions = '3D'
    data.bevel_resolution = 1
    data.bevel_depth = radius
    line = data.splines.new('POLY')
    line.points.add(len(points)-1)
    for p,xyz in zip(line.points, points, strict=True):
        p.co = (*xyz,1)
    obj = bpy.data.objects.new(name,data)
    group.objects.link(obj)
    data.materials.append(mat)
    return obj


def at(code, dx=0, dy=0, dz=0):
    x,y,z = EVENTS[code]['position']
    return x+dx,y+dy,z+dz


# The earlier recollection sits in a recessed cut, below both main sequences.
slab(site, 'Continuous charcoal datum', 0,0,-2.25,82,47,asphalt,.64)
slab(site, 'Main land behind the archive', 0,6.8,-.43,82,33.4,asphalt,1.82)
slab(site, 'South side of the cut', 25.2,-16.6,-.43,31.6,13.4,asphalt,1.82)
slab(site, 'Front registration strip', -15.4,-21.8,-.43,49.6,3.2,asphalt,1.82)
slab(site, 'West end of the cut', -37.6,-15,-.43,6.8,10.5,asphalt,1.82)
type_on(labels,'M E M E N T O',-38,-22.75,-.397,1.42)
type_on(labels,'NARRATIVE ARCHITECTURE',-25,-22.61,-.397,.56)
type_on(labels,'THE CUT   /   DISPUTED RECOLLECTION',-32.4,-18.8,-2.194,.57)

# Graduated guide lines are engraved into the datum in the physical model.
for xpos in range(-38,40,2):
    depth = .78 if xpos % 10 == 2 else .29
    slab(site,'Datum graduation',xpos,21.78,-.400,.045,depth,warm,.025)

for row in STUDY['events']:
    code = row['id']
    group = event_groups[row['lane']]
    x,y,z = row['position']
    form = row['form']
    is_memory = row['lane'] == 'memory'
    is_dark = row['lane'] == 'bw'
    mat = warm if is_dark else chalk
    floor = dark if is_dark else (warm if is_memory else chalk)
    widths = {'room':6.8,'cut':6.2,'pair':5.7,'slot':6.5,'fork':6.1,'record':5.5,'hinge':7.0,'archive':5.2}
    w = widths[form]

    def part(name, dx,dy,dz,width,depth,height,paint=mat,angle=0):
        return block(group,f'{code} | {name}',x+dx,y+dy,z+dz,width,depth,height,paint,angle)

    slab(group,f'{code} | Event platform',x,y,z,w,4.6,floor,.5)
    if not is_memory:
        support_height = z+.43-.52
        for offset in (-1.9,1.9):
            if code == 'J01':
                continue
            pier = abs(offset) + .35
            block(group,f'{code} | Recessed pier',x+offset,y+.2,-.43,.44,pier,support_height,dark)
    if form == 'room':
        tall = 3.3 + .24*int(code[-1])
        for depth in (-.68,1.25):
            part('Repeated portal jamb',-2.2,depth,0,.35,.49,tall-.4)
            part('Repeated portal jamb',2.1,depth,0,.43,.49,tall-.4)
            part('Repeated portal head',-.04,depth,tall-.4,4.72,.49,.4,chalk)
        part('Phone slot lower panel',-.6,1.84,0,3.0,.24,1.36,dark)
        part('Phone slot upper panel',-.6,1.84,1.64,3.0,.24,tall-1.64,dark)
        part('Deep side fin',2.9,.72,0,.26,2.3,tall-.35,warm)
    elif form == 'cut':
        part('Approach wall',-1.85,.05,0,.34,3.7,3.45,warm,-.28)
        part('Offset termination wall',1.74,.23,0,.38,3.98,4.0,mat,.23)
        part('Interrupted ceiling',.94,1.05,3.41,2.2,1.45,.29,mat,.23)
        for i in range(5):
            part('Narrow aperture fin',2.45,1.72-i*.55,0,.14,.18,2.5,warm)
    elif form == 'pair':
        part('Offset screen A',-1.23,.43,0,.34,2.65,2.95,mat,-.20)
        part('Offset screen B',1.27,-.58,0,.34,2.5,3.45,warm,.18)
        part('Witness recess A',-1.72,1.44,0,2.28,.26,2.55,mat)
        part('Witness recess B',1.72,-1.6,0,2.16,.26,2.25,mat)
        part('Seat / evidence shelf',.16,1.35,0,1.65,.5,.42,dark)
    elif form == 'slot':
        part('Counter',-.42,.54,0,4.6,.55,1.04,warm)
        for segment, height in ((-2.37,3.47),(2.48,3.86)):
            part('Exchange wall',segment,1.03,0,1.26,.36,height,mat)
        part('Sight-slot sill',.06,1.03,0,3.62,.32,1.37,mat)
        part('Sight-slot lintel',.06,1.03,1.89,3.62,.32,1.9,mat)
        for dx in (-2.8,2.7):
            part('Return panel',dx,1.52,0,.22,1.46,2.8,warm)
    elif form == 'fork':
        for n in range(3):
            part('Offset barrier',-1.96+n*1.81,.87-n*.6,0,.37,2.66,2.3+n*.53,mat,.26)
            part('Recessed threshold',-2+n*1.84,-1.68,.01,.06,.85,.045,ink)
        part('Return landing',2.63,1.58,-.12,1.2,1.3,.12,warm)
    elif form == 'record':
        for n in range(4):
            part('Inscribed concrete leaf',-2.1+n*1.24,1.04,0,.2,1.95,2.25+n*.63,mat,.12)
            part('Recessed dark register',-2.04+n*1.24,-.025,.96,.115,.055,.75,ink,.12)
        part('Recording bench',.1,-.42,0,3.85,.52,.75,warm)
    elif form == 'archive':
        for n in range(3):
            part('Interrupted evidence partition',-1.73+n*1.63,.54,0,.19,2.8,1.36+n*.33,warm,.12)
            part('Archive lintel',-1.73+n*1.63,1.75,1.36+n*.33,.27,.38,.16,chalk,.12)
    else:
        # Two tall cast shells frame an open slot across the point of development.
        for side in (-1,1):
            part('Spanning buttress',side*2.58,0,-5.9,.56,3.34,12.0,chalk)
            part('Head of light slot',side*1.93,.15,5.72,1.85,3.34,.35,mat)
            part('Lateral fin',side*3.14,.59,0,.18,2.92,5.3,warm)
        part('Raised bottom of light slot',0,.05,.03,.52,3.83,.17,ink)
        part('Floating transverse plate',-.13,.2,4.35,5.27,.22,.45,warm)
        for i in range(7):
            part('Development gauge',-.99+i*.31,1.97,0,.072,.12,.28+.27*i,warm)
    marker = bpy.data.objects.new(f'{code} | Film evidence', None)
    labels.objects.link(marker)
    marker.location = x,y,z+.17
    marker.hide_set(True)
    for key in ('title','location','spatial_action','summary','film_time','screen_order','lane'):
        marker[key] = row[key]
    if row['story_order']:
        marker['story_order'] = row['story_order']
    marker['frames'] = ', '.join(str(frame['frame_id']) for frame in row['evidence'])
    tag_x, tag_y = x, y-1.73
    if code == 'J01':
        tag_x, tag_y = x+1.75, y-2.68
        slab(group,'J01 | Inscribed landing edge',tag_x,tag_y+.12,z,1.74,.95,chalk,.24)
    type_on(labels,code,tag_x,tag_y,z+.035,.65,silver if is_dark else ink,center=True)

# The main story is traversable as a series of slabs and ramps.
bends = {
    ('B01','B02'):[(-29,10,1.94)],
    ('B02','B03'):[(-21,8,3.12),(-20,12,3.50)],
    ('B03','B04'):[(-14,13,4.45),(-13,9,4.92)],
    ('B04','B05'):[(-6.8,8.2,5.66),(-5.3,6.2,6.13)],
    ('B05','J01'):[(-4.3,2.0,6.61)],
    ('J02','J03'):[(-2.2,-4.4,6.60),(-4.3,-2.0,6.67),(-3.8,2.1,6.76),(-.7,5.2,6.85)],
    ('C02','C03'):[(14,8,5.40),(11,6.2,5.17),(11,.6,4.93)],
    ('C05','C06'):[(23,-4,3.65),(23,1,3.89),(21,4,4.00)],
    ('C06','C07'):[(17,7.9,4.15),(19,10.2,4.35)],
    ('C07','C08'):[(27,12,4.16),(28,10,3.53)],
    ('C08','C09'):[(36,8,2.76),(37,4.3,2.52),(36,-2.5,1.96)],
}
for left,right in zip(STUDY['story_path'],STUDY['story_path'][1:]):
    a,b = EVENTS[left],EVENTS[right]
    bridge = [at(left),*bends.get((left,right),[]),at(right)]
    mat = warm if a['lane'] in {'bw','hinge'} else chalk
    deck(routes,f'{left} to {right} | In-story route',bridge,1.13,.23,mat)
for left,right in zip(('S01','S02'),('S02','S03')):
    deck(memories,f'{left} to {right} | Recollection', [at(left),at(right)], .83, .16, warm)
deck(memories,'Incomplete link up to the story', [at('S03'),(-7,-8,-.62),(-7,-5.8,.35)], 1.02,.18,warm)

# Alternate screening direction is an optional dashed overlay, at the top of the datum.
for first,second in zip(STUDY['screen_path'],STUDY['screen_path'][1:]):
    a,b = Vector(at(first,dz=4.4)),Vector(at(second,dz=4.4))
    count = max(4,int((b-a).length / .91))
    for index in range(count):
        stroke(diagram,'Screening order', [a.lerp(b,index/count),a.lerp(b,(index+.47)/count)],.036,ink)
diagram.hide_render = '--screening' not in sys.argv
diagram.hide_viewport = diagram.hide_render


def camera(name, where, target, scale):
    data = bpy.data.cameras.new(name)
    data.type = 'ORTHO'
    data.ortho_scale = scale
    data.clip_end = 400
    obj = bpy.data.objects.new(name,data)
    studio.objects.link(obj)
    obj.location = where
    obj.rotation_euler = (Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()
    return obj


world = bpy.data.worlds.new('Grey architectural studio')
scene.world = world
world.use_nodes = True
world.node_tree.nodes.get('Background').inputs[0].default_value = (.32,.32,.32,1)
world.node_tree.nodes.get('Background').inputs[1].default_value = .62
sun = bpy.data.lights.new('Directional studio light','SUN')
sun.energy = 2.4
sun.angle = math.radians(6.5)
light = bpy.data.objects.new('Directional studio light',sun)
studio.objects.link(light)
light.rotation_euler = Vector((.52,.36,-.72)).to_track_quat('-Z','Y').to_euler()

views = [
    ('Axonometric',camera('01 | Axonometric',(39,-88,61),(0,0,2.8),104),(1600,1080)),
    ('Plan',camera('02 | Plan',(0,0,118),(0,0,0),88),(1580,990)),
    ('Development',camera('03 | Development hinge',(18,-38,26),(0,1,6.0),30),(1280,960)),
]
scene.render.engine = 'CYCLES'
scene.cycles.samples = 12
scene.cycles.use_denoising = True
scene.render.threads_mode = 'FIXED'
scene.render.threads = 7
scene.render.film_transparent = True
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGBA'
scene.view_settings.view_transform = 'AgX'
scene.camera = views[0][1]
scene.render.resolution_x,scene.render.resolution_y = views[0][2]
scene.render.filepath = '//Memento_Axonometric.png'
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type == 'VIEW_3D':
            area.spaces.active.region_3d.view_perspective = 'CAMERA'
            area.spaces.active.overlay.show_overlays = False

assert len(EVENTS) == 20
assert all(scene.objects.get(code+' | Film evidence') for code in EVENTS)
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str(OUTPUT/'Memento_Narrative.blend'))
for name,view,size in views:
    if name == 'Plan':
        light.rotation_euler = Vector((.18,.19,-.95)).to_track_quat('-Z','Y').to_euler()
    elif name == 'Development':
        light.rotation_euler = Vector((.52,.36,-.72)).to_track_quat('-Z','Y').to_euler()
    scene.camera = view
    scene.render.resolution_x,scene.render.resolution_y = size
    scene.render.filepath = '//Memento_'+name+'.png'
    bpy.ops.render.render(write_still=True)
