"""How many ducks would it take to lift a house?"""
from kit import *
T_ = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ducks_house.json')))
START = {k: max(0, a - .10) for k, a, b in T_['times']}; START['hook'] = 0; KEYS = list(START); TOTAL = int(T_['total'] * FPS)
M['splat'] = mat('splat', '#fbfaf4', rough=.45); M['steel'] = mat('steel', '#d9dde0', rough=.35); M['crust'] = mat('crust', '#a8642c'); M['mat1'] = mat('mat1', '#6fae57'); M['mat2'] = mat('mat2', '#64a24f'); M['table'] = mat('table', '#f1dfc0'); M['red'] = mat('red', '#d8483f')
t0 = time.time()
rig = bpy.data.objects.new('rig', None); COL.objects.link(rig)
HOUSE = obj(house(), 'house', parent=rig)
dirt = fuse(lump_dirt, .11, 2, lumps=.09); dirt.materials.clear(); dirt.materials.append(M['dirt']); DIRT = obj(dirt, 'dirt', parent=rig)
STREET = [HOUSE, obj(ground(), 'ground')]
CR = obj(fuse(lambda g: g.ball((0, 0, .02), (4.1, 3.5, .10), 'dirt', seg=40), .1, 1, lumps=.07), 'crater'); CR.data.materials.clear(); CR.data.materials.append(M['dirt'])
STREET.append(obj(grass(42000, h=.21, w=.015), 'grass')); LAWN = obj(lawn(30000, .25, .024), 'lawn')
g = Geo()
for k in range(38):
    y = -3.9 - k * .82
    for s in (-1, 1): g.ball((.5 * math.sin(y * .45) + s * .42 + R.uniform(-.08, .08), y + s * .16, .03), (.42, .36, .06), 'path', (0, 0, R.uniform(-.5, .5)), seg=16)
for s in (-1, 1):
    for k in range(15):
        x = s * (1.9 + k * .62); g.box((x, -6.6, .48), (.2, .07, .95), 'trim'); g.box((x, -6.6, 1.0), (.142, .07, .142), 'trim', (0, math.pi / 4, 0))
    for z in (.32, .72): g.box((s * 6.3, -6.54, z), (9.2, .06, .11), 'trim')
for k in range(90):
    x, y = R.uniform(-7, 7), R.uniform(-13, -3.4)
    if on_path(x, y) or abs(y + 6.6) < .3: continue
    c = R.choice(('pink', 'yellow', 'eye')); g.tube((x, y, 0), (x, y, .26), .012, 'leaf', seg=5)
    for a in range(5): g.ball((x + .05 * math.cos(a * 1.257), y + .05 * math.sin(a * 1.257), .27), (.04, .04, .02), c, seg=8)
    g.ball((x, y, .285), .026, 'yellow' if c != 'yellow' else 'beak', seg=8)
STREET.append(obj(g.mesh('bits'), 'bits'))
trees = [tree(1), tree(2), pine(3)]
for k in range(64):
    for _ in range(50):
        x, y = R.uniform(-34, 34), R.uniform(-1, 46)
        if (abs(x) > 6.8 or y > 9) and not (abs(abs(x) - 15) < 5 and abs(y - 9) < 5): break
    o = obj(trees[k % 3], 'tree', (x, y, height(x, y))); o.rotation_euler.z = R.uniform(0, 6); o.scale = [R.uniform(.9, 1.55)] * 3; STREET.append(o)
h2 = house('wall2', True)
for x, y, a in ((-15, 9, .35), (15.5, 10, -.4)): o = obj(h2, 'near', (x, y, height(x, y) - .1)); o.rotation_euler.z = a; o.scale = [.95] * 3; STREET.append(o)
clouds = [cloud(k) for k in range(3)]
for k in range(26): o = obj(clouds[k % 3], 'cloud', (R.uniform(-60, 60), R.uniform(34, 78), R.uniform(12, 62))); o.scale = [R.uniform(1.3, 3.0)] * 3; STREET.append(o)

