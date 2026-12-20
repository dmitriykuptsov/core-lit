// CoreLit | Drill core imaging station. All dimensions in mm.
// Open this file in OpenSCAD 2021.01 or later. See README.md before fabrication.
// +X along the cores, +Y away from the operator, +Z up. Origin below tray centre.

/* [View] */
view = "assembly"; // [assembly,workflow,turntable,deck,stop,head,camera,laser,camera_plate,laser_clamp,post_base,camera_dxf,base_dxf,target_art]
// Workflow animates the transfer. Other views use this static station.
position = "capture"; // [load,capture,exit]
show_lasers = true;
show_coverage = false;
show_samples = true;

/* [Tray and bench] */
// Measure to the surface you will use for the scale calculation.
crown_height = 80; // [70:1:125]
// Outside height of tray rim
tray_height = 82; // [55:1:140]
// Height at the top of the rollers, measured from the floor
bench_height = 850; // [750:5:1000]
// Distance from the centre of the tray at loading or unloading to the camera
bay_pitch = 1100; // [1100:100:1500]

/* [Camera and lens] */
// Perspective centre of lens to the core surface
working_distance = 1210; // [1000:5:1300]
focal_mm = 35;
sensor_width = 35.7;
sensor_height = 23.8;
image_width_px = 9504;
// Height of the tripod socket above the perspective centre when pointed down
socket_rise = 50; // [35:1:85]
// Distance from lens axis to the flat camera base, including any pad
base_offset = 40; // [36:1:55]
// X position of the tripod socket relative to the lens axis
socket_x = 0; // [-28:1:28]

/* [Laser holder] */
// Body diameter of the cylindrical alignment module
laser_diameter = 12; // [10:0.5:16]
bore_allowance = 0.3; // [0.1:0.1:0.5]

/* [Hidden] */
$fn = $preview ? 32 : 64;
eps = 0.05;
sides = [-1,1];
tray_l = 1000;
tray_w = 400;
rows = 5;
roller_pitch = 100;
roller_d = 60;
deck_l = 2*bay_pitch+1200;
deck_w = 1040;
deck_t = 30;
deck_z = bench_height-70;
end_leg = deck_l/2-100;
leg_y = 435;
post_x = 650;
post_l = 1610;
base_t = 10;
beam_l = 2*post_x+80;
plate_t = 8;
beam_front = base_offset+plate_t;
target_x = 320;
target_y = 280;
rear_beam_front = beam_front+target_y;
post_y = rear_beam_front+80;
datum_z = bench_height+crown_height;
eye_z = datum_z+working_distance;
socket_z = eye_z+socket_rise;
beam_z = socket_z+90;
post_top = deck_z+base_t+post_l;
mark_y = 175;
coverage_x = sensor_width*working_distance/focal_mm;
coverage_y = sensor_height*working_distance/focal_mm;
mm_per_px = coverage_x/image_width_px;

navy   = "#18354A";
blue   = "#315872";
ink    = "#14212C";
black  = "#242B33";
red    = "#A32240";
ruby   = "#DF4150";
silver = "#AEBFCA";
alloy  = "#CAD5DD";
white  = "#F6F7F2";
ivory  = "#E1E6E3";
aqua   = "#55D2C5";

assert(crown_height>=70 && crown_height<=125 && tray_height>crown_height-65,
       "Tray walls must clear the bottom of the sample channels.");
assert(beam_z+40<=post_top-20, "Crossbar too high. Increase post_l or lower the camera.");
assert(beam_z-60>bench_height+200, "Crossbar runs into base brackets.");
assert(base_offset>=36 && base_offset<=55 && abs(socket_x)<=28 && socket_rise>=35,
       "Verify camera envelope, tripod slot and beam offsets.");
assert(laser_diameter>=10 && laser_diameter<=16 && bore_allowance>0 && bore_allowance<=0.5,
       "Check the split clamp and pinch screw clearances.");
assert(min([sensor_width,sensor_height,focal_mm,image_width_px,working_distance])>0,
       "Camera settings must be positive.");
assert(bay_pitch>=1100 && bay_pitch%roller_pitch==0, "Use whole 100 mm pitches for both end bays.");
assert(post_y+92<=deck_w/2 && post_y-92>target_y+30, "Post base hits the edge or target line.");
assert(target_y-30>tray_w/2+43 && roller_pitch/2-roller_d/2>15, "Check guides and stop clearance.");
assert(position=="load" || position=="capture" || position=="exit", "Unknown tray station.");

