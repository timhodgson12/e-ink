"""Parametric enclosure + stand for the Waveshare 7.5" raw e-ink panel + Pi Zero 2 W.

Three supportless printed parts:
  frame      - front bezel; panel drops into a pocket from behind
  back_plate - closes the frame; two cradles locate the PiSugar + Pi stack and the driver HAT;
               four bosses take the foot screws
  foot       - box over both bays; its underside is the desk contact. Printed rear wall down.
               Held by four M3x40 countersunk screws driven from the rear wall, so it comes
               off from behind with the plate and electronics left in place.

Build coords: X = width, Y = depth (0 = front face, + = back), Z = up the panel.
Run: .venv/bin/python cad/stand.py  ->  design/stl/*.stl, design/stand.step
"""
import math
from pathlib import Path

import cadquery as cq

# ── Panel (Waveshare drawing; thickness measured 1.12 on 2026-11-26) ──────
PANEL_W, PANEL_H, PANEL_T = 170.2, 111.2, 1.12
ACTIVE_W, ACTIVE_H = 163.2, 97.92
BORDER_BOTTOM = 8.9          # panel edge -> active area, FPC side (assumed)
FPC_W, FPC_X = 34.0, 8.0     # tail slot width / offset from centre (assumed)
# The tail is bonded to the glass and cannot be replaced: the first panel died after its tail was
# creased going into a 2.2 mm fold. It now turns in an open loop below the panel instead.
TAIL_R = 3.0                 # bend radius the relief leaves room for
TAIL_STRAIGHT = 1.5          # flat run below the glass edge before the bend starts

# ── Design ────────────────────────────────────────────────────────────────
TILT = 18.0                  # degrees the screen leans back
FIT = 0.3                    # clearance per side around the panel
LIP_T = 1.2                  # bezel thickness in front of the glass
GAP = 2.2                    # behind panel: foam pad (the tail no longer folds in here)
PLATE_T = 2.4
LEDGE = 1.2                  # plate rests on this step around the pocket
WALL, CHIN = 2.5, 7.5        # frame walls; bottom wall is thicker
WIN_MARGIN = 0.5             # window opening beyond the active area

FOOT_WALL = 2.4
FOOT_TOP = 50.0                                # flat top, just above the port edge
PI_W, PI_H, PI_Z0 = 65.5, 30.0, 16.0           # board footprint (65.48 measured); port edge faces up

# Electronics behind the plate, side by side (measured 2026-11-26 unless marked est.):
#   Pi bay  (-x): PiSugar S battery taped to the plate -> PiSugar PCB -> Pi (with heatsink)
#                 -> 9 Dupont jumpers standing on the header. 36.1 mm battery face to jumper tops.
#   HAT bay (+x): driver HAT flat against the plate, wired to the Pi by the 9-wire cable.
#                 The FFC adapter (30.4 mm long) and folded FFC live in the space behind it.
# The PiSugar's screws use the Pi's four mounting holes, so both boards sit in cradles
# on the plate and are held by double-sided foam tape, not standoffs.
STACK_GAP = 1.0              # plate -> battery (foam tape)
STACK_H = 36.1               # battery face -> top of the jumper housings
WIRE_BEND = 6.0              # room behind the housings for the wires to turn
PISUGAR_T = 7.5              # battery + PiSugar PCB (est.)
PI_RISE = 16.5               # battery face -> underside of the Pi PCB (est. from the photo)
PCB_T = 1.6
PORT_ZONE = 25.0             # battery face -> past the Pi's USB shells; top notch spans this
HAT_W, HAT_H, HAT_T = 65.7, 30.5, 13.0   # 65.69 measured; thickness incl. 2x20 socket est.
CRADLE_H = 8.0
SIDE_GAP, MID_GAP = 8.6, 4.0 # board -> foot side wall (room for the M3 bosses); Pi -> HAT

