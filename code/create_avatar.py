"""Stylised mannequin-style humanoid with an expressive mouth (lips, teeth, tongue).

Run with Blender 5.x:
  blender --background --factory-startup --python create_avatar.py
(or, with the pip `bpy` module:  python create_avatar.py)

Everything is procedural; no external assets.  Outputs next to this script:
  SignAvatar.blend, SignAvatar.glb, rig_manifest.json

Rig conventions (for programmatic motion):
  * Arm / forearm / leg bones: local +X is world -X, so POSITIVE euler X = flexion forward.
  * Hand / finger bones: local X = +Y (left) / -Y (right); POSITIVE euler X curls toward the palm.
  * Brow bones point up; raise a brow with pose location Y.
  * Jaw bone: positive euler X opens the mouth.  Use SignAvatar_Rig["mouth_open"] (0..1).
"""
import bpy
import bmesh
import json
import math
from pathlib import Path

import numpy as np
from mathutils import Vector, Quaternion

try:
    OUT = Path(__file__).resolve().parent
except NameError:                      # Blender Python console
    OUT = Path.cwd()
OUT.mkdir(exist_ok=True)

# ---------------------------------------------------------------- clean scene
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
for coll in (bpy.data.meshes, bpy.data.armatures, bpy.data.curves, bpy.data.lights, bpy.data.cameras):
    for block in list(coll):
        if block.users == 0:
            coll.remove(block)


def sstep(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3.0 - 2.0 * t)


def sstep_np(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


# ------------------------------------------------------------------ materials
def material(name, color, roughness=.55):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.diffuse_color = (*color, 1)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get('Principled BSDF')
    bsdf.inputs['Base Color'].default_value = (*color, 1)
    bsdf.inputs['Roughness'].default_value = roughness
    return m


skin = material('Skin', (.76, .47, .33), .62)
shirt = material('Shirt / red', (.40, .020, .018), .55)
trim = material('Collar and cuffs', (.15, .014, .014), .55)
pants = material('Trousers', (.040, .046, .056), .60)
shoe = material('Shoes', (.020, .022, .026), .45)
sole = material('Soles', (.20, .21, .22), .6)
hair = material('Hair', (.028, .026, .026), .48)
white = material('Eye whites', (.88, .86, .82), .30)
iris = material('Eyes', (.006, .005, .005), .15)
lips = material('Lips', (.30, .045, .040), .38)
mouth_interior = material('Mouth interior', (.012, .002, .004), .80)
teeth_mat = material('SignAvatar Teeth', (.92, .88, .80), .30)
tongue_mat = material('SignAvatar Tongue', (.58, .13, .16), .40)
ear_inner = material('Inner ears', (.50, .20, .14), .6)

# ---------------------------------------------------------------- skeleton
bone_specs = {}


def add_bone(name, head, tail, parent=None, deform=True, x_axis=None):
    bone_specs[name] = dict(head=list(head), tail=list(tail), parent=parent,
                            deform=deform, x_axis=list(x_axis) if x_axis else None)


# ---- head geometry reference (egg-shaped head; used by face features) ----
H_ZC, H_HH = 1.665, .140          # centre z, half height
H_RX, H_RY, H_YC = .102, .090, -.005
MC = 1.597                        # mouth centre height
MW = .043                         # mouth half width


def head_f(t):
    return 1.0 + .09 * t - .06 * t * t


def chin_bump(t):
    return .0045 * math.exp(-((t + .78) / .12) ** 2)


def head_radii(z):
    t = max(-1.0, min(1.0, (z - H_ZC) / H_HH))
    s = math.sqrt(max(0.0, 1 - t * t))
    f = head_f(t)
    return H_RX * s * f, H_RY * s * f, t


def S(x, z):
    """Y coordinate of the front of the head surface at (x, z)."""
    rx, ry, t = head_radii(z)
    if rx < 1e-6:
        return H_YC
    q = math.sqrt(max(0.0, 1 - (x / rx) ** 2))
    return H_YC - (ry + chin_bump(t)) * q


XH, XA = (-1, 0, 0), None
add_bone('root', (0, 0, 0), (0, 0, .15), deform=False)
add_bone('pelvis', (0, 0, .89), (0, 0, 1.00), 'root')
add_bone('spine_01', (0, 0, 1.00), (0, 0, 1.16), 'pelvis')
add_bone('spine_02', (0, 0, 1.16), (0, 0, 1.31), 'spine_01')
add_bone('chest', (0, 0, 1.31), (0, 0, 1.43), 'spine_02')
add_bone('neck', (0, 0, 1.43), (0, 0, 1.53), 'chest')
add_bone('head', (0, 0, 1.53), (0, 0, 1.79), 'neck')
add_bone('jaw', (0, -.024, 1.625), (0, -.024, 1.525), 'head', x_axis=(1, 0, 0))
for side, sign in [('L', 1), ('R', -1)]:
    ex = sign * .040
    add_bone('eye.' + side, (ex, -.075, 1.688), (ex, -.11, 1.688), 'head')
    bx = sign * .040
    add_bone('brow.' + side, (bx, S(bx, 1.716) + .004, 1.714), (bx, S(bx, 1.716) + .004, 1.728), 'head')
    shoulder = Vector((sign * .190, 0, 1.40))
    elbow = Vector((sign * .290, 0, 1.13))
    wrist = Vector((sign * .345, -.012, .86))
    palm_end = wrist + Vector((sign * .030, -.004, -.124))
    add_bone('clavicle.' + side, (0, 0, 1.41), shoulder, 'chest', x_axis=XH)
    add_bone('upper_arm.' + side, shoulder, elbow, 'clavicle.' + side, x_axis=XH)
    add_bone('forearm.' + side, elbow, wrist, 'upper_arm.' + side, x_axis=XH)
    hand_x = (0, sign, 0)
    add_bone('hand.' + side, wrist, palm_end, 'forearm.' + side, x_axis=hand_x)
    direction = (palm_end - wrist).normalized()
    across = Vector((0, 1, 0))
    for finger, offset, length in [('index', -.027, .074), ('middle', -.009, .082),
                                   ('ring', .010, .075), ('pinky', .027, .060)]:
        base = wrist + direction * .112 + across * offset
        f_direction = (direction + across * (offset * .90)).normalized()
        parent = 'hand.' + side
        for j, fraction in enumerate([.44, .32, .24], 1):
            end = base + f_direction * (length * fraction)
            name = f'f_{finger}.{j:02d}.{side}'
            add_bone(name, base, end, parent, x_axis=hand_x)
            base, parent = end, name
    base = wrist + direction * .025 - across * .034
    td = (direction * .56 - across * .83 + Vector((-sign, 0, 0)) * .30).normalized()
    parent = 'hand.' + side
    for j, length in enumerate([.030, .027, .024], 1):
        end = base + td * length
        name = f'f_thumb.{j:02d}.{side}'
        add_bone(name, base, end, parent, x_axis=hand_x)
        base, parent = end, name
    hip, knee, ankle = (sign * .095, 0, .94), (sign * .100, -.012, .53), (sign * .100, 0, .10)
    add_bone('thigh.' + side, hip, knee, 'pelvis', x_axis=XH)
    add_bone('shin.' + side, knee, ankle, 'thigh.' + side, x_axis=XH)
    add_bone('foot.' + side, ankle, (sign * .100, -.15, .05), 'shin.' + side, x_axis=XH)
    add_bone('toe.' + side, (sign * .100, -.15, .05), (sign * .100, -.23, .05), 'foot.' + side, x_axis=XH)

arm_data = bpy.data.armatures.new('SignAvatarSkeleton')
rig = bpy.data.objects.new('SignAvatar_Rig', arm_data)
bpy.context.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
rig.select_set(True)
bpy.ops.object.mode_set(mode='EDIT')
for name, spec in bone_specs.items():
    b = arm_data.edit_bones.new(name)
    b.head, b.tail = spec['head'], spec['tail']
    b.use_deform = spec['deform']
    if spec['x_axis']:
        y_dir = (Vector(spec['tail']) - Vector(spec['head'])).normalized()
        z_axis = Vector(spec['x_axis']).cross(y_dir)
        if z_axis.length > 1e-4:
            b.align_roll(z_axis.normalized())
    if spec['parent']:
        b.parent = arm_data.edit_bones[spec['parent']]
bpy.ops.object.mode_set(mode='OBJECT')
rig.show_in_front = True
arm_data.display_type = 'OCTAHEDRAL'
rig['purpose'] = 'Humanoid test rig; animation is mechanical verification, not verified sign language.'
rig['front_axis'] = '-Y in Blender; GLB exporter converts to glTF axes.'
rig['units'] = 'meters'
rig['conventions'] = ('arms/legs: +X euler = flexion forward; hands/fingers: +X euler curls to palm; '
                      'brows: location Y raises; jaw: +X euler opens')

# ------------------------------------------------------------ mesh helpers
parts = []


def smooth(me):
    try:
        me.shade_smooth()
    except AttributeError:
        me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))


