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
# The office itself is made from the inside out, each layer arriving all at once (and glowing fire for a moment):
#   T_MASS its plain masses, T_SLAB the floor plates, T_WALL the real walls in place of the masses, T_FACADE the piers
#   and mullions, T_ROOF the roof plant, frames and canopies. Each block's times are a little later the further it is
#   from the office's middle.
T_MASS, T_SLAB, T_WALL, T_FACADE, T_ROOF = 0.22, 0.5, 0.8, 1.1, 1.4

VIEW = ['cam']         # which of a site's cameras to use: 'cam' (the office close, to one side), 'wide' or 'stage'
MAP_LEVEL = {'cam': (1.0, 1.0, 4.0), 'close': (1.0, 1.0, 4.0), 'far': (1.0, 1.0, 4.0), 'wide': (0.7, 0.22, 4.0), 'stage': (0.75, 0.0, 1.4)}         # the map's light beside the model, far from it, and how far that is (in radii)
SITES = {
    # 70 Foster Drive, Sault Ste. Marie (Roberta Bondar Place, AFFES's provincial office, Suite 400): no height in the data;
    # it has at least six floors. The camera stands to the south-south-west, over the St. Marys River.
    'saultstemarie': dict(lat=46.509524, lon=-84.334183, target='', target_id=178621825, levels=6, lawn=True, label='Sault Ste. Marie', tag='46.5095° N, 84.3342° W · 178 m', conifers=0.35, radius=165.0, sun_azimuth=245.0, sun_elevation=44.0,
                          cam=dict(azimuth=200.0, elevation=27.0, distance=470.0, lens=40.0, shift_x=0.0, shift_y=0.02, aim_z=10.0, fstop=1.4, radius=235.0),
                          far=dict(azimuth=200.0, elevation=27.0, distance=420.0, lens=40.0, shift_x=0.0, shift_y=0.05, aim_z=8.0, fstop=2.0, radius=235.0)),
    # 6150 Skyline Drive, Sudbury Airport (Garson): the Fire Management Headquarters, with three CL-415 water bombers on
    # the apron beside it and the runway behind. The camera stands to the east: the headquarters in front, the aircraft
    # behind it facing the camera, the runway beyond. A wider disc, so the runway is built and not only drawn.
    'sudbury': dict(lat=46.617967, lon=-80.799351, target='', target_id=1422932697, levels=2, label='Sudbury', tag='46.6180° N, 80.7994° W · 349 m', conifers=0.6, radius=165.0, sun_azimuth=150.0, sun_elevation=46.0,
                    planes=dict(apron='II', n=3, gap=33.0, turn=math.pi),
                    taxi=dict(path=[(48, 108), (22, 64), (13, 60), (-50, 97), (-64, 105), (-69, 110), (-70, 125)], s0=6.0, v=7.5, start=1.9),     # a water bomber taxiing out along the taxiway north of the office
                    cam=dict(azimuth=135.0, elevation=27.0, distance=470.0, lens=40.0, shift_x=0.0, shift_y=0.02, aim_z=4.0, aim_dx=-40.0, fstop=1.4, radius=400.0),
                    far=dict(azimuth=100.0, elevation=27.0, distance=320.0, lens=40.0, shift_x=0.0, shift_y=0.035, aim_z=3.0, aim_dx=-12.1, aim_dy=-11.1, fstop=2.0, radius=400.0)),
    # 479 Government Street, Dryden: the provincial building (the District Office is on its first and second floors).
    'dryden': dict(lat=49.786835, lon=-92.825976, target='', target_id=341953899, levels=2, label='Dryden', tag_lead=0.88, tag='49.7868° N, 92.8260° W · 375 m', conifers=0.5, radius=165.0, sun_azimuth=200.0, sun_elevation=44.0,
                   cam=dict(azimuth=150.0, elevation=27.0, distance=360.0, lens=40.0, shift_x=0.0, shift_y=0.02, aim_z=4.0, fstop=1.4, radius=235.0),
                   far=dict(azimuth=150.0, elevation=25.0, distance=340.0, lens=40.0, shift_x=0.0, shift_y=0.04, aim_z=3.0, aim_dx=-4.5, aim_dy=-2.5, fstop=2.0, radius=235.0)),
    # 300 Water Street, Peterborough (Robinson Place): OpenStreetMap has the building without a name, so it is chosen by
    # its number. The camera stands to the east-south-east, on the Otonabee River's side.
    'peterborough': dict(lat=44.30304, lon=-78.31817, target='', target_id=995887447, label='Peterborough', tag='44.3030° N, 78.3182° W · 195 m', conifers=0.15, radius=165.0, sun_azimuth=150.0, sun_elevation=46.0,
                         cam=dict(azimuth=112.0, elevation=27.0, distance=470.0, lens=56.0, shift_x=-0.165, shift_y=0.06, aim_z=12.0, fstop=1.8),
                         wide=dict(azimuth=112.0, elevation=27.0, distance=1600.0, lens=56.0, shift_x=0.0, shift_y=0.018, aim_z=12.0, fstop=0.7),
                         close=dict(azimuth=112.0, elevation=27.0, distance=470.0, lens=56.0, shift_x=0.0, shift_y=0.02, aim_z=14.0, fstop=1.8, radius=215.0),
                         far=dict(azimuth=112.0, elevation=26.0, distance=455.0, lens=40.0, shift_x=0.0, shift_y=0.035, aim_z=9.0, aim_dx=3.0, aim_dy=8.0, fstop=2.0, radius=235.0),
                         stage=dict(azimuth=112.0, elevation=27.0, distance=800.0, lens=56.0, shift_x=0.0, shift_y=-0.030, aim_z=36.0, fstop=1.2)),
    'toronto': dict(lat=43.65441, lon=-79.38880, target='Air Miles Tower', label='Toronto', tag_lead=0.9, tag='43.6544° N, 79.3888° W · 94 m', conifers=0.05, radius=165.0, sun_azimuth=88.0, sun_elevation=58.0,
                    cam=dict(azimuth=40.0, elevation=27.0, distance=470.0, lens=56.0, shift_x=-0.165, shift_y=0.06, aim_z=36.0, fstop=1.8),
                    # the whole model as an island in the middle of a wide frame (2496 x 1080): a 16:9 window on its left
                    # or right part puts the model to one side, clear of a page's words
                    wide=dict(azimuth=40.0, elevation=27.0, distance=1600.0, lens=56.0, shift_x=0.0, shift_y=0.018, aim_z=36.0, fstop=0.7),
                    # the office close and large in the middle of a wide frame (2560 x 1080), the town and the map out to every
                    # edge: a page shows a 16:9 part of it, with the office to one side of its words. A wider piece of town is built.
                    close=dict(azimuth=40.0, elevation=27.0, distance=470.0, lens=56.0, shift_x=0.0, shift_y=0.06, aim_z=36.0, fstop=1.8, radius=215.0),
                    # the same, a step back and wider still (2640 x 960): the office is as large as in `cam`, with more town to
                    # both sides, so that a wide window need not enlarge the clip to fill itself. This is the one the deck uses.
                    far=dict(azimuth=40.0, elevation=27.0, distance=470.0, lens=40.0, shift_x=0.0, shift_y=0.039, aim_z=36.0, fstop=1.4, radius=235.0),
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
    kinds = (('way', '["building"]'), ('relation', '["building"]'), ('way', '["building:part"]'), ('relation', '["building:part"]'), ('way', '["highway"]'), ('node', '["natural"="tree"]'), ('way', '["leisure"]'), ('way', '["natural"="water"]'), ('relation', '["natural"="water"]'), ('way', '["aeroway"]'), ('way', '["amenity"="parking"]'))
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

LOTS = []                                              # surface car parks of the last site read (load_osm)
EXTRAS = []                                            # the office's pieces outside its outline (parts.json), for build()
HOUSES = {'house', 'detached', 'semidetached_house', 'terrace', 'bungalow', 'cabin', 'farm', 'garage', 'shed', 'hut', 'residential'}

def load_osm(path, lat, lon):
    kx, ky = 111320.0 * math.cos(math.radians(lat)), 110540.0
    xy = lambda p: ((p['lon'] - lon) * kx, (p['lat'] - lat) * ky)
    solids, roads, trees, parks, waters, aero, lots = [], [], [], [], [], [], []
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
        elif t.get('aeroway') in ('runway', 'taxiway', 'apron', 'helipad') and el['type'] == 'way': aero.append((t['aeroway'], [xy(p) for p in el.get('geometry', [])], t))
        elif t.get('natural') == 'tree' and el['type'] == 'node': trees.append(xy(el))
        elif t.get('natural') == 'water':             # a pond as one ring; a river or lake as a relation of outer and inner ways
            if el['type'] == 'way': shapes = [([xy(p) for p in el.get('geometry', [])], [])]
            else:
                hole = stitch([[xy(p) for p in m['geometry']] for m in el.get('members', []) if m.get('type') == 'way' and m.get('role') == 'inner' and 'geometry' in m])
                shapes = [(o, hole) for o in stitch([[xy(p) for p in m['geometry']] for m in el.get('members', []) if m.get('type') == 'way' and m.get('role') != 'inner' and 'geometry' in m])]
            for ring, holes in shapes:
                ring = tidy(ring)
                if ring: waters.append((ring, [h for h in (tidy(h, ccw=False) for h in holes) if h]))
        elif t.get('amenity') == 'parking' and el['type'] == 'way' and t.get('parking', 'surface') == 'surface':
            r = tidy([xy(p) for p in el.get('geometry', [])])
            if r: lots.append(r)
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
        if b['top'] is None and b['tags'].get('building') in HOUSES and abs(area(b['ring'])) < 400: b['top'] = (1 + round(chance(b['id']))) * 3.0      # a house: one or two storeys
        elif b['top'] is None: b['top'] = (2 + round(chance(b['id']) * 2)) * LEVEL * 0.9          # no height in the data: a low building
    LOTS[:] = lots
    return [s for s in solids if s['part'] or not s['kids']], whole, roads, trees, parks, waters, aero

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

edge_list = edges                                      # the same, under a name that build()'s own `edges` (the shores') does not hide

def fins(M, ring, z0, z1, every, width, depth, out=0.0):
    """Upright ribs along every face: a curtain wall's mullions when close together, piers when far apart."""
    for p, q, l, ang, e, n in edges(ring):
        if l < every * 1.4: continue
        k = max(1, round(l / every))
        for i in range(k + 1):
            t = i / k; box(M, p[0] + (q[0] - p[0]) * t + n[0] * out, p[1] + (q[1] - p[1]) * t + n[1] * out, z0, z1, width, depth, ang)

def posts_along(M, ring, z0, z1, every, width, depth, out=0.0, turn=28.0):
    """Upright ribs at even steps along the walls, curves included: the ring is cut into runs at its sharp corners, and
    each run gets ribs at its ends and evenly between."""
    E = list(edges(ring)); n = len(E)
    if not n: return
    sharp = [abs((E[i][3] - E[i - 1][3] + math.pi) % (2 * math.pi) - math.pi) > math.radians(turn) for i in range(n)]
    start = next((i for i in range(n) if sharp[i]), 0); runs, cur = [], []
    for k in range(n):
        i = (start + k) % n
        if sharp[i] and cur: runs.append(cur); cur = []
        cur.append(E[i])
    if cur: runs.append(cur)
    for run in runs:
        total = sum(e[2] for e in run); k = max(1, round(total / every))
        for j in range(k + 1):
            d = total * j / k
            for p, q, l, ang, e, nrm in run:
                if d <= l + 1e-6:
                    t = d / l; box(M, p[0] + (q[0] - p[0]) * t + nrm[0] * out, p[1] + (q[1] - p[1]) * t + nrm[1] * out, z0, z1, width, depth, ang); break
                d -= l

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

def slab(M, cx, cy, z, w, d, ang, lo, hi):
    """A box whose top slopes from `lo` at its front edge to `hi` at its back (a solar panel on its frame)."""
    c, s_ = math.cos(ang), math.sin(ang); q = [(-w / 2, -d / 2, lo), (w / 2, -d / 2, lo), (w / 2, d / 2, hi), (-w / 2, d / 2, hi)]
    pts = [(cx + x * c - y * s_, cy + x * s_ + y * c, h) for x, y, h in q]
    M.add([(x, y, z) for x, y, h in pts] + [(x, y, z + h) for x, y, h in pts], [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 6, 7)])

def frame_of(ring):
    """The ring's longest side: its direction, and the ring in coordinates along and across it."""
    p, q = max(zip(ring, ring[1:] + ring[:1]), key=lambda e: math.hypot(e[1][0] - e[0][0], e[1][1] - e[0][1]))
    a = math.atan2(q[1] - p[1], q[0] - p[0]); c, s_ = math.cos(a), math.sin(a)
    return a, (lambda x, y: (x * c + y * s_, -x * s_ + y * c)), (lambda u, v: (u * c - v * s_, u * s_ + v * c))

def roof_detail(M, ring, roof, key):
    """A big flat roof seen close: plant laid out in rows the way a roof is planned. Air handlers with fans on top,
    condensers in banks, skylights, vents, hatches, a field of solar panels, and cable trays between the units."""
    a, to_uv, to_xy = frame_of(ring); inner = offset(ring, -2.6); uv = [to_uv(*p) for p in inner]
    us, vs = [p[0] for p in uv], [p[1] for p in uv]; ok = lambda u, v, hw, hd: all(inside(to_xy(u + du, v + dv), inner) for du in (-hw, hw) for dv in (-hd, hd))
    span_u, span_v = max(us) - min(us), max(vs) - min(vs); solar = (min(us) + span_u * 0.62, min(vs) + span_v * 0.5) if span_u * span_v > 1600 else None
    units = []
    for i, u in enumerate(np.arange(min(us) + 3.5, max(us) - 2.0, 6.5)):
        for j, v in enumerate(np.arange(min(vs) + 3.5, max(vs) - 2.0, 6.0)):
            ju, jv = u + (chance(key, i, j, 'ju') - 0.5) * 2.0, v + (chance(key, i, j, 'jv') - 0.5) * 1.6; x, y = to_xy(ju, jv); k = chance(key, i, j, 'kind')
            if solar and ju > solar[0] and jv > solar[1]:          # one quarter of a large roof: rows of panels
                if ok(ju, jv, 3.0, 2.6):
                    for r in range(3): slab(M, *to_xy(ju, jv - 2.0 + r * 2.0), roof, 5.6, 1.5, a, 0.35, 0.95)
                continue
            if k < 0.26 and ok(ju, jv, 2.2, 1.4):                   # an air handler: a long box, a lid, two fans
                w, d, h = 3.4 + 1.2 * chance(key, i, j, 'w'), 2.0 + 0.6 * chance(key, i, j, 'd'), 1.4 + 0.6 * chance(key, i, j, 'h')
                box(M, x, y, roof, roof + h, w, d, a); box(M, x, y, roof + h, roof + h + 0.1, w + 0.2, d + 0.2, a)
                for f in (-1, 1): cx, cy = to_xy(ju + f * w * 0.24, jv); cyl(M, cx, cy, roof + h + 0.1, roof + h + 0.32, d * 0.34, 12)
                units.append((x, y, roof + 0.55))
            elif k < 0.44 and ok(ju, jv, 2.6, 1.0):                 # a bank of condensers
                for f in range(3): cx, cy = to_xy(ju + (f - 1) * 1.7, jv); box(M, cx, cy, roof, roof + 1.05, 1.4, 1.4, a); cyl(M, cx, cy, roof + 1.05, roof + 1.15, 0.5, 10)
                units.append((x, y, roof + 0.4))
            elif k < 0.58 and ok(ju, jv, 2.2, 1.4):                 # a skylight: a low kerb and a ridged glass roof
                box(M, x, y, roof, roof + 0.45, 4.0, 2.4, a); slab(M, *to_xy(ju, jv - 0.6), roof + 0.45, 4.0, 1.2, a, 0.0, 0.55); slab(M, *to_xy(ju, jv + 0.6), roof + 0.45, 4.0, 1.2, a + math.pi, 0.0, 0.55)
            elif k < 0.7 and ok(ju, jv, 0.8, 0.8):                  # vents
                for f in range(3): cx, cy = to_xy(ju + (f - 1) * 0.6, jv + (chance(key, i, j, f) - 0.5)); cyl(M, cx, cy, roof, roof + 0.7 + 0.5 * chance(key, i, j, f, 'h'), 0.14, 8)
            elif k < 0.78 and ok(ju, jv, 0.7, 0.7):                 # a hatch
                box(M, x, y, roof, roof + 0.55, 1.1, 1.1, a); box(M, x, y, roof + 0.55, roof + 0.62, 1.3, 1.3, a)
    for p, q in zip(units, units[1:]):                 # cable trays from unit to unit, along the roof's grid
        if math.hypot(q[0] - p[0], q[1] - p[1]) < 15: mid = (q[0], p[1], p[2]); beam(M, p, mid, 0.18); beam(M, mid, q, 0.18)

def gable(M, ring, z1, key):
    """A pitched roof over a near-rectangular footprint: the ridge along the long side, eaves out a little past the walls,
    the gable ends closed down to the walls, and a chimney on some. False when the footprint is not near a rectangle."""
    a, to_uv, to_xy = frame_of(ring); uv = [to_uv(*p) for p in ring]; u0, u1 = min(p[0] for p in uv), max(p[0] for p in uv); v0, v1 = min(p[1] for p in uv), max(p[1] for p in uv)
    if abs(area(ring)) < 0.8 * (u1 - u0) * (v1 - v0) or min(u1 - u0, v1 - v0) < 3.0: return False
    turn = (v1 - v0) > (u1 - u0)                       # the ridge runs along the longer side
    P = (lambda u, v: to_xy(v, u)) if turn else to_xy
    if turn: u0, u1, v0, v1 = v0, v1, u0, u1
    o = 0.45; vm = (v0 + v1) / 2; h = 0.36 * (v1 - v0) + 0.4; slope = h / ((v1 - v0) / 2); t = 0.22
    sec = [(v0 - o, z1 - o * slope), (vm, z1 + h), (v1 + o, z1 - o * slope), (v1 + o, z1 - o * slope - t), (vm, z1 + h - t * 1.2), (v0 - o, z1 - o * slope - t)]
    n = len(sec); verts = [(*P(u0 - o, v), z) for v, z in sec] + [(*P(u1 + o, v), z) for v, z in sec]
    M.add(verts, [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)] + [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))])
    for u in (u0, u1): M.add([(*P(u, v0), z1), (*P(u, v1), z1), (*P(u, vm), z1 + h - t)], [(0, 1, 2)])
    if chance(key, 'chimney') < 0.55:
        cu, cv = u0 + (u1 - u0) * (0.2 + 0.6 * chance(key, 'cu')), vm + (v1 - v0) * 0.18; x, y = P(cu, cv); box(M, x, y, z1, z1 + h + 0.9, 0.7, 0.9, a + (math.pi / 2 if turn else 0.0))
    return True

