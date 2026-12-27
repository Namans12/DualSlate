"""DualSlate hero: a laptop and a 14.6-inch tablet, modelled in centimetres and path traced.
X right, Y away from the camera, Z up. Both screens lie in one plane, parallel to the sensor,
so on the finished image each screen is an exact rectangle that the web page can draw on."""
import bpy, bmesh, sys, json, math, argparse
from math import sin, cos, pi, radians, hypot
from mathutils import Vector, Matrix
from bpy_extras.object_utils import world_to_camera_view

ap = argparse.ArgumentParser()
ap.add_argument('--view', default='hero')       # hero | pen | plug
ap.add_argument('--layer', default='all')       # all | base (no cable) | cable
ap.add_argument('--w', type=int, default=1400)
ap.add_argument('--samples', type=int, default=48)
ap.add_argument('--out', default='out.png')
ap.add_argument('--wall', default='')           # wallpaper across both screens
ap.add_argument('--tabscreen', default='')      # something else on the tablet
ap.add_argument('--geo', default='')            # also write the screen, notch and cable positions as JSON
ap.add_argument('--font', default='')
ap.add_argument('--crop', default='')          # l,t,r,b as fractions of the frame
A = ap.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
col = scene.collection

# ---------------------------------------------------------------- mesh helpers
def rrect(w, h, r, n=9):
    """Rounded rectangle, counter-clockwise, centred. r is one radius or (tr, tl, bl, br)."""
    rs = r if isinstance(r, tuple) else (r,) * 4
    pts = []
    for (cx, cy, a0), q in zip(((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)), rs):
        q = max(q, 1e-3)
        for i in range(n + 1):
            a = radians(a0 + 90 * i / n)
            pts.append((cx * (w / 2 - q) + q * cos(a), cy * (h / 2 - q) + q * sin(a)))
    return pts

def inset(w, h, r, d):
    rs = r if isinstance(r, tuple) else (r,) * 4
    return w - 2 * d, h - 2 * d, tuple(max(q - d, 1e-3) for q in rs)

def edge(t, eb, et, n=5):
    """Side profile of a slab of thickness t with a rounded bottom (eb) and top (et) edge: (inset, z)."""
    p = [(eb * (1 - sin(i / n * pi / 2)), eb * (1 - cos(i / n * pi / 2))) for i in range(n + 1)] if eb else [(0, 0)]
    q = [(et * (1 - cos(i / n * pi / 2)), t - et * (1 - sin(i / n * pi / 2))) for i in range(n + 1)] if et else [(0, t)]
    return p + q

def mesh(name, verts, faces, mat, smooth=32):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.validate()
    me.materials.append(mat)
    finish(me, smooth)
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    return ob

def finish(me, smooth=32):
    bm = bmesh.new(); bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me); bm.free()
    me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
    me.set_sharp_from_angle(angle=radians(smooth))
    me.update()

def loft(name, rings, mat, smooth=32):
    n = len(rings[0]); v = [p for r in rings for p in r]; f = []
    for k in range(len(rings) - 1):
        for i in range(n):
            j = (i + 1) % n
            f.append((k * n + i, k * n + j, (k + 1) * n + j, (k + 1) * n + i))
    f.append(tuple(reversed(range(n))))
    f.append(tuple((len(rings) - 1) * n + i for i in range(n)))
    return mesh(name, v, f, mat, smooth)

def slab(name, w, h, r, prof, mat, at=(0, 0, 0), n=9):
    rings = []
    for d, z in prof:
        a, b, q = inset(w, h, r, d)
        rings.append([(x + at[0], y + at[1], z + at[2]) for x, y in rrect(a, b, q, n)])
    return weigh(loft(name, rings, mat))

def weigh(ob):
    m = ob.modifiers.new('flat', 'WEIGHTED_NORMAL'); m.mode = 'FACE_AREA'; m.weight = 100; m.keep_sharp = True
    return ob

def cut(ob, *tools):
    bpy.context.view_layer.objects.active = ob
    ob.modifiers.clear()
    for t in tools:
        m = ob.modifiers.new('cut', 'BOOLEAN')
        m.operation = 'DIFFERENCE'; m.solver = 'EXACT'; m.object = t
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
        ob.modifiers.clear(); ob.data = me
        bpy.data.objects.remove(t)
    finish(ob.data)
    return weigh(ob)

