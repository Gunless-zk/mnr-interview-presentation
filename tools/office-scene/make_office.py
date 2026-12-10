"""An office and the blocks around it as a white model, standing on a dark contour map of the real ground.

The buildings, roads and trees are OpenStreetMap's (footprints, levels, building parts); the ground and its contour
lines are real elevation data. The office itself gets the most detail (floor bands, fins, parapets, roof plant), the
blocks around it a little less, and everything fades into the dark map at the edge of a disc.

Data, fetched once on the machine that renders (see fetch_site in this file), in one folder per site:
  osm.json                OpenStreetMap elements around the office (Overpass, "out body geom")
  dem_<z>_<x>_<y>.png     terrain tiles, Terrarium encoding: zoom 14 around the office, zoom 12 around the city

Run:  python3 make_office.py <data folder> <site> --out <folder> [--size 1920x1080] [--spp 160] [--gpu] [--light] [--blend]
      blender -b -P make_office.py -- <same arguments>
It builds with data calls only (no operators, no preference changes), so build() also runs inside an open Blender.

The model is 1:100 (one Blender unit is 100 m): a camera a few units away then gives the shallow focus of a scale model.
Credits: building and road data (c) OpenStreetMap contributors (ODbL); elevation from the Terrain Tiles open dataset.
"""
import bpy, glob, hashlib, json, math, os, struct, sys, time, zlib
import numpy as np
from mathutils import Vector
from mathutils.geometry import tessellate_polygon

BG = (0.003677, 0.003677, 0.003677)    # the deck's dark ground, #0C0C0C, in linear light
PAPER = (0.913, 0.913, 0.896)          # the deck's paper white, #F5F5F3
FIRE = (0.887, 0.067, 0.012)           # the deck's accent, #F2491D
U = 0.01                               # model scale: metres to Blender units
LEVEL = 3.7                            # metres per storey when only a count of levels is known
NEVER = 1e6
# The build-up, in seconds on the scene's clock (24 frames a second), after the reference recording:
#   0          the dark map alone, and the office's outline
#   T_BLOCKS   the model is there, dim and unlit
#   T_REVEAL   a ragged circle of "light" spreads from the office: inside it the faces that the sun will reach turn flat
#              white, the ground turns to bands along its contours, and a level of fire-coloured specks climbs the walls
#   T_FLASH    three frames of flat fire for the buildings on a flat white ground
#   T_WHITE    five frames of flat white that greys with distance, ringed with level lines
#   T_SHADE    the real light comes on (to T_DONE); then the street's furniture, the trees and the marks arrive
T_BLOCKS, T_REVEAL, T_FLASH, T_WHITE, T_SHADE = 0.3, (0.42, 1.8), 46 / 24, 49 / 24, 54 / 24; T_DONE = T_SHADE + 0.45

VIEW = ['cam']         # which of a site's cameras to use: 'cam' (the office close, to one side), 'wide' or 'stage'
MAP_LEVEL = {'cam': (1.0, 1.0, 4.0), 'close': (1.0, 1.0, 4.0), 'wide': (0.7, 0.22, 4.0), 'stage': (0.75, 0.0, 1.4)}         # the map's light beside the model, far from it, and how far that is (in radii)
SITES = {
    # 300 Water Street, Peterborough (Robinson Place): OpenStreetMap has the building without a name, so it is chosen by
    # its number. The camera stands to the east-south-east, on the Otonabee River's side.
    'peterborough': dict(lat=44.30304, lon=-78.31817, target='', target_id=995887447, label='Peterborough', radius=165.0, sun_azimuth=150.0, sun_elevation=46.0,
                         cam=dict(azimuth=112.0, elevation=27.0, distance=470.0, lens=56.0, shift_x=-0.165, shift_y=0.06, aim_z=12.0, fstop=1.8),
                         wide=dict(azimuth=112.0, elevation=27.0, distance=1600.0, lens=56.0, shift_x=0.0, shift_y=0.018, aim_z=12.0, fstop=0.7),
                         close=dict(azimuth=112.0, elevation=27.0, distance=470.0, lens=56.0, shift_x=0.0, shift_y=0.02, aim_z=14.0, fstop=1.8, radius=215.0),
                         stage=dict(azimuth=112.0, elevation=27.0, distance=800.0, lens=56.0, shift_x=0.0, shift_y=-0.030, aim_z=36.0, fstop=1.2)),
    'toronto': dict(lat=43.65441, lon=-79.38880, target='Air Miles Tower', label='Toronto', radius=165.0, sun_azimuth=88.0, sun_elevation=58.0,
                    cam=dict(azimuth=40.0, elevation=27.0, distance=470.0, lens=56.0, shift_x=-0.165, shift_y=0.06, aim_z=36.0, fstop=1.8),
                    # the whole model as an island in the middle of a wide frame (2496 x 1080): a 16:9 window on its left
                    # or right part puts the model to one side, clear of a page's words
                    wide=dict(azimuth=40.0, elevation=27.0, distance=1600.0, lens=56.0, shift_x=0.0, shift_y=0.018, aim_z=36.0, fstop=0.7),
                    # the office close and large in the middle of a wide frame (2560 x 1080), the town and the map out to every
                    # edge: a page shows a 16:9 part of it, with the office to one side of its words. A wider piece of town is built.
                    close=dict(azimuth=40.0, elevation=27.0, distance=470.0, lens=56.0, shift_x=0.0, shift_y=0.06, aim_z=36.0, fstop=1.8, radius=215.0),
                    # the model large, filling a 3:2 frame (1920 x 1280), and the map dying away into the dark before the
                    # frame's edges: a page can then show the clip at any size and place, and no edge shows
                    stage=dict(azimuth=40.0, elevation=27.0, distance=800.0, lens=56.0, shift_x=0.0, shift_y=0.040, aim_z=36.0, fstop=1.2)),
}

# ---------------------------------------------------------------- data

def read_png(path):
    """An 8-bit RGB or RGBA PNG as an array (rows, columns, 3). Blender's own Python has no image library."""
    data = open(path, 'rb').read(); assert data[:8] == b'\x89PNG\r\n\x1a\n', path
    pos, idat = 8, []
    while pos < len(data):
        n, kind = struct.unpack('>I4s', data[pos:pos + 8]); body = data[pos + 8:pos + 8 + n]; pos += 12 + n
        if kind == b'IHDR': w, h, depth, ctype, _, _, lace = struct.unpack('>IIBBBBB', body)
        elif kind == b'IDAT': idat.append(body)
    assert depth == 8 and ctype in (2, 6) and lace == 0, (path, depth, ctype, lace)
    bpp = 3 if ctype == 2 else 4; raw = zlib.decompress(b''.join(idat)); stride = w * bpp
    out = np.zeros((h, stride), np.uint8); prev = np.zeros(stride, np.int64)
    for y in range(h):
        f = raw[y * (stride + 1)]; line = np.frombuffer(raw, np.uint8, stride, y * (stride + 1) + 1).astype(np.int64)
        if f == 0: cur = line
        elif f == 1: cur = np.cumsum(line.reshape(-1, bpp), axis=0).reshape(-1) & 255
        elif f == 2: cur = (line + prev) & 255
        else:
            L, P, C = line.tolist(), prev.tolist(), [0] * stride
            for i in range(stride):
                a = C[i - bpp] if i >= bpp else 0; b = P[i]
                if f == 3: v = (a + b) >> 1
                else:
                    c = P[i - bpp] if i >= bpp else 0; p = a + b - c; pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                    v = a if pa <= pb and pa <= pc else b if pb <= pc else c
                C[i] = (L[i] + v) & 255
            cur = np.array(C, np.int64)
        out[y] = cur; prev = cur
    return out.reshape(h, w, bpp)[..., :3]

def blur(a, sigma):
    r = int(sigma * 3); k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2); k /= k.sum()
    p = np.pad(a, r, mode='edge'); p = np.stack([np.convolve(row, k, 'valid') for row in p]); p = np.stack([np.convolve(col, k, 'valid') for col in p.T]).T
    return p

class Dem:
    """The terrain tiles of one zoom level, joined, in metres east and north of the site."""
    def __init__(self, folder, z, lat, lon, sigma):
        names = sorted(glob.glob(os.path.join(folder, f'dem_{z}_*.png'))); assert names, (folder, z)
        key = [tuple(int(v) for v in os.path.basename(n)[:-4].split('_')[2:]) for n in names]
        x0, y0 = min(k[0] for k in key), min(k[1] for k in key); nx, ny = max(k[0] for k in key) - x0 + 1, max(k[1] for k in key) - y0 + 1
        H = np.zeros((ny * 256, nx * 256))
        for n, (x, y) in zip(names, key):
            a = read_png(n).astype(np.float64); H[(y - y0) * 256:(y - y0 + 1) * 256, (x - x0) * 256:(x - x0 + 1) * 256] = a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768
        self.H = blur(H, sigma) if sigma else H; n = 2 ** z
        self.cx = ((lon + 180) / 360 * n - x0) * 256 - 0.5; self.cy = ((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n - y0) * 256 - 0.5
        self.res = 156543.03392 * math.cos(math.radians(lat)) / n
    def edge(self, x, y):
        """How far inside the tiles a point is, in metres (negative outside)."""
        c, r = self.cx + x / self.res, self.cy - y / self.res; h, w = self.H.shape
        return np.minimum(np.minimum(c, w - 1 - c), np.minimum(r, h - 1 - r)) * self.res
    def at(self, x, y):
        c, r = self.cx + x / self.res, self.cy - y / self.res; h, w = self.H.shape
        c = np.clip(c, 0, w - 1.001); r = np.clip(r, 0, h - 1.001); c0, r0 = np.floor(c).astype(int), np.floor(r).astype(int); fc, fr = c - c0, r - r0
        H = self.H; return (H[r0, c0] * (1 - fc) + H[r0, c0 + 1] * fc) * (1 - fr) + (H[r0 + 1, c0] * (1 - fc) + H[r0 + 1, c0 + 1] * fc) * fr

class Ground:
    """Height of the real ground, in metres above the site's own ground: the close tiles, running out into the wide ones."""
    def __init__(self, folder, lat, lon):
        self.near, self.far = Dem(folder, 14, lat, lon, 2.2), Dem(folder, 12, lat, lon, 1.0)
        self.zero = 0.0; self.zero = float(self.h(np.array([0.0]), np.array([0.0]))[0])
    def h(self, x, y):
        x, y = np.asarray(x, float), np.asarray(y, float); t = np.clip(self.near.edge(x, y) / 500.0, 0, 1); t = t * t * (3 - 2 * t)
        return self.near.at(x, y) * t + self.far.at(x, y) * (1 - t) - self.zero
    def h1(self, x, y): return float(self.h(np.array([x]), np.array([y]))[0])

def area(ring): return 0.5 * sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1]))
def centroid(ring): return (sum(p[0] for p in ring) / len(ring), sum(p[1] for p in ring) / len(ring))
def inside(p, ring):
    x, y = p; odd = False
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0): odd = not odd
    return odd
