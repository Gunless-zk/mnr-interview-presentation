"""Write the Arknights feed module (slide 10) as one self-contained HTML file: its markup, its styles and its script,
taken from the deck's own sources, with every picture inlined. Opens on its own in a browser, no deck needed.
Usage: python3 tools/export-feed-module.py <out .html>"""
import base64, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC, OUT = os.path.join(ROOT, 'src'), sys.argv[1]
slides = open(os.path.join(SRC, 'slides.html'), encoding='utf-8').read()
tpl = open(os.path.join(SRC, 'template.html'), encoding='utf-8').read()

def data_uri(rel):
    ext = rel.rsplit('.', 1)[1].lower(); mime = {'jpg': 'image/jpeg', 'jpeg': 'image/jpeg', 'png': 'image/png', 'webp': 'image/webp', 'svg': 'image/svg+xml'}[ext]
    return f'data:{mime};base64,' + base64.b64encode(open(os.path.join(SRC, 'img', rel), 'rb').read()).decode()

# the slide's markup, from its opening tag to its notes
i = slides.index('data-label="Arknights posts, in the feed"'); a = slides.rindex('<section', 0, i); b = slides.index('<aside class="notes">', a)
markup = slides[a:b].rstrip() + '\n</section>'
# pictures named by data-like live on other slides (data-pic): find each one's file and inline it here
pic = dict(re.findall(r'data-pic="([^"]+)" src="@img/([^"]+)"', slides))
for name, rel in re.findall(r'data-pic="([^"]+)" src="@img/([^"]+)"', markup):        # pictures the slide carries itself
    markup = markup.replace(f'data-pic="{name}" src="@img/{rel}"', f'data-like="{name}"')
used = sorted(set(re.findall(r'data-like="([^"]+)"', markup)))
PICS = '{' + ','.join(f'"{n}":"{data_uri(pic[n])}"' for n in used) + '}'                   # each picture once; the script hands it out
markup = re.sub(r'src="@img/([^"]+)"', lambda m: f'src="{data_uri(m.group(1))}"', markup)
markup = markup.replace('class="slide pd"', 'class="slide pd is-active is-in"')

# styles: the tokens, the type of the left column, and every rule of the module
root = re.search(r':root\{.*?\n\}', tpl, re.S).group(0)
want = ('.kick', '.pd-l', '.pd-title', '.pd-lead', '.kd', '.fd', '.fz', '.pub', '.todo', '.slide.is-in .a-', '@keyframes rise', '@keyframes fade', '@keyframes pop', '@keyframes reveal', '.slide{--ink-2')
css = [l for l in tpl.split('\n') if l.startswith(want) and not l.startswith('.slide.is-in .a-card')]
# the script: the feed, and the small helpers it uses
feed = re.search(r'\nfunction makeFeed\(root, slide\) \{.*?\n\}\n', tpl, re.S).group(0)
fonts = ''.join(f"@font-face{{font-family:Inter;font-weight:{w};src:url(data:font/woff2;base64,{base64.b64encode(open(os.path.join(SRC, 'fonts', f'inter-latin-{w}-normal.woff2'), 'rb').read()).decode()}) format('woff2')}}\n" for w in (400, 500, 600))

html = f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Arknights posts, in the feed (module)</title>
<style>
/* Arknights feed module, taken from slide 10 of Zikang Deng's interview deck. The phone's interface is drawn for the
   deck (it is not a copy of any app's interface); the graphics in it are the real ones. Captions are grey bars:
   put the real post text in each .fd-cap as a <p>. The module is laid out on a 1280 x 720 stage that scales to fit. */
{fonts}{root}
*,*::before,*::after{{box-sizing:border-box;margin:0;padding:0}}
ol,ul{{list-style:none}}
html,body{{height:100%;background:#E7E6E2}}
body{{display:flex;align-items:center;justify-content:center;font-family:var(--font);color:var(--ink);-webkit-font-smoothing:antialiased}}
button{{font:inherit;color:inherit}}
em{{font-style:normal}}
.wrap{{position:relative;width:1280px;height:720px;transform-origin:50% 50%;flex:none}}
.slide{{position:absolute;inset:0;background:var(--paper);border-radius:14px;overflow:hidden;box-shadow:0 30px 70px -40px rgba(0,0,0,.45)}}
@media (prefers-reduced-motion:reduce){{*,*::before,*::after{{animation:none!important;transition:none!important}}}}
{chr(10).join(css)}
</style>
</head>
<body>
<div class="wrap" id="wrap">
{markup}
</div>
<script>
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const el = (tag, cls, text) => {{ const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }};
const reduced = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
const PICS = {PICS};
$$('img[data-like]').forEach(im => {{ im.src = PICS[im.dataset.like]; }});
{feed}
// the stage scales to the window
const wrap = $('#wrap'); const fit = () => {{ const k = Math.min(innerWidth / 1320, innerHeight / 760, 1.5); wrap.style.transform = `scale(${{k}})`; }};
addEventListener('resize', fit); fit();
// the kinds of post: a row, or the arrow keys, scroll the feed to that kind
const slide = $('.slide'), feed = makeFeed($('[data-feed]', slide), slide); let at = 0;
const go = k => {{ at = Math.max(0, Math.min(feed.n - 1, k)); feed.go(at); }};
$$('.kd-row', slide).forEach((b, i) => b.addEventListener('click', () => go(i)));
addEventListener('keydown', e => {{ if (e.key === 'ArrowRight' || e.key === 'ArrowDown') go(at + 1); else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') go(at - 1); }});
feed.go(0, true); feed.start();
</script>
</body>
</html>
'''
open(OUT, 'w', encoding='utf-8').write(html)
print(OUT, len(html) // 1024, 'KB', len(css), 'style rules')