def tube(name, pts, rad, mat, seg=24, ends=True):
    """A tube along pts with (length, angle) UVs, using parallel transport so it never twists."""
    pts = [Vector(p) for p in pts]; n = len(pts)
    tan = [(pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]).normalized() for i in range(n)]
    nor = tan[0].cross(Vector((0, 0, 1)))
    nor = (nor if nor.length > 1e-3 else tan[0].cross(Vector((0, 1, 0)))).normalized()
    v, uv, s = [], [], 0.0
    for i, p in enumerate(pts):
        if i:
            s += (p - pts[i - 1]).length
            nor = (nor - tan[i] * nor.dot(tan[i])).normalized()
        bi = tan[i].cross(nor); r = rad(s) if callable(rad) else rad
        for k in range(seg + 1):
            a = 2 * pi * k / seg
            v.append(p + (nor * cos(a) + bi * sin(a)) * r); uv.append((s, k / seg))
    f = [(i * (seg + 1) + k, i * (seg + 1) + k + 1, (i + 1) * (seg + 1) + k + 1, (i + 1) * (seg + 1) + k)
         for i in range(n - 1) for k in range(seg)]
    me = bpy.data.meshes.new(name); me.from_pydata(v, [], f); me.materials.append(mat)
    lay = me.uv_layers.new(name='UVMap')
    for poly in me.polygons:
        for li in poly.loop_indices: lay.data[li].uv = uv[me.loops[li].vertex_index]
    me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
    ob = bpy.data.objects.new(name, me); col.objects.link(ob)
    return ob

def spline(ctrl, step=.12):
    """Centripetal Catmull-Rom through the control points."""
    P = [Vector(p) for p in ctrl]; P = [P[0] * 2 - P[1]] + P + [P[-1] * 2 - P[-2]]; out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1:i + 3]
        t0 = 0; t1 = t0 + (p1 - p0).length ** .5; t2 = t1 + (p2 - p1).length ** .5; t3 = t2 + (p3 - p2).length ** .5
        n = max(4, int((p2 - p1).length / step))
        for k in range(n):
            t = t1 + (t2 - t1) * k / n
            a1 = p0 * ((t1 - t) / (t1 - t0)) + p1 * ((t - t0) / (t1 - t0))
            a2 = p1 * ((t2 - t) / (t2 - t1)) + p2 * ((t - t1) / (t2 - t1))
            a3 = p2 * ((t3 - t) / (t3 - t2)) + p3 * ((t - t2) / (t3 - t2))
            b1 = a1 * ((t2 - t) / (t2 - t0)) + a2 * ((t - t0) / (t2 - t0))
            b2 = a2 * ((t3 - t) / (t3 - t1)) + a3 * ((t - t1) / (t3 - t1))
            out.append(b1 * ((t2 - t) / (t2 - t1)) + b2 * ((t - t1) / (t2 - t1)))
    return out + [P[-2]]

def group(name, objs, m):
    bpy.context.view_layer.update()
    for o in objs: o.matrix_world = m @ o.matrix_world
    return objs

# ---------------------------------------------------------------- materials
def mat(name, base, rough=.4, metal=0., **kw):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    b.inputs['Base Color'].default_value = (*base, 1)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    for k, v in kw.items():
        b.inputs[k.replace('_', ' ')].default_value = (*v, 1) if isinstance(v, tuple) else v
    return m

def bsdf(m): return next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
def node(m, t, **kw):
    n = m.node_tree.nodes.new(t)
    for k, v in kw.items(): setattr(n, k, v)
    return n

ALU = mat('aluminium', (.62, .62, .67), .40, 1.)
FRAME = mat('frame', (.74, .72, .76), .27, 1.)
BLACK = mat('glass', (.0025, .0025, .004), .07, 0., Coat_Weight=.5, Coat_Roughness=.03)
WELL = mat('well', (.006, .006, .009), .6)
KEY = mat('key', (.010, .010, .014), .42)
LEGEND = mat('legend', (.6, .58, .7), .5, 0., Emission_Color=(.80, .76, 1.), Emission_Strength=.55)
PAD = mat('trackpad', (.58, .58, .64), .44, 1.)
RUBBER = mat('rubber', (.01, .01, .012), .7)
PORT = mat('port', (.004, .004, .005), .5)
STEEL = mat('steel', (.78, .77, .80), .2, 1.)
SHELL = mat('plug', (.83, .82, .87), .34, 1.)
PEN = mat('pen', (.80, .79, .84), .32, 0., Coat_Weight=.35, Coat_Roughness=.15)
NIB = mat('nib', (.25, .25, .28), .5)
LENS = mat('lens', (.004, .006, .02), .02, 0., Coat_Weight=1.)

