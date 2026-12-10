#!/bin/sh
# Encode the cover loop's frames (from make.py) into the clip the deck plays, and take the still the exports use.
# Usage: tools/cover-loop/encode.sh <out folder of make.py>      (needs ffmpeg; run from the repository's root)
set -e
SRC="$1"
ffmpeg -v error -y -framerate 24 -i "$SRC/frames/f_%04d.png" -c:v libx264 -profile:v high -pix_fmt yuv420p -preset veryslow -crf 23 \
  -g 240 -bf 2 -color_primaries bt709 -color_trc bt709 -colorspace bt709 -color_range tv -movflags +faststart -an public/media/cover-loop.mp4
ffmpeg -v error -y -i "$SRC/frames/f_0001.png" -c:v libwebp -quality 88 src/img/cover-loop.webp
ls -la public/media/cover-loop.mp4 src/img/cover-loop.webp
