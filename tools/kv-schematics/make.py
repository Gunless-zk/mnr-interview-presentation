"""Draw the three schematic pictures for slide 9 (sketch, base art, rough layout) from the finished key visual.
They are illustrations of the steps, made for the deck; they are not the original working files.
Usage: python3 make.py <key visual, 16:9> <out folder>     (needs Pillow, Playwright and Chrome; fonts: Inter, Noto Sans CJK TC)"""
import asyncio, os, sys, base64, io
from PIL import Image, ImageFilter, ImageDraw
from playwright.async_api import async_playwright
SRC, OUT = sys.argv[1], sys.argv[2]
W, H = 1600, 900
kv = Image.open(SRC).convert('RGB').resize((W, H), Image.LANCZOS)
def uri(im, q=90):
    b = io.BytesIO(); im.save(b, 'JPEG', quality=q); return 'data:image/jpeg;base64,' + base64.b64encode(b.getvalue()).decode()
# where the words sit on the finished graphic (fractions of width and height): logo, event label, title, line under it, credit
WORDS = [(.02, .05, .17, .17), (.40, .50, .60, .61), (.24, .63, .70, .93), (.82, .965, 1, 1)]
soft, hard = kv.filter(ImageFilter.GaussianBlur(5)), kv.filter(ImageFilter.GaussianBlur(46))
mask = Image.new('L', (W, H), 0); d = ImageDraw.Draw(mask)
for x0, y0, x1, y1 in WORDS: d.rounded_rectangle((x0 * W, y0 * H, x1 * W, y1 * H), 40, fill=255)
base = Image.composite(hard, soft, mask.filter(ImageFilter.GaussianBlur(34)))          # the picture with its words smeared away
face = kv.crop((int(.34 * W), int(.05 * H), int(.66 * W), int(.50 * H)))                 # the character, for the card
CSS = """*{box-sizing:border-box;margin:0}html,body{width:1600px;height:900px;overflow:hidden}
body{font-family:Inter,'Noto Sans CJK TC',sans-serif;-webkit-font-smoothing:antialiased;position:relative}
.paper{background:#F1F0EC;background-image:linear-gradient(#E3E2DC 1px,transparent 1px),linear-gradient(90deg,#E3E2DC 1px,transparent 1px);background-size:50px 50px}
.b{position:absolute}"""
def box(x0, y0, x1, y1): return f'left:{x0 * 100:.2f}%;top:{y0 * 100:.2f}%;width:{(x1 - x0) * 100:.2f}%;height:{(y1 - y0) * 100:.2f}%'
SKETCH = f"""<body class="paper"><style>{CSS}
svg{{position:absolute;inset:0}} .p{{fill:none;stroke:#3F3F3C;stroke-width:4;stroke-linecap:round;stroke-linejoin:round;filter:url(#w)}} .f{{fill:#3F3F3C;fill-opacity:.07}}
.t{{font:500 30px Inter;fill:#3F3F3C}} .s{{font:400 24px Inter;fill:#6B6B67}}</style>
<svg viewBox="0 0 1600 900"><defs><filter id="w" x="-5%" y="-5%" width="110%" height="110%"><feTurbulence type="fractalNoise" baseFrequency=".018" numOctaves="2" seed="7"/><feDisplacementMap in="SourceGraphic" scale="9"/></filter></defs>
<rect class="p" x="40" y="60" width="230" height="86"/><text class="s" x="155" y="113" text-anchor="middle">Logo</text>
<g class="p"><ellipse class="f" cx="800" cy="205" rx="86" ry="98"/><path class="f" d="M690 330 Q800 270 910 330 L1010 610 Q800 680 590 610 Z"/><path d="M420 250 Q560 150 650 300 M950 300 Q1090 190 1230 330"/><path d="M800 360 L800 640" stroke-dasharray="14 16"/></g>
<text class="s" x="1060" y="190">Character, centred</text><path class="p" d="M1050 182 L905 200" style="stroke-width:3"/>
<rect class="p" x="690" y="468" width="220" height="74" style="fill:#F1F0EC"/><text class="s" x="800" y="514" text-anchor="middle">Event label</text>
<rect class="p" x="420" y="596" width="760" height="150" style="fill:#F1F0EC"/><path class="p" d="M420 596 L1180 746 M1180 596 L420 746" style="stroke-width:2;opacity:.35"/><text class="t" x="800" y="682" text-anchor="middle">EVENT TITLE</text>
<rect class="p" x="570" y="770" width="460" height="56" style="fill:#F1F0EC"/><text class="s" x="800" y="807" text-anchor="middle">Opens soon</text>
<text class="s" x="1420" y="872">© credit</text>
</svg></body>"""
BASEART = f"""<body class="paper"><style>{CSS}
.c{{position:absolute;border-radius:18px;overflow:hidden;background:#DCDBD5;box-shadow:0 40px 70px -40px rgba(0,0,0,.45)}} .c img{{display:block;width:100%;height:100%;object-fit:cover}}
.o{{display:flex;align-items:center;justify-content:center;color:#8F8F8B;font:500 26px Inter;border:3px dashed #B4B4AF;box-shadow:none;background:#E8E7E1}}
.pick{{outline:6px solid #F2491D;outline-offset:8px}} .tick{{position:absolute;width:74px;height:74px;border-radius:50%;background:#F2491D;display:flex;align-items:center;justify-content:center;box-shadow:0 10px 24px -8px rgba(242,73,29,.7)}}
.cap{{position:absolute;left:0;right:0;text-align:center;font:500 30px Inter;color:#3F3F3C}}</style>
<div class="c o" style="left:95px;top:250px;width:330px;height:262px;transform:rotate(-4deg)"></div>
<div class="c o" style="left:1175px;top:250px;width:330px;height:262px;transform:rotate(4deg)"></div>
<div class="c pick" style="left:500px;top:130px;width:600px;height:476px"><img src="{uri(face)}"></div>
<div class="tick" style="left:1062px;top:96px"><svg width="38" height="38" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.500l4.300 4.300L19 7.500"/></svg></div>
<p class="cap" style="top:690px">Chosen with the art team</p></body>"""
def sel(x0, y0, x1, y1, inner, style=''):
    return f'<div class="b sel" style="{box(x0, y0, x1, y1)};{style}">{inner}<i style="left:-6px;top:-6px"></i><i style="right:-6px;top:-6px"></i><i style="left:-6px;bottom:-6px"></i><i style="right:-6px;bottom:-6px"></i></div>'
