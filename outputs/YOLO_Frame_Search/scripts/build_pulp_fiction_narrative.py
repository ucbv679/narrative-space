"""Build the Pulp Fiction architectural study and its three presentation views."""
import bpy
import json
import math
from pathlib import Path
from mathutils import Vector

app = Path(__file__).resolve().parents[1]
output = app / 'blender_pulp_fiction_narrative'
output.mkdir(exist_ok=True)
events = json.loads((app / 'data/film_projects/pulp-fiction/architecture-events-draft.json').read_text())['events']

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.name = 'Pulp Fiction | Narrative architecture'
scene.unit_settings.system = 'METRIC'


def collection(name, parent=None):
    col = bpy.data.collections.new(name)
    (parent or scene.collection).children.link(col)
    return col


def material(name, tone, roughness=.74, alpha=1):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (tone, tone, tone, alpha)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = (tone, tone, tone, 1)
    shader.inputs['Roughness'].default_value = roughness
    if alpha < 1:
        nodes = mat.node_tree.nodes
        mix = nodes.new('ShaderNodeMixShader')
        mix.inputs[0].default_value = alpha
        links = mat.node_tree.links
        links.new(nodes.new('ShaderNodeBsdfTransparent').outputs[0], mix.inputs[1])
        links.new(shader.outputs[0], mix.inputs[2])
        links.new(mix.outputs[0], nodes.get('Material Output').inputs['Surface'])
    return mat


plaster = material('Chalk plaster', .70)
ivory = material('Bone plaster', .86)
concrete = material('Warm grey concrete', .36)
graphite = material('Carbon grey', .085)
black = material('Ink', .025)
plinth_mat = material('Graphite site datum', .15)
glass = material('Translucent panels', .62, .2, .21)
frame_mat = material('Exposed steel', .20)
studio = collection('Cameras and lighting')
base = collection('Site datum and structure')
routes = collection('Circulation surfaces')
markers = collection('Event numbers and film evidence')
group_names = [
    'Coffee shop | Shared room', 'Apartment | Two entrances', 'Jules and Vincent | Morning',
    'Vincent and Mia | Night', 'Butch | Gold watch and escape',
]
coffee, apartment, morning, night, butch = (collection(name) for name in group_names)
conceals_plan = []


def mesh(col, name, vertices, faces, mat, edge=.022):
    data = bpy.data.meshes.new(name)
    data.from_pydata(vertices, [], faces)
    data.update()
    obj = bpy.data.objects.new(name, data)
    col.objects.link(obj)
    obj.data.materials.append(mat)
    if edge:
        bevel = obj.modifiers.new('Cast edges', 'BEVEL')
        bevel.width = edge
        bevel.segments = 2
        obj.modifiers.new('Weighted normals', 'WEIGHTED_NORMAL')
    return obj


def box(col, name, x, y, z, dx, dy, dz, mat=plaster, edge=.027):
    a, b, c = dx / 2, dy / 2, dz / 2
    obj = mesh(col, name,
               [(-a,-b,-c),(a,-b,-c),(a,b,-c),(-a,b,-c),(-a,-b,c),(a,-b,c),(a,b,c),(-a,b,c)],
               [(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)], mat, edge)
    obj.location = (x, y, z)
    return obj


def slab(col, name, x, y, z, dx, dy, mat=ivory, depth=.35):
    return box(col, name, x, y, z - depth/2, dx, dy, depth, mat)


def wall(col, name, x, y, z, dx, dy, height, mat=plaster):
    return box(col, name, x, y, z + height/2, dx, dy, height, mat)


def deck(col, name, x, y, z, dx, dy, mat=ivory):
    bottom = -2.3 if name == 'Pawnshop court' else -1.35
    height = z - .35 - bottom
    if height > .12:
        wall(base, name+' | inset podium', x, y, bottom, dx*.62, dy*.57, height, concrete)
    return slab(col, name, x, y, z, dx, dy, mat)