def recalc_closed(me):
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(me)
    bm.free()


def orient(verts, faces, ref):
    """Flip faces whose normal disagrees with ref(centroid)->outward vector."""
    out = []
    for f in faces:
        pts = [Vector(verts[i]) for i in f]
        c = sum(pts, Vector()) / len(pts)
        n = Vector()
        for i in range(len(pts)):
            a, b = pts[i], pts[(i + 1) % len(pts)]
            n += Vector(((a.y - b.y) * (a.z + b.z), (a.z - b.z) * (a.x + b.x), (a.x - b.x) * (a.y + b.y)))
        out.append(tuple(f) if n.dot(ref(c)) >= 0 else tuple(reversed(f)))
    return out


def make_obj(name, verts, faces, mat, weights='', part=0, lipf=None, closed=True):
    """weights: bone name, or function (index, co)->{bone: w}. Coordinates are final (world)."""
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(float(c) for c in v) for v in verts], [], [tuple(int(i) for i in f) for f in faces])
    me.update()
    if closed:
        recalc_closed(me)
    smooth(me)
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    me.materials.append(mat)
    n = len(me.vertices)
    if isinstance(weights, str):
        if weights:
            g = ob.vertex_groups.new(name=weights)
            g.add(list(range(n)), 1.0, 'REPLACE')
    elif weights:
        groups = {}
        for i, v in enumerate(me.vertices):
            for bone, w in weights(i, v.co).items():
                if w > 1e-5:
                    gr = groups.get(bone) or groups.setdefault(bone, ob.vertex_groups.new(name=bone))
                    gr.add([i], float(w), 'REPLACE')
    if part:
        att = me.attributes.new('part', 'INT', 'POINT')
        att.data.foreach_set('value', [part] * n)
    if lipf is not None:
        att = me.attributes.new('lipf', 'FLOAT', 'POINT')
        att.data.foreach_set('value', [float(x) for x in lipf])
    parts.append(ob)
    return ob


def sphere_data(seg=24, rings=12):
    v = [(0, 0, 1.0)]
    for r in range(1, rings):
        phi = math.pi * r / rings
        for s in range(seg):
            th = 2 * math.pi * s / seg
            v.append((math.sin(phi) * math.cos(th), math.sin(phi) * math.sin(th), math.cos(phi)))
    v.append((0, 0, -1.0))
    f = [(0, 1 + (s + 1) % seg, 1 + s) for s in range(seg)]
    for r in range(rings - 2):
        for s in range(seg):
            a, b = 1 + r * seg + s, 1 + r * seg + (s + 1) % seg
            f.append((a, b, b + seg, a + seg))
    last = len(v) - 1
    base = 1 + (rings - 2) * seg
    f += [(last, base + s, base + (s + 1) % seg) for s in range(seg)]
    return v, f


