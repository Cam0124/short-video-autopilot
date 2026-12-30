"""Building kit for the absurd explainer channel: felt materials, characters, props, sets, light, camera and the render loop.
An episode imports this, builds its shots and calls render(). Everything is made in code, so there are no asset files."""
import bpy, bmesh, math, random, sys, os, time, json
import numpy as np
from mathutils import Vector, Matrix, Euler, noise
STYLE = os.environ.get('STYLE', 'toy')   # glossy toys; the ducks are fluffy in every style
FPS = 24   # an episode can set its own: "fps" in its json
R = random.Random(7)
bpy.ops.wm.read_factory_settings(use_empty=True)
scn = bpy.context.scene
COL = scn.collection
T, C, F, P = (STYLE == s for s in ('toy', 'clay', 'felt', 'paper'))

# ---------- colours ----------
PAL = {
    'toy':   dict(white='#f7f3ea', beak='#ff8a14', foot='#ff7a10', wall='#ffcf4d', roof='#e2503f', trim='#fffaf0', door='#1f8f8a', glass='#8fd3ff', brick='#c8553d', grass='#69b83f', leaf='#3f9b45', trunk='#8a5a35', dirt='#7a4a2c', path='#e8cfa4', cloud='#ffffff', rope='#d9b27a', head='#0f7a4d', body2='#a58a72', hill='#7cc653', shutter='#2aa39d'),
    'clay':  dict(white='#f3eee2', beak='#f08a24', foot='#ea7a1c', wall='#e98f8a', roof='#5d6fb0', trim='#f7ead2', door='#d8483a', glass='#a9d8e6', brick='#b9604a', grass='#8fae4a', leaf='#5f8f4e', trunk='#8c6244', dirt='#6e4630', path='#dcbf95', cloud='#f7f2ea', rope='#caa06a', head='#2c7a55', body2='#9b8068', hill='#a3bb5c', shutter='#f2c04b'),
    'felt':  dict(white='#f6f1e6', beak='#f2922e', foot='#ee8428', wall='#9fc9d9', roof='#c9503f', trim='#fbf3e2', door='#e8b23a', glass='#ffe9a8', brick='#b5654d', grass='#7fae5a', leaf='#4f8a5b', trunk='#8b6446', dirt='#6d4a36', path='#e4cda6', cloud='#fbf8f2', rope='#d8503f', head='#2f7f5a', body2='#a08873', hill='#93bb68', shutter='#e2705a'),
    'paper': dict(white='#fdfaf3', beak='#ff9a2b', foot='#ff8a1f', wall='#f6d6b8', roof='#e4572e', trim='#fffdf6', door='#2e6f95', glass='#ffe08a', brick='#c1440e', grass='#7cb87a', leaf='#2f8f6b', trunk='#9a6a43', dirt='#8a5a3c', path='#f2dcb3', cloud='#ffffff', rope='#5b4636', head='#1f7a5c', body2='#b59a7f', hill='#9ccb8e', shutter='#2e6f95'),
}[STYLE]
def lin(h, k=1.0):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return tuple((x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4) * k for x in c) + (1,)

# ---------- materials ----------
BOIL = []   # noise nodes that jump every other frame, like clay touched between photos
def mat(name, color, gloss=.35, bump=1.0, sss=.0, emit=0, rough=None, alpha=None, look=None):
    T, C, F = ((look or STYLE) == s for s in ('toy', 'clay', 'felt'))
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; N, L = nt.nodes, nt.links
    b = next(n for n in N if n.type == 'BSDF_PRINCIPLED')
    base = lin(color) if isinstance(color, str) else color
    b.inputs['Base Color'].default_value = base
    if emit:
        b.inputs['Emission Color'].default_value = base; b.inputs['Emission Strength'].default_value = emit
    geo = N.new('ShaderNodeTexCoord'); vec = geo.outputs['Object']
    def noise_(scale, detail=3, distort=0.):
        n = N.new('ShaderNodeTexNoise'); n.noise_dimensions = '4D'; n.inputs['Scale'].default_value = scale; n.inputs['Detail'].default_value = detail
        n.inputs['Distortion'].default_value = distort; L.new(vec, n.inputs['Vector']); return n
    def bump_(h, strength, dist, prev=None):
        u = N.new('ShaderNodeBump'); u.inputs['Strength'].default_value = strength; u.inputs['Distance'].default_value = dist
        L.new(h, u.inputs['Height']);
        if prev: L.new(prev.outputs[0], u.inputs['Normal'])
        return u
    def vary(amount, scale):   # blotchy colour
        n = noise_(scale, 2); r = N.new('ShaderNodeMapRange'); r.inputs[1].default_value = .3; r.inputs[2].default_value = .7
        r.inputs[3].default_value = 1 - amount; r.inputs[4].default_value = 1 + amount * .6
        L.new(n.outputs[0], r.inputs[0]); h = N.new('ShaderNodeHueSaturation'); h.inputs['Color'].default_value = base
        L.new(r.outputs[0], h.inputs['Value']); L.new(h.outputs[0], b.inputs['Base Color']); return n
    if T:
        b.inputs['Roughness'].default_value = rough if rough is not None else gloss
        b.inputs['Coat Weight'].default_value = .35 if gloss < .5 else 0; b.inputs['Coat Roughness'].default_value = .12
        b.inputs['Subsurface Weight'].default_value = sss; b.inputs['Subsurface Radius'].default_value = (.08, .05, .035); b.inputs['Subsurface Scale'].default_value = .6
    elif C:
        b.inputs['Roughness'].default_value = rough if rough is not None else .52
        b.inputs['Specular IOR Level'].default_value = .42
        b.inputs['Subsurface Weight'].default_value = .12; b.inputs['Subsurface Radius'].default_value = (.08, .045, .03); b.inputs['Subsurface Scale'].default_value = .4
        vary(.10, 2.2)
        if bump:
            lump = noise_(4.2, 2); BOIL.append(lump.inputs['W'])
            u = bump_(lump.outputs[0], .55 * bump, .16)
            # fingerprints: fine curved ridges that show only in patches
            w = N.new('ShaderNodeTexWave'); w.wave_type = 'RINGS'; w.inputs['Scale'].default_value = 11; w.inputs['Distortion'].default_value = 5; w.inputs['Detail Scale'].default_value = .6
            L.new(vec, w.inputs['Vector'])
            mask = noise_(2.6, 1); BOIL.append(mask.inputs['W'])
            r = N.new('ShaderNodeMapRange'); r.inputs[1].default_value = .5; r.inputs[2].default_value = .62; L.new(mask.outputs[0], r.inputs[0])
            x = N.new('ShaderNodeMath'); x.operation = 'MULTIPLY'; L.new(w.outputs[1], x.inputs[0]); L.new(r.outputs[0], x.inputs[1])
            u = bump_(x.outputs[0], .22 * bump, .012, u)
            u = bump_(noise_(55, 3).outputs[0], .16 * bump, .012, u); L.new(u.outputs[0], b.inputs['Normal'])
    elif F:
        b.inputs['Roughness'].default_value = rough if rough is not None else 1.; b.inputs['Specular IOR Level'].default_value = .5 if rough is not None and rough < .4 else .08
        b.inputs['Sheen Weight'].default_value = 0 if rough is not None and rough < .4 else .6; b.inputs['Sheen Roughness'].default_value = .5
        b.inputs['Sheen Tint'].default_value = tuple(min(1, c * .6 + .4) for c in base[:3]) + (1,)
        if rough is None or rough > .4:
            vary(.12, 14)
            u = bump_(noise_(38, 3, 1.5).outputs[0], .5, .02); u = bump_(noise_(9, 2).outputs[0], .3, .05, u); L.new(u.outputs[0], b.inputs['Normal'])
    else:
        b.inputs['Roughness'].default_value = rough if rough is not None else .85; b.inputs['Specular IOR Level'].default_value = .25
        vary(.05, 1.4)
        u = bump_(noise_(42, 6).outputs[0], .28, .012); u = bump_(noise_(240, 2).outputs[0], .25, .004, u); L.new(u.outputs[0], b.inputs['Normal'])
    m.diffuse_color = base
    return m

