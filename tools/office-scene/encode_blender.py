"""Encode the joined film's frames with Blender's own FFmpeg, in a background Blender (no time limit, the PC's CPU):
the three web versions for the deck (AV1, HEVC, H.264, each kept under Cloudflare's 25 MiB) and the two masters
(ProRes 422 HQ for editing, near-lossless H.264 for playing).

    blender -b --factory-startup --python encode_blender.py -- <film folder> [first-last] [only]

<film folder> holds frames/f_0001.jpg ...; writes <film folder>/web/ and <film folder>/master/. `first-last` limits the
frames (a trial); `only` is a comma-separated choice of av1,hevc,h264,prores,master. The HEVC file still needs its tag
set to hvc1 for Safari (ffmpeg -c copy -tag:v hvc1), which Blender does not do."""
import bpy, glob, os, sys, time

argv = sys.argv[sys.argv.index('--') + 1:]
film = os.path.abspath(argv[0]); files = sorted(glob.glob(os.path.join(film, 'frames', 'f_*.jpg')))
first, last = (int(v) for v in argv[1].split('-')) if len(argv) > 1 and argv[1] != 'all' else (1, len(files))
files = files[first - 1:last]; only = argv[2].split(',') if len(argv) > 2 else ['h264', 'hevc', 'av1', 'prores', 'master']
FPS = 60; SECONDS = len(files) / FPS
RATE = int(22.0 * 1048576 * 8 / max(SECONDS, 1.0) / 1000)    # kb/s that keep a web file near 22 MiB

scene = bpy.context.scene; r = scene.render
r.resolution_x, r.resolution_y, r.resolution_percentage = 2640, 960, 100; r.fps, r.fps_base = FPS, 1.0
scene.frame_start, scene.frame_end = 1, len(files)
scene.view_settings.view_transform = 'Standard'; scene.view_settings.look = 'None'; scene.view_settings.exposure = 0.0
ed = scene.sequence_editor_create(); strips = ed.strips if hasattr(ed, 'strips') else ed.sequences
strip = strips.new_image('film', files[0], 1, 1)
for f in files[1:]: strip.elements.append(os.path.basename(f))
try: strip.colorspace_settings.name = 'sRGB'
except Exception: pass
r.use_sequencer = True; r.use_compositing = False

JOBS = {
    'h264':   ('web/cover-loop-h264-blender.mp4', 'MPEG4', 'H264', dict(rate=RATE)),
    'hevc':   ('web/cover-loop-hevc-blender.mp4', 'MPEG4', 'H265', dict(rate=RATE)),
    'av1':    ('web/cover-loop-av1.mp4', 'MPEG4', 'AV1', dict(rate=RATE)),
    'av1crf': ('web/cover-loop-av1-crf.mp4', 'MPEG4', 'AV1', dict(crf=int(os.environ.get('AV1_CRF', '32')))),        # constant quality: the bits go where the picture moves
    'h264crf': (f"web/cover-loop-h264-crf{os.environ.get('H264_CRF', '26')}.mp4", 'MPEG4', 'H264', dict(crf=int(os.environ.get('H264_CRF', '26')))),     # the same for the others: a fixed bitrate starves the bursts of particles
    'hevccrf': (f"web/cover-loop-hevc-crf{os.environ.get('HEVC_CRF', '28')}.mp4", 'MPEG4', 'H265', dict(crf=int(os.environ.get('HEVC_CRF', '28')))),
    'prores': ('master/AFFES offices film 60fps ProRes.mov', 'QUICKTIME', 'PRORES', dict()),
    'master': ('master/AFFES offices film 60fps.mp4', 'MPEG4', 'H264', dict(crf=10)),
}
for key in only:
    path, fmt, codec, how = JOBS[key]; os.makedirs(os.path.dirname(os.path.join(film, path)), exist_ok=True)
    im = r.image_settings
    if hasattr(im, 'media_type'): im.media_type = 'VIDEO'          # Blender 5: a video is its own kind of output
    im.file_format = 'FFMPEG'
    try: im.color_management = 'FOLLOW_SCENE'
    except Exception: pass
    ff = r.ffmpeg; ff.format = fmt; ff.codec = codec; ff.gopsize = 240; ff.use_max_b_frames = False; ff.audio_codec = 'NONE'
    if codec == 'PRORES': ff.ffmpeg_prores_profile = '422_HQ'
    elif 'crf' in how: ff.constant_rate_factor = 'CUSTOM'; ff.custom_constant_rate_factor = how['crf']; ff.ffmpeg_preset = 'GOOD'
    else:
        ff.constant_rate_factor = 'NONE'; ff.video_bitrate = how['rate']; ff.minrate = 0; ff.maxrate = how['rate'] * 2; ff.buffersize = how['rate'] * 2; ff.ffmpeg_preset = 'BEST' if codec == 'H264' else 'GOOD'      # AV1 and HEVC at their best take hours here
    r.filepath = os.path.join(film, path); r.use_file_extension = False
    t0 = time.time(); bpy.ops.render.render(animation=True)
    print(f'{key}: {path} {os.path.getsize(os.path.join(film, path)) / 1048576:.1f} MiB in {time.time() - t0:.0f} s', flush=True)
print('encoded', len(files), 'frames', flush=True)
