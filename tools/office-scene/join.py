"""Join the office clips of several sites into one film that loops.

Each site was rendered by make_office.py (--view close --loop --blur) as 240 frames: a lead (frames 1-24) in which the
camera comes in fast over the bare map and stops over the office's plot; the site itself (25-216: it builds, it stays, and
at the end its mark draws in to a point of light); and an out (217-240) in which the camera flies on over the town, faster
and faster, so the buildings pass out of the picture. The film shows each site's own frames and, between two sites, the
first one's out followed by the second one's lead: the two meet at full speed, where the picture is all streaks, and a few
frames of cross-fade make them one flight.

The point of light is drawn here. It comes up over the mark as the mark draws in, stays ahead of the camera through the
flight with a tail behind it, and comes down on the next office's plot, where a ring opens and the building begins.

    python3 join.py <out folder> <site folder> [<site folder> ...]

A site folder holds frames/f_0001.jpg (or .png) ... and the track.json that make_office.py wrote beside them. With one
site, the film flies from it to itself. Writes <out folder>/frames/f_0001.jpg ... and film.json (which frames belong to
which site, for a page that names the place). Needs numpy and OpenCV.
"""
import os, sys, json, math
import numpy as np, cv2

FIRE = (29, 73, 242)                                   # BGR
FADE = 0.21                                            # seconds in which one site's out and the next one's lead are mixed
LAND = 0.75                                            # seconds in which the landed light sinks into the plot and its rings open


def ease(x):                                           # slow, fast, slow
    x = min(max(x, 0.0), 1.0); return x * x * x * (x * (x * 6 - 15) + 10)


class Site:
    def __init__(self, folder):
        self.folder = folder; self.info = json.load(open(os.path.join(folder, 'track.json'))); self.track = {t['frame']: t for t in self.info['track']}
        self.ext = 'png' if os.path.exists(os.path.join(folder, 'frames', 'f_0001.png')) else 'jpg'
        L = self.info['loop']; self.fps = fps = self.info['fps']; self.lead = round(L['lead'] * fps); self.out = round(L['out'] * fps); self.n = len(self.track)
        hj = os.path.join(folder, 'handoff.json')      # maps from the flights' level plane (metres along and across the flight, from the hand-over point) to the picture, frame by frame
        self.plane = {key: {int(f): np.array(m, np.float64) for f, m in v.items()} for key, v in json.load(open(hj))['plane'].items()} if os.path.exists(hj) else None
    def frame(self, f):
        img = cv2.imread(os.path.join(self.folder, 'frames', f'f_{f:04d}.{self.ext}'))
        if img is None and os.environ.get('JOIN_TEST'): return self.frame(f - 1) if f > 1 else None         # a trial with frames missing: the one before stands in
        assert img is not None, (self.folder, f); return img
    def spot(self, f, what, W, H): u, w = self.track[f][what]; return np.array((u * W, H / 2 + w * W))


def light(img, at, size=1.0, strength=1.0, tail=0.0):
    """A point of light: a white-hot core in a fire-coloured glow, added to the picture. With `tail`, a streak that many
    pixels long falls away below it (the flight is forward, so what it passes goes down the picture)."""
    if strength <= 0: return
    H, W = img.shape[:2]; r = int(80 * size) + 2; x, y = int(round(at[0])), int(round(at[1])); x0, x1, y0, y1 = max(x - r, 0), min(x + r + 1, W), max(y - r, 0), min(y + r + 1 + int(tail), H)
    if x0 >= x1 or y0 >= y1: return
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32); dx = xx - at[0]; dy = yy - at[1]; d2 = dx * dx + dy * dy
    glow = np.exp(-d2 / (2 * (17 * size) ** 2)) * 0.75 + np.exp(-d2 / (2 * (40 * size) ** 2)) * 0.22; core = np.exp(-d2 / (2 * (4.6 * size) ** 2))
    if tail > 1:
        along = np.clip(dy / tail, 0.0, 1.0); streak = np.exp(-dx * dx / (2 * (3.2 * size * (1 + 1.5 * along)) ** 2)) * (1 - along) ** 1.6 * (dy > 0)
        glow = glow + streak * 0.8; core = core + streak * 0.5 * (1 - along)
    glow = glow + np.exp(-dy * dy / (2 * (1.6 * size) ** 2)) * np.exp(-np.abs(dx) / (34 * size)) * 0.55        # a thin flare across it, as a lens draws a bright point
    patch = img[y0:y1, x0:x1].astype(np.float32)
    for c in range(3): patch[:, :, c] += strength * (glow * FIRE[c] * 1.15 + core * 255)
    img[y0:y1, x0:x1] = np.clip(patch, 0, 255).astype(np.uint8)


def ring(img, at, radius, strength, flat=0.46):
    """A ring opening on the ground where the light lands (an ellipse: the ground is seen at a slant)."""
    if strength <= 0 or radius < 1: return
    layer = np.zeros_like(img); cv2.ellipse(layer, (int(round(at[0] * 8)), int(round(at[1] * 8))), (int(radius * 8), int(radius * flat * 8)), 0, 0, 360, FIRE, 3, cv2.LINE_AA, 3)
    layer = cv2.GaussianBlur(layer, (0, 0), 1.4); cv2.addWeighted(img, 1.0, layer, strength * 1.7, 0, img)