# Fasteners: plate hooks into the frame's top wall on two tabs and is held by two
# M2 screws through ears into the chin (the chin is only 3.3 mm deep there: too shallow for M3).
# Foot: four M3x40 countersunk screws from the rear wall, heads flush, down guide columns in
# the foot into bosses on the plate, each with an M3 heat-set insert (4.0 mm hole) in its tip.
# M3_INSERT = False gives a 2.6 mm pilot instead, for the screws to cut their own thread.
EAR_X, EAR_W, EAR_SCREW_Z = 60.0, 10.0, 5.0
TAB_X, TAB_W, TAB_T, TAB_L = 50.0, 12.0, 1.0, 1.1
PILOT_R, CLEAR_R, HEAD_R, HEAD_H = 0.8, 1.2, 2.2, 1.2   # M2 self-tapping pan head (ears)
M3_ZS = (20.8, 43.5)         # low pair just clears the rear wall's bottom edge; high pair under the top wall
M3_LEN = 40.0                # head flush with the rear wall
BOSS_W, BOSS_HZ, BOSS_H = 7.4, 7.0, 14.5   # plate boss: across X, up Z, standing height
M3_PILOT_R, M3_CLEAR_R, M3_CSK_R, M3_CSK_H = 1.3, 1.7, 3.3, 1.6
M3_INSERT, INSERT_R, INSERT_L = True, 2.0, 6.5   # heat-set inserts (Tim has them, 2026-11-27)

tan_t = math.tan(math.radians(TILT))
pocket_w, pocket_h = PANEL_W + 2 * FIT, PANEL_H + 2 * FIT
cav_w, cav_h = pocket_w + 2 * LEDGE, pocket_h + 2 * LEDGE
OUT_W, OUT_H = cav_w + 2 * WALL, cav_h + WALL + CHIN
D_POCKET = LIP_T + PANEL_T + 0.4
D_PLATE0 = D_POCKET + GAP
DEPTH = D_PLATE0 + PLATE_T
cav_z0 = CHIN
pocket_z0 = cav_z0 + LEDGE
panel_z0 = pocket_z0 + FIT
active_z0 = panel_z0 + BORDER_BOTTOM
Y_PS = DEPTH + STACK_GAP
Y_PI = Y_PS + PI_RISE
STACK_TOP = Y_PS + STACK_H
FOOT_D = round(STACK_TOP + WIRE_BEND + FOOT_WALL, 1)   # depth of rear wall / rear desk contact
FOOT_W = round(2 * FOOT_WALL + 2 * SIDE_GAP + PI_W + MID_GAP + HAT_W + 0.6)
M3_X = FOOT_W / 2 - FOOT_WALL - 0.5 - BOSS_W / 2   # boss clears the foot side wall by 0.5
PI_X = -FOOT_W / 2 + FOOT_WALL + SIDE_GAP + PI_W / 2
HAT_X = PI_X + PI_W / 2 + MID_GAP + HAT_W / 2
BOSS_TIP = DEPTH + BOSS_H
M3_TIP = FOOT_D - M3_LEN                               # depth the screw point reaches
M3_POS = [(sx * M3_X, z) for sx in (-1, 1) for z in M3_ZS]
# Tail loop: leaves the glass edge going down, turns 180° at TAIL_R and comes up behind the plate.
TAIL_YC = LIP_T + PANEL_T / 2 + TAIL_R                 # loop centre, depth
TAIL_ZC = panel_z0 - TAIL_STRAIGHT                     # loop centre, height
RELIEF_Z0 = TAIL_ZC - TAIL_R - 0.5                     # floor of the frame's relief
SHELF_Z0 = PI_Z0 - 2.4                                 # underside of the board cradles


def box(xc, w, y0, y1, z0, z1):
    return cq.Workplane("XY").box(w, y1 - y0, z1 - z0, centered=(True, False, False)).translate((xc, y0, z0))