def solid(M, s, ground, detail, when=0.0):
    """One building or building part. detail 0: a plain block. 1: floor bands, a parapet, roof plant. 2: the office itself: deeper bands, fins."""
    ring, holes = s['ring'], s['holes']; c = centroid(ring); g = ground.h1(*c); a = area(ring); per = sum(math.hypot(q[0] - p[0], q[1] - p[1]) for p, q in zip(ring, ring[1:] + ring[:1]))
    z0, z1 = g + s['low'], g + max(s['top'], s['low'] + 2.5); foot = z0 if s['low'] > 0.5 else min(ground.h1(*p) for p in ring) - 1.5
    if a / per < 2.2 or (z1 - z0) < (3.0 if detail == 2 else 5): detail = 0
    floors = max(1, round((z1 - z0) / LEVEL)); L = (z1 - z0) / floors; prof = [(0.0, foot)]; M.at(when)
    office = detail == 2 or s.get('roof') == 'blank'
    stage = (lambda t_, dies=NEVER: M.at(when + t_, when + dies if dies < NEVER else NEVER)) if office else (lambda t_, dies=NEVER: M.at(when))
    if office:                                         # first the plain mass, then the floor plates round it; both go when the walls come
        stage(T_MASS, T_WALL); loft(M, ring, [(0.0, foot), (0.0, z1)]); cap(M, ring, holes, z1)
        stage(T_SLAB, T_WALL)
        for k in range(1, floors + 1):
            zk = z0 + k * L; sl = offset(ring, 0.3); loft(M, sl, [(0.0, zk - 0.16), (0.0, zk + 0.16)]); cap(M, sl, [], zk + 0.16); cap(M, sl, [], zk - 0.16, up=False)
        stage(T_WALL)
    if s.get('roof') == 'blank':                       # a blank wall (a brick stair and service core): no windows, a deep band at the top
        loft(M, ring, [(0.0, foot), (0.0, z1 - 1.8), (0.14, z1 - 1.8), (0.14, z1), (-0.35, z1), (-0.35, z1 - 0.3)]); cap(M, offset(ring, -0.35), [], z1 - 0.3)
        M.at(); return z1
    st = s.get('style') if detail == 2 else None
    if st in ('frame', 'arcade'):                      # the office's own blocks, as seen from the street
        if st == 'frame':                              # a frame of piers and deep spandrels around big windows, over an open ground floor
            prof = [(-2.2, foot), (-2.2, z0 + L - 0.1), (0.0, z0 + L - 0.1)]
            cuts = [(z0 + L + 0.7, z0 + 2 * L - 0.5, 0.7), (z0 + 2 * L + 0.5, z0 + 4 * L - 0.4, 0.7), (z0 + 4 * L + 0.9, z1 - 1.0, 0.5)] if floors >= 5 else [(z0 + k * L + 0.6, z0 + (k + 1) * L - 0.5, 0.7) for k in range(1, floors)]
        else:                                          # a colonnade under one band of windows
            prof = [(-2.0, foot), (-2.0, z0 + 4.3), (0.0, z0 + 4.3)]; cuts = [(z0 + 6.2, z0 + 7.7, 0.45)]
        for lo, hi, d in cuts: prof += [(0.0, lo), (-d, lo), (-d, hi), (0.0, hi)]
        prof += [(0.0, z1 + 0.6), (-0.4, z1 + 0.6), (-0.4, z1 + 0.12)]; loft(M, ring, prof); roof = z1 + 0.12; cap(M, offset(ring, -0.4), [], roof)
        stage(T_FACADE)
        if st == 'frame':
            top4 = z0 + 4 * L - 0.4 if floors >= 5 else z1
            posts_along(M, ring, foot, top4, 9.4, 1.6, 2.2, -1.1); posts_along(M, ring, z0 + L, top4, 1.9, 0.12, 0.3, -0.55)
        else:
            posts_along(M, ring, foot, z0 + 4.3, 6.2, 1.1, 2.0, -1.0); posts_along(M, ring, z0 + 6.2, z0 + 7.7, 2.4, 0.12, 0.25, -0.3)
        stage(T_ROOF)
        if a > 600 and (z1 - z0) < 40 and not holes: roof_detail(M, ring, roof, s['id'])
        M.at(); return z1
    if detail:
        r = 0.34 if detail == 1 else 0.5; sp = 0.3 if detail == 1 else 0.27
        for k in range(floors - (1 if st == 'curtain' and floors > 2 else 0)):
            b = z0 + k * L; band = 0.1 if (k == 0 and s['low'] < 0.5) else sp
            prof += [(0.0, b + band * L), (-r, b + band * L), (-r, b + L - 0.04 * L), (0.0, b + L - 0.04 * L)]
        if s.get('roof') == 'hip' and not holes:       # a low metal roof: eaves out past the wall, hips rising to a short ridge
            reach = 0.85 * a / per; steps = [reach * k / 3 for k in (1, 2, 3)]
            prof += [(0.0, z1), (0.55, z1 + 0.05), (0.55, z1 + 0.28)] + [(-d, z1 + 0.28 + 0.27 * (d + 0.55)) for d in steps]
            loft(M, ring, prof); roof = z1 + 0.28 + 0.27 * (reach + 0.55); cap(M, offset(ring, -reach), [], roof)
        elif st == 'curtain':                          # a glass block under a deep solid band: its top storey and the parapet, one face
            zb = z0 + (floors - 1) * L + 0.05 if floors > 2 else z1 - 0.1
            prof += [(0.0, zb), (0.15, zb), (0.15, z1 + 1.4), (-0.4, z1 + 1.4), (-0.4, z1 + 0.12)]; loft(M, ring, prof); roof = z1 + 0.12; cap(M, offset(ring, -0.4), [], roof)
        else:
            pz = 0.9 if detail == 1 else 1.25; prof += [(0.0, z1 + pz), (-0.4, z1 + pz), (-0.4, z1 + 0.12)]
            loft(M, ring, prof); roof = z1 + 0.12
            if holes: cap(M, ring, holes, roof)            # a courtyard: the roof goes around it
            else: cap(M, offset(ring, -0.4), [], roof)
    else:
        kind0 = (s['tags'].get('building') if not s['part'] else '') or ''; pitched = s['tags'].get('roof:shape') in ('gabled', 'hipped', 'pitched') or (kind0 in HOUSES and a < 400)
        if pitched and not holes and s['low'] < 0.5 and gable(M, ring, z1, s['id']): loft(M, ring, prof + [(0.0, z1)]); roof = z1
        elif a > 40 and a / per > 1.2:                 # a flat roof behind a low parapet
            loft(M, ring, prof + [(0.0, z1 + 0.45), (-0.3, z1 + 0.45), (-0.3, z1)]); roof = z1; cap(M, offset(ring, -0.3) if not holes else ring, holes, z1)
        else: loft(M, ring, prof + [(0.0, z1)]); roof = z1; cap(M, ring, holes, z1)
    for h in holes: loft(M, h, [(0.0, foot), (0.0, z1)])
    if s['low'] > 0.5: cap(M, ring, holes, z0, up=False)
    key = s['id']; kind = (s['tags'].get('building') if not s['part'] else (s.get('parent') or s)['tags'].get('building')) or ''; tall = (z1 - z0) > 85
    if detail == 2:                                    # the office: mullions up every face, piers at the street, a frame around the roof
        stage(T_FACADE)
        fins(M, ring, foot, (z0 + (floors - 1) * L if st == 'curtain' and floors > 2 else z1 + 0.6), 1.55, 0.18, 0.5, -0.05)
        if s['low'] < 0.5 and not st:
            fins(M, ring, foot, z0 + L * 1.05, 4.6, 0.7, 0.9, 0.12)
            for p, q, l, ang, e, n in edges(ring):
                if l > 9 and not any(inside(((p[0] + q[0]) / 2 + n[0] * 1.5, (p[1] + q[1]) / 2 + n[1] * 1.5), r) for r in s.get('others', ())): box(M, (p[0] + q[0]) / 2 + n[0] * 1.3, (p[1] + q[1]) / 2 + n[1] * 1.3, z0 + L * 1.05, z0 + L * 1.05 + 0.22, l * 0.82, 2.6, ang)        # a canopy over the pavement
        stage(T_ROOF); posts = offset(ring, -0.9) if s.get('roof') != 'hip' and not st and not s.get('others') else []         # a frame over the roof only where the office is one block
        for p, q, l, ang, e, n in edges(posts):
            k = max(1, round(l / 3.1))
            for i in range(k): box(M, p[0] + (q[0] - p[0]) * i / k, p[1] + (q[1] - p[1]) * i / k, roof, roof + 3.4, 0.16, 0.16, ang)
            box(M, (p[0] + q[0]) / 2, (p[1] + q[1]) / 2, roof + 3.2, roof + 3.4, l, 0.22, ang); box(M, (p[0] + q[0]) / 2, (p[1] + q[1]) / 2, roof + 1.7, roof + 1.82, l, 0.12, ang)
    elif detail:
        style = 'balcony' if kind in ('apartments', 'residential', 'hotel', 'dormitory') and floors > 3 else ('fins', 'fins', 'piers', 'bands')[int(chance(key, 'style') * 4) % 4]
        if style == 'balcony': balconies(M, ring, z0, L, floors, key)
        elif style == 'fins': fins(M, ring, z0 + (L if s['low'] < 0.5 else 0), z1 + 0.5, 2.9 + 1.2 * chance(key, 'fe'), 0.16, 0.42, -0.06)
        elif style == 'piers': fins(M, ring, foot, z1 + 0.9, 6.0 + 3 * chance(key, 'pe'), 0.75, 0.62, 0.0)
        if style != 'fins':                            # the windows: mullions across the recessed bands, flush with the wall
            fins(M, ring, z0, z1, 1.6 + 0.9 * chance(key, 'mullion'), 0.12, 0.34, -0.17)
        if tall:                                       # a crown: the frame of the wall carried up past the roof
            fins(M, ring, z1, z1 + 5.5, 3.0, 0.2, 0.5, -0.1); loft(M, ring, [(0.0, z1 + 4.9), (0.0, z1 + 5.5), (-0.4, z1 + 5.5), (-0.4, z1 + 4.9), (0.0, z1 + 4.9)])
    if s.get('roof') == 'hip': M.at(); return roof
    if detail and a > 120 and (z1 - z0) > 7: roof_plant(M, ring, c, roof, key, tall, detail == 2 or (z1 - z0) > 20)
    if detail == 2 and a > 600 and (z1 - z0) < 40 and not holes: roof_detail(M, ring, roof, key)          # a low office: its roof is most of what is seen
    elif detail == 1 and a > 900 and (z1 - z0) < 30 and not holes: roof_detail(M, ring, roof, ('town', key))   # so is a big low block's
    M.at(); return z1

GARAGE = dict(levels=4, storey=3.1)                     # a parking structure: decks (the open roof one included) when the data gives none, and their spacing

def is_garage(s):
    t = (s.get('parent') or s)['tags'] if s['part'] else s['tags']
    return t.get('building') == 'parking' or t.get('parking') in ('multi-storey', 'multistorey')