# ---------- cast ----------
FLAPS = [math.radians(a) for a in (52, 38, 12, -14, -32, -20, 6, 34)]
CROWD = [[duck(f, lid=.42, mallard=m) for f in FLAPS] for m in (False, True)]
SIT = [duck(None, lid=l) for l in (.46, .95)]
HERO_ = Hero(); HERO = HERO_.at; hero = HERO_.wear; ROW = [obj(SIT[0], 'sit') for _ in range(9)]
FLOCK = []
for k in range(26000):
    if len(FLOCK) >= 300: break
    a, z = R.uniform(0, math.tau), R.random(); u = R.random() ** .5; rad = (2.6 + 8.0 * math.sin(math.pi * min(1, .16 + z * .72))) * u
    p = Vector((math.cos(a) * rad, math.sin(a) * rad * .8, 11.8 + z * 15))
    if any((p - d['p']).length < 1.85 for d in FLOCK): continue
    m = int(R.random() < .16); FLOCK.append(dict(o=obj(CROWD[m][0], 'd'), m=m, p=p, ph=R.randrange(8), yaw=R.uniform(-.9, .9), late=R.random(), s=R.uniform(1.1, 1.35)))
ANCHORS = [Vector((x * s, y, 7.35 - abs(x) * .86 + .3)) for s in (-1, 1) for x in (.3, 1.2, 2.2, 3.2) for y in (-2.9, -1.2, .8, 2.7)]
g = Geo(); g.ball((0, 0, 0), .2, 'dirt', seg=8); clod = g.mesh('clod')
CLODS = [dict(o=obj(clod, 'clod'), x=R.uniform(-3.2, 3.2), y=R.uniform(-2.9, 1), t=R.uniform(.1, 2.0), s=R.uniform(.35, 1.5)) for _ in range(70)]

# ---------- props ----------
g = Geo(); g.box((0, 0, .26), (1.05, .72, .52), 'red', bevel=.09, taper=.86); g.tube((0, 0, .5), (0, 0, .66), .10, 'steel'); g.ball((0, 0, .68), (.60, .52, .055), 'steel', seg=36)
g.tube((0, -.345, .27), (0, -.385, .27), .215, 'steel', seg=36); g.tube((0, -.37, .27), (0, -.40, .27), .185, 'eye', seg=36)
for k in range(11): a = math.radians(-130 + 26 * k); g.box((math.sin(a) * .15, -.405, .27 + math.cos(a) * .15), (.012, .012, .035 if k % 5 else .055), 'black', (0, a, 0), bevel=0)
SCALE = obj(g.mesh('scale'), 'scale'); g = Geo(); g.box((0, -.415, .055), (.018, .014, .15), 'red', bevel=0); g.ball((0, -.415, 0), .022, 'red', seg=12); NEEDLE = obj(g.mesh('needle'), 'needle')
def slice_(g, bite=False):
    pts = [(-.42, -.40), (.42, -.40), (.42, .12)] + [(.27 + .20 * math.cos(a), .24 + .20 * math.sin(a)) for a in np.linspace(-.4, 2.2, 9)] + [(-.27 - .20 * math.cos(a), .24 + .20 * math.sin(a)) for a in np.linspace(2.2, -.4, 9)] + [(-.42, .12)]
    if bite: pts = pts[2:]; pts = [(.05, -.40), (.12, -.28), (.24, -.26), (.27, -.14), (.38, -.10)] + pts + [(-.42, -.40)]
    g.prism([(x * 1.07, z * 1.07) for x, z in pts], -.075, .075, 'crust'); g.prism([(x * .93, z * .93) for x, z in pts], -.088, .088, 'bread')
M['bread'] = mat('bread', '#f3cf96'); M['crust'] = mat('crust', '#c98645')
def bread(bite):
    g = Geo(); slice_(g, bite); me = g.mesh('bread'); return join([me, strands(me, 26000, .02, .0012)], 'bread')
