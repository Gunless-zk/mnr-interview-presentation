"""The looping animation behind the unlock screen and the cover, made in Blender: a landscape drawn as contour lines.

A mountain stands in the middle with a fire-coloured mark and ring on its summit; lower hills lie all around it, on a
floor of dots with range rings, and every hill is mirrored faintly in the floor. Contour lines are born at each summit
and travel down the slopes; a wave of light leaves the central summit and crosses the whole landscape; dust drifts
upward; and the camera circles the mountain without stopping.

It loops without a seam because the whole scene repeats every third of a turn (TURN): the camera turns exactly that
far in one loop, the lines move down by a whole number of spacings, the wave and the ring pulse a whole number of
times, and the dust rises by exactly the height of its own pattern.

Run with Blender's Python (Blender 5.x):

    pip install bpy                                       # Blender as a Python module, or use an installed Blender:
    python3 tools/cover-loop/make.py <out folder> [--blend] [--frames A-B | --still N,N] [--size WxH] [--spp N] [--gpu]
    blender -b -P tools/cover-loop/make.py -- <out folder> ...

--blend saves cover-loop.blend in the out folder. Frames go to <out folder>/frames/f_0001.png ...; encode them with
tools/cover-loop/encode.sh. Inside a running Blender, call build(scene) and setup_render(scene, ...) instead (see the
end of this file). The terrain is generated here (numpy noise); nothing is downloaded and no add-on is needed.
"""
import math, os, sys, time
import bpy
import numpy as np

FPS, LOOP = 24, 336                    # 14 seconds
TURN = 2 * math.pi / 3                 # the scene repeats every third of a turn; the camera turns this far in one loop
START = math.radians(-12)              # where on its circle the camera starts
LINES, HEAVY = 12, 4                   # contour spacings travelled in one loop; every fourth line is heavier
BEATS = LINES // HEAVY                 # the wave and the ring pulse once for each heavy line born on the summit
SPACING = 0.136                        # height between contour lines
REACH = 34.0                           # how far the floor's dots and the wave go
DUST_H = 5.0                           # the dust rises this far in one loop (the height of its pattern)
BG = (0.003677, 0.003677, 0.003677)    # the deck's dark ground, #0C0C0C, in linear light
PAPER = (0.913, 0.913, 0.896)          # the deck's paper white, #F5F5F3
FIRE = (0.887, 0.067, 0.012)           # the deck's accent, #F2491D


# ---------- terrain: height fields from layered noise ----------
def perlin(x, y, seed):
    rng = np.random.default_rng(seed)
    perm = rng.permutation(256); perm = np.concatenate([perm, perm])
    ang = rng.uniform(0, 2 * np.pi, 256); gx, gy = np.cos(ang), np.sin(ang)
    xi, yi = np.floor(x).astype(int), np.floor(y).astype(int)
    xf, yf = x - xi, y - yi; xi &= 255; yi &= 255
    u, v = xf * xf * xf * (xf * (xf * 6 - 15) + 10), yf * yf * yf * (yf * (yf * 6 - 15) + 10)
    def dot(ix, iy, dx, dy):
        h = perm[perm[ix] + iy]; return gx[h] * dx + gy[h] * dy
    a, b = dot(xi, yi, xf, yf), dot(xi + 1, yi, xf - 1, yf)
    c, d = dot(xi, yi + 1, xf, yf - 1), dot(xi + 1, yi + 1, xf - 1, yf - 1)
    return (a + u * (b - a)) + v * ((c + u * (d - c)) - (a + u * (b - a)))

def fbm(x, y, seed, octaves, gain=0.5, lac=2.0, ridged=False):
    out, amp, norm = 0.0, 1.0, 0.0
    for o in range(octaves):
        n = perlin(x, y, seed + 17 * o)
        out = out + amp * ((1 - np.abs(n) * 2.2) if ridged else n * 1.6); norm += amp
        amp *= gain; x, y = x * lac + 31.7, y * lac - 12.3
    return out / norm

def turned(x, y, a):
    return x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)

