"""The three layers of each post on the social slide, from renders of its Canva page:
    python3 tools/build-post-layers.py <renders folder> [check folder]

For each post NN the renders folder holds three pictures of the same Canva page (made in a scratch copy of the design,
by hiding elements; nothing was saved there):
    NN-F.png  the full page            NN-W.png  the page without its copy            NN-P.png  the photo alone
and two extras: 04-G.png (post 04's background alone: it has no photo) and 10-B.png (post 10's badge alone, on white).

    photo = P
    copy  = what F adds to W: one flat colour (given below, from the design), so its coverage is solved exactly
    brand = what W adds to P: a smooth white or black wash plus the opaque marks. Posts that use the same overlay
            in Canva share one brand layer, taken as the middle value across them.

Writes src/img/layers/NN-photo.jpg, NN-copy.webp, brand-<overlay>.webp, and adds to src/partials/posts.json, per post:
the three file names, the copy's box, and the contrast between the copy's colour and what is behind its letters.
"""
import json, os, sys
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = sys.argv[1]; CHECK = sys.argv[2] if len(sys.argv) > 2 else None
OUT = os.path.join(ROOT, 'src/img/layers'); os.makedirs(OUT, exist_ok=True)
for old in os.listdir(OUT): os.remove(os.path.join(OUT, old))
SIZE = (420, 525)                                # the wall's pictures are this size
# post: (copy colour, copy box on the 1080 x 1350 page: left, top, width, height, the overlay's name)
POSTS = {
    '01': ('#000000', (225.5, 108, 746.5, 79.7), 'light-left'),
    '02': ('#000000', (77.9, 83.9, 669.1, 193.1), 'light-right'),
    '03': ('#000000', (84.2, 63.5, 586.9, 89.1), 'light-right'),
    '04': ('#000000', (108, 184.1, 466.9, 89.1), 'plain'),
    '05': ('#000000', (108, 108, 795.7, 172.7), 'light-foot'),
    '06': ('#ffffff', (108, 108, 787.9, 271.4), 'dark-right'),
    '07': ('#000000', (111.2, 108, 864, 172.7), 'light-left'),
    '08': ('#000000', (108, 108, 766.6, 206), 'light-right'),
    '09': ('#000000', (108, 108, 734.1, 265.7), 'light-right'),
    '10': (None, (100.4, 340.2, 878.8, 669.6), 'dark-foot'),
    '11': ('#000000', (108, 108, 747.7, 165.2), 'light-right'),
    '12': ('#ffffff', (108, 108, 864, 259.5), 'dark-left'),
}
load = lambda name: np.asarray(Image.open(os.path.join(SRC, name)).convert('RGB').resize(SIZE, Image.LANCZOS)).astype(float)
H, Wd = SIZE[1], SIZE[0]
g = lambda x, s=6: ndi.gaussian_filter(x, s)