def tidy(ring, ccw=True):
    """Drop the closing point and repeats; turn the ring anticlockwise (or clockwise, for a hole)."""
    out = []
    for p in ring:
        if not out or math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) > 0.05: out.append(p)
    if len(out) > 1 and math.hypot(out[0][0] - out[-1][0], out[0][1] - out[-1][1]) <= 0.05: out.pop()
    if len(out) < 3: return None
    a = area(out)
    if abs(a) < 6.0: return None
    return out if (a > 0) == ccw else out[::-1]
def stitch(lines):
    """Join the pieces of a relation's ring end to end."""
    lines = [l[:] for l in lines if len(l) > 1]; rings = []
    while lines:
        cur = lines.pop()
        while math.hypot(cur[0][0] - cur[-1][0], cur[0][1] - cur[-1][1]) > 0.05:
            for k, l in enumerate(lines):
                if math.hypot(l[0][0] - cur[-1][0], l[0][1] - cur[-1][1]) <= 0.05: cur += lines.pop(k)[1:]; break
                if math.hypot(l[-1][0] - cur[-1][0], l[-1][1] - cur[-1][1]) <= 0.05: cur += lines.pop(k)[::-1][1:]; break
            else: break
        rings.append(cur)
    return rings
def number(text):
    try: return float(str(text).replace('m', '').replace(',', '.').split(';')[0].strip())
    except ValueError: return None
def chance(*key):
    """A steady number from 0 to 1 for a thing (the same on every run), to vary heights and roof plant."""
    return int(hashlib.md5(repr(key).encode()).hexdigest()[:8], 16) / 0xFFFFFFFF

def fetch(folder, lat, lon, reach=900):
    """Download what a site is built from: OpenStreetMap's buildings, streets, trees, parks and water within `reach`
    metres (through the Overpass API), and the Terrain Tiles around it (zoom 14 and zoom 12, three by three)."""
    import urllib.request, urllib.parse
    os.makedirs(folder, exist_ok=True); around = f'(around:{reach},{lat},{lon})'
    kinds = (('way', '["building"]'), ('relation', '["building"]'), ('way', '["building:part"]'), ('relation', '["building:part"]'), ('way', '["highway"]'), ('node', '["natural"="tree"]'), ('way', '["leisure"]'), ('way', '["natural"="water"]'), ('relation', '["natural"="water"]'))
    query = '[out:json][timeout:90];(' + ''.join(f'{kind}{what}{around};' for kind, what in kinds) + ');out body geom;'
    for host in ('https://lz4.overpass-api.de', 'https://overpass-api.de', 'https://z.overpass-api.de'):
        try:
            req = urllib.request.Request(host + '/api/interpreter', data=urllib.parse.urlencode({'data': query}).encode(), headers={'User-Agent': 'office-scene/1.0'})
            raw = urllib.request.urlopen(req, timeout=120).read(); json.loads(raw); open(os.path.join(folder, 'osm.json'), 'wb').write(raw); break
        except Exception as e: print(host, repr(e)[:120])
    else: raise SystemExit('no Overpass server answered')
    for z in (14, 12):
        n = 2 ** z; x0 = int((lon + 180) / 360 * n); y0 = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
        for x in (x0 - 1, x0, x0 + 1):
            for y in (y0 - 1, y0, y0 + 1):
                path = os.path.join(folder, f'dem_{z}_{x}_{y}.png')
                if not os.path.exists(path): open(path, 'wb').write(urllib.request.urlopen(f'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png', timeout=60).read())

def load_osm(path, lat, lon):
    kx, ky = 111320.0 * math.cos(math.radians(lat)), 110540.0
    xy = lambda p: ((p['lon'] - lon) * kx, (p['lat'] - lat) * ky)
    solids, roads, trees, parks, waters = [], [], [], [], []
    for el in json.load(open(path, encoding='utf-8'))['elements']:
        t = el.get('tags', {})
        if 'building' in t or 'building:part' in t:
            if t.get('building:part') == 'no' or t.get('location') == 'underground' or number(t.get('layer', 0)) is not None and number(t.get('layer', 0)) < 0: continue
            if el['type'] == 'way': polys = [([xy(p) for p in el.get('geometry', [])], [])]
            else:
                outer = stitch([[xy(p) for p in m['geometry']] for m in el.get('members', []) if m.get('type') == 'way' and m.get('role') != 'inner' and 'geometry' in m])
                inner = stitch([[xy(p) for p in m['geometry']] for m in el.get('members', []) if m.get('type') == 'way' and m.get('role') == 'inner' and 'geometry' in m])
                polys = [(o, inner) for o in outer]
            for ring, holes in polys:
                ring = tidy(ring)
                if not ring: continue
                holes = [h for h in (tidy(h, ccw=False) for h in holes) if h and inside(h[0], ring)]
                top = number(t.get('height')); lv = number(t.get('building:levels'))
                if top is None and lv is not None: top = lv * LEVEL + (number(t.get('roof:levels')) or 0) * LEVEL * 0.8
                low = number(t.get('min_height'))
                if low is None: low = (number(t.get('building:min_level')) or 0) * LEVEL
                solids.append(dict(id=el['id'], part='building:part' in t, ring=ring, holes=holes, top=top, low=low, levels=lv, name=t.get('name', ''), tags=t, kids=[]))
        elif 'highway' in t and el['type'] == 'way': roads.append((t['highway'], [xy(p) for p in el.get('geometry', [])], t))
        elif t.get('natural') == 'tree' and el['type'] == 'node': trees.append(xy(el))
        elif t.get('natural') == 'water':             # a pond as one ring; a river or lake as a relation of outer and inner ways
            if el['type'] == 'way': shapes = [([xy(p) for p in el.get('geometry', [])], [])]
            else:
                hole = stitch([[xy(p) for p in m['geometry']] for m in el.get('members', []) if m.get('type') == 'way' and m.get('role') == 'inner' and 'geometry' in m])
                shapes = [(o, hole) for o in stitch([[xy(p) for p in m['geometry']] for m in el.get('members', []) if m.get('type') == 'way' and m.get('role') != 'inner' and 'geometry' in m])]
            for ring, holes in shapes:
                ring = tidy(ring)
                if ring: waters.append((ring, [h for h in (tidy(h, ccw=False) for h in holes) if h]))
        elif t.get('leisure') == 'park' and el['type'] == 'way':
            r = tidy([xy(p) for p in el.get('geometry', [])])
            if r: parks.append(r)
    whole = [s for s in solids if not s['part']]
    for p in (s for s in solids if s['part']):          # a building with parts is drawn as its parts, not as its outline
        c = centroid(p['ring'])
        for b in whole:
            xs = [q[0] for q in b['ring']]; ys = [q[1] for q in b['ring']]
            if min(xs) <= c[0] <= max(xs) and min(ys) <= c[1] <= max(ys) and inside(c, b['ring']): b['kids'].append(p); p['parent'] = b; break
    for p in (s for s in solids if s['part']):
        b = p.get('parent')
        if p['top'] is None: p['top'] = b['top'] if b and b['top'] else 3 * LEVEL
    for b in whole:
        if b['top'] is None: b['top'] = (2 + round(chance(b['id']) * 2)) * LEVEL * 0.9          # no height in the data: a low building
    return [s for s in solids if s['part'] or not s['kids']], whole, roads, trees, parks, waters

# ---------------------------------------------------------------- meshes

class Mesh:
    """Faces gathered for one object. Every face carries two times on the scene's clock: when it appears (born) and when
    something more detailed takes its place (dies). `rise` delays a face by its height, so things grow from the ground up."""
    def __init__(self): self.v, self.f, self.fb, self.fd = [], [], [], []; self.born, self.dies, self.rise, self.z0 = 0.0, NEVER, 0.0, 0.0
    def at(self, born=0.0, dies=NEVER, rise=0.0, z0=0.0): self.born, self.dies, self.rise, self.z0 = born, dies, rise, z0; return self
    def add(self, verts, faces):
        faces = list(faces); n = len(self.v); self.v.extend(verts); self.f.extend(tuple(i + n for i in f) for f in faces); self.fd.extend([self.dies] * len(faces))
        if self.rise: self.fb.extend(self.born + self.rise * max(0.0, sum(verts[i][2] for i in f) / len(f) - self.z0) for f in faces)
        else: self.fb.extend([self.born] * len(faces))
    def obj(self, scene, name, material, parent, smooth=False):
        me = bpy.data.meshes.new(name); me.from_pydata(self.v, [], self.f); me.update()
        if smooth: me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
        for key, vals in (('born', self.fb), ('dies', self.fd)):
            if len(vals) == len(me.polygons): me.attributes.new(key, 'FLOAT', 'FACE').data.foreach_set('value', vals)
        me.materials.append(material); ob = bpy.data.objects.new(name, me); scene.collection.objects.link(ob); ob.parent = parent; return ob

def offset(ring, d):
    """The ring moved outward by d metres (inward when negative), corners kept sharp. The ring runs anticlockwise."""
    n = len(ring); out = []
    for i in range(n):
        (ax, ay), (bx, by), (cx, cy) = ring[i - 1], ring[i], ring[(i + 1) % n]
        e0 = (bx - ax, by - ay); e1 = (cx - bx, cy - by); l0, l1 = math.hypot(*e0) or 1, math.hypot(*e1) or 1
        n0 = (e0[1] / l0, -e0[0] / l0); n1 = (e1[1] / l1, -e1[0] / l1); mx, my = n0[0] + n1[0], n0[1] + n1[1]; ml = math.hypot(mx, my)
        if ml < 1e-6: out.append((bx + n0[0] * d, by + n0[1] * d)); continue
        k = min(1.0 / max((mx * n0[0] + my * n0[1]) / ml, 0.35), 2.6); out.append((bx + mx / ml * d * k, by + my / ml * d * k))
    return out

def cap(M, ring, holes, z, up=True):
    loops = [[Vector((x, y, z)) for x, y in ring]] + [[Vector((x, y, z)) for x, y in h] for h in holes]
    pts = [p for l in loops for p in l]; tris = []
    for a, b, c in tessellate_polygon(loops):
        nz = (pts[b] - pts[a]).cross(pts[c] - pts[a]).z
        if abs(nz) < 1e-9: continue
        tris.append((a, b, c) if (nz > 0) == up else (a, c, b))
    M.add([tuple(p) for p in pts], tris)

def loft(M, ring, profile):
    """Walls through a profile of (offset, height) steps: one ring of the footprint at each step, joined by quads."""
    n = len(ring); rings = {}; verts = []; faces = []
    for k, (off, z) in enumerate(profile):
        r = rings.get(off)
        if r is None: r = rings[off] = ring if off == 0 else offset(ring, off)
        verts.extend((x, y, z) for x, y in r)
        if k:
            a, b = (k - 1) * n, k * n
            faces.extend((a + i, a + (i + 1) % n, b + (i + 1) % n, b + i) for i in range(n))
    M.add(verts, faces)

