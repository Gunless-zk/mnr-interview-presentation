"""Draw slide 9's three step pictures as screens of a design tool: a top bar, layers on the left, a panel on the right,
artboards on a canvas. The layout is a generic design-tool layout drawn for the deck in its own colours; it is not a
copy of any app's interface, and the pictures are illustrations of the steps, not the working files.
  kv-1  Sketch: the rough (v2) with two alternatives, and comments on it from different teams.
  kv-2  Base art: the chosen art, selected, over a row from the asset library; a comment from the art team.
  kv-3  Rough layout: the type set over the art, the title selected with its spacing measured; its text settings.
Usage: python3 canvas.py <key visual> <sketch .webp, 1600x900, no pen> <deck img folder> <deck fonts folder> <out folder>
Each picture is 1368 x 1108: twice the slide's frame (684 x 554), so the frame shows it whole."""
import asyncio, base64, io, os, sys
import numpy as np, cv2
from PIL import Image
from playwright.async_api import async_playwright

KV, SKETCH, IMG, FONTS, OUT = sys.argv[1:6]
W, H = 1368, 1108
TOP, LW, RW = 56, 232, 268                       # top bar height, left panel width, right panel width
CX0, CX1 = LW, W - RW                            # the canvas, between the panels
AB = dict(x=LW + 18, y=TOP + 44, w=CX1 - LW - 36)  # the main artboard
AB['h'] = AB['w'] * 9 / 16

def uri(im, fmt='JPEG', q=88):
    b = io.BytesIO(); im.save(b, fmt, quality=q); return f'data:image/{fmt.lower()};base64,' + base64.b64encode(b.getvalue()).decode()
def font(name): return 'data:font/woff2;base64,' + base64.b64encode(open(os.path.join(FONTS, name), 'rb').read()).decode()

