"""Product-style renders for the FireRanger poster slides (Cycles).
  blender -b -P scene.py -- <board|desk> <texture folder> <out.png> [scale %] [samples]
board: the printed poster pinned to a cork career board, among other notices.   desk: the career hub page on a monitor.
Writes <out>.json beside the picture: where the poster sits in it (left, top, width, height as fractions)."""
import bpy, bmesh, sys, os, json, math, random
from mathutils import Vector, Matrix
from bpy_extras.object_utils import world_to_camera_view
a = sys.argv[sys.argv.index('--') + 1:]; WHAT, TEX, OUT = a[0], a[1], a[2]; SCALE = int(a[3]) if len(a) > 3 else 100; SAMPLES = int(a[4]) if len(a) > 4 else 256
random.seed(5)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene; col = sc.collection
def obj(name, mesh, mat=None):
    o = bpy.data.objects.new(name, mesh); col.objects.link(o)
    if mat: mesh.materials.append(mat)
    return o
def principled(name, **kw):
    m = bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes['Principled BSDF']
    for k, v in kw.items():
        if k in b.inputs: b.inputs[k].default_value = v
    return m, b
def img_mat(name, path, rough=.62):
    m, b = principled(name, **{'Roughness': rough, 'Specular IOR Level': .22}); t = m.node_tree.nodes.new('ShaderNodeTexImage'); t.image = bpy.data.images.load(path); t.extension = 'EXTEND'
    m.node_tree.links.new(t.outputs['Color'], b.inputs['Base Color']); return m
def box(name, size, loc, mat, bevel=0.0, rot=0.0):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts: v.co = Vector((v.co.x * size[0], v.co.y * size[1], v.co.z * size[2]))
    if bevel: bmesh.ops.bevel(bm, geom=bm.edges[:], offset=bevel, segments=3, affect='EDGES')
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for p in me.polygons: p.use_smooth = bool(bevel)
    o = obj(name, me, mat); o.location = loc; o.rotation_euler[2] = rot; return o
def ball(name, r, scale, loc, mat):
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=r)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for p in me.polygons: p.use_smooth = True
    o = obj(name, me, mat); o.scale = scale; o.location = loc; return o
def tube(name, r, h, loc, mat, rot=(0, 0, 0), r2=None):
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=48, radius1=r, radius2=r if r2 is None else r2, depth=h)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for p in me.polygons: p.use_smooth = len(p.vertices) == 4
    o = obj(name, me, mat); o.location = loc; o.rotation_euler = rot; return o
def area(name, loc, size, energy, target=(0, 0, 0), color=(1, 1, 1)):
    l = bpy.data.lights.new(name, 'AREA'); l.shape = 'RECTANGLE'; l.size, l.size_y = size; l.energy = energy; l.color = color
    o = bpy.data.objects.new(name, l); col.objects.link(o); o.location = loc
    o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler(); return o
def camera(loc, lens, shift_y=0.0, focus=None, fstop=4.0):
    c = bpy.data.cameras.new('cam'); c.lens = lens; c.sensor_width = 36; c.sensor_fit = 'HORIZONTAL'; c.shift_y = shift_y
    if focus: c.dof.use_dof = True; c.dof.focus_distance = focus; c.dof.aperture_fstop = fstop
    o = bpy.data.objects.new('cam', c); col.objects.link(o); o.location = loc; o.rotation_euler = (math.radians(90), 0, 0); sc.camera = o; return o

