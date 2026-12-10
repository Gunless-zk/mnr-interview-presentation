"""The FireRanger recruitment poster, new for this assignment: an 11 x 17 in print poster with a QR code, and a 4:5 cut
for social. One line, three facts, one action. Every fact is from ontario.ca/page/become-fireranger (checked
December 2026): 18 or older; you can apply before the required training; Wildland firefighter 2 is $27.36 to $30.48
an hour, April to September; start dates March to May; 17 locations in Northern Ontario; a G2 licence, the 40-hour
SP100 course and the WFX-FIT fitness test. The QR code opens https://www.ontario.ca/fireranger.
The landscape is drawn here (a boreal tree line in three depths, firelight behind it); no photograph is used.
Usage: python3 tools/poster/poster.py <deck src folder> <out folder>
Writes poster.jpg (1100 x 1700), poster-social.jpg (1080 x 1350) and poster-11x17.pdf (print, 11 x 17 in)."""
import asyncio, base64, io, os, sys
import numpy as np
from PIL import Image, ImageOps
from playwright.async_api import async_playwright

SRC, OUT = sys.argv[1:3]
rng = np.random.default_rng(5)
def b64(path, mime): return f'data:{mime};base64,' + base64.b64encode(open(path, 'rb').read()).decode()
FONTS = ''.join(f"@font-face{{font-family:Inter;font-weight:{w};src:url({b64(os.path.join(SRC, 'fonts', f'inter-latin-{w}-normal.woff2'), 'font/woff2')})}}" for w in (400, 500, 600, 700))
QR = b64(os.path.join(SRC, 'img', 'qr-fireranger.svg'), 'image/svg+xml')
tr = ImageOps.invert(Image.open(os.path.join(SRC, 'img', 'marks', 'trillium.png')).convert('RGB'))     # the Ontario mark, white on black
b = io.BytesIO(); tr.save(b, 'PNG'); TRILLIUM = 'data:image/png;base64,' + base64.b64encode(b.getvalue()).decode()

def treeline(W, base, amp, hmin, hmax, gap, seed, wr=.27):
    """A ridge of spruce: one closed path from the bottom left, along the ground and over each tree, to the bottom right.
    Each tree is a stack of drooping branch tiers, narrowing to the tip, with a little irregularity."""
    r = np.random.default_rng(seed); pts = [(0, 4000)]; x = -40.0
    ridge = lambda x: base + amp * (np.sin(x / 310 + seed) * .6 + np.sin(x / 130 + seed * 2) * .25)
    while x < W + 40:
        h = r.uniform(hmin, hmax); w = h * wr * r.uniform(.85, 1.15); g = ridge(x); tiers = int(r.integers(9, 14)); st = h * .92 / tiers
        hw = lambda i: w * .5 * (1 - i / tiers) ** 1.05 * r.uniform(.82, 1.12)
        left = []; right = []
        for i in range(tiers):
            y = g - h * .06 - st * i; a, c = hw(i), hw(i)
            left += [(x - a, y + st * .28), (x - a * .22, y - st * .18)]             # out along a drooping branch, back in to the trunk
            right += [(x + c * .22, y - st * .18), (x + c, y + st * .28)]
        pts += [(x - w * .06, g)] + left + [(x + r.normal(0, 1.5), g - h)] + right[::-1] + [(x + w * .06, g)]
        x += r.uniform(gap * .45, gap)
    pts.append((W + 40, 4000))
    return 'M' + ' L'.join(f'{a:.1f},{c:.1f}' for a, c in pts) + 'Z'

def contours(W, H, cx, cy, n, seed):                                                # faint contour lines, as on a fire map
    r = np.random.default_rng(seed); out = []
    for k in range(1, n + 1):
        t = np.linspace(0, 2 * np.pi, 140); rr = 70 * k * (1 + .16 * np.sin(3 * t + k * .7) + .08 * np.sin(5 * t + seed))
        out.append('M' + ' L'.join(f'{cx + a * 1.25:.1f},{cy + c * .82:.1f}' for a, c in zip(rr * np.cos(t), rr * np.sin(t))) + 'Z')
    return ''.join(f'<path d="{d}"/>' for d in out)

def embers(W, y0, y1, n, seed):
    r = np.random.default_rng(seed)
    return ''.join(f'<circle cx="{r.uniform(0, W):.0f}" cy="{r.uniform(y0, y1):.0f}" r="{r.uniform(1.2, 3.4):.1f}" opacity="{r.uniform(.25, .85):.2f}"/>' for _ in range(n))