def ellipsoid(name, position, scale, mat, weights, rotation=None, segments=24, rings=12, **kw):
    v, f = sphere_data(segments, rings)
    pos = Vector(position)
    out = []
    for x, y, z in v:
        p = Vector((x * scale[0], y * scale[1], z * scale[2]))
        if rotation is not None:
            p = rotation @ p
        out.append(p + pos)
    return make_obj(name, out, f, mat, weights, **kw)


def capsule(name, a, b, r1, r2, mat, weights, n=16, end_round=True, **kw):
    a, b = Vector(a), Vector(b)
    L = (b - a).length
    axis = (b - a).normalized()
    u = axis.cross(Vector((0, 1, 0)))
    if u.length < .1:
        u = axis.cross(Vector((1, 0, 0)))
    u.normalize()
    v = axis.cross(u).normalized()
    prof = []
    for k in range(5):            # start hemisphere
        ang = (math.pi / 2) * k / 4
        rr = min(r1, L * .45)
        prof.append(((1 - math.cos(ang)) * rr / L, math.sin(ang)))
    if end_round:
        for k in range(4, -1, -1):    # end hemisphere
            ang = (math.pi / 2) * k / 4
            rr = min(r2, L * .45)
            prof.append((1 - (1 - math.cos(ang)) * rr / L, math.sin(ang)))
    else:
        prof.append((1.0, 1.0))
    verts, faces = [], []
    for t, radial in prof:
        c = a.lerp(b, t)
        rad = (r1 * (1 - t) + r2 * t) * max(radial, .02)
        for j in range(n):
            th = j * 2 * math.pi / n
            verts.append(c + rad * (math.cos(th) * u + math.sin(th) * v))
    R = len(prof)
    for row in range(R - 1):
        for j in range(n):
            nj = (j + 1) % n
            faces.append((row * n + j, row * n + nj, (row + 1) * n + nj, (row + 1) * n + j))
    faces.append(tuple(reversed(range(n))))
    faces.append(tuple((R - 1) * n + j for j in range(n)))
    return make_obj(name, verts, faces, mat, weights, **kw)


def torus(name, center, major, minor, mat, weights, seg=40, minor_seg=10, squash=(1, 1)):
    verts, faces = [], []
    for i in range(seg):
        th = 2 * math.pi * i / seg
        for j in range(minor_seg):
            ph = 2 * math.pi * j / minor_seg
            r = major + minor * math.cos(ph)
            verts.append((center[0] + r * math.cos(th) * squash[0], center[1] + r * math.sin(th) * squash[1],
                          center[2] + minor * math.sin(ph)))
    for i in range(seg):
        for j in range(minor_seg):
            a, b = i * minor_seg + j, i * minor_seg + (j + 1) % minor_seg
            c, d = ((i + 1) % seg) * minor_seg + (j + 1) % minor_seg, ((i + 1) % seg) * minor_seg + j
            faces.append((a, b, c, d))
    return make_obj(name, verts, faces, mat, weights)