def garage(M, s, ground, when, parked):
    """A parking structure: open decks behind low parapets, columns in the openings, cars parked along the outer bays
    of every deck, the roof deck striped and filled with rows of cars, stair towers at the ends and lamp posts on top.
    The cars and the bay lines go into `parked` (x, y, z, heading, kind, key) and ('line', x, y, z, length, angle)."""
    ring, holes = s['ring'], s['holes']; a = area(ring); per = sum(math.hypot(q[0] - p[0], q[1] - p[1]) for p, q in zip(ring, ring[1:] + ring[:1]))
    z0 = ground.h1(*centroid(ring)) + s['low']; foot = z0 if s['low'] > 0.5 else min(ground.h1(*p) for p in ring) - 1.5
    lv = int(s['levels'] or GARAGE['levels']); H = GARAGE['storey']; covered = max(1, lv - 1); zr = z0 + covered * H
    deep = min(6.2, 0.2 * 2 * a / per); key = s['id']; M.at(when)
    prof = [(0.0, foot)]
    for k in range(covered):                           # each deck: a 1.05 m parapet with its slab edge below, the open bay behind it in shadow
        b = z0 + k * H
        prof += [(0.0, b + 1.05), (-0.25, b + 1.05), (-0.25, b + 0.02), (-deep, b + 0.02), (-deep, b + H - 0.5), (0.0, b + H - 0.5)]
    prof += [(0.0, zr + 1.1), (-0.25, zr + 1.1), (-0.25, zr + 0.08)]
    loft(M, ring, prof); cap(M, offset(ring, -0.25), holes, zr + 0.08)
    for h in holes: loft(M, h, [(0.0, foot), (0.0, zr + 1.1)])
    for p, q, l, ang, e, n in edges(ring):             # columns in the openings, and the cars in the outer bays
        if l < 6: continue
        cols = max(1, round(l / 8.1))
        for i in range(1, cols):
            x, y = p[0] + e[0] * l * i / cols - n[0] * 0.45, p[1] + e[1] * l * i / cols - n[1] * 0.45
            box(M, x, y, z0, zr, 0.5, 0.6, ang)
        for k in range(covered):
            for j, u in enumerate(np.arange(2.0, l - 2.0, 2.7)):
                if chance(key, k, round(p[0]), j, 'park') > 0.72: continue
                x, y = p[0] + e[0] * (u + 1.35) - n[0] * (deep * 0.5 + 0.3), p[1] + e[1] * (u + 1.35) - n[1] * (deep * 0.5 + 0.3)
                if deep > 4.6: parked.append((x, y, z0 + k * H + 0.02, ang + math.pi / 2 + (math.pi if chance(key, k, j, 'nose') < 0.5 else 0.0), kind_of_vehicle(key, k, j, round(p[0]), 'g'), (key, k, j)))
    an, to_uv, to_xy = frame_of(ring); inner = offset(ring, -1.2); uv = [to_uv(*p) for p in inner]; us, vs = [p[0] for p in uv], [p[1] for p in uv]
    good = lambda u, v: inside(to_xy(u, v), inner)
    for row, v0 in enumerate(np.arange(min(vs) + 0.4, max(vs) - 5.0, 8.3)):          # the roof deck: rows of bays facing across aisles
        flip = row % 2
        for i, u in enumerate(np.arange(min(us) + 0.4, max(us) - 2.6, 2.7)):
            if not all(good(u + du, v0 + dv) for du in (0, 2.7) for dv in (0, 5.2)): continue
            x0, y0 = to_xy(u, v0 + 2.6); parked.append(('line', x0, y0, zr + 0.1, 5.0, an))
            if chance(key, row, i, 'roof') < 0.55:
                cx, cy = to_xy(u + 1.35, v0 + 2.6 + (0.2 if flip else -0.2))
                parked.append((cx, cy, zr + 0.06, an + (math.pi / 2 if flip else -math.pi / 2), kind_of_vehicle(key, row, i, 'rk'), (key, row, i, 'r')))
        if row % 2 and chance(key, row, 'lamp') < 0.9:                                   # lamp posts down the aisles
            for u in np.arange(min(us) + 12.0, max(us) - 8.0, 24.0):
                x, y = to_xy(u, v0 - 1.55)
                if good(u, v0 - 1.55): cyl(M, x, y, zr + 0.08, zr + 7.0, 0.1, 6); box(M, x, y, zr + 6.9, zr + 7.15, 0.9, 0.35, an)
    for end in (0, 1):                                 # stair and lift towers at the two ends, a storey above the roof deck
        u = (min(us) + 3.0) if end == 0 else (max(us) - 3.0); v = (min(vs) + 3.2) if end == 0 else (max(vs) - 3.2); x, y = to_xy(u, v)
        if inside((x, y), ring):
            box(M, x, y, foot, zr + 3.6, 5.2, 6.0, an); box(M, x, y, zr + 3.6, zr + 3.9, 5.6, 6.4, an)
    M.at(); return zr + 1.1

ROAD_WIDTH = dict(trunk=13.5, trunk_link=7, primary=13.5, primary_link=7, secondary=12, secondary_link=7, tertiary=10, tertiary_link=6, residential=8, unclassified=8, living_street=6, pedestrian=6, service=3.6)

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

def in_shapes(shapes, R):
    """A test for many points at once: is each inside one of the shapes (rings with holes)? A ray to the right crosses
    their edges an odd number of times. Only edges that such a ray from inside the disc can meet are kept."""
    edges = np.array([(x0, y0, x1, y1) for ring, holes in shapes for r in [ring] + holes for (x0, y0), (x1, y1) in zip(r, r[1:] + r[:1]) if max(y0, y1) >= -R - 2 and min(y0, y1) <= R + 2 and max(x0, x1) >= -R - 2 and y0 != y1])
    if not len(edges): return None
    def test(x, y):
        odd = np.zeros(np.shape(x), bool)
        for x0, y0, x1, y1 in edges: odd ^= ((y0 > y) != (y1 > y)) & (x < x0 + (y - y0) * (x1 - x0) / (y1 - y0))
        return odd
    return test

def dense(line, step):
    """The line with a point at least every `step` metres (a runway is often two points a kilometre apart)."""
    out = [line[0]]
    for p, q in zip(line, line[1:]):
        n = max(1, int(math.hypot(q[0] - p[0], q[1] - p[1]) / step)); out += [(p[0] + (q[0] - p[0]) * k / n, p[1] + (q[1] - p[1]) * k / n) for k in range(1, n + 1)]
    return out

def runs(line, keep):
    """The stretches of a line whose points all pass `keep`, each as a list of points."""
    out, cur = [], []
    for p in line:
        if keep(p): cur.append(p)
        else:
            if len(cur) > 1: out.append(cur)
            cur = []
    if len(cur) > 1: out.append(cur)
    return out

def aircraft(x, y, z, heading):
    """A Canadair CL-415 water bomber as a clay model, nose along `heading` (radians, from the x axis), standing on the
    ground at z: the flying-boat hull with its step, the high wing on top of the hull, two engines with four-bladed
    propellers, floats under the wing tips, a T-tail and the landing gear. 19.8 m long, 28.6 m across, 9 m high."""
    P = Mesh()
    # the hull: cross sections from the nose (x = 0) to the tail; each (x, half-width, keel, top)
    st = [(0.0, 0.12, 2.35, 2.9), (0.7, 0.85, 1.6, 3.55), (1.8, 1.22, 1.2, 3.95), (3.3, 1.34, 1.02, 4.25), (9.0, 1.34, 1.0, 4.3), (10.4, 1.3, 1.05, 4.3),
          (10.9, 1.24, 1.6, 4.26), (13.8, 1.0, 2.15, 4.18), (16.8, 0.66, 2.9, 4.12), (19.8, 0.28, 3.65, 4.1)]
    ring = lambda X, w, zb, zt: [(X, 0.0, zb), (X, w * 0.82, zb + 0.32), (X, w, zb + 0.9), (X, w, zt - 0.75), (X, w * 0.62, zt - 0.12), (X, 0.0, zt), (X, -w * 0.62, zt - 0.12), (X, -w, zt - 0.75), (X, -w, zb + 0.9), (X, -w * 0.82, zb + 0.32)]
    k = 10; verts = [v for X, w, zb, zt in st for v in ring(X, w, zb, zt)]
    faces = [(i * k + j, i * k + (j + 1) % k, (i + 1) * k + (j + 1) % k, (i + 1) * k + j) for i in range(len(st) - 1) for j in range(k)]
    P.add(verts, faces + [tuple(range(k - 1, -1, -1)), tuple((len(st) - 1) * k + j for j in range(k))])
    P.add([(1.75, 1.2, 3.35), (1.75, -1.2, 3.35), (3.0, -1.34, 3.85), (3.0, 1.34, 3.85), (1.75, 1.0, 3.75), (1.75, -1.0, 3.75)], [(0, 1, 2, 3), (4, 5, 1, 0)])       # the cockpit glazing, a darker band once lit
    def prism(outline, y0, y1):                        # a plate in the x-z plane, from y0 to y1
        n = len(outline); P.add([(a, y0, b) for a, b in outline] + [(a, y1, b) for a, b in outline], [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)])
    def plate(outline, z0, z1):                        # a plate in the x-y plane, from z0 to z1
        n = len(outline); P.add([(a, b, z0) for a, b in outline] + [(a, b, z1) for a, b in outline], [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)])
    # the wing, on a fairing over the hull, straight and a little tapered
    plate([(6.6, -14.3), (9.4, -14.3), (10.3, 0.0), (9.4, 14.3), (6.6, 14.3), (6.4, 0.0)], 4.62, 5.12)
    plate([(6.2, -1.0), (10.6, -1.0), (10.6, 1.0), (6.2, 1.0)], 4.2, 4.7)
    # the engines: nacelles through the wing, a spinner and four blades in front of each
    for side in (-1, 1):
        yc = side * 4.65
        for a, b, zz in ((4.4, 10.8, 4.95),): plate([(a, yc - 0.62), (b, yc - 0.55), (b, yc + 0.55), (a, yc + 0.62)], zz - 0.7, zz + 0.62)
        P.add([(3.75, yc, 4.95), (4.4, yc - 0.5, 4.5), (4.4, yc + 0.5, 4.5), (4.4, yc + 0.5, 5.45), (4.4, yc - 0.5, 5.45)], [(0, 1, 2), (0, 2, 3), (0, 3, 4), (0, 4, 1)])
        for b in range(4):
            a = math.radians(20 + 90 * b); ca, sa = math.cos(a), math.sin(a)
            tip = (yc + ca * 1.98, 4.95 + sa * 1.98); w0 = 0.16
            P.add([(4.05, yc - sa * w0, 4.95 + ca * w0), (4.15, yc + sa * w0, 4.95 - ca * w0), (4.12, tip[0] + sa * w0 * 0.6, tip[1] - ca * w0 * 0.6), (4.02, tip[0] - sa * w0 * 0.6, tip[1] + ca * w0 * 0.6)], [(0, 1, 2, 3), (3, 2, 1, 0)])
    # floats under the wing tips, on struts
    for side in (-1, 1):
        yc = side * 12.4; plate([(6.6, yc - 0.32), (9.6, yc - 0.32), (10.1, yc), (9.6, yc + 0.32), (6.6, yc + 0.32), (6.1, yc)], 2.35, 3.0)
        for X in (7.4, 8.9): P.add(*_bar((X, yc, 3.0), (X + 0.1, yc, 4.62), 0.09))
    # the tail: a fin from the back of the hull, and the tailplane across its top
    prism([(15.2, 4.05), (19.8, 4.05), (19.95, 8.75), (18.15, 8.98), (17.2, 8.98)], -0.2, 0.2)
    plate([(17.75, -5.3), (19.5, -5.3), (19.95, 0.0), (19.5, 5.3), (17.75, 5.3), (17.55, 0.0)], 8.6, 8.85)
    # the landing gear: two main legs with paired wheels, one nose leg
    for side in (-1, 1):
        P.add(*_bar((9.6, side * 1.3, 2.0), (9.6, side * 1.75, 0.55), 0.12))
        for dy in (-0.2, 0.2): P.add(*_wheel(9.6, side * 1.75 + dy, 0.48, 0.17))
    P.add(*_bar((2.6, 0.0, 1.3), (2.6, 0.0, 0.42), 0.1)); P.add(*_wheel(2.6, 0.0, 0.38, 0.14))
    c, s_ = math.cos(heading + math.pi), math.sin(heading + math.pi); cx, cy = 9.9, 0.0          # the model's nose is at its x = 0: turned half round, so it points along `heading`; about the middle of the hull
    return [(x + (X - cx) * c - (Y - cy) * s_, y + (X - cx) * s_ + (Y - cy) * c, z + Z) for X, Y, Z in P.v], P.f

def _bar(a, b, t):
    a, b = Vector(a), Vector(b); d = (b - a).normalized(); side = d.cross(Vector((0, 0, 1)) if abs(d.z) < 0.9 else Vector((1, 0, 0))).normalized() * t; up = d.cross(side).normalized() * t
    q = [side + up, -side + up, -side - up, side - up]; verts = [tuple(a + v) for v in q] + [tuple(b + v) for v in q]
    return verts, [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (3, 2, 1, 0), (4, 5, 6, 7)]

def _wheel(x, y, r, w, n=12):
    ring = [(x + math.cos(k * 2 * math.pi / n) * r, r + math.sin(k * 2 * math.pi / n) * r) for k in range(n)]
    verts = [(a, y - w, b) for a, b in ring] + [(a, y + w, b) for a, b in ring]
    return verts, [(k, (k + 1) % n, n + (k + 1) % n, n + k) for k in range(n)] + [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))]

def vehicle(M, cx, cy, z, heading, kind, key=0):
    """A road vehicle as a clay model, nose along `heading`, wheels on the ground at z: a sedan, an SUV, a pickup, a
    van, a box truck or a bus. Bodies taper, cabins slope to the windscreen, the wheels stand out below."""
    c, s_ = math.cos(heading), math.sin(heading); V = Mesh()
    def prism(side, y0, y1):                           # a side profile (x along the car, z up) pushed across from y0 to y1
        n = len(side); V.add([(x, y0, zz) for x, zz in side] + [(x, y1, zz) for x, zz in side], [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)])
    def wheels(xs, half, r, w):
        for x in xs:
            for y in (-half, half): V.add(*_wheel(x, y, r, w, 10))
    if kind == 'sedan':
        L, W = 4.6, 1.8; prism([(-2.3, 0.32), (2.3, 0.32), (2.3, 0.68), (2.05, 0.82), (1.1, 0.86), (-2.15, 0.9), (-2.3, 0.78)], -W / 2, W / 2)
        prism([(-1.55, 0.88), (1.05, 0.86), (0.35, 1.38), (-1.05, 1.4)], -0.74, 0.74); wheels((-1.4, 1.4), 0.78, 0.32, 0.12)
    elif kind == 'suv':
        L, W = 4.8, 1.92; prism([(-2.4, 0.4), (2.4, 0.4), (2.4, 0.86), (2.1, 1.02), (1.2, 1.06), (-2.4, 1.08)], -W / 2, W / 2)
        prism([(-2.32, 1.06), (1.2, 1.04), (0.5, 1.72), (-2.25, 1.76)], -0.86, 0.86); wheels((-1.5, 1.45), 0.84, 0.37, 0.14)
    elif kind == 'pickup':
        L, W = 5.6, 2.0; prism([(-2.8, 0.45), (2.8, 0.45), (2.8, 0.95), (2.5, 1.1), (1.5, 1.12), (-2.8, 1.12)], -W / 2, W / 2)
        prism([(-0.45, 1.1), (1.5, 1.1), (0.95, 1.86), (-0.4, 1.9)], -0.9, 0.9)
        for y in (-0.92, 0.92): box(V, -1.65, y, 1.1, 1.52, 2.3, 0.12, 0.0)
        box(V, -2.76, 0.0, 1.1, 1.52, 0.1, 1.95, 0.0); wheels((-1.75, 1.7), 0.9, 0.4, 0.15)
    elif kind == 'van':
        L, W = 5.2, 2.0; prism([(-2.6, 0.38), (2.6, 0.38), (2.6, 1.05), (1.7, 1.3), (0.9, 2.25), (-2.6, 2.3)], -W / 2, W / 2); wheels((-1.7, 1.65), 0.9, 0.36, 0.14)
    elif kind == 'truck':
        L, W = 7.6, 2.45; prism([(1.9, 0.55), (3.8, 0.55), (3.8, 1.6), (3.45, 2.65), (1.9, 2.75)], -1.15, 1.15)
        box(V, -0.9, 0.0, 0.95, 3.55, 5.7, W, 0.0); box(V, 0.0, 0.0, 0.5, 0.95, 7.4, 0.9, 0.0); wheels((-2.6, -1.6, 2.7), 1.05, 0.48, 0.2)
    else:                                              # a city bus: a window band set in, a unit on the roof
        L, W = 12.0, 2.55; prism([(-6.0, 0.35), (6.0, 0.35), (6.0, 2.95), (5.8, 3.1), (-6.0, 3.1)], -W / 2, W / 2)
        for y in (-W / 2 - 0.03, W / 2 + 0.03): box(V, 0.3, y, 1.5, 2.55, 10.6, 0.06, 0.0)
        box(V, -1.5, 0.0, 3.1, 3.45, 3.2, 1.8, 0.0); wheels((-3.6, 3.9), 1.12, 0.5, 0.2)
    M.add([(cx + x * c - y * s_, cy + x * s_ + y * c, z + zz) for x, y, zz in V.v], V.f)
    return L

def kind_of_vehicle(*key, big=False):
    k = chance(*key)
    if big and k > 0.93: return 'bus'
    if big and k > 0.87: return 'truck'
    return 'sedan' if k < 0.42 else 'suv' if k < 0.68 else 'pickup' if k < 0.82 else 'van' if k < 0.92 else 'truck' if big else 'sedan'