def height_field(n, radius, height, seed, threefold=False):
    """A mountain as a grid of heights. With `threefold`, it looks the same after a third of a turn about its middle
    (the noise is averaged over the three turned copies of the plan), which the central mountain needs to loop."""
    xs = np.linspace(-radius, radius, n); X, Y = np.meshgrid(xs, xs)
    turns = (0, TURN, 2 * TURN) if threefold else (0,)
    def warp(x, y): return fbm(x * 0.28, y * 0.28, seed + 1, 3), fbm(x * 0.28 + 40, y * 0.28 + 40, seed + 2, 3)
    wx = wy = 0.0
    for a in turns:
        ux, uy = warp(*turned(X, Y, a)); bx, by = turned(ux, uy, -a); wx, wy = wx + bx, wy + by
    k = 1.5 / 3 if threefold else 1.0
    Xw, Yw = X + 0.3 * radius * wx * k, Y + 0.3 * radius * wy * k                    # warp the plan, so the foot is not a circle
    r = np.hypot(Xw, Yw) / radius
    a = 0.13; cone = (np.sqrt(1 + a * a) - np.sqrt(r * r + a * a)) / (np.sqrt(1 + a * a) - a)      # a cone with a rounded tip; below zero outside the foot
    def both(x, y): return (fbm(x * 2.0 / radius, y * 2.0 / radius, seed + 3, 2, gain=0.34, ridged=True), fbm(x * 4.4 / radius, y * 4.4 / radius, seed + 4, 2, gain=0.4))
    ridges = detail = 0.0
    for t in turns:
        rg, dt = both(*turned(Xw, Yw, t)); ridges, detail = ridges + rg / len(turns), detail + dt / len(turns)
    if threefold: ridges = 0.5 + 1.6 * (ridges - 0.5)                                # averaging flattens the noise: bring its contrast back
    ridges = np.clip(ridges, 0, 1); up = np.clip(cone, 0, None)
    h = np.where(cone > 0, up ** 1.06, cone) * (0.6 + 0.4 * ridges) + 0.014 * up ** 0.7 * detail
    for _ in range(max(2, n // 60)):                                                 # soften: the lines should read as drawn curves
        p = np.pad(h, 1, mode='edge'); h = (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:] + 4 * p[1:-1, 1:-1]) / 8
    h = np.clip(h, 0, None)                                                          # cut at the floor after softening, so the foot keeps its slope
    return X, Y, h / h.max() * height

def terrain_mesh(name, n, radius, height, seed, threefold=False):
    X, Y, Z = height_field(n, radius, height, seed, threefold)
    verts = np.stack([X, Y, Z], -1).reshape(-1, 3)
    i = np.arange(n * n).reshape(n, n)
    quads = np.stack([i[:-1, :-1], i[:-1, 1:], i[1:, 1:], i[1:, :-1]], -1).reshape(-1, 4)
    quads = quads[(Z.reshape(-1)[quads] > 0).any(1)]                                 # nothing where the ground is flat: the floor shows there
    me = bpy.data.meshes.new(name); me.from_pydata(verts.tolist(), [], quads.tolist()); me.update()
    me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
    return me

def place(scene, name, data, at=(0, 0, 0), turn=0.0, parent=None):
    ob = bpy.data.objects.new(name, data); scene.collection.objects.link(ob)
    ob.location = at; ob.rotation_euler.z = turn; ob.parent = parent; return ob

def hills_plan(seed=5, count=14):
    """Where the lower hills stand, for one third of the circle: (distance, angle, radius, height, seed). They keep clear
    of the central mountain, of the ground the camera sees at the bottom of the picture, and of each other."""
    rng = np.random.default_rng(seed); out = []
    for _ in range(4000):
        if len(out) == count: break
        d = float(rng.uniform(10.5, 32.0)); a = float(rng.uniform(0, TURN)); rad = float(rng.uniform(1.3, 3.2)) * min(1.2, max(0.5, (d - 7.0) / 12.0))       # small near the middle, larger far away
        if d - rad < 8.8: continue
        spots = [(q[0], q[1] + k * TURN, q[2]) for q in out for k in (-1, 0, 1)] + [(d, a + k * TURN, rad) for k in (-1, 1)]
        if any(math.hypot(d * math.cos(a) - e * math.cos(b), d * math.sin(a) - e * math.sin(b)) < (rad + s) * 0.9 for e, b, s in spots): continue
        out.append((d, a, rad, float(rng.uniform(0.34, 0.6)) * rad, int(rng.integers(1, 10 ** 6))))
    return out


# ---------- materials ----------
def math_node(nt, op, a, b=None, c=None, clamp=False):
    n = nt.nodes.new('ShaderNodeMath'); n.operation = op; n.use_clamp = clamp
    for k, v in enumerate((a, b, c)):
        if v is None: continue
        if isinstance(v, (int, float)): n.inputs[k].default_value = v
        else: nt.links.new(v, n.inputs[k])
    return n.outputs[0]

def mix_color(nt, fac, a, b, clamp=True):
    n = nt.nodes.new('ShaderNodeMix'); n.data_type = 'RGBA'; n.clamp_factor = clamp; n.clamp_result = False       # unclamped, a factor above 1 gives more light than b
    for sock, v in ((n.inputs['Factor'], fac), (n.inputs['A'], a), (n.inputs['B'], b)):
        if hasattr(v, 'links'): nt.links.new(v, sock)
        else: sock.default_value = v if isinstance(v, float) else (*v, 1.0)
    return n.outputs['Result']

def layer_number(nt, name):
    """One of the animated numbers kept on the view layer (flow, wave, wave_amp, pulse), for a material to read."""
    n = nt.nodes.new('ShaderNodeAttribute'); n.attribute_type = 'VIEW_LAYER'; n.attribute_name = name; return n.outputs['Fac']

def map_range(nt, value, a, b, c, d, smooth=False):
    n = nt.nodes.new('ShaderNodeMapRange'); n.clamp = True; nt.links.new(value, n.inputs['Value'])
    if smooth: n.interpolation_type = 'SMOOTHSTEP'
    for key, v in (('From Min', a), ('From Max', b), ('To Min', c), ('To Max', d)): n.inputs[key].default_value = v
    return n.outputs['Result']

def wave_light(nt, M, pos):
    """How strongly the wave lights a point: a ring of light that leaves the middle and travels outward over the floor."""
    away = M('SQRT', M('ADD', M('MULTIPLY', pos.outputs['X'], pos.outputs['X']), M('MULTIPLY', pos.outputs['Y'], pos.outputs['Y'])))
    off = M('DIVIDE', M('SUBTRACT', away, M('MULTIPLY', layer_number(nt, 'wave'), REACH)), 1.7)
    return M('MULTIPLY', M('EXPONENT', M('MULTIPLY', M('MULTIPLY', off, off), -1.0)), layer_number(nt, 'wave_amp'))

def new_material(name):
    mat = bpy.data.materials.new(name); nt = mat.node_tree; nt.nodes.clear(); return mat, nt

def contour_material(name, peak_z, gain=1.0, widen=1.0):
    """Lines of constant height, drawn by the shader: bright where frac(z / SPACING + flow) is near one half, the
    ground colour elsewhere. The line's width is set along the slope, so steep and gentle slopes carry the same line.
    Every fourth line is heavier. The lines nearest the central summit are fire-coloured. Far lines are dimmer, and
    the wave brightens the lines it passes."""
    mat, nt = new_material(name); M = lambda *a, **k: math_node(nt, *a, **k)
    geo = nt.nodes.new('ShaderNodeNewGeometry')
    pos = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(geo.outputs['Position'], pos.inputs[0])
    nor = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(geo.outputs['Normal'], nor.inputs[0])
    z = M('ABSOLUTE', pos.outputs['Z'])                                              # the mirrored copies under the floor use the same heights
    phase = M('ADD', M('DIVIDE', z, SPACING), layer_number(nt, 'flow'))
    dist = M('MULTIPLY', M('ABSOLUTE', M('SUBTRACT', M('FRACT', phase), 0.5)), SPACING)      # height above or below the nearest line
    slope = M('MAXIMUM', M('SQRT', M('SUBTRACT', 1.0, M('MULTIPLY', nor.outputs['Z'], nor.outputs['Z']), clamp=True)), 0.16)
    major = M('LESS_THAN', M('FLOORED_MODULO', M('FLOOR', phase), float(HEAVY)), 0.5)
    width = M('MULTIPLY', M('ADD', 0.019, M('MULTIPLY', major, 0.017)), widen)
    line = M('LESS_THAN', dist, M('MULTIPLY', M('MULTIPLY', width, 0.5), slope))
    level = M('MULTIPLY', line, M('ADD', 0.62, M('MULTIPLY', major, 0.38)))
    foot = M('LESS_THAN', z, M('MULTIPLY', 0.036 * widen, slope))                    # a heavier line where a hill meets the floor
    level = M('MAXIMUM', level, foot)
    cam = nt.nodes.new('ShaderNodeCameraData')
    level = M('MULTIPLY', level, map_range(nt, cam.outputs['View Distance'], 16.5, 46.0, 1.0, 0.16))
    away = M('SQRT', M('ADD', M('MULTIPLY', pos.outputs['X'], pos.outputs['X']), M('MULTIPLY', pos.outputs['Y'], pos.outputs['Y'])))
    level = M('MULTIPLY', level, map_range(nt, away, 4.5, 12.0, 1.0, 0.68))            # the central mountain is the brightest thing
    level = M('MULTIPLY', level, M('ADD', 1.0, M('MULTIPLY', wave_light(nt, M, pos), 3.0)))
    young = M('DIVIDE', M('SUBTRACT', peak_z, z), SPACING * 4.2, clamp=True)         # 0 at the central summit, 1 about four lines down
    ink = mix_color(nt, map_range(nt, young, 0.3, 1.0, 0.0, 1.0, smooth=True), tuple(c * 1.7 * gain for c in FIRE), tuple(c * 1.12 * gain for c in PAPER))
    col = mix_color(nt, level, BG, ink, clamp=False)
    em = nt.nodes.new('ShaderNodeEmission'); nt.links.new(col, em.inputs['Color'])
    out = nt.nodes.new('ShaderNodeOutputMaterial'); nt.links.new(em.outputs[0], out.inputs['Surface'])
    return mat

def floor_material(name, strength):
    """Light for the floor's dots and rings: each face carries its own `fade`, and the wave brightens what it passes."""
    mat, nt = new_material(name); M = lambda *a, **k: math_node(nt, *a, **k)
    geo = nt.nodes.new('ShaderNodeNewGeometry')
    pos = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(geo.outputs['Position'], pos.inputs[0])
    at = nt.nodes.new('ShaderNodeAttribute'); at.attribute_type = 'GEOMETRY'; at.attribute_name = 'fade'
    level = M('MULTIPLY', at.outputs['Fac'], M('ADD', 1.0, M('MULTIPLY', wave_light(nt, M, pos), 5.0)))
    em = nt.nodes.new('ShaderNodeEmission'); nt.links.new(mix_color(nt, level, BG, tuple(c * strength for c in PAPER), clamp=False), em.inputs['Color'])
    out = nt.nodes.new('ShaderNodeOutputMaterial'); nt.links.new(em.outputs[0], out.inputs['Surface'])
    return mat

def glow_material(name, color, strength, fade=None):
    """Plain light of one colour; with `fade`, it is mixed with clear by that view-layer number (the ring's pulse)."""
    mat, nt = new_material(name)
    em = nt.nodes.new('ShaderNodeEmission'); em.inputs['Color'].default_value = (*color, 1); em.inputs['Strength'].default_value = strength
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    if fade:
        tr = nt.nodes.new('ShaderNodeBsdfTransparent'); mix = nt.nodes.new('ShaderNodeMixShader')
        nt.links.new(layer_number(nt, fade), mix.inputs[0]); nt.links.new(tr.outputs[0], mix.inputs[1]); nt.links.new(em.outputs[0], mix.inputs[2])
        nt.links.new(mix.outputs[0], out.inputs['Surface'])
    else: nt.links.new(em.outputs[0], out.inputs['Surface'])
    return mat

def dust_material(name):
    """Dust: small lights that fade in above the floor and fade out at the top of their rise."""
    mat, nt = new_material(name); M = lambda *a, **k: math_node(nt, *a, **k)
    geo = nt.nodes.new('ShaderNodeNewGeometry')
    pos = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(geo.outputs['Position'], pos.inputs[0])
    level = M('MULTIPLY', map_range(nt, pos.outputs['Z'], 0.15, 1.1, 0.0, 1.0, smooth=True), map_range(nt, pos.outputs['Z'], DUST_H - 1.6, DUST_H - 0.1, 1.0, 0.0, smooth=True))
    em = nt.nodes.new('ShaderNodeEmission'); em.inputs['Color'].default_value = (*PAPER, 1); em.inputs['Strength'].default_value = 1.5
    tr = nt.nodes.new('ShaderNodeBsdfTransparent'); mix = nt.nodes.new('ShaderNodeMixShader')
    nt.links.new(level, mix.inputs[0]); nt.links.new(tr.outputs[0], mix.inputs[1]); nt.links.new(em.outputs[0], mix.inputs[2])
    out = nt.nodes.new('ShaderNodeOutputMaterial'); nt.links.new(mix.outputs[0], out.inputs['Surface'])
    return mat


# ---------- meshes made by hand (no operators, so this also runs inside a Blender that is in use) ----------
def faded_mesh(name, verts, faces, fades, material):
    me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces); me.update()
    me.attributes.new('fade', 'FLOAT', 'FACE').data.foreach_set('value', fades); me.materials.append(material); return me