def sweep_tube(name, path_pts, radii, mat, weights, part, lipf, n=14):
    """path_pts: [(x,y,z)]; radii: [(ry, rz)] per point; cross-section lies in the YZ plane."""
    verts, faces = [], []
    for (x, y, z), (ry, rz) in zip(path_pts, radii):
        for j in range(n):
            th = 2 * math.pi * j / n
            verts.append((x, y + ry * math.sin(th), z + rz * math.cos(th)))
    P = len(path_pts)
    for i in range(P - 1):
        for j in range(n):
            nj = (j + 1) % n
            faces.append((i * n + j, i * n + nj, (i + 1) * n + nj, (i + 1) * n + j))
    centers = [Vector(p) for p in path_pts]

    def ref(c):
        k = min(range(P), key=lambda q: (centers[q] - c).length)
        return c - centers[k]

    faces = orient(verts, faces, ref)
    lf = [lipf(i // n) for i in range(len(verts))]
    return make_obj(name, verts, faces, mat, weights, part=part, lipf=lf, closed=False)


def curve_tube(name, points, radius, mat, bone):
    cu = bpy.data.curves.new(name, 'CURVE')
    cu.dimensions = '3D'
    cu.bevel_depth = radius
    cu.bevel_resolution = 3
    sp = cu.splines.new('POLY')
    sp.points.add(len(points) - 1)
    for p, c in zip(sp.points, points):
        p.co = (*c, 1)
    ob = bpy.data.objects.new(name, cu)
    bpy.context.collection.objects.link(ob)
    deps = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(deps))
    bpy.data.objects.remove(ob, do_unlink=True)
    bpy.data.curves.remove(cu)
    verts = [tuple(v.co) for v in me.vertices]
    faces = [tuple(p.vertices) for p in me.polygons]
    bpy.data.meshes.remove(me)
    return make_obj(name, verts, faces, mat, bone, closed=False)


# ------------------------------------------------------------------- torso
ctrl = [(.985, .176, .118), (1.02, .178, .118), (1.10, .174, .115), (1.20, .186, .117),
        (1.30, .208, .119), (1.37, .214, .114), (1.415, .186, .102), (1.44, .090, .072), (1.458, .052, .050)]
zs = np.linspace(.985, 1.458, 34)
xr = np.interp(zs, [c[0] for c in ctrl], [c[1] for c in ctrl])
yr = np.interp(zs, [c[0] for c in ctrl], [c[2] for c in ctrl])
for _ in range(4):
    xr[1:-1] = (xr[:-2] + 2 * xr[1:-1] + xr[2:]) / 4
    yr[1:-1] = (yr[:-2] + 2 * yr[1:-1] + yr[2:]) / 4
nseg = 44
verts, faces = [], []
for z, rx, ry in zip(zs, xr, yr):
    for j in range(nseg):
        t = 2 * math.pi * j / nseg
        verts.append((rx * math.cos(t), ry * math.sin(t), z))
for i in range(len(zs) - 1):
    for j in range(nseg):
        k = (j + 1) % nseg
        faces.append((i * nseg + j, i * nseg + k, (i + 1) * nseg + k, (i + 1) * nseg + j))
faces += [tuple(reversed(range(nseg))), tuple((len(zs) - 1) * nseg + j for j in range(nseg))]
anchors = [('spine_01', 1.06), ('spine_02', 1.23), ('chest', 1.39)]


def torso_w(i, co):
    z = co.z
    if z <= anchors[0][1]:
        return {anchors[0][0]: 1.0}
    if z >= anchors[-1][1]:
        return {anchors[-1][0]: 1.0}
    for (a, za), (b, zb) in zip(anchors, anchors[1:]):
        if za <= z <= zb:
            f = (z - za) / (zb - za)
            return {a: 1 - f, b: f}
    return {}


make_obj('Shirt', verts, faces, shirt, torso_w)
ellipsoid('Pelvis trousers', (0, .003, .955), (.166, .112, .145), pants, 'pelvis', segments=32, rings=16)
ellipsoid('Neck', (0, 0, 1.495), (.034, .034, .092), skin, 'neck')
torus('Collar', (0, 0, 1.452), .056, .0085, trim, 'chest', squash=(1.0, .92))

# --------------------------------------------------------------------- head
seg_h, rows_h = 96, 72
verts, faces = [(0, H_YC, H_ZC - H_HH)], []
for r in range(1, rows_h):
    phi = math.pi * r / rows_h
    z = H_ZC - H_HH * math.cos(phi)
    rx, ry, t = head_radii(z)
    bump = chin_bump(t)
    for j in range(seg_h):
        th = 2 * math.pi * j / seg_h
        sy = math.sin(th)
        px = rx * math.cos(th)
        py = H_YC + ry * sy - bump * abs(sy) * (1 if sy < 0 else 0)
        if sy < 0:
            dd = math.hypot(px / (MW * 1.08), (z - MC) / .0085)
            py += .0050 * (1.0 - sstep((dd - 1.0) / .45))
        verts.append((px, py, z))
verts.append((0, H_YC, H_ZC + H_HH))
faces = [(0, 1 + s, 1 + (s + 1) % seg_h) for s in range(seg_h)]
for r in range(rows_h - 2):
    for s in range(seg_h):
        a, b = 1 + r * seg_h + s, 1 + r * seg_h + (s + 1) % seg_h
        faces.append((a, b, b + seg_h, a + seg_h))
last = len(verts) - 1
base = 1 + (rows_h - 2) * seg_h
faces += [(last, base + (s + 1) % seg_h, base + s) for s in range(seg_h)]


def head_w(i, co):
    x, y, z = co.x, co.y, co.z
    ramp = sstep((MC + .0080 - z) / (.0080 + .0095))          # 0 above the upper lip, 1 below the lower lip
    lat = 1 - .65 * sstep((abs(x) - .045) / .04)
    mask = sstep((-.030 - y) / .04)
    jw = ramp * lat * mask
    out = {}
    if jw < .999:
        out['head'] = 1 - jw
    if jw > .001:
        out['jaw'] = jw
    return out


head_obj = make_obj('Head', verts, faces, skin, head_w, part=1)

# ---- nose, ears
ellipsoid('Nose', (0, S(0, 1.657) - .004, 1.656), (.023, .027, .033), skin, 'head')
for side, sign in [('L', 1), ('R', -1)]:
    ellipsoid('Ear ' + side, (sign * .1030, -.002, 1.662), (.0135, .024, .038), skin, 'head')
    ellipsoid('Ear inset ' + side, (sign * .1085, -.012, 1.662), (.0050, .014, .027), ear_inner, 'head')

# ---- eyes (flat almond whites, dark pupils, heavy upper lid line)
EYE_Z = 1.688
for side, sign in [('L', 1), ('R', -1)]:
    ex = sign * .040
    ey = S(ex, EYE_Z) + .0030
    ang = math.atan2(S(ex + .001, EYE_Z) - S(ex - .001, EYE_Z), .002)
    rot = Quaternion((0, 0, 1), ang)
    part_id = 8 if side == 'L' else 9

    def at(dx, dy, dz, ex=ex, ey=ey, rot=rot):
        return tuple(Vector((ex, ey, EYE_Z)) + rot @ Vector((dx, dy, dz)))

    ellipsoid('Eye white ' + side, at(0, 0, 0), (.0245, .0078, .0140), white, 'eye.' + side, rotation=rot, part=part_id)
    ellipsoid('Iris ' + side, at(0, -.0068, -.0010), (.0108, .0036, .0118), iris, 'eye.' + side, rotation=rot,
              part=part_id)
    ellipsoid('Eye glint ' + side, at(-sign * .0030, -.0102, .0035), (.0026, .0011, .0026), white, 'eye.' + side,
              rotation=rot, segments=12, rings=8, part=part_id)
    pts = []
    for k in range(9):
        u = -1 + 2 * k / 8
        pts.append(at(u * .0255, -.0050 - .0010 * (1 - u * u), .0128 * (1 - .55 * u * u) + .0012))
    lid = curve_tube('Upper lid ' + side, pts, .0016, hair, 'eye.' + side)
    att = lid.data.attributes.new('part', 'INT', 'POINT')
    att.data.foreach_set('value', [part_id] * len(lid.data.vertices))
    bpts = []
    for k in range(9):
        u = k / 8
        xb = sign * (.014 + u * .052)
        zb = 1.7185 + .0068 * math.sin(math.pi * u) - .0018 * u
        bpts.append((xb, S(xb, zb) - .0012, zb))
    curve_tube('Brow ' + side, bpts, .0033, hair, 'brow.' + side)

# ---- hair: thick bowl cap with a straight fringe line
HZ = 1.744
hv, hf = [], []
hr, hs = 18, 56
for i in range(hr + 1):
    phi = (math.pi / 2) * i / hr
    for j in range(hs):
        th = 2 * math.pi * j / hs
        hv.append((.108 * math.sin(phi) * math.cos(th), -.002 + .098 * math.sin(phi) * math.sin(th),
                   HZ + .070 * math.cos(phi)))
for i in range(hr):
    for j in range(hs):
        k = (j + 1) % hs
        hf.append((i * hs + j, i * hs + k, (i + 1) * hs + k, (i + 1) * hs + j))
hf = orient(hv, hf, lambda c: Vector((c.x, c.y + .002, c.z - HZ + .02)))
hair_obj = make_obj('Hair cap', hv, hf, hair, 'head', closed=False)
sol = hair_obj.modifiers.new('Thickness', 'SOLIDIFY')
sol.thickness = .0045
sol.offset = 1.0
sol.use_rim = True
bpy.context.view_layer.objects.active = hair_obj
bpy.ops.object.select_all(action='DESELECT')
hair_obj.select_set(True)
bpy.ops.object.modifier_apply(modifier=sol.name)
parts.remove(hair_obj)
parts.append(hair_obj)

# ------------------------------------------------------------- mouth parts
NX, NR = 36, 6


def env(s):
    return max(0.0, 1 - s * s) ** .55


def zline(x):
    s = x / MW
    return MC + .0012 * s * s


def zu_edge(x, gap=.0004):
    return zline(x) + .5 * gap * env(x / MW)


def zl_edge(x, gap=.0004):
    return zline(x) - .5 * gap * env(x / MW)


def corner(x):
    return sstep((abs(x) / MW - .55) / .45)


# ---- inner mouth patch (dark), rows run from the upper lip edge down to the lower lip edge
pv, pf, pl = [], [], []
for j in range(NR + 1):
    f = j / NR
    for i in range(NX + 1):
        x = -MW * .985 + 2 * MW * .985 * i / NX
        z = zu_edge(x) * (1 - f) + zl_edge(x) * f
        pv.append((x, S(x, z) - .0002, z))
        pl.append(f)
for j in range(NR):
    for i in range(NX):
        a = j * (NX + 1) + i
        pf.append((a, a + 1, a + NX + 2, a + NX + 1))
pf = orient(pv, pf, lambda c: Vector((0, -1, 0)))


def patch_w(i, co):
    f = pl[i]
    c = corner(co.x)
    jw = f * (1 - c) + .5 * c
    return {'head': 1 - jw, 'jaw': jw} if 0 < jw < 1 else ({'jaw': 1.0} if jw >= 1 else {'head': 1.0})


make_obj('SignAvatar_MouthCavity', pv, pf, mouth_interior, patch_w, part=4, lipf=pl, closed=False)

# ---- lips: two swept tubes (upper and lower) with a continuous rounded profile
LIP_N = 40
xs = [-MW * 1.02 + 2.04 * MW * i / LIP_N for i in range(LIP_N + 1)]


def lip_path(upper):
    pts, rads = [], []
    for x in xs:
        s = max(-1.0, min(1.0, x / MW))
        e = env(s)
        r0 = .0049 if upper else .0058
        rz = r0 * (.30 + .70 * e)
        ry = rz * .90
        edge = zu_edge(x) if upper else zl_edge(x)
        zc = edge + (.45 if upper else -.45) * rz
        yc = S(x, zc) + .35 * ry
        pts.append((x, yc, zc))
        rads.append((ry, rz))
    return pts, rads


for upper in (True, False):
    pts, rads = lip_path(upper)

    def lw(i, co, upper=upper):
        c = corner(co.x)
        jw = (.5 * c) if upper else (1 - .5 * c)
        return {'head': 1 - jw, 'jaw': jw} if 0 < jw < 1 else ({'jaw': 1.0} if jw >= 1 else {'head': 1.0})

    sweep_tube('SignAvatar_UpperLip' if upper else 'SignAvatar_LowerLip', pts, rads, lips, lw,
               part=2 if upper else 3, lipf=lambda i, u=upper: 0.0 if u else 1.0)


# ---- teeth: continuous bands of rounded, slightly curved teeth
def make_teeth(name, upper):
    bm = bmesh.new()
    n_teeth, pitch, tw, depth = 8, .0074, .0078, .0034
    th_h = .0085 if upper else .0070
    for k in range(n_teeth):
        xk = (k - (n_teeth - 1) / 2) * pitch
        edge = zu_edge(xk) if upper else zl_edge(xk)
        zc = edge - .0040 if upper else edge + .0030
        front = S(xk, zc) - .0010 + .0050      # starts hidden behind the skin (TeethReveal brings it forward)
        yc = front + depth / 2
        ang = .35 * math.atan2(S(xk + .001, zc) - S(xk - .001, zc), .002)
        res = bmesh.ops.create_cube(bm, size=1.0)
        for v in res['verts']:
            p = Vector((v.co.x * tw, v.co.y * depth, v.co.z * th_h))
            p.rotate(Quaternion((0, 0, 1), -ang))
            v.co = Vector((xk, yc, zc)) + p
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=.0006, segments=2, affect='EDGES')
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    tv = [tuple(v.co) for v in bm.verts]
    tf = [tuple(v.index for v in f.verts) for f in bm.faces]
    bm.free()
    return make_obj(name, tv, tf, teeth_mat, 'head' if upper else 'jaw', part=5 if upper else 6,
                    lipf=[0.0 if upper else 1.0] * len(tv))