def braid(name, c1, c2):
    m = mat(name, c1, .55, 0., Sheen_Weight=.25)
    uv = node(m, 'ShaderNodeUVMap'); L = m.node_tree.links
    sep = node(m, 'ShaderNodeSeparateXYZ'); L.new(uv.outputs[0], sep.inputs[0])
    def wave(sign):
        a = node(m, 'ShaderNodeMath', operation='MULTIPLY'); a.inputs[1].default_value = 5.2; L.new(sep.outputs[0], a.inputs[0])
        b = node(m, 'ShaderNodeMath', operation='MULTIPLY'); b.inputs[1].default_value = 7 * sign; L.new(sep.outputs[1], b.inputs[0])
        s = node(m, 'ShaderNodeMath', operation='ADD'); L.new(a.outputs[0], s.inputs[0]); L.new(b.outputs[0], s.inputs[1])
        t = node(m, 'ShaderNodeMath', operation='MULTIPLY'); t.inputs[1].default_value = 2 * pi; L.new(s.outputs[0], t.inputs[0])
        c = node(m, 'ShaderNodeMath', operation='SINE'); L.new(t.outputs[0], c.inputs[0]); return c
    p = node(m, 'ShaderNodeMath', operation='MULTIPLY'); L.new(wave(1).outputs[0], p.inputs[0]); L.new(wave(-1).outputs[0], p.inputs[1])
    h = node(m, 'ShaderNodeMapRange'); h.inputs[1].default_value = -1; h.inputs[2].default_value = 1; L.new(p.outputs[0], h.inputs[0])
    mix = node(m, 'ShaderNodeMix', data_type='RGBA'); mix.inputs[6].default_value = (*c2, 1); mix.inputs[7].default_value = (*c1, 1)
    L.new(h.outputs[0], mix.inputs[0]); L.new(mix.outputs[2], bsdf(m).inputs['Base Color'])
    bump = node(m, 'ShaderNodeBump'); bump.inputs['Strength'].default_value = .5; bump.inputs['Distance'].default_value = .03
    L.new(h.outputs[0], bump.inputs['Height']); L.new(bump.outputs[0], bsdf(m).inputs['Normal'])
    return m
CORD = braid('cord', (1.0, .47, .06), (.80, .27, .02))

def screen_mat(name, path, strength):
    m = mat(name, (0, 0, 0), .12, 0.)
    if path:
        t = node(m, 'ShaderNodeTexImage'); t.image = bpy.data.images.load(path); t.extension = 'EXTEND'
        m.node_tree.links.new(t.outputs[0], bsdf(m).inputs['Emission Color'])
    else:
        bsdf(m).inputs['Emission Color'].default_value = (.08, .05, .3, 1)
    bsdf(m).inputs['Emission Strength'].default_value = strength
    return m

# ---------------------------------------------------------------- shared frame
TILT = radians(12)
N = Vector((0, -cos(TILT), sin(TILT)))         # screens face the viewer along N
U = Vector((0, sin(TILT), cos(TILT)))          # "up" on the screens
STAND = Matrix.Rotation(pi / 2 - TILT, 4, 'X')  # flat model (screen +Z, up +Y) -> standing
LAP_X, TAB_X = -17.45, 18.2
LID = Vector((LAP_X, 21.3, 1.28))              # bottom centre of the lid's front face
TAB_Z = .55 * sin(TILT)
TAB = Vector((TAB_X, (N.dot(LID) - N.z * TAB_Z) / N.y, TAB_Z))   # same plane as the lid
def on_plane(p): return Vector(p).x, U.dot(Vector(p))            # plane coordinates (x, s)

LAP_W, LID_H, LAP_SW, LAP_SH, CHIN = 31.26, 21.0, 30.24, 18.9, 1.42
TAB_W, TAB_H, TAB_SW, TAB_SH = 32.64, 20.86, 31.40, 19.62
lap_s0 = U.dot(LID) + CHIN; tab_s0 = U.dot(TAB) + (TAB_H - TAB_SH) / 2
SCREENS = {
    'laptop': (LAP_X - LAP_SW / 2, lap_s0, LAP_SW, LAP_SH, .28),
    'tablet': (TAB_X - TAB_SW / 2, tab_s0, TAB_SW, TAB_SH, .52),
}
# Frame of the final picture in plane coordinates (cm)
FRAME_L, FRAME_R, FRAME_T, FRAME_B = -41.5, 41.5, 27.6, -8.4
FW, FH = FRAME_R - FRAME_L, FRAME_T - FRAME_B

def notch(y0, n=10):
    """Outline of the camera notch hanging from y0: soft shoulders, 2.1 cm wide, .28 cm deep."""
    pts = []
    for sgn in (-1, 1):
        half = []
        for i in range(n + 1):
            t = i / n; half.append((1.12 - .34 * t, -.28 * (t * t * (3 - 2 * t))))
        pts.append([(sgn * x, y0 + y) for x, y in half])
    return pts[0] + pts[1][::-1]

def panel(name, w, h, r, m, at, uvrect=None, n=10):
    """A flat rounded panel; uvrect maps it to part of the shared wallpaper."""
    pts = rrect(w, h, r, n); me = bpy.data.meshes.new(name)
    me.from_pydata([(x + at[0], y + at[1], at[2]) for x, y in pts], [], [tuple(range(len(pts)))]); me.materials.append(m)
    lay = me.uv_layers.new(name='UVMap'); u0, v0, u1, v1 = uvrect or (0, 0, 1, 1)
    for li, l in enumerate(me.loops):
        x, y = pts[l.vertex_index]
        lay.data[li].uv = (u0 + (x / w + .5) * (u1 - u0), v0 + (y / h + .5) * (v1 - v0))
    ob = bpy.data.objects.new(name, me); col.objects.link(ob); return ob