def box(M, cx, cy, z0, z1, w, d, ang):
    c, s = math.cos(ang), math.sin(ang); q = [(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)]
    p = [(cx + x * c - y * s, cy + x * s + y * c) for x, y in q]
    M.add([(x, y, z0) for x, y in p] + [(x, y, z1) for x, y in p], [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 6, 7)])

def cyl(M, x, y, z0, z1, r, n=10):
    ring = [(x + math.cos(k * 2 * math.pi / n) * r, y + math.sin(k * 2 * math.pi / n) * r) for k in range(n)]
    M.add([(a, b, z0) for a, b in ring] + [(a, b, z1) for a, b in ring], [(k, (k + 1) % n, n + (k + 1) % n, n + k) for k in range(n)] + [tuple(range(n, 2 * n))])

def beam(M, a, b, t):
    """A thin square bar from one point to another."""
    a, b = Vector(a), Vector(b); d = b - a
    if d.length < 1e-6: return
    u = d.cross(Vector((0, 0, 1)));  u = (u if u.length > 1e-6 else Vector((1, 0, 0))).normalized() * t / 2; v = d.cross(u).normalized() * t / 2
    q = [a - u - v, a + u - v, a + u + v, a - u + v, b - u - v, b + u - v, b + u + v, b - u + v]
    M.add([tuple(p) for p in q], [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 6, 7), (3, 2, 1, 0)])

def edges(ring):
    for p, q in zip(ring, ring[1:] + ring[:1]):
        l = math.hypot(q[0] - p[0], q[1] - p[1])
        if l > 1e-6: yield p, q, l, math.atan2(q[1] - p[1], q[0] - p[0]), ((q[0] - p[0]) / l, (q[1] - p[1]) / l), ((q[1] - p[1]) / l, -(q[0] - p[0]) / l)

def fins(M, ring, z0, z1, every, width, depth, out=0.0):
    """Upright ribs along every face: a curtain wall's mullions when close together, piers when far apart."""
    for p, q, l, ang, e, n in edges(ring):
        if l < every * 1.4: continue
        k = max(1, round(l / every))
        for i in range(k + 1):
            t = i / k; box(M, p[0] + (q[0] - p[0]) * t + n[0] * out, p[1] + (q[1] - p[1]) * t + n[1] * out, z0, z1, width, depth, ang)

def balconies(M, ring, z0, L, floors, key):
    for ei, (p, q, l, ang, e, n) in enumerate(edges(ring)):
        if l < 7.5: continue
        bays = int(l / 4.4)
        for k in range(bays):
            if chance(key, ei, k, 'bay') < 0.22: continue
            t = (k + 0.5) / bays; cx, cy = p[0] + (q[0] - p[0]) * t + n[0] * 0.7, p[1] + (q[1] - p[1]) * t + n[1] * 0.7; w = 2.6 + 0.8 * chance(key, ei, 'w')
            for f in range(1, floors):
                z = z0 + f * L
                box(M, cx, cy, z - 0.2, z, w, 1.5, ang); box(M, cx + n[0] * 0.72, cy + n[1] * 0.72, z, z + 1.05, w, 0.07, ang)
                for sgn in (-1, 1): box(M, cx + e[0] * sgn * (w / 2 - 0.04), cy + e[1] * sgn * (w / 2 - 0.04), z, z + 1.05, 0.07, 1.5, ang)

def railing(M, ring, z, inset=0.9, h=1.1):
    r = offset(ring, -inset)
    for p, q, l, ang, e, n in edges(r):
        if l < 0.8: continue
        box(M, (p[0] + q[0]) / 2, (p[1] + q[1]) / 2, z + h - 0.07, z + h, l, 0.07, ang); box(M, (p[0] + q[0]) / 2, (p[1] + q[1]) / 2, z + h * 0.5 - 0.04, z + h * 0.5, l, 0.05, ang)
        k = max(1, int(l / 2.4))
        for i in range(k): box(M, p[0] + (q[0] - p[0]) * i / k, p[1] + (q[1] - p[1]) * i / k, z, z + h, 0.07, 0.07, ang)

def roof_plant(M, ring, c, roof, key, tall, rich):
    """What stands on a roof: a penthouse with louvres, tanks, fans, ducts, a stair head, a rail, and masts on the tall ones."""
    ang0 = math.atan2(ring[1][1] - ring[0][1], ring[1][0] - ring[0][0]); pent = [(c[0] + (x - c[0]) * 0.42, c[1] + (y - c[1]) * 0.42) for x, y in ring]; hp = 0.0
    if all(inside(p, ring) for p in pent) and chance(key, 'pent') < 0.85:
        hp = 2.8 + 2.6 * chance(key, 'ph'); prof = [(0.0, roof)]; z = roof + 0.5
        while z + 0.45 < roof + hp - 0.5: prof += [(0.0, z), (-0.14, z + 0.06), (-0.14, z + 0.3), (0.0, z + 0.36)]; z += 0.45
        loft(M, pent, prof + [(0.0, roof + hp), (-0.3, roof + hp), (-0.3, roof + hp - 0.45)]); cap(M, offset(pent, -0.3), [], roof + hp - 0.45)
    spots = []
    for k in range((4 + int(chance(key, 'n') * 7)) * (2 if rich else 1)):
        v = ring[int(chance(key, k, 'v') * len(ring)) % len(ring)]; u = 0.5 + 0.34 * chance(key, k, 'u'); bx, by = c[0] + (v[0] - c[0]) * u, c[1] + (v[1] - c[1]) * u
        w, d, h = 1.4 + 3.2 * chance(key, k, 'w'), 1.2 + 2.4 * chance(key, k, 'd'), 0.9 + 1.7 * chance(key, k, 'h')
        if not all(inside((bx + sx * w * 0.85, by + sy * d * 0.85), ring) for sx in (-1, 1) for sy in (-1, 1)): continue
        kind = chance(key, k, 'kind'); spots.append((bx, by))
        if kind < 0.45: box(M, bx, by, roof, roof + h, w, d, ang0); box(M, bx, by, roof + h, roof + h + 0.12, w + 0.25, d + 0.25, ang0)
        elif kind < 0.7: cyl(M, bx, by, roof, roof + h * 0.9, min(w, d) * 0.5); cyl(M, bx, by, roof + h * 0.9, roof + h * 0.9 + 0.25, min(w, d) * 0.32, 8)
        elif kind < 0.86: box(M, bx, by, roof + 0.35, roof + 0.95, w * 2.6, 0.55, ang0 + (1.5708 if chance(key, k, 't') < 0.5 else 0)); box(M, bx, by, roof, roof + 0.35, 0.3, 0.3, ang0)
        else:
            for i in range(3): box(M, bx + math.cos(ang0) * (i - 1) * 1.5, by + math.sin(ang0) * (i - 1) * 1.5, roof, roof + 1.3, 1.1, d, ang0); cyl(M, bx + math.cos(ang0) * (i - 1) * 1.5, by + math.sin(ang0) * (i - 1) * 1.5, roof + 1.3, roof + 1.45, 0.42, 8)
    for a, b in zip(spots, spots[1:3]):                # a duct between two units, when they stand close
        if 2.0 < math.hypot(b[0] - a[0], b[1] - a[1]) < 10.0: beam(M, (a[0], a[1], roof + 0.5), (b[0], b[1], roof + 0.5), 0.3)
    if rich: railing(M, ring, roof)
    if tall or chance(key, 'mast') < 0.18:
        mx, my = (c[0] + (ring[0][0] - c[0]) * 0.2, c[1] + (ring[0][1] - c[1]) * 0.2); top = roof + hp; mh = 7 + 12 * chance(key, 'mh')
        box(M, mx, my, top, top + mh, 0.16, 0.16, 0.0)
        for i in range(3): beam(M, (mx - 1.1 + 0.25 * i, my, top + mh * (0.55 + 0.14 * i)), (mx + 1.1 - 0.25 * i, my, top + mh * (0.55 + 0.14 * i)), 0.08)
        for g in (0.9, 2.3, 3.6): beam(M, (mx, my, top + mh * 0.5), (mx + math.cos(g) * 2.6, my + math.sin(g) * 2.6, top), 0.04)

def solid(M, s, ground, detail, when=0.0):
    """One building or building part. detail 0: a plain block. 1: floor bands, a parapet, roof plant. 2: the office itself: deeper bands, fins."""
    ring, holes = s['ring'], s['holes']; c = centroid(ring); g = ground.h1(*c); a = area(ring); per = sum(math.hypot(q[0] - p[0], q[1] - p[1]) for p, q in zip(ring, ring[1:] + ring[:1]))
    z0, z1 = g + s['low'], g + max(s['top'], s['low'] + 2.5); foot = z0 if s['low'] > 0.5 else min(ground.h1(*p) for p in ring) - 1.5
    if a / per < 2.2 or (z1 - z0) < 5: detail = 0
    floors = max(1, round((z1 - z0) / LEVEL)); L = (z1 - z0) / floors; prof = [(0.0, foot)]; M.at(when)
    if detail:
        r = 0.34 if detail == 1 else 0.5; sp = 0.3 if detail == 1 else 0.27
        for k in range(floors):
            b = z0 + k * L; band = 0.1 if (k == 0 and s['low'] < 0.5) else sp
            prof += [(0.0, b + band * L), (-r, b + band * L), (-r, b + L - 0.04 * L), (0.0, b + L - 0.04 * L)]
        pz = 0.9 if detail == 1 else 1.25; prof += [(0.0, z1 + pz), (-0.4, z1 + pz), (-0.4, z1 + 0.12)]
        loft(M, ring, prof); roof = z1 + 0.12
        if holes: cap(M, ring, holes, roof)            # a courtyard: the roof goes around it
        else: cap(M, offset(ring, -0.4), [], roof)
    else:
        loft(M, ring, prof + [(0.0, z1)]); roof = z1; cap(M, ring, holes, z1)
    for h in holes: loft(M, h, [(0.0, foot), (0.0, z1)])
    if s['low'] > 0.5: cap(M, ring, holes, z0, up=False)
    key = s['id']; kind = (s['tags'].get('building') if not s['part'] else (s.get('parent') or s)['tags'].get('building')) or ''; tall = (z1 - z0) > 85
    if detail == 2:                                    # the office: mullions up every face, piers at the street, a frame around the roof
        fins(M, ring, foot, z1 + 0.6, 1.55, 0.18, 0.5, -0.05)
        if s['low'] < 0.5:
            fins(M, ring, foot, z0 + L * 1.05, 4.6, 0.7, 0.9, 0.12)
            for p, q, l, ang, e, n in edges(ring):
                if l > 9: box(M, (p[0] + q[0]) / 2 + n[0] * 1.3, (p[1] + q[1]) / 2 + n[1] * 1.3, z0 + L * 1.05, z0 + L * 1.05 + 0.22, l * 0.82, 2.6, ang)        # a canopy over the pavement
        posts = offset(ring, -0.9)
        for p, q, l, ang, e, n in edges(posts):
            k = max(1, round(l / 3.1))
            for i in range(k): box(M, p[0] + (q[0] - p[0]) * i / k, p[1] + (q[1] - p[1]) * i / k, roof, roof + 3.4, 0.16, 0.16, ang)
            box(M, (p[0] + q[0]) / 2, (p[1] + q[1]) / 2, roof + 3.2, roof + 3.4, l, 0.22, ang); box(M, (p[0] + q[0]) / 2, (p[1] + q[1]) / 2, roof + 1.7, roof + 1.82, l, 0.12, ang)
    elif detail:
        style = 'balcony' if kind in ('apartments', 'residential', 'hotel', 'dormitory') and floors > 3 else ('fins', 'fins', 'piers', 'bands')[int(chance(key, 'style') * 4) % 4]
        if style == 'balcony': balconies(M, ring, z0, L, floors, key)
        elif style == 'fins': fins(M, ring, z0 + (L if s['low'] < 0.5 else 0), z1 + 0.5, 2.9 + 1.2 * chance(key, 'fe'), 0.16, 0.42, -0.06)
        elif style == 'piers': fins(M, ring, foot, z1 + 0.9, 6.0 + 3 * chance(key, 'pe'), 0.75, 0.62, 0.0)
        if tall:                                       # a crown: the frame of the wall carried up past the roof
            fins(M, ring, z1, z1 + 5.5, 3.0, 0.2, 0.5, -0.1); loft(M, ring, [(0.0, z1 + 4.9), (0.0, z1 + 5.5), (-0.4, z1 + 5.5), (-0.4, z1 + 4.9), (0.0, z1 + 4.9)])
    if detail and a > 120 and (z1 - z0) > 7: roof_plant(M, ring, c, roof, key, tall, detail == 2 or (z1 - z0) > 20)
    M.at(); return z1