make_teeth('SignAvatar_UpperTeeth', True)
make_teeth('SignAvatar_LowerTeeth', False)

ellipsoid('SignAvatar_Tongue', (0, S(0, MC + .0048) - .0004 + .0038 + .0050, MC + .0048), (.0200, .0038, .0068),
          tongue_mat, 'jaw', segments=28, rings=14, part=7, lipf=None)
tg = parts[-1]
att = tg.data.attributes.new('lipf', 'FLOAT', 'POINT')
att.data.foreach_set('value', [1.0] * len(tg.data.vertices))

# --------------------------------------------------------- body (arms, legs)
for side, sign in [('L', 1), ('R', -1)]:
    for name, r1, r2, m in [('thigh', .073, .056, pants), ('shin', .056, .039, pants)]:
        spec = bone_specs[name + '.' + side]
        capsule(name + ' ' + side, spec['head'], spec['tail'], r1, r2, m, name + '.' + side, n=24)
    ellipsoid('Knee ' + side, bone_specs['shin.' + side]['head'], (.058, .057, .058), pants, 'shin.' + side)
    ellipsoid('Shoe ' + side, (sign * .100, -.072, .058), (.062, .140, .056), shoe, 'foot.' + side)
    ellipsoid('Sole ' + side, (sign * .100, -.075, .022), (.066, .144, .022), sole, 'foot.' + side)
    upper = bone_specs['upper_arm.' + side]
    a, b = Vector(upper['head']), Vector(upper['tail'])
    capsule('Upper arm ' + side, a, b, .047, .039, skin, 'upper_arm.' + side, n=24)
    # chunky rounded shoulder + sleeve like the reference
    ellipsoid('Shoulder ' + side, a + Vector((sign * .006, 0, .010)), (.074, .080, .074), shirt,
              'upper_arm.' + side, segments=28, rings=16)
    capsule('Short sleeve ' + side, a, a.lerp(b, .585), .069, .0625, shirt,
            'upper_arm.' + side, n=28, end_round=False)
    capsule('Sleeve hem ' + side, a.lerp(b, .56), a.lerp(b, .605), .0660, .0655, trim, 'upper_arm.' + side, n=28)
    spec = bone_specs['forearm.' + side]
    capsule('Forearm ' + side, spec['head'], spec['tail'], .037, .024, skin, 'forearm.' + side, n=24)
    ellipsoid('Elbow ' + side, spec['head'], (.040, .040, .040), skin, 'forearm.' + side)
    spec = bone_specs['hand.' + side]
    a, b = Vector(spec['head']), Vector(spec['tail'])
    q = Vector((0, 0, 1)).rotation_difference((b - a).normalized())
    ellipsoid('Palm ' + side, a.lerp(b, .48), (.018, .039, .066), skin, 'hand.' + side, rotation=q,
              segments=24, rings=16)
    ellipsoid('Wrist ' + side, a, (.025, .021, .025), skin, 'hand.' + side)
    for name, spec in bone_specs.items():
        if name.startswith('f_') and name.endswith('.' + side):
            finger = name.split('.')[0]
            index = int(name.split('.')[1])
            radius = (.0100 if finger == 'f_thumb' else .0078 if finger == 'f_pinky' else .0088) * (1 - .12 * (index - 1))
            capsule(name + ' surface', spec['head'], spec['tail'], radius, radius * .92, skin, name, n=14)
            if index > 1:
                ellipsoid(name + ' joint', spec['head'], (radius, radius, radius), skin, name, segments=14, rings=8)