def wall_uv(k):
    x, s, w, h, _ = SCREENS[k]
    return (x - FRAME_L) / FW, (s - FRAME_B) / FH, (x + w - FRAME_L) / FW, (s + h - FRAME_B) / FH

# ---------------------------------------------------------------- laptop
FONT = bpy.data.fonts.load(A.font) if A.font else None   # key labels; Blender's own font by default
def label(txt, x, y, z, size, m=LEGEND, align='CENTER'):
    c = bpy.data.curves.new('t', 'FONT'); c.body = txt; c.size = size
    if FONT: c.font = FONT
    c.align_x = align; c.align_y = 'CENTER'; c.materials.append(m)
    o = bpy.data.objects.new('t', c); o.location = (x, y, z); col.objects.link(o); return o

def laptop():
    D, T = 21.9, 1.05
    body = slab('base', LAP_W, D, (.55, .55, 1.15, 1.15), edge(T, .42, .07, 7), ALU, (0, D / 2, .1), 12)
    kx, ky, kw, kh = 0, 13.55, 27.72, 11.0
    cut(body,
        slab('c1', kw, kh, .32, [(0, 0), (0, 1)], WELL, (kx, ky, T + .1 - .13)),
        slab('c2', 13.2, 7.05, .42, [(0, 0), (0, 1)], WELL, (0, 4.05, T + .1 - .06)),
        slab('c3', 6.2, .9, .42, [(.18, 0), (0, .4), (0, 1)], WELL, (0, -.22, T + .1 - .16)))
    out = [body,
           slab('well', kw + .02, kh + .02, .32, [(0, 0), (0, .02)], WELL, (kx, ky, T + .1 - .14)),
           slab('groove', 13.22, 7.07, .42, [(0, 0), (0, .01)], PORT, (0, 4.05, T + .1 - .062)),
           slab('pad', 13.12, 6.97, .38, edge(.055, 0, .012, 2), PAD, (0, 4.05, T + .1 - .058))]
    # speaker grilles
    g = mat('grille', (.05, .05, .06), .5, .6)
    dots = []
    for sx in (-1, 1):
        for i in range(6):
            for j in range(62):
                dots.append((sx * 14.72 + (i - 2.5) * .13, ky - kh / 2 + .2 + j * .172 + (i % 2) * .086))
    v, f = [], []
    for x, y in dots:
        b = len(v); v += [(x + .038 * cos(a * pi / 4), y + .038 * sin(a * pi / 4), T + .1 + .0015) for a in range(8)]; f.append(tuple(range(b, b + 8)))
    out.append(mesh('grilles', v, f, g))
    # keyboard: 14.5 units wide, 6 rows
    u, gap, z = 1.905, .27, T + .1 - .125
    rows = [
        [('esc', 1.5)] + [(f'F{i}', 1) for i in range(1, 13)] + [('', 1)],
        [(c, 1) for c in '`1234567890-='] + [('delete', 1.5)],
        [('tab', 1.5)] + [(c, 1) for c in 'QWERTYUIOP[]'] + [('\\', 1)],
        [('caps', 1.75)] + [(c, 1) for c in "ASDFGHJKL;'"] + [('return', 1.75)],
        [('shift', 2.25)] + [(c, 1) for c in 'ZXCVBNM,./'] + [('shift', 2.25)],
        [('fn', 1), ('ctrl', 1), ('alt', 1), ('cmd', 1.25), ('', 5), ('cmd', 1.25), ('alt', 1), ('', 1), ('', 1), ('', 1)],
    ]
    cache = {}
    def key(w, h, x, y):
        k = (round(w, 3), round(h, 3))
        if k not in cache:
            o = slab('key', w, h, .13, edge(.115, 0, .028, 3), KEY, (0, 0, 0), 5); cache[k] = o.data; o.location = (x, y, z); return o
        o = bpy.data.objects.new('key', cache[k]); o.location = (x, y, z); col.objects.link(o); return weigh(o)
    ytop = ky + kh / 2 - .08
    for r, row in enumerate(rows):
        x = -14.5 * u / 2; y = ytop - (r + .5) * 1.81
        for i, (t, w) in enumerate(row):
            cx, kw_, kh_ = x + w * u / 2, w * u - gap, 1.81 - gap
            if r == 5 and i >= 7:
                if i == 8:
                    out += [key(kw_, kh_ / 2 - .03, cx, y + kh_ / 4 + .015), key(kw_, kh_ / 2 - .03, cx, y - kh_ / 4 - .015)]
                else: out.append(key(kw_, kh_ / 2 - .03, cx, y - kh_ / 4 - .015))
            else:
                out.append(key(kw_, kh_, cx, y))
                if t:
                    big = len(t) == 1
                    lx, al = (cx, 'CENTER') if big or t.startswith('F') else ((x + gap / 2 + .16, 'LEFT') if x < 0 else (x + w * u - gap / 2 - .16, 'RIGHT'))
                    out.append(label(t, lx, y if big or t.startswith('F') else y - .36, z + .1165, .62 if big else .34, align=al))
            x += w * u
    # feet, ports on the right-hand side
    for fx in (-13, 13):
        for fy in (2.2, 19.5): out.append(slab('foot', 1.6, .8, .38, [(0, 0), (0, .12)], RUBBER, (fx, fy, 0)))
    # lid
    lid = [slab('lid', LAP_W, LID_H, (1.12, 1.12, .5, .5), edge(.46, .16, .045, 4), ALU, (0, LID_H / 2, -.46), 12),
           slab('bez', LAP_W - .2, LID_H - .2, (1.02, 1.02, .4, .4), edge(.03, 0, .02, 2), BLACK, (0, LID_H / 2, -.012), 12),
           panel('lapscreen', LAP_SW, LAP_SH, .28, LAPSCR, (0, CHIN + LAP_SH / 2, .0205), wall_uv('laptop')),
           slab('cam', .30, .30, .149, [(0, 0), (0, .004)], LENS, (0, LID_H - .36, .018))]
    hinge = tube('hinge', [(-13.4, 0, 0), (13.4, 0, 0)], .40, WELL, 20)
    hinge.matrix_world = Matrix.Translation((0, 21.72, .98))
    group('lid', lid, Matrix.Translation((0, LID.y, LID.z)) @ STAND)
    out += lid + [hinge]
    return group('laptop', out, Matrix.Translation((LAP_X, 0, 0)))