def street(M_car, M_mark, line, w, ground, key, lanes, dashes=True, M_dark=None, cars=True):
    """What stands on a street: lamp posts down both sides, cars in the lanes, dashes down the middle."""
    for i, (x, y, ang) in enumerate(along(line, 27.0, 9.0)):
        side = 1 if i % 2 else -1; px, py = x - math.sin(ang) * side * (w / 2 + 1.4), y + math.cos(ang) * side * (w / 2 + 1.4); z = ground.h1(px, py)
        M_car.at(T_SHADE + 0.45 + 0.7 * chance(key, i, 'lamp')); box(M_car, px, py, z, z + 8.6, 0.16, 0.16, ang); beam(M_car, (px, py, z + 8.5), (px + math.sin(ang) * side * 2.3, py - math.cos(ang) * side * 2.3, z + 8.9), 0.1)
        box(M_car, px + math.sin(ang) * side * 2.3, py - math.cos(ang) * side * 2.3, z + 8.75, z + 8.95, 0.7, 0.3, ang + 1.5708)
    for lane in range(lanes if cars else 0):
        off = (lane - (lanes - 1) / 2) * 3.3; d0 = 30 * chance(key, lane, 'd0')
        for i, (x, y, ang) in enumerate(along(line, 6.3, d0)):
            c = chance(key, lane, i, 'car')
            if c > 0.3: continue
            cx, cy = x - math.sin(ang) * off, y + math.cos(ang) * off; z = ground.h1(cx, cy) + 0.1
            into = M_dark if (M_dark is not None and chance(key, lane, i, 'shade') < 0.45) else M_car; into.at(T_SHADE + 0.5 + 0.8 * chance(key, lane, i, 'when'))
            vehicle(into, cx, cy, z, ang + (math.pi if off > 0 else 0.0), kind_of_vehicle(key, lane, i, 'kind', big=w >= 10), (key, lane, i))
    if not dashes: return                              # the paint comes from streets.json instead
    M_mark.at(T_SHADE + 0.35 + 0.4 * chance(key, 'dash'))
    for i, (x, y, ang) in enumerate(along(line, 9.0, 2.0)): box(M_mark, x, y, ground.h1(x, y) + 0.13, ground.h1(x, y) + 0.16, 3.2, 0.22, ang)

def traffic(scene, root, lanes, R):
    """Cars that drive down the streets' lanes (worked out ahead, in streets.json): one object each, sharing a few meshes,
    set along its lane on every frame by drive(). They start some way before their lane does, so cars keep coming in."""
    mats, meshes, cars = (clay('Cars', 0.34, R), clay('Cars dark', 0.12, R)), {}, []
    def mesh_of(kind, shade):
        if (kind, shade) not in meshes:
            V = Mesh(); vehicle(V, 0.0, 0.0, 0.0, 0.0, kind); me = bpy.data.meshes.new(f'Car {kind} {shade}'); me.from_pydata(V.v, [], V.f); me.update()
            for key, v in (('born', 0.0), ('dies', NEVER)): me.attributes.new(key, 'FLOAT', 'FACE').data.foreach_set('value', [v] * len(me.polygons))
            me.materials.append(mats[shade]); meshes[(kind, shade)] = me
        return meshes[(kind, shade)]
    paths = []
    for li, lane in enumerate(lanes):
        pts = np.array(lane['pts'], float); s_ = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(pts, axis=0).T))]); paths.append((pts, s_))
        d, k = -110.0 + 25.0 * chance('lane', li), 0
        while d < s_[-1]:
            kind = kind_of_vehicle('car', li, k, big=lane.get('big', False)); ob = bpy.data.objects.new(f'Car {li}.{k}', mesh_of(kind, int(chance('shade', li, k) < 0.45)))
            scene.collection.objects.link(ob); ob.parent = root; ob.scale = (0.0, 0.0, 0.0)
            cars.append(dict(ob=ob, lane=li, s0=d, v=lane['v'], born=T_SHADE + 0.5 + 0.8 * chance('born', li, k)))
            d += (12.0 if kind in ('bus', 'truck') else 7.0) + 6.0 + 24.0 * chance('gap', li, k); k += 1
    return dict(cars=cars, paths=paths)

def keys(ob, frames, values):
    """Key an object's location, turn and size on every frame at once (values: name -> (frames,) or (frames, 3) array)."""
    ob.keyframe_insert('location', frame=int(frames[0])); ob.keyframe_insert('rotation_euler', index=2, frame=int(frames[0])); ob.keyframe_insert('scale', frame=int(frames[0]))
    ad = ob.animation_data
    try:
        from bpy_extras import anim_utils; fcs = anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot).fcurves
    except Exception: fcs = ad.action.fcurves
    for fc in fcs:
        v = values[fc.data_path]; v = v[:, fc.array_index] if v.ndim == 2 else v; pts = fc.keyframe_points; pts.add(len(frames) - len(pts))
        pts.foreach_set('co', np.column_stack([frames, v]).astype(np.float32).ravel()); pts.foreach_set('interpolation', [1] * len(frames)); fc.update()

def drive(info, n, fps, loop):
    """Each car on each frame: where it has got to along its lane, turned the way the lane runs, on the ground. It grows in
    where its lane starts and shrinks out where it ends (at the rim of the disc, mostly), and first appears with the streets."""
    T = info.get('traffic'); ground = info['ground']; P = info.get('taxi')
    frames = np.arange(0, n + 2, dtype=float); t = (frames - 1) / fps; clocks = np.array([moment(max(x, 0.0), loop)[0] for x in t])
    if P:                                              # the taxiing aircraft: it waits, pulls away (1.2 s to taxi speed), and swings round the bend
        tau = np.maximum(t - P['start'], 0.0); at = P['s0'] + P['v'] * np.where(tau < 1.2, tau * tau / 2.4, tau - 0.6)
        pts, s_ = P['pts'], P['s']; x, y = np.interp(at, s_, pts[:, 0]), np.interp(at, s_, pts[:, 1])
        hx = np.interp(at + 6.0, s_, pts[:, 0]) - np.interp(at - 6.0, s_, pts[:, 0]); hy = np.interp(at + 6.0, s_, pts[:, 1]) - np.interp(at - 6.0, s_, pts[:, 1])
        turn = np.unwrap(np.arctan2(hy, hx)); z = ground.h(x, y) + 0.16
        keys(P['ob'], frames, {'location': np.column_stack([x, y, z]), 'rotation_euler': np.column_stack([np.zeros_like(turn), np.zeros_like(turn), turn]), 'scale': np.ones((len(frames), 3))})
    if not T: return
    for car in T['cars']:
        pts, s_ = T['paths'][car['lane']]; L = s_[-1]; at = car['s0'] + car['v'] * np.maximum(t, -1.0)
        x, y = np.interp(at, s_, pts[:, 0]), np.interp(at, s_, pts[:, 1])
        hx = np.interp(at + 2.5, s_, pts[:, 0]) - np.interp(at - 2.5, s_, pts[:, 0]); hy = np.interp(at + 2.5, s_, pts[:, 1]) - np.interp(at - 2.5, s_, pts[:, 1])
        z = ground.h(x, y) + 0.1; turn = np.unwrap(np.arctan2(hy, hx))
        e = lambda u: u * u * (3 - 2 * u)
        size = e(np.clip(at / 5.0, 0, 1)) * e(np.clip((L - at) / 5.0, 0, 1)) * e(np.clip((clocks - car['born']) / 0.35, 0, 1))
        keys(car['ob'], frames, {'location': np.column_stack([x, y, z]), 'rotation_euler': np.column_stack([np.zeros_like(turn), np.zeros_like(turn), turn]), 'scale': np.column_stack([size] * 3)})

def lay_sheet(M, items, ground, lift, when):
    """Pieces worked out ahead (points across the ground, triangles) laid on the ground at `lift`, each appearing at
    `when` its distance from the middle."""
    if not items: return M
    allv = np.array([v for verts, tris in items for v in verts], float); z = ground.h(allv[:, 0], allv[:, 1]) + lift; k = 0
    for verts, tris in items:
        n = len(verts); seg, zz = allv[k:k + n], z[k:k + n]; k += n
        M.at(when(float(np.hypot(*seg.mean(axis=0))))); M.add([(float(x), float(y), float(h)) for (x, y), h in zip(seg, zz)], tris)
    return M

def lay_streets(SJ, ground, R, M_road, M_walk, M_paint, M_isle, M_tree, lawn=False):
    """The streets worked out ahead (tools/office-scene/streets.py): the road as one sheet with its junctions merged, raised
    pavements with kerbs, islands inside loops with shrubs round them, and the paint. Each is a list of pieces (points
    across the ground, triangles), laid on the ground here at its own height."""
    wave = lambda d: T_DONE - 0.1 + 0.3 * d / R; sheet = lambda M, items, lift, when: lay_sheet(M, items, ground, lift, when)
    def walls(M, rs, lo, hi, when):
        for r in rs:
            a = np.array(r, float); g = ground.h(a[:, 0], a[:, 1]); n = len(r); M.at(when(float(np.hypot(*a[0]))))
            M.add([(float(x), float(y), float(h) + lo) for (x, y), h in zip(a, g)] + [(float(x), float(y), float(h) + hi) for (x, y), h in zip(a, g)], [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)])
    sheet(M_road, SJ['road'], 0.10, wave)
    sheet(M_walk, SJ['walk'], 0.24, lambda d: wave(d) + 0.2); walls(M_walk, SJ['walk_edges'], -0.05, 0.24, lambda d: wave(d) + 0.2)
    sheet(M_isle, SJ['island'], 0.34, lambda d: wave(d) + 0.25); walls(M_isle, SJ['island_edges'], -0.05, 0.34, lambda d: wave(d) + 0.25)
    sheet(M_paint, SJ['paint'], 0.135, lambda d: T_SHADE + 0.35 + 0.4 * d / R)
    for i, ring in enumerate(SJ.get('islands', [])):  # shrubs round each island, a tree in the middle of a big one
        inner = offset(ring, -1.3)
        if abs(area(inner)) < 8: continue
        for k, (x, y, a2) in enumerate(along(inner + inner[:1], 1.5 if lawn else 3.0)):         # with `lawn`, a clipped hedge round open grass
            if lawn or chance('isle', i, k) < 0.8: shrub(M_tree, x, y, ground.h1(x, y) + 0.34, ('isle', i, k))
        if abs(area(ring)) > 180 and not lawn: c = centroid(ring); tree(M_tree, c[0], c[1], ground.h1(*c) + 0.34, ('isle', i))
    pts = np.array(SJ.get('trees') or np.zeros((0, 2)), float)
    if len(pts):                                       # the trees worked out beyond the data's own: pavements, parks, woods
        zs = ground.h(pts[:, 0], pts[:, 1])
        for i, ((x, y), z) in enumerate(zip(pts.tolist(), zs.tolist())): tree(M_tree, x, y, z, ('extra', i))