def floor_dots(material, step=1.0, radius=0.03, clear=5.0, sides=10):
    """Dots on a triangular grid (it looks the same after a sixth of a turn), fading out away from the middle."""
    verts, faces, fades = [], [], []; k = int(REACH / step) + 2
    for i in range(-2 * k, 2 * k + 1):
        for j in range(-2 * k, 2 * k + 1):
            x, y = (i + 0.5 * (j % 2)) * step, j * step * math.sqrt(3) / 2; d = math.hypot(x, y)
            if d >= REACH or d < 0.01: continue
            b = len(verts); verts += [(x + radius * math.cos(2 * math.pi * s / sides), y + radius * math.sin(2 * math.pi * s / sides), 0.0) for s in range(sides)]
            faces.append(list(range(b, b + sides))); fades.append(min(1.0, (REACH - d) / (REACH - clear)) ** 1.5)
    return faded_mesh('Floor dots', verts, faces, fades, material)

def floor_rings(material, radii=(6.3, 11.0, 17.5, 26.0), width=0.022, segments=360):
    """Range rings about the middle, and on the second ring a tick every 5 degrees (a longer one every 30)."""
    verts, faces, fades = [], [], []
    def quad(pts, fade): b = len(verts); verts.extend(pts); faces.append([b, b + 1, b + 2, b + 3]); fades.append(fade)
    for r in radii:
        fade = 0.75 * (1 - r / REACH)
        for s in range(segments):
            a, b = 2 * math.pi * s / segments, 2 * math.pi * (s + 1) / segments
            quad([((r - width) * math.cos(a), (r - width) * math.sin(a), 0.001), ((r + width) * math.cos(a), (r + width) * math.sin(a), 0.001),
                  ((r + width) * math.cos(b), (r + width) * math.sin(b), 0.001), ((r - width) * math.cos(b), (r - width) * math.sin(b), 0.001)], fade)
    r = radii[1]
    for s in range(72):
        a = 2 * math.pi * s / 72; long = 0.5 if s % 6 == 0 else 0.2; da = 0.013 / r
        quad([(r * math.cos(a - da), r * math.sin(a - da), 0.001), ((r + long) * math.cos(a - da), (r + long) * math.sin(a - da), 0.001),
              ((r + long) * math.cos(a + da), (r + long) * math.sin(a + da), 0.001), (r * math.cos(a + da), r * math.sin(a + da), 0.001)], 0.8)
    return faded_mesh('Floor rings', verts, faces, fades, material)