echo("Table L, W, top height, overall height (mm)", [deck_l,deck_w,bench_height,post_top+4]);
echo("Post centre X (+/-), Y, beam centre Z from floor (mm)", [post_x,post_y,beam_z]);
echo("Tray L, W, rows", [tray_l,tray_w,rows]);
echo("Outer target cross spacing X, Y (mm)", [2*(target_x+mark_y),2*target_y]);
echo("Rollers, pitch and bay centres", [deck_l/roller_pitch,roller_pitch,[-bay_pitch,0,bay_pitch]]);
echo("Approx. field (mm), mm/px and tray length (px)", [coverage_x,coverage_y,mm_per_px,round(tray_l/mm_per_px)]);
if (coverage_x<2*(target_x+200) || coverage_y<2*(target_y+30))
    echo("CAUTION - framing crops the tray or rulers. Adjust lens, height or sensor.");

include <lib/common.scad>
include <lib/bench.scad>
include <lib/targets.scad>
include <lib/optics.scad>
include <lib/transfer.scad>

$vpr = view=="workflow" ? [0,0,0] : view=="turntable" ? [64,0,0] :
       view=="stop" ? [64,0,42] :
       view=="deck" ? [40,0,15] : view=="camera" || view=="laser" ? [72,0,32] : [68,0,14];
$vpt = view=="deck" ? [0,0,bench_height+30] :
       view=="stop" ? [blade_x(1),-115,bench_height-80] :
       view=="turntable" ? [0,0,post_top/2-150] :
       view=="camera" ? [0,0,socket_z+25] :
       view=="laser" ? [target_x,target_y+25,beam_z] :
       view=="head" ? [0,150,beam_z] :
       view=="assembly" ? [0,0,post_top/2] : [0,0,0];
$vpd = view=="workflow" ? 7660 :
       view=="turntable" ? 2.8*deck_l : view=="stop" ? 1550 :
       view=="assembly" || view=="deck" ? 2.65*deck_l : view=="head" ? 3700 :
       view=="camera" ? 950 : view=="laser" ? 430 : view=="target_art" ? 1100 : 580;

module station(deck_only=false, x=position=="load" ? -bay_pitch : position=="exit" ? bay_pitch : 0,
               lift=0, entry=position=="capture" ? 1 : 0, stop=position=="exit" ? 0 : 1,
               lit=show_lasers && position=="capture") {
    assert((entry==0 || x>=0) && (stop==0 || x<=0), "A raised blade blocks the tray.");
    assert(!lit || (x==0 && entry==1 && stop==1), "Only align with the tray stopped.");
    bench();
    conveyor(x,entry,stop);
    translate([x,0,lift]) tray();
    targets();
    if (show_coverage) coverage();
    if (!deck_only) {
        gantry();
        head();
        if (lit) translate([0,target_y,0]) laser_paths();
    } else {
        for (s=sides) post_foot(s);
        if (lit) translate([0,target_y,0]) spots();
    }
}

// Preview only. A full orbit and a gentle change in elevation repeat at t=1.
module turntable() {
    translate([0,0,post_top/2])
    rotate([6*cos(720*$t),0,0])
    rotate([0,0,-16+360*$t])
    translate([0,0,-post_top/2]) {
        station();
        floor_shadow();
    }
}

if (view=="workflow") workflow();
else if (view=="turntable") turntable();
else if (view=="assembly" || view=="deck") station(view=="deck");
else if (view=="stop") lift_stop(1,position=="exit" ? 0 : 1);
else if (view=="head") head();
else if (view=="camera") {
    crossbar(240);
    mounted_camera();
} else if (view=="laser") {
    translate([target_x,target_y,0]) crossbar(140);
    translate([0,target_y,0]) mounted_laser(1);
} else if (view=="camera_plate") camera_plate();
else if (view=="laser_clamp") laser_clamp();
else if (view=="post_base") post_base();
else if (view=="camera_dxf") camera_pattern();
else if (view=="base_dxf") base_pattern();
else if (view=="target_art") target_art();
else assert(false, str("Unknown view: ",view));