ICO = None
CONIFER, PINES = [0.2], [None]                         # the share of conifers at this site, and the mesh they go in (build sets both)
def ico():
    """A sphere of 162 points (an icosahedron cut twice), shared by every crown and bush."""
    global ICO
    if ICO is None:
        t = (1 + 5 ** 0.5) / 2; v = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t), (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
        faces = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
        vs = [Vector(p).normalized() for p in v]
        for _ in range(2):
            mid = {}; out = []
            def m(a, b):
                k = (min(a, b), max(a, b))
                if k not in mid: vs.append(((vs[a] + vs[b]) / 2).normalized()); mid[k] = len(vs) - 1
                return mid[k]
            for a, b, c in faces:
                ab, bc, ca = m(a, b), m(b, c), m(c, a); out += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
            faces = out
        ICO = ([tuple(p) for p in vs], faces)
    return ICO

def lump(M, x, y, z, rx, ry, rz, key, rough=0.16):
    """A rounded mass of leaves: the sphere stretched, every point pushed in or out a little so the outline is never smooth."""
    pts, faces = ico(); sx, sy = chance(key, 'ox') * 9.0, chance(key, 'oy') * 9.0
    def bump(px, py, pz): return 1.0 + rough * (math.sin(px * 4.1 + sx) * math.sin(py * 3.7 + sy) * math.sin(pz * 4.3 + sx * 0.7) + 0.5 * math.sin(px * 9.3 + sy) * math.sin(pz * 8.1 + sx))
    M.add([(x + px * rx * bump(px, py, pz), y + py * ry * bump(px, py, pz), z + pz * rz * bump(px, py, pz)) for px, py, pz in pts], faces)

def shrub(M, x, y, z, key):
    """A low bush of two or three masses."""
    r = 0.8 + 0.6 * chance(key, 'r'); M.at(T_SHADE + 0.4 + 0.8 * chance(key, 'when'))
    for k in range(2 + (chance(key, 'n') > 0.5)):
        a = chance(key, k, 'a') * 6.28; d = r * 0.45 * (k > 0); rr = r * (1.0 - 0.22 * (k > 0))
        lump(M, x + math.cos(a) * d, y + math.sin(a) * d, z + rr * 0.7, rr * 1.15, rr * 1.15, rr * 0.8, (key, k))

def tree(M, x, y, z, key):
    """A tree: a broadleaf (a trunk forking into branches under a crown of three to five masses), a conifer (a spire of
    drooping tiers, in its own darker mesh) or, now and then, a narrow columnar one."""
    M.at(T_SHADE + 0.4 + 0.8 * chance(key, 'when')); k = chance(key, 'kind')
    if k < CONIFER[0] and PINES[0] is not None:
        P = PINES[0]; P.at(T_SHADE + 0.4 + 0.8 * chance(key, 'when')); h = 9.0 + 9.0 * chance(key, 'h'); r = h * (0.2 + 0.06 * chance(key, 'w')); tiers = 6 + int(chance(key, 't') * 3)
        cyl(P, x, y, z - 0.5, z + h * 0.35, 0.22, 6)
        for i in range(tiers):                         # each tier a shallow cone, wider and lower than the one above it
            f = i / tiers; base = z + h * (0.18 + 0.78 * f); rr = r * (1.0 - f * 0.85) * (0.9 + 0.2 * chance(key, i, 'r')); top = base + h * 0.2 * (1.0 - f * 0.4); n = 9
            ring = [(x + math.cos(j * 2 * math.pi / n + i) * rr, y + math.sin(j * 2 * math.pi / n + i) * rr, base - rr * 0.18 * (j % 2)) for j in range(n)]
            P.add(ring + [(x, y, top)], [(j, (j + 1) % n, n) for j in range(n)] + [tuple(range(n - 1, -1, -1))])
        return
    h = 3.0 + 2.8 * chance(key, 'h'); r = 2.4 + 2.2 * chance(key, 'r')
    if k > 0.94:                                       # columnar: tall and narrow
        cyl(M, x, y, z - 0.5, z + h, 0.2, 6); lump(M, x, y, z + h + r * 1.3, r * 0.6, r * 0.6, r * 1.6, key, 0.12); return
    cyl(M, x, y, z - 0.5, z + h, 0.24 + 0.1 * chance(key, 'g'), 7)
    n = 3 + int(chance(key, 'n') * 3); top = z + h + r * 0.55
    for i in range(n):                                 # masses round the crown's middle, one on top
        a = i * 2 * math.pi / n + chance(key, 'turn') * 6.28; d = r * (0.42 + 0.15 * chance(key, i, 'd')) if i < n - 1 else 0.0; rr = r * (0.62 + 0.18 * chance(key, i, 's'))
        cx, cy, cz = x + math.cos(a) * d, y + math.sin(a) * d, top + (r * 0.45 if i == n - 1 else r * 0.1 * chance(key, i, 'z'))
        lump(M, cx, cy, cz, rr, rr, rr * (0.82 + 0.15 * chance(key, i, 'q')), (key, i))
        if i < n - 1: beam(M, (x, y, z + h * 0.8), (x + math.cos(a) * d * 0.8, y + math.sin(a) * d * 0.8, cz - rr * 0.4), 0.16)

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
TRAVEL = dict(elevation=27.0, distance=400.0, shift_y=0.04, fstop=2.0)       # the camera at the moment one site's flight hands over to the next: the same for every site
TURN_FLY = 32.0                                        # degrees the camera turns through in each flight: the map is seen to wheel round
TURN, PUSH = 2.6, 0.06                                 # the loop's turn (degrees) and push in, as animate() uses them
TRV = {}                                               # this site's flight: heading, and where the camera's aim is at both hand-overs (build sets it)
SHARP = 2.2                                            # the f-stops of the views are opened up this much for the film: the model stays crisp
FLOW = 0.45                                            # contour intervals the lines move by in a second of film

def travel_field(nt, M, pos, key):
    """The travel pattern's height at the point seen here, and its slope. The pattern is drawn on a level plane through
    the hand-over point (each point is carried along its line of sight to that plane), in coordinates along and across
    the flight measured from that point: so at the hand-over every site's camera sees exactly the same lines."""
    ax, ay, z0, (fx, fy), (rx, ry) = TRV[key]
    geo = nt.nodes.new('ShaderNodeNewGeometry'); inc = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(geo.outputs['Incoming'], inc.inputs[0])
    s_ = M('DIVIDE', M('SUBTRACT', z0, pos.outputs['Z']), M('MAXIMUM', inc.outputs['Z'], 1e-4))
    dx = M('SUBTRACT', M('ADD', pos.outputs['X'], M('MULTIPLY', inc.outputs['X'], s_)), ax); dy = M('SUBTRACT', M('ADD', pos.outputs['Y'], M('MULTIPLY', inc.outputs['Y'], s_)), ay)
    u = M('ADD', M('MULTIPLY', dx, fx), M('MULTIPLY', dy, fy)); v = M('ADD', M('MULTIPLY', dx, rx), M('MULTIPLY', dy, ry))
    p1 = M('ADD', M('DIVIDE', u, 98.7), M('MULTIPLY', 1.3, M('SINE', M('DIVIDE', v, 143.0))))
    p2 = M('ADD', M('DIVIDE', v, 76.4), M('MULTIPLY', 0.8, M('SINE', M('DIVIDE', u, 111.0))))
    p3 = M('DIVIDE', M('ADD', u, v), 55.7)
    G = M('ADD', M('ADD', M('MULTIPLY', 3.0, M('SINE', p1)), M('MULTIPLY', 2.2, M('SINE', p2))), M('MULTIPLY', 1.4, M('SINE', p3)))
    c1, c2, c3 = M('COSINE', p1), M('COSINE', p2), M('COSINE', p3)
    du = M('ADD', M('ADD', M('MULTIPLY', c1, 3.0 / 98.7), M('MULTIPLY', M('MULTIPLY', c2, M('COSINE', M('DIVIDE', u, 111.0))), 2.2 * 0.8 / 111.0)), M('MULTIPLY', c3, 1.4 / 55.7))
    dv = M('ADD', M('ADD', M('MULTIPLY', M('MULTIPLY', c1, M('COSINE', M('DIVIDE', v, 143.0))), 3.0 * 1.3 / 143.0), M('MULTIPLY', c2, 2.2 / 76.4)), M('MULTIPLY', c3, 1.4 / 55.7))
    return M('MULTIPLY', G, 0.5), M('MULTIPLY', M('SQRT', M('ADD', M('MULTIPLY', du, du), M('MULTIPLY', dv, dv))), 0.5)        # half height: the lines twice as far apart. No site's own ground level in it: they fall the same at every hand-over

CELL = 5.2                                             # the particle grid's spacing on the map, in metres (the flights' 520 m is a whole number of cells, so every hand-over lands on the same grid)

def plane_xy(nt, M, pos, z0):
    """Where the line of sight through this point meets the level plane at z0 (x, y)."""
    geo = nt.nodes.new('ShaderNodeNewGeometry'); inc = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(geo.outputs['Incoming'], inc.inputs[0])
    s_ = M('DIVIDE', M('SUBTRACT', z0, pos.outputs['Z']), M('MAXIMUM', inc.outputs['Z'], 1e-4))
    return M('ADD', pos.outputs['X'], M('MULTIPLY', inc.outputs['X'], s_)), M('ADD', pos.outputs['Y'], M('MULTIPLY', inc.outputs['Y'], s_))

def lattice(nt, M, x, y, origin, f, r, cell, r_base, r_line, line, twinkle, quiet):
    """Particles on a square lattice through `origin` along f and r: coverage 0-1 at (x, y), and a flicker factor."""
    dx, dy = M('SUBTRACT', x, origin[0]), M('SUBTRACT', y, origin[1])
    qa = M('DIVIDE', M('ADD', M('MULTIPLY', dx, f[0]), M('MULTIPLY', dy, f[1])), cell); qb = M('DIVIDE', M('ADD', M('MULTIPLY', dx, r[0]), M('MULTIPLY', dy, r[1])), cell)
    da = M('MULTIPLY', M('SUBTRACT', M('FRACT', qa), 0.5), cell); db = M('MULTIPLY', M('SUBTRACT', M('FRACT', qb), 0.5), cell)
    d = M('SQRT', M('ADD', M('MULTIPLY', da, da), M('MULTIPLY', db, db))); rad = M('ADD', r_base, M('MULTIPLY', line, r_line))
    cover = map_range_node(nt, d, rad, M('MULTIPLY', rad, 0.6))
    if not twinkle: return cover
    seed = M('FRACT', M('MULTIPLY', M('SINE', M('ADD', M('MULTIPLY', M('FLOOR', qa), 12.9898), M('MULTIPLY', M('FLOOR', qb), 78.233))), 43758.5453))
    return M('MULTIPLY', cover, M('ADD', 1.0, M('MULTIPLY', M('MULTIPLY', M('SINE', M('ADD', M('MULTIPLY', clock(nt, time=True), 2.6), M('MULTIPLY', seed, 6.283))), twinkle), quiet)))

def dot_grid(nt, M, pos, cell, r_base, r_line, line, twinkle=0.25):
    """A grid of round particles over the ground, `cell` metres apart. Each grows with `line` (0-1: how near a contour it
    is) and flickers a little with the film's time. In the flights the grid is the flight's own, laid on the hand-over
    plane and lined up with the hand-over heading, so one site's grid at the hand-over is the next one's; the site's own
    grid (lined up with its flight out) dissolves into it. Returns coverage times flicker."""
    x, y = pos.outputs['X'], pos.outputs['Y']
    if not TRV: return lattice(nt, M, x, y, (0.0, 0.0), (1.0, 0.0), (0.0, 1.0), cell, r_base, r_line, line, twinkle, 1.0)
    w_in, w_out = clock(nt, travel='in'), clock(nt, travel='out'); stay = M('SUBTRACT', 1.0, M('ADD', w_in, w_out), clamp=True)
    _, _, _, fo, ro = TRV['out']; home = lattice(nt, M, x, y, TRV['o'], fo, ro, cell, r_base, r_line, line, twinkle, stay)
    total = M('MULTIPLY', home, stay)
    for key, w in (('in', w_in), ('out', w_out)):
        ax, ay, z0, fk, rk = TRV[key]; px, py = plane_xy(nt, M, pos, z0)
        total = M('ADD', total, M('MULTIPLY', lattice(nt, M, px, py, (ax, ay), fk, rk, cell, r_base, r_line, line, 0.0, 0.0), w))
    return total

def map_range_node(nt, value, a, b):
    """0 at a, 1 at b, smooth, where a and b may be sockets."""
    n = nt.nodes.new('ShaderNodeMapRange'); n.clamp = True; n.interpolation_type = 'SMOOTHSTEP'; nt.links.new(value, n.inputs['Value'])
    for key, v in (('From Min', a), ('From Max', b)):
        if isinstance(v, (int, float)): n.inputs[key].default_value = v
        else: nt.links.new(v, n.inputs[key])
    n.inputs['To Min'].default_value, n.inputs['To Max'].default_value = 0.0, 1.0; return n.outputs['Result']

def lines_at(nt, M, pos, spacing, width, heavy=5, heavier=1.9, flow=True, near=False):
    """1 on a contour line, 0 off it. The width is in metres across the ground: it is turned into a band of height by the
    slope. With flow, the lines move steadily up the slopes as the film runs, as if the levels were rising."""
    geo = nt.nodes.new('ShaderNodeNewGeometry'); nor = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(geo.outputs['Normal'], nor.inputs[0])
    nz = M('MAXIMUM', M('ABSOLUTE', nor.outputs['Z']), 0.05); grad = M('DIVIDE', M('SQRT', M('SUBTRACT', 1.0, M('MULTIPLY', nz, nz), clamp=True)), nz)
    phase = M('DIVIDE', pos.outputs['Z'], spacing)
    if flow: phase = M('SUBTRACT', phase, M('MULTIPLY', clock(nt, time=True), FLOW))
    if flow and TRV:                                   # in the flights the lines turn into the travel pattern, and stop flowing
        w_in, w_out = clock(nt, travel='in'), clock(nt, travel='out'); stay = M('SUBTRACT', 1.0, M('ADD', w_in, w_out), clamp=True)
        (h_in, g_in), (h_out, g_out) = travel_field(nt, M, pos, 'in'), travel_field(nt, M, pos, 'out')
        phase = M('ADD', M('MULTIPLY', phase, stay), M('DIVIDE', M('ADD', M('MULTIPLY', h_in, w_in), M('MULTIPLY', h_out, w_out)), spacing))
        grad = M('ADD', M('MULTIPLY', grad, stay), M('ADD', M('MULTIPLY', g_in, w_in), M('MULTIPLY', g_out, w_out)))
    dist = M('MULTIPLY', M('ABSOLUTE', M('SUBTRACT', M('FRACT', M('ADD', phase, 0.5)), 0.5)), spacing)
    major = M('LESS_THAN', M('FLOORED_MODULO', M('ROUND', phase), float(heavy)), 0.5)
    w = M('MULTIPLY', width * 0.5, M('ADD', 1.0, M('MULTIPLY', major, heavier - 1.0)))
    if near: return M('DIVIDE', dist, M('MAXIMUM', grad, 0.004)), major          # metres across the ground to the nearest contour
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
        tree.interface.new_socket('Time', in_out='OUTPUT', socket_type='NodeSocketFloat')
        real = tree.nodes.new('ShaderNodeValue'); tree.links.new(real.outputs[0], out.inputs[3]); real.outputs[0].default_value = 0.0
        for k, key in enumerate(('in', 'out')):
            tree.interface.new_socket('Travel ' + key, in_out='OUTPUT', socket_type='NodeSocketFloat')
            v = tree.nodes.new('ShaderNodeValue'); tree.links.new(v.outputs[0], out.inputs[4 + k]); v.outputs[0].default_value = 0.0; CLOCK[key] = v.outputs[0]
        CLOCK['tree'], CLOCK['value'], CLOCK['calm'], CLOCK['leave'], CLOCK['time'] = tree, value.outputs[0], calm.outputs[0], leave.outputs[0], real.outputs[0]
    return CLOCK['value']
def clock(nt, calm=False, leave=False, time=False, travel=None):
    """The clock in a material. With calm=True, the second number: 1 while a loop takes the model back (the clock runs
    backward then, and the flash and the white phase must not play a second time). With leave=True, the third: it runs
    from 0 to 1 while the mark over the office draws in to a point of light, and is 2 once that point has left. With
    time=True, the fourth: the film's own seconds, which never stand still (the contours flow by them)."""
    clock_value(); n = nt.nodes.new('ShaderNodeGroup'); n.node_tree = CLOCK['tree']
    return n.outputs[{'in': 4, 'out': 5}[travel] if travel else 3 if time else 2 if leave else 1 if calm else 0]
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
        gap, major = lines_at(nt, M, pos, lines[0], 0.0, near=True); c2 = CELL * 0.5        # the same particles as the map, half the spacing, pressed into the ground
        line = M('MULTIPLY', M('EXPONENT', M('MULTIPLY', M('MULTIPLY', gap, gap), -1.0 / (0.34 * c2) ** 2)), M('ADD', 0.7, M('MULTIPLY', major, 0.3)))
        dots = dot_grid(nt, M, pos, c2, c2 * 0.04, c2 * 0.16, line, twinkle=0.0)
        col = mix_color(nt, M('MULTIPLY', M('MULTIPLY', dots, line), M('ADD', 0.8, M('MULTIPLY', wave(nt, M, away), 0.2))), col, tuple(c * lines[2] for c in PAPER))
    surface = nt.nodes.new('ShaderNodeBsdfDiffuse'); nt.links.new(col, surface.inputs['Color']); there = shown(nt, M, t)
    if TRV:                                            # in the flights the site goes (out) and comes (in) with the camera, scattering into and gathering out of
        cell = nt.nodes.new('ShaderNodeVectorMath'); cell.operation = 'SNAP'; nt.links.new(pos.inputs[0].links[0].from_socket, cell.inputs[0]); cell.inputs[1].default_value = (0.9, 0.9, 0.9)   # specks 0.9 m across: at a hand-over only the map is left, the same for every site
        grain = nt.nodes.new('ShaderNodeTexWhiteNoise'); grain.noise_dimensions = '3D'; nt.links.new(cell.outputs['Vector'], grain.inputs['Vector'])
        there = M('MULTIPLY', there, M('GREATER_THAN', grain.outputs['Value'], M('ADD', clock(nt, travel='in'), clock(nt, travel='out'))))
    if role:
        tc = nt.nodes.new('ShaderNodeTexCoord'); noise = nt.nodes.new('ShaderNodeTexNoise'); noise.inputs['Scale'].default_value = 1 / 45.0; noise.inputs['Detail'].default_value = 2.0; nt.links.new(tc.outputs['Object'], noise.inputs['Vector'])
        ragged = M('ADD', away, M('MULTIPLY', M('SUBTRACT', noise.outputs[0], 0.5), 70.0))           # distance from the office, with a ragged edge
        reach = map_range(nt, t, T_REVEAL[0], T_REVEAL[1], -30.0, span * 1.4); inside = M('LESS_THAN', ragged, reach); rim = M('LESS_THAN', M('ABSOLUTE', M('SUBTRACT', ragged, reach)), 1.5)
        if lit >= 0.99 and role == 'solid': inside, rim = 1.0, 0.0       # the office is lit as soon as each layer of it is there
        cam = nt.nodes.new('ShaderNodeCameraData'); depth = map_range(nt, cam.outputs['View Distance'], 3.2, 6.6, 1.0, 0.28)       # the flat white greys with distance
        if role == 'solid':
            geo = nt.nodes.new('ShaderNodeNewGeometry'); dot = nt.nodes.new('ShaderNodeVectorMath'); dot.operation = 'DOT_PRODUCT'; nt.links.new(geo.outputs['Normal'], dot.inputs[0]); dot.inputs[1].default_value = sun
            ao = nt.nodes.new('ShaderNodeAmbientOcclusion'); ao.inputs['Distance'].default_value = 3.0 * U; ao.samples = 6
            sunny = M('MULTIPLY', M('GREATER_THAN', dot.outputs['Value'], 0.12), M('GREATER_THAN', ao.outputs['AO'], 0.6))          # two tones: in the sun and in the open, or not
            level = M('MAXIMUM', M('MULTIPLY', M('MAXIMUM', M('MULTIPLY', inside, sunny), rim), lit), M('ADD', 0.006, M('MULTIPLY', M('MAXIMUM', dot.outputs['Value'], 0.0), 0.028)))
            if lit >= 0.99: level = M('ADD', 0.42, M('MULTIPLY', M('MAXIMUM', dot.outputs['Value'], 0.0), 0.58))       # the office while it is made: soft white, lighter toward the sun
            flat = mix_color(nt, level, (0.0, 0.0, 0.0), PAPER)
            vor = nt.nodes.new('ShaderNodeTexVoronoi'); vor.voronoi_dimensions = '3D'; vor.feature = 'F1'; vor.inputs['Scale'].default_value = 1 / 1.5; nt.links.new(tc.outputs['Object'], vor.inputs['Vector'])
            scan = map_range(nt, t, 0.5, T_FLASH - 0.04, -10.0, 125.0); speck = M('MULTIPLY', M('LESS_THAN', vor.outputs['Distance'], 0.2), M('LESS_THAN', M('ABSOLUTE', M('SUBTRACT', pos.outputs['Z'], scan)), 6.5))
            if lit >= 0.99: speck = 0.0                # (the office has no rising specks: it is not made from the ground up)
            flat = mix_color(nt, M('MULTIPLY', M('MULTIPLY', speck, inside), loud), flat, tuple(c * 1.15 for c in FIRE))
            if lit >= 0.99:                            # the office itself: each layer glows fire the moment it arrives, and cools to white
                fresh = map_range(nt, M('SUBTRACT', t, face_number(nt, 'born')), 0.0, 0.16, 1.0, 0.0)
                flat = mix_color(nt, M('MULTIPLY', M('MULTIPLY', fresh, M('LESS_THAN', t, T_FLASH - 1e-4)), loud), flat, tuple(c * 2.4 for c in FIRE))
            flat = mix_color(nt, M('MULTIPLY', M('GREATER_THAN', t, T_FLASH - 1e-4), loud), flat, tuple(c * lit ** 1.25 for c in FIRE))
            ring = M('LESS_THAN', M('FRACT', M('DIVIDE', pos.outputs['Z'], LEVEL)), 0.07)             # level lines around the walls, one a storey
            white = mix_color(nt, M('MULTIPLY', ring, 0.5), mix_color(nt, depth if lit < 0.99 else 1.0, (0.0, 0.0, 0.0), tuple(c * (0.55 + 0.45 * lit) for c in PAPER)), tuple(c * 0.2 for c in PAPER))
            flat = mix_color(nt, M('MULTIPLY', M('GREATER_THAN', t, T_WHITE - 1e-4), loud), flat, white)
        else:
            flat = mix_color(nt, M('MULTIPLY', rim, 0.9), tuple(BG[0] * 1.5 for c in PAPER), PAPER)          # until the flash only the ragged ring of light sweeping out is drawn: the particle contours of the map show everywhere else
            flat = mix_color(nt, M('MULTIPLY', M('GREATER_THAN', t, T_FLASH - 1e-4), loud), flat, tuple(c * 0.5 for c in PAPER))
            flat = mix_color(nt, M('MULTIPLY', M('GREATER_THAN', t, T_WHITE - 1e-4), loud), flat, mix_color(nt, depth, (0.0, 0.0, 0.0), tuple(c * 0.8 for c in PAPER)))
            there = M('MULTIPLY', there, M('MAXIMUM', rim, M('MULTIPLY', M('GREATER_THAN', t, T_FLASH - 1e-4), loud)))      # the ground itself comes with the flash
        em = nt.nodes.new('ShaderNodeEmission'); nt.links.new(flat, em.inputs['Color']); mix = nt.nodes.new('ShaderNodeMixShader')
        nt.links.new(map_range(nt, t, T_SHADE, T_DONE, 0.0, 1.0, smooth=True), mix.inputs['Fac']); nt.links.new(em.outputs[0], mix.inputs[1]); nt.links.new(surface.outputs[0], mix.inputs[2]); surface = mix
    clear = nt.nodes.new('ShaderNodeBsdfTransparent'); gate = nt.nodes.new('ShaderNodeMixShader'); nt.links.new(there, gate.inputs['Fac'])
    nt.links.new(clear.outputs[0], gate.inputs[1]); nt.links.new(surface.outputs[0], gate.inputs[2])
    out = nt.nodes.new('ShaderNodeOutputMaterial'); nt.links.new(gate.outputs[0], out.inputs['Surface']); return mat

def wave(nt, M, away, speed=260.0, width=38.0):
    """1 on a ring running out from the office as the site begins (the point of light has just landed), 0 elsewhere."""
    t = clock(nt); d = M('SUBTRACT', away, M('MULTIPLY', M('SUBTRACT', t, 0.05), speed))
    return M('MULTIPLY', M('EXPONENT', M('MULTIPLY', M('MULTIPLY', d, d), -1.0 / (width * width))), map_range(nt, t, 0.05, 3.4, 1.0, 0.0))

def map_material(name, radius, spacing, width, reach, cell=CELL * 0.5):
    """The dark map around the model: contour lines made of particles (points of a fine grid that light up and grow where
    a contour passes; elsewhere the grid is dark). Brighter near the disc, gone far away."""
    mat, nt = new_material(name); pos, away, M = place_nodes(nt); gap, major = lines_at(nt, M, pos, spacing, 0.0, near=True)
    line = M('MULTIPLY', M('EXPONENT', M('MULTIPLY', M('MULTIPLY', gap, gap), -1.0 / (0.34 * cell) ** 2)), M('ADD', 0.62, M('MULTIPLY', major, 0.38)))
    dots = dot_grid(nt, M, pos, cell, cell * 0.04, cell * 0.16, line)
    level = M('MULTIPLY', dots, M('MULTIPLY', line, 0.95))
    level = M('MULTIPLY', level, M('ADD', 1.0, M('MULTIPLY', wave(nt, M, away), 2.6)))
    fall = M('MULTIPLY', map_range(nt, away, radius, reach, 1.0, 0.0, smooth=True), map_range(nt, away, radius, radius * MAP_LEVEL[VIEW[0]][2], *MAP_LEVEL[VIEW[0]][:2], smooth=True))
    if TRV:
        w = M('ADD', clock(nt, travel='in'), clock(nt, travel='out')); fall = M('ADD', M('MULTIPLY', fall, M('SUBTRACT', 1.0, w, clamp=True)), M('MULTIPLY', w, 0.85))
    level = M('MULTIPLY', level, fall); cam = nt.nodes.new('ShaderNodeCameraData')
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
    em = nt.nodes.new('ShaderNodeEmission'); nt.links.new(col, em.inputs['Color']); surface = em
    if TRV:                                            # the outlines are the site's own: none in the flights
        clear = nt.nodes.new('ShaderNodeBsdfTransparent'); gate = nt.nodes.new('ShaderNodeMixShader'); nt.links.new(M('SUBTRACT', 1.0, M('ADD', clock(nt, travel='in'), clock(nt, travel='out')), clamp=True), gate.inputs['Fac'])
        nt.links.new(clear.outputs[0], gate.inputs[1]); nt.links.new(em.outputs[0], gate.inputs[2]); surface = gate
    out = nt.nodes.new('ShaderNodeOutputMaterial'); nt.links.new(surface.outputs[0], out.inputs['Surface']); return mat

def glow(name, color, strength, start=None, grow=None, fade=False):
    """Plain light. With `start`, it comes on at that time. With `grow` (from, to, height), it climbs: only what lies below the rising level shows."""
    mat, nt = new_material(name); em = nt.nodes.new('ShaderNodeEmission'); em.inputs['Color'].default_value = (*color, 1); em.inputs['Strength'].default_value = strength; surface = em
    if start is not None:                              # dark until then, and no dark shape in front of the map either
        nt.links.new(map_range(nt, clock(nt), start, start + 0.25, 0.0, strength, smooth=True), em.inputs['Strength']); M = lambda *a, **k: math_node(nt, *a, **k)
        clear = nt.nodes.new('ShaderNodeBsdfTransparent'); gate = nt.nodes.new('ShaderNodeMixShader'); nt.links.new(M('GREATER_THAN', clock(nt), start), gate.inputs['Fac'])
        nt.links.new(clear.outputs[0], gate.inputs[1]); nt.links.new(em.outputs[0], gate.inputs[2]); surface = gate
    if fade and TRV:                                   # gone in the flights (the disc's rim: each site's own)
        M = lambda *a, **k: math_node(nt, *a, **k); clear = nt.nodes.new('ShaderNodeBsdfTransparent'); gate = nt.nodes.new('ShaderNodeMixShader')
        nt.links.new(M('SUBTRACT', 1.0, M('ADD', clock(nt, travel='in'), clock(nt, travel='out')), clamp=True), gate.inputs['Fac']); nt.links.new(clear.outputs[0], gate.inputs[1]); nt.links.new(surface.outputs[0], gate.inputs[2]); surface = gate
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

TAG = dict(px=53.4, depth=0.22, gap=2.0, font='Inter-SemiBold.ttf')     # the site's coordinates over the mark: px is the height of the type in the 2640-wide picture (62 px on the page), depth a share of it

def text_mesh(scene, text, font_path, size, depth, align='LEFT'):
    """Lines of type as faces, in metres: from x = 0 along +x (or centred on it), the last line's baseline on y = 0,
    the depth along z, centred."""
    font = bpy.data.fonts.load(font_path, check_existing=True)
    cu = bpy.data.curves.new('Tag text', 'FONT'); cu.body = text; cu.font = font; cu.size = size; cu.extrude = depth / 2; cu.resolution_u = 4; cu.align_x = align; cu.align_y = 'BOTTOM_BASELINE'
    ob = bpy.data.objects.new('Tag text', cu); me = bpy.data.meshes.new_from_object(ob)
    if not len(me.vertices):                           # older builds evaluate the curve only in a scene
        bpy.data.meshes.remove(me); scene.collection.objects.link(ob); vl = scene.view_layers[0]; vl.update(); dg = vl.depsgraph
        me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg), depsgraph=dg)
    verts, faces = [tuple(v.co) for v in me.vertices], [tuple(f.vertices) for f in me.polygons]
    bpy.data.meshes.remove(me); bpy.data.objects.remove(ob); bpy.data.curves.remove(cu)
    return verts, faces

