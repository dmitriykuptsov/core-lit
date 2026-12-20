// The plate is drawn flat. Its drawing origin is the lens axis in X and
// nominal socket height in Z. The rear face seats on the front of the rail.
module camera_pattern() {
    difference() {
        translate([0,50]) panel(180,164,10);
        for (s=sides) {
            for (h=[70,110]) translate([s*61,h]) slot(20,9);
            translate([s*79,14]) rotate(90) slot(18,6);
        }
        translate([socket_x,0]) rotate(90) slot(24,6.8);
    }
}

module camera_plate() {
    linear_extrude(plate_t) camera_pattern();
}

// Clamp is built upright, base on Z=0. The bore is on X=Y=0.
// Rear mounting face moves with the camera offset, so lasers stay over Y=0.
module laser_clamp() {
    difference() {
        translate([0,(beam_front-20)/2,0]) slab(54,beam_front+20,68,4);
        translate([0,0,-eps]) cylinder(h=68+2*eps,d=laser_diameter+bore_allowance);
        translate([-1,-21,-eps]) cube([2,21,68+2*eps]);
        translate([-28,-13,34]) rotate([0,90,0]) cylinder(h=56,d=4.5);
        for (s=sides,j=sides)
            translate([s*17,beam_front+eps,34+j*20]) rotate([90,0,0])
                cylinder(h=beam_front+20+2*eps,d=6.6);
    }
}

module crossbar(length) {
    translate([0,beam_front+20,beam_z]) {
        box(0,0,0,length,40,80,alloy);
        for (i=sides) {
            for (j=sides) box(0,20*i,20*j,length,0.2,8,navy);
            box(0,0,40*i,length,8,0.2,navy);
            box(i*(length/2+1.5),0,0,3,40,80,navy);
        }
    }
}

module mounted_laser(s) {
    translate([s*target_x,0,beam_z]) {
        color(red) translate([0,0,-34]) laser_clamp();
        for (i=sides,j=sides) front_cap(17*i,-20,20*j,6);
        // Pinch screw, nut and representative unmodified dot module.
        translate([27,-13,0]) rotate([0,90,0]) cap(4);
        translate([-27,-13,0]) rotate([0,-90,0]) color(silver) cylinder(d=8,h=4,$fn=6);
        color(black) translate([0,0,-53]) cylinder(d=laser_diameter,h=107);
        for (z=[-45,34])
            color(navy) translate([0,0,z]) cylinder(d=laser_diameter+7,h=7);
        color(ruby) translate([0,0,-51]) cylinder(d=laser_diameter+0.5,h=2);
        color(ink) translate([0,0,-53.2]) cylinder(d=laser_diameter*0.6,h=0.2);
    }
}

// Placeholder camera body and 35 mm prime. Optical centre and bore axis are
// coincident in plan. Replace the envelope with actual equipment measurements.
module camera_body() {
    body_front=socket_rise-38;
    translate([0,0,eye_z]) {
        color(black) translate([0,(base_offset-58)/2,body_front])
            slab(138,base_offset+58,74,12);
        color(ink) translate([54,-7,body_front-20]) slab(32,88,54,12);
        color(ink) translate([-5,-47,body_front+22]) slab(54,40,60,6);
        color(blue) translate([-5,-65,body_front+75]) slab(36,8,8,2);
        color(silver) translate([47,-59,body_front+43]) rotate([90,0,0]) cylinder(h=6,d=24);
        color(red) translate([47,-65,body_front+43]) rotate([90,0,0]) cylinder(h=2,d=16);
        for (i=[0:2]) front_cap(-54+12*i,-58,body_front+44,4);
        color(ink) translate([-8,-6,body_front+74]) slab(95,64,3,4);
        color(blue) translate([-8,-6,body_front+77]) slab(87,56,1,3);

        // Lens points down. Keep the optical axis centered over the tray.
        color(ink) translate([0,0,-54]) cylinder(r=35,h=body_front+54);
        color(silver) translate([0,0,body_front-6]) cylinder(r=36,h=6);
        color(red) translate([0,0,-40]) cylinder(r=36,h=5);
        for (z=[-32:4:-12]) color(black) translate([0,0,z]) cylinder(r=37,h=3);
        color(black) translate([0,0,-55]) difference() {
            cylinder(r=38,h=11);
            translate([0,0,-1]) cylinder(r=31,h=13);
        }
        color("#135568") translate([0,0,-54.5]) cylinder(r=30,h=1);
        color("#15283B") translate([0,0,-54.7]) cylinder(r=22,h=0.3);
    }
}

module mounted_camera() {
    color(red) translate([0,beam_front,socket_z]) rotate([90,0,0]) camera_plate();
    for (s=sides,h=[70,110]) front_cap(s*61,base_offset,socket_z+h);
    translate([socket_x,beam_front,socket_z]) rotate([-90,0,0]) cap(6.35);
    camera_body();
}

module head() {
    // A short central boom reaches over the lane from the rear crossbar.
    translate([0,target_y,0]) {
        crossbar(beam_l);
        for (s=sides) mounted_laser(s);
    }
    crossbar(240);
    mid=beam_front+(target_y+40)/2;
    box(0,mid,beam_z,80,target_y-40,80,alloy);
    for (s=sides) {
        box(40*s,mid,beam_z,0.2,target_y-40,8,navy);
        box(0,mid,beam_z+44*s,76,target_y+40,8,red);
        for (y=[beam_front+20,rear_beam_front+20],i=sides)
            translate([20*i,y,beam_z+48*s]) rotate([s<0 ? 180 : 0,0,0]) cap();
    }
    mounted_camera();
}