def sheet(name, mat, w, h, cx, cz, deg, layer, lift, pins, curl=(0, 0)):
    """A sheet of paper on the board (the board is the plane y = 0, seen from -y). It stands off the cork a little more
    toward its foot, and its lower corners curl up."""
    nx, ny = 22, 28; vs, uv, fs = [], [], []
    for j in range(ny + 1):
        for i in range(nx + 1):
            u, v = i / nx, j / ny; x, z = (u - .5) * w, (v - .5) * h
            off = .0007 + .00045 * layer + lift * (1 - v) ** 1.7 + .0009 * math.sin(u * 5.1 + layer) * (1 - v)
            for k, (ux, amt) in enumerate(((0, curl[0]), (1, curl[1]))):
                d = math.hypot((u - ux) * w, v * h); off += amt * max(0, 1 - d / .075) ** 2
            vs.append((x, -off, z)); uv.append((u, v))
    for j in range(ny):
        for i in range(nx): a0 = j * (nx + 1) + i; fs.append((a0, a0 + 1, a0 + nx + 2, a0 + nx + 1))
    me = bpy.data.meshes.new(name); me.from_pydata(vs, [], fs); l = me.uv_layers.new(name='uv')
    for lp in me.loops: l.data[lp.index].uv = uv[lp.vertex_index]
    for p in me.polygons: p.use_smooth = True
    o = obj(name, me, mat); o.location = (cx, 0, cz); o.rotation_euler[1] = math.radians(deg)
    R = Matrix.Rotation(math.radians(deg), 4, 'Y')
    for (pu, pv, pc) in pins:
        p = R @ Vector(((pu - .5) * w, 0, (pv - .5) * h)); y = -(.0012 + .00045 * layer)
        pm, _ = principled('pin', **{'Base Color': pc + (1,), 'Roughness': .22, 'Coat Weight': .6})
        ball('pin', .0052, (1, .62, 1), (cx + p.x, y - .0075, cz + p.z), pm)
        tube('pinneck', .0026, .007, (cx + p.x, y - .0035, cz + p.z), pm, rot=(math.radians(90), 0, 0), r2=.0038)
    return o

def render(res, exposure):
    sc.render.engine = 'CYCLES'; sc.render.resolution_x, sc.render.resolution_y = res; sc.render.resolution_percentage = SCALE
    sc.cycles.samples = SAMPLES; sc.cycles.use_denoising = True; sc.cycles.device = 'GPU'
    try:
        pr = bpy.context.preferences.addons['cycles'].preferences; pr.compute_device_type = 'OPTIX'; pr.get_devices()
        for d in pr.devices: d.use = d.type in ('OPTIX', 'CUDA')
    except Exception as e: print('gpu setup', e)
    sc.view_settings.view_transform = 'Standard'; sc.view_settings.look = 'None'; sc.view_settings.exposure = exposure
    sc.render.image_settings.file_format = 'PNG'; sc.render.filepath = OUT
    bpy.ops.render.render(write_still=True)
def to_frac(corners):
    bpy.context.view_layer.update()
    pts = [world_to_camera_view(sc, sc.camera, Vector(c)) for c in corners]
    xs = [p.x for p in pts]; ys = [1 - p.y for p in pts]; return [min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)]
w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True

