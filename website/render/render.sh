#!/bin/zsh
# Renders every picture in ../img from scene.py. Mac only, because it renders on Metal.
# Needs Chrome, and: brew install blender ffmpeg libavif webp
#
#   ./render.sh                         full quality, straight into ../img
#   OUT=/tmp/draft ./render.sh 1000 12  a quick rough one somewhere else: width, samples
set -e
cd ${0:a:h}
W=${1:-2880} S=${2:-96} OUT=${OUT:-../img} T=$(mktemp -d)
trap 'rm -rf $T' EXIT
mkdir -p $OUT

chrome() {  # page, width, height: a 2x picture of what the screens show
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless --hide-scrollbars --force-device-scale-factor=2 \
    --user-data-dir=$T/profile --window-size=$2,$3 --screenshot=$T/$1.png file://$PWD/$1.html 2>/dev/null
}
scene() { blender -b --factory-startup --python-exit-code 1 -P scene.py -- --wall $T/wall.png $@ > $T/log || { cat $T/log; exit 1 } }

chrome wall 1660 720
chrome drawing 1480 924
scene --w $W --samples $S --layer all --out $T/all.png
scene --w $W --samples $S --layer base --out $T/plain.png
blender -b --factory-startup -P split.py -- $T/all.png $T/plain.png $T | grep CABLE   # .cable in style.css uses these
scene --view pen --w $((W * 5 / 9)) --samples $((S + 14)) --tabscreen $T/drawing.png --out $T/pen.png
scene --view plug --w $((W * 5 / 9)) --samples $((S + 14)) --out $T/plug.png

size() { ffmpeg -y -loglevel error -i $T/$1.png -vf "scale=$2:-1:flags=lanczos" $T/$3.png }
avif() { avifenc -q $2 --qalpha 80 -s 4 -j 4 -y 420 $T/$1.png $OUT/$1.avif > /dev/null }
for w in 1400 2100 2880; do size base $w desk-$w; avif desk-$w 66; done
cwebp -quiet -q 80 -alpha_q 85 -m 6 $T/desk-2100.png -o $OUT/desk-2100.webp
size cable "iw*2100/$W" small; mv $T/small.png $T/cable.png; avif cable 66
cwebp -quiet -q 80 -alpha_q 85 -m 6 $T/cable.png -o $OUT/cable.webp
for v in pen plug; do avif $v 62; size $v 800 $v-800; avif $v-800 62; cwebp -quiet -q 82 -m 6 $T/$v.png -o $OUT/$v.webp; done
ls -l $OUT
