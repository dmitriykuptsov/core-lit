# CoreLit roller table for drill core imaging

Place a **1,000 × 400 mm tray with five lengthwise rows** on the left bay. Roll it by hand to the centre, take a photograph, then roll it to the right for unloading. Both posts stand behind the conveyor. The laser beams terminate on two of four matte strips outside the tray path.

[Transfer video](CoreLit.mp4) · [360° rotation](Turntable.mp4) · [Dimensioned drawings](Station.pdf) · [OpenSCAD model](CoreLit.scad) · [A3 targets](exports/targets-A3.pdf) · [Component exports](exports/)

![Roller table and the three tray positions](preview.png)

## Transfer sequence

| Step | Tray centre X | Left stop | Right stop | Operation |
| --- | ---: | --- | --- | --- |
| Load | −1,100 | Down | Up | Seat the tray on the left rollers and bring its long edge against the rear guide. |
| Roll in | −1,100 to 0 | Down | Up | Keep the tray against the guide and roll it gently to the right stop. |
| Align | 0 | Up | Up | Raise the left stop behind the tray. Confirm seating against the right stop. Check both dots on the rear strips. |
| Photograph | 0 | Up | Up | Switch off both lasers, let the tray settle and capture all rows together. |
| Roll out | 0 to +1,100 | Down | Down | Lower both stops, control the tray into the right bay and lift it off. Reset the right stop after the tray clears it. |

The 34 transverse rollers turn freely. The animation illustrates hand feeding. The table has no drive, sensors or automatic shutter control. The right blade face at X +500 sets the longitudinal datum. The left face at −503 leaves 3 mm of nominal play. The guide faces at Y +200 and −206 leave 6 mm of total lateral clearance. Check the real tray, including any ribs or handles, against those allowances. Each end bay has 100 mm of deck beyond the nominal tray end.

## View or regenerate the videos

Open **CoreLit.scad** in OpenSCAD 2021.01 or later with the `lib` directory beside it. Use **F5** to inspect the assembly. For a static view choose `position` of `load`, `capture` or `exit`. Set `view` to `deck`, `stop`, `head`, `camera` or `laser` to inspect a subassembly. The stop view shows the right blade lowered at exit. Enable `show_coverage` to inspect camera framing.

Use orthographic projection and **View → Animate** at 30 fps. Choose `workflow` with 450 steps for the 15-second transfer or `turntable` with 360 steps for the 12-second orbit. The transfer is framed for a 2:1 viewport. The CLI exports add a stage legend below it. The red beams and dots are enlarged for visibility.

From this folder run `./video.sh` to rebuild **CoreLit.mp4** at 1,920 × 1,080 or `./video.sh turntable` for **Turntable.mp4** at 1,440 × 1,080. OpenSCAD renders each frame from geometry. FFmpeg encodes H.264 and adds the transfer captions and exposure cue. Use an FFmpeg build with the drawtext filter. The `OPENSCAD` environment variable can point to the app binary. Each command replaces its own video upon successful encoding.

## Fit the station to your equipment

All dimensions are in millimetres. X runs along the tray, positive Y points away from the operator and Z is height above the floor. X and Y are zero under the tray centre.

| Measure before ordering parts | Default | How the model uses it |
| --- | ---: | --- |
| Top of rollers, `bench_height` | 850 | Sets leg length and all optical heights |
| Bay spacing, `bay_pitch` | 1,100 | Increases both wings in 100 mm increments. Each step adds one roller at either end |
| Rim height, `tray_height` | 82 | Illustrates the tray wall. The sample diameter is nominally 65 |
| Height of the representative core surface above the rollers, `crown_height` | 80 | Sets both target surfaces and the camera height |
| Lens perspective centre to that surface, `working_distance` | 1,210 | Sets the vertical position of the crossbar |
| Lens axis to tripod base including a pad, `base_offset` | 40 | Changes the post Y position and laser clamp depth |
| Tripod socket above the lens perspective centre, `socket_rise` | 50 | Locates the camera plate relative to the beam |
| Socket offset along X, `socket_x` | 0 | Positions the camera screw slot |
| Laser barrel, `laser_diameter` | 12 | Nominal 12.3 bore including `bore_allowance` |