kv = cv2.cvtColor(cv2.resize(cv2.imread(KV), (1600, 900), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
WORDS = [(.02, .05, .17, .17), (.40, .50, .60, .61), (.24, .63, .70, .93), (.82, .965, 1, 1)]
m = np.zeros((900, 1600), np.float32)
for x0, y0, x1, y1 in WORDS: cv2.rectangle(m, (int(x0 * 1600), int(y0 * 900)), (int(x1 * 1600), int(y1 * 900)), 1, -1)
m = cv2.GaussianBlur(m, (0, 0), 30)[..., None]
base = (cv2.GaussianBlur(kv, (0, 0), 44) * m + cv2.GaussianBlur(kv, (0, 0), 1.2) * (1 - m)).astype(np.uint8)   # the art with its words smeared away
BASE = uri(Image.fromarray(base).resize((960, 540), Image.LANCZOS))
SK = uri(Image.open(SKETCH).convert('RGB').resize((960, 540), Image.LANCZOS))
def crop(name, box):
    im = Image.open(os.path.join(IMG, name)).convert('RGB'); w, h = im.size
    return uri(im.crop((int(box[0] * w), int(box[1] * h), int(box[2] * w), int(box[3] * h))).resize((360, 202), Image.LANCZOS))
LIB = [('overture_keyart.png', uri(Image.fromarray(base).crop((240, 0, 1360, 630)).resize((360, 202), Image.LANCZOS)), True),
       ('rerun_keyart.png', crop('hg-1.jpg', (.30, .02, .98, .45)), False),
       ('palesea_keyart.png', crop('hg-2.jpg', (.02, .02, .70, .45)), False)]

# ---------- pieces of interface, all drawn for this deck ----------
S = 'fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"'
ICON = {
 'move': f'<path d="M6 4l11 6.500-4.800 1.200L10.500 17z" {S}/>',
 'frame': f'<path d="M7 3v18M17 3v18M3 7h18M3 17h18" {S}/>',
 'rect': f'<rect x="4.500" y="5.500" width="15" height="13" rx="1.500" {S}/>',
 'pen': f'<path d="M12 3l6 8-6 9-6-9z" {S}/><circle cx="12" cy="11" r="1.400" fill="currentColor"/>',
 'text': f'<path d="M5.500 7V5h13v2M12 5v14M9.500 19h5" {S}/>',
 'hand': f'<path d="M8 12V6.500a1.300 1.300 0 0 1 2.600 0V11M10.600 10V5a1.300 1.300 0 0 1 2.600 0v5M13.200 10V6a1.300 1.300 0 0 1 2.600 0v6M15.800 11V8.500a1.300 1.300 0 0 1 2.600 0V14c0 3.600-2.600 6-6 6-2.600 0-4-1.200-5.400-3.200L5 13.500a1.300 1.300 0 0 1 2.200-1.400L8 13.300" {S}/>',
 'comment': f'<path d="M5 18.500V7a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2H8.500z" {S}/>',
 'img': f'<rect x="4" y="5" width="16" height="14" rx="1.500" {S}/><path d="m4 16 4.500-4.500 3.500 3.500 2.500-2.500L20 18" {S}/>',
 'group': f'<rect x="4" y="5" width="16" height="14" rx="1.500" {S} stroke-dasharray="2.500 2.500"/>',
 'chev': f'<path d="m9 6 6 6-6 6" {S}/>', 'chevd': f'<path d="m6 9 6 6 6-6" {S}/>',
 'grid': f'<path d="M4 4h16v16H4zM9.300 4v16M14.700 4v16" {S}/>',
}
def ic(name, size=22, cls=''): return f'<svg class="ic {cls}" viewBox="0 0 24 24" width="{size}" height="{size}">{ICON[name]}</svg>'
TEAMS = {'ZD': ('Zikang', 'av-me'), 'AR': ('Art team', 'av-ink'), 'ED': ('Editorial', 'av-mid'), 'MK': ('Marketing', 'av-line')}
def av(k, size=30): return f'<i class="av {TEAMS[k][1]}" style="width:{size}px;height:{size}px;font-size:{size * .38:.0f}px">{k}</i>'

def topbar(active):
    tools = ''.join(f'<span class="tool{" on" if t == active else ""}">{ic(t)}</span>' for t in ('move', 'frame', 'rect', 'pen', 'text', 'hand', 'comment'))
    return f'''<header class="top"><div class="tools">{tools}</div><p class="file"><span>Arknights TC</span> / Sidestory KV</p>
      <div class="who">{''.join(av(k, 30) for k in ('ZD', 'AR', 'ED', 'MK'))}<span class="zoom">50%</span></div></header>'''
def layers(rows):
    out = ''
    for depth, icon, name, state in rows:
        out += f'<li class="{state}" style="padding-left:{14 + depth * 22}px">{ic("chevd" if state.startswith("open") else ("chev" if depth == 0 else icon), 16 if depth == 0 else 18, "sm")}{ic(icon, 18) if depth == 0 else ""}<span>{name}</span></li>'
    return f'''<aside class="left"><nav class="tabs"><b>Layers</b><span>Assets</span></nav>
      <p class="ph">Pages</p><ul class="pages"><li class="sel">Sidestory KV</li><li>Archive</li></ul>
      <p class="ph">Layers</p><ul class="tree">{out}</ul></aside>'''
def fields(sec):
    out = ''
    for title, rows in sec:
        out += f'<section><p class="sh">{title}</p>'
        for r in rows: out += '<div class="row">' + ''.join(f'<span class="fld{" wide" if len(r) == 1 else ""}"><i>{k}</i>{v}</span>' for k, v in r) + '</div>'
        out += '</section>'
    return out
def right_design(sec): return f'<aside class="right"><nav class="tabs"><b>Design</b><span>Export</span></nav>{fields(sec)}</aside>'
def right_comments(items):
    li = ''.join(f'''<li><div class="ch">{av(k, 30)}<b>{TEAMS[k][0]}</b><span>{t}</span></div><p>{txt}</p>{f'<span class="rep">{r} replies</span>' if r else ''}</li>''' for k, t, txt, r in items)
    return f'<aside class="right"><nav class="tabs"><b>Comments</b><span>{len(items)} on this page</span></nav><ul class="cm">{li}</ul></aside>'
def pin(k, x, y, num=None): return f'<span class="pin" style="left:{x}px;top:{y}px">{av(k, 30)}</span>'
def card(k, x, y, w, t, txt): return f'<div class="card" style="left:{x}px;top:{y}px;width:{w}px"><div class="ch">{av(k, 26)}<b>{TEAMS[k][0]}</b><span>{t}</span></div><p>{txt}</p></div>'
def label(x, y, txt, sel=False): return f'<p class="ab-l{" sel" if sel else ""}" style="left:{x}px;top:{y - 24}px">{txt}</p>'
def selbox(x, y, w, h, badge):
    hs = ''.join(f'<i style="left:{a}px;top:{b}px"></i>' for a, b in ((-5, -5), (w - 5, -5), (-5, h - 5), (w - 5, h - 5)))
    return f'<div class="selbox" style="left:{x}px;top:{y}px;width:{w}px;height:{h}px">{hs}<b>{badge}</b></div>'

def mini(kind):                                                    # a quick alternative rough, in pencil
    r = np.random.default_rng(3 + kind)
    def j(pts, a=1.2): return ' '.join(f'{x + r.normal(0, a):.1f},{y + r.normal(0, a):.1f}' for x, y in pts)
    def loops(x0, x1, y, rr, step):
        t = np.arange(0, (x1 - x0) / step * 2 * np.pi, .4); return j(np.c_[x0 + t * step / (2 * np.pi) - rr * .55 * np.sin(t), y - rr * np.cos(t)], .4)
    fx, tx = (120, 300) if kind == 1 else (200, 200)
    fy = 70 if kind == 1 else 120
    P = [j([(fx + 20 * np.cos(t), fy + 26 * np.sin(t)) for t in np.linspace(-.3, 2 * np.pi + .2, 22)], .8),             # head
         j([(fx - 60, fy + 52), (fx, fy + 36), (fx + 60, fy + 52)]), j([(fx - 60, fy + 52), (fx - 130, fy + 120)]), j([(fx + 60, fy + 52), (fx + 140, fy + 116)]),
         j([(fx - 130, fy + 120), (fx - 40, fy + 140), (fx + 40, fy + 142), (fx + 140, fy + 116)])]
    if kind == 1: P += [j([(246, 74), (380, 74), (380, 150), (246, 150), (246, 74)]), loops(258, 368, 108, 14, 22), loops(262, 360, 176, 8, 16)]
    else: P += [j([(70, 26), (330, 26), (330, 74), (70, 74), (70, 26)]), loops(84, 316, 50, 13, 24), loops(130, 270, 92, 7, 15)]
    return f'''<svg viewBox="0 0 400 225" class="mini"><g fill="none" stroke="#34332f" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" filter="url(#pc)" opacity=".8">
      {''.join(f'<polyline points="{p}"/>' for p in P)}</g></svg>'''

CSS = f"""@font-face{{font-family:I;font-weight:400;src:url({font('inter-latin-400-normal.woff2')})}}
@font-face{{font-family:I;font-weight:500;src:url({font('inter-latin-500-normal.woff2')})}}
@font-face{{font-family:I;font-weight:600;src:url({font('inter-latin-600-normal.woff2')})}}
@font-face{{font-family:I;font-weight:700;src:url({font('inter-latin-700-normal.woff2')})}}
*{{box-sizing:border-box;margin:0;padding:0;list-style:none}}html,body{{width:{W}px;height:{H}px;overflow:hidden}}
body{{position:relative;font-family:I,'Noto Sans CJK TC',sans-serif;color:#0B0B0B;-webkit-font-smoothing:antialiased;background:#E7E6E2}}
.canvas{{position:absolute;left:{CX0}px;right:{RW}px;top:{TOP}px;bottom:0;background:#E7E6E2;background-image:radial-gradient(#CFCEC9 1.1px,transparent 1.3px);background-size:22px 22px;overflow:hidden}}
.top{{position:absolute;left:0;right:0;top:0;height:{TOP}px;display:flex;align-items:center;justify-content:space-between;padding:0 14px;background:#161615;color:#E9E9E6}}
.tools{{display:flex;gap:4px}}.tool{{display:flex;align-items:center;justify-content:center;width:40px;height:40px;border-radius:8px;color:#BDBDB8}}
.tool.on{{background:#F2491D;color:#fff}}
.file{{font:500 19px I;color:#fff}}.file span{{color:#9C9C97}}
.who{{display:flex;align-items:center;gap:0}}.who .av{{margin-left:-6px;box-shadow:0 0 0 3px #161615}}
.zoom{{margin-left:18px;font:500 18px I;color:#E9E9E6}}
.av{{display:inline-flex;align-items:center;justify-content:center;flex:none;border-radius:50%;font-style:normal;font-weight:600;line-height:1}}
.av-me{{background:#F2491D;color:#fff}}.av-ink{{background:#0B0B0B;color:#fff}}.av-mid{{background:#6B6B67;color:#fff}}.av-line{{background:#fff;color:#0B0B0B;box-shadow:inset 0 0 0 2px #0B0B0B}}
aside{{position:absolute;top:{TOP}px;bottom:0;background:#FFFFFF;font-size:18px}}
.left{{left:0;width:{LW}px;border-right:1px solid #DDDDD9}}.right{{right:0;width:{RW}px;border-left:1px solid #DDDDD9}}
.tabs{{display:flex;gap:18px;align-items:baseline;padding:16px 16px 14px;border-bottom:1px solid #EAEAE6;font:600 18px I}}.tabs span{{font-weight:500;color:#6B6B67;font-size:16px}}
.ph{{padding:14px 16px 6px;font:600 15px I;color:#6B6B67}}
.pages li{{padding:7px 16px;font:500 17px I}}.pages .sel{{font-weight:600}}
.tree li{{display:flex;align-items:center;gap:7px;height:36px;padding-right:10px;font:500 17px I;white-space:nowrap;overflow:hidden}}
.tree li span{{overflow:hidden;text-overflow:ellipsis}}
.tree li.open,.tree li.open-sel{{font-weight:600}}
.tree li.sel,.tree li.open-sel{{background:#FBE3DB;color:#C8340F}}
.ic{{flex:none}}.ic.sm{{color:#6B6B67}}
section{{padding:14px 16px 12px;border-bottom:1px solid #EAEAE6}}.sh{{margin-bottom:10px;font:600 16px I}}
.row{{display:flex;gap:8px;margin-top:8px}}.fld{{display:flex;gap:8px;align-items:center;flex:1;height:34px;padding:0 10px;border-radius:6px;background:#F2F2EF;font:500 16px I;white-space:nowrap;overflow:hidden}}
.fld i{{font-style:normal;color:#6B6B67}}
.sw{{display:inline-block;width:18px;height:18px;border-radius:4px;box-shadow:inset 0 0 0 1px rgba(0,0,0,.15)}}
.cm li{{padding:14px 16px;border-bottom:1px solid #EAEAE6}}
.ch{{display:flex;align-items:center;gap:9px;font:600 16px I}}.ch span{{margin-left:auto;font-weight:500;color:#6B6B67;font-size:14px}}
.cm p{{margin-top:8px;font:400 16px/1.42 I;color:#0B0B0B}}.rep{{display:block;margin-top:6px;font:500 14px I;color:#C8340F}}
.ab-l{{position:absolute;font:500 15px I;color:#6B6B67;white-space:nowrap}}.ab-l.sel{{color:#C8340F;font-weight:600}}
.board{{position:absolute;overflow:hidden;background:#fff;box-shadow:0 1px 3px rgba(0,0,0,.18)}}
.board img{{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}}
.mini{{position:absolute;inset:0;width:100%;height:100%;background:#F3F0E8}}
.selbox{{position:absolute;border:2px solid #F2491D;pointer-events:none}}
.selbox i{{position:absolute;width:10px;height:10px;background:#fff;border:2px solid #F2491D}}
.selbox b{{position:absolute;left:50%;bottom:-34px;transform:translateX(-50%);padding:4px 8px;border-radius:5px;background:#F2491D;color:#fff;font:600 14px I;white-space:nowrap}}
.pin{{position:absolute;padding:3px;border-radius:50% 50% 50% 4px;background:#fff;box-shadow:0 6px 16px -4px rgba(0,0,0,.45)}}
.card{{position:absolute;padding:12px 14px 13px;border-radius:10px;background:#fff;box-shadow:0 14px 30px -10px rgba(0,0,0,.45)}}
.card p{{margin-top:7px;font:400 15px/1.4 I}}
.red{{position:absolute;background:#F2491D}}.redt{{position:absolute;padding:2px 6px;border-radius:4px;background:#F2491D;color:#fff;font:600 13px I}}
.lib{{position:absolute;padding:14px;border-radius:10px;background:#fff;box-shadow:0 1px 3px rgba(0,0,0,.18)}}
.lib h4{{font:600 16px I;margin-bottom:12px}}.lib ul{{display:flex;gap:14px}}.lib li{{position:relative;width:{(AB['w'] - 28 - 28) / 3:.1f}px}}
.lib .th{{position:relative;aspect-ratio:16/9;border-radius:6px;overflow:hidden;background:#ddd}}.lib img{{width:100%;height:100%;object-fit:cover;display:block}}
.lib li p{{margin-top:7px;font:500 14px I;color:#4B4B4B;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.lib li.pick .th{{outline:3px solid #F2491D;outline-offset:2px}}
.tick{{position:absolute;right:8px;top:8px;width:30px;height:30px;border-radius:50%;background:#F2491D;display:flex;align-items:center;justify-content:center}}
.type{{position:absolute;inset:0;color:#fff;text-align:center;text-shadow:0 2px 10px rgba(0,0,0,.45)}}
.type p{{position:absolute;left:0;right:0;white-space:nowrap}}
"""
SVGDEFS = '''<svg width="0" height="0" style="position:absolute"><filter id="pc" x="-2%" y="-2%" width="104%" height="104%"><feTurbulence type="fractalNoise" baseFrequency="1.1" numOctaves="1" seed="3" result="n"/><feColorMatrix in="n" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 -1.3 1.25" result="g"/><feComposite in="SourceGraphic" in2="g" operator="in"/></filter></svg>'''
A = AB; ax, ay, aw, ah = A['x'] - CX0, A['y'] - TOP, A['w'], A['h']     # artboard in canvas coordinates
LOW = ay + ah + 58                                                       # where the second row on the canvas starts

def page(top, left, canvas, right):
    return f'<!DOCTYPE html><meta charset="utf-8"><style>{CSS}</style>{SVGDEFS}{top}{left}<div class="canvas">{canvas}</div>{right}'

# ---------- kv-1: the sketch, with comments from the teams ----------
mw = (aw - 24) / 2; mh = mw * 9 / 16
c1 = (label(ax, ay, 'KV rough · v2', True) + f'<div class="board" style="left:{ax}px;top:{ay}px;width:{aw}px;height:{ah}px"><img src="{SK}"></div>'
      + f'<div class="selbox" style="left:{ax}px;top:{ay}px;width:{aw}px;height:{ah}px;border-width:2px"></div>'
      + label(ax, LOW, 'KV rough · v1') + f'<div class="board" style="left:{ax}px;top:{LOW}px;width:{mw}px;height:{mh}px">{mini(1)}</div>'
      + label(ax + mw + 24, LOW, 'KV rough · v3') + f'<div class="board" style="left:{ax + mw + 24}px;top:{LOW}px;width:{mw}px;height:{mh}px">{mini(3)}</div>'
      + pin('MK', ax + aw * .55, ay + ah * .12) + pin('AR', ax + aw * .80, ay + ah * .50) + pin('ED', ax + aw * .70, ay + ah * .70)
      + pin('ZD', ax + mw * .75, LOW + mh * .22)
      + card('ED', ax + aw * .44, ay + ah * .78, 300, '2h', 'The TC title is six characters. Leave a line under it for the English name.'))
k1 = page(topbar('comment'),
          layers([(0, 'frame', 'KV rough · v2', 'open-sel'), (1, 'group', 'Notes', ''), (1, 'group', 'Type rough', ''), (1, 'group', 'Figure rough', ''), (1, 'img', 'Paper', ''),
                  (0, 'frame', 'KV rough · v1', ''), (0, 'frame', 'KV rough · v3', ''), (0, 'frame', 'Base art', ''), (0, 'frame', 'KV layout · v1', '')]),
          c1,
          right_comments([('MK', '3h', 'Keep the face clear of type: it is what stops the scroll on a phone.', 0),
                          ('AR', '2h', 'The cape can sweep further right. There is a wider crop of this art.', 1),
                          ('ED', '2h', 'The TC title is six characters. Leave a line under it for the English name.', 0),
                          ('ZD', '1h', 'Going with v2. v1 is parked: the title fights the figure.', 2)]))

# ---------- kv-2: base art, chosen from the library with the art team ----------
lib_h = 14 + 22 + (aw - 56) / 3 * 9 / 16 + 7 + 18 + 14
lis = ''.join(f'''<li class="{'pick' if p else ''}"><div class="th"><img src="{u}">{'<span class="tick"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.500l4.300 4.300L19 7.500"/></svg></span>' if p else ''}</div><p>{n}</p></li>''' for n, u, p in LIB)
c2 = (label(ax, ay, 'Base art · overture_keyart.png', True) + f'<div class="board" style="left:{ax}px;top:{ay}px;width:{aw}px;height:{ah}px"><img src="{BASE}"></div>'
      + selbox(ax, ay, aw, ah, '1920 × 1080')
      + f'<div class="lib" style="left:{ax}px;top:{LOW}px;width:{aw}px"><h4>Asset library · Sidestory</h4><ul>{lis}</ul></div>'
      + pin('AR', ax + aw * .30, LOW + 44) + card('AR', ax + aw * .36, LOW + 70, 330, '4h', 'This one: the figure sits high and leaves the lower third open for the title.'))
k2 = page(topbar('move'),
          layers([(0, 'frame', 'KV rough · v2', ''), (0, 'frame', 'Base art', 'open'), (1, 'img', 'overture_keyart.png', 'sel'),
                  (0, 'frame', 'Asset library', 'open'), (1, 'img', 'overture_keyart.png', ''), (1, 'img', 'rerun_keyart.png', ''), (1, 'img', 'palesea_keyart.png', ''), (0, 'frame', 'KV layout · v1', '')]),
          c2,
          right_design([('Image', [[('W', '1920'), ('H', '1080')], [('X', '0'), ('Y', '0')]]),
                        ('Fill', [[('', '<span class="sw" style="background:linear-gradient(135deg,#C9A15A,#4B3A28)"></span> Image · Fill')]]),
                        ('Layer', [[('', 'Normal'), ('', '100%')]]),
                        ('Source', [[('', 'Art team library')]]), ('Export', [[('', 'PNG'), ('', '1x')]])]))

# ---------- kv-3: the type set over the art, the title selected and measured ----------
def ty(y, size, txt, ls='0', w=900, fam="'Noto Sans CJK TC'"): return f'<p style="top:{y * ah:.1f}px;font:{w} {size * ah / 900:.1f}px/1 {fam};letter-spacing:{ls}">{txt}</p>'
TYPE = ('<div class="type">' + ty(.515, 34, '[活動預告]', '.04em', 500) + ty(.575, 18, 'SIDESTORY', '.42em', 600, 'I')
        + ty(.665, 96, '追跡日落以西', '.04em') + ty(.79, 40, 'ENDING A GRAND OVERTURE', '.04em', 700, 'I') + ty(.865, 38, '限時活動即將開啟', '.08em', 700) + '</div>'
        + f'<span style="position:absolute;left:{.03 * aw}px;top:{.07 * ah}px;width:{.11 * aw}px;height:{.08 * ah}px;border:2px dashed rgba(255,255,255,.8);display:flex;align-items:center;justify-content:center;color:#fff;font:500 13px I">Logo</span>')
tx0, tx1, ty0, ty1 = ax + .285 * aw, ax + .715 * aw, ay + .655 * ah, ay + .775 * ah
red = (f'<i class="red" style="left:{ax + aw / 2}px;top:{ty1}px;width:2px;height:{.785 * ah + ay - ty1 + 1:.1f}px"></i>'
       + f'<span class="redt" style="left:{ax + aw / 2 + 8}px;top:{ty1 - 2}px">16</span>'
       + f'<i class="red" style="left:{ax + aw / 2}px;top:{ay + .618 * ah}px;width:2px;height:{ty0 - ay - .618 * ah:.1f}px"></i>'
       + f'<span class="redt" style="left:{ax + aw / 2 + 8}px;top:{ay + .615 * ah}px">24</span>'
       + f'<i class="red" style="left:{ax}px;top:{ay + .72 * ah}px;width:{tx0 - ax:.1f}px;height:1px;opacity:.6"></i>'
       + f'<i class="red" style="left:{tx1}px;top:{ay + .72 * ah}px;width:{ax + aw - tx1:.1f}px;height:1px;opacity:.6"></i>'
       + f'<i class="red" style="left:{ax + aw / 2 - 1}px;top:{ay}px;width:1px;height:{ah}px;opacity:.35"></i>')
def lockup():                                                     # the title's three tiers at 200%, with their spacing
    z, rx, ry = 2.0, .25, .49                                     # zoom, and the top left of the area shown, as fractions of the artboard
    bw, bh = aw, (H - TOP) - LOW - 34
    inner = (f'<div style="position:absolute;left:{-rx * aw * z:.1f}px;top:{-ry * ah * z:.1f}px;width:{aw}px;height:{ah}px;transform:scale({z});transform-origin:0 0">'
             f'<img src="{BASE}" style="position:absolute;inset:0;width:100%;height:100%;object-fit:cover">{TYPE}</div>')
    marks = ''
    for y0, y1, t in ((.618, .665, '24'), (.775, .79, '16'), (.83, .865, '20')):
        top_ = (y0 - ry) * ah * z; h_ = (y1 - y0) * ah * z
        marks += (f'<i class="red" style="left:{bw / 2:.1f}px;top:{top_:.1f}px;width:2px;height:{h_:.1f}px"></i>'
                  f'<span class="redt" style="left:{bw / 2 + 8:.1f}px;top:{top_ + h_ / 2 - 10:.1f}px">{t}</span>')
    return (label(ax, LOW, 'Title lock-up · 200%') + f'<div class="board" style="left:{ax}px;top:{LOW}px;width:{bw:.1f}px;height:{bh:.1f}px;background:#111">{inner}{marks}</div>')
c3 = (label(ax, ay, 'KV layout · v1', False) + f'<div class="board" style="left:{ax}px;top:{ay}px;width:{aw}px;height:{ah}px"><img src="{BASE}">{TYPE}</div>'
      + red + selbox(tx0, ty0, tx1 - tx0, ty1 - ty0, 'W 826 H 112')
      + lockup()
      + card('ED', ax + aw - 356, ay + 14, 342, '20m', 'Label, title and the English name match the approved copy.')
      + card('ZD', ax + 14, ay + 14, 342, '12m', 'Title up 4%, tiers 24 / 16 apart. Sending to the artists.'))
k3 = page(topbar('text'),
          layers([(0, 'frame', 'KV layout · v1', 'open'), (1, 'text', '[活動預告]', ''), (1, 'text', 'SIDESTORY', ''), (1, 'text', '追跡日落以西', 'sel'),
                  (1, 'text', 'ENDING A GRAND OVERTURE', ''), (1, 'text', '限時活動即將開啟', ''), (1, 'group', 'Logo', ''), (1, 'img', 'overture_keyart.png', ''), (0, 'frame', 'Base art', '')]),
          c3,
          right_design([('Text', [[('', 'Noto Sans TC')], [('', 'Black'), ('', '120')], [('A', 'Auto'), ('|A|', '4%')]]),
                        ('Align', [[('', 'Centre'), ('', 'Middle')]]),
                        ('Fill', [[('', '<span class="sw" style="background:#fff"></span> FFFFFF')]]),
                        ('Effects', [[('', 'Drop shadow · 45%')]]), ('Export', [[('', 'PNG'), ('', '1x')]])]))

async def main():
    os.makedirs(OUT, exist_ok=True)
    async with async_playwright() as p:
        br = await p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--no-sandbox'])
        page_ = await (await br.new_context(viewport={'width': W, 'height': H})).new_page()
        for k, html in enumerate((k1, k2, k3), 1):
            await page_.set_content(html); await page_.wait_for_timeout(600)
            im = Image.open(io.BytesIO(await page_.screenshot(type='png'))).convert('RGB')
            f = os.path.join(OUT, f'kv-{k}.webp'); im.save(f, quality=86, method=6); print(f, im.size, os.path.getsize(f) // 1024, 'KB')
        await br.close()
asyncio.run(main())
