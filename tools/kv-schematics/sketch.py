"""Draw slide 9's first step picture, the sketch: a composition rough of the key visual, drawn the way a designer roughs
one on paper. Pencil for the figure's outline and a few inner lines, rays of light behind the head and the ribbons;
grey marker inside the figure; the type roughed in (looped scribble for the Traditional Chinese lines, the English
line lettered by hand); a few notes in red pen. Every stroke is a polyline with a little jitter, so no line is
ruler-straight. It is an illustration made for the deck from the finished graphic, not the working file.
Usage: python3 sketch.py <key visual, 16:9> <out .webp> <fonts folder> [check] [nopen]
Needs numpy, OpenCV, Pillow, Playwright with Chrome. Fonts: Caveat and Kalam (SIL Open Font License)."""
import asyncio, base64, io, os, sys
import numpy as np, cv2
from PIL import Image
from playwright.async_api import async_playwright

SRC, OUT, FONTS = sys.argv[1:4]
W, H, S = 1600, 900, 2                               # drawn at 1600 x 900; the picture is read at half that
rng = np.random.default_rng(11)

kv = cv2.resize(cv2.imread(SRC), (W, H), interpolation=cv2.INTER_AREA)
FLAGS = set(sys.argv[4:])
CHECK = 'check' in FLAGS                                   # draw over the finished graphic, to check the placing
NOPEN = 'nopen' in FLAGS                                   # leave out the red pen (the notes are comments on the canvas instead)

def jit(pts, a):
    return ' '.join(f'{x + rng.normal(0, a):.1f},{y + rng.normal(0, a):.1f}' for x, y in pts)