ROAD_WIDTH = dict(primary=13.5, primary_link=7, secondary=12, secondary_link=7, tertiary=10, tertiary_link=6, residential=8, unclassified=8, living_street=6, pedestrian=6, service=3.6)

def ribbon(M, line, width, ground, lift, step=6.0):
    pts = [line[0]]
    for p, q in zip(line, line[1:]):
        l = math.hypot(q[0] - p[0], q[1] - p[1]); n = max(1, int(l / step)); pts += [(p[0] + (q[0] - p[0]) * k / n, p[1] + (q[1] - p[1]) * k / n) for k in range(1, n + 1)]
    if len(pts) < 2: return
    xs, ys = np.array([p[0] for p in pts]), np.array([p[1] for p in pts]); zs = ground.h(xs, ys) + lift; verts = []
    for i in range(len(pts)):
        a, b = pts[max(i - 1, 0)], pts[min(i + 1, len(pts) - 1)]; dx, dy = b[0] - a[0], b[1] - a[1]; l = math.hypot(dx, dy) or 1; nx, ny = -dy / l * width / 2, dx / l * width / 2
        verts += [(pts[i][0] + nx, pts[i][1] + ny, zs[i]), (pts[i][0] - nx, pts[i][1] - ny, zs[i])]
    M.add(verts, [(2 * i + 1, 2 * i + 3, 2 * i + 2, 2 * i) for i in range(len(pts) - 1)])

def along(line, every, start=0.0):
    """Points every so many metres along a line: (x, y, direction)."""
    d = start
    for p, q in zip(line, line[1:]):
        l = math.hypot(q[0] - p[0], q[1] - p[1])
        if l < 1e-6: continue
        ang = math.atan2(q[1] - p[1], q[0] - p[0])
        while d < l: yield p[0] + (q[0] - p[0]) * d / l, p[1] + (q[1] - p[1]) * d / l, ang; d += every
        d -= l

def street(M_car, M_mark, line, w, ground, key, lanes):
    """What stands on a street: lamp posts down both sides, cars in the lanes, dashes down the middle."""
    for i, (x, y, ang) in enumerate(along(line, 27.0, 9.0)):
        side = 1 if i % 2 else -1; px, py = x - math.sin(ang) * side * (w / 2 + 1.4), y + math.cos(ang) * side * (w / 2 + 1.4); z = ground.h1(px, py)
        M_car.at(T_SHADE + 0.45 + 0.7 * chance(key, i, 'lamp')); box(M_car, px, py, z, z + 8.6, 0.16, 0.16, ang); beam(M_car, (px, py, z + 8.5), (px + math.sin(ang) * side * 2.3, py - math.cos(ang) * side * 2.3, z + 8.9), 0.1)
        box(M_car, px + math.sin(ang) * side * 2.3, py - math.cos(ang) * side * 2.3, z + 8.75, z + 8.95, 0.7, 0.3, ang + 1.5708)
    for lane in range(lanes):
        off = (lane - (lanes - 1) / 2) * 3.3; d0 = 30 * chance(key, lane, 'd0')
        for i, (x, y, ang) in enumerate(along(line, 6.3, d0)):
            c = chance(key, lane, i, 'car')
            if c > 0.3: continue
            cx, cy = x - math.sin(ang) * off, y + math.cos(ang) * off; z = ground.h1(cx, cy) + 0.12; long = c < 0.03; M_car.at(T_SHADE + 0.5 + 0.8 * chance(key, lane, i, 'when'))
            box(M_car, cx, cy, z + 0.25, z + (2.9 if long else 0.95), 11.5 if long else 4.3, 2.4 if long else 1.8, ang)
            if not long: box(M_car, cx - math.cos(ang) * 0.25, cy - math.sin(ang) * 0.25, z + 0.95, z + 1.42, 2.1, 1.55, ang)
    M_mark.at(T_SHADE + 0.35 + 0.4 * chance(key, 'dash'))
    for i, (x, y, ang) in enumerate(along(line, 9.0, 2.0)): box(M_mark, x, y, ground.h1(x, y) + 0.13, ground.h1(x, y) + 0.16, 3.2, 0.22, ang)

