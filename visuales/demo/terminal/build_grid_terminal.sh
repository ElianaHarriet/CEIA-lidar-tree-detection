#!/bin/bash
# Reconstruye grid_terminal.mp4 (28 s, 1920x1080) desde la grabacion de Warp.
# Receta original del 2026-12-05 (recuperada de opencode.db).
set -euo pipefail

FF=/opt/homebrew/bin/ffmpeg
SRC="/Users/elianah/Downloads/_forest_lidar_pipeline _ Warp - 29 November 2026.mp4"
OUT="$(cd "$(dirname "$0")" && pwd)"
CROP="crop=1750:984:0:150,scale=960:540,fps=30,format=yuv420p"
SPEED=9

mkdir -p "$OUT/tiles"
cd "$OUT"

build() {
  name=$1; shift
  n=0; fc=""; ins=""
  while [ $# -gt 0 ]; do
    ins="$ins -ss $1 -t $2 -i \"$SRC\""
    fc="${fc}[${n}:v]setpts=PTS/${SPEED},${CROP}[v${n}];"
    n=$((n+1)); shift 2
  done
  fc="${fc}[v0][v1]..."
  # concat de n entradas
  inputs=""
  i=0
  while [ $i -lt $n ]; do inputs="${inputs}[v$i]"; i=$((i+1)); done
  fc=$(echo "$fc" | sed "s/\[v0\]\[v1\]\.\.\./${inputs}concat=n=${n}:v=1:a=0[out]/")
  eval "$FF -v error $ins -filter_complex \"${fc}\" -map \"[out]\" -c:v libx264 -crf 18 -pix_fmt yuv420p -movflags +faststart \"tiles/${name}.mp4\" -y"
  echo "tiles/${name}.mp4 ok"
}

build t1 95 84 480 84 1500 84
build t2 1830 84 2100 84 2280 84
build t3 2430 84 2500 84 2560 84
build t4 700 63 2370 63 2620 63 2730 63

$FF -v error -i tiles/t1.mp4 -i tiles/t2.mp4 -i tiles/t3.mp4 -i tiles/t4.mp4 \
  -filter_complex "[0:v][1:v][2:v][3:v]xstack=inputs=4:layout=0_0|w0_0|0_h0|w0_h0,drawbox=x=958:y=0:w=4:h=1080:color=0x0E2103@1:t=fill,drawbox=x=0:y=538:w=1920:h=4:color=0x0E2103@1:t=fill,format=yuv420p[v]" \
  -map "[v]" -c:v libx264 -crf 18 -pix_fmt yuv420p -movflags +faststart \
  grid_terminal.mp4 -y

ls -la grid_terminal.mp4 tiles/
/opt/homebrew/bin/ffprobe -v error -show_entries format=duration -show_entries stream=width,height,r_frame_rate -of default=noprint_wrappers=1 grid_terminal.mp4