def tag_light(name, start, x0, ax, width, normal, strength=2.6):
    """The coordinates' light: the mark's own fire colour and strength on the face of the letters, a darker fire down
    their depth, so the type reads as a solid thing standing in the air beside the mark. It types on from the left after the mark comes on, and goes from the right as the
    mark draws in."""
    mat, nt = new_material(name); pos, away, M = place_nodes(nt); t = clock(nt); leave = clock(nt, leave=True)
    s = M('ADD', M('ADD', M('MULTIPLY', M('SUBTRACT', pos.outputs['X'], x0[0]), ax[0]), M('MULTIPLY', M('SUBTRACT', pos.outputs['Y'], x0[1]), ax[1])), M('MULTIPLY', M('SUBTRACT', pos.outputs['Z'], x0[2]), ax[2]))
    reach = M('MINIMUM', map_range(nt, t, start, start + 0.8, -1.0, width + 1.0), map_range(nt, leave, 0.0, 0.6, width + 1.0, -1.0))
    on = M('MULTIPLY', M('LESS_THAN', s, reach), M('GREATER_THAN', t, start))
    geo = nt.nodes.new('ShaderNodeNewGeometry'); dot = nt.nodes.new('ShaderNodeVectorMath'); dot.operation = 'DOT_PRODUCT'; dot.inputs[1].default_value = tuple(normal)
    nt.links.new(geo.outputs['Normal'], dot.inputs[0]); face = map_range(nt, M('ABSOLUTE', dot.outputs['Value']), 0.75, 0.95, 0.0, 1.0)
    col = mix_color(nt, face, tuple(c * 0.45 for c in FIRE), FIRE)
    hot = M('MULTIPLY', map_range(nt, M('SUBTRACT', reach, s), 0.0, 3.5, 1.0, 0.0), M('LESS_THAN', t, start + 0.85))
    col = mix_color(nt, hot, col, (1.0, 0.85, 0.7))
    em = nt.nodes.new('ShaderNodeEmission'); nt.links.new(col, em.inputs['Color']); nt.links.new(M('MULTIPLY', map_range(nt, t, start, start + 0.3, 0.0, strength, smooth=True), M('ADD', 0.6, M('MULTIPLY', face, 0.4))), em.inputs['Strength'])
    clear = nt.nodes.new('ShaderNodeBsdfTransparent'); gate = nt.nodes.new('ShaderNodeMixShader'); nt.links.new(on, gate.inputs['Fac']); nt.links.new(clear.outputs[0], gate.inputs[1]); nt.links.new(em.outputs[0], gate.inputs[2])
    out = nt.nodes.new('ShaderNodeOutputMaterial'); nt.links.new(gate.outputs[0], out.inputs['Surface']); return mat