def cyl(x, z, y0, y1, r):
    """Cylinder along the depth axis."""
    return cq.Workplane("XZ").circle(r).extrude(-(y1 - y0)).translate((x, y0, z))


def prism(pts, width):
    """Extrude a (depth, up) profile across X, centred."""
    return cq.Workplane("YZ").polyline(pts).close().extrude(width).translate((-width / 2, 0, 0))


def make_frame():
    f = box(0, OUT_W, 0, DEPTH, 0, OUT_H).edges("|Y").fillet(4.0)
    f = f.cut(box(0, ACTIVE_W + 2 * WIN_MARGIN, -1, LIP_T + 0.01,
                  active_z0 - WIN_MARGIN, active_z0 + ACTIVE_H + WIN_MARGIN))
    f = f.cut(box(0, pocket_w, LIP_T, D_POCKET + 0.01, pocket_z0, pocket_z0 + pocket_h))
    f = f.cut(box(0, cav_w, D_POCKET, DEPTH + 1, cav_z0, cav_z0 + cav_h))
    # relief below the panel edge, open to the back, deep enough for the tail's TAIL_R loop
    f = f.cut(box(FPC_X, FPC_W, LIP_T, DEPTH + 1, RELIEF_Z0, pocket_z0 + 0.01))
    cav_top = cav_z0 + cav_h
    for sx in (-1, 1):
        f = f.cut(box(sx * EAR_X, EAR_W + 0.6, D_PLATE0, DEPTH + 1, 2.2, cav_z0 + 0.01))    # ear recess
        f = f.cut(cyl(sx * EAR_X, EAR_SCREW_Z, 1.6, D_PLATE0 + 0.01, PILOT_R))
        f = f.cut(box(sx * TAB_X, TAB_W + 0.6, D_PLATE0 - 0.2, D_PLATE0 + TAB_T + 0.3,
                      cav_top - 0.01, cav_top + 1.5))                                      # tab pocket
    # bottom edge sits flat on the desk at TILT
    f = f.cut(prism([(0, 0), (DEPTH + 2, (DEPTH + 2) * tan_t), (DEPTH + 2, -1), (0, -1)], OUT_W + 2))
    return f


def make_plate():
    p = box(0, cav_w - 0.4, D_PLATE0, DEPTH, cav_z0 + 0.2, cav_z0 + cav_h - 0.2)
    # tail notch, open at the bottom edge: the plate drops over the tail, nothing is threaded through
    p = p.cut(box(FPC_X, FPC_W, D_PLATE0 - 1, DEPTH + 1, cav_z0, SHELF_Z0 - 0.2))
    top = cav_z0 + cav_h - 0.2
    for sx in (-1, 1):
        ear = box(sx * EAR_X, EAR_W, D_PLATE0, DEPTH, 2.8, cav_z0 + 0.3)
        p = p.union(ear).cut(cyl(sx * EAR_X, EAR_SCREW_Z, D_PLATE0 - 1, DEPTH + 1, CLEAR_R))
        p = p.union(box(sx * TAB_X, TAB_W, D_PLATE0, D_PLATE0 + TAB_T, top - 0.5, top + TAB_L))
    # cradles: a shelf under each board takes its weight, stubs stop it sliding sideways
    for xc, w in ((PI_X, PI_W), (HAT_X, HAT_W)):
        p = p.union(box(xc, 60, DEPTH, DEPTH + CRADLE_H, PI_Z0 - 2.4, PI_Z0 - 0.3))
        for sx in (-1, 1):
            p = p.union(box(xc + sx * (w / 2 + 1.4), 2.0, DEPTH, DEPTH + CRADLE_H, PI_Z0 + 8, PI_Z0 + 20))
    # foot screw bosses, outboard of both boards; blind holes, the panel side of the plate stays closed
    for x, z in M3_POS:
        p = p.union(box(x, BOSS_W, DEPTH, BOSS_TIP, z - BOSS_HZ / 2, z + BOSS_HZ / 2))
        if M3_INSERT:
            p = p.cut(cyl(x, z, BOSS_TIP - INSERT_L, BOSS_TIP + 1, INSERT_R))
            p = p.cut(cyl(x, z, M3_TIP - 2.0, BOSS_TIP, M3_CLEAR_R))
        else:
            p = p.cut(cyl(x, z, M3_TIP - 2.0, BOSS_TIP + 1, M3_PILOT_R))
    return p


