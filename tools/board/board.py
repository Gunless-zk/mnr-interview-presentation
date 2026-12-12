"""Draws the campus career board behind the printed poster (slide: FireRanger poster, on the board).
Everything is drawn here: cork, frame, light, and the neighbouring notices (abstract, no real names or logos).
The poster itself is not in this picture; the slide lays it on top.  python3 tools/board/board.py <out.jpg>"""
import sys, cv2, numpy as np
W, H = 2336, 1108          # the panel, 1168 x 554, at 2x
rng = np.random.default_rng(11)
def noise(sig):
    n = cv2.GaussianBlur(rng.random((H, W), dtype=np.float32), (0, 0), sig)
    return (n - n.min()) / (n.max() - n.min())
# cork: warm base, large tone drift, mottling, fine dark and light granules
base = np.empty((H, W, 3), np.float32); base[:] = (104, 150, 190)           # BGR
tone = (noise(90) - .5) * 26 + (noise(14) - .5) * 30 + (noise(4) - .5) * 34
g = noise(1.3); dark = np.clip((.46 - g) * 16, 0, 1); lite = np.clip((g - .56) * 14, 0, 1)
cork = base + tone[..., None] * np.array([.8, 1, 1.05], np.float32) - dark[..., None] * np.array([30, 38, 42], np.float32) + lite[..., None] * np.array([20, 24, 24], np.float32)
img = np.clip(cork, 0, 255)

