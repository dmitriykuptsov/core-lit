// Four transverse frames. The centre two carry the gantry posts.
module bench() {
    top = deck_z-deck_t;
    low = 215;
    legs = [-end_leg,-post_x,post_x,end_leg];
    for (x=legs) {
        for (s=sides) translate([x,s*leg_y,0]) {
            color(ink) cylinder(h=14,d=74);
            color(silver) cylinder(h=36,d=20);
            color(blue) translate([0,0,27]) cylinder(h=9,d=34,$fn=6);
            box(0,0,(top+36)/2,50,50,top-36,navy);
            box(0,0,53,51,51,14,red);
            translate([-25*sign(x),-22,top-50]) rotate([90,0,0])
                color(blue) linear_extrude(3) polygon([[0,0],[-115*sign(x),0],[0,-115]]);
        }
        for (z=[low,top-25]) box(x,0,z,50,2*leg_y-50,50,navy);
    }
    for (i=[0:2]) {
        mid=(legs[i]+legs[i+1])/2;
        span=legs[i+1]-legs[i]-50;
        for (s=sides) box(mid,s*leg_y,top-25,span,50,50,navy);
        box(mid,leg_y,low,span,50,50,navy);
        rise=top-50-(low+25);
        run=span-24;
        translate([mid,leg_y,low+25+rise/2])
            rotate([0,(i==1 ? -1 : 1)*atan2(rise,run),0])
                color(blue) cube([sqrt(run*run+rise*rise),25,24],center=true);
    }

    // Two guided lift stops and their front pull rods pass through this deck.
    color(ivory) difference() {
        translate([0,0,top]) slab(deck_l,deck_w,deck_t,18);
        for (s=sides) translate([blade_x(s),0,top-1]) {
            cube_slot(20,244);
            translate([0,-370,0]) cylinder(h=deck_t+2,d=20);
        }
    }
    box(0,-deck_w/2,top+9,deck_l-36,1,5,red);
    for (s=sides) for (k=[0:2])
        translate([s*bay_pitch+110*(k-1),-355,deck_z]) color(red)
            linear_extrude(0.6) polygon([[-27,-38],[0,-38],[32,0],[0,38],[-27,38],[5,0]]);
    for (i=[-1:1]) translate([i*bay_pitch,-leg_y-25,top-25]) rotate([90,0,0]) {
        color(i==0 ? red : blue) slab(355,48,3,6);
        translate([0,0,3]) color(white)
            label(i<0 ? "01   /   LOAD" : i==0 ? "02   /   CORELIT" : "03   /   EXIT",21);
    }
}

module cube_slot(w,d) {
    translate([-w/2,-d/2,0]) cube([w,d,deck_t+2]);
}

// The illustrated tray and broken cores are for positioning only.
module tray() {
    wall=5;
    divider=3;
    pitch=(tray_w-2*wall+divider)/rows;
    rock_d=65;
    bed=crown_height-rock_d;
    stone=["#8C7969","#AD9B82","#67757B","#C6B9A7","#826D62","#948F87","#A6A092"];
    translate([0,0,bench_height]) {
        color(white) difference() {
            slab(tray_l,tray_w,tray_height,9);
            translate([0,0,bed]) slab(tray_l-2*wall,tray_w-2*wall,tray_height,5);
        }
        for (k=[1:rows-1])
            box(0,(k-rows/2)*pitch,(tray_height+bed)/2,tray_l-2*wall,divider,tray_height-bed,ivory);
        for (k=[0:rows-1]) {
            y=(k-(rows-1)/2)*pitch;
            // Each sample run has its own sequence of fractures.
            cuts=[-490,-364+k*15,-152-k*21,15+k*16,225-k*14,305+k*22,490];
            if (show_samples) for (n=[0:len(cuts)-2]) {
                start=cuts[n]+2;
                l=cuts[n+1]-start-2;
                translate([start,y,crown_height-rock_d/2]) rotate([0,90,0]) {
                    color(stone[(n+2*k)%len(stone)]) cylinder(d=rock_d,h=l);
                    if ((n+k)%3==0)
                        color(stone[(n+2*k+2)%len(stone)])
                            translate([0,0,l*0.64]) cylinder(d=rock_d+0.2,h=5);
                }
            }
        }
        translate([-395,-tray_w/2,tray_height/2]) rotate([90,0,0]) {
            color(navy) slab(161,38,1,3);
            translate([0,0,1]) color(white) label("TRAY   /   05",16);
        }
    }
}

module base_pattern() {
    difference() {
        panel(124,184,8);
        for (i=sides, j=sides) {
            translate([i*49,j*74]) circle(d=9);
            // Four end taps in an 80 series post. Match to the supplier's section.
            translate([i*20,j*20]) circle(d=9);
            // M6 x 1 tap drills for the reinforcing angles.
            translate([i*20,j*72]) circle(d=5);
        }
    }
}

module post_base() {
    difference() {
        linear_extrude(base_t) base_pattern();
        // 90 degree countersinks on the underside leave a flat seating face.
        for (i=sides,j=sides)
            translate([i*20,j*20,-eps]) cylinder(h=4.5+eps,d1=18+2*eps,d2=9);
    }
}

module post_foot(s) {
    translate([s*post_x,post_y,deck_z]) {
        color(navy) post_base();
        for (i=sides,j=sides)
            translate([i*49,j*74,base_t]) cap();
        // Fore and aft reinforcing angles with triangular webs.
        for (j=sides) translate([0,40*j,base_t]) scale([1,j,1]) {
            box(0,3,60,64,6,120,red);
            box(0,26,3,64,40,6,red);
            color(red) rotate([90,0,90]) linear_extrude(5,center=true)
                polygon([[6,6],[46,6],[6,120]]);
            for (i=sides) {
                translate([i*20,32,6]) cap(6);
                for (z=[25,95]) translate([i*20,6,z]) rotate([-90,0,0]) cap();
            }
        }
    }
}

module gantry() {
    for (s=sides) {
        post_foot(s);
        translate([s*post_x,post_y,deck_z+base_t]) {
            color(alloy) slab(80,80,post_l,3);
            for (i=sides,j=sides) {
                box(i*20,40*j,post_l/2,8,0.2,post_l,navy);
                box(i*40,j*20,post_l/2,0.2,8,post_l,navy);
            }
            color(navy) translate([0,0,post_l]) slab(80,80,4,3);
        }
        // Sliding beam clamped through to post T-nuts, with independent stop below.
        box(s*post_x,rear_beam_front-3,beam_z,80,6,80,red);
        for (i=sides,j=sides) front_cap(s*post_x+i*20,rear_beam_front-6,beam_z+j*20);
        box(s*post_x,rear_beam_front+28,beam_z-56,74,24,32,navy);
        for (i=sides) front_cap(s*post_x+20*i,rear_beam_front+16,beam_z-56);
    }
}