# --------------------------------------------------------- join & skin
bpy.ops.object.select_all(action='DESELECT')
for o in parts:
    o.select_set(True)
bpy.context.view_layer.objects.active = parts[0]
bpy.ops.object.join()
avatar = bpy.context.object
avatar.name = 'SignAvatar_Mesh'
avatar.parent = rig
mod = avatar.modifiers.new('Skeleton deformation', 'ARMATURE')
mod.object = rig
avatar['note'] = 'Segmented stylised study mesh with rigid finger weights; not a production signing model.'
me = avatar.data
NV = len(me.vertices)


def read_attr(name, dtype):
    arr = np.zeros(NV, dtype=dtype)
    if name in me.attributes:
        me.attributes[name].data.foreach_get('value', arr)
    return arr


part_id = read_attr('part', np.int32)
lipf = read_attr('lipf', np.float32)
basis_co = np.zeros(NV * 3, dtype=np.float32)
me.vertices.foreach_get('co', basis_co)
basis_co = basis_co.reshape(-1, 3)

# ---------------------------------------------------------- shape keys
avatar.shape_key_add(name='Basis', from_mix=False)
x_, y_, z_ = basis_co[:, 0], basis_co[:, 1], basis_co[:, 2]
mouth_parts = np.isin(part_id, [2, 3, 4, 5, 6, 7])
c_arr = sstep_np((np.abs(x_) / MW - .55) / .45)
centre = 1.0 - c_arr                     # 1 in the middle of the mouth, 0 at the corners
skin_d = np.sqrt((x_ / (1.7 * MW)) ** 2 + ((z_ - MC) / .030) ** 2)
skin_f = np.where(part_id == 1, 1.0 - sstep_np(skin_d), 0.0)
skin_f = skin_f * (y_ < -.03)


def new_key(name, fn):
    key = avatar.shape_key_add(name=name, from_mix=False)
    co = basis_co.copy()
    fn(co)
    key.data.foreach_set('co', co.ravel())
    key.value = 0.0
    return key


def lip_weights():
    return np.where(mouth_parts, 1.0, skin_f)


def key_open(co):
    w = lip_weights()
    f = lipf
    dz = ((1 - f) * .0052 - f * .0042) * centre
    co[:, 2] += np.where(mouth_parts, dz, 0.0)
        # skin around the lips relaxes slightly with the opening
    co[:, 2] += np.where(part_id == 1, np.where(z_ > MC, .0012, -.0018) * skin_f, 0.0)


def key_reveal(co):
    co[:, 1] -= np.where(np.isin(part_id, [5, 6, 7]), .0050, 0.0)