BREAD = obj(bread(False), 'bread')
g = Geo(); n = 8   # umbrella
bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=n * 6, v_segments=24, radius=1); bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, 0, .28), plane_no=(0, 0, 1), clear_inner=True)
for v in bm.verts:
    a = math.atan2(v.co.y, v.co.x); q = 1 - .10 * abs(math.sin(a * n / 2)) ** .5 * (1 - v.co.z); v.co = Vector((v.co.x * 1.2 * q, v.co.y * 1.2 * q, (v.co.z - .28) * .95 + .05 * abs(math.sin(a * n / 2)) * (1 - v.co.z)))
me = bpy.data.meshes.new('u'); bm.to_mesh(me); bm.free(); g.slot('red'); g.add(me, 'red')
for f in g.bm.faces: c = f.calc_center_median(); f.material_index = g.slot('red' if int((math.atan2(c.y, c.x) + math.pi) / math.tau * n) % 2 else 'trim')
g.tube((0, 0, -1.5), (0, 0, .78), .028, 'trunk'); g.ball((0, 0, .75), .06, 'red', seg=12); BROLLY = obj(g.mesh('brolly'), 'brolly', (.42, -10.15, 1.72))
def splat(seed):
    q = random.Random(seed); g = Geo(); g.ball((0, 0, 0), (.17, .17, .035), 'splat', seg=20)
    for k in range(9): a = k / 9 * math.tau + q.uniform(-.2, .2); L_ = q.uniform(.13, .30); g.ball((math.cos(a) * L_ * .7, math.sin(a) * L_ * .7, 0), (L_ * .5, .035, .022), 'splat', (0, 0, a), seg=12); g.ball((math.cos(a) * L_ * 1.1, math.sin(a) * L_ * 1.1, 0), (.042, .042, .024), 'splat', seg=10)
    return g.mesh('splat')
SPL = [splat(k) for k in range(4)]; g = Geo(); g.ball((0, 0, 0), (.045, .045, .075), 'splat', seg=12); g.ball((0, 0, .12), (.015, .015, .07), 'splat', seg=8); drop = g.mesh('drop')
POOP = []
for k in range(240):
    t = .15 + 5.6 * (k / 240) ** .8
    if k % 7 == 0:   # lands on the umbrella
        a, q = R.uniform(0, math.tau), R.uniform(.15, .95); z = math.sqrt(1 - q * q); end = Vector((.42 + math.cos(a) * q * 1.18, -10.15 + math.sin(a) * q * 1.18, 1.735 + (z - .28) * .95)); rot = Vector((math.cos(a) * q, math.sin(a) * q, z * 1.1)).to_track_quat('Z', 'Y').to_euler(); s = R.uniform(.5, .8)
    else:
        x, y = R.uniform(-5, 5), -12.2 + 9 * R.random()
        if math.hypot(x - .42, y + 10.15) < 1.15 or math.hypot(x + .1, y + 13.6) < 1: y -= 0; x += 2.3
        end = Vector((x, y, .10)); rot = Euler((0, 0, R.uniform(0, 6))); s = R.uniform(.7, 1.5)
    o = obj(SPL[k % 4], 'splat', end); o.rotation_euler = rot; o.scale = [s] * 3; POOP.append(dict(t=t, end=end, s=s, splat=o, drop=obj(drop, 'drop')))
puff = clouds[0]; DUST = [dict(o=obj(puff, 'dust'), a=k / 22 * math.tau, r=R.uniform(.8, 1.2), s=R.uniform(.28, .5)) for k in range(22)]