def paper(w, h, col, kind):
    p = np.empty((h, w, 3), np.float32); p[:] = col
    p += (cv2.GaussianBlur(rng.random((h, w), dtype=np.float32), (0, 0), 30)[..., None] - .5) * 10       # uneven paper
    m = int(w * .09); ink = np.array(col, np.float32) * .28
    if kind == 'photo':
        hb = int(h * .42); c1 = np.array(rng.uniform(70, 170, 3), np.float32)
        grad = np.linspace(0, 1, hb, dtype=np.float32)[:, None, None]
        p[m:m + hb, m:w - m] = c1 * (1 - grad * .45) + 30 * grad
        y = m + hb + int(h * .05)
    elif kind == 'band':
        hb = int(h * .2); p[:hb] = np.array(rng.uniform(60, 150, 3), np.float32); y = hb + int(h * .06)
    else: y = m + int(h * .02)
    p[y:y + int(h * .035), m:int(w * rng.uniform(.6, .88))] = ink; y += int(h * .075)       # a heading
    while y < h - m - (int(h * .16) if kind == 'tabs' else 0):
        p[y:y + max(3, int(h * .011)), m:int(w * rng.uniform(.55, .9))] = np.array(col, np.float32) * .62; y += int(h * .04)
    if kind == 'tabs':
        ty = h - int(h * .15); n = 8
        for k in range(1, n): cv2.line(p, (k * w // n, ty), (k * w // n, h), tuple(float(v) for v in np.array(col) * .55), 2)
        cv2.line(p, (0, ty), (w, ty), tuple(float(v) for v in np.array(col) * .55), 2)
    return p

def place(p, cx, cy, deg, pin=(60, 60, 200)):
    global img
    h, w = p.shape[:2]; d = int(np.hypot(w, h)) + 40
    can = np.zeros((d, d, 4), np.float32); y0, x0 = (d - h) // 2, (d - w) // 2
    can[y0:y0 + h, x0:x0 + w, :3] = p; can[y0:y0 + h, x0:x0 + w, 3] = 1
    M = cv2.getRotationMatrix2D((d / 2, d / 2), deg, 1); can = cv2.warpAffine(can, M, (d, d), flags=cv2.INTER_LINEAR)
    X, Y = int(cx - d / 2), int(cy - d / 2); xa, ya, xb, yb = max(0, X), max(0, Y), min(W, X + d), min(H, Y + d)
    sub = can[ya - Y:yb - Y, xa - X:xb - X]; a = sub[..., 3]
    sh = cv2.GaussianBlur(np.roll(np.roll(a, 14, 0), 6, 1), (0, 0), 12) * .42 + cv2.GaussianBlur(np.roll(a, 4, 0), (0, 0), 3) * .3
    reg = img[ya:yb, xa:xb]; reg *= (1 - np.clip(sh, 0, .7))[..., None]
    reg[:] = reg * (1 - a[..., None]) + sub[..., :3] * a[..., None]
    # a push pin at the top, with its shadow
    t = np.deg2rad(-deg); px, py = int(cx + (-(h / 2) + h * .06) * -np.sin(t)), int(cy + (-(h / 2) + h * .06) * np.cos(t))
    m = np.zeros((H, W), np.float32); cv2.circle(m, (px + 6, py + 10), 14, 1, -1, cv2.LINE_AA)
    ys, ye, xs, xe = max(0, py - 60), min(H, py + 70), max(0, px - 60), min(W, px + 70)
    img[ys:ye, xs:xe] *= (1 - cv2.GaussianBlur(m[ys:ye, xs:xe], (0, 0), 5) * .55)[..., None]
    cv2.circle(img, (px, py), 13, pin, -1, cv2.LINE_AA); cv2.circle(img, (px - 4, py - 4), 4, tuple(min(255, c + 110) for c in pin), -1, cv2.LINE_AA)

P = [  # w, h, paper colour (BGR), kind, cx, cy, angle, pin
    (420, 544, (238, 240, 240), 'photo', 300, 330, 3.2, (70, 70, 200)), (360, 466, (190, 226, 240), 'tabs', 215, 820, -4.0, (60, 160, 60)),
    (330, 430, (236, 222, 205), 'band', 690, 300, -2.2, (200, 120, 50)), (400, 300, (232, 236, 238), 'text', 640, 800, 2.6, (70, 70, 200)),
    (420, 544, (232, 232, 228), 'band', 1810, 330, -2.8, (40, 170, 220)), (340, 440, (205, 235, 214), 'text', 2120, 760, 3.6, (70, 70, 200)),
    (380, 290, (240, 240, 240), 'photo', 1700, 860, -3.0, (200, 120, 50)), (250, 250, (150, 225, 245), 'note', 2140, 250, 5.0, (60, 60, 60)),
    (250, 250, (190, 190, 245), 'note', 500, 640, -6.0, (60, 60, 60)), (300, 390, (240, 238, 232), 'text', 60, 420, 2.0, (40, 170, 220)),
]
for w, h, col, kind, cx, cy, deg, pin in P: place(paper(w, h, col, kind), cx, cy, deg, pin)
img = cv2.GaussianBlur(img, (0, 0), 1.1)                                    # the neighbours sit back a little
# light from above, darker corners
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32); v = 1 - (((xx - W / 2) / (W * .78)) ** 2 + ((yy - H * .42) / (H * .95)) ** 2) * .55
img *= np.clip(v, .55, 1.05)[..., None]
# an aluminium frame, and the shadow it throws on the cork
f = 26; fr = np.empty((H, W, 3), np.float32); fr[:] = (176, 178, 180); fr += (noise(2)[..., None] - .5) * 10
inner = np.zeros((H, W), np.float32); inner[f:H - f, f:W - f] = 1
edge = cv2.GaussianBlur(1 - inner, (0, 0), 16); img *= (1 - np.clip(edge * .75, 0, .6) * inner)[..., None]
img = img * inner[..., None] + fr * (1 - inner[..., None])
cv2.rectangle(img, (f, f), (W - f, H - f), (96, 98, 100), 2, cv2.LINE_AA); cv2.rectangle(img, (1, 1), (W - 2, H - 2), (215, 217, 219), 3, cv2.LINE_AA)
cv2.imwrite(sys.argv[1], np.clip(img, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 84])