def roof(col, name, x, y, z, dx, dy, mat=graphite, depth=.22):
    obj = slab(col, name, x, y, z, dx, dy, mat, depth)
    conceals_plan.append(obj)
    return obj


def ribbon(name, points, width, mat=plaster, depth=.28):
    coords = [Vector(point) for point in points]
    perpendiculars = [Vector((a.y-b.y, b.x-a.x)).normalized() for a, b in zip(coords, coords[1:])]
    vertices = []
    for i, (x, y, z) in enumerate(coords):
        previous = perpendiculars[max(0, i-1)]
        following = perpendiculars[min(i, len(perpendiculars)-1)]
        bisector = (previous+following).normalized()
        offset = bisector * (width/2 / max(.64, bisector.dot(following)))
        z += .034
        vertices.extend([(x+offset.x,y+offset.y,z), (x-offset.x,y-offset.y,z),
                         (x+offset.x,y+offset.y,z-depth), (x-offset.x,y-offset.y,z-depth)])
    faces = [(2,3,1,0)]
    for i in range(0,len(vertices)-4,4):
        faces.extend([(i,i+1,i+5,i+4),(i+3,i+2,i+6,i+7),
                      (i+2,i,i+4,i+6),(i+1,i+3,i+7,i+5)])
    k = len(vertices)-4
    faces.append((k,k+1,k+3,k+2))
    return mesh(routes, name, vertices, faces, mat, .017)


def steps(name, start, end, width, count, mat=concrete):
    x, y, z = start
    ex, ey, ez = end
    run = math.hypot(ex-x, ey-y)
    angle = math.atan2(ey-y, ex-x)
    for i in range(count):
        t = (i+.5) / count
        top = z + (ez-z)*(i+1)/count
        tread = slab(routes,name, x+(ex-x)*t, y+(ey-y)*t, top, run/count+.055, width, mat, .45)
        tread.rotation_euler.z = angle


def text(name, value, xyz, size, mat, align='CENTER'):
    data = bpy.data.curves.new(name,'FONT')
    data.body, data.size, data.align_x = value, size, align
    obj = bpy.data.objects.new(name,data)
    markers.objects.link(obj)
    obj.location = xyz
    data.materials.append(mat)
    return obj


# Lower court cuts into the site. Two slabs bridge above it without blanking its section.
slab(base, 'Site base', 1, -.3, -2.31, 67, 49, plinth_mat, .65)
slab(base, 'Raised northern datum', 0, 11, -1.35, 65, 23, plinth_mat, .96)
slab(base, 'Front and west datum', -13.5, -13, -1.35, 38, 24, plinth_mat, .96)
slab(base, 'Southern edge', 19, -23, -1.35, 27, 3.8, plinth_mat, .96)
slab(base, 'East datum', 27.5, -10, -1.35, 10, 22.5, plinth_mat, .96)
slab(base, 'Joint at court entry', 10, -2.20, -1.35, 14, 7, plinth_mat, .96)

# Coffee shop: the two approaches enter the same room behind opposite ends of a screen.
deck(coffee, 'Shared coffee shop floor', -1, -4.8, 1.10, 14.4, 10.5)
slab(coffee, 'Continuous cross-aisle', -1, -4.15, 1.123, 12.8, 1.90, graphite, .033)
for x in [-5.5, 3.45]:
    for y in [-7.5,-5.95]:
        wall(coffee,'Booth back',x,y,1.1,2.6,.30,1.15,concrete)
        wall(coffee,'Booth bench',x,y+.37,1.1,2.6,.45,.42,ivory)
    wall(coffee,'Table datum',x,-6.56,1.10,1.46,.71,.78,concrete)
for x in [-7.7,-5.7,-3.7,-1.7,.3,2.3,4.3,6.07]:
    wall(coffee,'Facade mullion',x,-9.79,1.10,.115,.16,3.06,frame_mat)