def mk_lip(sx, dy, sz):
    def fn(co):
        w = lip_weights()
        co[:, 0] = x_ * (1 + (sx - 1) * w)
        co[:, 1] = y_ + dy * w
        co[:, 2] = MC + (z_ - MC) * (1 + (sz - 1) * w)
    return fn


def mk_corner(amount, sx=1.0):
    def fn(co):
        w = lip_weights()
        s2 = (x_ / MW) ** 2
        co[:, 2] = z_ + amount * s2 * w
        co[:, 0] = x_ * (1 + (sx - 1) * w)
    return fn


new_key('MouthOpen', key_open)
new_key('TeethReveal', key_reveal)
new_key('Round', mk_lip(.80, -.0012, 1.20))
new_key('Pucker', mk_lip(.66, -.0045, 1.30))
new_key('Wide', mk_lip(1.20, -.0008, .92))
new_key('LipsPressed', mk_lip(1.0, .0010, .18))
new_key('MouthSmile', mk_corner(.0075, 1.06))
new_key('MouthFrown', mk_corner(-.0075, .97))


def key_cheek(co):
    wgt = np.clip(1.0 - np.abs(np.abs(x_) - .060) / .030, 0, 1)
    sel = (part_id == 1) & (np.abs(x_) > .035) & (np.abs(x_) < .090) & (z_ > 1.625) & (z_ < 1.700) & (y_ < -.04)
    co[:, 1] -= np.where(sel, .006 * wgt, 0.0)


new_key('CheekPuff', key_cheek)


def key_tongue_up(co):
    co[:, 2] += np.where(part_id == 7, .0032, 0.0)


def key_tongue_out(co):
    sel = part_id == 7
    ymin = y_[sel].min()
    span = y_[sel].max() - ymin
    tip = 1.0 - (y_ - ymin) / span
    co[:, 1] -= np.where(sel, .0075 + .006 * tip, 0.0)
    co[:, 2] -= np.where(sel, .0020 * np.clip((np.abs(x_) - .004) / .010, 0, 1), 0.0)


new_key('TongueUp', key_tongue_up)
new_key('TongueOut', key_tongue_out)


def mk_eye(parts_ids, scale):
    def fn(co):
        sel = np.isin(part_id, parts_ids)
        co[:, 2] = np.where(sel, EYE_Z + (z_ - EYE_Z) * scale, z_)
    return fn


new_key('EyeBlinkL', mk_eye([8], .10))
new_key('EyeBlinkR', mk_eye([9], .10))
new_key('EyeSquint', mk_eye([8, 9], .55))

keys = avatar.data.shape_keys.key_blocks
for k in keys[1:]:
    k.value = 0.0
for k in keys[1:]:
    k.slider_max = 1.0

# ---------------------------------------------------------------- jaw test
scene = bpy.context.scene
jaw = rig.pose.bones['jaw']
jaw.rotation_mode = 'XYZ'


def evaluated_world_vertices():
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    ev = avatar.evaluated_get(deps)
    m = ev.to_mesh()
    try:
        mw = ev.matrix_world.copy()
        return np.array([tuple(mw @ v.co) for v in m.vertices])
    finally:
        ev.to_mesh_clear()


rig['mouth_open'] = 0.0
rig.id_properties_ui('mouth_open').update(min=0.0, max=1.0, soft_min=0.0, soft_max=1.0,
                                          description='0 = closed lips, 1 = fully open mouth')
jaw.rotation_euler = (0, 0, 0)
base_v = evaluated_world_vertices()
lower_ids = np.where((part_id == 3) & (np.abs(x_) < .004))[0]
probe = lower_ids[np.argmin(np.abs(z_[lower_ids] - (MC - .003)))]
JAW_SIGN = 1.0
jaw.rotation_euler = (math.radians(6), 0, 0)
d_pos = evaluated_world_vertices()[probe, 2] - base_v[probe, 2]
jaw.rotation_euler = (-math.radians(6), 0, 0)
d_neg = evaluated_world_vertices()[probe, 2] - base_v[probe, 2]
jaw.rotation_euler = (0, 0, 0)
if d_neg < d_pos:
    JAW_SIGN = -1.0
if min(d_pos, d_neg) > -.0001:
    raise RuntimeError('Jaw check failed: rotation did not lower the lower lip')
print('JAW_SIGN_CHECK sign', int(JAW_SIGN), f'{min(d_pos, d_neg)*1000:.2f} mm per 6 deg', flush=True)
JAW_MAX = math.radians(13.0)


def set_mouth(amount):
    rig['mouth_open'] = amount
    jaw.rotation_euler = (JAW_SIGN * JAW_MAX * amount, 0, 0)
    keys['MouthOpen'].value = amount
    keys['TeethReveal'].value = min(1.0, amount * 4.0)
    bpy.context.view_layer.update()


def lip_gap(amount):
    set_mouth(amount)
    v = evaluated_world_vertices()
    cen = np.where((part_id == 4) & (np.abs(x_) < 1e-5))[0]
    top = cen[lipf[cen] < .01]
    bot = cen[lipf[cen] > .99]
    return v[top, 2].min() - v[bot, 2].max() if len(top) and len(bot) else float('nan')


gaps = [lip_gap(a) for a in (0.0, .5, 1.0)]
print('LIP_GAP_CHECK', *(f'{g*1000:.2f} mm' for g in gaps), flush=True)
set_mouth(0.0)

# --------------------------------------------------- finger / brow demo action
amounts = [(1, 0), (24, 1), (48, 0), (72, 0)]
for frame, amount in amounts:
    for name, pb in rig.pose.bones.items():
        pb.rotation_mode = 'XYZ'
        if name == 'jaw':
            continue
        pb.rotation_euler = (0, 0, 0)
        if name.startswith('f_'):
            idx = int(name.split('.')[1])
            angle = 34 if 'thumb' in name else [56, 68, 35][idx - 1]
            pb.rotation_euler.x = math.radians(angle) * amount
        if name.startswith('brow.'):
            pb.location.y = .006 * amount
            pb.keyframe_insert(data_path='location', frame=frame, group=name)
        pb.keyframe_insert(data_path='rotation_euler', frame=frame, group=name)
