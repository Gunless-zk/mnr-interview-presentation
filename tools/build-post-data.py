"""Data for the social slide's "one post, taken apart" view: python3 tools/build-post-data.py <portfolio folder> [debug.jpg]

For each of the twelve pictures on the wall (src/img/post-NN.jpg) it finds the post in the portfolio's list
(src/content/data/ontarioWoodPosts.ts, matched by the picture itself), takes that post's caption and the picture's
description, locates the parts of the picture (the words, the trillium, the Protect Ontario mark), and measures the
contrast between the words and what is behind them. Writes src/partials/posts.json.

The parts are regions of the published picture, not the layers of its source file.
"""
import glob, json, os, re, subprocess, sys, tempfile
import numpy as np
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORTFOLIO = sys.argv[1]
DEBUG = sys.argv[2] if len(sys.argv) > 2 else None

# Where the words sit, roughly (left, top, width, height as fractions), and whether they are dark on a light wash.
# The box is then tightened to the words themselves. `fixed`: use the box as given. `graphic`: the words are part of a
# badge, so no contrast is measured.
WORDS = {
    '01': dict(box=(0.235, 0.068, 0.70, 0.09), dark=True, fixed=True),       # with the maple leaf after the words
    '02': dict(box=(0.04, 0.05, 0.52, 0.21), dark=True),
    '03': dict(box=(0.04, 0.04, 0.52, 0.12), dark=True),
    '04': dict(box=(0.06, 0.12, 0.50, 0.12), dark=True),
    '05': dict(box=(0.075, 0.072, 0.68, 0.155), dark=True, fixed=True),      # dark shelves nearby are as dark as the words
    '06': dict(box=(0.075, 0.072, 0.745, 0.225), dark=False, fixed=True),    # so is the sky
    '07': dict(box=(0.12, 0.05, 0.84, 0.18), dark=True),
    '08': dict(box=(0.06, 0.05, 0.74, 0.20), dark=True),
    '09': dict(box=(0.06, 0.05, 0.66, 0.25), dark=True),
    '10': dict(box=(0.155, 0.335, 0.69, 0.375), dark=False, fixed=True, graphic=True),
    '11': dict(box=(0.06, 0.05, 0.78, 0.17), dark=True),
    '12': dict(box=(0.36, 0.05, 0.60, 0.25), dark=False),
}
MARK = (0.565, 0.835, 0.425, 0.15)          # the Protect Ontario mark, bottom right on every picture
ICON_LEFT = {'01', '07', '12'}              # the trillium sits top left on these, top right on the rest

def lum(a):                                  # relative luminance (WCAG 2.0) of an sRGB array, 0..1
    c = a / 255.0; c = np.where(c <= 0.03928, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * c[..., 0] + 0.7152 * c[..., 1] + 0.0722 * c[..., 2]

def grow(mask, n):                           # dilate a boolean mask by n pixels
    m = mask.copy()
    for _ in range(n):
        p = np.pad(m, 1); m = p[1:-1, 1:-1] | p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]
    return m

def portfolio_media():
    out = os.path.join(tempfile.mkdtemp(), 'media.json')
    js = ("import(process.argv[1]).then(m=>{const o=[];for(const p of m.ontarioWoodPosts)p.media.forEach((d,k)=>o.push({id:p.id,date:p.date,n:k+1,of:p.media.length,"
          "file:d.src.split('/').pop(),alt:d.alt,text:p.text}));require('fs').writeFileSync(process.argv[2],JSON.stringify(o));})")
    subprocess.run(['node', '--experimental-strip-types', '--no-warnings', '-e', js, os.path.join(PORTFOLIO, 'src/content/data/ontarioWoodPosts.ts'), out], check=True)
    return json.load(open(out, encoding='utf-8'))

def sig(path): return np.asarray(Image.open(path).convert('L').resize((24, 30))).astype(float)