wall(coffee,'South glazing',-.83,-9.79,1.10,13.75,.034,2.93,glass)
roof(coffee,'South facade beam',-.82,-9.78,4.27,14.05,.57,graphite)
wall(coffee,'Rear screen left',-4.75,-1.44,1.10,5.50,.26,3.0,graphite)
wall(coffee,'Rear screen right',3.43,-1.44,1.10,4.04,.26,2.32,plaster)
roof(coffee,'Central lintel',-.86,-1.44,4.26,13.42,.5,graphite)
roof(coffee,'Short canopy over service edge',-.87,-.47,4.31,13.44,1.87,plaster)
for x in [-6.22,-1.65,2.12,5.2]:
    wall(coffee,'Canopy pier',x,.19,1.10,.20,.20,3.0,concrete)
wall(coffee,'Service counter',2.82,-.33,1.10,2.76,.42,1.00,concrete)
wall(coffee,'Exit wall',5.94,-5.72,1.10,.29,2.34,2.86,plaster)
ribbon('Pumpkin and Honey Bunny | west approach',
       [(-15,-10.8,0),(-11.2,-10.8,0),(-9,-8.1,.6),(-7.3,-7.1,1.10),(-6.8,-4.15,1.124)],1.90,concrete)
ribbon('Jules and Vincent | north approach',
       [(-1.5,11,2.4),(-1.5,7.4,2.4),(2.8,4.0,1.85),(1.55,1.05,1.10),
        (.18,-.4,1.10),(.18,-2.52,1.10),(1.6,-4.15,1.125)],1.73,plaster)
ribbon('Shared approach after the robbery',
       [(4.9,-4.15,1.125),(6.1,-4.15,1.1),(8.5,-4.15,1.10),(10,-2,1.45),(10,7.2,2.1)],1.78,plaster)

# One shared apartment chamber and a second route that opens the adjoining compartment.
deck(apartment,'Apartment gangway and chamber',-18,9.35,2.05,12.6,8.4)
wall(apartment,'Deep front wall',-18.65,5.34,2.05,10,.40,3.0,graphite)
wall(apartment,'Apartment enclosure south',-12.11,7.55,2.05,.36,4.17,3.81,plaster)
wall(apartment,'Apartment enclosure north',-12.11,12.28,2.05,.36,.87,3.81,plaster)
wall(apartment,'Back wall left',-22.18,13.38,2.05,3.11,.39,3.63,concrete)
wall(apartment,'Back wall right',-14.9,13.38,2.05,5.37,.39,3.63,plaster)
wall(apartment,'Blind part of the dividing wall',-17.14,8.06,2.05,.38,3.95,3.9,graphite)
wall(apartment,'Blind continuation',-17.14,12.29,2.05,.38,2.02,3.9,graphite)
roof(apartment,'Opening soffit',-17.14,10.5,5.99,1.17,3.1,plaster,.23)
for x in [-22.4,-21.15,-19.9]:
    roof(apartment,'Entry corridor blade',x,7.12,4.48,.33,3.42,plaster,.18)
    wall(apartment,'Entry corridor pier',x,8.64,2.05,.33,.38,2.28,plaster)
slab(apartment,'Revealed side room floor',-19.65,11.36,2.10,4.07,3.43,concrete,.07)
slab(apartment,'Common room band',-14.72,9.96,2.10,3.0,5.98,ivory,.065)
ribbon('Apartment first approach', [(-25,-2.2,.65),(-25,2.0,.65),(-23.8,6.55,2.05),
                                 (-20,6.55,2.055),(-15.7,6.85,2.056)],1.68,plaster)
ribbon('Apartment second entrance', [(-25,.4,.65),(-27,4.7,.42),(-27,13.9,.75),(-24.2,16.0,1.28),
                                    (-19.89,16.0,1.59),(-19.89,12.64,2.106)],1.22,concrete)