if rig.animation_data and rig.animation_data.action:
    rig.animation_data.action.name = 'RIG_TEST_FingerFlex_NOT_SIGN_LANGUAGE'
scene.frame_start, scene.frame_end = 1, 72
scene.render.fps = 24


def mouth_amount(frame):
    if frame <= 24:
        return (frame - 1.0) / 23.0
    if frame <= 48:
        return (48.0 - frame) / 24.0
    return 0.0


for frame in range(1, 73):
    a = mouth_amount(frame)
    scene.frame_set(frame)
    set_mouth(a)
    rig.keyframe_insert(data_path='["mouth_open"]', frame=frame, group='Face / mouth control')
    jaw.keyframe_insert(data_path='rotation_euler', frame=frame, group='Face / jaw (baked)')
    for nm in ('MouthOpen', 'TeethReveal'):
        keys[nm].keyframe_insert(data_path='value', frame=frame, group='Face / morphs (baked)')
set_mouth(0.0)
scene.frame_set(1)

# interactive drivers (muted while exporting so the baked curves are sampled)
drivers = []


def add_driver(owner, path, index, expr):
    fc = owner.driver_add(path, index) if index is not None else owner.driver_add(path)
    drv = fc.driver
    drv.type = 'SCRIPTED'
    drv.expression = expr
    var = drv.variables.new()
    var.name = 'x'
    var.type = 'SINGLE_PROP'
    var.targets[0].id = rig
    var.targets[0].data_path = '["mouth_open"]'
    drivers.append(fc)


add_driver(jaw, 'rotation_euler', 0, f'{JAW_SIGN * JAW_MAX:.8f} * x')
add_driver(keys['MouthOpen'], 'value', None, 'x')
add_driver(keys['TeethReveal'], 'value', None, 'min(1.0, x * 4.0)')

# ------------------------------------------------------------ scene, lights
scene.unit_settings.system = 'METRIC'
floor_mat = material('Studio floor', (.30, .28, .26), .9)
bpy.ops.mesh.primitive_plane_add(size=200, location=(0, 0, -.0005))
ground = bpy.context.object
ground.name = 'Studio floor'
ground.data.materials.append(floor_mat)


def point_at(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat('-Z', 'Y').to_euler()


def area(name, location, power, size, color):
    data = bpy.data.lights.new(name, 'AREA')
    data.energy, data.shape, data.size, data.color = power, 'DISK', size, color
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    obj.location = location
    point_at(obj, (0, 0, 1.0))


area('Key', (2, -3, 4), 280, 3, (1.0, .92, .84))
area('Fill', (-3, -2.5, 2.5), 200, 3, (.85, .90, 1.0))
area('Rim', (1, 2.5, 3.5), 250, 2.5, (1, 1, 1))
world = scene.world or bpy.data.worlds.new('World')
scene.world = world
world.use_nodes = True
world.node_tree.nodes['Background'].inputs['Color'].default_value = (.30, .28, .26, 1)
world.node_tree.nodes['Background'].inputs['Strength'].default_value = 1.0

cam_data = bpy.data.cameras.new('Presentation camera')
camera = bpy.data.objects.new('Presentation camera', cam_data)
scene.collection.objects.link(camera)
camera.location = (0, -6.0, 1.15)
point_at(camera, (0, 0, 1.0))
cam_data.lens = 85
scene.camera = camera
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 32
scene.cycles.use_denoising = True
scene.render.resolution_x, scene.render.resolution_y = 900, 1100
scene.view_settings.view_transform = 'Standard'

bpy.ops.object.select_all(action='DESELECT')
avatar.select_set(True)
rig.select_set(True)
bpy.context.view_layer.objects.active = rig

manifest = {
    'name': 'SignAvatar study humanoid', 'blender_version': bpy.app.version_string, 'units': 'meters',
    'front_axis_blender': '-Y', 'height_m': 1.82, 'bones': bone_specs,
    'finger_bone_count': sum(n.startswith('f_') for n in bone_specs),
    'demo_action': 'RIG_TEST_FingerFlex_NOT_SIGN_LANGUAGE',
    'mouth_control': 'SignAvatar_Rig["mouth_open"] (drives jaw + MouthOpen + TeethReveal)',
    'shape_keys': [k.name for k in keys[1:]],
    'lip_gap_mm_at_0_half_1': [round(g * 1000, 2) for g in gaps],
    'conventions': rig['conventions'],
    'limitations': ['Segmented study mesh', 'No verified sign-language animation',
                    'Mouth morphs (Round/Pucker/Wide/...) are meant to be combined with mouth_open']}
(OUT / 'rig_manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')

# ------------------------------------------------------------------ export
scene.frame_set(1)
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / 'SignAvatar.blend'))
for fc in drivers:
    fc.mute = True
try:
    import addon_utils
    addon_utils.enable('io_scene_gltf2', default_set=False, persistent=False)
except Exception as exc:       # noqa: BLE001
    print('glTF addon enable skipped:', exc)
kwargs = dict(filepath=str(OUT / 'SignAvatar.glb'), export_format='GLB', use_selection=True,
              export_animations=True, export_skins=True, export_extras=True)
props = bpy.ops.export_scene.gltf.get_rna_type().properties
for k, v in [('export_animation_mode', 'SCENE'), ('export_anim_scene_split_object', False),
             ('export_force_sampling', True), ('export_frame_step', 1), ('export_def_bones', True)]:
    if k in props:
        kwargs[k] = v
bpy.ops.export_scene.gltf(**kwargs)
for fc in drivers:
    fc.mute = False
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / 'SignAvatar.blend'))
print('ASSETS_SAVED', len(bone_specs), 'bones;', NV, 'vertices', flush=True)
print('DONE', str(OUT), flush=True)