def outline_light(name, centre, start, period=2.6, breath=2.2):
    """The line of fire round the office's plot: it breathes (a slow swell and fade), and a bright head runs round it
    with a tail behind, once every `period` seconds of film."""
    mat, nt = new_material(name); pos, away, M = place_nodes(nt); t = clock(nt); real = clock(nt, time=True)
    turn = M('FRACT', M('ADD', M('DIVIDE', M('ARCTAN2', M('SUBTRACT', pos.outputs['Y'], centre[1]), M('SUBTRACT', pos.outputs['X'], centre[0])), 2 * math.pi), 0.5))
    behind = M('FRACT', M('SUBTRACT', M('DIVIDE', real, period), turn))                   # 0 at the head, growing along the tail
    head = M('POWER', M('SUBTRACT', 1.0, behind), 14.0)
    swell = M('ADD', 0.62, M('MULTIPLY', 0.38, M('ADD', 0.5, M('MULTIPLY', 0.5, M('SINE', M('MULTIPLY', real, 2 * math.pi / breath))))))
    col = mix_color(nt, M('MULTIPLY', M('POWER', head, 3.0), 0.7), FIRE, (1.0, 0.82, 0.62))
    em = nt.nodes.new('ShaderNodeEmission'); nt.links.new(col, em.inputs['Color'])
    nt.links.new(M('MULTIPLY', map_range(nt, t, start, start + 0.25, 0.0, 1.0, smooth=True), M('ADD', swell, M('MULTIPLY', head, 3.2))), em.inputs['Strength'])
    clear = nt.nodes.new('ShaderNodeBsdfTransparent'); gate = nt.nodes.new('ShaderNodeMixShader'); nt.links.new(M('GREATER_THAN', t, start), gate.inputs['Fac']); nt.links.new(clear.outputs[0], gate.inputs[1]); nt.links.new(em.outputs[0], gate.inputs[2])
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
    ground = Ground(folder, S['lat'], S['lon']); solids, whole, roads, trees, parks, waters, aero = load_osm(os.path.join(folder, 'osm.json'), S['lat'], S['lon'])
    log(f'data: {len(solids)} solids, {len(roads)} ways, {len(trees)} trees, ground {ground.zero:.1f} m, {time.time() - t0:.1f} s')
    root = bpy.data.objects.new('Model 1:100', None); scene.collection.objects.link(root); root.scale = (U, U, U); CLOCK.clear()
    target = next((b for b in whole if (S.get('target') and b['name'] == S['target']) or b['id'] == S.get('target_id')), None); assert target, (S.get('target'), S.get('target_id'))
    mine = target['kids'] or [target]; mine_ids = {id(s) for s in mine}
    C0 = S[VIEW[0]]; t0c = centroid(target['ring']); az0 = math.radians(C0['azimuth'] + TURN - 0.5); f = (-math.sin(az0), -math.cos(az0))
    fly = FLY; o = (t0c[0] + C0.get('aim_dx', 0.0), t0c[1] + C0.get('aim_dy', 0.0)); TRV.clear(); TRV.update(fly=fly, o=o)        # the flights: where the camera aims at each hand-over, and which way it then looks
    for key, sgn in (('in', -1.0), ('out', 1.0)):
        a_ = az0 + math.radians(TURN_FLY) * sgn; fk = (-math.sin(a_), -math.cos(a_)); ax_, ay_ = o[0] + fk[0] * fly * sgn, o[1] + fk[1] * fly * sgn
        TRV[key] = (ax_, ay_, ground.h1(ax_, ay_), fk, (fk[1], -fk[0]))
    if S.get('levels'):                                # the data gives no height: the storeys known from elsewhere
        for s in mine: s['top'] = s['low'] + S['levels'] * LEVEL; s['levels'] = S['levels']
    EXTRAS.clear(); PJ = os.path.join(folder, 'parts.json')            # the office's own blocks, where its one outline stands for several heights (parts.py)
    if os.path.exists(PJ) and not light:
        PJ = json.load(open(PJ))
        if PJ.get('target') == target['id']:
            kids = [dict(id=(target['id'], k), part=True, parent=target, ring=tidy([tuple(q) for q in P['ring']]), holes=[], top=P.get('height') or P['levels'] * LEVEL, low=0.0, levels=P['levels'],
                         name='', tags=target['tags'], kids=[], roof=P.get('roof', 'flat'), style=P.get('style')) for k, P in enumerate(PJ['parts'])]
            kids = [k for k in kids if k['ring']]; EXTRAS[:] = PJ.get('extras', [])
            for k in kids: k['others'] = [o['ring'] for o in kids if o is not k]          # the walls they share get no canopy
            solids = [s for s in solids if s is not target and all(s is not m for m in mine)] + kids; mine = kids; mine_ids = {id(s) for s in mine}
    M_office, M_near, M_plan, M_foot = Mesh(), Mesh(), Mesh(), Mesh(); top = 0.0; parked = []
    for s in solids:
        c = centroid(s['ring']); d = math.hypot(*c)
        if d > R - 6:
            if d < 620: ribbon(M_plan, s['ring'] + s['ring'][:1], 0.8, ground, 0.35, step=30.0)       # beyond the disc a building is only its outline, drawn in light on the map
            continue
        ribbon(M_foot, s['ring'] + s['ring'][:1], 0.8, ground, 0.35, step=30.0)                       # inside it, the outline comes first and the block rises from it
        if id(s) in mine_ids:                          # the office's blocks: the ones nearest its middle come first
            spread = max(math.hypot(*(np.array(centroid(m['ring'])) - centroid(target['ring']))) for m in mine) or 1.0
            top = max(top, solid(M_office, s, ground, 2, 0.12 * math.hypot(*(np.array(centroid(s['ring'])) - centroid(target['ring']))) / spread))
        elif is_garage(s) and not light: garage(M_near, s, ground, T_BLOCKS + 0.05 + 0.3 * d / R + 0.12 * chance(s['id'], 'block'), parked)
        else: solid(M_near, s, ground, 0 if light else 1, T_BLOCKS + 0.05 + 0.3 * d / R + 0.12 * chance(s['id'], 'block'))
    for ex in EXTRAS if not light else []:            # the office's pieces outside its outline: an entrance canopy on its piers
        if ex['kind'] != 'canopy': continue
        ring = tidy([tuple(p) for p in ex['ring']]); g = ground.h1(*centroid(ring)); z0, z1 = g + ex['z'][0], g + ex['z'][1]; M_office.at(T_ROOF + 0.12)
        loft(M_office, ring, [(0.0, z0), (0.0, z1), (-0.3, z1), (-0.3, z1 - 0.25)]); cap(M_office, ring, [], z0, up=False); cap(M_office, offset(ring, -0.3), [], z1 - 0.25)
        for px, py in ex['piers']: box(M_office, px, py, g - 1.0, z0, ex['size'], ex['size'], ex['angle'])
        M_office.at()
    sa, se = math.radians(S.get('sun_azimuth', S['cam']['azimuth'] + 62)), math.radians(S.get('sun_elevation', 34)); to_sun = (math.sin(sa) * math.cos(se), math.cos(sa) * math.cos(se), math.sin(se))
    white = clay('Office', 0.94, 0, lit=1.0, role='solid', sun=to_sun, span=R); town = clay('Town', 0.15, R, edge=0.3, lit=0.3, role='solid', sun=to_sun, span=R)         # the town is a dark model: only the office is white
    office = M_office.obj(scene, 'Office', white, root); M_near.obj(scene, 'Town', town, root); M_foot.obj(scene, 'Footprints', plan_material('Footprints', R, 600.0, until=T_FLASH - 0.3), root)
    # streets: the roadway, kerbs, dashes, lamps and cars inside the disc; beyond it only lines of light on the map
    M_road, M_kerb, M_path, M_tree, M_car, M_dash, M_isle, M_dark, M_pine = Mesh(), Mesh(), Mesh(), Mesh(), Mesh(), Mesh(), Mesh(), Mesh(), Mesh()
    CONIFER[0] = S.get('conifers', 0.2); PINES[0] = M_pine
    SJ = os.path.join(folder, 'streets.json'); SJ = json.load(open(SJ)) if os.path.exists(SJ) and not light else None
    for k, (kind, line, tags) in enumerate(roads):
        if tags.get('tunnel') == 'yes' or tags.get('indoor') == 'yes' or number(tags.get('layer', 0)) not in (None, 0.0) or len(line) < 2: continue
        inner = [p for p in line if math.hypot(*p) < R - 2]; outer = [p for p in line if R + 4 <= math.hypot(*p) < 640]; w = ROAD_WIDTH.get(kind)
        if w:
            if len(inner) > 1:
                wave = T_DONE - 0.1 + 0.3 * math.hypot(*inner[0]) / R; M_road.at(wave); M_kerb.at(wave + 0.2)
                if SJ is None: ribbon(M_road, inner, w, ground, 0.10 + 0.02 * (w > 9))
                if not light:
                    if SJ is None:
                        for side in (-1, 1): ribbon(M_kerb, [(x - math.sin(a) * side * (w / 2 + 0.2), y + math.cos(a) * side * (w / 2 + 0.2)) for x, y, a in along(inner, 4.0)], 0.4, ground, 0.24)
                    if w >= 8: street(M_car, M_dash, inner, w, ground, k, 3 if w > 12 else 2, dashes=SJ is None, M_dark=M_dark, cars=not (SJ and SJ.get('lanes')))
            if len(outer) > 1 and w > 5: ribbon(M_plan, outer, 0.9 if w < 11 else 1.5, ground, 0.3, step=20.0)
        elif kind in ('footway', 'path', 'steps', 'cycleway') and not light:
            if len(inner) > 1 and SJ is None: M_path.at(T_SHADE + 0.2 + 0.5 * chance(k, 'path')); ribbon(M_path, inner, 2.0, ground, 0.07)
            if len(outer) > 1: ribbon(M_plan, outer, 0.35, ground, 0.3, step=20.0)
    if LOTS and not light:                             # surface car parks: asphalt, painted bays, cars in most of them
        test = in_shapes([(r, []) for r in LOTS], R)
        if SJ and 'lots' in SJ:                        # clean edges, worked out ahead
            sheet = lay_sheet(Mesh(), SJ['lots'], ground, 0.12, lambda d: T_DONE - 0.1 + 0.3 * d / R)
            if sheet.f: sheet.obj(scene, 'Car parks', clay('Car parks', 0.1, R), root)
        elif test:
            sheet = grid(ground, R + 1.0, 1.0, lambda x, y: (np.hypot(x, y) < R - 0.5) & test(x, y), lift=0.12, born=lambda x, y: T_DONE - 0.1 + 0.3 * np.hypot(x, y) / R)
            if sheet.f: sheet.obj(scene, 'Car parks', clay('Car parks', 0.1, R), root, smooth=True)
        for li, lot in enumerate(LOTS):
            if min(math.hypot(*p) for p in lot) > R: continue
            a, to_uv, to_xy = frame_of(lot); uv = [to_uv(*p) for p in lot]; us, vs = [p[0] for p in uv], [p[1] for p in uv]
            good = lambda u, v: inside(to_xy(u, v), lot) and math.hypot(*to_xy(u, v)) < R - 3
            for row, v0 in enumerate(np.arange(min(vs) + 0.6, max(vs) - 5.0, 8.3)):
                flip = row % 2                         # rows face each other across an aisle
                for i, u in enumerate(np.arange(min(us) + 0.6, max(us) - 2.6, 2.7)):
                    if not all(good(u + du, v0 + dv) for du in (0, 2.7) for dv in (0, 5.2)): continue
                    x0, y0 = to_xy(u, v0 + 2.6); z = ground.h1(x0, y0) + 0.12; M_dash.at(T_SHADE + 0.35 + 0.4 * chance(li, 'lot'))
                    box(M_dash, x0, y0, z + 0.02, z + 0.05, 0.12, 5.0, a)
                    if chance(li, row, i, 'car') < 0.64:
                        cx, cy = to_xy(u + 1.35, v0 + 2.6 + (0.2 if flip else -0.2)); into = M_dark if chance(li, row, i, 'shade') < 0.45 else M_car; into.at(T_SHADE + 0.5 + 0.8 * chance(li, row, i, 'when'))
                        kind = kind_of_vehicle(li, row, i, 'kind'); vehicle(into, cx, cy, z - 0.02, a + (math.pi / 2 if flip else -math.pi / 2), kind if kind != 'van' or chance(li, row, i, 'v') < 0.5 else 'sedan')
    for item in parked:                                # the parking structures' cars and roof-deck bays
        if item[0] == 'line': _, x, y, z, l, an = item; M_dash.at(T_SHADE + 0.35); box(M_dash, x, y, z + 0.02, z + 0.05, 0.12, l, an); continue
        x, y, z, hd, kind, k = item; into = M_dark if chance(*k, 'shade') < 0.5 else M_car; into.at(T_SHADE + 0.5 + 0.8 * chance(*k, 'when'))
        vehicle(into, x, y, z, hd, kind if kind not in ('bus', 'truck') else 'suv')
    if not light:                                      # around the office: three flagpoles before the side that faces the camera, shrubs along its walls
        az = math.radians(S[VIEW[0]]['azimuth']); look = (math.sin(az), math.cos(az)); ring = target['ring']
        p, q, l, ang, e, n = max(edge_list(ring), key=lambda ed: ed[2] * max(0.05, ed[5][0] * look[0] + ed[5][1] * look[1]))
        fx, fy = (p[0] + q[0]) / 2 + n[0] * 9.0, (p[1] + q[1]) / 2 + n[1] * 9.0; M_car.at(T_DONE)
        for k in range(3):
            x, y = fx + e[0] * (k - 1) * 3.2, fy + e[1] * (k - 1) * 3.2; z = ground.h1(x, y)
            cyl(M_car, x, y, z, z + 0.3, 0.45, 10); cyl(M_car, x, y, z + 0.3, z + 11.0, 0.09, 8); box(M_car, x + e[0] * 1.0, y + e[1] * 1.0, z + 9.4, z + 10.8, 1.9, 0.04, ang)
        shrubs = in_shapes([(r, []) for r in LOTS], R) if LOTS else None
        for k, (x, y, a2) in enumerate(along(offset(ring, 3.0) + offset(ring, 3.0)[:1], 3.6)):
            if chance(target['id'], k, 'shrub') < 0.35 or (shrubs is not None and shrubs(np.array([x]), np.array([y]))[0]): continue
            if any(inside((x, y), b['ring']) for b in whole if b is not target and abs(b['ring'][0][0] - x) < 150 and abs(b['ring'][0][1] - y) < 150): continue
            shrub(M_tree, x, y, ground.h1(x, y), (target['id'], k))
    if SJ: lay_streets(SJ, ground, R, M_road, M_kerb, M_dash, M_isle, M_tree, lawn=S.get('lawn', False))
    M_road.obj(scene, 'Streets', clay('Streets', 0.07, R), root)
    if not light:
        M_kerb.obj(scene, 'Kerbs', clay('Kerbs', 0.26, R), root)
        if M_path.f: M_path.obj(scene, 'Paths', clay('Paths', 0.2, R), root)
        if M_isle.f: M_isle.obj(scene, 'Islands', clay('Islands', 0.18, R), root)
        M_car.obj(scene, 'Street furniture', clay('Street furniture', 0.34, R), root); M_dash.obj(scene, 'Lane marks', clay('Lane marks', 0.5, R), root)
        if M_dark.f: M_dark.obj(scene, 'Dark cars', clay('Dark cars', 0.12, R), root)
        for k, (x, y) in enumerate(trees):
            d = math.hypot(x, y)
            if d < R - 8:
                if not any(inside((x, y), b['ring']) for b in whole if abs(b['ring'][0][0] - x) < 120 and abs(b['ring'][0][1] - y) < 120): tree(M_tree, x, y, ground.h1(x, y), k)
            elif d < 640: cyl(M_plan, x, y, ground.h1(x, y) + 0.25, ground.h1(x, y) + 0.3, 1.5, 8)
        M_tree.obj(scene, 'Trees', clay('Trees', 0.2, R), root, smooth=True)
        if M_pine.f: M_pine.obj(scene, 'Conifers', clay('Conifers', 0.13, R), root)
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
    if aero:
        M_pave, M_strip, M_lines = Mesh(), Mesh(), Mesh(); inside_disc = lambda p: math.hypot(*p) < R - 2; outside = lambda p: R + 4 <= math.hypot(*p) < 900
        aprons = [(tidy(line), []) for kind, line, tags in aero if kind == 'apron' and tidy(line)]
        test = in_shapes(aprons, R) if aprons else None
        if SJ and 'aprons' in SJ:
            sheet = lay_sheet(Mesh(), SJ['aprons'], ground, 0.16, lambda d: T_DONE - 0.1 + 0.3 * d / R)
            if sheet.f: sheet.obj(scene, 'Aprons', clay('Aprons', 0.24, R), root)
        elif test:
            sheet = grid(ground, R + 1.0, 1.5, lambda x, y: (np.hypot(x, y) < R - 0.5) & test(x, y), lift=0.16, born=lambda x, y: T_DONE - 0.1 + 0.3 * np.hypot(x, y) / R)
            if sheet.f: sheet.obj(scene, 'Aprons', clay('Aprons', 0.24, R), root, smooth=True)
        for kind, line, tags in aero:
            if len(line) < 2: continue
            w = number(tags.get('width')) or (45.0 if kind == 'runway' else 18.0); d = dense(line, 4.0)
            if kind in ('runway', 'taxiway'):
                for part in runs(d, inside_disc):
                    M_strip.at(T_DONE - 0.1 + 0.3 * math.hypot(*part[0]) / R); ribbon(M_strip, part, w, ground, 0.2 if kind == 'runway' else 0.18, step=8.0)
                    M_lines.at(T_DONE + 0.1 + 0.3 * math.hypot(*part[0]) / R)
                    if kind == 'runway':                   # dashes down the middle, a line along each edge
                        for x, y, a in along(part, 60.0, 10.0): ribbon(M_lines, [(x, y), (x + math.cos(a) * 30, y + math.sin(a) * 30)], 0.9, ground, 0.27, step=10.0)
                        for side in (-1, 1): ribbon(M_lines, [(x - math.sin(a) * side * (w / 2 - 1.2), y + math.cos(a) * side * (w / 2 - 1.2)) for x, y, a in along(part, 6.0)], 0.6, ground, 0.27, step=10.0)
                    else: ribbon(M_lines, part, 0.45, ground, 0.25, step=8.0)       # the taxiway's yellow line, here light grey
                for part in runs(d, outside):          # beyond the disc: drawn on the map
                    if kind == 'runway':
                        for side in (-1, 1): ribbon(M_plan, [(x - math.sin(a) * side * w / 2, y + math.cos(a) * side * w / 2) for x, y, a in along(part, 10.0)], 0.9, ground, 0.3, step=20.0)
                        for x, y, a in along(part, 60.0, 10.0): ribbon(M_plan, [(x, y), (x + math.cos(a) * 30, y + math.sin(a) * 30)], 0.9, ground, 0.3, step=30.0)
                    else: ribbon(M_plan, part, 0.6, ground, 0.3, step=20.0)
            elif kind == 'apron':
                for part in runs(dense(line + line[:1], 6.0), outside): ribbon(M_plan, part, 0.7, ground, 0.3, step=20.0)
            elif kind == 'helipad':
                c = centroid(line); r = max(6.0, math.sqrt(abs(area(tidy(line) or line)) / math.pi))
                circle = [(c[0] + math.cos(k * math.pi / 24) * (r - 1.5), c[1] + math.sin(k * math.pi / 24) * (r - 1.5)) for k in range(49)]
                into = M_lines if inside_disc(c) else M_plan if outside(c) else None
                if into is None: continue
                into.at(T_DONE + 0.2); ribbon(into, circle, 0.7, ground, 0.27, step=3.0)
                for seg in (((c[0] - 2.5, c[1] - 3.5), (c[0] - 2.5, c[1] + 3.5)), ((c[0] + 2.5, c[1] - 3.5), (c[0] + 2.5, c[1] + 3.5)), ((c[0] - 2.5, c[1]), (c[0] + 2.5, c[1]))): ribbon(into, list(seg), 0.9, ground, 0.27, step=3.0)
        if M_strip.f: M_strip.obj(scene, 'Runways', clay('Runways', 0.06, R), root)
        if M_lines.f: M_lines.obj(scene, 'Runway marks', clay('Runway marks', 0.6, R), root)
    if S.get('planes'):                                # aircraft parked in a row across their apron
        pl = S['planes']; ap = next((tidy(line) for kind, line, tags in aero if kind == 'apron' and tags.get('ref') == pl['apron']), None)
        if ap:
            c = centroid(ap); xs = np.array([p[0] for p in ap]) - c[0]; ys = np.array([p[1] for p in ap]) - c[1]
            ev = np.linalg.eigh(np.cov(np.stack([xs, ys])))[1][:, -1]; axis = math.atan2(ev[1], ev[0])         # the apron's long direction
            M_air = Mesh(); M_air.at(T_BLOCKS + 0.15)
            for k in range(pl['n']):
                off = (k - (pl['n'] - 1) / 2) * pl.get('gap', 33.0); px, py = c[0] + math.cos(axis) * off + pl.get('dx', 0.0), c[1] + math.sin(axis) * off + pl.get('dy', 0.0)
                verts, faces = aircraft(px, py, ground.h1(px, py) + 0.16, axis + math.pi / 2 + pl.get('turn', 0.0)); M_air.add(verts, faces)
            M_air.obj(scene, 'Water bombers', white, root)
            log(f'{pl["n"]} aircraft on apron {pl["apron"]} at ({c[0]:.0f}, {c[1]:.0f}), row along {math.degrees(axis):.0f} degrees')
    moving_plane = None
    if S.get('taxi') and not light:                    # one more, taxiing: its own object, moved along the taxiway on every frame (drive)
        tx = S['taxi']; T_ = Mesh(); T_.at(T_BLOCKS + 0.15); verts, faces = aircraft(0.0, 0.0, 0.0, 0.0); T_.add(verts, faces)
        ob = T_.obj(scene, 'Taxiing', clay('Taxiing', 0.94, R, lit=1.0, sun=to_sun, span=R), root); pts = np.array(tx['path'], float)
        moving_plane = dict(ob=ob, pts=pts, s=np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(pts, axis=0).T))]), s0=tx['s0'], v=tx['v'], start=tx['start'])
    if waters:
        edges = np.array([(x0, y0, x1, y1) for ring, holes in waters for r in [ring] + holes for (x0, y0), (x1, y1) in zip(r, r[1:] + r[:1]) if max(y0, y1) >= -R - 2 and min(y0, y1) <= R + 2 and max(x0, x1) >= -R - 2 and y0 != y1])
        def wet(x, y):                                 # is each point in water? (a ray to the right crosses the shores an odd number of times)
            odd = np.zeros(np.shape(x), bool)
            for x0, y0, x1, y1 in edges: odd ^= ((y0 > y) != (y1 > y)) & (x < x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            return odd
        if SJ and 'water' in SJ:
            sheet = lay_sheet(Mesh(), SJ['water'], ground, 0.22, lambda d: T_DONE - 0.1 + 0.3 * d / R)
            if sheet.f: sheet.obj(scene, 'Water', water('Water', R), root)
        elif len(edges):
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
    M_rim.obj(scene, 'Rim', glow('Rim', PAPER, 0.22, fade=True), root)
    tc = centroid(target['ring']); mark_z = top + 24.0
    # camera
    C = S[VIEW[0]]; az, el = math.radians(C['azimuth']), math.radians(C['elevation']); aim = Vector((tc[0] + C.get('aim_dx', 0.0), tc[1] + C.get('aim_dy', 0.0), C['aim_z'])) * U
    eye = aim + Vector((math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el))) * C['distance'] * U
    cam_data = bpy.data.cameras.new('Camera'); cam_data.lens = C['lens']; cam_data.sensor_width = 36; cam_data.shift_x, cam_data.shift_y = C['shift_x'], C['shift_y']; cam_data.clip_start, cam_data.clip_end = 0.05, 400
    cam = bpy.data.objects.new('Camera', cam_data); scene.collection.objects.link(cam); cam.location = eye; cam.rotation_euler = (aim - eye).to_track_quat('-Z', 'Y').to_euler(); scene.camera = cam
    focus = bpy.data.objects.new('Focus', None); scene.collection.objects.link(focus); focus.location = aim
    cam_data.dof.use_dof = True; cam_data.dof.focus_object = focus; cam_data.dof.aperture_fstop = C['fstop'] * SHARP
    # the mark: a plus in a ring, facing the camera, on a thin line up from the roof
    M_mark = Mesh(); q = (aim - eye).to_track_quat('-Z', 'Y'); rx, ry = q @ Vector((1, 0, 0)), q @ Vector((0, 1, 0)); o = Vector((tc[0], tc[1], mark_z))
    def flat(pts): return [tuple(o + rx * x + ry * y) for x, y in pts]
    for w, h in ((4.6, 0.7), (0.7, 4.6)): M_mark.add(flat([(-w, -h), (w, -h), (w, h), (-w, h)]), [(0, 1, 2, 3)])
    seg = 96; ring = [(math.cos(k * 2 * math.pi / seg) * r, math.sin(k * 2 * math.pi / seg) * r) for r in (8.6, 9.5) for k in range(seg)]
    M_mark.add(flat(ring), [(k, (k + 1) % seg, seg + (k + 1) % seg, seg + k) for k in range(seg)])
    M_mark.add(flat([(-0.22, -9.8), (0.22, -9.8), (0.22, -(mark_z - top) + 1.0), (-0.22, -(mark_z - top) + 1.0)]), [(0, 1, 2, 3)])
    M_mark.obj(scene, 'Mark', mark_light('Mark', FIRE, 2.6, T_DONE + 0.3, tuple(o)), root)
    font = os.path.join(os.path.dirname(os.path.abspath(folder)), 'fonts', TAG['font'])
    if S.get('tag') and os.path.exists(font):          # the coordinates over the mark, facing the camera as the mark does: the latitude and longitude, then the height, each line centred over the mark
        ax, up = rx.normalized(), ry.normalized(); nz = ax.cross(up)
        if nz.dot(eye / U - o) < 0: nz = -nz            # the letters' face toward the camera
        ahead = (aim - eye).normalized(); depth = (o * U - eye).dot(ahead) / U
        size = TAG['px'] * depth / (C['lens'] / 36.0 * 2640)          # as large in the picture as the page's place name (62 px on a 1920 x 1080 screen)
        where, height = S['tag'].split(' · ')
        tv, tf = text_mesh(scene, where + '\n' + height, font, size, size * TAG['depth'], align='CENTER'); half = max(abs(v[0]) for v in tv)
        rule, tick = 0.3 * size, 0.34 * size; x0 = o + up * (9.5 + TAG['gap'] * size / 8 + rule + tick)
        M_tag = Mesh(); M_tag.add([tuple(x0 + ax * x + up * y + nz * z) for x, y, z in tv], tf)
        for k in range(7):                             # a ruler under the lines, ticks at its ends, its middle and between
            tall = tick if k % 3 == 0 else tick * 0.5; box_at = x0 + ax * (-half + 2 * half * k / 6) - up * (rule + tall / 2)
            beam(M_tag, tuple(box_at - up * (tall / 2)), tuple(box_at + up * (tall / 2)), 0.05 * size)
        beam(M_tag, tuple(x0 - ax * half - up * rule), tuple(x0 + ax * half - up * rule), 0.05 * size)
        tag_ob = M_tag.obj(scene, 'Coordinates', tag_light('Coordinates', T_DONE + 0.45, tuple(x0 - ax * (half + 0.5)), tuple(ax), 2 * half + 1.0, tuple(nz)), root); tag_ob.visible_shadow = False
    if not light:
        M_out, M_draw = Mesh(), Mesh(); hull = offset(target['ring'], 5.0); g0 = ground.h1(*tc)
        ribbon(M_out, hull + hull[:1], 0.75, ground, 0.4, step=2.0); M_out.obj(scene, 'Outline', outline_light('Outline', tc, 0.05), root)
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
    moving = traffic(scene, root, SJ['lanes'], R) if (SJ and SJ.get('lanes') and not light) else None
    return dict(root=root, camera=cam, focus=focus, office=office, top=top, target=tc, aim=aim, mark=o * U, plot=Vector((tc[0], tc[1], ground.h1(*tc))) * U, ground=ground, traffic=moving, taxi=moving_plane)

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

