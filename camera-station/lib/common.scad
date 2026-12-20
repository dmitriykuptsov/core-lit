// Rounded rectangle centered on the XY origin, and an extrusion starting at z=0.
module panel(w,d,r=3) {
    offset(r=r) square([w-2*r,d-2*r],center=true);
}

module slab(w,d,t,r=3) {
    linear_extrude(t) panel(w,d,r);
}

module slot(travel,d) {
    hull() for (s=sides) translate([s*travel/2,0]) circle(d=d);
}

module box(x,y,z,w,d,h,c) {
    color(c) translate([x,y,z]) cube([w,d,h],center=true);
}

// Representative socket heads only. Threads and hidden bolt lengths omitted.
module cap(d=8) {
    color(silver) difference() {
        cylinder(h=d*0.75,d=d*1.65,$fn=20);
        translate([0,0,d*0.4]) cylinder(h=d*0.5,d=d*0.85,$fn=6);
    }
}

module front_cap(x,y,z,d=8) {
    translate([x,y,z]) rotate([90,0,0]) cap(d);
}

module label(t,size) {
    linear_extrude(0.4) text(t,size=size,font="Liberation Sans:style=Bold",halign="center",valign="center");
}
