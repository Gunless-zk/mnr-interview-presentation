"""The streets of each office's model, worked out from OpenStreetMap ahead of Blender: one clean sheet of road with its
junctions merged, raised pavements with kerbs, islands inside loops, and the paint (centre lines, lane lines, zebra
crossings at junctions). make_office.py reads the result, streets.json beside the site's osm.json, and lays it on the
ground there; without the file it draws streets the old way, as ribbons.

    python3 streets.py <offices folder> [site ...]

Needs shapely (2.1 or later) and numpy. Blender itself is not needed: make_office.py is read only for its site table and
its map reader, with stand-ins for Blender's modules."""
import json, math, os, sys, types
import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon, MultiPolygon, GeometryCollection
from shapely.ops import unary_union, polygonize, linemerge

for name in ('bpy', 'mathutils', 'mathutils.geometry'): sys.modules.setdefault(name, types.ModuleType(name))
sys.modules['mathutils'].Vector = object; sys.modules['mathutils.geometry'].tessellate_polygon = None
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import make_office as mo

WALK = dict(trunk=2.6, primary=2.6, secondary=2.4, tertiary=2.2, residential=1.8, unclassified=1.8, living_street=1.6,
            trunk_link=1.8, primary_link=1.8, secondary_link=1.8, tertiary_link=1.8)          # pavement width beside each kind of street
FOOT = dict(footway=1.1, path=1.0, cycleway=1.2, steps=1.2, pedestrian=3.0)                   # half widths of the paths
NO_WALKS = {'sudbury'}                                 # the airport: no pavements unless the data has them
WOODS = dict(saultstemarie=0.12, sudbury=0.6, dryden=0.16, peterborough=0.08, toronto=0.0)   # how much open ground is planted
STREET_TREES = {'saultstemarie', 'peterborough', 'toronto', 'dryden'}
CELL = 4.0                                             # sheets are cut into cells this size, so they follow the ground

def polys(g):
    if g is None or g.is_empty: return []
    if isinstance(g, Polygon): return [g]
    if isinstance(g, (MultiPolygon, GeometryCollection)): return [p for q in g.geoms for p in polys(q)]
    return []

def pieces(geom, R):
    """The shape inside the disc, cut into cells and each cell into triangles: [(verts, tris), ...]."""
    geom = geom.intersection(Point(0, 0).buffer(R, quad_segs=64))
    if geom.is_empty: return []
    x0, y0, x1, y1 = geom.bounds; xs = np.arange(math.floor(x0 / CELL) * CELL, x1, CELL); ys = np.arange(math.floor(y0 / CELL) * CELL, y1, CELL)
    gx, gy = np.meshgrid(xs, ys); cells = shapely.box(gx.ravel(), gy.ravel(), gx.ravel() + CELL, gy.ravel() + CELL)
    shapely.prepare(geom); cells = cells[shapely.intersects(geom, cells)]
    out = []
    for part in shapely.intersection(cells, geom):
        for p in polys(part):
            if p.area < 0.02: continue
            tri = shapely.constrained_delaunay_triangles(p); index, verts, tris = {}, [], []
            for t in getattr(tri, 'geoms', []):
                face = []
                for x, y in list(t.exterior.coords)[:3]:
                    k = (round(x, 3), round(y, 3))
                    if k not in index: index[k] = len(verts); verts.append([round(x, 3), round(y, 3)])
                    face.append(index[k])
                if len(set(face)) == 3: tris.append(face)
            if tris: out.append([verts, tris])
    return out

def rings(geom, R, step=2.0):
    """The outlines of a shape inside the disc, each a closed list of points no more than `step` apart."""
    out = []
    for p in polys(geom.intersection(Point(0, 0).buffer(R, quad_segs=64))):
        for r in [p.exterior] + list(p.interiors):
            line = shapely.segmentize(r, step); out.append([[round(x, 3), round(y, 3)] for x, y in list(line.coords)[:-1]])
    return out

def along(line, d):
    """The point and direction `d` metres along a LineString."""
    p = line.interpolate(d); q = line.interpolate(min(d + 0.5, line.length)); r = line.interpolate(max(d - 0.5, 0.0))
    return (p.x, p.y), math.atan2(q.y - r.y, q.x - r.x)