def ring_mesh(name, major, minor, material, segments=160, around=8):
    verts = [((major + minor * math.cos(2 * math.pi * v / around)) * math.cos(2 * math.pi * u / segments), (major + minor * math.cos(2 * math.pi * v / around)) * math.sin(2 * math.pi * u / segments),
              minor * math.sin(2 * math.pi * v / around)) for u in range(segments) for v in range(around)]
    faces = [[u * around + v, ((u + 1) % segments) * around + v, ((u + 1) % segments) * around + (v + 1) % around, u * around + (v + 1) % around] for u in range(segments) for v in range(around)]
    me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces); me.update(); me.materials.append(material); return me

def box_mesh(name, sx, sy, sz, material):
    v = [(x * sx / 2, y * sy / 2, z * sz / 2) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    f = [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]]
    me = bpy.data.meshes.new(name); me.from_pydata(v, [], f); me.update(); me.materials.append(material); return me

def dust_mesh(material, count=85, seed=11):
    """Small eight-sided grains through the air, the same in each third of the circle."""
    rng = np.random.default_rng(seed); verts, faces = [], []
    for _ in range(count):
        d, a, z, s = float(rng.uniform(2.5, 27.0)), float(rng.uniform(0, TURN)), float(rng.uniform(0, DUST_H)), float(rng.uniform(0.016, 0.034))
        for k in range(3):
            x, y = d * math.cos(a + k * TURN), d * math.sin(a + k * TURN); b = len(verts)
            verts += [(x + s, y, z), (x - s, y, z), (x, y + s, z), (x, y - s, z), (x, y, z + s), (x, y, z - s)]
            faces += [[b + i, b + j, b + k2] for i, j, k2 in ((0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4), (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5))]
    me = bpy.data.meshes.new('Dust'); me.from_pydata(verts, [], faces); me.update(); me.materials.append(material); return me