# The morning route: vehicle chambers, domestic service run, a final handover.
deck(morning,'Vehicle chamber',-25,-1.6,.65,6,7.2)
for y in [-4.6,-3,-1.4,.2,1.48]:
    wall(morning,'Vehicle baffle',-27.3,y,.65,.24,1.26,1.6,plaster)
    wall(morning,'Vehicle baffle',-22.7,y,.65,.24,1.18,1.6,concrete)
ribbon('Exit from the common room | vehicle', [(-12.5,10.7,2.05),(-9.8,10.7,2.05),
       (-8.3,12.1,2.36),(-8.3,15.0,3.0)],1.4,plaster)
deck(morning,'Jimmie service block',-5.0,16.4,3.0,10.1,7.3)
for i,x in enumerate([-8.8,-7.1,-5.4,-3.7,-2.0,-.3]):
    wall(morning,'Service bay rear',x,18.55,3.0,.25,2.62,3.1 if i<4 else 2.3,plaster)
    wall(morning,'Service bay front',x,14.43,3.0,.25,1.39,2.05,concrete)
roof(morning,'Service canopy',-6.12,18.5,6.20,5.94,2.9,graphite)
ribbon('Service spine to the handover deck',[(-2,16.4,3.01),(1.4,16.4,3.01),(4,17.4,2.4)],1.58,plaster)
deck(morning,'Handover deck',3.70,17.8,2.4,6.2,5.7)
wall(morning,'Handover loading wall',3.67,19.78,2.4,5.48,.27,2.41,concrete)
for x in [1.68,3.52,5.36]:
    wall(morning,'Loading pier',x,18.82,2.4,.30,.45,2.6,plaster)
roof(morning,'Loading canopy',3.74,19.1,5.12,6.0,1.90,plaster)
ribbon('Handover to coffee shop', [(3.8,15.4,2.4),(3.8,13,2.4),(-1.5,13,2.4),(-1.5,10.9,2.4)],1.78,plaster)

# Vincent and Mia: the night route opens into a lit ring and folds back into a tighter house.
deck(night,'Nightclub transaction deck',10.85,10.24,2.1,6.9,6.75)
wall(night,'Club main wall',8.11,10.35,2.1,.32,6.67,3.25,graphite)
wall(night,'Club inner wall',11.8,12.89,2.1,4.44,.33,3.40,concrete)
wall(night,'Club exchange table',11.10,10.42,2.1,2.32,.63,.83,concrete)
roof(night,'Club cantilever',10.12,12.89,5.52,5.42,2.00,graphite)
deck(night,'Lance tight rooms',18.65,14.6,3.35,7.75,7.6)
wall(night,'Lance rear enclosure',18.58,17.95,3.35,7.08,.32,3.25,plaster)
for x,y,dx,dy in [(15.2,14.95,.3,4.40),(17.25,13.24,.30,2.4),(20.3,14.1,.3,4.28),(21.98,15.7,.28,3.2)]:
    wall(night,'Lance offset partition',x,y,3.35,dx,dy,3.2,concrete)
roof(night,'Lance deep entrance lintel',17.65,11.7,5.88,5.08,.72,graphite)
ribbon('Club to first Lance approach',[(13.1,10.25,2.1),(14.3,10.25,2.1),
       (16.55,11.1,3.06),(16.55,12.6,3.355)],1.63,plaster)

deck(night,'Open dance court',25.6,4.74,2.62,10,10.05)
for i in range(9):
    a=math.radians(-15+24*i)
    x,y=25.6+3.82*math.cos(a),4.82+3.77*math.sin(a)
    pier=wall(night,'Dance court screen',x,y,2.62,.26,1.54,2.2+.27*(i%4),ivory if i%2 else concrete)
    pier.rotation_euler.z=a
    seat=wall(night,'Dance court outer tier',25.6+3.04*math.cos(a),4.82+3.03*math.sin(a),
              2.62,.47,1.40,.47,concrete)
    seat.rotation_euler.z=a