# ---------------------------------------------------------------- tablet
def tablet(m, tex=None):
    W, H, T = TAB_W, TAB_H, .55
    body = slab('tab', W, H, 1.02, [(.075, 0), (.045, .012), (.012, .045), (0, .075), (0, T - .062), (.010, T - .032), (.032, T - .010), (.05, T)], FRAME, (0, H / 2, -T), 14)
    tools = []
    # USB-C port in the middle of the right edge, speaker slots either side
    def side(name, y, w, h, x=W / 2, depth=.35, sg=1):
        o = slab(name, w, h, min(w, h) / 2 - .001, [(0, 0), (0, depth * 2)], PORT)
        o.matrix_world = Matrix.Translation((x - sg * depth, y, -T / 2)) @ Matrix.Rotation(radians(90 * sg), 4, 'Y') @ Matrix.Rotation(pi / 2, 4, 'Z')
        return o
    tools.append(side('usb', H / 2, .90, .30))
    for sg in (1, -1):
        for y0 in (2.6, H - 2.6):
            for k in range(5): tools.append(side('spk', y0 + (k - 2) * .62, .46, .15, sg * W / 2, .12, sg))
    cut(body, *tools)
    out = [body,
           slab('tglass', W - .13, H - .13, .96, edge(.035, 0, .022, 3), BLACK, (0, H / 2, -.018), 14)]
    for x, w in ((-W / 2 + 3.6, 1.5), (-W / 2 + 7.4, 3.4)):      # power, then volume, on the top edge
        o = slab('btn', w, .24, .119, edge(.075, 0, .03, 3), FRAME)
        o.matrix_world = Matrix.Translation((x, H - .02, -T / 2)) @ Matrix.Rotation(-pi / 2, 4, 'X'); out.append(o)
    port = side('pin', H / 2, .62, .09, W / 2 - .12, .1); port.data.materials[0] = STEEL; out.append(port)
    for sg in (1, -1):                                             # antenna breaks
        for y in (5.0, H - 5.0):
            out.append(slab('ant', .012, .09, .001, [(0, 0), (0, T - .12)], mat('ant', (.45, .44, .48), .6), (sg * (W / 2 - .003), y, -T + .06)))
    s = SCREENS['tablet']; y0 = (H - TAB_SH) / 2
    out.append(panel('tabscreen', TAB_SW, TAB_SH, .52, TABSCR, (0, H / 2, .0175), tex or wall_uv('tablet')))
    nt = notch(y0 + TAB_SH + .02)
    out.append(mesh('notch', [(x, y, .0185) for x, y in nt], [tuple(range(len(nt)))], BLACK))
    for x in (-.39, .39): out.append(slab('tcam', .30, .30, .149, [(0, 0), (0, .003)], LENS, (x, y0 + TAB_SH + .10, .0187)))
    return group('tablet', out, m)