if WHAT == 'board':
    w.node_tree.nodes['Background'].inputs[1].default_value = .06
    # cork: granules of two sizes, darker in the gaps, with a little relief
    m, b = principled('cork', Roughness=.9); nt = m.node_tree; N = nt.nodes; L = nt.links
    tc = N.new('ShaderNodeTexCoord'); v1 = N.new('ShaderNodeTexVoronoi'); v1.inputs['Scale'].default_value = 520; v2 = N.new('ShaderNodeTexVoronoi'); v2.inputs['Scale'].default_value = 1500
    n1 = N.new('ShaderNodeTexNoise'); n1.inputs['Scale'].default_value = 22; n1.inputs['Detail'].default_value = 6
    r1 = N.new('ShaderNodeValToRGB'); r1.color_ramp.elements[0].position = .0; r1.color_ramp.elements[0].color = (.72, .50, .30, 1); r1.color_ramp.elements[1].position = 1; r1.color_ramp.elements[1].color = (.40, .25, .13, 1)
    r2 = N.new('ShaderNodeValToRGB'); r2.color_ramp.elements[0].position = .25; r2.color_ramp.elements[0].color = (.10, .06, .03, 1); r2.color_ramp.elements[1].position = .6; r2.color_ramp.elements[1].color = (1, 1, 1, 1)
    mx = N.new('ShaderNodeMixRGB'); mx.blend_type = 'MULTIPLY'; mx.inputs[0].default_value = .85
    mx2 = N.new('ShaderNodeMixRGB'); mx2.blend_type = 'OVERLAY'; mx2.inputs[0].default_value = .5
    bp = N.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = .55; bp.inputs['Distance'].default_value = .0006
    for t in (v1, v2, n1): L.new(tc.outputs['Object'], t.inputs['Vector'])
    L.new(v1.outputs['Color'], r1.inputs['Fac']); L.new(v2.outputs['Distance'], r2.inputs['Fac'])
    L.new(r1.outputs['Color'], mx.inputs[1]); L.new(r2.outputs['Color'], mx.inputs[2]); L.new(mx.outputs['Color'], mx2.inputs[1]); L.new(n1.outputs['Fac'], mx2.inputs[2])
    L.new(mx2.outputs['Color'], b.inputs['Base Color']); L.new(v1.outputs['Distance'], bp.inputs['Height']); L.new(bp.outputs['Normal'], b.inputs['Normal'])
    me = bpy.data.meshes.new('cork'); me.from_pydata([(-2, 0, -1.2), (2, 0, -1.2), (2, 0, 1.2), (-2, 0, 1.2)], [], [(0, 1, 2, 3)]); obj('cork', me, m)
    P = os.path.join; LW, LH = .2159, .2794
    red, blue, green, yel, wht, blk = (.75, .05, .04), (.03, .16, .6), (.04, .4, .1), (.85, .6, .03), (.85, .85, .83), (.03, .03, .03)
    top = lambda c: [(.5, .95, c)]
    S = [  # texture, x, z, turn, layer, lift, pins, curl of the lower corners
        ('fly_e', -.468, .262, 1.6, 0, .003, top(wht), (0, .004)), ('fly_h', .278, .300, 1.2, 0, .003, top(yel), (.003, 0)),
        ('fly_f', .500, -.262, -2.2, 0, .002, top(red), (0, 0)), ('fly_g', -.272, -.318, 2.6, 0, .002, top(blue), (0, 0)),
        ('fly_c', -.503, -.045, -2.4, 1, .005, top(green), (.006, .002)), ('fly_d', .508, .052, 2.1, 1, .004, top(blue), (.002, .007)),
        ('fly_a', -.262, .030, 1.8, 2, .004, top(red), (.003, .005)), ('fly_b', .264, -.028, -1.5, 2, .005, top(blk), (.006, .002)),
    ]
    for (t, x, z, deg, lay, lift, pins, curl) in S: sheet(t, img_mat(t, P(TEX, t + '.png')), LW, LH, x, z, deg, lay, lift, pins, curl)
    sheet('n1', img_mat('n1', P(TEX, 'n1.png'), .7), .076, .076, .392, .168, -7, 4, .006, [], (.004, .009))
    sheet('n2', img_mat('n2', P(TEX, 'n2.png'), .7), .076, .076, -.388, -.176, 6, 4, .005, [], (.008, .003))
    sheet('poster', img_mat('print', P(TEX, 'print.png'), .7), LW, LH, 0, 0, 0, 6, .0035, [(.5, .968, (.8, .12, .03))], (.005, .006))
    area('key', (-.35, -1.0, 1.05), (1.4, .28), 4.6, (0, 0, -.02), (1, .97, .92)); area('fill', (.6, -2.6, .1), (2.4, 1.6), 2.0, (0, 0, 0), (.93, .96, 1))
    # a pool of light on the poster, so it stands out from its neighbours
    sp = bpy.data.lights.new('spot', 'SPOT'); sp.energy = 78; sp.spot_size = math.radians(24); sp.spot_blend = .75; sp.shadow_soft_size = .06; sp.color = (1, .97, .92)
    so = bpy.data.objects.new('spot', sp); col.objects.link(so); so.location = (.12, -.95, 1.0); so.rotation_euler = (Vector((0, 0, -.005)) - Vector(so.location)).to_track_quat('-Z', 'Y').to_euler()
    camera((0, -1.93, 0), 85)
    mx_, mz_ = .0283, .0221; rect = to_frac([((-.5 + mx_) * LW, -.004, (.5 - mz_) * LH), ((.5 - mx_) * LW, -.004, (.5 - mz_) * LH), ((.5 - mx_) * LW, -.004, (-.5 + mz_) * LH), ((-.5 + mx_) * LW, -.004, (-.5 + mz_) * LH)])
    render((2336, 1108), 0.0)