slab(night,'Dance floor insert',25.49,4.91,2.642,3.46,3.25,concrete,.032)
deck(night,'Mia residence and turnback',16.25,-.88,.8,7.42,6.64)
wall(night,'Residence screen',16.43,.89,.8,6.86,.37,3.7,graphite)
for x in [13.78,15.19,16.6,18.01]:
    wall(night,'Residence blade',x,-2.4,.8,.22,2.50,2.2,plaster)
roof(night,'Residence porch',16.2,-3.37,3.25,6.99,.71,concrete)
ribbon('Lance to residence',[(19.1,11.13,3.35),(19.1,8.4,3.35),(16.3,5,2.22),
       (16.3,2.15,.8)],1.35,ivory)
ribbon('Residence to dance court',[(18.8,-.65,.8),(21,-.65,.8),(22.2,1.2,1.7),
       (22.65,2.72,2.626)],1.55,plaster)
ribbon('Emergency return',[(19.7,-3.17,.8),(22.35,-2.65,1.15),(23.2,1.3,1.4),
       (23.2,8.2,1.4),(22.25,11.0,2.7),(21.8,12.1,3.356)],1.26,concrete)
for x,y,z in [(19.1,8.4,3.07),(21.8,11.5,2.87),(23.1,5.7,1.1),(16.3,5,1.94),(10,3.0,1.65),
              (-1.5,9.5,2.12),(-9.8,10.5,1.75),(-24.3,4.6,1.04)]:
    wall(base,'Footbridge support',x,y,-1.35,.44,.68,z+1.35,concrete)

# Butch: a low memory chamber, a surface loop and a second decision below it.
deck(butch,'Childhood memory chamber',-20.1,-16.3,-.53,8.6,6.8)
wall(butch,'Memory chamber rear',-20.1,-13.34,-.53,8.14,.37,3.65,graphite)
wall(butch,'Left memory flank',-24.17,-16.42,-.53,.33,5.7,2.18,concrete)
wall(butch,'Right memory flank',-16.1,-15.95,-.53,.33,4.8,2.18,concrete)
slab(butch,'Watch as datum',-20.2,-15.27,.52,1.1,1.12,graphite,1.05)
roof(butch,'Memory clerestory',-20.13,-13.05,3.26,8.19,1.6,plaster)
ribbon('Low route connecting the memory to the arena',
       [(-19.9,-18.9,-.528),(-19.9,-20.7,-.79),(-15.65,-21.2,-1.30),(-12.4,-17.7,-1.31),
        (2.35,-17.7,-1.31),(4.0,-16.1,-.9),(5.0,-14.3,.113)],1.22,concrete)
deck(butch,'Arena and exit',5.38,-12.51,.11,6.35,5.3)
for i in range(6):
    a=math.radians(23+26*i)
    w=wall(butch,'Arena edge',5.38+2.47*math.cos(a),-12.48+2.0*math.sin(a),.11,.26,1.05,
           1.85+.25*(i%3),plaster)
    w.rotation_euler.z=a
deck(butch,'Motel turnback platform',12.9,-11.85,.46,7.5,5.65)
for x in [10.03,12.05,14.07,16.09]:
    wall(butch,'Motel room mooring',x,-10.4,.46,.29,3.25,2.67,concrete)
roof(butch,'Motel interrupted eave',12.99,-9.39,3.23,7.5,2.0,graphite)
ribbon('Boxer leaves arena',[(7.8,-12.51,.11),(8.65,-12.51,.11),(10.1,-12.51,.46)],1.35,plaster)
deck(butch,'Butch dwelling',23.49,-10.78,1.23,7.5,5.5)
wall(butch,'Dwelling northern wall',23.29,-8.28,1.23,6.85,.33,3.36,plaster)
wall(butch,'Bathroom blind side',23.16,-10.07,1.23,.33,2.82,3.36,graphite)
wall(butch,'Kitchen blind side',25.32,-11.91,1.23,.33,2.43,2.48,concrete)
roof(butch,'Dwelling top light',23.29,-8.09,4.72,6.85,1.35,plaster)
ribbon('Gold watch return',[(12.96,-12.9,.465),(17.7,-12.9,.465),
       (19.45,-11.9,1.18),(21.25,-11.9,1.235)],1.6,plaster)
