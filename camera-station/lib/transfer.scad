// Manual roller conveyor, indexed at X=0. The two 12 mm blades run in
// separate gaps. The upstream face leaves 3 mm play for the nominal tray.
function blade_x(side) = side>0 ? tray_l/2+6 : -tray_l/2-9;
function ramp(t,a,b) = let(u=min(1,max(0,(t-a)/(b-a)))) u*u*(3-2*u);

module lift_stop(side,up) {
    // Linear lift linkage under the bed, with handle outside the guides.
    blade_top=bench_height-18+50*up;
    link_z=blade_top-214;
    x=blade_x(side);
    box(x,0,(blade_top+link_z)/2,12,230,214,up>0 ? red : navy);
    box(x,-160,link_z-10,22,440,20,blue);
    for (s=sides) box(x+14*s,0,deck_z-deck_t-30,14,240,60,navy);
    translate([x,-370,link_z]) color(silver) cylinder(h=214,d=14);
    translate([x,-370,deck_z]) color(navy)
        difference() {
            cylinder(d=46,h=28);
            translate([0,0,-1]) cylinder(d=16,h=30);
        }
    translate([x,-370,blade_top]) color(red) cylinder(d=44,h=26);
    translate([x,-370,blade_top+26]) color(white) cylinder(d=23,h=1);
}

module conveyor(x,entry,stop) {
    for (s=sides) {
        box(0,s*233,deck_z+33,deck_l,20,66,navy);
        // Push to the rear guide. The operator side allows 6 mm of play.
        inside=s>0 ? 200 : 206;
        box(0,s*233,bench_height,deck_l,20,8,blue);
        box(0,s*(inside+243)/2,bench_height+14,deck_l,243-inside,20,blue);
        box(0,s*233,bench_height+25,deck_l,20,2,alloy);
    }
    for (i=[0:deck_l/roller_pitch-1]) {
        rx=(i+0.5)*roller_pitch-deck_l/2;
        // Only rollers under the tray rotate. No slip at the top tangent.
        first=max(-bay_pitch,rx-tray_l/2);
        distance=max(0,min(x,rx+tray_l/2)-first);
        theta=distance*360/(PI*roller_d);
        translate([rx,0,bench_height-roller_d/2]) {
            rotate([90,0,0]) color(ink) cylinder(d=14,h=446,center=true,$fn=16);
            rotate([0,theta,0]) {
                rotate([90,0,0]) color(silver) cylinder(d=roller_d,h=440,center=true,$fn=40);
                // Witness stripe flush with the rotating surface.
                rotate([90,0,0]) color(blue) linear_extrude(436,center=true)
                    polygon([[-2,27],[2,27],[2,29.92],[0,30],[-2,29.92]]);
            }
            for (s=sides) translate([0,s*214,0]) rotate([90,0,0])
                color(blue) cylinder(d=roller_d+0.2,h=8,center=true,$fn=32);
        }
        front_cap(rx,-243,bench_height-30,8);
    }
    lift_stop(-1,entry);
    lift_stop(1,stop);
}

module floor_shadow() {
    if ($preview) {
        for (i=[-end_leg,-post_x,post_x,end_leg],j=sides,k=[0:4]) color([0.08,0.14,0.20,0.04])
            translate([i,j*leg_y,-k-1]) cylinder(h=0.5,r=42+k*12);
        for (k=[0:10]) color([0.08,0.14,0.20,0.01])
            translate([0,0,-k-1]) scale([1,0.38,1]) cylinder(h=0.5,r=end_leg-450+60*k,$fn=72);
    }
}

// 15 s cycle. Animate with an overhead orthographic view. Rotate the actual
// geometry for each camera angle, independent of the desktop viewport.
module workflow() {
    t=15*$t;
    x=bay_pitch*(ramp(t,1.7,5.2)+ramp(t,11,14.45)-1);
    lift=180*(1-ramp(t,0.1,1.45));
    entry=ramp(t,5.25,5.85)*(1-ramp(t,10.25,10.9));
    stop=1-ramp(t,10.25,10.9);
    lasers=show_lasers && t>=6 && t<8;
    through_lens=t>=8.25 && t<10.15;

    if (through_lens) {
        // The capture shows the rollers, stops and scales without the gantry.
        scale(3173/coverage_y) translate([0,0,-datum_z])
            station(true,x,lift,entry,stop,false);
        // Mask beyond the sensor sides in the 2:1 presentation viewport.
        for (s=sides) box(s*(3173*coverage_x/coverage_y/2+1050),0,1800,2100,3500,2,navy);
    } else {
        // Ease from an elevated conveyor view into an overview for alignment.
        wide=ramp(t,3.6,5.9)-ramp(t,10.25,11.7);
        tilt=29+32*wide;
        yaw=-8+16*ramp(t,0,15);
        focus=bench_height+190+135*wide;
        scale((1.235-0.175*wide)*3400/deck_l) rotate([-tilt,0,0]) rotate([0,0,yaw])
            translate([0,0,-focus]) {
                station(false,x,lift,entry,stop,lasers);
                floor_shadow();
            }
    }
}
