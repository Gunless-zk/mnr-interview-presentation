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


def main(argv):
    out = argv[0]; sites = [Site(f) for f in argv[1:]]; os.makedirs(os.path.join(out, 'frames'), exist_ok=True)
    H, W = sites[0].frame(1).shape[:2]; k0 = H / 1080.0; n = 0; parts = []; fps = sites[0].fps; FADE_ = max(1, round(FADE * fps)); LAND_ = round(LAND * fps)
    part, parts_n = (int(v) for v in os.environ.get('JOIN_PART', '0/1').split('/'))      # JOIN_PART=i/k: this run makes every k-th frame (runs side by side share the work)
    def save(img):
        nonlocal n; n += 1; path = os.path.join(out, 'frames', f'f_{n:04d}.jpg')       # written under another name first: a run stopped mid-write leaves no half frame
        cv2.imwrite(path + '.part.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, 96]); os.replace(path + '.part.jpg', path)
    def skip():                                        # the next frame is another run's, or already made (a stopped run picks up again): count it and go on
        nonlocal n
        if (n + 1) % parts_n == part and not os.path.exists(os.path.join(out, 'frames', f'f_{n + 1:04d}.jpg')): return False
        n += 1; return True
    for i, a in enumerate(sites):
        b = sites[(i + 1) % len(sites)]; start = n + 1; own0, own1 = a.lead + 1, a.n - a.out               # the site's own frames
        for f in range(own0, own1 + 1):
            if skip(): continue
            img = a.frame(f); k = f - own0; t = a.track[f]
            if k < LAND_:                              # the light that has just landed sinks into the plot, and two rings open from it, one after the other
                u = k / LAND_; light(img, a.spot(f, 'plot', W, H), size=k0 * (1.0 - 0.45 * u), strength=1.0 - ease(u))
                for lag, reach in ((0.0, 190), (0.22, 300)):
                    v = (u - lag) / 0.9
                    if 0 < v < 1: ring(img, a.spot(f, 'plot', W, H), k0 * (16 + reach * ease(v)), 0.9 * (1 - v) * (1.0 if lag == 0 else 0.55))
            if 0 < t['leave'] <= 1.0: light(img, a.spot(f, 'mark', W, H), size=k0 * (0.45 + 0.55 * t['leave']), strength=ease(t['leave']))       # the film's light comes up over the mark as it draws in
            save(img)
        # the flight to the next site: a's out, then b's lead, mixed where they meet; the light keeps ahead
        N = a.out + b.lead - FADE_; p0 = a.spot(own1, 'mark', W, H); p1 = b.spot(b.lead + 1, 'plot', W, H); hold = np.array((W * 0.5, H * 0.40))
        for k in range(N):
            if skip(): continue
            if k < a.out - FADE_: img = a.frame(own1 + 1 + k)
            elif k < a.out: w = ease((k - (a.out - FADE_) + 1) / (FADE_ + 1)); img = cv2.addWeighted(a.frame(own1 + 1 + k), 1 - w, b.frame(1 + k - (a.out - FADE_)), w, 0)
            else: img = b.frame(1 + k - (a.out - FADE_))
            u = (k + 1) / N; speed = math.sin(math.pi * u)                                              # 0 at both ends, 1 where the two meet
            at = p0 + (hold - p0) * ease(u * 2) if u < 0.5 else hold + (p1 - hold) * ease(u * 2 - 1)   # up from the mark, held ahead, down on to the plot
            light(img, at, size=k0 * (1.0 + 0.3 * speed), strength=1.0, tail=k0 * 300 * speed ** 1.5)
            save(img)
        parts.append(dict(site=a.info['site'], first=start, own=own1 - own0 + 1, flight=N, last=n))
    json.dump(dict(size=(W, H), fps=sites[0].info['fps'], frames=n, parts=parts), open(os.path.join(out, 'film.json'), 'w'), indent=1)
    print(n, 'frames', parts)


if __name__ == '__main__':
    main(sys.argv[1:])