def bar(cx, cy, ang, length, width):
    c, s = math.cos(ang), math.sin(ang); hl, hw = length / 2, width / 2
    return Polygon([(cx - c * hl + s * hw, cy - s * hl - c * hw), (cx + c * hl + s * hw, cy + s * hl - c * hw), (cx + c * hl - s * hw, cy + s * hl + c * hw), (cx - c * hl - s * hw, cy - s * hl + c * hw)])

def site_streets(folder, site):
    S = mo.SITES[site]; R = S['far'].get('radius', S['radius']) - 1.5
    solids, whole, roads, trees, parks, waters, aero = mo.load_osm(os.path.join(folder, 'osm.json'), S['lat'], S['lon'])
    reach = Point(0, 0).buffer(R + 40); keep = []
    for kind, line, tags in roads:
        if tags.get('tunnel') == 'yes' or tags.get('indoor') == 'yes' or mo.number(tags.get('layer', 0)) not in (None, 0.0) or len(line) < 2: continue
        ls = LineString(line)
        if ls.length < 0.5 or not ls.intersects(reach): continue
        keep.append((kind, ls, tags))
    streets = [(k, ls, t, mo.ROAD_WIDTH[k]) for k, ls, t in keep if k in mo.ROAD_WIDTH and k != 'pedestrian']
    road = unary_union([ls.buffer(w / 2, quad_segs=8) for k, ls, t, w in streets])
    walks = []
    for k, ls, t, w in streets:
        if k not in WALK: continue
        side = t.get('sidewalk', t.get('sidewalk:both', ''))
        if side in ('no', 'none', 'separate') or (not side and site in NO_WALKS): continue
        out = w / 2 + WALK[k]
        if side == 'left': walks.append(ls.buffer(out, single_sided=True))
        elif side == 'right': walks.append(ls.buffer(-out, single_sided=True))
        else: walks.append(ls.buffer(out, quad_segs=8))
    for k, ls, t in keep:
        if k in FOOT and t.get('footway') != 'crossing': walks.append(ls.buffer(mo.number(t.get('width')) / 2 if k == 'pedestrian' and mo.number(t.get('width')) else FOOT[k], quad_segs=6))
    # loops: a street that closes on itself round a small, round space (a turning circle, a drop-off loop) leaves an island
    islands = []
    for face in polygonize(unary_union([ls for k, ls, t, w in streets])):
        a, per = face.area, face.length
        if 60 < a < 4000 and 4 * math.pi * a / per ** 2 > 0.84:
            w = max((w for k, ls, t, w in streets if ls.distance(face.exterior) < 1.0), default=8.0)
            isle = face.buffer(-w / 2 - 0.4).difference(road)
            if isle.area > 20: islands.append(isle)
    island = unary_union(islands) if islands else GeometryCollection()
    walk = unary_union(walks).difference(road.buffer(0.05)).difference(island) if walks else GeometryCollection()
    walk = walk.buffer(-0.1).buffer(0.1)              # no slivers
    # paint: where streets meet, the centre lines stop and zebras cross each arm
    main = [(k, ls, t, w) for k, ls, t, w in streets if k != 'service']
    ends = {}
    for i, (k, ls, t, w) in enumerate(main):
        for x, y in ls.coords: ends.setdefault((round(x, 2), round(y, 2)), set()).add(i)
    nodes = {}
    for key, ids in ends.items():
        arms = 0
        for i in ids:
            cs = list(main[i][1].coords); at = [j for j, c in enumerate(cs) if (round(c[0], 2), round(c[1], 2)) == key]
            arms += sum((j > 0) + (j < len(cs) - 1) for j in at)
        if arms >= 3: nodes[key] = max(main[i][3] for i in ids) / 2 + 2.5
    paint = []
    for k, ls, t, w in main:
        if w < 8 or t.get('junction') in ('roundabout', 'circular'): continue
        L = ls.length; stops = []
        for j, c in enumerate(ls.coords):
            r = nodes.get((round(c[0], 2), round(c[1], 2)))
            if r: stops.append((ls.project(Point(c)), r))
        clear = lambda d: 0.5 < d < L - 0.5 and all(abs(d - s) > r for s, r in stops)
        oneway = t.get('oneway') in ('yes', '1', '-1'); lanes = int(mo.number(t.get('lanes')) or (4 if w >= 13 else 2))
        if w >= 12 and not oneway:                     # a double line down the middle, lane lines either side on four lanes
            d = 0.0
            while d < L:
                (x, y), a = along(ls, d)
                if clear(d):
                    for off in (-0.2, 0.2): paint.append(bar(x - math.sin(a) * off, y + math.cos(a) * off, a, 2.05, 0.14))
                    if lanes >= 4 and (d % 9.0) < 3.0:
                        for off in (-w / 4, w / 4): paint.append(bar(x - math.sin(a) * off, y + math.cos(a) * off, a, 2.05, 0.14))
                d += 2.0
        else:                                          # a dashed line: three metres on, six off
            d = 2.0
            while d < L:
                (x, y), a = along(ls, d)
                if clear(d):
                    if oneway and lanes >= 2:
                        for n in range(1, lanes): off = -w / 2 + w * n / lanes; paint.append(bar(x - math.sin(a) * off, y + math.cos(a) * off, a, 3.0, 0.14))
                    elif not oneway: paint.append(bar(x, y, a, 3.0, 0.14))
                d += 9.0
        for s, r in stops:                             # a zebra across this arm, just outside the junction
            for d in (s - r - 1.8, s + r + 1.8):
                if not 2.0 < d < L - 2.0: continue
                (x, y), a = along(ls, d); n = int((w - 1.0) / 1.1)
                for b in range(n):
                    off = -(n - 1) * 1.1 / 2 + b * 1.1; paint.append(bar(x - math.sin(a) * off, y + math.cos(a) * off, a, 3.0, 0.55))
    paint = unary_union(paint).intersection(road.buffer(-0.3)) if paint else GeometryCollection()
    # trees beyond the ones in the data: down the pavements, in the parks, and scattered over open ground (woods at the airport)
    rng = np.random.default_rng(sum(map(ord, site)))          # the same trees on every run
    built = unary_union([Polygon(b['ring']).buffer(4.0) for b in solids if Polygon(b['ring']).is_valid] + [Polygon(b['ring']).buffer(15.0) for b in whole if b['id'] == S.get('target_id') or (S.get('target') and b['name'] == S.get('target'))])
    blocked = [built, road.buffer(3.0), walk.buffer(0.5), island.buffer(0.5)] + [Polygon(r).buffer(1.5) for r in mo.LOTS if len(r) > 2]
    for kind, line, tags in aero:
        if len(line) < 2: continue
        w = mo.number(tags.get('width')) or (45.0 if kind == 'runway' else 18.0)
        blocked.append(LineString(line).buffer(w / 2 + (60.0 if kind == 'runway' else 25.0)) if kind in ('runway', 'taxiway') else Polygon(line).buffer(20.0) if len(line) > 2 else GeometryCollection())
    water = unary_union([shapely.make_valid(Polygon(ring, holes)) for ring, holes in waters]) if waters else GeometryCollection()
    lots = unary_union([shapely.make_valid(Polygon(r)) for r in mo.LOTS if len(r) > 2]) if mo.LOTS else GeometryCollection()
    aprons = unary_union([shapely.make_valid(Polygon(line)) for kind, line, tags in aero if kind == 'apron' and len(line) > 2]) if aero else GeometryCollection()
    blocked.append(water.buffer(2.0))
    blocked = unary_union([b for b in blocked if not b.is_empty]); shapely.prepare(blocked)
    have = [Point(t) for t in trees]; near_have = unary_union([p.buffer(4.0) for p in have]) if have else GeometryCollection(); shapely.prepare(near_have)
    extra = []
    if site in STREET_TREES:                           # a row down each pavement, a tree every ten metres or so
        for k, ls, t, w in streets:
            if k not in WALK or t.get('sidewalk') in ('no', 'none', 'separate') or (not t.get('sidewalk') and site in NO_WALKS): continue
            for side in (-1, 1):
                off = ls.offset_curve(side * (w / 2 + WALK[k] - 0.7))
                if off.is_empty or off.length < 6: continue
                for d in np.arange(4.0, off.length, 10.0):
                    p = off.interpolate(d)
                    if rng.random() < 0.7 and walk.contains(p) and not built.contains(p) and not near_have.contains(p) and all(p.distance(Point(n)) > r + 4 for n, r in nodes.items()) and not road.buffer(0.6).contains(p): extra.append((p.x, p.y))
    disc = Point(0, 0).buffer(R - 6.0); parks_g = unary_union([Polygon(r) for r in parks if len(r) > 2]).intersection(disc) if parks else GeometryCollection()
    for x in np.arange(-R, R, 8.0):                    # open ground: a jittered grid, planted at the site's rate (the parks at least half)
        for y in np.arange(-R, R, 8.0):
            p = Point(x + rng.uniform(-3.2, 3.2), y + rng.uniform(-3.2, 3.2)); u = rng.random()
            if not disc.contains(p): continue
            rate = max(WOODS[site], 0.5 if parks_g.contains(p) else 0.0)
            if u < rate and not blocked.contains(p) and not near_have.contains(p): extra.append((p.x, p.y))
    # traffic: each street's ways merged end to end (by name), each lane offset to its side of the road, cut to the disc
    lanes, disc_in = [], Point(0, 0).buffer(R - 3.0, quad_segs=64); groups = {}
    for k, ls, t, w in main:
        if w < 7 or t.get('junction') in ('roundabout', 'circular') or t.get('access') in ('no', 'private'): continue
        key = (t.get('name') or f'#{id(ls)}', t.get('oneway') in ('yes', '1', '-1'), w); groups.setdefault(key, []).append(LineString(list(ls.coords)[::-1]) if t.get('oneway') == '-1' else ls)
    for (name, oneway, w), lines in groups.items():
        merged = linemerge(lines) if len(lines) > 1 else lines[0]
        for line in getattr(merged, 'geoms', [merged]):
            n = (3 if w >= 13 else 2) if oneway else (2 if w >= 12 else 1)
            if oneway: offs = [(-w / 2 + w * (i + 0.5) / n, False) for i in range(n)]
            else: offs = [(-(w / 2) * (i + 0.5) / n, False) for i in range(n)] + [(-(w / 2) * (i + 0.5) / n, True) for i in range(n)]
            for off, back in offs:                      # driving on the right: a lane lies to the right of the way it runs
                base = LineString(list(line.coords)[::-1]) if back else line
                lane = base.offset_curve(off) if abs(off) > 0.01 else base
                for part in getattr(lane.intersection(disc_in), 'geoms', [lane.intersection(disc_in)]):
                    if isinstance(part, LineString) and part.length > 25: lanes.append(dict(pts=[[round(x, 2), round(y, 2)] for x, y in shapely.segmentize(part, 3.0).coords], v=round(8.5 + 3.5 * rng.random(), 2), big=w >= 10))
    out = dict(R=R, lanes=lanes, lots=pieces(lots, R), aprons=pieces(aprons, R), water=pieces(water, R), road=pieces(road, R), trees=[[round(x, 2), round(y, 2)] for x, y in extra], walk=pieces(walk, R), island=pieces(island, R), paint=pieces(paint, R),
               walk_edges=rings(walk, R), island_edges=rings(island, R),
               islands=[[[round(x, 2), round(y, 2)] for x, y in list(p.exterior.coords)[:-1]] for p in polys(island)])
    json.dump(out, open(os.path.join(folder, 'streets.json'), 'w'), separators=(',', ':'))
    n = lambda key: sum(len(t) for v, t in out[key])
    print(f'{site}: {len(lanes)} lanes ({sum(LineString(l["pts"]).length for l in lanes):.0f} m), {len(extra)} more trees, road {n("road")} triangles, pavement {n("walk")}, islands {len(out["islands"])} ({n("island")}), paint {n("paint")}, {len(nodes)} junctions, '
          f'{os.path.getsize(os.path.join(folder, "streets.json")) // 1024} KB')

if __name__ == '__main__':
    base = sys.argv[1]
    for site in sys.argv[2:] or list(mo.SITES): site_streets(os.path.join(base, site), site)
