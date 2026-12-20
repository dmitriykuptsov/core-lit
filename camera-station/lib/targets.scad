// Common 1:1 artwork for both removable 60 x 400 mm matte references.
// Thin perimeter defines the exact print extent in the 2D export.
module target_art() {
    difference() {
        square([60,400],center=true);
        square([59,399],center=true);
    }
    for (y=[-190:5:190]) {
        tick = y%50==0 ? 10 : y%10==0 ? 6 : 3;
        for (s=sides)
            translate([s*(28-tick/2),y]) square([tick,0.7],center=true);
    }
    for (s=sides) translate([0,s*mark_y]) {
        for (r=[0,90]) rotate(r) square([30,1],center=true);
        for (i=sides,j=sides) if (i==j)
            translate([7*i,7*j]) square([9,9],center=true);
    }
    for (r=[7,14]) difference() { circle(r=r); circle(r=r-1.6); }
    for (i=[0:3]) rotate(i*90) translate([9,0]) square([14,0.8],center=true);
}

module targets() {
    height=datum_z-deck_z;
    for (i=sides,j=sides) translate([i*target_x,j*target_y,deck_z]) rotate([0,0,90]) {
        // Matching longitudinal references sit outside the roller lane.
        for (y=[-145,0,145])
            box(0,y,(height-6)/2,40,40,height-6,navy);
        box(0,0,height-3,60,400,6,white);
        color(ink) translate([0,0,height]) linear_extrude(0.12) target_art();
    }
}

// The light is a display overlay, never part of a component export.
module spots() {
    for (s=sides) translate([s*target_x,0,datum_z]) {
        color("#FF2233") cylinder(d=6,h=0.4);
        color("#FFCC88") translate([0,0,0.4]) cylinder(d=2.5,h=0.2);
    }
}

module laser_paths() {
    spots();
    for (s=sides) translate([s*target_x,0,datum_z]) {
        color("#FF183B") cylinder(d=3.2,h=beam_z-53-datum_z,$fn=12);
        color([1,0.02,0.13,0.12]) cylinder(d=8,h=beam_z-53-datum_z,$fn=12);
    }
}

// Approximate rectilinear field at the reference plane.
module coverage() {
    color(aqua) translate([0,0,datum_z]) linear_extrude(1)
        difference() {
            square([coverage_x,coverage_y],center=true);
            square([coverage_x-6,coverage_y-6],center=true);
        }
    if (view!="deck") for (s=sides,j=sides)
        color([0.05,0.7,0.65,0.55]) hull() {
            translate([0,0,eye_z]) sphere(d=2,$fn=8);
            translate([s*coverage_x/2,j*coverage_y/2,datum_z]) sphere(d=2,$fn=8);
        }
}