deck(butch,'Street crossing',22.15,-17.51,.15,7.2,5.75)
wall(butch,'Far street wall',23.7,-19.69,.15,3.4,.28,3.23,concrete)
wall(butch,'Street corner',25.10,-18.07,.15,.29,3.5,3.23,graphite)
ribbon('From the dwelling to the street',[(23.5,-12.7,1.234),(23.5,-14.0,1.234),
       (22.75,-15.35,.155),(22.4,-17.1,.156)],1.43,plaster)
deck(butch,'Pawnshop court',11.72,-18.04,-1.9,8.45,7.2,concrete)
for x,y,dx,dy,h in [(7.75,-17.95,.4,6.8,3.9),(15.53,-19.8,.4,2.94,3.65),
                   (15.53,-15.56,.4,1.90,3.02),
                   (11.94,-21.2,7.48,.47,.63),(12.67,-14.76,5.75,.4,2.60)]:
    wall(butch,'Pawnshop retaining wall',x,y,-1.90,dx,dy,h,graphite if y==-21.2 else concrete)
for x in [8.11,9.33,10.55]:
    roof(butch,'Overlook cutaway rib',x,-19.12,2.24,.48,4.65,plaster)
wall(butch,'Interior division',11.9,-18.76,-1.9,.28,2.68,2.63,plaster)
steps('Descent into pawnshop',(18.7,-17.56,.15),(14.62,-17.56,-1.90),1.57,13)
steps('Return via the exit',(9.21,-16.9,-1.90),(9.21,-13.95,.46),1.43,13)
ribbon('Pawnshop exit into motel deck',[(9.21,-13.95,.46),(9.86,-13.35,.46),
       (12.72,-13.35,.466),(14.1,-11.4,.467)],1.43,plaster)
ribbon('Final flight | leave the site',[(14.8,-10.45,.475),(16.8,-8.5,.60),
       (22.4,-6.29,1.00),(28.6,-6.38,1.12),(31.9,-3.35,1.22)],1.49,ivory)

# Each numeric marker is distinct, including the three markers on the same cafe deck.
positions = [
    (-5.91,-7.0,1.105),(-25,-4.1,.655),(-15.72,6.96,2.063),(10.81,8.7,2.106),
    (16.67,12.98,3.359),(25.47,4.45,2.650),(16.58,-3.12,.806),(-20.1,-17.89,-.523),
    (5.38,-13.28,.118),(12.91,-12.23,.472),(23.49,-12.91,1.238),(22.06,-17.79,.161),
    (13.23,-19.95,-1.892),(30.62,-4.77,1.197),(-19.75,11.12,2.108),(-9.54,11.40,2.229),
    (-4.38,16.55,3.02),(3.93,17.39,2.409),(3.65,-6.98,1.109),(-.82,-4.46,1.133),
]
floor_number_positions = {
    'E01':(-6.0,-8.66,1.11),
    'E03':(-14.80,7.15,2.113),
    'E07':(17.55,1.65,.813),
    'E18':(5.47,16.35,2.407),
    'E19':(3.53,-8.66,1.11),
}
for event,(x,y,z) in zip(events,positions,strict=True):
    code=event['id']
    obj=bpy.data.objects.new(code+' | Film evidence',None)
    markers.objects.link(obj)
    obj.location=(x,y,z+.14)
    obj.empty_display_size=.23
    obj.hide_set(True)
    for key in ('film_start','film_end','story_order','location','spatial_action'):
        obj[key]=event[key]
    obj['title']=event['title']
    obj['frames']='; '.join(f"{f['seconds']} s / Frame Index {f['frame_id']}" for f in event['evidence'])
    lx,ly,lz=floor_number_positions.get(code,(x,y,z))
    text('Floor index '+code,code[1:],(lx,ly,lz+.026),.60,ivory if code in {'E13','E15','E20'} else black)