M = {k: mat(k, v, gloss=.55 if k in ('grass', 'hill', 'dirt', 'path', 'trunk', 'leaf', 'brick', 'cloud') else .32, sss=.15 if k in ('white', 'beak', 'foot', 'cloud') else 0) for k, v in PAL.items()}
PLUSH = dict(white='#f6f1e6', beak='#f2922e', foot='#ee8428', head='#2f7f5a', body2='#a08873', ring='#f5f2ea', blueduck='#3d8bff')   # what ducks are made of
M['black'] = mat('black', '#0c0a0c', gloss=.12, bump=0, rough=.12)
M['eye'] = mat('eye', '#ffffff', gloss=.12, bump=0, rough=.18)
M['lid'] = mat('lid', {'toy': '#f3b877', 'clay': '#e8b27c', 'felt': '#eab583', 'paper': '#ffc58a'}[STYLE])
M['ring'] = mat('ring', '#f5f2ea'); M['blueduck'] = mat('blueduck', '#3d8bff'); M['mouth'] = mat('mouth', '#7a1f2b', bump=0); M['tongue'] = mat('tongue', '#f0788a')
M['glass'] = mat('glass', PAL['glass'], gloss=.05, bump=0, rough=.1, emit=.25 if not F and not P else .5)
M.update({k: mat(k, v, look='felt') for k, v in PLUSH.items()})
M['tuft'] = mat('tuft', PAL['grass'], gloss=.6)
M['tuft2'] = mat('tuft2', {'toy': '#8fd14f', 'clay': '#a9c45e', 'felt': '#9cc46f', 'paper': '#a7d59b'}[STYLE], gloss=.6)
M['pink'] = mat('pink', '#ff7aa8'); M['yellow'] = mat('yellow', '#ffd23f'); M['bread'] = mat('bread', '#d99a52')
M['wall2'] = mat('wall2', {'toy': '#ff9eb5', 'clay': '#8fb7a5', 'felt': '#e9b7a0', 'paper': '#bcd9e6'}[STYLE])

# ---------- one build, many renderers ----------
# Two machines never build quite the same tree or fur (the melting step differs by processor), so frames from different machines
# would flicker. One machine builds everything with --build store.blend; the others only load it with --store store.blend.
STORE, KEPT, SEEN, DEPTH = {}, {}, {}, [0]
def _flag(n): return sys.argv[sys.argv.index(n) + 1] if n in sys.argv else None
if _flag('--store'):
    with bpy.data.libraries.load(os.path.abspath(_flag('--store'))) as (src, dst): dst.meshes = src.meshes
    STORE = {m['key']: m for m in dst.meshes}
def kept(fn):
    def run(*a, **k):
        if DEPTH[0]: return fn(*a, **k)
        plain = all(isinstance(x, (int, float, str, bool, tuple, type(None))) for x in [*a, *k.values()])
        key = fn.__name__ + (repr(a) + repr(sorted(k.items())) if plain else '#')
        if not plain: SEEN[key] = SEEN.get(key, 0) + 1; key += str(SEEN[key])
        if key in KEPT: return KEPT[key]
        if key in STORE: me = STORE[key]
        else:
            if STORE: print('Error: not in the store:', key, flush=True)
            DEPTH[0] += 1
            try: me = fn(*a, **k)
            finally: DEPTH[0] -= 1
        me['key'] = key; KEPT[key] = me; return me
    return run