FOOT_PROFILE = [(DEPTH, 6.5), (6.5 / tan_t, 6.5), (FOOT_D, FOOT_D * tan_t), (FOOT_D, FOOT_TOP), (DEPTH, FOOT_TOP)]


def make_foot():
    outer = prism(FOOT_PROFILE, FOOT_W)
    inner_w = FOOT_W - 2 * FOOT_WALL
    inner = (cq.Workplane("YZ").polyline(FOOT_PROFILE).close().offset2D(-FOOT_WALL)
             .extrude(inner_w).translate((-inner_w / 2, 0, 0)))
    foot = outer.cut(inner).cut(inner.translate((0, -FOOT_WALL - 0.5, 0)))  # open to the plate
    # Guide columns for the M3 screws: they rise from the rear wall (no overhang when printed),
    # run along the side walls and stop just short of the plate's bosses. The low column on the
    # microSD side starts behind the card window so the card's path stays open.
    col_x0, col_x1 = M3_X - BOSS_W / 2, FOOT_W / 2 - FOOT_WALL + 0.1
    for x, z in M3_POS:
        sx = 1 if x > 0 else -1
        y0 = Y_PI + 7.0 if (sx < 0 and z == M3_ZS[0]) else BOSS_TIP + 0.3
        col = box(sx * (col_x0 + col_x1) / 2, col_x1 - col_x0, y0, FOOT_D - 1,
                  z - BOSS_HZ / 2, z + BOSS_HZ / 2).intersect(outer)
        foot = foot.union(col).cut(cyl(x, z, DEPTH - 1, FOOT_D + 1, M3_CLEAR_R))
        csk = cq.Solid.makeCone(M3_CSK_R, M3_CLEAR_R, M3_CSK_H, cq.Vector(x, FOOT_D, z), cq.Vector(0, -1, 0))
        foot = foot.cut(cq.Workplane("XY").add(csk))
    # Port edge of the PiSugar and the Pi faces up: one notch in the top wall, open to the
    # plate side, spans the whole board width so any USB / switch position on that edge is reachable.
    foot = foot.cut(box(PI_X, PI_W + 1.0, DEPTH - 1, Y_PS + PORT_ZONE, PI_Z0 + PI_H - 0.01, FOOT_TOP + 1))
    # microSD window in the side wall (card is on the Pi's short edge; Pi height is an estimate, so it is tall)
    foot = foot.cut(box(-FOOT_W / 2, 10, Y_PI - 4.0, Y_PI + 7.0, PI_Z0 + 6, PI_Z0 + 24))
    # the foot covers the plate's ear screws: floor notches leave room for their heads and a driver
    for sx in (-1, 1):
        foot = foot.cut(box(sx * EAR_X, EAR_W + 2.0, DEPTH - 1, 26.0, 0, 6.5 + FOOT_WALL + 0.1))
    # and the floor is open where the tail's loop comes up behind the plate
    foot = foot.cut(box(FPC_X, FPC_W + 1.0, DEPTH - 1, TAIL_YC + TAIL_R + 3.0, 0, 6.5 + FOOT_WALL + 0.1))
    return foot


def coupon(shape):
    """Small test pieces: chin corner (pocket depth, FPC relief, ear screw) and a tab corner."""
    chin = box((OUT_W / 2 + 1 - 12) / 2, OUT_W / 2 + 1 + 12, -5, 50, -1, 28)
    tab = box((OUT_W / 2 + 1 + 38) / 2, OUT_W / 2 + 1 - 38, -5, 50, OUT_H - 22, OUT_H + 1)
    return shape.intersect(chin.union(tab))


