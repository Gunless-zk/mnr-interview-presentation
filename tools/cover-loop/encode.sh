#!/bin/sh
# Encode the loop's frames (from make.py) into the clip the deck plays, and take its first frame twice: as the picture
# under the clip on the cover (built into the deck, used by the exports) and as the unlock screen's poster.
# Usage: tools/cover-loop/encode.sh <out folder of make.py> [crf]      (needs ffmpeg; run from the repository's root)
set -e
SRC="$1"; CRF="${2:-27}"
ffmpeg -v error -y -framerate 24 -i "$SRC/frames/f_%04d.png" -c:v libx264 -profile:v high -pix_fmt yuv420p -preset veryslow -crf "$CRF" \
  -g 250 -bf 2 -color_primaries bt709 -color_trc bt709 -colorspace bt709 -color_range tv -movflags +faststart -an public/media/cover-loop.mp4
ffmpeg -v error -y -i "$SRC/frames/f_0001.png" -c:v libwebp -quality 86 src/img/cover-loop.webp       # full size: the exports and a large screen use it
ffmpeg -v error -y -i "$SRC/frames/f_0001.png" -q:v 4 public/media/cover-loop.jpg
ls -la public/media/cover-loop.mp4 public/media/cover-loop.jpg src/img/cover-loop.webp