# ---------- nineteen football fields, on a table far from the street ----------
FX = 600; FIELD = []
def pitch():
    g = Geo()
    for k in range(12): g.box((-5.5 + k, 0, .05), (1.0, 4.9, .1), 'mat1' if k % 2 else 'mat2', bevel=.01)
    for k in range(11): g.box((-5 + k, 0, .105), (.045, 4.7, .012), 'trim', bevel=0)
    for s in (-1, 1): g.box((0, s * 2.35, .105), (11.8, .06, .012), 'trim', bevel=0); g.box((s * 5.9, 0, .105), (.06, 4.7, .012), 'trim', bevel=0); g.tube((s * 5.75, 0, .1), (s * 5.75, 0, .55), .03, 'yellow'); g.tube((s * 5.75, -.4, .55), (s * 5.75, .4, .55), .025, 'yellow'); [g.tube((s * 5.75, q, .55), (s * 5.75, q, 1.1), .02, 'yellow') for q in (-.4, .4)]
    me = g.mesh('pitch'); return join([me, strands(me, 14000, .06, .011, up=.6, skip=('trim', 'yellow'))], 'pitch')
pm = pitch(); cells = [(0, 0)] + [(c, w) for w in range(-5, 5) for c in (0, 1) if (c, w) not in ((0, 0), (1, 4))]
g = Geo(); g.prism([(FX - 85, -.2), (FX + 85, -.2), (FX + 85, -.02), (FX - 85, -.02)], -85, 85, 'table'); FIELD.append(obj(g.mesh('table'), 'table'))
MINI = obj(HOUSE.data, 'mini', (FX, 0, .1)); MINI.scale = [.13] * 3; FIELD.append(MINI); CARPET = []
for i, (c, w) in enumerate(cells):
    at = Vector((FX + c * 12.6, w * 5.6, 0)); FIELD.append(obj(pm, 'pitch', at))
    for a in range(22):
        for b in range(9):
            p = at + Vector((-5.7 + a * .543 + (b % 2) * .27, -2.15 + b * .54, .42)) + Vector((R.uniform(-.13, .13), R.uniform(-.13, .13), 0))
            if i == 0 and abs(p.x - FX) < .75 and abs(p.y) < .75: continue
            m = int(R.random() < .14); o = obj(CROWD[m][0], 'c', p); o.scale = [.36] * 3; o.rotation_euler = (-.1, 0, R.uniform(-.35, .35)); CARPET.append((o, m, R.randrange(8), p, (Vector((p.x - FX, p.y * 1.6, 0))).length * .022 + R.uniform(0, .15)))
print('ready', round(time.time() - t0), len(CARPET), flush=True)

GROUPS = dict(hero=HERO_.all, row=ROW, flock=[d['o'] for d in FLOCK], clods=[d['o'] for d in CLODS], crater=[CR], dirt=[DIRT], rope=[ROPE], street=STREET, lawn=[LAWN], scale=[SCALE, NEEDLE], bread=[BREAD], brolly=[BROLLY],
              poop=[x for d in POOP for x in (d['splat'], d['drop'])], dust=[d['o'] for d in DUST], field=FIELD, carpet=[c[0] for c in CARPET])
def show(*names):
    for k, v in GROUPS.items():
        for o in v:
            if o.hide_render != (k not in names): o.hide_render = k not in names
wave = lambda f, ph: FLAPS[(f + ph) % 8]
FACES = [(-1.45, 1.5, 0), (.1, 1.75, -.5), (1.5, 1.35, .1), (-.8, .25, -.9), (.95, .1, -1.1), (-1.9, -1.0, .2), (.05, -1.25, -.6), (1.75, -1.2, .3)]
FACE_O = [Hero() for _ in FACES]; GROUPS['faces'] = [x for h in FACE_O for x in h.all]
rise = lambda u: ease((u - .15) / 3.0) * 7.0