# ---------- geometry helpers ----------
class Geo:
    """Collects parts with materials into one mesh."""
    def __init__(s): s.bm = bmesh.new(); s.mats = []
    def slot(s, m):
        if M[m] not in s.mats: s.mats.append(M[m])
        return s.mats.index(M[m])
    def _paint(s, faces, m, smooth):
        k = s.slot(m)
        for f in faces: f.material_index = k; f.smooth = smooth
    def ball(s, at, r, m, rot=(0, 0, 0), seg=32, smooth=None, shape=None):
        if P and not smooth: seg = min(seg, 10)
        ret = bmesh.ops.create_uvsphere(s.bm, u_segments=seg, v_segments=max(5, seg // 2), radius=1)
        vs = ret['verts']; r = (r, r, r) if np.isscalar(r) else r
        if shape:
            for v in vs: v.co = shape(v.co)
        mtx = Matrix.Translation(at) @ Euler(rot).to_matrix().to_4x4() @ Matrix.Diagonal((*r, 1))
        bmesh.ops.transform(s.bm, matrix=mtx, verts=vs)
        s._paint({f for v in vs for f in v.link_faces}, m, (not P) if smooth is None else smooth); return vs
    def box(s, at, size, m, rot=(0, 0, 0), bevel=None, taper=1):
        ret = bmesh.ops.create_cube(s.bm, size=1); vs = ret['verts']
        for v in vs:
            if v.co.z > 0: v.co.x *= taper; v.co.y *= taper
        j = {'toy': 0, 'clay': .018, 'felt': .005, 'paper': .004}[STYLE]
        bmesh.ops.transform(s.bm, matrix=Matrix.Translation(at) @ Euler([a + R.uniform(-j, j) for a in rot]).to_matrix().to_4x4() @ Matrix.Diagonal((*size, 1)), verts=vs)
        bv = bevel if bevel is not None else min(size) * {'toy': .22, 'clay': .42, 'felt': .4, 'paper': 0}[STYLE]
        faces = dict.fromkeys(f for v in vs for f in v.link_faces)
        if bv > 0:
            edges = list(dict.fromkeys(e for v in vs for e in v.link_edges))
            out = bmesh.ops.bevel(s.bm, geom=edges, offset=min(bv, min(size) * .48), segments=2 if min(size) < .12 else 3, profile=.5, affect='EDGES')
            faces = dict.fromkeys([f for f in faces if f.is_valid] + list(out['faces']) + [f for v in out['verts'] for f in v.link_faces])
        s._paint(faces, m, not P)
    def prism(s, pts, y0, y1, m):   # an outline in x,z pushed along y
        a = [s.bm.verts.new((x, y0, z)) for x, z in pts]; b = [s.bm.verts.new((x, y1, z)) for x, z in pts]
        fs = [s.bm.faces.new(a), s.bm.faces.new(b[::-1])] + [s.bm.faces.new((a[i], b[i], b[(i + 1) % len(a)], a[(i + 1) % len(a)])) for i in range(len(a))]
        s._paint(fs, m, False)
    def tube(s, p, q, r, m, r2=None, seg=10):
        p, q = Vector(p), Vector(q); d = q - p
        ret = bmesh.ops.create_cone(s.bm, segments=seg if not P or seg == 40 else 6, radius1=r, radius2=r if r2 is None else r2, depth=d.length, cap_ends=True)
        vs = ret['verts']; bmesh.ops.transform(s.bm, matrix=Matrix.Translation((p + q) / 2) @ d.to_track_quat('Z', 'Y').to_matrix().to_4x4(), verts=vs)
        s._paint({f for v in vs for f in v.link_faces}, m, not P)
    def add(s, mesh, m=None):   # take in a finished mesh
        k = len(s.bm.faces); s.bm.from_mesh(mesh); s.bm.faces.ensure_lookup_table()
        if m: s._paint(s.bm.faces[k:], m, not P)
    @kept
    def mesh(s, name):
        bmesh.ops.recalc_face_normals(s.bm, faces=s.bm.faces); me = bpy.data.meshes.new(name); s.bm.to_mesh(me)
        for x in s.mats: me.materials.append(x)
        s.bm.free(); return me

def obj(me, name='o', at=(0, 0, 0), parent=None):
    o = bpy.data.objects.new(name, me); COL.objects.link(o); o.location = at; o.parent = parent; return o

@kept
def fuse(build, voxel, smooth=6, faces=None, lumps=0):
    """Melts overlapping shapes into one skin."""
    g = Geo(); build(g); me = g.mesh('raw'); o = obj(me)
    r = o.modifiers.new('r', 'REMESH'); r.mode = 'VOXEL'; r.voxel_size = voxel; r.use_smooth_shade = not P
    if smooth: s = o.modifiers.new('s', 'SMOOTH'); s.factor = .5; s.iterations = smooth
    if faces: d = o.modifiers.new('d', 'DECIMATE'); d.ratio = 1; d.use_collapse_triangulate = True
    dg = bpy.context.evaluated_depsgraph_get(); n = len(o.evaluated_get(dg).data.polygons)
    if faces: d.ratio = min(1, faces / max(1, n * 2)); dg = bpy.context.evaluated_depsgraph_get()
    out = bpy.data.meshes.new_from_object(o.evaluated_get(dg)); bpy.data.objects.remove(o)
    if lumps:
        for v in out.vertices: v.co += Vector(noise.noise_vector(v.co * 2.4)) * lumps
    out.polygons.foreach_set('use_smooth', [not P] * len(out.polygons)); return out

FIB = {}
def fibre(m):
    if m.name.split('.')[0] not in PLUSH and not F or not any(n.type == 'BSDF_PRINCIPLED' for n in m.node_tree.nodes): return m
    if m.name not in FIB:
        c = m.copy(); nt = c.node_tree; out = next(n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL'); b = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
        tr, mx = nt.nodes.new('ShaderNodeBsdfTranslucent'), nt.nodes.new('ShaderNodeMixShader'); tr.inputs[0].default_value = b.inputs['Base Color'].default_value; mx.inputs[0].default_value = .5
        b.inputs['Emission Color'].default_value = b.inputs['Base Color'].default_value; b.inputs['Emission Strength'].default_value = .28 if m.name in ('white', 'cloud') else .04; nt.links.new(b.outputs[0], mx.inputs[1]); nt.links.new(tr.outputs[0], mx.inputs[2]); nt.links.new(mx.outputs[0], out.inputs[0]); FIB[m.name] = c
    return FIB[m.name]
def strands(me, count, length, width, seed=0, curl=.6, up=0, skip=(), clear=()):
    """Loose fibres as thin triangles, coloured like the face they grow from (felt), or grass when `up` is 1."""
    rng = np.random.default_rng(seed); me.calc_loop_triangles(); n = len(me.loop_triangles)
    tri = np.empty(n * 3, 'i'); me.loop_triangles.foreach_get('vertices', tri); tri = tri.reshape(-1, 3)
    mi = np.empty(n, 'i'); me.loop_triangles.foreach_get('material_index', mi)
    co = np.empty(len(me.vertices) * 3, 'f'); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
    a, b, c = co[tri[:, 0]], co[tri[:, 1]], co[tri[:, 2]]; nr = np.cross(b - a, c - a); area = np.linalg.norm(nr, axis=1); nr /= area[:, None] + 1e-9
    w = area.copy()
    bad = [i for i, m in enumerate(me.materials) if m and m.name.split('.')[0] in skip]; w[np.isin(mi, bad)] = 0
    pick = rng.choice(n, count, p=w / w.sum()); u, v = rng.random((2, count)); f = u + v > 1; u[f], v[f] = 1 - u[f], 1 - v[f]
    p = a[pick] + (b - a)[pick] * u[:, None] + (c - a)[pick] * v[:, None]; nn = nr[pick]
    if up: nn = nn * (1 - up) + np.array([0, 0, 1.]) * up
    t = rng.normal(size=(count, 3)); t -= nn * (t * nn).sum(1)[:, None]; t /= np.linalg.norm(t, axis=1)[:, None] + 1e-9
    s = np.cross(nn, t); L = (length * rng.uniform(.45, 1.15, count))[:, None]
    mid = p + nn * L * .55 + t * L * curl * .35; tip = p + nn * L * (.9 - .35 * curl) + t * L * curl * 1.1
    V = np.stack([p - s * width, p + s * width, mid - s * width * .8, mid + s * width * .8, tip], 1).reshape(-1, 3)
    for e, rad in clear:   # nothing grows across an eye
        hit = (np.linalg.norm(tip - e, axis=1) < rad) | (np.linalg.norm(mid - e, axis=1) < rad); V[np.repeat(hit, 5)] = 0
    k = np.arange(count)[:, None] * 5; F3 = np.concatenate([k + [0, 1, 3], k + [0, 3, 2], k + [2, 3, 4]], 1).reshape(-1, 3)
    out = bpy.data.meshes.new('fibres'); out.from_pydata(V.tolist(), [], F3.tolist())
    out.polygons.foreach_set('material_index', np.repeat(mi[pick], 3))
    for m in me.materials: out.materials.append(fibre(m))
    return out

@kept
def join(meshes, name):
    bm = bmesh.new(); mats = []
    for me in meshes:
        k = len(bm.faces); bm.from_mesh(me); bm.faces.ensure_lookup_table(); idx = []
        for m in me.materials:
            if m not in mats: mats.append(m)
            idx.append(mats.index(m))
        if idx:
            for f in bm.faces[k:]: f.material_index = idx[min(f.material_index, len(idx) - 1)]
    out = bpy.data.meshes.new(name); bm.to_mesh(out); bm.free()
    for m in mats: out.materials.append(m)
    return out

# ---------- the duck (faces -Y, feet at z 0, about 1.25 tall) ----------
EYES = [(s * .118, -.475, 1.075) for s in (-1, 1)]
def torso(g):
    g.ball((0, .02, .47), (.30, .43, .29), 'white', seg=28); g.ball((0, -.17, .5), (.25, .25, .27), 'white', seg=24)
    g.ball((0, .40, .60), (.17, .2, .12), 'white', (.55, 0, 0), seg=20); g.ball((0, .56, .73), (.075, .13, .05), 'white', (.8, 0, 0), seg=16)
    for k in range(4): g.ball((0, -.20 - .02 * k, .66 + .05 * k), .165 - .004 * k, 'white', seg=20)
    g.ball((0, -.30, 1.0), (.262, .25, .245), 'white', seg=28)
    for s in (-1, 1): g.ball((s * .13, -.38, .93), .145, 'white', seg=20)
def bill(g, open_=0.):
    def flat(v):   # wide and flat at the tip, thicker at the face
        k = max(0, min(1, (-v.y + 1) / 2)); return Vector((v.x * (.80 + .35 * k), v.y, v.z * (1.25 - .75 * k) + .28 * k * k))
    g.ball((0, -.63, .945), (.135, .185, .055), 'beak', (.10, 0, 0), seg=24, shape=flat)
    g.ball((0, -.60, .902), (.115, .15, .034), 'beak', (.16 + open_, 0, 0), seg=20, shape=flat)
    for s in (-1, 1): g.ball((s * .035, -.655, 1.000), (.009, .016, .006), 'black', seg=8)
EYE = 48 if T else 24
def eyes(g, lid=.45, look=(0, 0)):
    for s, e in zip((-1, 1), EYES):
        if lid >= .85:   # shut: one round lid with a lash line, as a pupil would poke through
            g.ball(e, .104, 'lid', seg=EYE, smooth=True)
            arc = [Vector(e) + .106 * Vector((math.sin(a) * math.cos(b), -math.cos(a) * math.cos(b), math.sin(b))) for a, b in ((q, -.08 - .34 * math.cos(q)) for q in np.linspace(-1.15, 1.15, 11))]
            for p, q in zip(arc, arc[1:]): g.tube(p, q, .0085, 'black', seg=8)
            continue
        g.ball(e, .098, 'eye', seg=EYE, smooth=True)
        d = Vector((s * .05 + look[0], -1, .02 + look[1])).normalized()
        g.ball(Vector(e) + d * .050, (.063, .063, .063), 'black', seg=EYE, smooth=True)
        g.ball(Vector(e) + d * .106 + Vector((.02, 0, .012)), .013, 'eye', seg=8, smooth=True)
        # the lid is the front half of a slightly bigger ball, turned down over the eye
        bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=EYE, v_segments=EYE // 2, radius=.104)
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, 0, 0), plane_no=(0, 0, 1), clear_inner=True)
        bmesh.ops.transform(bm, matrix=Matrix.Translation(e) @ Euler((lid * 1.9 - .68, s * .10, 0)).to_matrix().to_4x4(), verts=bm.verts)
        me = bpy.data.meshes.new('lid'); bm.to_mesh(me); bm.free(); g.add(me, 'lid')
def wing(g, s, angle, sweep=0.):
    """Open wing: overlapping rounded feathers in two rows from the shoulder, raised by `angle`."""
    base = Matrix.Translation((s * .22, -.06, .60)) @ Euler((0, -s * angle, 0)).to_matrix().to_4x4()
    def put(at, r, rot):
        m = base @ Matrix.Translation((s * at[0], at[1], at[2])) @ Euler((0, 0, s * rot)).to_matrix().to_4x4()
        g.ball(m.to_translation(), r, 'white', m.to_euler(), seg=16)
    put((.22, 0, 0), (.30, .14, .06), -.05)
    for k in range(7):
        u = k / 6; put((.12 + .56 * u, .13 + .05 * (1 - u), -.012 - .002 * k), (.085, .33 - .07 * u, .02), -.15 - 1.05 * u * u)
    for k in range(5):
        u = k / 4; put((.10 + .42 * u, .07, .018), (.08, .19, .022), -.1 - .7 * u)
def folded(g):
    for s in (-1, 1):
        g.ball((s * .285, .06, .52), (.06, .27, .165), 'white', (.22, 0, s * .1), seg=20)
        for k in range(3): g.ball((s * (.30 - .02 * k), .25 + .06 * k, .47 + .05 * k), (.035, .17, .06), 'white', (.3, 0, s * .16), seg=14)
def feet(g, hang=False):
    for s in (-1, 1):
        x = s * .13
        if hang:
            g.tube((x, .10, .24), (x, .22, .06), .022, 'foot')
            for a in (-.45, 0, .45): g.ball((x + .05 * a, .27, -.02), (.03, .025, .10), 'foot', (.5, a, 0), seg=10)
        else:
            g.tube((x, -.02, .24), (x, -.02, .03), .024, 'foot')
            for a in (-.5, 0, .5): g.ball((x + math.sin(a) * .09, -.02 - math.cos(a) * .09, .022), (.03, .1, .016), 'foot', (0, 0, a), seg=10)
            g.ball((x, -.09, .016), (.075, .07, .011), 'foot', seg=12)

@kept
def beak(o=0.):   # a beak on its own that can open wide, for yawns and shouting; o from 0 to 1
    def flat(v): k = max(0, min(1, (-v.y + 1) / 2)); return Vector((v.x * (.80 + .35 * k), v.y, v.z * (1.25 - .75 * k) + .28 * k * k))
    g = Geo(); hinge = Vector((0, -.47, .92))
    def part(at, r, m, tilt, turn, shape=flat, **k):
        vs = g.ball(at, r, m, (tilt, 0, 0), seg=28, shape=shape, **k)
        bmesh.ops.transform(g.bm, matrix=Matrix.Translation(hinge) @ Matrix.Rotation(turn, 4, 'X') @ Matrix.Translation(-hinge), verts=vs)
    part((0, -.63, .945), (.135, .185, .055), 'beak', .10, -.34 * o); part((0, -.60, .902), (.115 + .012 * o, .15 + .02 * o, .034), 'beak', .16, .85 * o)
    for s in (-1, 1): part((s * .035, -.655, 1.000), (.009, .016, .006), 'black', 0, -.34 * o, None)
    if o > .15:
        g.ball((0, -.525, .92 - .055 * o), (.088, .045, .02 + .085 * o), 'mouth', seg=24); part((0, -.59, .925), (.062, .115, .018), 'tongue', .16, .80 * o, None)
    return g.mesh('beak')
@kept
def duck(fly=None, lid=.45, look=(0, 0), hero=False, mallard=False, open_=0., bar=False, part='all'):
    """mallard: 1 for a mallard, 2 for an all blue duck. part: 'all', or 'body', 'wings', 'eyes' on their own, so a hero that blinks and flaps needs few meshes."""
    g = Geo(); g.slot('white')
    bare = part.startswith('bare')   # without its beak: 'bare' for the body, 'bare_all' for the whole duck
    if bare: part = 'all' if part == 'bare_all' else 'body'
    if part in ('all', 'body'):
        g.add(fuse(torso, .018 if hero else .035, 8, lumps=.012 if C else 0), 'white')
        if mallard:
            g.bm.faces.ensure_lookup_table(); h, q, b2 = g.slot('head'), g.slot('ring'), g.slot('body2')
            for f in g.bm.faces: c = f.calc_center_median(); f.material_index = g.slot('blueduck') if mallard == 2 else h if c.z > .79 else q if c.z > .74 else b2
        if not bare: bill(g, open_)
    if part in ('all', 'eyes'): eyes(g, lid, look)
    k = len(g.bm.faces)
    if part in ('all', 'body') and fly is None: folded(g)
    if part in ('all', 'wings') and fly is not None: [wing(g, s, fly) for s in (-1, 1)]
    if mallard:
        g.bm.faces.ensure_lookup_table()
        for f in g.bm.faces[k:]: f.material_index = g.slot('blueduck' if mallard == 2 else 'body2')
    if part in ('all', 'body'):
        feet(g, fly is not None)
        if bar: g.tube((-.26, .27, -.10), (.26, .27, -.10), .022, 'trunk')
    me = g.mesh('duck')
    if part != 'eyes':
        big = 60000 if part == 'body' else 26000
        fur = [strands(me, big if hero else 4000, .038 if hero else .05, .0013 if hero else .004, curl=.9, skip=('eye', 'black', 'lid', 'beak', 'foot', 'trunk'), clear=[(e, .118) for e in EYES])]
        if part != 'wings': fur.append(strands(me, 30000 if hero else 900, .012, .0009, skip=('eye', 'black', 'white', 'head', 'body2', 'ring', 'blueduck', 'lid', 'trunk')))
        me = join([me, *fur], 'duck')
    return me

# ---------- the house (front faces -Y, 6.4 wide, 5.2 deep) ----------
@kept
def house(wall='wall', simple=False):
    g = Geo(); W, D, H = 6.4, 5.2, 4.7
    g.box((0, 0, H / 2), (W - .1, D - .1, H), wall, bevel=.02)
    rows = 17
    for k in range(rows):   # siding
        z = .30 + k * (H - .32) / rows
        for y, r in ((-D / 2, .10), (D / 2, -.10)): g.box((0, y, z), (W, .09, .275), wall, (r, 0, 0), bevel=.02 if not P else 0)
        for x, r in ((-W / 2, .10), (W / 2, -.10)): g.box((x, 0, z), (.09, D, .275), wall, (0, -r, 0), bevel=.02 if not P else 0)
    for x in (-1, 1):
        for y in (-1, 1): g.box((x * W / 2, y * D / 2, H / 2), (.24, .24, H), 'trim')
    g.box((0, 0, .12), (W + .35, D + .35, .3), 'brick' if not P else 'dirt')
    # gable roof, ridge along x is dull from the front: the gable faces the viewer
    top, over, ridge = H - .05, .55, 2.75
    g.prism([(-W / 2, top), (W / 2, top), (0, top + ridge * .97)], -D / 2, D / 2, wall)
    slope = math.atan2(ridge, W / 2); length = math.hypot(ridge, W / 2) + over
    for s in (-1, 1):
        mid = Vector((s * (W / 4 + over * math.cos(slope) / 2), 0, top + ridge / 2 - over * math.sin(slope) / 2 + .10)); rot = (0, s * slope, 0)
        g.box(mid, (length, D + 1., .14), 'roof', rot, bevel=.03)
        ax, nz = Vector((s * math.cos(slope), 0, -math.sin(slope))), Vector((s * math.sin(slope), 0, math.cos(slope)))
        nr, nc = 10, 13
        for i in range(nr):
            for j in range(nc + i % 2):
                y = -(D + .9) / 2 + (j + (.5 if i % 2 == 0 else 0)) * (D + .9) / nc
                p = mid + ax * (-length / 2 + (i + .55) * length / nr) + nz * (.115 + .012 * R.random()) + Vector((0, y, 0))
                w = (D + .9) / nc * .96
                if i % 2 and j in (0, nc): w *= .5; p.y += (.25 if j == 0 else -.25) * (D + .9) / nc
                g.box(p, (length / nr * 1.18, w, .075), 'roof', (0, s * (slope - .09), 0), bevel=.028 if not P else 0)
        for y in (-(D / 2 + .5), D / 2 + .5): g.box(mid + Vector((0, y, -.03)), (length + .05, .14 + .012 * s, .26), 'trim', rot)
    g.box((0, 0, top + ridge + .22), (.34, D + 1.12, .2), 'roof')
    # chimney
    cx, cy = 1.75, .3; g.box((cx, cy, 7.05), (.85, .85, 2.1), 'brick', bevel=.03)
    for k in range(9):
        for j in range(3):
            for y, x in ((cy - .43, None), (None, cx - .43), (None, cx + .43)):
                off = (j - 1) * .28 + (.07 if k % 2 else -.07); c = (cx + off, y, 6.15 + k * .21) if x is None else (x, cy + off, 6.15 + k * .21)
                g.box(c, (.25, .07, .17) if x is None else (.07, .25, .17), 'brick', bevel=.02)
    g.box((cx, cy, 8.12), (1.08, 1.08, .2), 'trim'); g.tube((cx, cy, 8.2), (cx, cy, 8.5), .22, 'brick', .19, 20)
    def window(x, z, w=1.05, h=1.25, shut=True):
        y = -D / 2 - .06; g.box((x, y, z), (w, .06, h), 'glass', bevel=.01)
        for s in (-1, 1): g.box((x + s * w / 2, y - .05, z), (.12, .152, h + .2), 'trim'); g.box((x, y - .05, z + s * h / 2), (w + .2, .14, .12), 'trim')
        g.box((x, y - .03, z), (.06, .1, h), 'trim'); g.box((x, y - .03, z), (w, .1, .06), 'trim'); g.box((x, y - .13, z - h / 2 - .08), (w + .4, .3, .1), 'trim')
        if shut:
            for s in (-1, 1):
                g.box((x + s * (w / 2 + .30), y - .02, z), (.40, .09, h + .12), 'shutter')
                for k in range(6): g.box((x + s * (w / 2 + .30), y - .08, z - h / 2 + .16 + k * h / 6), (.29, .05, .12), 'shutter', (.35, 0, 0))
        g.box((x, y - .28, z - h / 2 - .02), (w + .1, .26, .2), 'trunk')   # flower box
        for k in range(7):
            q = (x - w / 2 + .08 + k * w / 6.8, y - .28 + R.uniform(-.05, .05), z - h / 2 + .16 + R.uniform(0, .07)); g.ball(q, .085, ('pink', 'yellow', 'eye')[k % 3], seg=10); g.ball((q[0], q[1], q[2] - .09), .09, 'leaf', seg=8)
    window(-1.85, 1.75); window(1.85, 1.75); window(-1.5, 3.72, .95, 1.05); window(1.5, 3.72, .95, 1.05)
    y = -D / 2 - .1
    for k in range(24):   # round attic window
        a = k / 24 * math.tau; g.box((math.cos(a) * .48, y, 5.75 + math.sin(a) * .48), (.16, .16, .13), 'trim', (0, -a, 0))
    g.ball((0, y + .03, 5.75), (.45, .03, .45), 'glass', seg=24, smooth=True); g.box((0, y - .02, 5.75), (.05, .08, .9), 'trim'); g.box((0, y - .02, 5.75), (.9, .08, .05), 'trim')
    # door and porch
    g.box((0, y, 1.25), (1.15, .12, 2.1), 'door'); [g.box((s * .27, y - .07, z), (.36, .05, h), 'door') for s in (-1, 1) for z, h in ((.75, .7), (1.7, .9))]
    [g.box((s * .66, y - .02, 1.3), (.16, .16, 2.3), 'trim') for s in (-1, 1)]; g.box((0, y - .02, 2.42), (1.6, .18, .2), 'trim'); g.ball((.42, y - .13, 1.2), .06, 'yellow', seg=14)
    for k in range(3): g.box((0, y - .75 + k * .27, .1 + k * .1), (1.9 - k * .1, .9 - k * .2, .16), 'trim')
    for s in (-1, 1): g.box((s * .95, y - .85, 1.35), (.14, .14, 2.5), 'trim'); g.box((s * .55, y - .55, 2.95), (1.35, 1.3, .12), 'roof', (0, s * .52, 0))
    g.prism([(-.95, 2.62), (.95, 2.62), (0, 3.15)], y - 1.0, y, 'trim'); g.box((0, y - .55, 2.6), (2.1, 1.05, .12), 'trim')
    me = g.mesh('house')
    return me

def lump_dirt(g):
    for k in range(46):
        a, r = R.uniform(0, math.tau), math.sqrt(R.random()); d = 1 - r
        g.ball((math.cos(a) * r * 3.3, math.sin(a) * r * 2.8, -.35 - d * R.uniform(.3, 2.0)), R.uniform(.5, .95), 'dirt', seg=14)

# ---------- ground, trees, sky ----------
def height(x, y):
    d = math.hypot(x, y * .9); k = max(0, min(1, (d - 13) / 22)); k = k * k * (3 - 2 * k)
    h = k * (2.6 + 3.2 * noise.noise(Vector((x * .045, y * .045, 3.1)))) if y > -4 else k * .4
    return h + (.05 * noise.noise(Vector((x * .5, y * .5, 0))) if d > 5 else 0) + (.06 * noise.noise(Vector((x * 1.4, y * 1.4, 5))) if C else 0)
@kept
def ground():
    n = 220 if not P else 60; size = 62; bm = bmesh.new(); g = [[bm.verts.new((x, y, height(x, y))) for x in np.linspace(-size, size, n) ** 1] for y in np.linspace(-30, 80, n)]
    for i in range(n - 1):
        for j in range(n - 1):
            f = bm.faces.new((g[i][j], g[i][j + 1], g[i + 1][j + 1], g[i + 1][j])); f.smooth = not P
    me = bpy.data.meshes.new('ground'); bm.to_mesh(me); bm.free(); me.materials.append(M['grass']); return me
def on_path(x, y): return y < -2.6 and abs(x - .5 * math.sin(y * .45)) < 1.05
@kept
def grass(count, near=(-3.5, 3.5, -16, -3), h=.24, w=.022):
    rng = np.random.default_rng(3); V, Fc, mi = [], [], []
    while len(V) < count * 5:
        if near[3] < -14 or rng.random() < .5: x, y = rng.uniform(near[0], near[1]), rng.uniform(near[2], near[3])
        else: x, y = rng.uniform(-13, 13), rng.uniform(-14, 14)
        if (abs(x) < 3.5 and abs(y) < 2.95) or on_path(x, y): continue
        a = rng.uniform(0, math.tau); s = np.array([math.cos(a), math.sin(a), 0]) * w * rng.uniform(.7, 1.3); lean = np.array([-s[1], s[0], 0]) / w * rng.uniform(.03, .16); L = h * rng.uniform(.45, 1.2) * (1 + .5 * noise.noise(Vector((x * .7, y * .7, 9))))
        p = np.array([x, y, height(x, y) - .02]); k = len(V); up = np.array([0, 0, L])
        V += [p - s, p + s, p - s * .75 + up * .55 + lean * .4, p + s * .75 + up * .55 + lean * .4, p + up + lean]
        Fc += [(k, k + 1, k + 3, k + 2), (k + 2, k + 3, k + 4)]; q = int(rng.random() < .35); mi += [q, q]
    me = bpy.data.meshes.new('grass'); me.from_pydata([tuple(v) for v in V], [], Fc); me.materials.append(M['tuft']); me.materials.append(M['tuft2']); me.polygons.foreach_set('material_index', mi); return me
def lawn(count, h, w):   # a tile of grass for the wide shot
    me = grass(count, (-17, 17, -36, -14.2), h, w); return me
@kept
def tree(seed):
    q = random.Random(seed)
    def crown(g):
        for k in range(13):
            a = q.uniform(0, math.tau); z = q.uniform(0, 1); g.ball((math.cos(a) * (1.0 - .55 * z), math.sin(a) * (1.0 - .55 * z), 2.5 + z * 1.7), q.uniform(.6, .9), 'leaf', seg=16)
    me = fuse(crown, .07, 8) if T else fuse(crown, .09, 3, faces=260 if P else None, lumps=.10 if not P else 0); g = Geo(); g.slot('leaf'); g.add(me, 'leaf'); g.tube((0, 0, -.2), (0, 0, 2.4), .24, 'trunk', .16, 14); m = g.mesh('tree')
    return join([m, strands(m, 9000, .15, .016, skip=('trunk',))], 'tree') if F else m
@kept
def pine(seed):
    g = Geo(); g.tube((0, 0, -.2), (0, 0, 1.2), .2, 'trunk')
    for k in range(4): g.tube((0, 0, .9 + k * .85), (0, 0, 2.4 + k * .85), 1.35 - k * .27, 'leaf', .05, 22 if not P else 9)
    m = g.mesh('pine'); return join([m, strands(m, 8000, .15, .016, skip=('trunk',))], 'pine') if F else m
@kept
def cloud(seed):
    q = random.Random(seed)
    def puff(g):
        for k in range(12): x = -2.1 + k * .38 + q.uniform(-.15, .15) if T else q.uniform(-2.6, 2.6); g.ball((x, q.uniform(-.6, .6), q.uniform(0, .9) * (1 - abs(x) / 3.2)), q.uniform(.6, 1.15) * (1 - abs(x) / 5), 'cloud', seg=14)
    if P:
        g = Geo()
        for k in range(9):
            x = -2.4 + k * .6 + q.uniform(-.1, .1); rr = (1.25 - .38 * abs(x) / 1.2 * .8) * q.uniform(.85, 1.1); y = -.18 * (k % 3); g.tube((x, y - .02, .2 * rr), (x, y + .02, .2 * rr), max(.45, rr), 'cloud', seg=40)
        for x in (-1.1, 1.1): g.tube((x, 0, .8), (x, 0, 40), .018, 'rope')
        return g.mesh('cloud')
    m = fuse(puff, .07, 14) if T else fuse(puff, .13, 4, faces=170 if P else None, lumps=.12 if not P else 0); m.materials.clear(); m.materials.append(M['cloud'])
    return join([m, strands(m, 26000, .3, .012, curl=1.4)], 'cloud') if F else m

ROPE = obj(bpy.data.meshes.new('rope'), 'rope'); ROPE.data.materials.append(M['rope'])
WOB = [0]
def ropes(pairs, r=.018):
    V, Fc = [], []
    for a, b, sag in pairs:
        n = 14 if len(pairs) < 3 else 5; d = (b - a); side = d.cross(Vector((0, 1, .01))).normalized(); oth = d.cross(side).normalized(); k = len(V)
        for i in range(n + 1):
            u = i / n; c = a + d * u + side * (sag * math.sin(u * 9 + WOB[0]) * 4 * u * (1 - u))
            for q in range(5): an = q / 5 * math.tau; V.append(c + (side * math.cos(an) + oth * math.sin(an)) * r)
        for i in range(n):
            for q in range(5): Fc.append((k + i * 5 + q, k + i * 5 + (q + 1) % 5, k + (i + 1) * 5 + (q + 1) % 5, k + (i + 1) * 5 + q))
    ROPE.data.clear_geometry(); ROPE.data.from_pydata([tuple(v) for v in V], [], Fc); ROPE.data.polygons.foreach_set('use_smooth', [True] * len(Fc)); ROPE.data.update()

# ---------- light and camera ----------
world = bpy.data.worlds.new('w'); scn.world = world; world.use_nodes = True; nt = world.node_tree; N, L = nt.nodes, nt.links
SKY = {'toy': ('#c4e8fb', '#9ad8fb', '#3f9cec'), 'clay': ('#ffe2b8', '#a9dcec', '#58a9d6'), 'felt': ('#eef6f4', '#bfe2ef', '#74b8dc'), 'paper': ('#fff3da', '#ffe0c0', '#f7a98a')}[STYLE]
tc, sep, ramp = N.new('ShaderNodeTexCoord'), N.new('ShaderNodeSeparateXYZ'), N.new('ShaderNodeValToRGB')
L.new(tc.outputs['Generated'], sep.inputs[0]); L.new(sep.outputs[2], ramp.inputs[0])
e = ramp.color_ramp.elements; e[0].position = .0; e[0].color = lin(SKY[0]); e[1].position = .75; e[1].color = lin(SKY[2]); x = e.new(.22); x.color = lin(SKY[1])
bg = next(n for n in N if n.type == 'BACKGROUND'); L.new(ramp.outputs[0], bg.inputs[0]); bg.inputs[1].default_value = {'toy': .85, 'clay': .95, 'felt': .75, 'paper': .8}[STYLE]
def light(kind, energy, color, rot=None, at=None, size=None, angle=None):
    l = bpy.data.lights.new('l', kind); l.energy = energy; l.color = lin(color)[:3]; o = bpy.data.objects.new('l', l); COL.objects.link(o)
    if rot: o.rotation_euler = rot
    if at: o.location = at
    if size: l.size = size
    if angle is not None: l.angle = angle
    return o
sun = {'toy': (4.4, '#fff0da', .03), 'clay': (3.6, '#fff0dc', .12), 'felt': (3.5, '#fff4e4', .10), 'paper': (3.7, '#fff4e2', .035)}[STYLE]
light('SUN', sun[0], sun[1], rot=(math.radians(50), 0, math.radians(38)), angle=sun[2])
light('SUN', .7, '#9fc8ff', rot=(math.radians(62), 0, math.radians(-120)), angle=.5)
cam = bpy.data.cameras.new('c'); CAM = bpy.data.objects.new('c', cam); COL.objects.link(CAM); scn.camera = CAM
cam.dof.use_dof = False; cam.sensor_fit = 'VERTICAL'; cam.sensor_height = 36

ease = lambda u: (lambda x: x * x * (3 - 2 * x))(max(0, min(1, u)))
def aim(at, to, lens, fstop, focus=None, roll=0):
    at, to = Vector(at), Vector(to); CAM.location = at
    CAM.rotation_euler = ((to - at).to_track_quat('-Z', 'Y') @ Euler((0, 0, roll)).to_quaternion()).to_euler()
    cam.lens = lens; cam.dof.aperture_fstop = fstop; cam.dof.focus_distance = ((Vector(focus) if focus is not None else to) - at).length
def hide(o, h): o.hide_render = h

# ---------- render ----------
r = scn.render; r.engine = 'CYCLES'; cy = scn.cycles; cy.device = 'CPU'; cy.samples = 20; cy.use_adaptive_sampling = True; cy.adaptive_threshold = .02
cy.use_denoising = True; cy.denoiser = 'OPENIMAGEDENOISE'; cy.denoising_input_passes = 'RGB_ALBEDO_NORMAL'
cy.max_bounces = 5; cy.diffuse_bounces = 3; cy.glossy_bounces = 2; cy.transmission_bounces = 1; cy.caustics_reflective = cy.caustics_refractive = False; cy.sample_clamp_indirect = 4; cy.blur_glossy = 1
r.resolution_x, r.resolution_y, r.resolution_percentage = 1080, 1920, 75; r.use_persistent_data = False
r.image_settings.file_format = 'JPEG'; r.image_settings.quality = 96
scn.view_settings.view_transform = 'Khronos PBR Neutral'
scn.view_settings.exposure = {'toy': .10, 'clay': .5, 'felt': .42, 'paper': .22}[STYLE]

def render(pose, total):
    """python episode.py <out dir> <first> <last> [step], or --at 10,20,30; --scale and --spp for drafts"""
    a, f = [], {}
    raw = sys.argv[1:]
    while raw:
        x = raw.pop(0)
        if x in ('--at', '--scale', '--spp', '--build', '--store'): f[x[2:]] = raw.pop(0)
        else: a.append(x)
    r.resolution_percentage = int(f.get('scale', 100)); cy.samples = int(f.get('spp', 28)); os.makedirs(a[0], exist_ok=True)
    if 'build' in f:   # touch every frame once so every pose is in the store
        for fr in range(total): s = time.time(); pose(fr); fr % 60 == 0 and print('posed', fr, len(KEPT), round(time.time() - s, 1), round(time.time()), flush=True)
        print('writing', flush=True)
        for m in KEPT.values(): m.use_fake_user = True
        bpy.data.libraries.write(os.path.abspath(f['build']), set(KEPT.values()), compress=True); print('stored', len(KEPT), round(os.path.getsize(f['build']) / 1e6), 'MB'); return
    frames = [int(x) for x in f['at'].split(',')] if 'at' in f else range(int(a[1]), min(int(a[2]), total - 1) + 1, int(a[3]) if len(a) > 3 else 1)
    for fr in frames:
        s = time.time(); pose(fr); r.filepath = os.path.join(a[0], f'{fr:04d}.jpg'); bpy.ops.render.render(write_still=True); print('frame', fr, round(time.time() - s, 1), flush=True)

class Hero:
    """A close-up duck. wear() changes pose and expression; move it with .at"""
    def __init__(s): s.at = obj(None, 'hero'); s.body, s.wings, s.eyes = (obj(bpy.data.meshes.new('x'), n, parent=s.at) for n in ('body', 'wings', 'eyes')); s.all = [s.body, s.wings, s.eyes]; s.hidden = True
    def wear(s, fly=None, lid=.47, lx=0, ly=0, op=0, mallard=False, bar=True):
        s.body.data = duck(None if fly is None else 0., .45, (0, 0), True, mallard, op, bar and fly is not None, 'body')
        s.eyes.data = duck(None, round(lid, 2), (round(lx, 2), round(ly, 2)), True, part='eyes'); s.wings.hide_render = fly is None
        if fly is not None: s.wings.data = duck(fly, .45, (0, 0), True, mallard, part='wings')

# ---------- shared by the glossy episodes ----------
def skin(g, loops, m, close=True, smooth=True):   # a surface through loops of points
    vs = [[g.bm.verts.new(p) for p in l] for l in loops]; n = len(loops[0]); fs = []
    for a, b in zip(vs, vs[1:]):
        for i in range(n if close else n - 1): fs.append(g.bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i])))
    g._paint(fs, m, smooth)
def matte(name, color):   # no shine at all, for backdrops
    m = mat(name, color, rough=.75); m.node_tree.nodes['Principled BSDF'].inputs['Coat Weight'].default_value = 0; M[name] = m; return m
def backdrop(m, half=60, back=3.2, front=-9):   # a studio floor that curves up into its wall
    g = Geo(); prof = [(front, 0), (back, 0)] + [(back + 2.2 * math.sin(a), 2.2 - 2.2 * math.cos(a)) for a in np.linspace(.15, math.pi / 2, 10)] + [(back + 2.2, 16)]
    skin(g, [[(x, y, z) for y, z in prof] for x in (-half, half)], m, close=False); return g.mesh('stage')
@kept
def look(lid, lx=0., ly=0., size=1.):   # a pair of eyes around the origin, facing -Y
    g = Geo(); eyes(g, lid, (lx, ly)); bmesh.ops.transform(g.bm, matrix=Matrix.Diagonal((size, size, size, 1)) @ Matrix.Translation((0, .475, -1.075)), verts=g.bm.verts); return g.mesh('look')