text('Site title','P U L P   F I C T I O N',(-30.1,-22.30,-1.331),.84,ivory,'LEFT')
text('Site subtitle','N A R R A T I V E   S P A C E',(-30.1,-23.45,-1.329),.44,ivory,'LEFT')


def camera(name, eye, target, scale, up='Y'):
    data=bpy.data.cameras.new(name)
    data.type='ORTHO'
    data.ortho_scale=scale
    obj=bpy.data.objects.new(name,data)
    studio.objects.link(obj)
    obj.location=eye
    obj.rotation_euler=(Vector(target)-obj.location).to_track_quat('-Z',up).to_euler()
    return obj


axon=camera('01 · Axonometric',(51,-65,53),(1,-.45,1.3),89.5)
plan=camera('02 · Plan',(1,-.30,86),(1,-.30,0),73.2)
plan.rotation_euler=(0,0,0)
detail=camera('03 · Coffee shop',(12,-24,28),(-.8,-4.48,1.9),22.4)
apartment_view=camera('04 · Apartment reveal',(-33,24,15),(-18.22,9.75,3.28),18.9)

world=bpy.data.worlds.new('Studio bounce')
world.use_nodes=True
world.node_tree.nodes.get('Background').inputs[0].default_value=(.25,.25,.25,1)
world.node_tree.nodes.get('Background').inputs[1].default_value=.66
scene.world=world

sun=bpy.data.lights.new('Raking light','SUN')
sun.energy=2.48
sun.angle=math.radians(5)
light=bpy.data.objects.new('Raking light',sun)
studio.objects.link(light)


def aim_light(direction):
    light.rotation_euler=Vector(direction).to_track_quat('-Z','Y').to_euler()


scene.render.engine='CYCLES'
scene.cycles.samples=18
scene.cycles.use_denoising=True
scene.render.film_transparent=True
scene.render.image_settings.file_format='PNG'
scene.render.image_settings.color_mode='RGBA'
scene.view_settings.view_transform='AgX'
scene.camera=axon
scene.render.resolution_x,scene.render.resolution_y=1740,1140
scene.render.filepath='//Pulp_Fiction_Axonometric.png'
aim_light((.43,.5,-.71))

for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type=='VIEW_3D':
            area.spaces.active.region_3d.view_perspective='CAMERA'
            area.spaces.active.overlay.show_overlays=False

bpy.context.preferences.filepaths.save_version=0
assert len(events)==20 and all(scene.objects.get(event['id']+' | Film evidence') for event in events)
bpy.ops.wm.save_as_mainfile(filepath=str(output/'Pulp_Fiction_Narrative.blend'))


def render(view, filename, size, direction):
    scene.camera=view
    scene.render.resolution_x,scene.render.resolution_y=size
    scene.render.filepath='//Pulp_Fiction_'+filename+'.png'
    aim_light(direction)
    bpy.ops.render.render(write_still=True)


render(axon,'Axonometric',(1740,1140),(.43,.5,-.71))
for obj in conceals_plan:
    obj.hide_render=True
render(plan,'Plan',(1600,1160),(.19,.27,-.93))
for obj in conceals_plan:
    obj.hide_render=False
# The foreground glass remains part of the model, but the presentation view
# opens the facade to show both booths and the common aisle clearly.
scene.objects['South glazing'].hide_render=True
render(detail,'Coffee_Shop',(1360,960),(.38,.52,-.76))
scene.objects['South glazing'].hide_render=False
render(apartment_view,'Apartment_Reveal',(1360,940),(.25,.48,-.84))