def lum(a):                                      # relative luminance (WCAG 2.0)
    c = a / 255.0; c = np.where(c <= 0.03928, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * c[..., 0] + 0.7152 * c[..., 1] + 0.0722 * c[..., 2]

def overlay(W, P):
    """the overlay as (wash strength, marks, is the wash white, confidence): a smooth wash of white or black, and opaque marks on it"""
    d = W - P
    def solve(to):                               # least squares over the three channels: W = P + a * (to - P)
        e = to - P; den = (e * e).sum(axis=2); a = (d * e).sum(axis=2) / np.maximum(den, 1e-6)
        res = np.abs(W - (P + np.clip(a, 0, 1)[..., None] * e)).max(axis=2)
        return np.clip(a, 0, 1), den, res
    aw, dw, rw = solve(255.0); ak, dk, rk = solve(0.0)
    white = (aw * (rw < 14)).sum() >= (ak * (rk < 14)).sum()
    own, den, res = (aw, dw, rw) if white else (ak, dk, rk)
    to = 255.0 if white else 0.0
    def smooth(mask):                            # the wash is smooth: fill it in from pixels that can be trusted
        wt = np.where(mask, np.minimum(den, 6000.0), 0.0)
        return g(own * wt) / np.maximum(g(wt), 1e-3), g(wt)
    wash, _ = smooth((res < 14) & (den > 1500))
    seen = np.abs(W - (P + wash[..., None] * (to - P))).max(axis=2)             # how far the page is from "photo under the wash"
    marks = ndi.binary_fill_holes(ndi.binary_closing(ndi.binary_opening(seen > 30), iterations=2))
    lab, n = ndi.label(marks)
    if n: marks = np.isin(lab, [k + 1 for k, v in enumerate(ndi.sum(marks, lab, range(1, n + 1))) if v >= 40])
    trust = (res < 14) & (den > 1500) & ~ndi.binary_dilation(marks, iterations=3)
    wash, have = smooth(trust)
    wash = np.clip(np.where(trust, 0.6 * own + 0.4 * wash, wash), 0, 1)
    return wash, marks, white, np.clip(have / 400.0, 0, 1)      # the last: how much of the photo around each pixel could be trusted

data = json.load(open(os.path.join(ROOT, 'src/partials/posts.json'), encoding='utf-8')); data.pop('_brands', None)
R = {k: {s: load(f'{k}-{s}.png') for s in 'FWP' if os.path.exists(os.path.join(SRC, f'{k}-{s}.png'))} for k in POSTS}

# ---- brand: one layer per overlay ----
groups = {}
for k, (_, _, name) in POSTS.items(): groups.setdefault(name, []).append(k)
brand = {}
for name, keys in groups.items():
    if name == 'plain':                          # post 04: a flat ground with the marks on it; the ground goes with the picture
        G = load('04-G.png'); ground = np.median(G.reshape(-1, 3), axis=0)
        marks = ndi.binary_fill_holes(ndi.binary_closing(np.abs(G - ground).max(axis=2) > 26, iterations=2))
        edge = np.clip(g(marks.astype(float), 0.8) * 1.35, 0, 1)
        brand[name] = (edge, np.where((edge > 0.03)[..., None], G, 0.0)); R['04']['P'] = np.where(ndi.binary_dilation(marks, iterations=3)[..., None], ground, R['04']['W'])
        continue
    got = [overlay(R[k]['W'], R[k]['P']) for k in keys]
    conf = np.array([c for _, _, _, c in got]) + 1e-4; wash = (np.array([w for w, _, _, _ in got]) * conf).sum(axis=0) / conf.sum(axis=0)      # where one post's photo is blank (a white sky), the others decide
    wash[wash < 0.012] = 0
    marks = np.mean([m for _, m, _, _ in got], axis=0) > 0.5; white = got[0][2]       # a mark is on every post that uses the overlay: more than half must agree
    edge = np.clip(g(marks.astype(float), 0.8) * 1.35, 0, 1)
    ink = np.median([R[k]['W'] for k in keys], axis=0)                       # the marks are opaque: their own colour shows in every post
    alpha = np.maximum(wash * (1 - edge), edge); col = np.where((edge > 0.03)[..., None], ink, 255.0 if white else 0.0)
    brand[name] = (alpha, col)
for name, (alpha, col) in brand.items():
    Image.fromarray(np.dstack([col, alpha * 255]).round().astype('uint8'), 'RGBA').save(f'{OUT}/brand-{name}.webp', quality=90, alpha_quality=92, method=6)

# ---- copy and photo, per post ----
for k, (colour, box, name) in POSTS.items():
    F, W, P = R[k]['F'], R[k]['W'], R[k]['P']
    l, t, w, h = [v * Wd / 1080 for v in box]
    m = np.zeros((H, Wd), bool); pad = 5; m[max(0, int(t) - pad):min(H, int(t + h) + pad), max(0, int(l) - pad):min(Wd, int(l + w) + pad)] = True
    ratio = low = tones = None
    if colour is None:                           # post 10: the copy is a badge, lifted from its own render on white
        B = load('10-B.png'); a = ndi.binary_fill_holes((255 - B).max(axis=2) > 24).astype(float); a = np.clip(g(a, 0.7) * 1.2, 0, 1) * m; rgb = B
    else:
        T = np.array([int(colour[i:i + 2], 16) for i in (1, 3, 5)], float); den, num = T - W, F - W
        a = np.clip((num * den).sum(axis=2) / np.maximum((den * den).sum(axis=2), 1e-6), 0, 1)
        odd = m & (np.abs(F - (a[..., None] * T + (1 - a[..., None]) * W)).max(axis=2) > 28) & (np.abs(num).max(axis=2) > 40)      # an emoji: not the copy's colour
        a = np.where(m, a, 0); a[a < 0.10] = 0
        lab, n = ndi.label(a > 0.45); strong = np.isin(lab, [q + 1 for q, v in enumerate(ndi.sum(a > 0.45, lab, range(1, n + 1))) if v >= 6]) if n else a > 2      # letters, commas and dots; not specks
        keep = ndi.binary_dilation(strong, iterations=3) | ndi.binary_dilation(odd, iterations=2); a = np.where(keep, a, 0)
        rgb = np.broadcast_to(T, F.shape).copy()
        if odd.sum() > 30:
            big = ndi.binary_dilation(ndi.binary_opening(odd), iterations=2); a = np.where(big & m, np.clip(np.abs(num).max(axis=2) / 60, 0, 1), a); rgb = np.where(big[..., None], F, rgb)
        letters = (a > 0.5) & ~ndi.binary_dilation(odd, iterations=2)
        Lb = lum(W)[ndi.binary_dilation(letters, iterations=2)]; Lt = float(lum(T[None, None])[0, 0])       # what is behind and just around the letters
        c = (np.maximum(Lb, Lt) + 0.05) / (np.minimum(Lb, Lt) + 0.05)
        ratio, low = round(float(np.median(c)), 1), round(float(np.percentile(c, 2)), 1)
        behind = np.median(W[ndi.binary_dilation(letters, iterations=2)], axis=0)
        tones = [colour.upper(), '#%02X%02X%02X' % tuple(int(v) for v in behind)]
    ys, xs = np.where(a > 0.3); bx = [xs.min() / Wd, ys.min() / H, (xs.max() - xs.min() + 1) / Wd, (ys.max() - ys.min() + 1) / H]
    Image.fromarray(P.round().astype('uint8')).save(f'{OUT}/{k}-photo.jpg', quality=80, optimize=True, progressive=True)
    Image.fromarray(np.dstack([rgb, a * 255]).round().astype('uint8'), 'RGBA').save(f'{OUT}/{k}-copy.webp', quality=92, alpha_quality=95, method=6)
    alpha, col = brand[name]
    if name == 'dark-foot' or k == '10':         # on post 10 the overlay lies over the badge
        re = P * (1 - a[..., None]) + rgb * a[..., None]; re = re * (1 - alpha[..., None]) + col * alpha[..., None]
    else:
        re = P * (1 - alpha[..., None]) + col * alpha[..., None]; re = re * (1 - a[..., None]) + rgb * a[..., None]
    err = np.abs(re - F)
    d = data[k]; d.update({'photo': f'@img/layers/{k}-photo.jpg', 'copy': f'@img/layers/{k}-copy.webp', 'brand': name, 'over': k == '10',
                           'box': [round(float(v), 4) for v in bx], 'ratio': ratio, 'low': low, 'tones': tones, 'dark': colour != '#ffffff',
                           'wash': 'white' if name.startswith('light') else 'dark' if name.startswith('dark') else ''})
    print(k, name.ljust(11), 'rebuild error mean %.2f p99 %.0f' % (err.mean(), np.percentile(err, 99)), '| contrast typical', ratio, 'lowest', low, '| tones', tones)
    if CHECK:
        os.makedirs(CHECK, exist_ok=True)
        over = lambda rgba, alpha: (rgba * alpha[..., None] + 96 * (1 - alpha[..., None])).astype('uint8')
        Image.fromarray(np.hstack([F.astype('uint8'), P.round().astype('uint8'), over(rgb, a), over(col, alpha), re.clip(0, 255).astype('uint8')])).save(f'{CHECK}/{k}.jpg', quality=80)
data['_brands'] = {name: f'@img/layers/brand-{name}.webp' for name in brand}       # each overlay once, whichever posts use it
json.dump(data, open(os.path.join(ROOT, 'src/partials/posts.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
print('layers:', sum(os.path.getsize(os.path.join(OUT, f)) for f in os.listdir(OUT)) // 1024, 'KB in', len(os.listdir(OUT)), 'files')