**High-resolution camera.** A [Sony α7R V in 9,504 × 6,336 mode](https://www.sony.com/electronics/support/e-mount-body-ilce-7-series/ilce-7rm5/specifications) and a rectilinear 35 mm prime are the optical reference. The camera body is generic. Check the actual socket, grip, cables, battery access and lens before machining. The plate accepts a nominal 1/4″-20 tripod screw in a 6.8 mm slot. Choose the screw length to match the camera maker's engagement limit and the finished plate stack.

With a 35.7 × 23.8 mm sensor the approximate field is **1,234 × 823 mm**, giving **7,700 pixels along the tray**. This estimate uses `field width = working distance × sensor width / focal length`. The four strips span 1,040 × 620 mm edge to edge. Check all eight crosses and all four strips in live view after focusing. Lens distortion, focus breathing, camera crop and perspective affect the actual scale.

## Parts and layout

The drawings and supplied exports show the defaults. Use the table as a starting cut list. Confirm actual section dimensions and connection details with the fabricator.

| Qty | Component | Nominal dimensions and interface |
| ---: | --- | --- |
| 1 | Sealed deck | 3,400 × 1,040 × 30, upper face Z 780. Two 20 × 244 blade slots and two Ø20 pull-rod holes |
| 34 | Free rollers | Ø60 × 440 face, 100 pitch, axes run along Y at Z 820. First and last axes at X ±1,650 |
| 2 | Side rails and raised guides | 3,400 long. Roller bearings at Y ±233. Allow for the removable tray and its tolerances |
| 2 | Lift stops | 12 × 230 blade section, 214 high. 50 stroke from 18 below to 32 above roller tops. Blade and pull centres at X −509 and +506. Rods at Y −370 |
| 8 | Legs and levelling pads | 50 × 50 tube, 714 long plus 36 pad allowance. X ±650 and ±1,600 at Y ±435 |
| 9 | Upper aprons and lower rear rails | 50 × 50 tube, six at 900 long and three at 1,250 |
| 8 | Upper and lower transverse ties | 50 × 50 tube, 820 long |
| 3 + 8 | Rear diagonals and corner webs | Fit braces between the rear rails. Triangular webs have two 115 sides |
| 2 | Gantry posts | 80 × 80 T-slot extrusion, 1,610 long. Centres X ±650, Y 408 |
| 2 | [Post bases](exports/post_base.stl) | 124 × 184 × 10. Four outer Ø9 through holes. Four inner Ø9 with 90° countersinks to Ø18 from below. Tap the four Ø5 holes M6 × 1 for the angles |
| 4 | Post reinforcing angles | 64 wide, 120 high, 46 deep, 6 wall with a 5 web. Fit front and rear |
| 1 | Horizontal rail | 40 deep × 80 high T-slot, 1,380 long. Front face Y 328, centre Z 2,280. Horizontal slots on 40 pitch |
| 1 + 1 | Camera boom and rail | 80 × 80 arm, 240 long. 40 × 80 camera rail, 240 long, front face Y 48. Two 76 × 320 × 8 tie plates |
| 2 + 2 | Rail end plates and separate locking stops | 80 × 80 × 6 plates on 40 × 40 hole centres, with stops under the beam |
| 1 | [Camera plate](exports/camera_plate.stl) | 180 × 164 × 8. Four 9 mm slots for M8 T-nuts. Tripod screw accessible from behind, below the rail |
| 2 | [Laser clamps](exports/laser_clamp.stl) | 54 × 68 × 68. Four Ø6.6 bores on 34 × 40 centres for M6 T-nuts, 2 slit and Ø4.5 transverse pinch hole |
| 2 | Visible alignment modules | Complete cylindrical Class 1 dot units approved for exposed use, with retaining collars |
| 4 + 12 | Matte targets and supports | 400 × 60 × 6 strips parallel to X, three 40 × 40 supports per strip. Default support height 144 including shims |

### Assembly checks

1. Secure the level frame and support the two post bases through the deck. Confirm the post end taps, boom connections and support points before drilling. Square the beam and fit the separate locking stops under it.
2. Verify both stops on an empty roller bed. Check that the right blade rises between the rollers at X +450 and +550, the left between −550 and −450. Confirm the tray passes over both retracted blades and clears the targets, handles and posts.
3. Attach the camera with its base facing the rear rail. Use an anti-rotation mount, independent rated tether and cable strain relief. Align the lens axis over X 0, Y 0. The two laser clamps are at X ±320, Y +280. Check barrel fit, collars and alignment on the rear strips.
4. Install the four strip centres at X ±320, Y ±280. Shim the top faces to core height, including matte stock and adhesive. Use opaque supporting plates.

**Before construction.** This concept has no verified working load. The linkage is schematic. Have the fabricator specify the roller bearings, rated supports, positive stop locks, guarding, end restraints, tray handling and overhead retention for the actual loaded tray. The animation omits the operator, guards and locks. Check that the tray base spans the rollers and the centre remains stable under load.

**Safety and scope.** Use complete, documented Class 1 devices rated for the actual installation. Keep the beam paths terminated on the matte targets. Keep lasers off during loading, adjustment and photography. Avoid reflective surfaces and wet cores in the beam paths. See [UKHSA laser safety advice](https://www.gov.uk/government/publications/laser-radiation-safety-advice/laser-radiation-safety-advice). The assembly is a design concept. Tube walls, slots, fasteners and anchors are simplified. Have the fabricator check the full tray load, stability, deflection, joints, overhead retention and laser installation before use. The STL files describe geometry only and carry no load rating.

## Calibrate a photograph

1. Print [the A3 sheet](exports/targets-A3.pdf) twice at **100%** with automatic page fitting disabled. Verify the 100 mm line, then the 350 mm vertical cross spacing on each strip. A [single 60 × 400 mm SVG](exports/target.svg) is also provided.
2. Measure between the outer crosses on the installed strips. The outer rectangle is nominally 990 mm along X and 560 mm along Y. The laser spots check alignment of the gantry to the table. The printed crosses give the physical scale.
3. With lasers off, photograph a known ruler at core height under diffuse light. Lock focus and framing. Compare the upper and lower horizontal spans and both vertical spans in the full-resolution image. Correct alignment or lens distortion if scales differ. Check the ruler at the centre and ends before using a single scale for the whole tray.
4. Calculate `mm per pixel = measured distance in mm / distance in pixels` using the same image size and processing used for inference. For example, 990 mm over 7,623 px gives 0.12987 mm/px. Use your measured value for [CoreLit's CORE_MM_PER_PIXEL](../backend/vision/core_runs.py). This is a global setting. Recheck it after changing the camera, lens, height, resolution or crop. At a working distance of 1,210 mm, a 10 mm height difference alone changes scale by about 0.8%.

The targets are passive. This design does not change the application or add automatic target recognition.

## Export a modified component

Save any parameter changes in `CoreLit.scad`. From this directory run `./export.sh` with OpenSCAD on the shell path. On macOS you can also run `OPENSCAD=/Applications/OpenSCAD.app/Contents/MacOS/OpenSCAD ./export.sh`. The script updates the three STLs, two DXFs and single SVG in `exports/`. The PDFs and preview are snapshots of the default geometry.

For individual parts, set `view` to `camera_plate`, `post_base` or `laser_clamp`, press **F6** and export STL. For flat profiles select `camera_dxf` or `base_dxf`. Import the DXF coordinates as millimetres. Threads, countersinks and final fits require separate machining. The assembly view includes illustrative hardware and optical paths.