def land(W, H, top):
    """The bottom of the poster: firelight on the horizon, three ridges of trees, embers rising."""
    return f'''<svg class="land" viewBox="0 0 {W} {H}" preserveAspectRatio="none" aria-hidden="true">
  <defs><linearGradient id="glow" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#F2491D" stop-opacity="0"/><stop offset=".35" stop-color="#F2491D" stop-opacity=".5"/><stop offset=".7" stop-color="#FF7A2E"/><stop offset="1" stop-color="#FFB766"/></linearGradient>
  <radialGradient id="bloom" cx=".62" cy="1" r=".7"><stop offset="0" stop-color="#FF7A2E" stop-opacity=".55"/><stop offset="1" stop-color="#F2491D" stop-opacity="0"/></radialGradient></defs>
  <rect x="0" y="{top}" width="{W}" height="{H - top}" fill="url(#bloom)"/>
  <rect x="0" y="{top + 90}" width="{W}" height="250" fill="url(#glow)"/>
  <g fill="#FFB766">{embers(W, top + 150, top + 330, 40, 9)}</g>
  <path d="{treeline(W, top + 330, 18, 90, 170, 70, 1, .3)}" fill="#5A3523"/>
  <path d="{treeline(W, top + 372, 30, 160, 280, 52, 2)}" fill="#22180F"/>
  <path d="{treeline(W, top + 470, 36, 220, 400, 120, 3, .25)}" fill="#0B0A09"/>
  <rect x="0" y="{top + 450}" width="{W}" height="{H}" fill="#0B0A09"/>
</svg>'''

CSS = f"""{FONTS}
*{{box-sizing:border-box;margin:0;padding:0}}
body{{font-family:Inter,sans-serif;-webkit-font-smoothing:antialiased;background:#0E0E0D}}
.p{{position:relative;overflow:hidden;background:linear-gradient(#0E0E0D 0%,#151311 55%,#1E1410 100%);color:#fff}}
.topo{{position:absolute;inset:0;width:100%;height:100%;fill:none;stroke:#fff;stroke-opacity:.07;stroke-width:1.4}}
.land{{position:absolute;inset:0;width:100%;height:100%}}
.eye{{position:absolute;display:flex;justify-content:space-between;align-items:center;font-weight:600;letter-spacing:.02em;text-transform:uppercase}}
.eye i{{display:inline-block;width:.62em;height:.62em;margin-right:.5em;border-radius:50%;background:#F2491D;vertical-align:.05em}}
.rule{{position:absolute;height:2px;background:#fff}}
h1{{position:absolute;font-weight:600;letter-spacing:-.048em;line-height:.93}}
h1 em{{font-style:normal;color:#F2491D}}
.sub{{position:absolute;font-weight:400;line-height:1.36;letter-spacing:-.012em}}
.facts{{position:absolute;display:grid;grid-template-columns:repeat(3,1fr)}}
.facts div{{padding-top:.5em;border-top:2px solid #fff}}
.facts div + div{{margin-left:0}}
.facts b{{display:block;font-weight:600;letter-spacing:-.045em;line-height:1}}
.facts span{{display:block;margin-top:.45em;font-weight:500;line-height:1.3}}
.need{{position:absolute;font-weight:500;line-height:1.4}}
.need b{{font-weight:700}}
.cta{{position:absolute;display:flex;align-items:center;background:#fff;color:#0B0B0B}}
.cta img{{display:block}}
.cta p{{font-weight:600;letter-spacing:-.02em;line-height:1.2}}
.cta strong{{display:block;font-weight:700;letter-spacing:-.03em;color:#C8340F}}
.foot{{position:absolute;display:flex;align-items:center;justify-content:space-between;font-weight:500}}
.foot img{{display:block;mix-blend-mode:screen}}
"""