media = portfolio_media()
sigs = [(m, sig(os.path.join(PORTFOLIO, 'public/assets/work/mnr/posts', m['file']))) for m in media]
EMOJI = re.compile('[\U0001F000-\U0001FAFF☀-➿⬀-⯿]️?')
posts, sheet = {}, []
for f in sorted(glob.glob(os.path.join(ROOT, 'src/img/post-*.jpg'))):
    k = f[-6:-4]; im = Image.open(f).convert('RGB'); W, H = im.size; a = np.asarray(im).astype(float); L = lum(a)
    m, err = min(((x[0], ((x[1] - sig(f)) ** 2).mean()) for x in sigs), key=lambda t: t[1])
    assert err < 4, (k, err)
    cfg = WORDS[k]; l, t, w, h = cfg['box']; x0, y0, x1, y1 = int(l * W), int(t * H), int((l + w) * W), int((t + h) * H)
    reg = L[y0:y1, x0:x1]; sat = (a[y0:y1, x0:x1].max(axis=2) - a[y0:y1, x0:x1].min(axis=2)) / 255
    ink = (reg < 0.045) & (sat < 0.25) if cfg['dark'] else (reg > 0.80) & (sat < 0.18)
    ratio = None; tones = None
    if not cfg.get('fixed'):
        ys, xs = np.where(ink); assert len(xs) > 200, (k, len(xs))
        pad = int(0.022 * W); x0, y0, x1, y1 = max(0, x0 + xs.min() - pad), max(0, y0 + ys.min() - pad), min(W, x0 + xs.max() + pad), min(H, y0 + ys.max() + pad)
        reg = L[y0:y1, x0:x1]; sat = (a[y0:y1, x0:x1].max(axis=2) - a[y0:y1, x0:x1].min(axis=2)) / 255
        ink = (reg < 0.045) & (sat < 0.25) if cfg['dark'] else (reg > 0.80) & (sat < 0.18)
    box = (x0 / W, y0 / H, (x1 - x0) / W, (y1 - y0) / H)
    if not cfg.get('graphic'):
        behind = ~grow(ink, 3)                                           # what is behind the words, clear of their soft edges
        Lt, Lb = float(np.median(reg[ink])), float(np.median(reg[behind]))
        hi, lo = max(Lt, Lb), min(Lt, Lb); ratio = round((hi + 0.05) / (lo + 0.05), 1)
        px = a[y0:y1, x0:x1]; hexa = lambda m: '#%02X%02X%02X' % tuple(int(v) for v in np.median(px[m], axis=0))
        tones = [hexa(ink), hexa(behind)]                               # the words' colour, and the middle colour behind them
    icon = ((0.084 if k in ICON_LEFT else 0.897) - 0.046, 0.0775 - 0.0368, 0.092, 0.0736)       # the trillium's circle
    said = re.search(r'(?:Text on the picture|A badge on the picture reads): (.+)$', m['alt'])
    lines = [s for s in m['text'].split('\n') if s.strip()]
    tags = re.findall(r'#\w+', m['text'])
    links = [w.rstrip('.,') for w in m['text'].split() if '@' not in w and re.match(r'^(https?://|www\.)\S+|^[a-z0-9-]+\.(ca|com|org)(/\S*)?[.,]?$', w)]
    first = re.match(r'.+?[.!?](?=\s|$)', lines[0]); desc = re.sub(r'\s*(Text on the picture|A badge on the picture reads): .+$', '', m['alt'])
    posts[k] = {
        'date': m['date'], 'slide': [m['n'], m['of']], 'alt': desc, 'words': said.group(1).rstrip('.') if said else '',
        'opens': EMOJI.sub('', first.group(0) if first else lines[0]).strip(), 'tags': list(dict.fromkeys(tags)),
        'link': re.sub(r'^https?://(www\.)?|^www\.|[/.]+$', '', links[0]) if links else '', 'dark': cfg['dark'], 'ratio': ratio, 'tones': tones,
        'box': [round(float(v), 4) for v in box], 'icon': [round(float(v), 4) for v in icon], 'mark': list(MARK),
    }
    print(k, 'ratio', ratio, '|', posts[k]['words'][:44], '|', posts[k]['opens'][:60], '|', posts[k]['link'], '|', posts[k]['alt'][:60])
    if DEBUG:
        d = im.copy(); dr = ImageDraw.Draw(d)
        for b, c in ((box, (255, 0, 90)), (icon, (0, 160, 255)), (MARK, (0, 200, 90))):
            dr.rectangle((b[0] * W, b[1] * H, (b[0] + b[2]) * W, (b[1] + b[3]) * H), outline=c, width=3)
        sheet.append(d)
json.dump(posts, open(os.path.join(ROOT, 'src/partials/posts.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
if DEBUG:
    S = Image.new('RGB', (6 * 428, 2 * 533), (90, 90, 90))
    for i, d in enumerate(sheet): S.paste(d, ((i % 6) * 428 + 4, (i // 6) * 533 + 4))
    S.resize((S.width * 3 // 4, S.height * 3 // 4)).save(DEBUG, quality=85)