ICO = None
def tree(M, x, y, z, key):
    global ICO
    if ICO is None:
        t = (1 + 5 ** 0.5) / 2; v = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t), (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
        f = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
        vs = [Vector(p).normalized() for p in v]; mid = {}; faces = []
        def m(a, b):
            k = (min(a, b), max(a, b))
            if k not in mid: vs.append(((vs[a] + vs[b]) / 2).normalized()); mid[k] = len(vs) - 1
            return mid[k]
        for a, b, c in f:
            ab, bc, ca = m(a, b), m(b, c), m(c, a); faces += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
        ICO = ([tuple(p) for p in vs], faces)
    r = 2.4 + 2.2 * chance(key, 'r'); h = 3.2 + 2.6 * chance(key, 'h'); sq = 0.85 + 0.3 * chance(key, 's'); M.at(T_SHADE + 0.4 + 0.8 * chance(key, 'when'))
    M.add([(x + px * r, y + py * r, z + h + r * 0.55 + pz * r * sq) for px, py, pz in ICO[0]], ICO[1])
    box(M, x, y, z - 0.5, z + h + r * 0.4, 0.5, 0.5, chance(key, 'a') * 3.14)

def grid(ground, half, step, keep, lift=0.0, born=None):
    """A square sheet of ground, of which only the faces that keep(x, y of the face's middle) chooses are made."""
    n = int(2 * half / step) + 1; ax = np.linspace(-half, half, n); X, Y = np.meshgrid(ax, ax); Z = ground.h(X, Y) + lift
    mx, my = (X[:-1, :-1] + X[1:, 1:]) / 2, (Y[:-1, :-1] + Y[1:, 1:]) / 2; ok = keep(mx, my); idx = np.arange(n * n).reshape(n, n)
    quads = np.stack([idx[:-1, :-1][ok], idx[:-1, 1:][ok], idx[1:, 1:][ok], idx[1:, :-1][ok]], -1)
    used = np.zeros(n * n, bool); used[quads.ravel()] = True; remap = np.cumsum(used) - 1
    V = np.stack([X.ravel()[used], Y.ravel()[used], Z.ravel()[used]], -1); M = Mesh(); M.v = [tuple(p) for p in V.tolist()]; M.f = [tuple(q) for q in remap[quads].tolist()]
    M.fb = born(mx[ok], my[ok]).tolist() if born else [0.0] * len(M.f); M.fd = [NEVER] * len(M.f); return M

# ---------------------------------------------------------------- materials

def math_node(nt, op, a, b=None, c=None, clamp=False):
    n = nt.nodes.new('ShaderNodeMath'); n.operation = op; n.use_clamp = clamp
    for k, v in enumerate((a, b, c)):
        if v is None: continue
        if isinstance(v, (int, float)): n.inputs[k].default_value = v
        else: nt.links.new(v, n.inputs[k])
    return n.outputs[0]
def mix_color(nt, fac, a, b, clamp=True):
    n = nt.nodes.new('ShaderNodeMix'); n.data_type = 'RGBA'; n.clamp_factor = clamp; n.clamp_result = False
    for sock, v in ((n.inputs['Factor'], fac), (n.inputs['A'], a), (n.inputs['B'], b)):
        if hasattr(v, 'links'): nt.links.new(v, sock)
        else: sock.default_value = v if isinstance(v, float) else (*v, 1.0)
    return n.outputs['Result']
def map_range(nt, value, a, b, c, d, smooth=False):
    n = nt.nodes.new('ShaderNodeMapRange'); n.clamp = True; nt.links.new(value, n.inputs['Value'])
    if smooth: n.interpolation_type = 'SMOOTHSTEP'
    for key, v in (('From Min', a), ('From Max', b), ('To Min', c), ('To Max', d)): n.inputs[key].default_value = v
    return n.outputs['Result']
def new_material(name):
    mat = bpy.data.materials.new(name); nt = mat.node_tree; nt.nodes.clear(); return mat, nt
def place_nodes(nt):
    """Where a thing is, in metres (the objects sit unmoved under the scaled root, so object space is the real one)."""
    tc = nt.nodes.new('ShaderNodeTexCoord'); pos = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(tc.outputs['Object'], pos.inputs[0])
    M = lambda *a, **k: math_node(nt, *a, **k)
    away = M('SQRT', M('ADD', M('MULTIPLY', pos.outputs['X'], pos.outputs['X']), M('MULTIPLY', pos.outputs['Y'], pos.outputs['Y'])))
    return pos, away, M
def lines_at(nt, M, pos, spacing, width, heavy=5, heavier=1.9):
    """1 on a contour line, 0 off it. The width is in metres across the ground: it is turned into a band of height by the slope."""
    geo = nt.nodes.new('ShaderNodeNewGeometry'); nor = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(geo.outputs['Normal'], nor.inputs[0])
    nz = M('MAXIMUM', M('ABSOLUTE', nor.outputs['Z']), 0.05); grad = M('DIVIDE', M('SQRT', M('SUBTRACT', 1.0, M('MULTIPLY', nz, nz), clamp=True)), nz)
    phase = M('DIVIDE', pos.outputs['Z'], spacing); dist = M('MULTIPLY', M('ABSOLUTE', M('SUBTRACT', M('FRACT', M('ADD', phase, 0.5)), 0.5)), spacing)
    major = M('LESS_THAN', M('FLOORED_MODULO', M('ROUND', phase), float(heavy)), 0.5)
    w = M('MULTIPLY', width * 0.5, M('ADD', 1.0, M('MULTIPLY', major, heavier - 1.0)))
    return M('LESS_THAN', dist, M('MULTIPLY', w, M('MAXIMUM', grad, 0.004))), major

CLOCK = {}
def clock_value():
    """The scene's clock, in seconds: one number in a node group that every material shares. It is keyed on every frame;
    until then it stands at 99, so a still shows the finished model."""
    if 'value' not in CLOCK:
        tree = bpy.data.node_groups.new('Office clock', 'ShaderNodeTree'); tree.interface.new_socket('Seconds', in_out='OUTPUT', socket_type='NodeSocketFloat')
        tree.interface.new_socket('Calm', in_out='OUTPUT', socket_type='NodeSocketFloat'); out = tree.nodes.new('NodeGroupOutput')
        value = tree.nodes.new('ShaderNodeValue'); tree.links.new(value.outputs[0], out.inputs[0]); value.outputs[0].default_value = 99.0
        calm = tree.nodes.new('ShaderNodeValue'); tree.links.new(calm.outputs[0], out.inputs[1]); calm.outputs[0].default_value = 0.0
        tree.interface.new_socket('Leave', in_out='OUTPUT', socket_type='NodeSocketFloat'); out = [n for n in tree.nodes if n.bl_idname == 'NodeGroupOutput'][0]
        leave = tree.nodes.new('ShaderNodeValue'); tree.links.new(leave.outputs[0], out.inputs[2]); leave.outputs[0].default_value = 0.0
        CLOCK['tree'], CLOCK['value'], CLOCK['calm'], CLOCK['leave'] = tree, value.outputs[0], calm.outputs[0], leave.outputs[0]
    return CLOCK['value']
def clock(nt, calm=False, leave=False):
    """The clock in a material. With calm=True, the second number: 1 while a loop takes the model back (the clock runs
    backward then, and the flash and the white phase must not play a second time). With leave=True, the third: it runs
    from 0 to 1 while the mark over the office draws in to a point of light, and is 2 once that point has left."""
    clock_value(); n = nt.nodes.new('ShaderNodeGroup'); n.node_tree = CLOCK['tree']; return n.outputs[2 if leave else 1 if calm else 0]
def face_number(nt, name):
    n = nt.nodes.new('ShaderNodeAttribute'); n.attribute_type = 'GEOMETRY'; n.attribute_name = name; return n.outputs['Fac']
def shown(nt, M, t):
    """1 while a face is there: after it is born and before what replaces it."""
    return M('MULTIPLY', M('GREATER_THAN', t, M('SUBTRACT', face_number(nt, 'born'), 1e-4)), M('LESS_THAN', t, M('SUBTRACT', face_number(nt, 'dies'), 1e-4)))

def clay(name, albedo, radius, edge=0.16, lines=None, lit=1.0, role=None, sun=(0, 0, 1), span=165.0):
    """Matt clay, white for the office and dark for the town. It darkens toward the rim of the disc, so the model comes
    out of the dark. On the ground, contour lines (spacing, width, tone).
    `role` gives a thing its part in the build-up (see the timeline at the top): 'solid' for buildings, 'floor' for the
    ground; without one it simply appears when its faces are born. `lit` is how bright a building's flat white is."""
    mat, nt = new_material(name); pos, away, M = place_nodes(nt); t = clock(nt); loud = M('SUBTRACT', 1.0, clock(nt, calm=True))
    fade = map_range(nt, away, radius * 0.3, radius * 1.0, 1.0, edge, smooth=True) if radius else 1.0
    col = mix_color(nt, fade, tuple(BG[0] * 3 for c in PAPER), tuple(c * albedo for c in PAPER))
    if lines:
        on, major = lines_at(nt, M, pos, *lines[:2]); col = mix_color(nt, M('MULTIPLY', on, 0.7), col, tuple(c * lines[2] for c in PAPER))
    surface = nt.nodes.new('ShaderNodeBsdfDiffuse'); nt.links.new(col, surface.inputs['Color']); there = shown(nt, M, t)
    if role:
        tc = nt.nodes.new('ShaderNodeTexCoord'); noise = nt.nodes.new('ShaderNodeTexNoise'); noise.inputs['Scale'].default_value = 1 / 45.0; noise.inputs['Detail'].default_value = 2.0; nt.links.new(tc.outputs['Object'], noise.inputs['Vector'])
        ragged = M('ADD', away, M('MULTIPLY', M('SUBTRACT', noise.outputs[0], 0.5), 70.0))           # distance from the office, with a ragged edge
        reach = map_range(nt, t, T_REVEAL[0], T_REVEAL[1], -30.0, span * 1.4); inside = M('LESS_THAN', ragged, reach); rim = M('LESS_THAN', M('ABSOLUTE', M('SUBTRACT', ragged, reach)), 1.5)
        cam = nt.nodes.new('ShaderNodeCameraData'); depth = map_range(nt, cam.outputs['View Distance'], 3.2, 6.6, 1.0, 0.28)       # the flat white greys with distance
        if role == 'solid':
            geo = nt.nodes.new('ShaderNodeNewGeometry'); dot = nt.nodes.new('ShaderNodeVectorMath'); dot.operation = 'DOT_PRODUCT'; nt.links.new(geo.outputs['Normal'], dot.inputs[0]); dot.inputs[1].default_value = sun
            ao = nt.nodes.new('ShaderNodeAmbientOcclusion'); ao.inputs['Distance'].default_value = 3.0 * U; ao.samples = 6
            sunny = M('MULTIPLY', M('GREATER_THAN', dot.outputs['Value'], 0.12), M('GREATER_THAN', ao.outputs['AO'], 0.6))          # two tones: in the sun and in the open, or not
            level = M('MAXIMUM', M('MULTIPLY', M('MAXIMUM', M('MULTIPLY', inside, sunny), rim), lit), M('ADD', 0.006, M('MULTIPLY', M('MAXIMUM', dot.outputs['Value'], 0.0), 0.028)))
            flat = mix_color(nt, level, (0.0, 0.0, 0.0), PAPER)
            vor = nt.nodes.new('ShaderNodeTexVoronoi'); vor.voronoi_dimensions = '3D'; vor.feature = 'F1'; vor.inputs['Scale'].default_value = 1 / 1.5; nt.links.new(tc.outputs['Object'], vor.inputs['Vector'])
            scan = map_range(nt, t, 0.8, T_FLASH - 0.04, -10.0, 125.0); speck = M('MULTIPLY', M('LESS_THAN', vor.outputs['Distance'], 0.2), M('LESS_THAN', M('ABSOLUTE', M('SUBTRACT', pos.outputs['Z'], scan)), 6.5))
            flat = mix_color(nt, M('MULTIPLY', M('MULTIPLY', speck, inside), loud), flat, tuple(c * 1.15 for c in FIRE))
            flat = mix_color(nt, M('MULTIPLY', M('GREATER_THAN', t, T_FLASH - 1e-4), loud), flat, tuple(c * lit ** 1.25 for c in FIRE))
            ring = M('LESS_THAN', M('FRACT', M('DIVIDE', pos.outputs['Z'], LEVEL)), 0.07)             # level lines around the walls, one a storey
            white = mix_color(nt, M('MULTIPLY', ring, 0.5), mix_color(nt, depth if lit < 0.99 else 1.0, (0.0, 0.0, 0.0), tuple(c * (0.55 + 0.45 * lit) for c in PAPER)), tuple(c * 0.2 for c in PAPER))
            flat = mix_color(nt, M('MULTIPLY', M('GREATER_THAN', t, T_WHITE - 1e-4), loud), flat, white)
        else:
            band = M('LESS_THAN', M('FRACT', M('SUBTRACT', M('DIVIDE', pos.outputs['Z'], 0.35), M('MULTIPLY', t, 0.5))), 0.5)        # bands along the contours, creeping
            flat = mix_color(nt, M('MAXIMUM', M('MULTIPLY', band, 0.46), M('MULTIPLY', rim, 0.9)), tuple(BG[0] * 1.5 for c in PAPER), PAPER)
            flat = mix_color(nt, M('MULTIPLY', M('GREATER_THAN', t, T_FLASH - 1e-4), loud), flat, tuple(c * 0.5 for c in PAPER))
            flat = mix_color(nt, M('MULTIPLY', M('GREATER_THAN', t, T_WHITE - 1e-4), loud), flat, mix_color(nt, depth, (0.0, 0.0, 0.0), tuple(c * 0.8 for c in PAPER)))
            there = M('MULTIPLY', there, M('MAXIMUM', inside, M('MULTIPLY', M('GREATER_THAN', t, T_FLASH - 1e-4), loud)))      # outside the circle the map still shows through
        em = nt.nodes.new('ShaderNodeEmission'); nt.links.new(flat, em.inputs['Color']); mix = nt.nodes.new('ShaderNodeMixShader')
        nt.links.new(map_range(nt, t, T_SHADE, T_DONE, 0.0, 1.0, smooth=True), mix.inputs['Fac']); nt.links.new(em.outputs[0], mix.inputs[1]); nt.links.new(surface.outputs[0], mix.inputs[2]); surface = mix
    clear = nt.nodes.new('ShaderNodeBsdfTransparent'); gate = nt.nodes.new('ShaderNodeMixShader'); nt.links.new(there, gate.inputs['Fac'])
    nt.links.new(clear.outputs[0], gate.inputs[1]); nt.links.new(surface.outputs[0], gate.inputs[2])
    out = nt.nodes.new('ShaderNodeOutputMaterial'); nt.links.new(gate.outputs[0], out.inputs['Surface']); return mat

def map_material(name, radius, spacing, width, reach):
    """The dark map around the model: only its contour lines give light. Brighter near the disc, gone far away."""
    mat, nt = new_material(name); pos, away, M = place_nodes(nt); on, major = lines_at(nt, M, pos, spacing, width)
    level = M('MULTIPLY', on, M('ADD', 0.3, M('MULTIPLY', major, 0.42)))
    level = M('MULTIPLY', level, map_range(nt, away, radius, reach, 1.0, 0.0, smooth=True)); cam = nt.nodes.new('ShaderNodeCameraData')
    level = M('MULTIPLY', level, map_range(nt, away, radius, radius * MAP_LEVEL[VIEW[0]][2], *MAP_LEVEL[VIEW[0]][:2], smooth=True))
    level = M('MULTIPLY', level, map_range(nt, cam.outputs['View Distance'], 1.7, 3.3, 0.1, 1.0, smooth=True))
    col = mix_color(nt, level, BG, tuple(c * 0.9 for c in PAPER), clamp=False)
    em = nt.nodes.new('ShaderNodeEmission'); nt.links.new(col, em.inputs['Color'])
    out = nt.nodes.new('ShaderNodeOutputMaterial'); nt.links.new(em.outputs[0], out.inputs['Surface']); return mat

def plan_material(name, radius, reach, until=None):
    """Outlines of the buildings and streets beyond the disc, as faint lines of light that die away where the data ends.
    With `until`, the same for the footprints inside the disc: drawn at once, and gone when the ground arrives."""
    mat, nt = new_material(name); pos, away, M = place_nodes(nt)
    cam = nt.nodes.new('ShaderNodeCameraData'); near = map_range(nt, cam.outputs['View Distance'], 1.7, 3.3, 0.1, 1.0, smooth=True)      # lines close to the lens would be wide blurs: they stay dim
    level = M('MULTIPLY', M('MULTIPLY', map_range(nt, away, radius, reach, 0.5, 0.0, smooth=True), near), map_range(nt, away, radius, radius * MAP_LEVEL[VIEW[0]][2], *MAP_LEVEL[VIEW[0]][:2], smooth=True)) if not until else map_range(nt, clock(nt), until, until + 0.3, 0.5, 0.0, smooth=True)
    col = mix_color(nt, level, BG, PAPER)
    em = nt.nodes.new('ShaderNodeEmission'); nt.links.new(col, em.inputs['Color'])
    out = nt.nodes.new('ShaderNodeOutputMaterial'); nt.links.new(em.outputs[0], out.inputs['Surface']); return mat

def glow(name, color, strength, start=None, grow=None):
    """Plain light. With `start`, it comes on at that time. With `grow` (from, to, height), it climbs: only what lies below the rising level shows."""
    mat, nt = new_material(name); em = nt.nodes.new('ShaderNodeEmission'); em.inputs['Color'].default_value = (*color, 1); em.inputs['Strength'].default_value = strength; surface = em
    if start is not None:                              # dark until then, and no dark shape in front of the map either
        nt.links.new(map_range(nt, clock(nt), start, start + 0.25, 0.0, strength, smooth=True), em.inputs['Strength']); M = lambda *a, **k: math_node(nt, *a, **k)
        clear = nt.nodes.new('ShaderNodeBsdfTransparent'); gate = nt.nodes.new('ShaderNodeMixShader'); nt.links.new(M('GREATER_THAN', clock(nt), start), gate.inputs['Fac'])
        nt.links.new(clear.outputs[0], gate.inputs[1]); nt.links.new(em.outputs[0], gate.inputs[2]); surface = gate
    if grow:
        pos, away, M = place_nodes(nt); clear = nt.nodes.new('ShaderNodeBsdfTransparent'); gate = nt.nodes.new('ShaderNodeMixShader')
        nt.links.new(M('LESS_THAN', pos.outputs['Z'], map_range(nt, clock(nt), grow[0], grow[1], -1.0, grow[2])), gate.inputs['Fac']); nt.links.new(clear.outputs[0], gate.inputs[1]); nt.links.new(surface.outputs[0], gate.inputs[2]); surface = gate
    out = nt.nodes.new('ShaderNodeOutputMaterial'); nt.links.new(surface.outputs[0], out.inputs['Surface']); return mat

def water(name, radius):
    """Water: a flat grey sheet, a little lighter than the ground, with long gently waving lines across it."""
    mat, nt = new_material(name); pos, away, M = place_nodes(nt); t = clock(nt)
    wave = M('ADD', pos.outputs['Y'], M('MULTIPLY', M('SINE', M('MULTIPLY', pos.outputs['X'], 0.085)), 2.4))
    line = M('LESS_THAN', M('FRACT', M('DIVIDE', wave, 5.5)), 0.09); fade = map_range(nt, away, radius * 0.3, radius, 1.0, 0.35, smooth=True)
    col = mix_color(nt, M('MULTIPLY', fade, M('ADD', 0.3, M('MULTIPLY', line, 0.7))), tuple(BG[0] * 3 for c in PAPER), tuple(c * 0.62 for c in PAPER))
    surface = nt.nodes.new('ShaderNodeBsdfDiffuse'); nt.links.new(col, surface.inputs['Color'])
    clear = nt.nodes.new('ShaderNodeBsdfTransparent'); gate = nt.nodes.new('ShaderNodeMixShader'); nt.links.new(shown(nt, M, t), gate.inputs['Fac']); nt.links.new(clear.outputs[0], gate.inputs[1]); nt.links.new(surface.outputs[0], gate.inputs[2])
    out = nt.nodes.new('ShaderNodeOutputMaterial'); nt.links.new(gate.outputs[0], out.inputs['Surface']); return mat

def mark_light(name, color, strength, start, centre):
    """The mark over the office: it comes on at `start`. When the site is left, it draws in to its centre (the line from
    the roof first, then the ring, then the arms of the plus) and is a point of light, brighter as it shrinks; then it is
    gone, and the film's own point of light, drawn over the frames, carries on from there (tools/office-scene/join.py)."""
    mat, nt = new_material(name); pos, away, M = place_nodes(nt); t = clock(nt); leave = clock(nt, leave=True)
    d = M('SQRT', M('ADD', M('ADD', M('POWER', M('SUBTRACT', pos.outputs['X'], centre[0]), 2.0), M('POWER', M('SUBTRACT', pos.outputs['Y'], centre[1]), 2.0)), M('POWER', M('SUBTRACT', pos.outputs['Z'], centre[2]), 2.0)))
    on = M('MULTIPLY', M('MULTIPLY', M('GREATER_THAN', t, start), M('LESS_THAN', d, map_range(nt, leave, 0.0, 1.0, 40.0, 1.5, smooth=True))), M('LESS_THAN', leave, 1.5))
    em = nt.nodes.new('ShaderNodeEmission'); em.inputs['Color'].default_value = (*color, 1)
    nt.links.new(M('MULTIPLY', map_range(nt, t, start, start + 0.25, 0.0, strength, smooth=True), map_range(nt, leave, 0.0, 1.0, 1.0, 3.2)), em.inputs['Strength'])
    clear = nt.nodes.new('ShaderNodeBsdfTransparent'); gate = nt.nodes.new('ShaderNodeMixShader'); nt.links.new(on, gate.inputs['Fac']); nt.links.new(clear.outputs[0], gate.inputs[1]); nt.links.new(em.outputs[0], gate.inputs[2])
    out = nt.nodes.new('ShaderNodeOutputMaterial'); nt.links.new(gate.outputs[0], out.inputs['Surface']); return mat

# ---------------------------------------------------------------- the scene

def build(scene, folder, site, light=False, log=print):
    S = SITES[site]; R = S[VIEW[0]].get('radius', S['radius']); t0 = time.time()
    ground = Ground(folder, S['lat'], S['lon']); solids, whole, roads, trees, parks, waters = load_osm(os.path.join(folder, 'osm.json'), S['lat'], S['lon'])
    log(f'data: {len(solids)} solids, {len(roads)} ways, {len(trees)} trees, ground {ground.zero:.1f} m, {time.time() - t0:.1f} s')
    root = bpy.data.objects.new('Model 1:100', None); scene.collection.objects.link(root); root.scale = (U, U, U); CLOCK.clear()
    target = next((b for b in whole if (S.get('target') and b['name'] == S['target']) or b['id'] == S.get('target_id')), None); assert target, (S.get('target'), S.get('target_id'))
    mine = target['kids'] or [target]; mine_ids = {id(s) for s in mine}
    M_office, M_near, M_plan, M_foot = Mesh(), Mesh(), Mesh(), Mesh(); top = 0.0
    for s in solids:
        c = centroid(s['ring']); d = math.hypot(*c)
        if d > R - 6:
            if d < 620: ribbon(M_plan, s['ring'] + s['ring'][:1], 0.8, ground, 0.35, step=30.0)       # beyond the disc a building is only its outline, drawn in light on the map
            continue
        ribbon(M_foot, s['ring'] + s['ring'][:1], 0.8, ground, 0.35, step=30.0)                       # inside it, the outline comes first and the block rises from it
        if id(s) in mine_ids: top = max(top, solid(M_office, s, ground, 2, T_BLOCKS))
        else: solid(M_near, s, ground, 0 if light else 1, T_BLOCKS + 0.05 + 0.3 * d / R + 0.12 * chance(s['id'], 'block'))
    sa, se = math.radians(S.get('sun_azimuth', S['cam']['azimuth'] + 62)), math.radians(S.get('sun_elevation', 34)); to_sun = (math.sin(sa) * math.cos(se), math.cos(sa) * math.cos(se), math.sin(se))
    white = clay('Office', 0.94, 0, lit=1.0, role='solid', sun=to_sun, span=R); town = clay('Town', 0.15, R, edge=0.3, lit=0.3, role='solid', sun=to_sun, span=R)         # the town is a dark model: only the office is white
    office = M_office.obj(scene, 'Office', white, root); M_near.obj(scene, 'Town', town, root); M_foot.obj(scene, 'Footprints', plan_material('Footprints', R, 600.0, until=T_FLASH - 0.3), root)
    # streets: the roadway, kerbs, dashes, lamps and cars inside the disc; beyond it only lines of light on the map
    M_road, M_kerb, M_path, M_tree, M_car, M_dash = Mesh(), Mesh(), Mesh(), Mesh(), Mesh(), Mesh()
    for k, (kind, line, tags) in enumerate(roads):
        if tags.get('tunnel') == 'yes' or tags.get('indoor') == 'yes' or number(tags.get('layer', 0)) not in (None, 0.0) or len(line) < 2: continue
        inner = [p for p in line if math.hypot(*p) < R - 2]; outer = [p for p in line if R + 4 <= math.hypot(*p) < 640]; w = ROAD_WIDTH.get(kind)
        if w:
            if len(inner) > 1:
                wave = T_DONE - 0.1 + 0.3 * math.hypot(*inner[0]) / R; M_road.at(wave); M_kerb.at(wave + 0.2); ribbon(M_road, inner, w, ground, 0.10 + 0.02 * (w > 9))
                if not light:
                    for side in (-1, 1): ribbon(M_kerb, [(x - math.sin(a) * side * (w / 2 + 0.2), y + math.cos(a) * side * (w / 2 + 0.2)) for x, y, a in along(inner, 4.0)], 0.4, ground, 0.24)
                    if w >= 8: street(M_car, M_dash, inner, w, ground, k, 3 if w > 12 else 2)
            if len(outer) > 1 and w > 5: ribbon(M_plan, outer, 0.9 if w < 11 else 1.5, ground, 0.3, step=20.0)
        elif kind in ('footway', 'path', 'steps', 'cycleway') and not light:
            if len(inner) > 1: M_path.at(T_SHADE + 0.2 + 0.5 * chance(k, 'path')); ribbon(M_path, inner, 2.0, ground, 0.07)
            if len(outer) > 1: ribbon(M_plan, outer, 0.35, ground, 0.3, step=20.0)
    M_road.obj(scene, 'Streets', clay('Streets', 0.07, R), root)
    if not light:
        M_kerb.obj(scene, 'Kerbs', clay('Kerbs', 0.3, R), root); M_path.obj(scene, 'Paths', clay('Paths', 0.2, R), root)
        M_car.obj(scene, 'Street furniture', clay('Street furniture', 0.34, R), root); M_dash.obj(scene, 'Lane marks', clay('Lane marks', 0.5, R), root)
        for k, (x, y) in enumerate(trees):
            d = math.hypot(x, y)
            if d < R - 8:
                if not any(inside((x, y), b['ring']) for b in whole if abs(b['ring'][0][0] - x) < 120 and abs(b['ring'][0][1] - y) < 120): tree(M_tree, x, y, ground.h1(x, y), k)
            elif d < 640: cyl(M_plan, x, y, ground.h1(x, y) + 0.25, ground.h1(x, y) + 0.3, 1.5, 8)
        M_tree.obj(scene, 'Trees', clay('Trees', 0.2, R), root, smooth=True)
        # the map's own drawing: range rings, two axes with ticks, a cross at every 80 m
        for rr in (R + 80, R + 160, R + 240, R + 320):
            n = 240; ang = np.linspace(0, 2 * math.pi, n, endpoint=False); verts = []
            for r in (rr - 0.3, rr + 0.3):
                x, y = np.cos(ang) * r, np.sin(ang) * r; verts += list(zip(x.tolist(), y.tolist(), (ground.h(x, y) + 0.3).tolist()))
            M_plan.add(verts, [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n) if i % 4 != 3])
        for ax in range(4):
            ca, sa = math.cos(ax * math.pi / 2), math.sin(ax * math.pi / 2); ribbon(M_plan, [(ca * (R + 12), sa * (R + 12)), (ca * 640, sa * 640)], 0.5, ground, 0.3, step=20.0)
            for d in range(int(R) + 20, 640, 20): ribbon(M_plan, [(ca * d - sa * (5 if d % 100 else 11), sa * d + ca * (5 if d % 100 else 11)), (ca * d + sa * (5 if d % 100 else 11), sa * d - ca * (5 if d % 100 else 11))], 0.5, ground, 0.3, step=30.0)
        for gx in range(-640, 641, 80):
            for gy in range(-640, 641, 80):
                if math.hypot(gx, gy) > R + 30 and gx and gy:
                    ribbon(M_plan, [(gx - 5, gy), (gx + 5, gy)], 0.5, ground, 0.3, step=30.0); ribbon(M_plan, [(gx, gy - 5), (gx, gy + 5)], 0.5, ground, 0.3, step=30.0)
    if waters:
        edges = np.array([(x0, y0, x1, y1) for ring, holes in waters for r in [ring] + holes for (x0, y0), (x1, y1) in zip(r, r[1:] + r[:1]) if max(y0, y1) >= -R - 2 and min(y0, y1) <= R + 2 and max(x0, x1) >= -R - 2 and y0 != y1])
        def wet(x, y):                                 # is each point in water? (a ray to the right crosses the shores an odd number of times)
            odd = np.zeros(np.shape(x), bool)
            for x0, y0, x1, y1 in edges: odd ^= ((y0 > y) != (y1 > y)) & (x < x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            return odd
        if len(edges):
            sheet = grid(ground, R + 1.0, 1.0, lambda x, y: (np.hypot(x, y) < R - 0.5) & wet(x, y), lift=0.22, born=lambda x, y: T_DONE - 0.1 + 0.3 * np.hypot(x, y) / R)
            if sheet.f: sheet.obj(scene, 'Water', water('Water', R), root, smooth=True)
        M_shore = Mesh(); M_shore.at(T_DONE + 0.15)
        for ring, holes in waters:
            for r in [ring] + holes:
                for kind, keep, into, width in (('in', lambda d: d < R - 2, M_shore, 0.7), ('out', lambda d: R + 4 <= d < 640, M_plan, 0.8)):
                    run = []
                    for q in r + r[:1] + [None]:          # each stretch of shore on one side of the disc's edge is one line
                        if q is not None and keep(math.hypot(*q)): run.append(q); continue
                        if len(run) > 1: ribbon(into, run, width, ground, 0.34, step=6.0 if kind == 'in' else 20.0)
                        run = []
        if M_shore.f: M_shore.obj(scene, 'Shore', clay('Shore', 0.5, R), root)
    M_plan.obj(scene, 'Plan', plan_material('Plan', R, 600.0), root)
    # the ground: the white disc with engraved lines, then the dark map with lines of light, in two sheets
    step = 6.0 if light else 2.5
    grid(ground, R + step, step, lambda x, y: np.hypot(x, y) < R).obj(scene, 'Ground', clay('Ground', 0.13, R, lines=(0.2, 0.4, 0.42), role='floor', span=R), root, smooth=True)
    mid = 2300.0; grid(ground, mid, 24.0 if light else 9.0, lambda x, y: np.hypot(x, y) >= 0, lift=-0.4).obj(scene, 'Map near', map_material('Map near', R, 0.4, 0.75, mid * 1.6), root, smooth=True)
    far = 9500.0; grid(ground, far, 90.0 if light else 45.0, lambda x, y: np.maximum(np.abs(x), np.abs(y)) >= mid - 60, lift=-1.5).obj(scene, 'Map far', map_material('Map far', R, 2.0, 3.2, far), root, smooth=True)
    # the rim of the disc, and the mark over the office
    M_rim = Mesh(); n = 720; ang = np.linspace(0, 2 * math.pi, n, endpoint=False); verts = []
    for r in (R + 0.6, R + 1.8):
        x, y = np.cos(ang) * r, np.sin(ang) * r; z = ground.h(x, y) + 0.5; verts += list(zip(x.tolist(), y.tolist(), z.tolist()))
    M_rim.add(verts, [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)])
    for k in range(72):
        a = k * math.pi / 36; l = 26 if k % 6 == 0 else 11; x0, y0, x1, y1 = math.cos(a) * (R + 9), math.sin(a) * (R + 9), math.cos(a) * (R + 9 + l), math.sin(a) * (R + 9 + l); nx, ny = -math.sin(a) * 0.9, math.cos(a) * 0.9
        M_rim.add([(x0 + nx, y0 + ny, ground.h1(x0, y0) + 0.5), (x0 - nx, y0 - ny, ground.h1(x0, y0) + 0.5), (x1 - nx, y1 - ny, ground.h1(x1, y1) + 0.5), (x1 + nx, y1 + ny, ground.h1(x1, y1) + 0.5)], [(0, 1, 2, 3)])
    M_rim.obj(scene, 'Rim', glow('Rim', PAPER, 0.22), root)
    tc = centroid(target['ring']); mark_z = top + 24.0
    # camera
    C = S[VIEW[0]]; az, el = math.radians(C['azimuth']), math.radians(C['elevation']); aim = Vector((tc[0], tc[1], C['aim_z'])) * U
    eye = aim + Vector((math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el))) * C['distance'] * U
    cam_data = bpy.data.cameras.new('Camera'); cam_data.lens = C['lens']; cam_data.sensor_width = 36; cam_data.shift_x, cam_data.shift_y = C['shift_x'], C['shift_y']; cam_data.clip_start, cam_data.clip_end = 0.05, 400
    cam = bpy.data.objects.new('Camera', cam_data); scene.collection.objects.link(cam); cam.location = eye; cam.rotation_euler = (aim - eye).to_track_quat('-Z', 'Y').to_euler(); scene.camera = cam
    focus = bpy.data.objects.new('Focus', None); scene.collection.objects.link(focus); focus.location = aim
    cam_data.dof.use_dof = True; cam_data.dof.focus_object = focus; cam_data.dof.aperture_fstop = C['fstop']
    # the mark: a plus in a ring, facing the camera, on a thin line up from the roof
    M_mark = Mesh(); q = (aim - eye).to_track_quat('-Z', 'Y'); rx, ry = q @ Vector((1, 0, 0)), q @ Vector((0, 1, 0)); o = Vector((tc[0], tc[1], mark_z))
    def flat(pts): return [tuple(o + rx * x + ry * y) for x, y in pts]
    for w, h in ((4.6, 0.7), (0.7, 4.6)): M_mark.add(flat([(-w, -h), (w, -h), (w, h), (-w, h)]), [(0, 1, 2, 3)])
    seg = 96; ring = [(math.cos(k * 2 * math.pi / seg) * r, math.sin(k * 2 * math.pi / seg) * r) for r in (8.6, 9.5) for k in range(seg)]
    M_mark.add(flat(ring), [(k, (k + 1) % seg, seg + (k + 1) % seg, seg + k) for k in range(seg)])
    M_mark.add(flat([(-0.22, -9.8), (0.22, -9.8), (0.22, -(mark_z - top) + 1.0), (-0.22, -(mark_z - top) + 1.0)]), [(0, 1, 2, 3)])
    M_mark.obj(scene, 'Mark', mark_light('Mark', FIRE, 2.6, T_DONE + 0.3, tuple(o)), root)
    if not light:
        M_out, M_draw = Mesh(), Mesh(); hull = offset(target['ring'], 5.0); g0 = ground.h1(*tc)
        ribbon(M_out, hull + hull[:1], 0.5, ground, 0.4, step=4.0); M_out.obj(scene, 'Outline', glow('Outline', FIRE, 1.0, start=0.05), root)
        toward = Vector((eye.x / U - tc[0], eye.y / U - tc[1])); right = Vector((-toward.y, toward.x)).normalized()
        corner = max(hull, key=lambda p: (p[0] - tc[0]) * right.x + (p[1] - tc[1]) * right.y + 0.3 * ((p[0] - tc[0]) * toward.x + (p[1] - tc[1]) * toward.y) / toward.length)
        beam(M_draw, (corner[0], corner[1], g0), (corner[0], corner[1], top + 6), 0.22)
        for k in range(int((top - g0) / LEVEL) + 2):
            l = 5.5 if k % 5 == 0 else 2.2; z = g0 + k * LEVEL; beam(M_draw, (corner[0], corner[1], z), (corner[0] + right.x * l, corner[1] + right.y * l, z), 0.16)
        M_draw.obj(scene, 'Ladder', glow('Ladder', FIRE, 1.0, grow=(T_DONE, T_DONE + 0.6, top + 10)), root)
    # light: a low sun for long shadows, and an even sky that the camera does not see
    sun_data = bpy.data.lights.new('Sun', 'SUN'); sun_data.energy = S.get('sun', 2.6); sun_data.angle = math.radians(5.0)
    sun = bpy.data.objects.new('Sun', sun_data); scene.collection.objects.link(sun)
    sun.rotation_euler = Vector((-math.sin(sa) * math.cos(se), -math.cos(sa) * math.cos(se), -math.sin(se))).to_track_quat('-Z', 'Y').to_euler()
    world = bpy.data.worlds.new('Sky'); scene.world = world; wnt = world.node_tree; wnt.nodes.clear()
    lp = wnt.nodes.new('ShaderNodeLightPath'); sky = wnt.nodes.new('ShaderNodeBackground'); sky.inputs['Color'].default_value = (1, 1, 1, 1); sky.inputs['Strength'].default_value = S.get('sky', 0.42)
    dark = wnt.nodes.new('ShaderNodeBackground'); dark.inputs['Color'].default_value = (*BG, 1); mix = wnt.nodes.new('ShaderNodeMixShader'); wout = wnt.nodes.new('ShaderNodeOutputWorld')
    wnt.links.new(lp.outputs['Is Camera Ray'], mix.inputs['Fac']); wnt.links.new(sky.outputs[0], mix.inputs[1]); wnt.links.new(dark.outputs[0], mix.inputs[2]); wnt.links.new(mix.outputs[0], wout.inputs['Surface'])
    log(f'built in {time.time() - t0:.1f} s: office {len(M_office.f)} faces, town {len(M_near.f)}, street furniture {len(M_car.f)}, trees {len(M_tree.f)}, plan {len(M_plan.f)}')
    return dict(root=root, camera=cam, focus=focus, office=office, top=top, target=tc, aim=aim, mark=o * U, plot=Vector((tc[0], tc[1], ground.h1(*tc))) * U)