LOOP = dict(lead=1.0, build=4.5, stay=1.25, out=1.0)        # 7.75 seconds, 186 frames: frames 1-24 lead, 25-162 the site itself, 163-186 out.
                                                            # Everything stands by 3.3 s on the clock; the mark draws in from 5.25 s: two seconds of the finished site
FLY = 520.0                                                  # metres the camera flies on through the out, and comes in from through the lead
LOOP_BACK = dict(lead=0.5, build=4.5, stay=4.0, back=1.8, rest=0.45)         # one site alone, taken back to the bare map: 270 frames

def animate(scene, info, site, seconds=4.5, fps=24, loop=None):
    """The build-up as a shot: the clock runs, and the camera comes in a little and turns a few degrees. With `loop`
    (see LOOP), the whole cycle instead, on a camera path that closes: out and back once."""
    C = SITES[site][VIEW[0]]; cam, aim = info['camera'], info['aim']; tick = clock_value(); calm, leave = CLOCK['calm'], CLOCK['leave']; info['track'] = track = []; lens = C['lens'] / 36.0
    if loop: seconds = sum(loop.values())
    n = round(seconds * fps); scene.render.fps = fps; scene.frame_start, scene.frame_end = 1, n; el = math.radians(C['elevation'])
    for f in range(0, n + 2):                         # one frame beyond each end too: the blur of the first and last frames needs the motion to go on there
        t = (f - 1) / fps; tick.default_value, calm.default_value, leave.default_value = moment(max(t, 0.0), loop); CLOCK['time'].default_value = t
        ease = lambda x: x * x * (3 - 2 * x); w_in = w_out = 0.0              # how far the map has turned into the travel pattern, in the flight in and the flight out
        if loop and 'out' in loop:
            w_in = 1.0 - ease(min(max(t / loop['lead'], 0.0), 1.0)); w_out = ease(min(max((t - (seconds - loop['out'])) / loop['out'], 0.0), 1.0))
        CLOCK['in'].default_value, CLOCK['out'].default_value = w_in, w_out; w = max(w_in, w_out)
        for number in (tick, calm, leave, CLOCK['time'], CLOCK['in'], CLOCK['out']): number.keyframe_insert('default_value', frame=f)
        u = t / seconds; e = (0.5 - 0.5 * math.cos(2 * math.pi * u)) if loop else u * u * (3 - 2 * u)
        turn, push = (TURN, PUSH) if loop else (3.5, 0.075)
        az = math.radians(C['azimuth'] + turn * (1 - e) - 0.5); dist = C['distance'] * (1 + push * (1 - e))
        el = math.radians(C['elevation'] + (TRAVEL['elevation'] - C['elevation']) * w); dist += (TRAVEL['distance'] * (1 + push) - dist) * w      # at the hand-overs every site's camera stands the same
        az += math.radians(TURN_FLY) * (w_out - w_in)                                     # and it wheels round as it flies
        fly = 0.0                                     # along the ground, the way the camera looks: it comes in over the map, and at the end flies on
        if loop and 'out' in loop:
            if t < loop['lead']: fly = -FLY * (1 - t / loop['lead']) ** 2
            elif t > seconds - loop['out']: fly = FLY * ((t - (seconds - loop['out'])) / loop['out']) ** 2
        at = aim + Vector((-math.sin(az), -math.cos(az), 0.0)) * fly * U
        if TRV and w > 0: at.z += (TRV['in' if w_in > 0 else 'out'][2] * U - at.z) * w        # aimed at the hand-over point's own ground, not at the office's height
        cam.data.shift_y = C['shift_y'] + (TRAVEL['shift_y'] - C['shift_y']) * w; cam.data.keyframe_insert('shift_y', frame=f)
        cam.data.dof.aperture_fstop = (C['fstop'] + (TRAVEL['fstop'] - C['fstop']) * w) * SHARP; cam.data.dof.keyframe_insert('aperture_fstop', frame=f)
        eye = at + Vector((math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el))) * dist * U
        info['focus'].location = at; info['focus'].keyframe_insert('location', frame=f)
        q = (at - eye).to_track_quat('-Z', 'Y'); cam.location = eye; cam.rotation_euler = q.to_euler(); cam.keyframe_insert('location', frame=f); cam.keyframe_insert('rotation_euler', frame=f)
        spots = []                                    # where the mark and the office's plot are in the picture (0-1 from the left, 0-1 from the top; the second in units of the width too)
        for p in (info['mark'], info['plot']):
            v = q.inverted() @ (p - eye); spots.append((round(0.5 + v.x / -v.z * lens - C['shift_x'], 5), round(-(v.y / -v.z * lens - cam.data.shift_y), 5)))
        if 1 <= f <= n: track.append(dict(frame=f, clock=round(tick.default_value, 4), leave=leave.default_value, mark=spots[0], plot=spots[1]))
    drive(info, n, fps, loop); return n

def setup_render(scene, size=(1920, 1080), spp=160, gpu=False, glow_on=True, blur=False):
    scene.render.use_motion_blur = blur; scene.render.motion_blur_shutter = 0.5         # with blur, the flight streaks the map
    scene.render.engine = 'CYCLES'; cy = scene.cycles; cy.device = 'GPU' if gpu else 'CPU'
    cy.samples = spp; cy.use_adaptive_sampling = True; cy.adaptive_threshold = 0.02; cy.use_denoising = True; cy.denoiser = 'OPENIMAGEDENOISE'; cy.denoising_use_gpu = gpu        # the same denoiser, run on the graphics card (it was on the processor)
    cy.max_bounces = 4; cy.diffuse_bounces = 3; cy.glossy_bounces = 0; cy.transmission_bounces = 0; cy.transparent_max_bounces = 1024; scene.render.use_persistent_data = True; cy.caustics_reflective = False; cy.caustics_refractive = False
    cy.pixel_filter_type = 'BLACKMAN_HARRIS'; cy.filter_width = 1.0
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
    out = os.path.abspath(val('--out', '.')); os.makedirs(out, exist_ok=True); size = tuple(int(v) for v in val('--size', '1920x1080').split('x')); VIEW[0] = val('--view', 'cam'); fps = int(val('--fps', '24'))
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
        animate(scene, info, site, fps=fps, loop=LOOP); json.dump(dict(site=site, view=VIEW[0], size=size, fps=fps, loop=LOOP, track=info['track']), open(os.path.join(out, 'track.json'), 'w')); return
    if '--anim' in opt:                                # the whole loop, rendered by Blender frame after frame; frames already there are kept, so a stopped run picks up again
        n = animate(scene, info, site, fps=fps, loop=LOOP); json.dump(dict(site=site, view=VIEW[0], size=size, fps=fps, loop=LOOP, track=info['track']), open(os.path.join(out, 'track.json'), 'w'))
        os.makedirs(os.path.join(out, 'frames'), exist_ok=True); r = scene.render; r.filepath = os.path.join(out, 'frames', 'f_####'); r.use_file_extension = True
        r.image_settings.file_format = 'JPEG'; r.image_settings.quality = 95; r.use_overwrite = False; r.use_placeholder = True
        scene.frame_start, scene.frame_end = int(val('--first', '1')), min(int(val('--last', str(n))), n)
        t0 = time.time(); bpy.ops.render.render(animation=True); print('rendered', scene.frame_end - scene.frame_start + 1, 'frames in', round(time.time() - t0), 's'); return
    if '--frames' in opt:
        n = animate(scene, info, site, fps=fps, loop=LOOP if '--loop' in opt else LOOP_BACK if '--loopback' in opt else None); want = val('--frames', '1-1')
        json.dump(dict(site=site, view=VIEW[0], size=size, fps=fps, loop=LOOP if '--loop' in opt else None, track=info['track']), open(os.path.join(out, 'track.json'), 'w')); a, b = (int(v) for v in want.split('-')) if ',' not in want else (0, 0)
        print(render_frames(scene, out, [int(v) for v in want.split(',')] if ',' in want else range(a, min(b, n) + 1, int(val('--every', '1'))), redo=True))
    elif '--nostill' not in opt: print('rendered in', render_still(scene, os.path.join(out, f'office-{site}.png')), 's')

if __name__ == '__main__' and (bpy.app.background or '--' in sys.argv):
    main(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:])
