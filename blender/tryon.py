# Blender headless try-on: builds a mannequin from body measurements, drapes the garment
# with a cloth simulation, and renders two images: <out>_look.png and <out>_fit.png.
# Run: blender -b --factory-startup -P tryon.py -- input.json out_prefix
import bpy, bmesh, json, math, sys
from mathutils import Vector

args = sys.argv[sys.argv.index('--') + 1:]
spec = json.load(open(args[0], encoding='utf-8'))
OUT = args[1]
SEGS = 48
cm = lambda v: v / 100.0

H = cm(spec['height'])
body = {k: cm(spec[k]) for k in ('bust', 'waist', 'hips')}
shoulder_w = cm(spec.get('shoulder') or spec['height'] * 0.245)


def ramanujan(a, b):
    return math.pi * (3 * (a + b) - math.sqrt((3 * a + b) * (a + 3 * b)))


def ellipse(circ, ratio):
    """Half-axes (a=width, b=depth) of an ellipse with this circumference and width/depth ratio."""
    b = circ / ramanujan(ratio, 1)
    return ratio * b, b


# Torso profile: (height fraction, circumference, width/depth ratio), bottom to top.
neck = 0.21 * H
TORSO = [
    (0.47, body['hips'] * 0.85, 1.35),
    (0.52, body['hips'], 1.35),
    (0.565, (body['waist'] + body['hips']) / 2, 1.33),
    (0.62, body['waist'], 1.3),
    (0.69, body['waist'] + (body['bust'] - body['waist']) * 0.45, 1.3),
    (0.72, body['bust'], 1.3),
    (0.755, body['bust'] * 0.97, 1.4),
    (0.82, ramanujan(shoulder_w / 2, shoulder_w * 0.28), shoulder_w / 2 / (shoulder_w * 0.28)),
    (0.87, neck * 1.1, 1.05),
    (0.93, neck, 1.0),
]


def body_circ(frac):
    if frac <= TORSO[0][0]:
        return body['hips']  # below the crotch the garment must still clear both legs
    for (f0, c0, _), (f1, c1, _) in zip(TORSO, TORSO[1:]):
        if f0 <= frac <= f1:
            return c0 + (c1 - c0) * (frac - f0) / (f1 - f0)
    return TORSO[-1][1]


def ratio_at(frac):
    for (f0, _, r0), (f1, _, r1) in zip(TORSO, TORSO[1:]):
        if f0 <= frac <= f1:
            return r0 + (r1 - r0) * (frac - f0) / (f1 - f0)
    return 1.35


ANGLES = [2 * math.pi * j / SEGS for j in range(SEGS)]


def add_tube(bm, coord_rings):
    """Closed tube through rings of points (each ring SEGS points)."""
    vr = [[bm.verts.new(p) for p in ring] for ring in coord_rings]
    for r0, r1 in zip(vr, vr[1:]):
        for j in range(SEGS):
            k = (j + 1) % SEGS
            bm.faces.new((r0[j], r0[k], r1[k], r1[j]))
    bm.faces.new(vr[0])
    bm.faces.new(vr[-1])


def ellipse_rings(rings):
    """[(z, a, b, cx)] -> point rings around the vertical axis."""
    return [[(cx + a * math.cos(t), b * math.sin(t), z) for t in ANGLES] for z, a, b, cx in rings]


def axis_rings(base, d, rings):
    """[(t, r)] -> circular point rings along direction d from base."""
    u = d.cross(Vector((0, 1, 0))).normalized()
    v = Vector((0, 1, 0))
    return [[tuple(base + d * t + (u * math.cos(a) + v * math.sin(a)) * r) for a in ANGLES] for t, r in rings]


def to_object(name, bm):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.shade_smooth()
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    return ob


def loft(name, rings):
    bm = bmesh.new()
    add_tube(bm, ellipse_rings(rings))
    return to_object(name, bm)


# Arms in an A-pose so sleeves hang clear of the body.
ARM_ANGLE = math.radians(35)
ARM_LEN = 0.33 * H  # shoulder to wrist
arm_r = lambda c: body['bust'] * c / (2 * math.pi)
ARM = [(-0.03, arm_r(0.2)), (0.0, arm_r(0.32)), (0.45 * ARM_LEN, arm_r(0.25)), (ARM_LEN, arm_r(0.18))]
HAND = [(ARM_LEN, arm_r(0.18)), (ARM_LEN + 0.03 * H, arm_r(0.25)), (ARM_LEN + 0.1 * H, arm_r(0.12))]


def arm_frame(side):
    base = Vector((side * (shoulder_w / 2 - arm_r(0.32) * 0.7), 0, 0.80 * H))
    return base, Vector((side * math.sin(ARM_ANGLE), 0, -math.cos(ARM_ANGLE)))