def moment(t, loop=None):
    """The three shared numbers at t seconds: the clock, calm, leave.
    In a travelling loop (lead, build, stay, out) the build-up runs once after a lead of bare map; in the last half
    second of the stay the mark draws in to a point of light, and through `out` the model simply stands, the point gone:
    those frames, and the next site's lead, are what the film slides past each other (join.py).
    In a loop with `back` the model is taken back instead: the clock runs backward, quickly and calm, so what came last
    goes first, the light draws back to the office and the blocks go."""
    if not loop: return t, 0.0, 0.0
    t = max(t - loop.get('lead', 0.0), 0.0); back = loop['build'] + loop['stay']; u = t - back
    if 'out' in loop: return min(t, loop['build']), 0.0, 2.0 if u > -1e-6 else min(max(u / 0.5 + 1.0, 0.0), 1.0)
    if u < 0: return min(t, loop['build']), 0.0, 0.0
    ease = lambda x: x * x * (3 - 2 * x); span = lambda a, b, x: a + (b - a) * ease(min(max(x, 0.0), 1.0))
    if u < 0.55: return span(T_DONE + 1.7, T_DONE, u / 0.55), 1.0, 0.0                     # the marks, trees and streets go
    if u < 0.85: return span(T_DONE, T_SHADE, (u - 0.55) / 0.3), 1.0, 0.0                  # the light goes flat
    if u < 1.5: return span(T_REVEAL[1], T_REVEAL[0], (u - 0.85) / 0.65), 1.0, 0.0         # the circle draws back
    return span(T_REVEAL[0], 0.0, (u - 1.5) / 0.3), 1.0, 0.0                               # the blocks go