def pose(f):
    t = f / FPS; key = [k for k in KEYS if t >= START[k] - 1e-6][-1]; n = KEYS.index(key); u = t - START[key]; dur = (START[KEYS[n + 1]] if n + 1 < len(KEYS) else T_['total']) - START[key]; k = ease(u / dur)
    rig.location = (0, 0, 0); rig.rotation_euler = (0, 0, 0); HERO.scale = (1, 1, 1); HERO.rotation_euler = (0, 0, 0)
    if key == 'hook':
        show('street', 'hero'); hero(lid=1. if abs(u - 1.62) < .07 else .47, lx=0 if u > .5 else .45, ly=0 if u > .5 else .05)
        HERO.location = (.18, -10.2, .05); HERO.rotation_euler = (0, .03 * math.sin(u * 5), -.32 + .32 * ease((u - .25) / .35)); HERO.scale = (1, 1, 1 + .018 * math.sin(u * 7))
        aim((.05 - .25 * k, -13.6 + .45 * k, .80), (.10, -10.2, 1.42), 38, 2.0, (.15, -10.7, 1.1))
    elif key == 'scale':
        show('street', 'hero', 'scale'); land = .28; h = max(0, 1 - u / land) ; w = u - land; bob = .05 * math.exp(-5 * w) * math.cos(w * 22) if w > 0 else 0
        base = Vector((0, -10.2, .06)); SCALE.location = base; hero(lid=1. if .9 < u < 1.0 else .5, ly=-.35 if u < .9 else 0); HERO.location = base + Vector((0, .02, .70 + 1.6 * h * h - max(0, bob))); sq = 1 - .10 * math.exp(-6 * max(0, w)) * math.cos(max(0, w) * 20) * (w > 0)
        HERO.scale = (2 - sq, 2 - sq, sq); NEEDLE.location = base + Vector((0, 0, .27)); NEEDLE.rotation_euler = (0, math.radians(-130 + (65 * (1 - math.exp(-5 * w) * math.cos(w * 14)) if w > 0 else 0)), 0)
        aim((-.95 + .5 * k, -13.7 + .4 * k, 1.35), (.0, -10.2, 1.12), 40, 2.2, (0, -10.6, .9))
    elif key == 'rope':
        show('street', 'hero', 'rope'); hero(wave(f, 0), 1. if u % .9 < .1 and u > .5 else .14, 0, -.25, .30 if u > .5 else 0)
        p = Vector((-.15, -2.2, 9.35)) + Vector((.05 * math.sin(u * 23), .04 * math.sin(u * 17), .13 * math.sin(u * 14))); HERO.location = p; HERO.rotation_euler = (-.10, .10 * math.sin(u * 15), .12); HERO.scale = [1.15] * 3
        WOB[0] = u * 30; ropes([(Vector((0, -2.35, 7.55)), p + Vector((-.02, .33, -.12)), .035)], .02); aim((-1.5 + .5 * k, -9.4 + .5 * k, 9.2), (-.05, -2.2, 9.15), 42, 2.8, (-.15, -2.6, 10))
    elif key == 'heavy':
        show('street', 'lawn', 'row')
        for i, o in enumerate(ROW):
            s = i - 4; x = s * .74; o.data = SIT[1 if abs(u - 1.1 - .07 * i) < .06 else 0]; q = max(0, 1 - (u + .25 - .03 * i) / .3)
            o.location = (x, -2.95, 7.60 - abs(x) * .86 + (.18 if s == 0 else .12) + 3 * q * q); o.rotation_euler = (0, .05 * math.sin(u * 4 + i), .025 * s); o.scale = [1.02] * 3
        aim((-2.6 + .9 * k, -21.5 + 2.8 * k, 1.5), (0, -2, 5.0), 36, 5.6, (0, -3, 4))
    elif key in ('lift', 'fall'):
        if key == 'lift':
            show('street', 'lawn', 'flock', 'rope', 'crater', 'dirt'); up = rise(u) + .10 * math.sin(u * 40) * (u < .4); pairs = []
            rig.location = (.05 * math.sin(u * 2.1), 0, up); rig.rotation_euler = (.018 * math.sin(u * 2.3), .035 * math.sin(u * 1.7 + 1), 0); m = Matrix.Translation(rig.location) @ rig.rotation_euler.to_matrix().to_4x4()
            for i, d in enumerate(FLOCK):
                q = ease((u + .8 - d['late'] * .5) / .7); p = d['p'] + Vector((.22 * math.sin(u * 3 + i), .22 * math.cos(u * 2.6 + i * 1.7), .25 * math.sin(u * 5 + i * 2.1) + up - 5 * (1 - q)))
                o = d['o']; o.data = CROWD[d['m']][(f + d['ph']) % 8]; o.location = p; o.rotation_euler = (-.15, .12 * math.sin(u * 6 + i), d['yaw']); o.scale = [d['s']] * 3
                if i % 3 == 0: pairs.append((m @ ANCHORS[i // 3 % len(ANCHORS)], p + Vector((0, .28, -.02)), 0))
            ropes(pairs, .022)
            for d in CLODS:
                w = u - .2 - d['t']; z = rise(d['t'] + .2) - .9 - 4.9 * w * w
                if w > 0 and z > 0: d['o'].hide_render = False; d['o'].location = (d['x'], d['y'], z); d['o'].scale = [d['s']] * 3; d['o'].rotation_euler = (w * 5, w * 3, d['x'])
            q = ease(u / 2.9); aim((-4.2 + 2.2 * q, -23 - 9.5 * q, 1.3), (0, 0, 6.6 + 8.2 * q), 30 - 4.5 * q, 8, (0, -2, 6 + up))
        else:   # the flock leaves, the house notices a moment later
            show('street', 'lawn', 'crater', 'dirt', 'flock'); w = u - .95; z = 7 - 13 * max(0, w) ** 2; hit = .95 + math.sqrt(11.6 / 13); z = max(z, -4.6); a = max(0, u - hit)
            rig.location = (0, 0, z + .06 * math.sin(u * 5) * (w < 0)); rig.rotation_euler = (0, .03 * math.sin(u * 3) * (w < 0) + .07 * ease(a / .12), 0)
            for i, d in enumerate(FLOCK):   # everybody dives for the bread, bottom left
                o = d['o']; v = (u + .75 - d['late'] * .9) * 1.15; o.data = CROWD[d['m']][(f + d['ph']) % 8]
                if v < 0: p = d['p'] + Vector((0, 0, 7))
                else: p = (d['p'] + Vector((0, 0, 7))).lerp(Vector((-7 + (i % 7) * .3, -27 - (i % 5) * .4, .6)), min(1, v * v)); 
                o.location = p; o.rotation_euler = (.9 * min(1, max(0, v) * 2), 0, -.35 + d['yaw'] * .2); o.scale = [d['s']] * 3; o.hide_render = v >= .97
            if a > 0:
                DIRT.hide_render = True
                for d in DUST:
                    q = 1 - math.exp(-3.2 * a); o = d['o']; o.hide_render = False; o.location = (math.cos(d['a']) * (3.2 + 3.6 * q) * d['r'], math.sin(d['a']) * (2.6 + 2.4 * q) * d['r'] - 1, .3 + 1.3 * q); o.scale = [d['s'] * (.4 + 1.5 * q)] * 3; o.rotation_euler.z = d['a'] * 3 + a
            sh = .35 * math.exp(-7 * a) * math.sin(a * 60) if a > 0 else 0; aim((-2, -32.5 + .8 * k, 1.3 + sh), (0, 0, 9.6 - 2.2 * ease((u - 1.1) / 1.0) + sh), 28, 8, (0, -2, 5))
    elif key == 'field':
        if '--build' in sys.argv: return   # no new shapes here, and 3,700 ducks are slow to pose
        show('field', 'carpet'); q = ease((u - 1.3) / 2.9)
        for o, m, ph, p, late in CARPET: o.data = CROWD[m][((f // 2 if q < .35 else int((1.3 + 1.1) * 12) + int(START['field'] * 12)) + ph) % 8]; s = ease((u - .1 - late) / .25); o.scale = [max(.001, .36 * s)] * 3; o.location = p + Vector((0, 0, .04 * math.sin(u * 9 + ph) * (1 - q)))
        aim((FX - 1.5 * (1 - q) + 6.3 * q, -6.5 - 17 * q, 4.6 + 57 * q), (FX + 6.3 * q, .5 - 3.4 * q, .2), 36 - 3 * q, 5.6 + 6 * q, (FX, 0, .4))
    elif key == 'poop':
        show('street', 'lawn', 'hero', 'brolly'); hero(lid=1. if u % 1.9 < .1 else .5, mallard=True, ly=.35 if 2.6 < u < 3.3 else 0); HERO.location = (-.02, -10.2, .05); HERO.rotation_euler = (0, .02 * math.sin(u * 3), .10)
        BROLLY.rotation_euler = (.03 * math.sin(u * 7), -.10 + .03 * math.sin(u * 9), u * .15)
        for d in POOP:
            w = u - d['t']; d['splat'].hide_render = w < 0; pop = 1 + .5 * math.exp(-14 * max(0, w)); d['splat'].scale = [d['s'] * pop] * 3
            if -.55 < w < 0: d['drop'].hide_render = False; d['drop'].location = d['end'] + Vector((0, 0, -w * 13))
        aim((-.7 + .9 * k, -15.4 + .5 * k, 1.25), (.12, -10.2, 1.62), 38, 2.6, (0, -10.6, 1.1))
    elif key == 'bread':
        if u < 1.5:   # one slice, falling
            show('street', 'bread'); land = 1.12; w = max(0, u - land); z = .55 + 5.6 * (1 - (u / land) ** 2) if u < land else .55 + .5 * abs(math.sin(w * 11)) * math.exp(-5 * w)
            BREAD.location = (.1, -10.4, z); BREAD.rotation_euler = (.25 + (land - min(u, land)) * 2.6, .2 + (land - min(u, land)) * 3.4, .25); aim((-.5, -14.4, .55), (.05, -10.4, max(.95, min(z, 3.6) * .75 + .3)), 40, 2.2, BREAD.location)
        else:         # eight ducks notice
            show('street', 'faces'); w = u - 1.5
            for i, (h, (x, z, y)) in enumerate(zip(FACE_O, FACES)):
                o = h.at
                see = w > .30 + .05 * i; h.wear(wave(f, i * 3), .06 if see else .5, 0 if see else .5, -.5 if see else 0, 0, i in (2, 5), False); o.location = (x, y - 2, 21 + z + .06 * math.sin(w * 9 + i)); o.rotation_euler = (.28 if see else -.1, 0, 0 if see else .5); o.scale = [1.05] * 3
            aim((0, -9.6 + .7 * ease(w / 1.1), 20.3), (0, -2, 21.0), 40, 4, (0, -2.6, 21.6))
    else:
        show('street', 'hero', 'bread', 'crater'); rig.location = (0, 0, -4.6); rig.rotation_euler = (0, .07, 0); chew = (f // 3) % 2 * .14
        hero(lid=1. if abs(u - 1.75) < .07 else .47, op=chew); HERO.location = (.18, -10.2, .05); HERO.rotation_euler = (0, .03 * math.sin(u * 5), 0); HERO.scale = (1, 1, 1 + .018 * math.sin(u * 9))
        BREAD.data = BITTEN; BREAD.location = (.20, -10.99, .70 - chew * .25); BREAD.rotation_euler = (.22, .12 + chew * .4, 0); BREAD.scale = [.46] * 3
        aim((-.1 + .15 * k, -14.1 + .4 * k, .95), (.10, -10.2, 1.35), 38, 2.6, (.15, -10.9, 1.0))
    if key != 'end': BREAD.data = WHOLE; BREAD.scale = [1] * 3
WHOLE, BITTEN = BREAD.data, bread(True)
render(pose, TOTAL)
