"""Put the transparent patch render on a dark ground with a soft shadow: python3 compose.py <in.png> <out.jpg> <width>"""
import sys
from PIL import Image, ImageFilter, ImageDraw
src, out, width = sys.argv[1], sys.argv[2], int(sys.argv[3])
im = Image.open(src).convert('RGBA'); W, H = im.size
# ground: near-black with a soft pool of light, so the dark thread edges still separate from it
g = Image.new('L', (W, H), 0); d = ImageDraw.Draw(g)
d.ellipse((-W * .15, -H * .7, W * 1.05, H * 1.25), fill=255)
g = g.filter(ImageFilter.GaussianBlur(W * .16))
ground = Image.composite(Image.new('RGB', (W, H), (46, 46, 44)), Image.new('RGB', (W, H), (16, 16, 15)), g)
# shadow: the patches' own outline, blurred and dropped a little
a = im.split()[3]
sh = Image.new('L', (W, H), 0); sh.paste(a, (int(W * .004), int(W * .010)))
soft = sh.filter(ImageFilter.GaussianBlur(W * .012)); tight = sh.filter(ImageFilter.GaussianBlur(W * .003))
ground = Image.composite(Image.new('RGB', (W, H), (0, 0, 0)), ground, soft.point(lambda v: int(v * .75)))
ground = Image.composite(Image.new('RGB', (W, H), (0, 0, 0)), ground, tight.point(lambda v: int(v * .45)))
ground.paste(im, (0, 0), im)
ground = ground.resize((width, round(H * width / W)), Image.LANCZOS)
ground.save(out, quality=90, optimize=True, progressive=True)
print(out, ground.size)