LOOP = dict(lead=1.0, build=4.5, stay=3.5, out=1.0)         # 10 seconds, 240 frames: frames 1-24 lead, 25-216 the site itself, 217-240 out
FLY = 420.0                                                  # metres the camera flies on through the out, and comes in from through the lead
LOOP_BACK = dict(lead=0.5, build=4.5, stay=4.0, back=1.8, rest=0.45)         # one site alone, taken back to the bare map: 270 frames

def animate(scene, info, site, seconds=4.5, fps=24, loop=None):
    """The build-up as a shot: the clock runs, and the camera comes in a little and turns a few degrees. With `loop`
    (see LOOP), the whole cycle instead, on a camera path that closes: out and back once."""
    C = SITES[site][VIEW[0]]; cam, aim = info['camera'], info['aim']; tick = clock_value(); calm, leave = CLOCK['calm'], CLOCK['leave']; info['track'] = track = []; lens = C['lens'] / 36.0
    if loop: seconds = sum(loop.values())
    n = round(seconds * fps); scene.render.fps = fps; scene.frame_start, scene.frame_end = 1, n; el = math.radians(C['elevation'])
    for f in range(0, n + 2):                         # one frame beyond each end too: the blur of the first and last frames needs the motion to go on there
        t = (f - 1) / fps; tick.default_value, calm.default_value, leave.default_value = moment(max(t, 0.0), loop)
        for number in (tick, calm, leave): number.keyframe_insert('default_value', frame=f)
        u = t / seconds; e = (0.5 - 0.5 * math.cos(2 * math.pi * u)) if loop else u * u * (3 - 2 * u)
        turn, push = (2.6, 0.06) if loop else (3.5, 0.075)
        az = math.radians(C['azimuth'] + turn * (1 - e) - 0.5); dist = C['distance'] * (1 + push * (1 - e))
        fly = 0.0                                     # along the ground, the way the camera looks: it comes in over the map, and at the end flies on
        if loop and 'out' in loop:
            if t < loop['lead']: fly = -FLY * (1 - t / loop['lead']) ** 2
            elif t > seconds - loop['out']: fly = FLY * ((t - (seconds - loop['out'])) / loop['out']) ** 2
        at = aim + Vector((-math.sin(az), -math.cos(az), 0.0)) * fly * U
        eye = at + Vector((math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el))) * dist * U
        info['focus'].location = at; info['focus'].keyframe_insert('location', frame=f)
        q = (at - eye).to_track_quat('-Z', 'Y'); cam.location = eye; cam.rotation_euler = q.to_euler(); cam.keyframe_insert('location', frame=f); cam.keyframe_insert('rotation_euler', frame=f)
        spots = []                                    # where the mark and the office's plot are in the picture (0-1 from the left, 0-1 from the top; the second in units of the width too)
        for p in (info['mark'], info['plot']):
            v = q.inverted() @ (p - eye); spots.append((round(0.5 + v.x / -v.z * lens - C['shift_x'], 5), round(-(v.y / -v.z * lens - C['shift_y']), 5)))
        if 1 <= f <= n: track.append(dict(frame=f, clock=round(tick.default_value, 4), leave=leave.default_value, mark=spots[0], plot=spots[1]))
    return n