# ---------- the scene ----------
def build(scene, light=False):
    """Put the whole animated landscape into `scene` (which should be empty). `light` uses coarser meshes, for tests."""
    layer = scene.view_layers[0]
    scene.render.fps = FPS; scene.frame_start, scene.frame_end = 1, LOOP
    for key in ('flow', 'wave', 'wave_amp', 'pulse'): layer[key] = 0.0              # the animated numbers the materials read
    PEAK = 3.0
    lines = contour_material('Contour lines', PEAK); under = contour_material('Contour lines, mirrored', PEAK, gain=0.2, widen=1.7)
    def pair(name, mesh, twin, at=(0, 0, 0), turn=0.0):
        place(scene, name, mesh, at, turn); place(scene, name + ' (mirror)', twin, at, turn).scale.z = -1
    def with_twin(mesh):
        mesh.materials.append(lines); twin = mesh.copy(); twin.name = mesh.name + ' (mirror)'; twin.materials.clear(); twin.materials.append(under); return mesh, twin
    pair('Mountain', *with_twin(terrain_mesh('Mountain', 200 if light else 340, 4.0, PEAK, seed=7, threefold=True)))
    for i, (d, a, rad, high, seed) in enumerate(hills_plan()):
        mesh, twin = with_twin(terrain_mesh(f'Hill {i + 1}', max(48, int((60 if light else 110) * rad / 2.4)), rad, min(high, 2.3), seed))
        for k in range(3):                                                           # the same hill in each third of the circle
            pair(f'Hill {i + 1}.{k + 1}', mesh, twin, (d * math.cos(a + k * TURN), d * math.sin(a + k * TURN), 0), k * TURN)
    place(scene, 'Floor dots', floor_dots(floor_material('Floor dots', 0.6)))
    place(scene, 'Floor rings', floor_rings(floor_material('Floor rings', 0.5)))

    # Dust: two copies of one pattern, one above the other, rising together by the pattern's height in one loop.
    drift = place(scene, 'Dust drift', None); dust = dust_mesh(dust_material('Dust'))
    place(scene, 'Dust', dust, parent=drift); place(scene, 'Dust, below', dust, (0, 0, -DUST_H), parent=drift)

    # The mark on the central summit: a plus that always faces the camera, a ring around it, and a ring that pulses outward.
    fire = glow_material('Fire', FIRE, 4.0); top = (0.0, 0.0, PEAK + 0.26)
    plus = place(scene, 'Summit mark', None, top)
    place(scene, 'Summit mark, bar 1', box_mesh('Summit mark, bar 1', 0.44, 0.05, 0.012, fire), parent=plus)
    place(scene, 'Summit mark, bar 2', box_mesh('Summit mark, bar 2', 0.05, 0.44, 0.012, fire), parent=plus)
    place(scene, 'Summit ring', ring_mesh('Summit ring', 0.86, 0.011, fire), top)
    pulse = place(scene, 'Summit ring, pulse', ring_mesh('Summit ring, pulse', 1.0, 0.009, glow_material('Fire, pulse', FIRE, 2.6, fade='pulse')), top)

    # Camera: on an arm that turns about the mountain's axis, always looking at a point below the summit.
    aim = place(scene, 'Camera aim', None, (0, 0, 1.1)); focus = place(scene, 'Focus', None, top); arm = place(scene, 'Camera arm', None)
    cam_data = bpy.data.cameras.new('Camera'); cam = place(scene, 'Camera', cam_data, parent=arm); scene.camera = cam
    dist, elev = 21.0, math.radians(21); cam.location = (0, -dist * math.cos(elev), 1.1 + dist * math.sin(elev))
    track = cam.constraints.new('TRACK_TO'); track.target = aim; track.track_axis = 'TRACK_NEGATIVE_Z'; track.up_axis = 'UP_Y'
    cam_data.lens = 40; cam_data.shift_x, cam_data.shift_y = -0.225, -0.018         # the mountain sits right of centre: the words are on the left
    cam_data.dof.use_dof = True; cam_data.dof.focus_object = focus; cam_data.dof.aperture_fstop = 0.28
    plus.constraints.new('COPY_ROTATION').target = cam

    # Animation, a key on every frame: everything is back where it began after LOOP frames.
    birth = ((0.5 - PEAK / SPACING) % HEAVY) / LINES                                 # when (as a part of the loop) a heavy line appears on the summit
    for f in range(1, LOOP + 2):
        t = (f - 1) / LOOP
        layer['flow'] = LINES * t; layer.keyframe_insert('["flow"]', frame=f)
        arm.rotation_euler.z = START + TURN * t; arm.keyframe_insert('rotation_euler', index=2, frame=f)
        drift.location.z = DUST_H * t; drift.keyframe_insert('location', index=2, frame=f)
        u = ((t - birth) * BEATS) % 1.0                                              # 0 as a heavy line is born, 1 just before the next
        v = min(1.0, u / 0.6); e = 1 - (1 - v) ** 3                                  # the ring spreads over the first 60% of that time, then rests
        pulse.scale = (0.86 + 1.15 * e,) * 2 + (1.0,); pulse.keyframe_insert('scale', frame=f)
        layer['pulse'] = 0.6 * (1 - v) ** 2 * min(1.0, v * 12); layer.keyframe_insert('["pulse"]', frame=f)
        layer['wave'] = u ** 0.8; layer.keyframe_insert('["wave"]', frame=f)         # the wave crosses the landscape in the same time, slowing as it goes
        layer['wave_amp'] = min(1.0, u * 10) * (1 - u) ** 1.3; layer.keyframe_insert('["wave_amp"]', frame=f)
    return {'camera': cam, 'top': top, 'peak': (0.0, 0.0, PEAK)}