def beam(img, foot, top, strength, k0):
    """A column of light standing on the plot where the light came down, up to where the mark will be: the office is
    printed upward inside it."""
    if strength <= 0.01: return
    H, W = img.shape[:2]; x0, x1 = int(min(foot[0], top[0]) - 60 * k0), int(max(foot[0], top[0]) + 60 * k0); y0, y1 = int(min(foot[1], top[1]) - 60 * k0), int(max(foot[1], top[1]) + 30 * k0)
    x0, x1, y0, y1 = max(x0, 0), min(x1, W), max(y0, 0), min(y1, H)
    if x0 >= x1 or y0 >= y1: return
    core = np.zeros((y1 - y0, x1 - x0), np.float32); a, b = (int(foot[0] - x0), int(foot[1] - y0)), (int(top[0] - x0), int(top[1] - y0))
    cv2.line(core, a, b, 1.0, max(2, int(3.2 * k0)), cv2.LINE_AA)
    glow = cv2.GaussianBlur(core, (0, 0), 16 * k0) * 14.0 + cv2.GaussianBlur(core, (0, 0), 4 * k0) * 2.2
    ys = np.linspace(0, 1, y1 - y0, dtype=np.float32)[:, None]; fall = np.clip((ys * (y1 - y0) + y0 - top[1]) / max(foot[1] - top[1], 1.0), 0, 1) ** 0.6       # brightest at its foot
    patch = img[y0:y1, x0:x1].astype(np.float32); g = glow * fall * strength; c = core * fall * strength
    for ch in range(3): patch[:, :, ch] += g * FIRE[ch] * 0.9 + c * 235
    img[y0:y1, x0:x1] = np.clip(patch, 0, 255).astype(np.uint8)


def burst(img, at, u, strength, k0, n=28, seed=5):
    """Sparks thrown out across the ground where the light comes down (flattened: the ground is seen at a slant)."""
    if strength <= 0.01 or u >= 1: return
    rng = np.random.default_rng(seed); ang = rng.uniform(0, 2 * math.pi, n); sp = rng.uniform(0.45, 1.0, n); layer = np.zeros(img.shape[:2], np.float32)
    r = k0 * (24 + 420 * sp * (1 - (1 - u) ** 3))
    for x, y, q in zip(at[0] + np.cos(ang) * r, at[1] + np.sin(ang) * r * 0.46, sp):
        cv2.circle(layer, (int(x * 4), int(y * 4)), int(4 * k0 * (2.6 + 1.6 * q) * (1 - u * 0.6)), 1.0, -1, cv2.LINE_AA, 2)
    layer = cv2.GaussianBlur(layer, (0, 0), 1.2 * k0) * strength * (1 - u) ** 1.5
    out = img.astype(np.float32)
    for ch in range(3): out[:, :, ch] += layer * (FIRE[ch] * 0.8 + 120)
    img[:] = np.clip(out, 0, 255).astype(np.uint8)


LOGO = dict(hold=1.1, height=0.62, step=2.9, centre=0.46, lay=0.85, melt=1.0, ease=22)
# The emblem the film opens on: seconds held facing the camera, its height in the picture, the spacing of its points (px
# at 1080), where its middle sits, seconds it takes to lie down flat on the map, seconds its points take to slide into the
# map's contour dots (while the map is uncovered round it), and the frames the camera takes to get up to speed after.

# The camera at every hand-over, in metres from the hand-over point: back along the flight, and up (make_office.py: TRAVEL).
HAND = dict(back=377.787, up=192.492, lens=40.0, shift_y=0.04)


