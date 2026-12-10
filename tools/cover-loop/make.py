"""The cover's looping animation, made in Blender: a mountain drawn as contour lines on the deck's dark ground.

Contour lines are born at the summit (the newest one in the deck's fire colour) and travel down the slopes to the
floor; a fire-coloured mark and ring sit on the summit; the camera sways around the mountain; a grid of dots lies
on the floor, which also mirrors the mountain faintly. Everything returns to its start after LOOP frames, so the
clip loops without a seam: the lines move down by a whole number of spacings, the camera's sway is one sine period,
and the ring pulses once for every heavy line born.

Run with Blender's Python (Blender 5.x; `pip install bpy` gives it as a module, or `blender -b -P make.py -- ...`):

    python3 tools/cover-loop/make.py <out folder> [--blend] [--frames A-B | --still N] [--spp N] [--size WxH]

--blend saves cover-loop.blend in the out folder (open it in Blender to change or re-render the scene).
Frames go to <out folder>/frames/f_0001.png ... ; encode them with tools/cover-loop/encode.sh.
The terrain is generated here (numpy noise); nothing is downloaded and no add-on is needed.
"""
import math, os, sys, time
import bpy
import numpy as np

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
OUT = os.path.abspath(argv[0]) if argv and not argv[0].startswith('--') else os.path.abspath('cover-loop-out')
def opt(name, default=None):
    return argv[argv.index(name) + 1] if name in argv and argv.index(name) + 1 < len(argv) else default
W, H = (int(v) for v in opt('--size', '1280x720').split('x'))
SPP = int(opt('--spp', '96'))

FPS, LOOP = 24, 240                    # 10 seconds
LINES = 8                              # contour spacings travelled in one loop (a multiple of HEAVY, so the heavy lines loop too)
HEAVY = 4                              # every fourth line is heavier
SPACING = 0.136                        # height between contour lines
SWAY = math.radians(11)                # the camera swings this far to each side
BG = (0.003677, 0.003677, 0.003677)    # the deck's dark ground, #0C0C0C, in linear light
PAPER = (0.913, 0.913, 0.896)          # the deck's paper white, #F5F5F3
FIRE = (0.887, 0.067, 0.012)           # the deck's accent, #F2491D


# ---------- terrain: a height field from layered noise ----------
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

def height_field(n, radius, height, seed):
    xs = np.linspace(-radius, radius, n); X, Y = np.meshgrid(xs, xs)
    wx, wy = fbm(X * 0.28, Y * 0.28, seed + 1, 3), fbm(X * 0.28 + 40, Y * 0.28 + 40, seed + 2, 3)
    Xw, Yw = X + 0.3 * radius * wx, Y + 0.3 * radius * wy                              # warp the plan, so the foot is not a circle
    r = np.hypot(Xw, Yw) / radius
    a = 0.13; cone = (np.sqrt(1 + a * a) - np.sqrt(r * r + a * a)) / (np.sqrt(1 + a * a) - a)      # a cone with a rounded tip; below zero outside the foot
    ridges = np.clip(fbm(Xw * 2.0 / radius, Yw * 2.0 / radius, seed + 3, 2, gain=0.34, ridged=True), 0, 1)
    detail = fbm(X * 4.4 / radius, Y * 4.4 / radius, seed + 4, 2, gain=0.4)
    up = np.clip(cone, 0, None)
    h = np.where(cone > 0, up ** 1.06, cone) * (0.6 + 0.4 * ridges) + 0.014 * up ** 0.7 * detail
    for _ in range(max(2, n // 60)):                                                               # soften: the lines should read as drawn curves
        p = np.pad(h, 1, mode='edge'); h = (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:] + 4 * p[1:-1, 1:-1]) / 8
    h = np.clip(h, 0, None)                                                          # cut at the floor after softening, so the foot keeps its slope
    return X, Y, h / h.max() * height

def terrain(name, n, radius, height, seed, at=(0, 0)):
    X, Y, Z = height_field(n, radius, height, seed)
    verts = np.stack([X + at[0], Y + at[1], Z], -1).reshape(-1, 3)
    i = np.arange(n * n).reshape(n, n)
    quads = np.stack([i[:-1, :-1], i[:-1, 1:], i[1:, 1:], i[1:, :-1]], -1).reshape(-1, 4)
    quads = quads[(Z.reshape(-1)[quads] > 0).any(1)]                                 # nothing where the ground is flat: the floor shows there
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts.tolist(), [], quads.tolist()); me.update()
    me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    k = int(np.argmax(Z)); peak = (float(X.reshape(-1)[k] + at[0]), float(Y.reshape(-1)[k] + at[1]), float(Z.reshape(-1)[k]))
    return ob, peak