def make_dummies():
    """Non-printed reference bodies for fit checks and renders."""
    panel = box(0, PANEL_W, LIP_T, LIP_T + PANEL_T, panel_z0, panel_z0 + PANEL_H)
    pisugar = box(PI_X, PI_W, Y_PS, Y_PS + PISUGAR_T, PI_Z0, PI_Z0 + PI_H)
    pi = box(PI_X, PI_W, Y_PI, Y_PI + PCB_T, PI_Z0, PI_Z0 + PI_H)
    sink = box(PI_X, 40, Y_PI + PCB_T, Y_PI + PCB_T + 6, PI_Z0 + 8, PI_Z0 + PI_H - 2)
    jumpers = box(PI_X, 51, Y_PI + PCB_T, STACK_TOP, PI_Z0 + 1, PI_Z0 + 6)
    hat = box(HAT_X, HAT_W, DEPTH + 0.5, DEPTH + 0.5 + HAT_T, PI_Z0, PI_Z0 + HAT_H)
    return panel, pisugar.union(pi).union(sink).union(jumpers).union(hat)


def make_tail_loop():
    """Envelope of the tail's 180° turn (TAIL_R + 0.3 all round) for the fit check."""
    w = FPC_W - 2.0
    return (cq.Workplane("YZ").center(TAIL_YC, TAIL_ZC).circle(TAIL_R + 0.3).extrude(w)
            .translate((FPC_X - w / 2, 0, 0)))


def make_screws(shank_r=1.5):
    """M3x40 countersunk reference bodies, heads 0.1 under the rear wall face."""
    s = None
    for x, z in M3_POS:
        head = cq.Solid.makeCone(3.0, 1.5, 1.5, cq.Vector(x, FOOT_D - 0.1, z), cq.Vector(0, -1, 0))
        one = cyl(x, z, M3_TIP, FOOT_D - 0.1, shank_r).union(cq.Workplane("XY").add(head))
        s = one if s is None else s.union(one)
    return s