ROUGH = f"""<body style="background:#0C0C0C"><style>{CSS}
.bg{{position:absolute;inset:0;width:100%;height:100%;filter:saturate(.75) brightness(.86)}}
.sel{{display:flex;align-items:center;justify-content:center;border:2px solid #fff;color:#fff;text-align:center;white-space:nowrap;text-shadow:0 2px 14px rgba(0,0,0,.55)}}
.sel i{{position:absolute;width:11px;height:11px;background:#fff;border:2px solid #F2491D}}
.g{{position:absolute;background:rgba(242,73,29,.75)}}</style>
<img class="bg" src="{uri(base)}">
<i class="g" style="left:50%;top:0;width:2px;height:100%"></i><i class="g" style="left:0;top:92.5%;width:100%;height:2px;opacity:.5"></i>
{sel(.03, .07, .155, .155, 'Logo', 'font:500 24px Inter;border-style:dashed')}
{sel(.43, .515, .57, .60, '<span>[活動預告]<br><b style="font:500 20px Inter;letter-spacing:.42em">SIDESTORY</b></span>', "font:500 34px/1.25 'Noto Sans CJK TC'")}
{sel(.29, .65, .71, .775, '追跡日落以西', "font:900 94px/1 'Noto Sans CJK TC';letter-spacing:.04em")}
{sel(.31, .79, .69, .845, 'ENDING A GRAND OVERTURE', 'font:700 36px/1 Inter;letter-spacing:.04em')}
{sel(.37, .86, .63, .915, '限時活動即將開啟', "font:700 38px/1 'Noto Sans CJK TC';letter-spacing:.08em")}
</body>"""
async def main():
    os.makedirs(OUT, exist_ok=True)
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--no-sandbox'])
        page = await (await b.new_context(viewport={'width': W, 'height': H}, device_scale_factor=1)).new_page()
        for k, html in enumerate((SKETCH, BASEART, ROUGH), 1):
            await page.set_content('<!DOCTYPE html><meta charset="utf-8">' + html); await page.wait_for_timeout(500)
            png = await page.screenshot(type='png'); im = Image.open(io.BytesIO(png)).convert('RGB')
            im.save(os.path.join(OUT, f'kv-{k}.webp'), quality=84, method=6); print(f'kv-{k}.webp', os.path.getsize(os.path.join(OUT, f'kv-{k}.webp')) // 1024, 'KB')
        await b.close()
asyncio.run(main())
