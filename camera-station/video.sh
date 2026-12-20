#!/bin/sh
# Usage: ./video.sh [workflow|turntable]. OpenSCAD renders the physical motion.
set -eu
cd "$(dirname "$0")"
cad=${OPENSCAD:-openscad}
command -v "$cad" >/dev/null
command -v ffmpeg >/dev/null
mode=${1:-workflow}
case "$mode" in
    workflow)
        count=450
        output=CoreLit.mp4
        camera=0,0,0,0,0,0,7660
        size=2880,1440
        # Add a five-stage legend below the CAD viewport. Frame numbers
        # correspond to the 15 second timeline in lib/transfer.scad.
        filters="scale=1920:960:flags=lanczos,pad=1920:1080:0:0:0x112F45"
        filters="$filters,drawbox=x=44:y=991:w=7:h=58:color=0xDE4057:t=fill"
        filters="$filters,drawtext=font='Arial\:style=Bold':text='CoreLit':fontsize=52:x=76:y=1020-th/2:fontcolor=white"
        stage() {
            x=$((300+320*($1-1)))
            active="between(n,$2,$3)"
            filters="$filters,drawbox=x=$x:y=960:w=320:h=120:color=0x95213D:t=fill:enable='$active'"
            filters="$filters,drawtext=font='Arial':text='0$1    $4':x=$x+160-tw/2:y=1020-th/2:fontsize=33:fontcolor=0xABBFCB:enable='not($active)'"
            filters="$filters,drawtext=font='Arial\:style=Bold':text='0$1    $4':x=$x+160-tw/2:y=1020-th/2:fontsize=33:fontcolor=white:enable='$active'"
        }
        stage 1 0 50 Load
        stage 2 51 155 'Roll in'
        stage 3 156 247 Calibrate
        stage 4 248 304 Capture
        stage 5 305 449 'Roll out'
        # A short exposure cue over the top view, after the lasers are off.
        filters="$filters,drawbox=x=240:y=0:w=1440:h=960:color=white@0.55:t=fill:enable='eq(n,270)'"
        filters="$filters,drawbox=x=240:y=0:w=1440:h=960:color=white@0.24:t=fill:enable='between(n,271,272)'"
        ;;
    turntable)
        count=360
        output=Turntable.mp4
        camera=0,0,1050,64,0,0,9500
        size=2560,1920
        filters="scale=1440:1080:flags=lanczos"
        ;;
    *) echo "Use workflow or turntable" >&2; exit 2 ;;
esac

frames=$(mktemp -d "${TMPDIR:-/tmp}/corelit-motion.XXXXXXXX")
printf 'Rendering %s OpenSCAD frames in %s\n' "$count" "$frames"
"$cad" --preview --hardwarnings -q --colorscheme=Tomorrow --projection=ortho \
    --camera="$camera" --imgsize="$size" --animate "$count" -D "view=\"$mode\"" \
    -o "$frames/frame.png" CoreLit.scad
test -s "$frames/frame$(printf '%05d' "$((count-1))").png"

printf 'Encoding %s at 30 fps\n' "$output"
ffmpeg -hide_banner -loglevel warning -stats -framerate 30 -i "$frames/frame%05d.png" \
    -vf "$filters,format=yuv420p" -c:v libx264 -crf 15 -preset medium -movflags +faststart -an \
    -metadata title="CoreLit | Roller table" "$frames/$output"
mv "$frames/$output" "$output"
# Clean only the newly generated frames in this run's private temporary directory.
rm -f "$frames"/frame[0-9][0-9][0-9][0-9][0-9].png
rmdir "$frames"
printf 'Saved %s/%s\n' "$PWD" "$output"
