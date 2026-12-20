#!/bin/sh
# Export the custom hardware and a full-size reference graphic. Run from anywhere.
set -eu
cd "$(dirname "$0")"
cad=${OPENSCAD:-openscad}
mkdir -p exports

export_view() {
    view=$1
    file=$2
    shift 2
    # Explicit camera avoids OpenSCAD 2021.01 auto-framing warnings on the CLI.
    "$cad" --hardwarnings --camera=0,0,0,0,0,0,650 \
        -D "view=\"$view\"" "$@" -o "exports/$file" CoreLit.scad
    test -s "exports/$file"
}

for part in camera_plate post_base laser_clamp; do
    export_view "$part" "$part.stl" --export-format binstl
done
export_view camera_dxf camera_plate.dxf
export_view base_dxf post_base.dxf
export_view target_art target.svg

# The SVG exporter adds a stroke and gray fill, which distort fine ruler marks.
sed -E 's/stroke="[^"]*"/stroke="none"/g; s/fill="[^"]*"/fill="black"/g' \
    exports/target.svg > exports/target-ink.svg
mv exports/target-ink.svg exports/target.svg