# ---------- materials ----------
def nodes_for(mat):
    nt = mat.node_tree; nt.nodes.clear(); return nt

def math_node(nt, op, a, b=None, c=None, clamp=False):
    n = nt.nodes.new('ShaderNodeMath'); n.operation = op; n.use_clamp = clamp
    for k, v in enumerate((a, b, c)):
        if v is None: continue
        if isinstance(v, (int, float)): n.inputs[k].default_value = v
        else: nt.links.new(v, n.inputs[k])
    return n.outputs[0]

def value_node(nt, name, v):
    n = nt.nodes.new('ShaderNodeValue'); n.name = n.label = name; n.outputs[0].default_value = v; return n

def mix_color(nt, fac, a, b):
    n = nt.nodes.new('ShaderNodeMix'); n.data_type = 'RGBA'; n.clamp_factor = True; n.clamp_result = False
    for sock, v in ((n.inputs['Factor'], fac), (n.inputs['A'], a), (n.inputs['B'], b)):
        if hasattr(v, 'links'): nt.links.new(v, sock)
        else: sock.default_value = v if isinstance(v, float) else (*v, 1.0)
    return n.outputs['Result']

def contour_material(name, flow, peak_z, gain=1.0, widen=1.0):
    """Lines of constant height, drawn by the shader: bright where frac(z / SPACING + flow) is near one half, the
    ground colour elsewhere. The line's width is set along the slope, so steep and gentle slopes carry the same line.
    Every fourth line is heavier. The line nearest the summit is fire-coloured. Far lines are dimmer."""
    mat = bpy.data.materials.new(name); nt = nodes_for(mat); M = lambda *a, **k: math_node(nt, *a, **k)
    geo = nt.nodes.new('ShaderNodeNewGeometry')
    pos = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(geo.outputs['Position'], pos.inputs[0])
    nor = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(geo.outputs['Normal'], nor.inputs[0])
    z = M('ABSOLUTE', pos.outputs['Z'])                                              # the mirrored copy under the floor uses the same heights
    fl = nt.nodes.new('ShaderNodeAttribute'); fl.attribute_type = 'VIEW_LAYER'; fl.attribute_name = flow   # one animated number for every material
    phase = M('ADD', M('DIVIDE', z, SPACING), fl.outputs['Fac'])
    dist = M('MULTIPLY', M('ABSOLUTE', M('SUBTRACT', M('FRACT', phase), 0.5)), SPACING)      # height above or below the nearest line
    slope = M('MAXIMUM', M('SQRT', M('SUBTRACT', 1.0, M('MULTIPLY', nor.outputs['Z'], nor.outputs['Z']), clamp=True)), 0.16)
    major = M('LESS_THAN', M('FLOORED_MODULO', M('FLOOR', phase), float(HEAVY)), 0.5)
    width = M('MULTIPLY', M('ADD', 0.019, M('MULTIPLY', major, 0.017)), widen)
    line = M('LESS_THAN', dist, M('MULTIPLY', M('MULTIPLY', width, 0.5), slope))
    level = M('MULTIPLY', line, M('ADD', 0.62, M('MULTIPLY', major, 0.38)))
    foot = M('LESS_THAN', z, M('MULTIPLY', 0.036 * widen, slope))                     # a heavier line where the mountain meets the floor
    level = M('MAXIMUM', level, foot)
    cam = nt.nodes.new('ShaderNodeCameraData')
    far = nt.nodes.new('ShaderNodeMapRange'); far.clamp = True
    nt.links.new(cam.outputs['View Distance'], far.inputs['Value'])
    far.inputs['From Min'].default_value, far.inputs['From Max'].default_value = 16.5, 31.0
    far.inputs['To Min'].default_value, far.inputs['To Max'].default_value = 1.0, 0.28
    level = M('MULTIPLY', level, far.outputs['Result'])
    young = M('DIVIDE', M('SUBTRACT', peak_z, z), SPACING * 4.2, clamp=True)         # 0 at the summit, 1 about four lines down
    ys = nt.nodes.new('ShaderNodeMapRange'); ys.interpolation_type = 'SMOOTHSTEP'; nt.links.new(young, ys.inputs['Value'])
    ys.inputs['From Min'].default_value, ys.inputs['From Max'].default_value = 0.3, 1.0
    young = ys.outputs['Result']
    ink = mix_color(nt, young, tuple(c * 1.7 * gain for c in FIRE), tuple(c * 1.12 * gain for c in PAPER))
    col = mix_color(nt, level, BG, ink)
    em = nt.nodes.new('ShaderNodeEmission'); nt.links.new(col, em.inputs['Color'])
    out = nt.nodes.new('ShaderNodeOutputMaterial'); nt.links.new(em.outputs[0], out.inputs['Surface'])
    return mat