def splat(img, pos, col, inten, k0, gain=1.55, glow=0.35):
    """Points of light added to the picture: each a soft dot of its colour, with a faint halo round the lot."""
    H, W = img.shape[:2]; acc = np.zeros((3, H * W), np.float32); x, y = pos[:, 0], pos[:, 1]; x0, y0 = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64); fx, fy = x - x0, y - y0
    for dx, dy, w in ((0, 0, (1 - fx) * (1 - fy)), (1, 0, fx * (1 - fy)), (0, 1, (1 - fx) * fy), (1, 1, fx * fy)):
        xi, yi = x0 + dx, y0 + dy; ok = (xi >= 0) & (xi < W) & (yi >= 0) & (yi < H) & (inten > 1e-3)
        if not ok.any(): continue
        idx = yi[ok] * W + xi[ok]; ww = (w * inten)[ok]
        for ch in range(3): acc[ch] += np.bincount(idx, weights=ww * col[ok, ch], minlength=H * W).astype(np.float32)
    acc = acc.reshape(3, H, W).transpose(1, 2, 0)
    core = cv2.GaussianBlur(acc, (0, 0), 0.6 * k0) * gain
    small = cv2.resize(acc, (W // 4, H // 4), interpolation=cv2.INTER_AREA); halo = cv2.resize(cv2.GaussianBlur(small, (0, 0), 2.5 * k0), (W, H), interpolation=cv2.INTER_LINEAR) * glow
    img[:] = np.clip(img.astype(np.float32) + core + halo, 0, 255).astype(np.uint8)


class Logo:
    """The AFFES emblem in points of light (in black and white) and how it becomes the map. It stands facing the camera at
    the hand-over, then lies down flat onto the map in front of it, and its points slide along the ground into the map's
    contour dots while the map is uncovered round it. At the end of the film the same in reverse. Everything is worked
    on the flights' level plane, in metres from the hand-over point (a: along the flight, b: to the right, h: up), so it
    stays fixed to the map whatever the camera does."""
    def __init__(self, path, first, W, H, k0):
        self.W, self.H = W, H
        src = cv2.imread(path); h, w = src.shape[:2]; white = (src.min(axis=2) > 225).astype(np.uint8) * 255; m = np.zeros((h + 2, w + 2), np.uint8)
        for x, y in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
            if white[y, x]: cv2.floodFill(white, m, (x, y), 128)
        inside = white != 128; ys, xs = np.where(inside); x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
        size = LOGO['height'] * H / (y1 - y0); em = cv2.resize(src[y0:y1, x0:x1], None, fx=size, fy=size, interpolation=cv2.INTER_CUBIC)
        mk = cv2.resize(inside[y0:y1, x0:x1].astype(np.uint8), (em.shape[1], em.shape[0]), interpolation=cv2.INTER_NEAREST) > 0
        st = LOGO['step'] * k0; rng = np.random.default_rng(7); gy, gx = np.mgrid[0:em.shape[0]:st, 0:em.shape[1]:st]; gx, gy = gx.ravel() + rng.uniform(-0.2, 0.2, gx.size) * st, gy.ravel() + rng.uniform(-0.2, 0.2, gy.size) * st
        gx, gy = np.clip(gx, 0, em.shape[1] - 1), np.clip(gy, 0, em.shape[0] - 1); bgr = em[gy.astype(int), gx.astype(int)].astype(np.float32)
        lum = np.clip((0.6 * bgr[:, 2] + 0.35 * bgr[:, 1] + 0.05 * bgr[:, 0]) * 1.05, 0, 255)          # in black and white, red weighed most: the flames stand out from the green field, the wings and lettering brightest
        keep = mk[gy.astype(int), gx.astype(int)] & (lum > 28); self.col = np.array((236, 240, 242), np.float32)[None] * ((lum[keep] / 255.0) ** 0.8)[:, None]
        dx, dy = gx[keep] - em.shape[1] / 2, gy[keep] - em.shape[0] / 2; self.N = N = len(dx)
        # the camera at the hand-over, and the point of the plane under the emblem's middle
        self.S = HAND['lens'] / 36.0 * W; ca, ch = -HAND['back'], HAND['up']
        H1 = first.plane['in'][1]; p = np.linalg.inv(H1) @ np.array((W / 2, LOGO['centre'] * H, 1.0)); self.a0 = p[0] / p[2]
        D = math.hypot(self.a0 - ca, ch); self.e0 = math.atan2(ch, self.a0 - ca); mpp = D / self.S          # how far the emblem's middle is, how steeply it is seen, metres a pixel there
        self.u, self.v = dx * mpp, -dy * mpp                                                                # each point on the emblem: metres right of its middle, metres up
        self.flat = np.c_[self.a0 + self.v, self.u]                                                       # where each lies once the emblem is down (its top away from the camera)
        r = np.hypot(self.u, self.v); self.r = r / r.max(); self.R = r.max()
        # the map's dots at the hand-over, on the plane
        img = first.frame(1); g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY); _, b = cv2.threshold(g, 38, 255, cv2.THRESH_BINARY); n_, lab, stt, cen = cv2.connectedComponentsWithStats(b)
        ok = (stt[1:, 4] < 120) & (stt[1:, 4] >= 2); cen = cen[1:][ok]; bright = np.array([g[int(y), int(x)] for x, y in cen], np.float32)
        q = np.c_[cen, np.ones(len(cen))] @ np.linalg.inv(H1).T; dots = q[:, :2] / q[:, 2:3]
        # The emblem bursts outward over the whole map: round its middle (as seen on screen) each slice of the emblem
        # takes the same slice of the map's dots, inner points to the near dots and outer points to the far ones.
        scr = self.on_plane(self.flat, H1); c = self.on_plane(np.array([[self.a0, 0.0]]), H1)[0]
        rel = scr - c; ang = np.arctan2(rel[:, 1], rel[:, 0]); rs = np.hypot(*rel.T); relm = cen - c; am = np.arctan2(relm[:, 1], relm[:, 0]); rm = np.hypot(*relm.T)
        B = 96; bl, bm = ((ang + math.pi) / (2 * math.pi) * B).astype(int) % B, ((am + math.pi) / (2 * math.pi) * B).astype(int) % B; pick = np.zeros(N, int)
        for k in range(B):
            li = np.where(bl == k)[0]; mi = np.where(bm == k)[0]; j = 1
            if not len(li): continue
            while not len(mi): mi = np.where((bm == (k + j) % B) | (bm == (k - j) % B))[0]; j += 1
            li = li[np.argsort(rs[li])]; mi = mi[np.argsort(rm[mi])]; pick[li] = mi[(np.arange(len(li)) * len(mi)) // len(li)]
        share = np.bincount(pick, minlength=len(dots))[pick]; self.dot_at = dots[pick]; self.dot_b = (bright[pick] / 255.0) / share
        self.delay = 0.12 * (1 - self.r) + rng.uniform(0, 0.08, N); self.curl = rng.uniform(-1, 1, N)   # the edge leaves first, the middle last
    def standing(self, phi):
        """The emblem's points on screen (camera at the hand-over), tilted back by phi (0: facing the camera, 1: flat on the map)."""
        ang = self.e0 + (math.pi / 2 - self.e0) * phi; a = self.a0 + self.v * math.sin(ang); b = self.u; hgt = self.v * math.cos(ang)
        ca, ch = -HAND['back'], HAND['up']; D = math.hypot(ca, ch); fa, fh = -ca / D, -ch / D; ua, uh = ch / D, -ca / D
        Va, Vh = a - ca, hgt - ch; z = Va * fa + Vh * fh; x = b / z * self.S / self.W; y = (Va * ua + Vh * uh) / z * self.S / self.W
        return np.c_[(0.5 + x) * self.W, self.H / 2 - (y - HAND['shift_y']) * self.W]
    def on_plane(self, pts, Hm):
        p = np.c_[pts, np.ones(len(pts))] @ Hm.T; return p[:, :2] / np.maximum(p[:, 2:3], 1e-6)
    def heart(self, Hm):
        return self.on_plane(np.array([[self.a0, 0.0]]), Hm)[0]
    def draw_standing(self, img, phi, k0, sparkle=0.0, t=0.0):
        inten = np.full(self.N, 1.45)
        if sparkle: inten = inten * (1 + sparkle * 0.16 * np.sin(2 * math.pi * (t * 1.1 + self.delay * 9.0)))
        splat(img, self.standing(phi), self.col, inten, k0)
    def draw_melt(self, img, m, Hm, k0, fade=1.0):
        """The points at m (0: the emblem lying flat, 1: in the map's dots): they burst outward along the ground, fast at
        first and settling into their dots."""
        e = np.clip((m * 1.2 - self.delay) / 0.85, 0, 1); e = 1 - (1 - e) ** 3
        d = self.dot_at - self.flat; pts = self.flat + d * e[:, None] + np.c_[-d[:, 1], d[:, 0]] * (0.07 * self.curl * np.sin(math.pi * e))[:, None]
        col = self.col * (1 - e)[:, None] + np.array((236, 240, 242), np.float32)[None] * e[:, None]
        g = e ** 5; splat(img, self.on_plane(pts, Hm), col, (1.45 * (1 - g) + self.dot_b * 1.6 * g) * fade, k0)       # they keep their light until they are nearly home
    def burst(self, F1, m, Hm, k0, rev=False):
        """The picture at m of the emblem's burst into the map (0: the emblem lying flat; 1: the map, F1). First it draws
        in and brightens; then a flash at its heart, the picture punched in and shaken, a ring of fire running out over
        the ground and lighting the contours it passes, and the points thrown out with tails, home in half a second.
        `rev`: the film is running this backwards (the end): the tails go the other way."""
        H, W = F1.shape[:2]; c = np.array((self.a0, 0.0)); heart = self.on_plane(c[None], Hm)[0]; white = np.array((236, 240, 242), np.float32); ch = 0.1
        if m < ch:
            q = ease(m / ch); img = np.full((H, W, 3), 12, np.uint8)
            splat(img, self.on_plane(c + (self.flat - c) * (1 - 0.07 * q), Hm), self.col, np.full(self.N, 1.45 * (1 + 0.45 * q)), k0)
            light(img, heart, size=k0 * 0.6 * q, strength=q); zoom, shake = 1 - 0.012 * q, np.zeros(2)
        else:
            mm = (m - ch) / (1 - ch); gy, gx = np.mgrid[0:H:4, 0:W:4].astype(np.float64); p = np.linalg.inv(Hm) @ np.stack([gx.ravel(), gy.ravel(), np.ones(gx.size)])
            d = np.hypot(p[0] / p[2] - self.a0, p[1] / p[2]).reshape(gx.shape).astype(np.float32)             # metres from the emblem's middle, over the ground
            reach = 18 + 520 * (1 - (1 - mm) ** 2.2); live = max(0.0, 1 - mm / 0.6) ** 1.2        # the ring: off the picture in a quarter of a second
            up = lambda x: cv2.resize(x.astype(np.float32), (W, H), interpolation=cv2.INTER_LINEAR)
            band, core = up(np.exp(-((d - reach) / (22 + 70 * mm)) ** 2) * live), up(np.exp(-((d - reach) / (7 + 16 * mm)) ** 2) * live)
            w = ease((mm - 0.3) / 0.45); ping = up(np.where(d < reach, np.exp(-(reach - d) / 55.0), 0.0) * live)            # the contours flash as the ring passes them, and go dark again until the points come home
            see = np.maximum(w, np.clip(ping * 1.6, 0, 1))[..., None]; img = F1.astype(np.float32) * see + 12.0 * (1 - see)
            img = img * (1 + 3.2 * band[..., None]) + band[..., None] * np.array(FIRE, np.float32)[None, None] * 0.55 + core[..., None] * np.array((170, 205, 255), np.float32)[None, None] * 0.9
            f = math.exp(-mm / 0.05); rad = up(np.exp(-(((gx - heart[0]) ** 2 + (gy - heart[1]) ** 2) / (430 * k0) ** 2)))                    # the flash
            img = np.clip(img + f * (rad[..., None] * np.array((120, 160, 215), np.float32)[None, None] * 0.8 + 14.0), 0, 255).astype(np.uint8)
            at = lambda x: 1 - (1 - np.clip((x * 1.9 - self.delay) / 0.85, 0, 1)) ** 3
            dvec = self.dot_at - self.flat; perp = np.c_[-dvec[:, 1], dvec[:, 0]] * (0.07 * self.curl)[:, None]; P, I, C = [], [], []
            for lag, wt in ((0, 1.0), (1, 0.5), (2, 0.28), (3, 0.14)):                                     # each point and its tail
                el = at(mm + 0.012 * lag * (1 if rev else -1)); g = el ** 5
                P.append(self.on_plane(self.flat + dvec * el[:, None] + perp * np.sin(math.pi * el)[:, None], Hm)); C.append(self.col * (1 - el)[:, None] + white[None] * el[:, None])
                I.append((1.45 * (1 - g) + self.dot_b * 1.6 * g) * (1 + 0.8 * np.sin(math.pi * el)) * wt * (1 - w))
            splat(img, np.concatenate(P), np.concatenate(C), np.concatenate(I), k0)
            if f > 0.02: light(img, heart, size=k0 * 1.3 * f, strength=f)
            zoom = 1 + 0.06 * math.exp(-mm / 0.1) * (1 - mm); shake = 7 * k0 * math.exp(-mm / 0.07) * np.array((math.sin(mm * 95), math.cos(mm * 71)))
        if abs(zoom - 1) > 1e-4 or np.abs(shake).max() > 0.05:
            A = cv2.getRotationMatrix2D((float(heart[0]), float(heart[1])), 0.0, zoom); A[:, 2] += shake
            img = cv2.warpAffine(img, A, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(12, 12, 12))
        return img
    def uncover(self, img, back, reach, Hm, k0):
        """The map shown within `reach` metres of the emblem's middle (on the plane), with a soft bright edge running out."""
        H, W = img.shape[:2]; gy, gx = np.mgrid[0:H:4, 0:W:4].astype(np.float64); q = np.stack([gx.ravel(), gy.ravel(), np.ones(gx.size)]) ; p = np.linalg.inv(Hm) @ q
        a, b = p[0] / p[2], p[1] / p[2]; d = np.hypot(a - self.a0, b).reshape(gx.shape).astype(np.float32)
        soft = 18.0; inside = np.clip((reach - d) / soft, 0, 1); edge = np.exp(-((d - reach) / 6.0) ** 2) * (reach > 1)
        inside, edge = cv2.resize(inside, (W, H), interpolation=cv2.INTER_LINEAR), cv2.resize(edge.astype(np.float32), (W, H), interpolation=cv2.INTER_LINEAR)
        out = img.astype(np.float32) * (1 - inside[..., None]) + back.astype(np.float32) * inside[..., None]
        glow = (edge * 0.35)[..., None] * np.array((150, 190, 255), np.float32)[None, None] * (back.astype(np.float32).mean(axis=2, keepdims=True) / 255.0 * 2.0 + 0.15)
        img[:] = np.clip(out + glow, 0, 255).astype(np.uint8)


def frame_at(site, key, f, lo, hi):
    """The site's picture at a fractional frame f: the nearest frame made, moved by the camera's step as the level plane
    sees it (exact for the map; the flights show little else). Used where the camera is eased from or into a stop."""
    k = int(min(max(round(f), lo), hi)); img = site.frame(k)
    if abs(f - k) < 0.02: return img, site.plane[key][k]
    f0 = int(math.floor(f)); a = f - f0; A = site.plane[key][f0]; B = site.plane[key][f0 + 1] if a > 1e-6 else A; Hf = A / A[2, 2] * (1 - a) + B / B[2, 2] * a
    return cv2.warpPerspective(img, Hf @ np.linalg.inv(site.plane[key][k]), (img.shape[1], img.shape[0]), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE), Hf


def spot_at(site, f, which, W, H):
    f = min(f, site.n); f0 = int(math.floor(f)); a = f - f0; f1 = min(f0 + 1, site.n); return site.spot(f0, which, W, H) * (1 - a) + site.spot(f1, which, W, H) * a


def eased(Lr, K, start):
    """Frame offsets for playing Lr frames of a moving camera with K more frames, so that it starts from rest (start) or
    comes to rest (not start) instead of moving at full speed from the first or to the last frame."""
    M = Lr + K; out = []
    for i in range(1, M + 1):
        if start: out.append(i * i / (4 * K) if i <= 2 * K else i - K)
        else: j = M - i; out.append(i if i <= M - 2 * K else Lr - j * j / (4 * K))
    return out


STYLES = ('turn',)                                     # one way of flying: straight on, bending a little with the camera as it wheels


def path_at(style, u, p0, hold, p1, W, H):
    """Where the light is at u (0-1) of a flight, and how near it is (1 is level with the picture; more is nearer). Every
    path starts on the mark, passes ahead of the camera and ends on the next plot. The camera wheels to the right
    through the flight (make_office.py, TURN_FLY), so the light, leading it, bows a little to the right on the way."""
    base = p0 + (hold - p0) * ease(u * 2) if u < 0.5 else hold + (p1 - hold) * ease(u * 2 - 1)
    env = math.sin(math.pi * u)
    return base + np.array((W * 0.035, -H * 0.01)) * env, 1.0


class Flight:
    """One flight of the light: its path so far (for the tail), the sparks it has shed, the pings it has sent out."""
    def __init__(self, style, seed):
        self.style, self.trail, self.sparks, self.pings, self.rng = style, [], [], [], np.random.default_rng(seed)


def light_lines(img, at, k0, strength, radius=110.0):
    """The map's lines near the light take its colour: white lines turn fire-orange where it passes, like a torch."""
    if strength <= 0: return
    H, W = img.shape[:2]; r = int(radius * 2.6 * k0); x, y = int(at[0]), int(at[1]); x0, x1, y0, y1 = max(x - r, 0), min(x + r, W), max(y - int(r * 0.7), 0), min(y + int(r * 0.7), H)
    if x0 >= x1 or y0 >= y1: return
    patch = img[y0:y1, x0:x1].astype(np.float32); yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    w = np.exp(-((xx - at[0]) ** 2 + ((yy - at[1]) / 0.62) ** 2) / (2 * (radius * k0) ** 2)) * strength
    gray = patch.mean(axis=2); line = np.clip((gray - 55) / 140, 0, 1)
    tint = gray[..., None] * (np.array(FIRE, np.float32) / 255.0 * 1.45)
    a = (w * line)[..., None]; img[y0:y1, x0:x1] = np.clip(patch * (1 - a) + tint * a, 0, 255).astype(np.uint8)


def draw_flight(img, fl, at, near, k, N, k0, fps):
    """The light at one frame of its flight, with all that goes with it."""
    H, W = img.shape[:2]; speed = math.sin(math.pi * (k + 1) / N)
    fl.trail.append((at.copy(), near)); fl.trail = fl.trail[-int(0.42 * fps):]
    light_lines(img, at, k0 * near, 0.55 + 0.45 * speed)
    # the tail: the path just flown, tapering and fading, drawn at half size and softened
    layer = np.zeros((H // 2, W // 2), np.float32); n = len(fl.trail)
    for i in range(1, n):
        (a, na), (b, nb) = fl.trail[i - 1], fl.trail[i]; f = i / n
        cv2.line(layer, (int(a[0] / 2), int(a[1] / 2)), (int(b[0] / 2), int(b[1] / 2)), float(f ** 1.6), max(1, int(round(5 * k0 * nb * f))), cv2.LINE_AA)
    layer = cv2.GaussianBlur(layer, (0, 0), 2.2 * k0); glow = cv2.GaussianBlur(layer, (0, 0), 9 * k0)
    t = cv2.resize(layer, (W, H), interpolation=cv2.INTER_LINEAR); g = cv2.resize(glow, (W, H), interpolation=cv2.INTER_LINEAR)
    out = img.astype(np.float32)
    for c in range(3): out[:, :, c] += t * (FIRE[c] * 0.9 + 120) + g * FIRE[c] * 1.6
    # sparks: shed from the light, thrown off its line, falling back as the ground streams down the picture
    for _ in range(2 + int(3 * speed)):
        ang = fl.rng.uniform(0, 2 * math.pi); v = fl.rng.uniform(1.0, 4.5) * k0 * near
        fl.sparks.append([at[0], at[1], math.cos(ang) * v, math.sin(ang) * v * 0.6 + 2.5 * speed * k0, fl.rng.uniform(0.3, 0.75) * fps, 0.0])
    keep = []
    for sp in fl.sparks:
        sp[0] += sp[2]; sp[1] += sp[3]; sp[3] += 0.18 * k0; sp[2] *= 0.96; sp[5] += 1
        if sp[5] < sp[4]: keep.append(sp)
    fl.sparks = keep
    for x, y, vx, vy, life, age in fl.sparks:
        f = 1 - age / life; r = int(6 * k0) + 2; xi, yi = int(x), int(y)
        if r < xi < W - r and r < yi < H - r:
            yy, xx = np.mgrid[-r:r + 1, -r:r + 1].astype(np.float32); d = np.exp(-(xx * xx + yy * yy) / (2 * (1.6 * k0) ** 2)) * f
            for c in range(3): out[yi - r:yi + r + 1, xi - r:xi + r + 1, c] += d * (FIRE[c] * 1.2 + 90 * f)
    np.clip(out, 0, 255, out=out); img[:] = out.astype(np.uint8)
    # pings: a ring now and then from the light (on the dash, at every burst)
    every = int(0.22 * fps) if fl.style == 'dash' else int(0.4 * fps)
    if k % every == 0 and 0 < k < N - 8: fl.pings.append([at.copy(), 0])
    alive = []
    for p_ in fl.pings:
        v = p_[1] / (0.45 * fps); ring(img, p_[0], k0 * (12 + 150 * ease(v)), 0.7 * (1 - v)); p_[1] += 1
        if v < 1: alive.append(p_)
    fl.pings = alive
    light(img, at, size=k0 * near * (1.0 + 0.3 * speed), strength=1.0)


def main(argv):
    out = argv[0]; sites = [Site(f) for f in argv[1:]]; os.makedirs(os.path.join(out, 'frames'), exist_ok=True)
    H, W = sites[0].frame(1).shape[:2]; k0 = H / 1080.0; n = 0; parts = []; fps = sites[0].fps; FADE_ = max(1, round(FADE * fps)); LAND_ = round(LAND * fps)
    part, parts_n = (int(v) for v in os.environ.get('JOIN_PART', '0/1').split('/'))      # JOIN_PART=i/k: this run makes every k-th frame (runs side by side share the work)
    only = [tuple(int(v) for v in r.split('-')) for r in os.environ.get('JOIN_ONLY', '').split(',') if r]           # JOIN_ONLY=a-b,c-d: only those frames (a trial)
    def save(img):
        nonlocal n; n += 1; path = os.path.join(out, 'frames', f'f_{n:04d}.jpg')       # written under another name first: a run stopped mid-write leaves no half frame
        cv2.imwrite(path + '.part.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, 96]); os.replace(path + '.part.jpg', path)
    def skip():                                        # the next frame is another run's, or already made (a stopped run picks up again): count it and go on
        nonlocal n
        if (n + 1) % parts_n == part and not os.path.exists(os.path.join(out, 'frames', f'f_{n + 1:04d}.jpg')) and (not only or any(a <= n + 1 <= b for a, b in only)): return False
        n += 1; return True
    logo = Logo(os.environ['JOIN_LOGO'], sites[0], W, H, k0) if os.environ.get('JOIN_LOGO') else None
    BGc = np.array((12, 12, 12), np.uint8)
    intro = 0
    if logo:                                           # the opening: the emblem facing the camera; it lies down flat on the map, its points slide into the contour dots as the map is uncovered round it, and the camera sets off with the light
        s0 = sites[0]; H1 = s0.plane['in'][1]; F1 = s0.frame(1); hold, lay, melt = (round(LOGO[k] * fps) for k in ('hold', 'lay', 'melt'))
        black = lambda: np.full((H, W, 3), 12, np.uint8)
        for k in range(hold):
            if skip(): continue
            img = black(); logo.draw_standing(img, 0.0, k0, sparkle=math.sin(math.pi * k / hold), t=k / fps); save(img)
        for k in range(lay):
            if skip(): continue
            u = (k + 1) / lay; img = black(); logo.draw_standing(img, u * u * u * (u * (u * 6 - 15) + 10), k0); save(img)
        for k in range(melt):
            if skip(): continue
            u = (k + 1) / melt; img = logo.burst(F1, u, H1, k0)
            if u > 0.62: light(img, logo.heart(H1), size=k0 * 0.85 * ease((u - 0.62) / 0.38), strength=ease((u - 0.62) / 0.38))          # the light gathers where the emblem's heart was
            save(img)
        steps = eased(s0.lead - 1, LOGO['ease'], True); fl0 = Flight('turn', 3); N0 = len(steps)
        for k, tau in enumerate(steps):                # the camera gets up to speed, and the light flies from the heart to the first plot
            f = 1 + tau; u = (k + 1) / N0; img, Hf = frame_at(s0, 'in', f, 1, s0.lead)
            at = logo.heart(H1) * (1 - ease(u)) + spot_at(s0, min(f + 1, s0.lead + 1), 'plot', W, H) * ease(u) + np.array((W * 0.03, 0.0)) * math.sin(math.pi * u)       # from where the heart was on screen: it stays in the picture
            if skip(): fl0.trail.append((at.copy(), 1.0)); continue
            draw_flight(img, fl0, at, 1.0, k, N0, k0, fps)
            lock = int(0.35 * fps)
            if k >= N0 - lock: v = (k - (N0 - lock) + 1) / lock; ring(img, spot_at(s0, f, 'plot', W, H), k0 * (18 + 280 * (1 - ease(v))), 1.1 * ease(min(v * 2.5, 1.0)))
            save(img)
        intro = n
    for i, a in enumerate(sites):
        b = sites[(i + 1) % len(sites)]; start = n + 1; own0, own1 = a.lead + 1, a.n - a.out               # the site's own frames
        for f in range(own0, own1 + 1):
            if skip(): continue
            img = a.frame(f); k = f - own0; t = a.track[f]
            if k < int(1.05 * fps):                    # the column of light the office is printed up in: it shoots up from the plot to the mark, and goes as the office stands
                rise = ease(min(k / (0.22 * fps), 1.0)); plot, mark = a.spot(f, 'plot', W, H), a.spot(f, 'mark', W, H)
                beam(img, plot, plot + (mark - plot) * rise, ease(min(k / (0.08 * fps), 1.0)) * (1 - ease(min(max((k - 0.4 * fps) / (0.65 * fps), 0.0), 1.0))) * 0.85, k0)
            if k < int(0.6 * fps): burst(img, a.spot(f, 'plot', W, H), k / (0.6 * fps), 1.0, k0, seed=11 + i)
            if k < LAND_:                              # the light that has just landed sinks into the plot, and two rings open from it, one after the other
                u = k / LAND_; plot = a.spot(f, 'plot', W, H); pop = 1.0 + 0.9 * max(0.0, 1 - k / (0.12 * fps))          # a pop as it touches down
                light(img, plot, size=k0 * (1.0 - 0.45 * u) * pop, strength=1.0 - ease(u))
                light_lines(img, plot, k0 * (1.0 + 3.0 * ease(u)), 1.0 - ease(u))                          # and the lines round the plot glow out and away
                for lag, reach in ((0.0, 190), (0.22, 300)):
                    v = (u - lag) / 0.9
                    if 0 < v < 1: ring(img, a.spot(f, 'plot', W, H), k0 * (16 + reach * ease(v)), 0.9 * (1 - v) * (1.0 if lag == 0 else 0.55))
            if 0 < t['leave'] <= 1.0: light(img, a.spot(f, 'mark', W, H), size=k0 * (0.45 + 0.55 * t['leave']), strength=ease(t['leave']))       # the film's light comes up over the mark as it draws in
            save(img)
        if logo and i == len(sites) - 1:               # the end: the camera comes to rest over the map while the light flies to where the emblem's heart will be; the map's dots slide together into the emblem lying on the map, and it stands up
            p0 = a.spot(own1, 'mark', W, H); flz = Flight('turn', 29); steps = eased(a.out + 1, LOGO['ease'], False); E0 = len(steps)
            s0 = sites[0]; H1 = s0.plane['in'][1]; F1 = s0.frame(1); lay, melt = (round(LOGO[k] * fps) for k in ('lay', 'melt'))
            for k, tau in enumerate(steps):
                f = own1 + tau; u = (k + 1) / E0; img, Hf = frame_at(a, 'out', f, own1 + 1, a.n)
                at = p0 * (1 - ease(u)) + logo.heart(Hf) * ease(u) + np.array((W * 0.03, 0.0)) * math.sin(math.pi * u)
                if skip(): flz.trail.append((at.copy(), 1.0)); continue
                draw_flight(img, flz, at, 1.0, k, E0, k0, fps); save(img)
            for k in range(melt):
                if skip(): continue
                u = (k + 1) / melt; img = logo.burst(F1, 1 - u, H1, k0, rev=True)
                if u < 0.38: light(img, logo.heart(H1), size=k0 * 0.85 * (1 - ease(u / 0.38)), strength=1 - ease(u / 0.38))      # the light sinks to where the emblem's heart will be
                save(img)
            for k in range(lay):
                if skip(): continue
                u = 1 - (k + 1) / lay; img = np.full((H, W, 3), 12, np.uint8); logo.draw_standing(img, u * u * u * (u * (u * 6 - 15) + 10), k0); save(img)
            parts.append(dict(site=a.info['site'], first=start, own=own1 - own0 + 1, flight=E0 + melt + lay, last=n)); continue
        # the flight to the next site: a's out, then b's lead, mixed where they meet; the light keeps ahead
        N = a.out + b.lead - FADE_; p0 = a.spot(own1, 'mark', W, H); p1 = b.spot(b.lead + 1, 'plot', W, H); hold = np.array((W * 0.5, H * 0.40)); fl = Flight(STYLES[i % len(STYLES)], 17 + i)
        for k in range(N):
            at, near = path_at(fl.style, (k + 1) / N, p0, hold, p1, W, H)
            if skip():                                 # still follow the path: the tail and the sparks of the frames after this one need it
                fl.trail.append((at.copy(), near)); continue
            if k < a.out - FADE_: img = a.frame(own1 + 1 + k)
            elif k < a.out: w = ease((k - (a.out - FADE_) + 1) / (FADE_ + 1)); img = cv2.addWeighted(a.frame(own1 + 1 + k), 1 - w, b.frame(1 + k - (a.out - FADE_)), w, 0)
            else: img = b.frame(1 + k - (a.out - FADE_))
            if k < int(0.2 * fps): ring(img, p0, k0 * (14 + 220 * ease(k / (0.2 * fps))), 1.2 * (1 - k / (0.2 * fps)))          # take-off: a shock ring from the mark
            draw_flight(img, fl, at, near, k, N, k0, fps)
            lock = int(0.35 * fps)
            if k >= N - lock and k >= a.out:            # the last moments: a ring closes in on the plot the light is about to come down on
                v = (k - (N - lock) + 1) / lock; spot = b.spot(1 + k - (a.out - FADE_), 'plot', W, H)
                ring(img, spot, k0 * (18 + 280 * (1 - ease(v))), 1.1 * ease(min(v * 2.5, 1.0)))
            save(img)
        parts.append(dict(site=a.info['site'], first=start, own=own1 - own0 + 1, flight=N, last=n))
    json.dump(dict(size=(W, H), fps=sites[0].info['fps'], frames=n, intro=intro, parts=parts), open(os.path.join(out, 'film.json'), 'w'), indent=1)
    print(n, 'frames', parts)


if __name__ == '__main__':
    main(sys.argv[1:])