def setup_render(scene, size=(1280, 720), spp=96, noise=0.025, gpu=False, blur=True, glow=True):
    """Cycles, light only (no bounces), the deck's own colours, a soft glow from the compositor."""
    world = bpy.data.worlds.new('Ground'); scene.world = world; wnt = world.node_tree; wnt.nodes.clear()
    bgn = wnt.nodes.new('ShaderNodeBackground'); bgn.inputs['Color'].default_value = (*BG, 1)
    wout = wnt.nodes.new('ShaderNodeOutputWorld'); wnt.links.new(bgn.outputs[0], wout.inputs['Surface'])
    scene.render.engine = 'CYCLES'; cy = scene.cycles; cy.device = 'GPU' if gpu else 'CPU'
    cy.samples = spp; cy.use_adaptive_sampling = True; cy.adaptive_threshold = noise; cy.adaptive_min_samples = 10
    cy.use_denoising = False; cy.max_bounces = 0; cy.transparent_max_bounces = 4; cy.pixel_filter_type = 'BLACKMAN_HARRIS'; cy.filter_width = 1.5
    scene.render.use_motion_blur = blur; scene.render.motion_blur_shutter = 0.4
    scene.render.use_persistent_data = True
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = size[0], size[1], 100
    scene.view_settings.view_transform = 'Standard'; scene.view_settings.look = 'None'
    scene.render.image_settings.file_format = 'PNG'; scene.render.image_settings.color_mode = 'RGB'; scene.render.image_settings.compression = 15
    if glow:
        tree = bpy.data.node_groups.new('Glow', 'CompositorNodeTree'); scene.compositing_node_group = tree
        tree.interface.new_socket('Image', in_out='OUTPUT', socket_type='NodeSocketColor')
        rl = tree.nodes.new('CompositorNodeRLayers'); rl.scene = scene; glare = tree.nodes.new('CompositorNodeGlare'); gout = tree.nodes.new('NodeGroupOutput')
        glare.inputs['Type'].default_value = 'Bloom'; glare.inputs['Threshold'].default_value = 0.75; glare.inputs['Strength'].default_value = 0.55
        glare.inputs['Size'].default_value = 0.42; glare.inputs['Saturation'].default_value = 1.0
        tree.links.new(rl.outputs['Image'], glare.inputs['Image']); tree.links.new(glare.outputs['Image'], gout.inputs[0])