if __name__ == "__main__":
    out = Path(__file__).resolve().parent.parent / "design"
    (out / "stl").mkdir(parents=True, exist_ok=True)
    frame, plate, foot = make_frame(), make_plate(), make_foot()
    panel, elec = make_dummies()
    screws = make_screws()
    tail = make_tail_loop()
    # in the plate the screw cuts its own thread, so that pair is checked with the thread root
    # (2.4 mm) in the pilot, or the full screw in the insert's clearance hole
    screws_in_plate = make_screws(1.5 if M3_INSERT else 1.2)
    if M3_INSERT:   # the brass insert itself is the thread; leave its bore out of the check
        for x, z in M3_POS:
            screws_in_plate = screws_in_plate.cut(cyl(x, z, BOSS_TIP - INSERT_L, BOSS_TIP, INSERT_R))

    # Interference checks: printed parts vs each other and vs the hardware
    pairs = {"frame∩plate": (frame, plate), "plate∩foot": (plate, foot), "frame∩foot": (frame, foot),
             "frame∩panel": (frame, panel), "foot∩electronics": (foot, elec), "plate∩electronics": (plate, elec),
             "screws∩electronics": (screws, elec), "screws∩foot": (screws, foot),
             "screws∩frame": (screws, frame), "screws∩panel": (screws, panel),
             "screws∩plate (core)": (screws_in_plate, plate),
             "tail∩frame": (tail, frame), "tail∩plate": (tail, plate), "tail∩foot": (tail, foot),
             "tail∩electronics": (tail, elec)}
    for name, (a, b) in pairs.items():
        v = a.intersect(b).val().Volume()
        print(f"{name:20s} {v:8.2f} mm³ {'OK' if v < 0.5 else 'CLASH'}")

    stand = lambda s: s.rotate((0, 0, 0), (1, 0, 0), -TILT)          # as it sits on the desk
    for name, shape in [("frame", frame), ("back_plate", plate), ("foot", foot),
                        ("ref_panel", panel), ("ref_electronics", elec), ("ref_screws", screws)]:
        cq.exporters.export(stand(shape), str(out / "stl" / f"assembled_{name}.stl"), tolerance=0.02)
    # print orientation: frame and plate front face down; foot rear wall down (open side up)
    bed = lambda s, y0: s.translate((0, -y0, 0)).rotate((0, 0, 0), (1, 0, 0), 90)
    cq.exporters.export(foot.rotate((0, 0, 0), (1, 0, 0), -90).translate((0, 0, FOOT_D)),
                        str(out / "stl" / "print_foot.stl"), tolerance=0.02)
    for name, shape, y0 in [("frame", frame, 0), ("back_plate", plate, D_PLATE0),
                            ("coupon_frame", coupon(frame), 0), ("coupon_plate", coupon(plate), D_PLATE0)]:
        cq.exporters.export(bed(shape, y0), str(out / "stl" / f"print_{name}.stl"), tolerance=0.02)
    assy = cq.Assembly()
    for name, shape in [("frame", frame), ("back_plate", plate), ("foot", foot), ("panel", panel), ("electronics", elec),
                        ("screws", screws)]:
        assy.add(stand(shape), name=name)
    assy.save(str(out / "stand.step"))

    bb = stand(frame.union(plate).union(foot)).val().BoundingBox()
    print(f"frame outer {OUT_W:.1f} x {OUT_H:.1f} x {DEPTH:.1f} mm; "
          f"on desk: {bb.xlen:.0f} W x {bb.ylen:.0f} D x {bb.zlen:.0f} H mm, min z {bb.zmin:.2f}")
    print(f"bezel: sides {(OUT_W - ACTIVE_W) / 2 - WIN_MARGIN:.1f}, top "
          f"{OUT_H - active_z0 - ACTIVE_H - WIN_MARGIN:.1f}, chin {active_z0 - WIN_MARGIN:.1f} mm")
    print(f"foot {FOOT_W:.0f} W x {FOOT_D:.1f} deep; jumper tops at depth {STACK_TOP:.1f}, inner rear wall at "
          f"{FOOT_D - FOOT_WALL:.1f} -> {FOOT_D - FOOT_WALL - STACK_TOP:.1f} mm for the wires to turn")
    print(f"foot screws: 4x M3x{M3_LEN:.0f} countersunk at x ±{M3_X:.1f}, up {M3_ZS}; point at depth {M3_TIP:.1f}, "
          f"boss tip {BOSS_TIP:.1f} -> {BOSS_TIP - M3_TIP:.1f} mm in the boss, {M3_TIP - DEPTH:.1f} mm short of the plate; "
          f"boss wall {BOSS_HZ / 2 - (INSERT_R if M3_INSERT else M3_PILOT_R):.1f} mm min; "
          f"board edge -> boss {M3_X - BOSS_W / 2 - max(-PI_X + PI_W / 2, HAT_X + HAT_W / 2):.1f} mm")
    floor = min(RELIEF_Z0 - y * tan_t for y in (LIP_T, DEPTH))
    print(f"tail loop: R {TAIL_R:.1f} after {TAIL_STRAIGHT:.1f} mm straight; relief floor at {RELIEF_Z0:.1f}, "
          f"{floor:.1f} mm of frame under it; comes up at depth {TAIL_YC + TAIL_R:.1f} "
          f"({TAIL_YC + TAIL_R - DEPTH:.1f} behind the plate); plate notch {cav_z0:.1f}..{SHELF_Z0 - 0.2:.1f} up")
    print(f"active window corners (x, depth, up): ±{ACTIVE_W / 2}, {LIP_T}, {active_z0:.2f}..{active_z0 + ACTIVE_H:.2f}")