def poster():
    W, H = 1100, 1700
    return f'''<!DOCTYPE html><meta charset="utf-8"><style>{CSS}
.p{{width:{W}px;height:{H}px}}
.eye{{left:80px;right:80px;top:74px;font-size:24px}}
.rule.r1{{left:80px;right:80px;top:124px;height:2px}}
h1{{left:74px;top:176px;width:960px;font-size:156px}}
.sub{{left:80px;top:690px;width:820px;font-size:33px}}
.facts{{left:80px;right:80px;top:850px;column-gap:44px;font-size:24px}}
.facts b{{font-size:96px}}
.need{{left:80px;top:1080px;width:880px;font-size:25px}}
.cta{{left:80px;right:80px;top:1400px;height:200px;padding:20px 30px 20px 20px;border-radius:6px;gap:30px}}
.cta img{{width:160px;height:160px}}
.cta p{{font-size:30px}} .cta strong{{font-size:52px;margin-top:4px}}
.foot{{left:80px;right:80px;top:1626px;height:52px;font-size:20px}}
.foot img{{height:52px}}
</style>
<div class="p">
  <svg class="topo" viewBox="0 0 {W} {H}" aria-hidden="true">{contours(W, H, 820, 520, 9, 4)}</svg>
  {land(W, H, 1030)}
  <p class="eye"><span><i></i>Ontario FireRangers</span><span>2027 fire season</span></p>
  <i class="rule r1"></i>
  <h1>Spend your summer on the <em>fire line.</em></h1>
  <p class="sub">Ontario is hiring FireRangers: wildland firefighters who protect the north’s forests and communities.</p>
  <div class="facts">
    <div><b>$27.36</b><span>an hour to start, April to September</span></div>
    <div><b>18+</b><span>Apply now, finish your training after</span></div>
    <div><b>17</b><span>bases across Northern Ontario</span></div>
  </div>
  <p class="need">You will need a <b>G2 licence</b>, the 40-hour <b>SP100</b> course and the <b>WFX-FIT</b> fitness test. Start dates run from March to May.</p>
  <div class="cta"><img src="{QR}" alt="QR code to ontario.ca/fireranger"><p>Scan to apply for the 2027 season<strong>ontario.ca/fireranger</strong></p></div>
  <div class="foot"><img src="{TRILLIUM}" alt="Ontario"><span>Aviation, Forest Fire and Emergency Services</span></div>
</div>'''

def social():
    W, H = 1080, 1350
    return f'''<!DOCTYPE html><meta charset="utf-8"><style>{CSS}
.p{{width:{W}px;height:{H}px}}
.eye{{left:72px;right:72px;top:64px;font-size:24px}}
.rule.r1{{left:72px;right:72px;top:110px}}
h1{{left:66px;top:150px;width:940px;font-size:132px}}
.facts{{left:72px;right:72px;top:600px;column-gap:40px;font-size:23px}}
.facts b{{font-size:84px}}
.cta{{left:72px;right:72px;top:1130px;height:120px;padding:0 34px;border-radius:6px}}
.cta p{{font-size:26px}} .cta strong{{font-size:44px}}
.foot{{left:72px;right:72px;top:1270px;height:44px;font-size:19px}}
.foot img{{height:44px}}
</style>
<div class="p">
  <svg class="topo" viewBox="0 0 {W} {H}" aria-hidden="true">{contours(W, H, 800, 420, 8, 6)}</svg>
  {land(W, H, 690)}
  <p class="eye"><span><i></i>Ontario FireRangers</span><span>2027 fire season</span></p>
  <i class="rule r1"></i>
  <h1>Spend your summer on the <em>fire line.</em></h1>
  <div class="facts">
    <div><b>$27.36</b><span>an hour to start</span></div>
    <div><b>18+</b><span>Apply now, train after</span></div>
    <div><b>17</b><span>bases in the north</span></div>
  </div>
  <div class="cta"><p>Apply for the 2027 season<strong>ontario.ca/fireranger</strong></p></div>
  <div class="foot"><img src="{TRILLIUM}" alt="Ontario"><span>Link in bio</span></div>
</div>'''

async def main():
    os.makedirs(OUT, exist_ok=True)
    async with async_playwright() as p:
        br = await p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--no-sandbox'])
        for name, html, (W, H) in (('poster', poster(), (1100, 1700)), ('poster-social', social(), (1080, 1350))):
            page = await (await br.new_context(viewport={'width': W, 'height': H}, device_scale_factor=1)).new_page()
            await page.set_content(html); await page.wait_for_timeout(500)
            im = Image.open(io.BytesIO(await page.screenshot(type='png'))).convert('RGB')
            im.save(os.path.join(OUT, name + '.jpg'), quality=90, optimize=True)
            if name == 'poster':
                await page.pdf(path=os.path.join(OUT, 'poster-11x17.pdf'), width='11in', height='17in', scale=1056 / 1100, print_background=True, margin={'top': '0', 'right': '0', 'bottom': '0', 'left': '0'})
            open(os.path.join(OUT, name + '.html'), 'w', encoding='utf-8').write(html)
            print(name, im.size)
        await br.close()
asyncio.run(main())
