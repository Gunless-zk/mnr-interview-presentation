"""Builds src/partials/ow-map.svg: Ontario with one dot per Ontario Wood partner (slide "A government brand, run as a product").

Usage: python3 tools/build-ow-map.py <portfolio repo>
Reads two files from the portfolio repo (zikang-portfolio):
  public/assets/work/mnr/ontario-map.bin.gz   base map (Overture Maps / OpenStreetMap, ODbL); layout in scripts/build-ontario-map.py
  src/content/data/woodPartners.ts            the ministry's public partner list (Ontario Data Catalogue), 463 rows
Needs shapely. Colours are written as attributes (not CSS) so the picture survives the PowerPoint export.
"""
import gzip, json, math, re, struct, subprocess, sys
from shapely.geometry import LineString, Polygon

repo = sys.argv[1]
W, H = 664.0, 412.0                      # the picture's size on the slide, in px
LON_W, LON_E, LAT_S, LAT_N = -97.0, -74.0, 41.55, 51.3

buf = gzip.open(f'{repo}/public/assets/work/mnr/ontario-map.bin.gz').read()
assert buf[:4] == b'TOM2'
lon0, lon1, lat0, lat1 = struct.unpack_from('<4f', buf, 4)
gw, gh, n = struct.unpack_from('<3H', buf, 20); o = 26
layers = {}
for _ in range(n):
    lid = buf[o]; count = struct.unpack_from('<I', buf, o + 1)[0]; o += 5
    for i in range(count):
        ln, x, y = struct.unpack_from('<Hhh', buf, o); o += 6
        pts = [(x, y)]
        for k in range(1, ln):
            dx, dy = struct.unpack_from('<bb', buf, o); o += 2
            x += dx; y += dy; pts.append((x, y))
        layers.setdefault(lid & 15 if lid >= 16 else lid, []).append(pts)

gx = lambda lon: (lon - lon0) / (lon1 - lon0) * gw
gy = lambda lat: (lat1 - lat) / (lat1 - lat0) * gh
X0, X1, Y0, Y1 = gx(LON_W), gx(LON_E), gy(LAT_N), gy(LAT_S)
k = min(W / (X1 - X0), H / (Y1 - Y0))
ox, oy = (W - (X1 - X0) * k) / 2, (H - (Y1 - Y0) * k) / 2
px = lambda x, y: (ox + (x - X0) * k, oy + (y - Y0) * k)
tol = 0.55 / k                                           # about half a pixel on the slide

def ring_path(pts, closed):
    g = (Polygon(pts) if closed and len(pts) >= 4 else LineString(pts)).simplify(tol, preserve_topology=False)
    if g.is_empty: return ''
    parts = [g] if g.geom_type in ('Polygon', 'LineString') else list(g.geoms)
    out = []
    for p in parts:
        cs = list(p.exterior.coords) if p.geom_type == 'Polygon' else list(p.coords)
        if p.geom_type == 'Polygon' and p.area * k * k < 6: continue      # specks
        q = [px(x, y) for x, y in cs]
        if all(not (-20 <= a <= W + 20 and -20 <= b <= H + 20) for a, b in q): continue
        d = 'M' + ' '.join(f'{a:.1f},{b:.1f}' for a, b in (q[:-1] if p.geom_type == 'Polygon' else q)) + ('Z' if p.geom_type == 'Polygon' else '')
        out.append(d)
    return ''.join(out)

land = ''.join(ring_path(r, True) for r in layers[11])
# Shores of the Great Lakes only (the layer also holds other large waters, which would read as noise here)
lon_of = lambda x: lon0 + x / gw * (lon1 - lon0)
lat_of = lambda y: lat1 - y / gh * (lat1 - lat0)
def great_lake(r):
    cx, cy = sum(p[0] for p in r) / len(r), sum(p[1] for p in r) / len(r); lo, la = lon_of(cx), lat_of(cy)
    return -92.6 <= lo <= -75.9 and la <= 49.15 and not (lo > -79.4 and la > 46.1) and not (lo < -89.5 and la > 48.6)
tol_land = tol; tol = 1.1 / k
shore = ''.join(ring_path(r, False) for r in layers.get(7, []) if great_lake(r)); tol = tol_land

src = open(f'{repo}/src/content/data/woodPartners.ts', encoding='utf8').read()
i = src.index('export const woodPartners'); a = src.index('= [', i) + 2; b = src.index('\n];', a) + 2
rows = json.loads(subprocess.run(['node', '-e', 'process.stdout.write(JSON.stringify(Function("return "+require("fs").readFileSync(0,"utf8"))()))'], input=src[a:b], capture_output=True, text=True, check=True).stdout)
towns = len({r[2] for r in rows})
pts = sorted((px(gx(r[6]), gy(r[5])) for r in rows), key=lambda p: p[0])   # west to east: the order they appear in

dots = ''.join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.2" style="--i:{j}"/>' for j, (x, y) in enumerate(pts))
svg = (f'<svg class="pm-svg" viewBox="0 0 {W:g} {H:g}" width="{W:g}" height="{H:g}" role="img" '
       f'aria-label="Map of Ontario with one dot for each of the {len(rows)} Ontario Wood partners, in {towns} towns. Most are in southern Ontario, between Windsor and Ottawa; a few dozen are spread across the north.">'
       f'<defs><linearGradient id="pm-north" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#F5F5F3"/><stop offset="1" stop-color="#F5F5F3" stop-opacity="0"/></linearGradient></defs>'
       f'<path class="pm-shore" d="{shore}" fill="none" stroke="#CFCFCA" stroke-width="0.8"/>'
       f'<path class="pm-land" d="{land}" fill="#E4E4E0" fill-rule="evenodd"/>'
       f'<rect x="0" y="0" width="{W:g}" height="64" fill="url(#pm-north)"/>'
       f'<g class="pm-dots" fill="#0B0B0B" fill-opacity="0.46">{dots}</g></svg>')
open('src/partials/ow-map.svg', 'w', encoding='utf8').write(svg)
ref = {name: tuple(round(v, 1) for v in px(gx(lon), gy(lat))) for name, lat, lon in [('Sault Ste. Marie', 46.52, -84.35), ('Toronto', 43.65, -79.38), ('Ottawa', 45.42, -75.70), ('Thunder Bay', 48.38, -89.25), ('Sudbury', 46.49, -81.00), ('Windsor', 42.31, -83.04), ('Kenora', 49.77, -94.49), ('Timmins', 48.48, -81.33)]}
print(f'{len(rows)} partners, {towns} towns; svg {len(svg)/1024:.1f} KB (land {len(land)/1024:.1f}, shore {len(shore)/1024:.1f}); k={k:.4f}')
print(json.dumps(ref))