else:
    w.node_tree.nodes['Background'].inputs[1].default_value = .03
    SW, SH, Z0 = .58, .3625, .10; zc = Z0 + SH / 2
    # desk: a pale wood with a soft grain along its length
    m, b = principled('wood', Roughness=.42); nt = m.node_tree; N = nt.nodes; L = nt.links
    tc = N.new('ShaderNodeTexCoord'); mp = N.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (1.2, 26, 1); nz = N.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 3.2; nz.inputs['Detail'].default_value = 8; nz.inputs['Roughness'].default_value = .62
    rp = N.new('ShaderNodeValToRGB'); rp.color_ramp.elements[0].position = .32; rp.color_ramp.elements[0].color = (.38, .24, .14, 1); rp.color_ramp.elements[1].position = .72; rp.color_ramp.elements[1].color = (.66, .48, .31, 1)
    bp = N.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = .06
    L.new(tc.outputs['Object'], mp.inputs['Vector']); L.new(mp.outputs['Vector'], nz.inputs['Vector']); L.new(nz.outputs['Fac'], rp.inputs['Fac']); L.new(rp.outputs['Color'], b.inputs['Base Color']); L.new(nz.outputs['Fac'], bp.inputs['Height']); L.new(bp.outputs['Normal'], b.inputs['Normal'])
    me = bpy.data.meshes.new('desk'); me.from_pydata([(-2, -1.6, 0), (2, -1.6, 0), (2, .42, 0), (-2, .42, 0)], [], [(0, 1, 2, 3)]); obj('desk', me, m)
    wm, _ = principled('wall', **{'Base Color': (.80, .79, .76, 1), 'Roughness': .92})
    me = bpy.data.meshes.new('wall'); me.from_pydata([(-3, .42, -.2), (3, .42, -.2), (3, .42, 2.4), (-3, .42, 2.4)], [], [(0, 1, 2, 3)]); obj('wall', me, wm)
    dark, _ = principled('bezel', **{'Base Color': (.015, .015, .017, 1), 'Roughness': .38}); alu, _ = principled('alu', **{'Base Color': (.78, .79, .80, 1), 'Metallic': 1.0, 'Roughness': .34})
    box('bezel', (SW + .014, .016, SH + .014), (0, .0085, zc), dark, bevel=.003)
    box('neck', (.07, .012, Z0 + .12), (0, .05, (Z0 + .12) / 2), alu, bevel=.002); box('foot', (.25, .18, .007), (0, .06, .0035), alu, bevel=.003)
    # the screen: lit by its own picture, behind a faint gloss
    sm = bpy.data.materials.new('screen'); sm.use_nodes = True; N = sm.node_tree.nodes; L = sm.node_tree.links; N.clear()
    t = N.new('ShaderNodeTexImage'); t.image = bpy.data.images.load(os.path.join(TEX, 'hub.png')); t.extension = 'EXTEND'
    em = N.new('ShaderNodeEmission'); em.inputs['Strength'].default_value = 1.0; gl = N.new('ShaderNodeBsdfGlossy'); gl.inputs['Roughness'].default_value = .12; gl.inputs['Color'].default_value = (1, 1, 1, 1)
    mix = N.new('ShaderNodeMixShader'); mix.inputs[0].default_value = .012; out = N.new('ShaderNodeOutputMaterial')
    L.new(t.outputs['Color'], em.inputs['Color']); L.new(em.outputs[0], mix.inputs[1]); L.new(gl.outputs[0], mix.inputs[2]); L.new(mix.outputs[0], out.inputs['Surface'])
    me = bpy.data.meshes.new('screen'); me.from_pydata([(-SW / 2, 0, Z0), (SW / 2, 0, Z0), (SW / 2, 0, Z0 + SH), (-SW / 2, 0, Z0 + SH)], [], [(0, 1, 2, 3)]); l = me.uv_layers.new(name='uv')
    for lp, c in zip(me.loops, ((0, 0), (1, 0), (1, 1), (0, 1))): l.data[lp.index].uv = c
    obj('screen', me, sm)
    # keyboard, mouse, a mug and a notebook
    key, _ = principled('key', **{'Base Color': (.9, .9, .9, 1), 'Roughness': .5}); KY = -.105
    box('kb', (.292, .112, .007), (0, KY, .0035), alu, bevel=.002)
    for r in range(5):
        for c in range(14): box('k', (.0165, .0165, .004), ((c - 6.5) * .0196, KY + (r - 2) * .0196, .0085), key, bevel=.001)
    ball('mouse', .03, (1, 1.75, .55), (.235, KY, .013), key)
    cer, _ = principled('mug', **{'Base Color': (.16, .30, .27, 1), 'Roughness': .25, 'Coat Weight': .5}); cof, _ = principled('coffee', **{'Base Color': (.06, .03, .015, 1), 'Roughness': .1})
    tube('mug', .041, .092, (-.43, -.02, .046), cer, r2=.043); tube('coffee', .037, .002, (-.43, -.02, .0925), cof)
    bpy.ops.mesh.primitive_torus_add(major_radius=.027, minor_radius=.006, major_segments=40, minor_segments=14, location=(-.385, -.035, .046), rotation=(math.radians(90), 0, math.radians(-20)))
    h = bpy.context.active_object; h.data.materials.append(cer); [setattr(p, 'use_smooth', True) for p in h.data.polygons]
    # daylight through blinds, from the left: soft bars across the wall and the desk
    sun = bpy.data.lights.new('sun', 'SUN'); sun.energy = 2.6; sun.angle = math.radians(2.2); sun.color = (1, .93, .82); so = bpy.data.objects.new('sun', sun); col.objects.link(so)
    so.rotation_euler = Vector((1, .42, -.62)).to_track_quat('-Z', 'Y').to_euler()
    for k in range(34): box('slat', (.004, 2.6, .034), (-1.5, -.4, .55 + k * .062), dark, rot=0)
    nb, _ = principled('nb', **{'Base Color': (.05, .06, .08, 1), 'Roughness': .6}); pg, _ = principled('pages', **{'Base Color': (.9, .89, .85, 1), 'Roughness': .8}); pen, _ = principled('pen', **{'Base Color': (.9, .28, .08, 1), 'Roughness': .3})
    box('pages', (.148, .208, .012), (.455, -.03, .006), pg, rot=math.radians(-11)); box('cover', (.152, .212, .003), (.455, -.03, .0135), nb, bevel=.001, rot=math.radians(-11))
    tube('pen', .0045, .14, (.36, -.07, .0045), pen, rot=(math.radians(90), 0, math.radians(24)))
    area('window', (-1.7, -1.1, 1.25), (1.1, 1.5), 26, (0, 0, .2), (1, .96, .9)); area('fill', (1.4, -1.6, .9), (1.5, 1.5), 9, (0, 0, .2), (.9, .95, 1))
    d = 1.552; vw = d * 36 / 50; camera((0, -d, .50), 50, shift_y=(.232 - .50) / vw, focus=d, fstop=2.8)
    px, py, pw, ph = .6390625, .2466667, .3510417, .7266667; x0 = -SW / 2 + px * SW; z1 = Z0 + SH - py * SH
    rect = to_frac([(x0, 0, z1), (x0 + pw * SW, 0, z1), (x0 + pw * SW, 0, z1 - ph * SH), (x0, 0, z1 - ph * SH)])
    render((2336, 1108), 0.0)
json.dump({'poster': rect}, open(OUT + '.json', 'w')); print('DONE', rect)
