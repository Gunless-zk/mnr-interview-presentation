"""The offices' own masses, where one outline in OpenStreetMap stands for blocks of different heights. Each part is the
outline cut by straight lines (worked out from street-level photos and air photos), with its storeys and its roof.
make_office.py reads the result, parts.json beside the site's osm.json, and builds the parts instead of the outline.

    python3 parts.py <offices folder> [site ...]

Needs shapely and numpy; make_office.py is read only for its site table and map reader, as streets.py does."""
import json, math, os, sys, types
from shapely.geometry import Polygon, box
from shapely import affinity

for name in ('bpy', 'mathutils', 'mathutils.geometry'): sys.modules.setdefault(name, types.ModuleType(name))
sys.modules['mathutils'].Vector = object; sys.modules['mathutils.geometry'].tessellate_polygon = None
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import make_office as mo

BIG = 999.0
# each part: storeys (or, as a float, its height in metres), roof ('flat', 'hip', or 'blank': a wall without windows), and its region
# (a part takes what the parts before it have left), a box in a frame turned by `turn` degrees (x along, y across)
PARTS = {
    # Roberta Bondar Place: the long glass block on the northeast, a lower block to the northwest, a low link, and the
    # two-storey curved wing to the south (frame turned 45 degrees: x runs northeast, y northwest)
    # two-storey curved wing to the south (frame turned 45 degrees: x runs northeast, y northwest). The long block's
    # southeast end is a blank brick slab that stands above its glass sides; the south wing has tall floors (about 10 m).
    # The block before the round garden is a frame of thick piers around big windows over an open ground floor; the
    # entrance between it and the curved wing is a glass link with a deep box canopy over the drive; the curved wing
    # stands on a colonnade with one band of windows above. A plain stair and lift tower rises behind the entrance.
    'saultstemarie': dict(turn=-45.0, parts=[(30.0, 'blank', (31, -BIG, 48, -33)), (7, 'flat', (25, -BIG, BIG, BIG), 'curtain'),
                                              (5, 'flat', (-BIG, 23.6, 25, BIG), 'frame'), (22.0, 'blank', (-3.0, 16.8, 6.0, 23.6)), (3, 'flat', (-BIG, 15.5, 25, 23.6)),
                                              (10.0, 'flat', (-BIG, -BIG, 25, 15.5), 'arcade')],
                          extras=[dict(kind='canopy', box=(-20.0, 15.2, -8.0, 24.6), z=(4.5, 6.2), piers=[(-19.3, 15.9), (-19.3, 23.9)], size=1.0)]),
    # the fire centre at Garson: the north half under low metal roofs, one storey; the south half flat, two storeys
    'sudbury': dict(turn=0.0, parts=[(1, 'hip', (-BIG, 2.0, BIG, BIG)), (2, 'flat', (-BIG, -BIG, BIG, 2.0))]),
    # Dryden: a one-storey west wing on the two-storey brick block
    'dryden': dict(turn=0.0, parts=[(1, 'flat', (-BIG, -BIG, -30.0, BIG)), (2, 'flat', (-30.0, -BIG, BIG, BIG))]),
}

def main(folder, sites):
    for site in sites or PARTS:
        S = mo.SITES[site]; spec = PARTS[site]
        solids, whole, *_ = mo.load_osm(os.path.join(folder, site, 'osm.json'), S['lat'], S['lon'])
        target = next(b for b in whole if b['id'] == S.get('target_id') or (S.get('target') and b['name'] == S['target']))
        P = Polygon(target['ring']).buffer(0); Q = affinity.rotate(P, spec['turn'], origin=(0, 0)); out = []; taken = None
        for levels, roof, (x0, y0, x1, y1), *style in spec['parts']:
            region = Q.intersection(box(x0, y0, x1, y1)); region = region if taken is None else region.difference(taken.buffer(0.03, join_style=2))      # a hair's gap: no slivers left as holes
            taken = region if taken is None else taken.union(region)
            piece = affinity.rotate(region, -spec['turn'], origin=(0, 0))
            for g in getattr(piece, 'geoms', [piece]):
                if g.geom_type != 'Polygon' or g.area < 20: continue
                g = g.simplify(0.05)
                out.append(dict(levels=levels if isinstance(levels, int) else max(1, round(levels / mo.LEVEL)), height=None if isinstance(levels, int) else levels, roof=roof, style=(style or [None])[0], ring=[[round(x, 3), round(y, 3)] for x, y in list(g.exterior.coords)[:-1]]))
        back = lambda x, y: tuple(round(v, 3) for v in affinity.rotate(Polygon([(x, y), (x + 0.01, y), (x, y + 0.01)]), -spec['turn'], origin=(0, 0)).exterior.coords[0])
        extras = []
        for ex in spec.get('extras', []):              # pieces outside the outline: the entrance canopy and its piers
            x0, y0, x1, y1 = ex['box']
            extras.append(dict(kind=ex['kind'], ring=[back(x, y) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))], z=ex['z'], piers=[back(x, y) for x, y in ex['piers']], size=ex['size'], angle=round(-math.radians(spec['turn']), 6)))
        json.dump(dict(target=target['id'], parts=out, extras=extras), open(os.path.join(folder, site, 'parts.json'), 'w'))
        print(site, [(p['levels'], p['roof'], len(p['ring'])) for p in out], round(sum(Polygon(p['ring']).area for p in out)), round(P.area))

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2:])