def mirror_material(base, name, flow, peak_z):
    """The same lines for the copy under the floor, dimmer and fading with depth."""
    mat = contour_material(name, flow, peak_z, gain=0.2, widen=1.7); nt = mat.node_tree
    return mat

def floor_dots(name, step=0.95, radius=0.03, reach=17.0, clear=4.5, sides=10):
    """A grid of dots on the floor: small discs, fading out away from the mountain (each disc carries its own `fade`)."""
    k = int(reach / step); verts, faces, fades = [], [], []
    for ix in range(-k, k + 1):
        for iy in range(-k, k + 1):
            x, y = ix * step, iy * step; d = math.hypot(x, y)
            if d >= reach: continue
            b = len(verts); verts += [(x + radius * math.cos(2 * math.pi * s / sides), y + radius * math.sin(2 * math.pi * s / sides), 0.0) for s in range(sides)]
            faces.append(list(range(b, b + sides))); fades.append(min(1.0, (reach - d) / (reach - clear)))
    me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces); me.update()
    me.attributes.new('fade', 'FLOAT', 'FACE').data.foreach_set('value', fades)
    mat = bpy.data.materials.new(name); nt = nodes_for(mat)
    at = nt.nodes.new('ShaderNodeAttribute'); at.attribute_type = 'GEOMETRY'; at.attribute_name = 'fade'
    em = nt.nodes.new('ShaderNodeEmission'); nt.links.new(mix_color(nt, at.outputs['Fac'], BG, tuple(c * 0.6 for c in PAPER)), em.inputs['Color'])
    out = nt.nodes.new('ShaderNodeOutputMaterial'); nt.links.new(em.outputs[0], out.inputs['Surface'])
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob); return ob

def glow_material(name, color, strength, fade=None):
    """Plain light of one colour; with `fade`, its strength is multiplied by that view-layer number (the ring's pulse)."""
    mat = bpy.data.materials.new(name); nt = nodes_for(mat)
    em = nt.nodes.new('ShaderNodeEmission'); em.inputs['Color'].default_value = (*color, 1); em.inputs['Strength'].default_value = strength
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    if fade:
        at = nt.nodes.new('ShaderNodeAttribute'); at.attribute_type = 'VIEW_LAYER'; at.attribute_name = fade
        tr = nt.nodes.new('ShaderNodeBsdfTransparent'); mix = nt.nodes.new('ShaderNodeMixShader')
        nt.links.new(at.outputs['Fac'], mix.inputs[0]); nt.links.new(tr.outputs[0], mix.inputs[1]); nt.links.new(em.outputs[0], mix.inputs[2])
        nt.links.new(mix.outputs[0], out.inputs['Surface'])
    else: nt.links.new(em.outputs[0], out.inputs['Surface'])
    return mat


# ---------- the scene ----------
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene; scene.name = 'Cover loop'; layer = bpy.context.view_layer
bpy.context.preferences.edit.keyframe_new_interpolation_type = 'LINEAR'
scene.render.fps = FPS; scene.frame_start, scene.frame_end = 1, LOOP
layer['flow'] = 0.0; layer['pulse'] = 0.0                                             # the two animated numbers the materials read