def render_frames(scene, out, frames, redo=False):
    os.makedirs(os.path.join(out, 'frames'), exist_ok=True); done = []
    for f in frames:
        path = os.path.join(out, 'frames', f'f_{f:04d}.png')
        if os.path.exists(path) and not redo: continue
        t0 = time.time(); scene.frame_set(f); scene.render.filepath = path; bpy.ops.render.render(write_still=True, scene=scene.name)
        done.append((f, round(time.time() - t0, 1))); print(f'frame {f}: {time.time() - t0:.1f} s', flush=True)
    return done

def main(argv):
    out = os.path.abspath(argv[0]) if argv and not argv[0].startswith('--') else os.path.abspath('cover-loop-out')
    def opt(name, default=None): return argv[argv.index(name) + 1] if name in argv and argv.index(name) + 1 < len(argv) else default
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene; scene.name = 'Cover loop'
    made = build(scene, light='--light' in argv)
    setup_render(scene, tuple(int(v) for v in opt('--size', '1280x720').split('x')), int(opt('--spp', '96')), float(opt('--noise', '0.025')),
                 gpu='--gpu' in argv, blur='--noblur' not in argv, glow='--noglow' not in argv)
    os.makedirs(out, exist_ok=True)
    if '--blend' in argv: bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, 'cover-loop.blend'), compress=True)
    frames = [int(v) for v in opt('--still').split(',')] if opt('--still') else list(range(int(opt('--frames').split('-')[0]), int(opt('--frames').split('-')[1]) + 1)) if opt('--frames') else []
    if '--where' in argv:                                                             # where things land in the picture (x from the left, y from the top, in pixels)
        from bpy_extras.object_utils import world_to_camera_view
        from mathutils import Vector
        W, H = scene.render.resolution_x, scene.render.resolution_y
        for f in (1, LOOP // 2 + 1):
            scene.frame_set(f); spots = {'summit': made['peak'], 'mark': made['top'], 'mirror summit': (0, 0, -made['peak'][2])}
            print('frame', f, {k: tuple(round(v) for v in (world_to_camera_view(scene, made['camera'], Vector(p)).x * W, (1 - world_to_camera_view(scene, made['camera'], Vector(p)).y) * H)) for k, p in spots.items()})
    render_frames(scene, out, frames, redo='--redo' in argv)
    print('objects', len(scene.objects), 'frames', len(frames))

if __name__ == '__main__' and (bpy.app.background or '--' in sys.argv):
    main(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:])