def arm_radius_at(t):
    for (t0, r0), (t1, r1) in zip(ARM, ARM[1:]):
        if t0 <= t <= t1:
            return r0 + (r1 - r0) * (t - t0) / (t1 - t0)
    return ARM[-1][1] if t > 0 else ARM[1][1]


def material(name, rgb, rough=0.5, sheen=0.0, attr=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes['Principled BSDF']
    p.inputs['Base Color'].default_value = (*rgb, 1)
    p.inputs['Roughness'].default_value = rough
    p.inputs['Sheen Weight'].default_value = sheen
    if attr:
        a = m.node_tree.nodes.new('ShaderNodeAttribute')
        a.attribute_name = attr
        m.node_tree.links.new(a.outputs['Color'], p.inputs['Base Color'])
    return m


def hex_rgb(h):
    h = h.lstrip('#')
    try:
        return tuple((int(h[i:i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4))  # sRGB -> linear
    except ValueError:
        return (0.5, 0.5, 0.5)


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# --- Mannequin -----------------------------------------------------------------------
torso = loft('Torso', [(f * H, *ellipse(c, r), 0) for f, c, r in TORSO])
head = 0.065 * H
bpy.ops.mesh.primitive_uv_sphere_add(radius=head, location=(0, 0, 0.93 * H + head * 0.85), segments=48, ring_count=24)
bpy.ops.object.shade_smooth()
head_ob = bpy.context.object
a_hip = ellipse(body['hips'], 1.35)[0]
thigh_r = body['hips'] * 0.6 / (2 * math.pi)
knee_r = body['hips'] * 0.38 / (2 * math.pi)
legs = []
for side in (-1, 1):
    cx = side * (a_hip - thigh_r * 1.05)
    legs.append(loft('Leg', [
        (0.0, 0.035, 0.035, cx), (0.05 * H, 0.033, 0.033, cx),
        (0.28 * H, knee_r, knee_r, cx), (0.5 * H, thigh_r, thigh_r, cx),
    ]))
arms = []
for side in (-1, 1):
    base, d = arm_frame(side)
    bm = bmesh.new()
    add_tube(bm, axis_rings(base, d, ARM))
    add_tube(bm, axis_rings(base, d, HAND))
    arms.append(to_object('Arm', bm))
skin = material('Mannequin', (0.8, 0.78, 0.75), rough=0.45)
for ob in [torso, head_ob, *legs, *arms]:
    ob.data.materials.append(skin)
    ob.modifiers.new('Collision', 'COLLISION')
    ob.collision.thickness_outer = 0.004

# --- Garment rings -------------------------------------------------------------------
gtype = spec['type']
target = {k: cm(v) for k, v in (spec.get('garment') or {}).items() if v}
status = spec.get('status') or {}
AREA_FRAC = {'bust': 0.72, 'waist': 0.62, 'hips': 0.52}
DEFAULT_EASE = cm(6)

top_frac = {'dress': 0.82, 'top': 0.82, 'jacket': 0.82, 'skirt': 0.62}[gtype]
default_len = {'dress': 0.52 * H, 'top': 0.28 * H, 'jacket': 0.3 * H, 'skirt': 0.33 * H}[gtype]
length = cm(spec['length_cm']) if spec.get('length_cm') else default_len
hem_frac = max(0.03, top_frac - length / H)


def ease_at(frac):
    """Garment ease interpolated between the chart areas (bust/waist/hips)."""
    pts = sorted((AREA_FRAC[k], target.get(k, body[k] + DEFAULT_EASE) - body[k]) for k in AREA_FRAC)
    if frac <= pts[0][0]:
        return pts[0][1]
    if frac >= pts[-1][0]:
        return pts[-1][1]
    for (f0, e0), (f1, e1) in zip(pts, pts[1:]):
        if f0 <= frac <= f1:
            return e0 + (e1 - e0) * (frac - f0) / (f1 - f0)


STATUS_RGB = {'tight': (0.85, 0.08, 0.05), 'ok': (0.1, 0.65, 0.2), 'loose': (0.95, 0.7, 0.05)}


def status_rgb(frac):
    near = min(AREA_FRAC, key=lambda k: abs(AREA_FRAC[k] - frac))
    return STATUS_RGB.get(status.get(near), (0.6, 0.6, 0.6))


# The garment starts as one closed solid (body tube + sleeve tubes), is merged into a single
# surface with a voxel remesh, then cut open at the neck, hem and sleeve ends.
has_sleeves = gtype in ('dress', 'top', 'jacket')
solid_top = 0.87 if has_sleeves else top_frac + 0.03
cut_top = 0.85 * H if has_sleeves else top_frac * H
rings = []
n = max(8, int((solid_top - hem_frac) * H / 0.025))
for i in range(n + 1):
    frac = solid_top - (solid_top - hem_frac + 0.02) * i / n
    bc = body_circ(frac)
    flare = max(0, 0.52 - frac) * H * 0.25  # gentle A-line below the hips
    circ = max(bc + ease_at(frac) + flare, bc + cm(1.0))  # a tight garment still starts outside the body
    if frac > 0.755 or frac >= top_frac - 0.005:
        circ = bc + cm(1.5)  # rests on the shoulders / waistband
    rings.append((frac * H, *ellipse(circ, ratio_at(frac)), 0))

SLEEVE_LEN = {'none': 0.1, 'short': 0.35, 'elbow': 0.5, 'three_quarter': 0.75, 'long': 1.0}
sleeve = spec.get('sleeve') or 'short'
sleeve_t = SLEEVE_LEN.get(sleeve, 0.35) * ARM_LEN
sleeve_ease = cm(1.2) if sleeve in ('long', 'three_quarter') else cm(2.0)

bm = bmesh.new()
add_tube(bm, ellipse_rings(rings))
if has_sleeves:
    for side in (-1, 1):
        base, d = arm_frame(side)
        steps = [-0.06 + (sleeve_t + 0.09) * k / 12 for k in range(13)]
        add_tube(bm, axis_rings(base, d, [(t, arm_radius_at(t) + sleeve_ease) for t in steps]))
solid = to_object('GarmentSolid', bm)
remesh = solid.modifiers.new('Merge', 'REMESH')
remesh.mode, remesh.voxel_size = 'VOXEL', 0.011
me = bpy.data.meshes.new_from_object(solid.evaluated_get(bpy.context.evaluated_depsgraph_get()))
bpy.data.objects.remove(solid)

bm = bmesh.new()
bm.from_mesh(me)


def cut(plane_co, plane_no, geom=None):
    geom = geom if geom is not None else bm.verts[:] + bm.edges[:] + bm.faces[:]
    bmesh.ops.bisect_plane(bm, geom=geom, dist=1e-5, plane_co=plane_co, plane_no=plane_no, clear_outer=True)


def in_sleeve(p, side):
    """(inside the sleeve region?, distance along the arm) for a point."""
    base, d = arm_frame(side)
    t = (p - base).dot(d)
    radial = (p - base - d * t).length
    return t > 0 and radial < 1.3 * (arm_radius_at(min(t, ARM_LEN)) + sleeve_ease), t


cut(Vector((0, 0, cut_top)), Vector((0, 0, 1)))
cut(Vector((0, 0, hem_frac * H)), Vector((0, 0, -1)))
if has_sleeves:
    for side in (-1, 1):
        base, d = arm_frame(side)
        region = {v for v in bm.verts if in_sleeve(v.co, side)[0]}
        geom = list(region) + [e for e in bm.edges if all(v in region for v in e.verts)] \
            + [f for f in bm.faces if all(v in region for v in f.verts)]
        cut(base + d * sleeve_t, d, geom)


def front_gap(frac):
    """Half-width of a jacket's open front: buttoned (closed) at the waist, a V up to the collar, a split below.
    The closed band keeps the two front panels joined so they hang instead of swinging open."""
    if frac >= 0.64:
        return cm(6.5 * min(1, (frac - 0.64) / 0.2))
    if frac <= 0.59:
        return cm(2.5 * min(1, (0.59 - frac) / 0.08))
    return 0


if gtype == 'jacket':
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.y < 0 and abs(v.co.x) < front_gap(v.co.z / H)],
                     context='VERTS')
bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
bm.to_mesh(me)
bm.free()
me.shade_smooth()
garment = bpy.data.objects.new('Garment', me)
bpy.context.collection.objects.link(garment)

fit_attr = me.color_attributes.new('fit', 'FLOAT_COLOR', 'POINT')
pin = garment.vertex_groups.new(name='pin')
for v in me.vertices:
    on_sleeve = has_sleeves and any(in_sleeve(v.co, s)[0] for s in (-1, 1))
    rgb = (0.6, 0.6, 0.6) if on_sleeve else status_rgb(v.co.z / H)
    fit_attr.data[v.index].color = (*rgb, 1)
    if v.co.z > cut_top - (0.04 if gtype == 'jacket' else 0.015) and not on_sleeve:
        pin.add([v.index], 1.0, 'REPLACE')

cloth = garment.modifiers.new('Cloth', 'CLOTH')
s = cloth.settings
s.quality = 6
s.mass = 0.25
stiff = {'none': 20, 'low': 10, 'high': 4}[spec.get('stretch', 'none')]
s.tension_stiffness = s.compression_stiffness = s.shear_stiffness = stiff
s.bending_stiffness = 0.3
s.vertex_group_mass = 'pin'
cloth.collision_settings.distance_min = 0.004
FRAMES = 45
cloth.point_cache.frame_start, cloth.point_cache.frame_end = 1, FRAMES
garment.modifiers.new('Thickness', 'SOLIDIFY').thickness = 0.004 if gtype == 'jacket' else 0.002
garment.modifiers.new('Smooth', 'SUBSURF').levels = 1

look = material('Look', hex_rgb(spec.get('color_hex', '#888888')), rough=0.8, sheen=0.4)
PATTERN_TILE = {'stripes': 0.02, 'checks': 0.03, 'houndstooth': 0.02, 'dots': 0.025}  # metres per repeat


def srgb(h, fallback):
    try:
        return tuple(int(h.lstrip('#')[i:i + 2], 16) / 255 for i in (0, 2, 4))
    except (AttributeError, ValueError):
        return fallback


def pattern_image(kind, c1, c2, n=16):
    """One repeat of the pattern as an n x n image; c1 is the main color, c2 the second."""
    h = n // 2
    px = []
    for y in range(n):
        for x in range(n):
            if kind == 'checks':  # gingham: the two colors and their mix where stripes cross
                k = ((x < h) + (y < h)) / 2
                rgb = tuple(b + (a - b) * k for a, b in zip(c1, c2))
            elif kind == 'stripes':
                rgb = c1 if x < n * 0.4 else c2
            elif kind == 'dots':
                rgb = c2 if (x - h + 0.5) ** 2 + (y - h + 0.5) ** 2 < (n / 4) ** 2 else c1
            else:  # houndstooth: one dark and one light square, the other two filled with twill diagonals
                dark = x < h if (x < h) == (y < h) else (x + y) % h < h / 2
                rgb = c1 if dark else c2
            px += [*rgb, 1]
    img = bpy.data.images.new('Pattern', n, n)
    img.pixels = px
    return img


if spec.get('pattern') in PATTERN_TILE:
    c1 = srgb(spec.get('color_hex'), (0.5, 0.5, 0.5))
    c2 = srgb(spec.get('pattern_hex'), (1, 1, 1) if sum(c1) < 1.5 else (0, 0, 0))
    nodes, links = look.node_tree.nodes, look.node_tree.links
    coords, mapping, tex = (nodes.new(t) for t in ('ShaderNodeTexCoord', 'ShaderNodeMapping', 'ShaderNodeTexImage'))
    mapping.inputs['Scale'].default_value = [1 / PATTERN_TILE[spec['pattern']]] * 3
    tex.image, tex.projection, tex.projection_blend = pattern_image(spec['pattern'], c1, c2), 'BOX', 0.3
    links.new(coords.outputs['Object'], mapping.inputs['Vector'])
    links.new(mapping.outputs['Vector'], tex.inputs['Vector'])
    links.new(tex.outputs['Color'], nodes['Principled BSDF'].inputs['Base Color'])
fitm = material('Fit', (1, 1, 1), rough=0.7, attr='fit')
me.materials.append(look)

scene.frame_start, scene.frame_end = 1, FRAMES
for f in range(1, FRAMES + 1):
    scene.frame_set(f)

# --- Stage, lights, camera -----------------------------------------------------------
bpy.ops.mesh.primitive_plane_add(size=10)
bpy.context.object.data.materials.append(material('Floor', (0.9, 0.9, 0.9), rough=0.9))

world = bpy.data.worlds.new('World')
world.use_nodes = True
world.node_tree.nodes['Background'].inputs['Color'].default_value = (0.9, 0.9, 0.92, 1)
world.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.35
scene.world = world

for loc, energy, size in [((1.5, -2.5, 2.6), 160, 2.0), ((-2.5, -1.5, 1.6), 60, 3.0), ((0, 2.5, 2.5), 80, 2.0)]:
    bpy.ops.object.light_add(type='AREA', location=loc)
    light = bpy.context.object
    light.data.energy, light.data.size = energy, size
    c = light.constraints.new('TRACK_TO')
    c.target = torso

bpy.ops.object.empty_add(location=(0, 0, 0.5 * H))
aim = bpy.context.object
bpy.ops.object.camera_add(location=(1.1, -2.6, 0.58 * H))
cam = bpy.context.object
cam.data.lens = 50
cam.constraints.new('TRACK_TO').target = aim
scene.camera = cam

for engine in ('BLENDER_EEVEE', 'BLENDER_EEVEE_NEXT'):
    try:
        scene.render.engine = engine
        break
    except TypeError:
        continue
scene.render.resolution_x, scene.render.resolution_y = 768, 1024
scene.render.film_transparent = False
scene.view_settings.view_transform = 'Standard'  # keeps the garment's real color

scene.render.filepath = OUT + '_look.png'
bpy.ops.render.render(write_still=True)
me.materials[0] = fitm
scene.render.filepath = OUT + '_fit.png'
bpy.ops.render.render(write_still=True)
print('TRYON_DONE')