main, peak = terrain('Mountain', 320, 4.0, 3.0, seed=7)
back_a, _ = terrain('Mountain, behind', 150, 2.6, 1.6, seed=41, at=(8.3, 8.6))
back_b, _ = terrain('Mountain, far behind', 130, 3.0, 1.3, seed=23, at=(11.2, 14.5))
lines = contour_material('Contour lines', 'flow', peak[2])
under = mirror_material(lines, 'Contour lines, mirrored', 'flow', peak[2])
for ob in (main, back_a, back_b):
    ob.data.materials.append(lines)
    twin = bpy.data.objects.new(ob.name + ' (mirror)', ob.data.copy()); scene.collection.objects.link(twin)
    twin.scale.z = -1; twin.data.materials.clear(); twin.data.materials.append(under)

floor = floor_dots('Floor dots')

# The mark on the summit: a plus that always faces the camera, a ring around it, and a ring that pulses outward.
fire = glow_material('Fire', FIRE, 4.0); fire_pulse = glow_material('Fire, pulse', FIRE, 2.6, fade='pulse')
top = (peak[0], peak[1], peak[2] + 0.26)
plus = bpy.data.objects.new('Summit mark', None); scene.collection.objects.link(plus); plus.location = top
for k, size in enumerate(((0.44, 0.05, 0.012), (0.05, 0.44, 0.012))):
    bpy.ops.mesh.primitive_cube_add(size=1); bar = bpy.context.object; bar.name = f'Summit mark, bar {k + 1}'
    bar.scale = size; bar.parent = plus; bar.data.materials.append(fire)
bpy.ops.mesh.primitive_torus_add(major_radius=0.86, minor_radius=0.011, major_segments=160, minor_segments=8, location=top)
ring = bpy.context.object; ring.name = 'Summit ring'; ring.data.materials.append(fire)
bpy.ops.mesh.primitive_torus_add(major_radius=1.0, minor_radius=0.009, major_segments=160, minor_segments=8, location=top)
pulse = bpy.context.object; pulse.name = 'Summit ring, pulse'; pulse.data.materials.append(fire_pulse)

# Camera: on an arm that turns about the mountain's axis, always looking at a point below the summit.
aim = bpy.data.objects.new('Camera aim', None); scene.collection.objects.link(aim); aim.location = (peak[0], peak[1], 1.1)
focus = bpy.data.objects.new('Focus', None); scene.collection.objects.link(focus); focus.location = top
arm = bpy.data.objects.new('Camera arm', None); scene.collection.objects.link(arm); arm.location = (peak[0], peak[1], 0)
cam_data = bpy.data.cameras.new('Camera'); cam = bpy.data.objects.new('Camera', cam_data); scene.collection.objects.link(cam)
DIST, ELEV = 21.0, math.radians(21)
cam.parent = arm; cam.location = (0, -DIST * math.cos(ELEV), 1.1 + DIST * math.sin(ELEV)); scene.camera = cam
track = cam.constraints.new('TRACK_TO'); track.target = aim; track.track_axis = 'TRACK_NEGATIVE_Z'; track.up_axis = 'UP_Y'
cam_data.lens = 40; cam_data.shift_x, cam_data.shift_y = -0.225, -0.018            # the mountain sits right of centre: the title is on the left
cam_data.dof.use_dof = True; cam_data.dof.focus_object = focus; cam_data.dof.aperture_fstop = 0.28
face = plus.constraints.new('COPY_ROTATION'); face.target = cam

# ---------- animation: everything returns to its start after LOOP frames ----------
birth = ((0.5 - peak[2] / SPACING) % HEAVY) / LINES                                   # when (as a part of the loop) a heavy line appears at the summit
beats = LINES // HEAVY                                                                # the ring pulses once for each heavy line born
for f in range(1, LOOP + 2):
    t = (f - 1) / LOOP
    layer['flow'] = LINES * t; layer.keyframe_insert('["flow"]', frame=f)
    arm.rotation_euler.z = math.radians(-7) + SWAY * math.sin(2 * math.pi * t); arm.keyframe_insert('rotation_euler', index=2, frame=f)
    u = ((t - birth) * beats) % 1.0                                                   # 0 as a heavy line is born, 1 just before the next
    v = min(1.0, u / 0.6); e = 1 - (1 - v) ** 3                                       # the ring spreads over the first 60% of that time, then rests
    pulse.scale = (0.86 + 1.15 * e,) * 2 + (1.0,); pulse.keyframe_insert('scale', frame=f)       # from the ring outward
    layer['pulse'] = 0.6 * (1 - v) ** 2 * min(1.0, v * 12); layer.keyframe_insert('["pulse"]', frame=f)