# ---------------------------------------------------------------- S Pen, plug and cable
def spen(m):
    prof = [(0, .05), (.10, .062), (.45, .105), (.50, .13), (.62, .16), (1.4, .265), (2.3, .345), (3.1, .388), (3.7, .40), (13.9, .40), (14.2, .385), (14.38, .33), (14.47, .2), (14.48, .02)]
    rings = []
    for x, r in prof:
        ring = []
        for k in range(48):
            a = 2 * pi * k / 48; y, z = r * cos(a), r * sin(a)
            ring.append((x, y, max(z, -.31)))          # one flat side
        rings.append(ring)
    body = loft('pen', rings[4:], PEN, 40); tip = loft('nib', rings[:5], NIB, 40)
    b = slab('pbtn', 1.5, .2, .099, edge(.03, 0, .02, 2), PEN, (4.9, 0, .385)); ring = slab('pring', 1.56, .26, .129, [(0, 0), (0, .012)], NIB, (4.9, 0, .384))
    return group('pen', [body, tip, b, ring], m)

def plug(m):
    """USB-C plug: tongue towards -X, cable leaving towards +X. Origin is where the housing meets the device."""
    def along(name, w, h, r, prof, mt, x):
        o = slab(name, w, h, r, prof, mt); o.matrix_world = Matrix.Translation((x, 0, 0)) @ Matrix.Rotation(pi / 2, 4, 'Y') @ Matrix.Rotation(pi / 2, 4, 'Z'); return o
    shell = along('shell', .825, .24, .119, [(0, 0), (0, .7)], STEEL, -.62)
    body = along('housing', 1.12, .60, .26, edge(2.0, .06, .10, 5), SHELL, .06)
    rib = []
    for i in range(7):
        x = 2.05 + i * .13; r = .265 - i * .011
        rib += [(x, r), (x + .085, r), (x + .09, r - .035), (x + .125, r - .035)]
    rings = [[(x, r * cos(2 * pi * k / 28), r * sin(2 * pi * k / 28)) for k in range(28)] for x, r in rib]
    boot = loft('boot', rings, mat('boot', (.62, .60, .68), .5), 40)
    return group('plug', [shell, body, boot], m)
BOOT_END = 2.95

def cable(gap=0.):
    a = Vector((LAP_X + LAP_W / 2 + .02, 16.6, .60))
    b = TAB + U * (TAB_H / 2) - N * .275 + Vector((TAB_W / 2 + .02 + gap, 0, 0))
    A0, B0 = a + Vector((BOOT_END, 0, 0)), b + Vector((BOOT_END, 0, 0))
    ctrl = [a + Vector((BOOT_END - .5, 0, 0)), A0, A0 + Vector((.9, -.25, -.08)), (5.0, 14.2, .24), (7.6, 11.0, .18), (12.2, 7.2, .18), (18.4, 5.4, .18), (25.0, 6.7, .18),
            (31.0, 10.6, .18), (35.6, 15.0, .2), (38.6, 18.4, .9), (40.0, 20.9, 3.6), (40.0, 22.6, 7.0), (38.9, 23.4, 9.5), B0, b + Vector((BOOT_END - .5, 0, 0))]
    path = spline(ctrl)
    objs = [tube('cord', path, .175, CORD, 28)]
    objs += plug(Matrix.Translation(a)); objs += plug(Matrix.Translation(b) @ STAND)
    return objs, path

# ---------------------------------------------------------------- light, desk, camera
def aim(o, at): o.rotation_euler = (Vector(at) - o.location).to_track_quat('-Z', 'Y').to_euler()
def area(name, loc, at, sx, sy, power, color, spread=180):
    l = bpy.data.lights.new(name, 'AREA'); l.shape = 'RECTANGLE'; l.size, l.size_y = sx, sy; l.energy = power; l.color = color; l.spread = radians(spread)
    o = bpy.data.objects.new(name, l); o.location = loc; aim(o, at); o.visible_camera = False; col.objects.link(o); return o

def skip(light, objs):
    c = bpy.data.collections.new(light.name + ' skips')
    for o in objs: c.objects.link(o)
    light.light_linking.receiver_collection = c
    for k in c.collection_objects: k.light_linking.link_state = 'EXCLUDE'

def world(c, s):
    w = bpy.data.worlds.new('w'); scene.world = w; w.use_nodes = True
    bg = next(n for n in w.node_tree.nodes if n.type == 'BACKGROUND'); bg.inputs[0].default_value = (*c, 1); bg.inputs[1].default_value = s