def setup_render(scene, size=(1920, 1080), spp=160, gpu=False, glow_on=True, blur=False):
    scene.render.use_motion_blur = blur; scene.render.motion_blur_shutter = 0.5         # with blur, the flight streaks the map
    scene.render.engine = 'CYCLES'; cy = scene.cycles; cy.device = 'GPU' if gpu else 'CPU'
    cy.samples = spp; cy.use_adaptive_sampling = True; cy.adaptive_threshold = 0.02; cy.use_denoising = True
    cy.max_bounces = 4; cy.diffuse_bounces = 3; cy.glossy_bounces = 0; cy.transmission_bounces = 0; cy.transparent_max_bounces = 24; scene.render.use_persistent_data = True; cy.caustics_reflective = False; cy.caustics_refractive = False
    cy.pixel_filter_type = 'BLACKMAN_HARRIS'; cy.filter_width = 1.5
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = size[0], size[1], 100
    scene.view_settings.view_transform = 'Standard'; scene.view_settings.look = 'None'; scene.view_settings.exposure = 0.0
    scene.render.image_settings.file_format = 'PNG'; scene.render.image_settings.color_mode = 'RGB'; scene.render.image_settings.compression = 15
    if glow_on:
        tree = bpy.data.node_groups.new('Glow', 'CompositorNodeTree'); scene.compositing_node_group = tree
        tree.interface.new_socket('Image', in_out='OUTPUT', socket_type='NodeSocketColor')
        rl = tree.nodes.new('CompositorNodeRLayers'); rl.scene = scene; glare = tree.nodes.new('CompositorNodeGlare'); gout = tree.nodes.new('NodeGroupOutput')
        glare.inputs['Type'].default_value = 'Bloom'; glare.inputs['Threshold'].default_value = 1.15; glare.inputs['Strength'].default_value = 0.5; glare.inputs['Size'].default_value = 0.35
        tree.links.new(rl.outputs['Image'], glare.inputs['Image']); tree.links.new(glare.outputs['Image'], gout.inputs[0])

def render_now(scene, path):
    """Render the scene's current frame to a file. The scene is given as the context: in an open Blender whose window
    shows another scene, render(scene=...) did not follow the frame."""
    scene.render.filepath = path
    with bpy.context.temp_override(scene=scene, view_layer=scene.view_layers[0]): bpy.ops.render.render(write_still=True)

def render_frames(scene, out, frames, redo=False, ext='png'):
    os.makedirs(os.path.join(out, 'frames'), exist_ok=True); done = []
    for f in frames:
        path = os.path.join(out, 'frames', f'f_{f:04d}.{ext}')
        if os.path.exists(path) and not redo: continue
        t0 = time.time()
        with bpy.context.temp_override(scene=scene, view_layer=scene.view_layers[0]): scene.frame_set(f)
        render_now(scene, path); done.append((f, round(time.time() - t0, 1)))
    return done

def render_still(scene, path):
    t0 = time.time(); render_now(scene, path); return round(time.time() - t0, 1)

def main(argv):
    folder, site = argv[0], argv[1]; opt = argv[2:]; val = lambda k, d: opt[opt.index(k) + 1] if k in opt else d
    out = val('--out', '.'); os.makedirs(out, exist_ok=True); size = tuple(int(v) for v in val('--size', '1920x1080').split('x')); VIEW[0] = val('--view', 'cam')
    bpy.ops.wm.read_factory_settings(use_empty=True); scene = bpy.context.scene; scene.name = f'Office {site}'
    if '--fetch' in opt: fetch(folder, SITES[site]['lat'], SITES[site]['lon'])
    info = build(scene, folder, site, light='--light' in opt); setup_render(scene, size=size, spp=int(val('--spp', '160')), gpu='--gpu' in opt, glow_on='--noglow' not in opt, blur='--blur' in opt)
    if '--gpu' in opt:
        prefs = bpy.context.preferences.addons['cycles'].preferences
        for kind in ('OPTIX', 'CUDA', 'HIP', 'METAL', 'ONEAPI'):
            try: prefs.compute_device_type = kind; prefs.get_devices(); break
            except Exception: continue
        for d in prefs.devices: d.use = True
    if '--blend' in opt: bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, f'office-{site}.blend'))
    if '--track' in opt:                               # only where the mark and the plot are in each frame (for join.py), no pictures
        animate(scene, info, site, loop=LOOP); json.dump(dict(site=site, view=VIEW[0], size=size, fps=24, loop=LOOP, track=info['track']), open(os.path.join(out, 'track.json'), 'w')); return
    if '--frames' in opt:
        n = animate(scene, info, site, loop=LOOP if '--loop' in opt else LOOP_BACK if '--loopback' in opt else None); want = val('--frames', '1-1')
        json.dump(dict(site=site, view=VIEW[0], size=size, fps=24, loop=LOOP if '--loop' in opt else None, track=info['track']), open(os.path.join(out, 'track.json'), 'w')); a, b = (int(v) for v in want.split('-')) if ',' not in want else (0, 0)
        print(render_frames(scene, out, [int(v) for v in want.split(',')] if ',' in want else range(a, min(b, n) + 1, int(val('--every', '1'))), redo=True))
    elif '--nostill' not in opt: print('rendered in', render_still(scene, os.path.join(out, f'office-{site}.png')), 's')

if __name__ == '__main__' and (bpy.app.background or '--' in sys.argv):
    main(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:])