def smooth(pts, n=10):                                     # Catmull-Rom through the points: a hand's curve, not a polygon
    p = np.array(pts, float); p = np.vstack([p[0], p, p[-1]]); out = []
    for i in range(1, len(p) - 2):
        p0, p1, p2, p3 = p[i - 1], p[i], p[i + 1], p[i + 2]
        for t in np.linspace(0, 1, n, endpoint=False):
            out.append(.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(p[-2]); return np.array(out)
P = []                                                     # pencil: (points, width, opacity)
def line(pts, w=1.8, o=.7, a=.9, twice=True, n=10):
    c = smooth(pts, n); P.append((jit(c, a), w, o))
    if twice: P.append((jit(c + rng.normal(0, 2.4, 2), a * 1.5), w * .6, o * .42))
def ellipse(cx_, cy_, rx, ry, rot, w=1.6, o=.65):
    t = np.linspace(-.3, 2 * np.pi + .25, 40); r = np.radians(rot)
    x, y = rx * np.cos(t), ry * np.sin(t); P.append((jit(np.c_[cx_ + x * np.cos(r) - y * np.sin(r), cy_ + x * np.sin(r) + y * np.cos(r)], .9), w, o))

# the figure, as a construction drawing placed on the finished graphic's figure
hx, hy = 765, 205                                          # the head
ellipse(hx, hy, 36, 46, -8); ellipse(hx + 2, hy + 1, 34, 44, -6, 1, .35)
line([(hx + 7, hy - 50), (hx, hy), (hx - 6, hy + 50)], 1, .4, .5, False)          # construction: the centre of the face
line([(hx - 36, hy - 4), (hx, hy - 6), (hx + 36, hy - 9)], 1, .4, .5, False)      # and the line of the eyes
line([(hx - 32, hy - 38), (hx - 26, hy - 62), (hx - 14, hy - 44), (hx - 2, hy - 76), (hx + 10, hy - 46), (hx + 24, hy - 64), (hx + 30, hy - 38)], 1.7, .72, .6, True, 3)   # crown
for pts in ([(hx + 30, hy - 20), (hx + 85, hy + 10), (hx + 150, hy + 52), (hx + 190, hy + 80)],
            [(hx + 34, hy - 36), (hx + 110, hy - 30), (hx + 175, hy + 2)],
            [(hx + 36, hy + 6), (hx + 90, hy + 50), (hx + 120, hy + 95)],
            [(hx - 34, hy - 10), (hx - 60, hy + 40), (hx - 70, hy + 95)],
            [(hx - 30, hy + 20), (hx - 44, hy + 70)]):
    line(pts, 1.4, .55, .7, False)                                                # hair, blowing right
line([(hx - 14, hy + 44), (hx - 12, hy + 66)], 1.6, .6, .5, False); line([(hx + 14, hy + 42), (hx + 16, hy + 64)], 1.6, .6, .5, False)
line([(690, 296), (735, 276), (770, 270), (815, 266), (858, 272)], 2, .75)          # shoulders
line([(698, 300), (704, 360), (714, 428)], 1.8, .7); line([(842, 292), (826, 360), (808, 428)], 1.8, .7)        # torso
line([(690, 298), (668, 350), (676, 400), (706, 430)], 1.8, .72); line([(856, 280), (846, 340), (812, 396), (772, 430)], 1.8, .72)   # arms
ellipse(738, 434, 38, 17, -4, 1.8, .72)                                              # hands on the hilt
line([(742, 418), (744, 396)], 2.4, .75, .5, False); ellipse(745, 390, 8, 7, 0, 1.6, .7)                          # pommel
line([(730, 452), (712, 505)], 2.4, .75, .6, False); line([(676, 512), (748, 498)], 2.6, .78, .7, True, 3)        # grip and guard
line([(712, 508), (690, 562)], 2, .7, .6, False); line([(722, 510), (702, 562)], 1.2, .5, .6, False)            # blade, into the title
# the cape: open sweeping strokes, as a hand roughs cloth; the hem runs out under the title
LEFT = [(690, 298), (612, 330), (520, 388), (430, 448), (352, 500)]
LHEM = [(352, 500), (420, 516), (500, 548), (572, 584), (640, 614)]
RIGHT = [(858, 272), (958, 300), (1070, 350), (1196, 414), (1334, 470)]
RHEM = [(1334, 470), (1268, 516), (1170, 556), (1066, 588), (958, 616)]
for pts in (LEFT, RIGHT): line(pts, 2.4, .8, 1.0, True, 10)
for pts in (LHEM, RHEM): line(pts, 1.9, .65, 1.0, True, 10)
line([(600, 340), (548, 420), (500, 470)], 1.4, .45, .8, False)                     # a second, exploring line for the left side
for pts in ([(640, 330), (612, 448), (632, 566)], [(990, 326), (1030, 450), (1010, 600)], [(1160, 404), (1186, 486), (1166, 564)], [(900, 296), (924, 420), (910, 604)]):
    line(pts, 1.2, .45, .8, False)                                                    # folds
for a, b in (([(372, 300), (330, 230), (360, 160), (440, 128), (520, 140), (560, 168)], [(392, 306), (352, 236), (380, 172), (450, 146), (520, 156)]),
             ([(880, 300), (990, 268), (1100, 296), (1220, 258), (1350, 272)], [(896, 318), (1004, 292), (1120, 322), (1240, 290), (1352, 296)])):
    line(a, 1.5, .55, .8, False); line(b, 1.1, .4, .8, False)                          # ribbons
for k in range(12):                                                                   # light from behind the head
    a = np.radians(-172 + k * 15 + rng.normal(0, 3)); r0, r1 = 118 + rng.normal(0, 10), 210 + rng.random() * 130
    P.append((jit([(hx + r0 * np.cos(a), hy + r0 * np.sin(a)), (hx + r1 * np.cos(a), hy + r1 * np.sin(a))], 1.4), 1.1, .26))

# frame with overshooting corners, a faint centre line and the line the title hangs from
def stroke(x0, y0, x1, y1, n=9, a=1.4, over=10):
    d = np.array([x1 - x0, y1 - y0], float); u = d / max(1, np.hypot(*d))
    p0 = np.array([x0, y0]) - u * over * rng.random(); p1 = np.array([x1, y1]) + u * over * rng.random()
    return jit([p0 + (p1 - p0) * t for t in np.linspace(0, 1, n)], a)
fx0, fy0, fx1, fy1 = 34, 30, W - 34, H - 30
for a, b, c, d in ((fx0, fy0, fx1, fy0), (fx1, fy0, fx1, fy1), (fx1, fy1, fx0, fy1), (fx0, fy1, fx0, fy0)):
    P.append((stroke(a, b, c, d, 14, 1.3, 22), 2.3, .78)); P.append((stroke(a, b, c, d, 14, 2.2, 14), 1.3, .3))
cx = W / 2
P.append((stroke(cx, 60, cx, 840, 22, .9, 0), 1, .13)); P.append((stroke(70, 556, 1530, 556, 26, 1.1, 0), 1, .11))
# the type, roughed in
def loops(x0, x1, y, r, step):                                                      # handwriting loops: a stand-in for a line of type
    t = np.arange(0, (x1 - x0) / step * 2 * np.pi, .35); rr = r * (1 + .18 * np.sin(t * .37) + rng.normal(0, .05, len(t)))
    return jit(np.c_[x0 + t * step / (2 * np.pi) - rr * .55 * np.sin(t), y - rr * np.cos(t)], .6)
P.append((stroke(cx - 96, 466, cx + 96, 466, 8, 1.1, 6), 2.4, .72))                  # the label, a short line over spaced caps
P.append((stroke(cx - 96, 478, cx + 96, 478, 8, 1.1, 6), 1.2, .4))
for x0, x1 in ((cx - 330, cx + 330),):                                              # the title: a box, hatched, with loops in it
    P.append((stroke(x0, 566, x1, 566, 12, 1.2, 14), 2, .7)); P.append((stroke(x0, 660, x1, 660, 12, 1.2, 14), 2, .7))
    P.append((stroke(x0, 566, x0, 660, 5, 1, 10), 2, .7)); P.append((stroke(x1, 566, x1, 660, 5, 1, 10), 2, .7))
    for k in range(30): x = x0 + 8 + k * 22.5; P.append((stroke(x, 656, x + 36, 570, 4, .9, 3), 1.1, .22))
    P.append((loops(x0 + 34, x1 - 34, 613, 24, 46), 3.2, .8))
P.append((loops(cx - 200, cx + 200, 778, 15, 30), 2.2, .7))                          # the call to action
d0 = (cx - 410, 612)                                                                 # the emblem left of the title
P.append((jit([(d0[0], d0[1] - 64), (d0[0] + 56, d0[1]), (d0[0], d0[1] + 64), (d0[0] - 56, d0[1]), (d0[0] + 3, d0[1] - 66)], 2), 2.2, .7))
P.append((jit([(d0[0], d0[1] - 34), (d0[0] + 30, d0[1]), (d0[0], d0[1] + 34), (d0[0] - 30, d0[1]), (d0[0] + 3, d0[1] - 36)], 1.4), 1.5, .5))
for k, (a, b, c, d) in enumerate(((70, 66, 220, 66), (220, 66, 220, 122), (220, 122, 70, 122), (70, 122, 70, 66))):   # logo
    P.append((stroke(a, b, c, d, 6, 1, 6), 1.8, .6))
PENCIL = ''.join(f'<polyline points="{p}" stroke-width="{w}" opacity="{o}"/>' for p, w, o in P)

# grey marker: only the darks, the cape's lining and the breastplate, in streaks that run one way
k = np.zeros((41, 41), np.float32); cv2.line(k, (0, 30), (40, 10), 1, 2); k /= k.sum()
streak = cv2.filter2D(rng.random((H, W)).astype(np.float32), -1, k); streak = (streak - streak.min()) / np.ptp(streak)
def area(poly):
    m = np.zeros((H, W), np.float32); cv2.fillPoly(m, [np.int32(smooth(poly, 8))], 1); return m
dark = np.maximum(area([(686, 304), (640, 330), (606, 376), (604, 446), (628, 520), (662, 552), (690, 470), (700, 380)]),   # the dark lining of the cape, left
                  area([(720, 300), (820, 296), (806, 350), (730, 352)]))                                                    # and the breastplate
def edge(m): return (cv2.GaussianBlur(m, (0, 0), 3) > .5 + .3 * (streak - .5)).astype(np.float32)
mk = edge(dark) * (.24 + .14 * streak)
mk[int(.63 * H):] = 0                                                                  # stops where the title begins
def png(a, rgb):
    im = np.zeros((H, W, 4), np.uint8); im[..., :3] = rgb; im[..., 3] = (np.clip(a, 0, 1) * 255).astype(np.uint8)
    b = io.BytesIO(); Image.fromarray(im, 'RGBA').save(b, 'PNG', optimize=True); return 'data:image/png;base64,' + base64.b64encode(b.getvalue()).decode()
MARK = png(mk, (74, 74, 78))
noise = cv2.GaussianBlur(rng.normal(0, 1, (H, W)).astype(np.float32), (0, 0), .6) * 4 + cv2.GaussianBlur(rng.normal(0, 1, (H, W)).astype(np.float32), (0, 0), 24) * 12
paper = np.clip(np.stack([243 + noise, 240 + noise, 233 + noise], -1), 0, 255).astype(np.uint8)
b = io.BytesIO(); Image.fromarray(paper, 'RGB').save(b, 'JPEG', quality=92); PAPER = 'data:image/jpeg;base64,' + base64.b64encode(b.getvalue()).decode()
def font(name): return 'data:font/woff2;base64,' + base64.b64encode(open(os.path.join(FONTS, name), 'rb').read()).decode()

# red pen: a ring round the face, three arrows, four notes
def arrow(pts):
    (x1, y1), (x2, y2) = pts[-2], pts[-1]; a = np.arctan2(y2 - y1, x2 - x1)
    h = [(x2 - 20 * np.cos(a + s * .5), y2 - 20 * np.sin(a + s * .5)) for s in (-1, 1)]
    return f'<polyline points="{jit(pts, 1.3)}"/><polyline points="{h[0][0]:.1f},{h[0][1]:.1f} {x2:.1f},{y2:.1f} {h[1][0]:.1f},{h[1][1]:.1f}"/>'
fx, fy = hx, hy
ring = jit([(fx + 70 * np.cos(t), fy + 86 * np.sin(t)) for t in np.linspace(-.5, 2 * np.pi + .15, 28)], 2.2)
PEN = (f'<polyline points="{ring}"/>' + arrow([(1006, 196), (930, 202), (fx + 80, fy)])
       + arrow([(1172, 640), (1158, 628), (1142, 614)]) + arrow([(318, 352), (344, 410), (372, 452)]))
NOTES = [(1012, 192, 'keep the face clear', -3), (1012, 112, 'warm, backlit?', -4),
         (1180, 610, 'title low,', -2), (1180, 648, 'centred,', -2), (1180, 686, '3 tiers', -2), (262, 334, 'cape frames the type', 4)]
TEXT = ''.join(f'<text x="{x}" y="{y}" transform="rotate({r} {x} {y})">{s}</text>' for x, y, s, r in NOTES)

CHECK_IMG = ''
if CHECK:
    b = io.BytesIO(); Image.fromarray(cv2.cvtColor(kv, cv2.COLOR_BGR2RGB)).save(b, 'JPEG', quality=80)
    CHECK_IMG = '<img style="opacity:.45;mix-blend-mode:normal" src="data:image/jpeg;base64,' + base64.b64encode(b.getvalue()).decode() + '">'
HTML = f"""<!DOCTYPE html><meta charset="utf-8"><style>
@font-face{{font-family:Pen;src:url({font('caveat-latin-600-normal.woff2')}) format('woff2')}}
@font-face{{font-family:Letter;src:url({font('kalam-latin-700-normal.woff2')}) format('woff2')}}
*{{margin:0}}html,body{{width:{W}px;height:{H}px;overflow:hidden}}
body{{position:relative;background:url({PAPER})}}
img,svg{{position:absolute;inset:0;width:{W}px;height:{H}px}} img{{mix-blend-mode:multiply}}
.lt{{font:700 50px Letter;fill:#34332f;letter-spacing:.05em;opacity:.82}}
.sm{{font:700 21px Letter;fill:#34332f;letter-spacing:.42em;opacity:.7}}
.pc{{font:600 32px Pen;fill:#3c3b38;opacity:.75}}
.pen text{{font:600 42px Pen;fill:#D2421A;stroke:none}}
</style>
{CHECK_IMG}<img src="{MARK}">
<svg viewBox="0 0 {W} {H}"><defs>
<filter id="pencil" x="-2%" y="-2%" width="104%" height="104%"><feTurbulence type="fractalNoise" baseFrequency="1.15" numOctaves="1" seed="3" result="n"/><feColorMatrix in="n" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 -1.4 1.3" result="g"/><feComposite in="SourceGraphic" in2="g" operator="in"/></filter>
<filter id="wob"><feTurbulence type="fractalNoise" baseFrequency=".035" numOctaves="2" seed="5"/><feDisplacementMap in="SourceGraphic" scale="3"/></filter></defs>
<g fill="none" stroke="#2f2e2b" stroke-linecap="round" stroke-linejoin="round" filter="url(#pencil)">{PENCIL}
<text class="sm" x="{cx}" y="512" text-anchor="middle" transform="rotate(-.6 {cx} 512)">SIDESTORY</text>
<text class="lt" x="{cx + 12}" y="722" text-anchor="middle" transform="rotate(-1.1 {cx} 722)">A GRAND OVERTURE</text>
<text class="pc" x="70" y="852" transform="rotate(-1 70 852)">rough · v2</text></g>
{'' if NOPEN else '<!--pen-->'}<g class="pen" style="display:{'none' if NOPEN else 'inline'}" fill="none" stroke="#D2421A" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round" opacity=".92" filter="url(#wob)">{PEN}{TEXT}</g>
</svg>"""

async def main():
    async with async_playwright() as p:
        br = await p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--no-sandbox'])
        page = await (await br.new_context(viewport={'width': W, 'height': H})).new_page()
        await page.set_content(HTML); await page.wait_for_timeout(700)
        im = Image.open(io.BytesIO(await page.screenshot(type='png'))).convert('RGB'); await br.close()
    im.save(OUT, quality=84, method=6); print(OUT, im.size, 'pencil strokes', len(P))
asyncio.run(main())