# ---------- render: Cycles, light only (no bounces), the deck's own colours ----------
world = bpy.data.worlds.new('Ground'); scene.world = world; wnt = world.node_tree; wnt.nodes.clear()
bgn = wnt.nodes.new('ShaderNodeBackground'); bgn.inputs['Color'].default_value = (*BG, 1)
wout = wnt.nodes.new('ShaderNodeOutputWorld'); wnt.links.new(bgn.outputs[0], wout.inputs['Surface'])
scene.render.engine = 'CYCLES'; cy = scene.cycles; cy.device = 'CPU'
cy.samples = SPP; cy.use_adaptive_sampling = True; cy.adaptive_threshold = 0.025; cy.adaptive_min_samples = 10
cy.use_denoising = False; cy.max_bounces = 0; cy.transparent_max_bounces = 2; cy.pixel_filter_type = 'BLACKMAN_HARRIS'; cy.filter_width = 1.5
scene.render.use_persistent_data = True; scene.render.threads_mode = 'AUTO'
scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = W, H, 100
scene.view_settings.view_transform = 'Standard'; scene.view_settings.look = 'None'
scene.render.image_settings.file_format = 'PNG'; scene.render.image_settings.color_mode = 'RGB'; scene.render.image_settings.compression = 15

# A soft glow on the bright lines, in the compositor.
tree = bpy.data.node_groups.new('Glow', 'CompositorNodeTree'); scene.compositing_node_group = tree
tree.interface.new_socket('Image', in_out='OUTPUT', socket_type='NodeSocketColor')
rl = tree.nodes.new('CompositorNodeRLayers'); glare = tree.nodes.new('CompositorNodeGlare'); gout = tree.nodes.new('NodeGroupOutput')
glare.inputs['Type'].default_value = 'Bloom'; glare.inputs['Threshold'].default_value = 0.75; glare.inputs['Strength'].default_value = 0.55
glare.inputs['Size'].default_value = 0.42; glare.inputs['Saturation'].default_value = 1.0
tree.links.new(rl.outputs['Image'], glare.inputs['Image']); tree.links.new(glare.outputs['Image'], gout.inputs[0])

os.makedirs(os.path.join(OUT, 'frames'), exist_ok=True)
if '--noglow' in argv: scene.compositing_node_group = None
if '--denoise' in argv: cy.use_denoising = True; cy.denoiser = 'OPENIMAGEDENOISE'
if opt('--noise'): cy.adaptive_threshold = float(opt('--noise'))
if opt('--minspp'): cy.adaptive_min_samples = int(opt('--minspp'))
if '--blend' in argv:
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, 'cover-loop.blend'), compress=True)
frames = []
if opt('--still'): frames = [int(v) for v in opt('--still').split(',')]
elif opt('--frames'): a, b = opt('--frames').split('-'); frames = list(range(int(a), int(b) + 1))
for f in frames:
    path = os.path.join(OUT, 'frames', f'f_{f:04d}.png')
    if os.path.exists(path) and '--redo' not in argv: continue
    t0 = time.time(); scene.frame_set(f); scene.render.filepath = path; bpy.ops.render.render(write_still=True); print(f'frame {f}: {time.time() - t0:.1f} s', flush=True)
if '--where' in argv:                                                                 # where things land in the picture (x from the left, y from the top, in pixels)
    from bpy_extras.object_utils import world_to_camera_view
    from mathutils import Vector
    for f in (1, LOOP // 4 + 1, 3 * LOOP // 4 + 1):
        scene.frame_set(f); spots = {'summit': peak, 'mark': top, 'foot front': (peak[0], peak[1] - 4.0, 0), 'mirror summit': (peak[0], peak[1], -peak[2]), 'behind': (8.3, 8.6, 1.6), 'far behind': (11.2, 14.5, 1.3)}
        print('frame', f, {k: tuple(round(v) for v in (world_to_camera_view(scene, cam, Vector(p)).x * W, (1 - world_to_camera_view(scene, cam, Vector(p)).y) * H)) for k, p in spots.items()})
print('peak', peak, 'birth', round(birth, 3), 'frames', len(frames))