def desk(cx, cy, rx, ry, base=(.014, .009, .042), rough=.27, inner=.45, fade=True):
    m = mat('desk', base, rough); L = m.node_tree.links
    g = node(m, 'ShaderNodeNewGeometry'); mp = node(m, 'ShaderNodeMapping'); mp.vector_type = 'POINT'
    mp.inputs['Location'].default_value = (-cx / rx, -cy / ry, 0); mp.inputs['Scale'].default_value = (1 / rx, 1 / ry, 0)
    L.new(g.outputs['Position'], mp.inputs[0]); ln = node(m, 'ShaderNodeVectorMath', operation='LENGTH'); L.new(mp.outputs[0], ln.inputs[0])
    r = node(m, 'ShaderNodeMapRange', interpolation_type='SMOOTHERSTEP'); r.inputs[1].default_value = inner; r.inputs[2].default_value = 1.; r.inputs[3].default_value = 1.; r.inputs[4].default_value = 0.
    L.new(ln.outputs['Value'], r.inputs[0])
    tc = node(m, 'ShaderNodeTexCoord'); sp = node(m, 'ShaderNodeSeparateXYZ'); L.new(tc.outputs['Window'], sp.inputs[0])
    f = r.outputs[0]
    for ch, a, b in ((0, 0., .09), (0, 1., .93), (1, 0.005, .13)) if fade else ():
        q = node(m, 'ShaderNodeMapRange', interpolation_type='SMOOTHERSTEP'); q.inputs[1].default_value = a; q.inputs[2].default_value = b
        L.new(sp.outputs[ch], q.inputs[0]); mu = node(m, 'ShaderNodeMath', operation='MULTIPLY'); L.new(f, mu.inputs[0]); L.new(q.outputs[0], mu.inputs[1]); f = mu.outputs[0]
    tr = node(m, 'ShaderNodeBsdfTransparent'); mx = node(m, 'ShaderNodeMixShader')
    L.new(f, mx.inputs[0]); L.new(tr.outputs[0], mx.inputs[1]); L.new(bsdf(m).outputs[0], mx.inputs[2])
    out = next(n for n in m.node_tree.nodes if n.type == 'OUTPUT_MATERIAL'); L.new(mx.outputs[0], out.inputs[0])
    k = 160 if fade else 900; return mesh('desk', [(-k, -k, 0), (k, -k, 0), (k, k, 0), (-k, k, 0)], [(0, 1, 2, 3)], m)

def camera(loc, rot, lens, sx=0, sy=0):
    c = bpy.data.cameras.new('cam'); c.sensor_width = 36; c.sensor_fit = 'HORIZONTAL'; c.lens = lens; c.shift_x, c.shift_y = sx, sy; c.clip_end = 2000; c.clip_start = .5
    o = bpy.data.objects.new('cam', c); o.location = loc; o.rotation_euler = rot; col.objects.link(o); scene.camera = o; return o

def plane_point(x, s):
    d = N.dot(LID); return Vector((x, 0, 0)) + N * d + U * s

LAPSCR = screen_mat('lapscr', A.wall, 1.15)
TABSCR = screen_mat('tabscr', A.tabscreen or A.wall, 1.15)

def hero():
    global FW, FH
    lap = laptop(); tab = tablet(Matrix.Translation(TAB) @ STAND); cord, path = cable()
    pen = spen(Matrix.Translation((9.2, 13.9, .31)) @ Matrix.Rotation(radians(-9), 4, 'Z'))
    dsk = desk(0, 12, 62, 40)
    world((.050, .036, .13), 1.0)
    glass = [o for o in col.objects if o.type == 'MESH' and o.data.materials and o.data.materials[0] == BLACK]
    k = area('key', (-46, -52, 96), (-6, 10, 6), 90, 60, 90000, (.93, .91, 1.))
    area('back', (0, 92, 74), (0, 14, 4), 170, 34, 62000, (.80, .76, 1.))
    v = area('violet', (-98, 22, 34), (-20, 14, 8), 40, 60, 42000, (.42, .30, 1.))
    skip(k, glass)
    t = area('teal', (100, 26, 36), (24, 16, 8), 40, 60, 38000, (.22, .86, .80))
    skip(t, cord + [dsk])
    skip(v, [dsk])
    w = area('warm', (30, -70, 22), (14, 8, 2), 60, 24, 7000, (1., .62, .34))
    skip(w, glass)
    DIST, SC = 150., 25.0
    cam = camera(plane_point(0, SC) + N * DIST, (pi / 2 - TILT, 0, 0), 36 * DIST / FW, ((FRAME_L + FRAME_R) / 2) / FW, ((FRAME_T + FRAME_B) / 2 - SC) / FW)
    scene.render.resolution_x = A.w; scene.render.resolution_y = round(A.w * FH / FW)
    if A.layer == 'base':
        for o in cord: o.hide_render = True
    if A.layer == 'cable':
        keep = set(cord)
        for o in list(col.objects):
            if o.type in ('MESH', 'FONT') and o not in keep: o.is_holdout = o is not dsk
    if A.geo:
        bpy.context.view_layer.update()
        def pc(x, s): return round((x - FRAME_L) / FW * 100, 4), round((FRAME_T - s) / FH * 100, 4)
        geo = {'aspect': [FW, FH], 'screens': {}, 'cord': []}
        for k, (x, s, w, h, r) in SCREENS.items():
            l, t = pc(x, s + h); geo['screens'][k] = {'left': l, 'top': t, 'width': round(w / FW * 100, 4), 'height': round(h / FH * 100, 4), 'cm': [round(x - FRAME_L, 4), round(FRAME_T - s - h, 4), w, h, r]}
        geo['notch'] = [[round(TAB_X + x - FRAME_L, 3), round(FRAME_T - (tab_s0 + TAB_SH + y), 3)] for x, y in notch(0)]
        for p in path[::14] + [path[-1]]:
            c = world_to_camera_view(scene, cam, p); geo['cord'].append([round(c.x * FW, 3), round((1 - c.y) * FH, 3)])
        json.dump(geo, open(A.geo, 'w'), indent=1)

