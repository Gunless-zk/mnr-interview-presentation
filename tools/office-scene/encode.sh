#!/bin/sh
# Encode the office clip's frames (from make_office.py --view wide --loop) into what the deck uses:
#   public/media/cover-loop.mp4    the clip (2560 x 1080: the unlock screen and the cover each show a part of its width)
#   public/media/cover-loop.jpg    its first frame, the map alone: the unlock screen's poster
#   public/media/cover-still.jpg   a frame of the finished model: the unlock screen with reduced motion
#   src/img/cover-loop.webp        the same frame, the left 1920 x 1080 of it: the picture under the clip on the cover,
#                                  and the cover in the exports
# Usage: tools/office-scene/encode.sh <folder with frames/f_0001.jpg ...> [crf] [still frame]      (needs ffmpeg; run from the repository's root)
set -e
SRC="$1"; CRF="${2:-26}"; STILL="${3:-0200}"; EXT=jpg; [ -f "$SRC/frames/f_0001.png" ] && EXT=png
ffmpeg -v error -y -framerate 24 -i "$SRC/frames/f_%04d.$EXT" -c:v libx264 -profile:v high -pix_fmt yuv420p -preset veryslow -crf "$CRF" \
  -g 288 -bf 2 -color_primaries bt709 -color_trc bt709 -colorspace bt709 -color_range tv -movflags +faststart -an public/media/cover-loop.mp4
ffmpeg -v error -y -i "$SRC/frames/f_0001.$EXT" -q:v 4 public/media/cover-loop.jpg
ffmpeg -v error -y -i "$SRC/frames/f_$STILL.$EXT" -q:v 3 public/media/cover-still.jpg
ffmpeg -v error -y -i "$SRC/frames/f_$STILL.$EXT" -vf "crop=1920:1080:0:0" -c:v libwebp -quality 88 src/img/cover-loop.webp
ls -la public/media/cover-loop.mp4 public/media/cover-loop.jpg public/media/cover-still.jpg src/img/cover-loop.webp