def look(loc, at, lens, fstop, focus):
    """A close-up camera with real depth of field (the scene is in centimetres, so f-stops are divided by 100)."""
    global FW, FH
    c = camera(loc, (0, 0, 0), lens); aim(c, at); bpy.context.view_layer.update()
    d = c.data.dof; d.use_dof = True; d.aperture_fstop = fstop / 100
    d.focus_distance = (Vector(focus) - Vector(loc)).dot((c.matrix_world.to_3x3() @ Vector((0, 0, -1))).normalized())
    scene.render.resolution_x = A.w; scene.render.resolution_y = round(A.w * .8); return c

def glassy(): return [o for o in col.objects if o.type == 'MESH' and o.data.materials and o.data.materials[0] in (BLACK, TABSCR, LENS)]

def penview():
    R = Matrix.Rotation(radians(-13), 4, 'Z')
    tablet(Matrix.Translation((0, 0, .60)) @ R @ Matrix.Translation((0, -TAB_H / 2, 0)), (0, 0, 1, 1))
    tip = R @ Vector((8.5, -1.3, 0)) + Vector((0, 0, .66))
    spen(Matrix.Translation(tip) @ Matrix.Rotation(radians(30), 4, 'Z') @ Matrix.Rotation(radians(-49), 4, 'Y'))
    d = desk(0, 0, 200, 200, rough=.34, inner=.2, fade=False)
    world((.050, .036, .13), 1.0)
    g = glassy()
    k = area('key', (-34, -16, 58), (8, 2, 5), 40, 26, 30000, (.95, .93, 1.))
    v = area('violet', (-12, 60, 26), (10, 2, 6), 50, 16, 26000, (.52, .40, 1.))
    w = area('warm', (52, -14, 20), (11, 2, 6), 14, 30, 11000, (1., .60, .30))
    skip(k, g); skip(v, g + [d]); skip(w, g + [d])
    look((9.5, -36, 25), (3.7, -.6, 2.5), 60, 4.6, tip)

def plugview():
    tab = tablet(Matrix.Translation(TAB) @ STAND); cord, path = cable(.17)
    d = desk(0, 12, 200, 200, rough=.27, inner=.2, fade=False)
    world((.050, .036, .13), 1.0)
    g = glassy(); b = TAB + U * (TAB_H / 2) - N * .275 + Vector((TAB_W / 2, 0, 0))
    k = area('key', (b.x + 26, b.y - 44, 58), b, 46, 22, 26000, (.95, .93, 1.))
    v = area('back', (b.x + 46, b.y + 40, 34), b, 40, 20, 24000, (.55, .44, 1.))
    w = area('warm', (b.x + 50, b.y - 16, 4), b, 14, 24, 7000, (1., .60, .30))
    f = area('front', b + Vector((-37, -39, 15)), b, 22, 13, 6200, (.90, .87, 1.))
    for l in (k, f): skip(l, g)
    for l in (v, w): skip(l, g + [d])
    look(b + Vector((18.5, -23, 7.5)), b + Vector((1.5, 0, -1.15)), 96, 4.6, b + Vector((1.0, -.2, 0)))

{'hero': hero, 'pen': penview, 'plug': plugview}[A.view]()

# ---------------------------------------------------------------- render
scene.render.engine = 'CYCLES'
p = bpy.context.preferences.addons['cycles'].preferences; p.compute_device_type = 'METAL'; p.get_devices()
for d in p.devices: d.use = d.type == 'METAL'
cy = scene.cycles; cy.device = 'GPU'; cy.samples = A.samples; cy.use_adaptive_sampling = True; cy.adaptive_threshold = .015
cy.use_denoising = True; cy.denoiser = 'OPENIMAGEDENOISE'; cy.max_bounces = 8; cy.caustics_reflective = False; cy.caustics_refractive = False
cy.sample_clamp_indirect = 6
scene.render.film_transparent = A.view == 'hero'; cy.film_transparent_glass = False
scene.view_settings.view_transform = 'AgX'; scene.view_settings.look = 'AgX - Medium High Contrast'; scene.view_settings.exposure = 0
im = scene.render.image_settings; im.file_format = 'PNG'; im.color_mode = 'RGBA'; im.color_depth = '16' if A.samples > 100 else '8'
scene.render.filepath = A.out
if A.crop:
    l, t, r, b = map(float, A.crop.split(',')); R = scene.render
    R.use_border = R.use_crop_to_border = True; R.border_min_x, R.border_max_x, R.border_min_y, R.border_max_y = l, r, 1 - b, 1 - t
bpy.ops.render.render(write_still=True)
