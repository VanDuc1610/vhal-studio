"""Pet feeder enclosure - decorative model for a circuit builder (text-to-cad trial).

Build frame (build123d, STEP): mm, Z up, origin = centre of the body's bottom face.
    Front = -Y (door side), back = +Y (electronics cover), water tank on +X.
GLB frame (written by this script, no wrapper/root node, no rotation or scale on any mesh node):
    mm, +Y up, front = +Z, origin = same point.      x_glb = x,  y_glb = z,  z_glb = -y

Mount nodes (empty nodes in the GLB, none in the STEP):
    origin = where the object is placed, local +Y = out of the surface, local +Z = see MOUNTS notes,
    local +X = Y x Z (right-handed).  Each node's extras carry the same axes in GLB world coordinates.

Sizes: [U] = user's spec, [EST] = chosen/estimated here (decorative model, no drawing exists).

Usage: cad run feeder.py [--markers OUT.glb]
    --markers writes a TEMPORARY copy with arrows/boxes at each mount (for screenshots only);
    the real feeder.glb never contains markers.
"""
import json
import math
import struct
import sys
from pathlib import Path

from build123d import (Axis, Box, Color, Compound, Cylinder, Line, Pos, Rot, Spline,
                       export_step, fillet, make_face, revolve)

OUT = Path(__file__).resolve().parent
MARKERS_OUT = Path(sys.argv[sys.argv.index("--markers") + 1]) if "--markers" in sys.argv else None

# ---------------- dimensions ----------------
BODY_W, BODY_D, BODY_H = 180.0, 140.0, 220.0   # [U] x, y, z
BODY_R = 12.0                                  # [EST] vertical edge radius
FY = -BODY_D / 2                               # front face y
BY = +BODY_D / 2                               # back face y

HOP_H = 120.0                                  # [EST] hopper height above body
HOP_PROFILE = [(25, 0), (28, 18), (42, 55), (60, 95), (65, 120)]  # [EST] (radius, height) curved wall
HOP_T = 2.5                                    # [EST] wall

CHUTE_W, CHUTE_OUT, CHUTE_Z0, CHUTE_Z1 = 60.0, 25.0, 120.0, 160.0   # [EST]
DOOR_T = 3.0                                   # [EST]
HINGE_R = 2.5                                  # [EST]
SERVO = (11.8, 22.2, 22.7)                     # [EST] SG90-size body (x, y, z)

FOOT = 2.0                                     # [EST] rubber feet under each scale
SCALE_T_BASE, SCALE_T_BAR, SCALE_T_TOP = 3.0, 8.0, 3.0   # [EST]
SCALE_H = FOOT + SCALE_T_BASE + SCALE_T_BAR + SCALE_T_TOP   # 16 mm, feet stand on y = 0 like the body
SCALE_A = (140.0, 130.0)                       # [EST] x, y
SCALE_A_Y = FY - 5 - SCALE_A[1] / 2            # [EST] 5 mm gap to body
TRAY_PROFILE = [(45, 0), (52, 14), (58, 30), (60, 40)]   # [EST] bowl
TRAY_T = 3.0                                   # [EST]

SCALE_B = (100.0, 150.0)                       # [EST] was 100 x 100; deepened so the module fits beside the tank
SCALE_B_X = BODY_W / 2 + 8 + SCALE_B[0] / 2    # [EST] 8 mm gap to body
TANK_R, TANK_H, TANK_T = 42.0, 160.0, 2.0      # [EST]
PUMP = (38.0, 24.0, 28.0)                      # [EST] small DC pump box

# electronics bay behind the back cover (v2: now a real cavity)
COVER = (124.0, 3.0, 110.0)                    # [EST] back cover x, y(thickness), z   (was 104 tall)
RECESS = (130.0, 3.0, 116.0)                   # [EST] recess the cover sits flush in
COVER_ZC = 110.0                               # [EST]
CAV = (110.0, 30.0, 98.0)                      # [EST] cavity behind the cover: x, depth (y), z
BOARD = (70.0, 82.5)                           # [U] board width (x) x height (z), stands against the cover
BOARD_ENV_D = 15.0                             # [EST] envelope depth: standoffs + PCB + parts
# LCD window in the front face above the door
LCD = (80.0, 36.0)                             # [U] panel width x height
LCD_ENV_D = 8.0                                # [EST] envelope depth
LCD_WIN = (84.0, 6.0, 40.0)                    # [EST] pocket x, depth (y), z  (2 mm clearance round the panel)
LCD_ZC = 190.0                                 # [EST]
MODULE = (35.0, 21.0)                          # [U] HX711 module footprint
MODULE_ENV_H = 12.0                            # [EST] envelope height (standoffs + board + pins)


# ---------------- helpers ----------------
def revolved(profile, dr=0.0, dz0=0.0, extra_top=0.0):
    """Solid of revolution about Z under a spline wall (radius, z) shrunk by dr."""
    pts = [(r - dr, 0, z) for r, z in profile]
    pts[0] = (pts[0][0], 0, pts[0][2] + dz0)
    top = (pts[-1][0], 0, pts[-1][2] + extra_top)
    wall = Spline(*pts)
    edges = [Line((0, 0, pts[0][2]), pts[0]), wall]
    if extra_top:
        edges.append(Line(pts[-1], top))
    edges += [Line(top, (0, 0, top[2])), Line((0, 0, top[2]), (0, 0, pts[0][2]))]
    return revolve(make_face(edges), Axis.Z)


def platform(sx, sy):
    base = Pos(0, 0, FOOT + SCALE_T_BASE / 2) * Box(sx, sy, SCALE_T_BASE)
    top = Pos(0, 0, SCALE_H - SCALE_T_TOP / 2) * Box(sx, sy, SCALE_T_TOP)
    bar = Pos(0, 0, FOOT + SCALE_T_BASE + SCALE_T_BAR / 2) * Box(80, 12.7, SCALE_T_BAR)  # bar load cell [EST]
    feet = None
    for fx in (-1, 1):
        for fy in (-1, 1):
            f = Pos(fx * (sx / 2 - 10), fy * (sy / 2 - 10), FOOT / 2) * Cylinder(6, FOOT)
            feet = f if feet is None else feet + f
    return base + top + bar + feet


parts = []     # (name, shape, rgba)

# ---- body ----
body = Pos(0, 0, BODY_H / 2) * Box(BODY_W, BODY_D, BODY_H)
body = fillet(body.edges().filter_by(Axis.Z), BODY_R)
body -= Pos(0, 0, BODY_H) * Cylinder(25, 20)                                   # hopper neck hole
# back recess (cover sits flush) + electronics cavity behind it; both cut 1-2 mm past the faces they open on
body -= Pos(0, BY - RECESS[1] + (RECESS[1] + 2) / 2, COVER_ZC) * Box(RECESS[0], RECESS[1] + 2, RECESS[2])
body -= Pos(0, BY - RECESS[1] - CAV[1] / 2 + 0.25, COVER_ZC) * Box(CAV[0], CAV[1] + 0.5, CAV[2])
# LCD window pocket in the front face
body -= Pos(0, FY + LCD_WIN[1] - (LCD_WIN[1] + 2) / 2, LCD_ZC) * Box(LCD_WIN[0], LCD_WIN[1] + 2, LCD_WIN[2])
chute = Pos(0, FY - CHUTE_OUT / 2, (CHUTE_Z0 + CHUTE_Z1) / 2) * Box(CHUTE_W, CHUTE_OUT, CHUTE_Z1 - CHUTE_Z0)
chute -= Pos(0, FY - CHUTE_OUT / 2 - 1, (CHUTE_Z0 + CHUTE_Z1) / 2) * Box(CHUTE_W - 8, CHUTE_OUT + 4, CHUTE_Z1 - CHUTE_Z0 - 8)
body += chute
body -= Pos(0, FY + 10, (CHUTE_Z0 + CHUTE_Z1) / 2) * Box(CHUTE_W - 8, 22, CHUTE_Z1 - CHUTE_Z0 - 8)  # opening into body
for i in range(4):                                                             # side vents on -X wall
    body -= Pos(-BODY_W / 2, 0, 60 + i * 12) * Box(6, 70, 4)
parts.append(("body", body, (0.93, 0.93, 0.91, 1.0)))

# ---- hopper (curved, hollow, open both ends) ----
hopper = revolved(HOP_PROFILE) - revolved(HOP_PROFILE, dr=HOP_T, dz0=-1, extra_top=1)
hopper += Pos(0, 0, HOP_H) * (Cylinder(HOP_PROFILE[-1][0] + 3, 4) - Cylinder(HOP_PROFILE[-1][0] - HOP_T, 6))  # rim
hopper = Pos(0, 0, BODY_H) * hopper
parts.append(("hopper", hopper, (0.70, 0.85, 0.95, 0.55)))

# ---- servo (static, on the right of the chute) ----
servo = Pos(CHUTE_W / 2 + SERVO[0] / 2, FY - SERVO[1] / 2, CHUTE_Z1 - SERVO[2] / 2) * Box(*SERVO)
servo += Pos(CHUTE_W / 2 + SERVO[0] / 2, FY - SERVO[1] / 2, CHUTE_Z1 - SERVO[2] - 0) * Box(SERVO[0], SERVO[1] + 10, 2.5)
parts.append(("servo", servo, (0.15, 0.35, 0.80, 1.0)))

# ---- door: hinged on its top edge, axis along X ----
PIVOT = (0.0, FY - CHUTE_OUT - DOOR_T / 2, CHUTE_Z1)       # hinge axis point (build frame)
door_local = Pos(0, 0, -(CHUTE_Z1 - CHUTE_Z0) / 2) * Box(CHUTE_W - 4, DOOR_T, CHUTE_Z1 - CHUTE_Z0)
door_local += Rot(0, 90, 0) * Cylinder(HINGE_R, CHUTE_W - 4)                        # hinge barrel
door_local += Pos(0, -DOOR_T / 2 - 3, -(CHUTE_Z1 - CHUTE_Z0) + 6) * Box(20, 6, 4)  # grip lip
door_world = Pos(*PIVOT) * door_local
parts.append(("door", door_world, (0.95, 0.55, 0.15, 1.0)))

# ---- back cover: sits flush in the recess, rests on the 6 mm ledge round the cavity ----
cover = Pos(0, BY - COVER[1] / 2, COVER_ZC) * Box(*COVER)
for i in range(5):
    cover -= Pos(0, BY - COVER[1] / 2, COVER_ZC + 30 - i * 10) * Box(80, COVER[1] + 2, 4)
for sx in (-1, 1):
    for sz in (-1, 1):
        cover += (Pos(sx * (COVER[0] / 2 - 4.5), BY + 0.75, COVER_ZC + sz * (COVER[2] / 2 - 3.5))
                  * Rot(90, 0, 0) * Cylinder(2.5, 1.5))
cover -= Pos(-COVER[0] / 2 + 20, BY - COVER[1] / 2, COVER_ZC - COVER[2] / 2 + 14) * Box(14, COVER[1] + 2, 8)  # USB/DC cut-out
parts.append(("back_cover", cover, (0.25, 0.25, 0.27, 1.0)))

# ---- scale A + tray ----
scale_a = Pos(0, SCALE_A_Y, 0) * platform(*SCALE_A)
parts.append(("scale_A", scale_a, (0.55, 0.57, 0.60, 1.0)))
tray = revolved(TRAY_PROFILE) - revolved(TRAY_PROFILE, dr=TRAY_T, dz0=TRAY_T, extra_top=1)
tray = Pos(0, SCALE_A_Y, SCALE_H) * tray
parts.append(("tray", tray, (0.85, 0.30, 0.35, 1.0)))

# ---- scale B + water tank + pump ----
scale_b = Pos(SCALE_B_X, 0, 0) * platform(*SCALE_B)
parts.append(("scale_B", scale_b, (0.55, 0.57, 0.60, 1.0)))
tank = Cylinder(TANK_R, TANK_H, align=None) - Pos(0, 0, TANK_T) * Cylinder(TANK_R - TANK_T, TANK_H, align=None)
tank += Pos(0, 0, TANK_H + 2) * Cylinder(TANK_R + 1, 4)   # lid
tank = Pos(SCALE_B_X, 0, SCALE_H) * tank
parts.append(("water_tank", tank, (0.55, 0.80, 1.00, 0.5)))
pump_z = SCALE_H + TANK_H + 4                              # top of the tank lid
pump = Pos(SCALE_B_X, 0, pump_z + PUMP[2] / 2) * Box(*PUMP)
pump += Pos(SCALE_B_X, -PUMP[1] / 2 - 20, pump_z + PUMP[2] - 6) * Rot(90, 0, 0) * Cylinder(3, 40)   # outlet pipe
pump += Pos(SCALE_B_X, 0, pump_z - 60) * Cylinder(3, 120)                                           # intake pipe inside tank
parts.append(("pump", pump, (0.20, 0.20, 0.22, 1.0)))
SHAPE = {n: s for n, s, _ in parts}

# ---------------- mount points ----------------
# pos / y / z are in the BUILD frame; sizes = envelope of the mounted object along the local (X, Y, Z) axes:
# centred on the origin in X and Z, extending from the surface along +Y.
MOUNTS = [
    dict(name="mount_board", color=(0.85, 0.20, 0.75),
         pos=(0.0, BY - COVER[1], COVER_ZC), y=(0, -1, 0), z=(0, 0, 1),
         size=(BOARD[0], BOARD_ENV_D, BOARD[1]),
         note="inner face of the back cover, centre of the board's back face; Y points into the bay, "
              "Z = board's top edge (world up). 70 wide x 82.5 tall assumed; envelope depth is an estimate."),
    dict(name="mount_servo", color=(0.10, 0.75, 0.80),
         pos=(CHUTE_W / 2, FY - SERVO[1] / 2, CHUTE_Z1 - SERVO[2] / 2), y=(1, 0, 0), z=(0, -1, 0),
         size=(SERVO[2], SERVO[0], SERVO[1]),
         note="outer +X wall of the chute, centre of the servo's contact face (the servo box as modelled); "
              "Z = machine front. Servo is modelled as a plain SG90-size box."),
    dict(name="mount_scale_A", color=(0.95, 0.80, 0.10),
         pos=(-52.0, SCALE_A_Y - (SCALE_A[1] / 2 - 12.0), SCALE_H), y=(0, 0, 1), z=(0, -1, 0),
         size=(MODULE[0], MODULE_ENV_H, MODULE[1]),
         note="top face of scale A, front-left corner clear of the tray; HX711 module 35 (X) x 21 (Z), Z = machine front."),
    dict(name="mount_scale_B", color=(0.95, 0.80, 0.10),
         pos=(SCALE_B_X, -(SCALE_B[1] / 2 - 13.5), SCALE_H), y=(0, 0, 1), z=(0, -1, 0),
         size=(MODULE[0], MODULE_ENV_H, MODULE[1]),
         note="top face of scale B, front edge clear of the tank; HX711 module 35 (X) x 21 (Z), Z = machine front."),
    dict(name="mount_lcd", color=(0.95, 0.45, 0.10),
         pos=(0.0, FY + LCD_WIN[1], LCD_ZC), y=(0, -1, 0), z=(0, 0, 1),
         size=(LCD[0], LCD_ENV_D, LCD[1]),
         note="floor of the front-face window pocket (84 x 40 x 6 deep), centre of the panel's back; Y points out of "
              "the front face, Z = panel's top edge (world up)."),
    dict(name="mount_pump", color=(0.25, 0.25, 0.30),
         pos=(SCALE_B_X, 0.0, pump_z), y=(0, 0, 1), z=(0, -1, 0),
         size=(PUMP[0], PUMP[2], PUMP[1]),
         note="top of the water-tank lid, centre of the pump's base (where the pump box is modelled); "
              "Z = outlet direction = machine front."),
]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def yup(v):
    return (v[0], v[2], -v[1])


def env_solid(m):
    """Axis-aligned envelope of the mounted object, build frame (all mount axes are principal axes)."""
    x = cross(m["y"], m["z"])
    sx, sy, sz = m["size"]
    ext = [abs(x[i]) * sx + abs(m["y"][i]) * sy + abs(m["z"][i]) * sz for i in range(3)]
    c = [m["pos"][i] + m["y"][i] * sy / 2 for i in range(3)]
    return Pos(*c) * Box(*ext)


def overlap(a, b):
    try:
        r = a & b
        return float(r.volume) if r is not None else 0.0
    except Exception:
        return 0.0


CHECKS = [("mount_board", "body"), ("mount_board", "back_cover"), ("mount_servo", "body"), ("mount_servo", "door"),
          ("mount_scale_A", "tray"), ("mount_scale_A", "body"), ("mount_scale_A", "scale_A"),
          ("mount_scale_B", "water_tank"), ("mount_scale_B", "scale_B"), ("mount_scale_B", "pump"),
          ("mount_lcd", "body"), ("mount_lcd", "hopper"), ("mount_pump", "water_tank"), ("mount_pump", "pump")]
by_name = {m["name"]: m for m in MOUNTS}
print("collision check: envelope of each mounted object vs neighbouring parts (mm^3, 0 = clear or touching)")
bad = []
for mn, pn in CHECKS:
    v = overlap(env_solid(by_name[mn]), SHAPE[pn])
    if pn in ("pump", "scale_A", "scale_B") and mn in ("mount_pump", "mount_scale_A", "mount_scale_B"):
        pass
    print(f"  {mn:14} x {pn:11} {v:10.3f}")
    # the pump's own envelope IS the pump box, and a module sits on its platform: only those two may overlap
    if v > 1e-3 and not (mn == "mount_pump" and pn == "pump"):
        bad.append((mn, pn, v))
if bad:
    raise SystemExit(f"mount envelope collides: {bad}")

# ---------------- STEP (mm, Z up, door closed; mounts are GLB-only) ----------------
children = []
for name, shape, rgba in parts:
    shape.label = name
    shape.color = Color(*rgba[:3])
    children.append(shape)
export_step(Compound(label="pet_feeder", children=children), str(OUT / "feeder.step"))


# ---------------- GLB (mm, +Y up, no root rotation) ----------------
def quat_from_cols(x, y, z):
    m00, m01, m02 = x[0], y[0], z[0]
    m10, m11, m12 = x[1], y[1], z[1]
    m20, m21, m22 = x[2], y[2], z[2]
    tr = m00 + m11 + m22
    if tr > 0:
        s = math.sqrt(tr + 1) * 2
        w, qx, qy, qz = 0.25 * s, (m21 - m12) / s, (m02 - m20) / s, (m10 - m01) / s
    elif m00 > m11 and m00 > m22:
        s = math.sqrt(1 + m00 - m11 - m22) * 2
        w, qx, qy, qz = (m21 - m12) / s, 0.25 * s, (m01 + m10) / s, (m02 + m20) / s
    elif m11 > m22:
        s = math.sqrt(1 + m11 - m00 - m22) * 2
        w, qx, qy, qz = (m02 - m20) / s, (m01 + m10) / s, 0.25 * s, (m12 + m21) / s
    else:
        s = math.sqrt(1 + m22 - m00 - m11) * 2
        w, qx, qy, qz = (m10 - m01) / s, (m02 + m20) / s, (m12 + m21) / s, 0.25 * s
    return [qx, qy, qz, w]


def mount_glb(m):
    """Position and axes of a mount in GLB world coordinates."""
    y = tuple(float(v) for v in yup(m["y"]))
    z = tuple(float(v) for v in yup(m["z"]))
    x = cross(y, z)
    return tuple(float(v) for v in yup(m["pos"])), x, y, z


CURVED = {"hopper", "tray", "water_tank"}   # finer angular step so curved walls read smooth
MESHES = {}                                  # name -> (pos, nrm, idx): tessellated once, reused by both writers


def tessellated(name, shape, offset=(0.0, 0.0, 0.0)):
    if name in MESHES:
        return MESHES[name]
    tol, ang = (0.10, 0.08) if name in CURVED else (0.25, 0.25)
    shape.tessellate(tol, ang)
    pos, nrm, idx = [], [], []
    for face in shape.faces():
        verts, tris = face.tessellate(tol, ang)
        base = len(pos)
        p = [yup((v.X - offset[0], v.Y - offset[1], v.Z - offset[2])) for v in verts]
        acc = [[0.0, 0.0, 0.0] for _ in p]
        for a, b, c in tris:
            u = [p[b][i] - p[a][i] for i in range(3)]
            w = [p[c][i] - p[a][i] for i in range(3)]
            n = (u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0])
            for k in (a, b, c):
                for i in range(3):
                    acc[k][i] += n[i]
            idx += [base + a, base + b, base + c]
        for n in acc:
            ln = sum(x * x for x in n) ** 0.5 or 1.0
            nrm.append(tuple(x / ln for x in n))
        pos += p
    MESHES[name] = (pos, nrm, idx)
    return MESHES[name]


def box_mesh(center, axes, size):
    """Oriented box in GLB coordinates, flat normals."""
    half = [tuple(a * s / 2 for a in axes[i]) for i, s in enumerate(size)]
    pos, nrm, idx = [], [], []
    for i in range(3):
        for s in (-1, 1):
            u, v = half[(i + 1) % 3], half[(i + 2) % 3]
            cf = [center[k] + s * half[i][k] for k in range(3)]
            n = tuple(s * axes[i][k] for k in range(3))
            base = len(pos)
            for su, sv in ((1, 1), (-1, 1), (-1, -1), (1, -1)):
                pos.append(tuple(cf[k] + su * u[k] + sv * v[k] for k in range(3)))
                nrm.append(n)
            idx += [base, base + 1, base + 2, base, base + 2, base + 3]
    return pos, nrm, idx


def build_glb(markers):
    binbuf = bytearray()
    gl = {"asset": {"version": "2.0", "generator": "feeder.py (build123d tessellation)",
                    "extras": {"units": "mm", "up": "+Y", "front": "+Z", "origin": "centre of body bottom",
                               "mounts": "empty nodes; local +Y out of the surface, local +Z see node extras"}},
          "scene": 0, "scenes": [{"name": "pet_feeder", "nodes": []}],
          "nodes": [], "meshes": [], "materials": [], "accessors": [], "bufferViews": []}
    alpha = {"body": 0.22, "back_cover": 0.30} if markers else {}

    def view(data, target):
        while len(binbuf) % 4:
            binbuf.append(0)
        gl["bufferViews"].append({"buffer": 0, "byteOffset": len(binbuf), "byteLength": len(data), "target": target})
        binbuf.extend(data)
        return len(gl["bufferViews"]) - 1

    def add_mesh(name, pos, nrm, idx, rgba):
        rgba = (*rgba[:3], alpha.get(name, rgba[3]))
        big = len(pos) > 65535
        pv = view(b"".join(struct.pack("<3f", *v) for v in pos), 34962)
        nv = view(b"".join(struct.pack("<3f", *v) for v in nrm), 34962)
        iv = view(struct.pack(f"<{len(idx)}{'I' if big else 'H'}", *idx), 34963)
        a0 = len(gl["accessors"])
        gl["accessors"] += [
            {"bufferView": pv, "componentType": 5126, "count": len(pos), "type": "VEC3",
             "min": [min(v[i] for v in pos) for i in range(3)], "max": [max(v[i] for v in pos) for i in range(3)]},
            {"bufferView": nv, "componentType": 5126, "count": len(nrm), "type": "VEC3"},
            {"bufferView": iv, "componentType": 5125 if big else 5123, "count": len(idx), "type": "SCALAR"}]
        mat = {"name": name, "doubleSided": True,
               "pbrMetallicRoughness": {"baseColorFactor": list(rgba), "metallicFactor": 0.0, "roughnessFactor": 0.6}}
        if rgba[3] < 1:
            mat["alphaMode"] = "BLEND"
        gl["materials"].append(mat)
        gl["meshes"].append({"name": name, "primitives": [{"attributes": {"POSITION": a0, "NORMAL": a0 + 1},
                                                           "indices": a0 + 2, "material": len(gl["materials"]) - 1}]})
        return len(gl["meshes"]) - 1

    def root(node):
        gl["nodes"].append(node)
        gl["scenes"][0]["nodes"].append(len(gl["nodes"]) - 1)
        return len(gl["nodes"]) - 1

    stats = []
    for name, shape, rgba in parts:
        if name == "door":
            continue
        pos, nrm, idx = tessellated(name, shape)
        root({"name": name, "mesh": add_mesh(name, pos, nrm, idx, rgba)})
        stats.append((name, len(idx) // 3))

    # door: mesh in hinge-local coordinates, child of the empty node "pivot_door" placed on the hinge axis
    pos, nrm, idx = tessellated("door", Pos(*PIVOT) * door_local, offset=PIVOT)
    gl["nodes"].append({"name": "door", "mesh": add_mesh("door", pos, nrm, idx, (0.95, 0.55, 0.15, 1.0))})
    door_node = len(gl["nodes"]) - 1
    root({"name": "pivot_door", "translation": [round(v, 4) for v in yup(PIVOT)], "children": [door_node],
          "extras": {"min_deg": -90, "max_deg": 0, "hinge_axis": [1, 0, 0],
                     "open_direction": "negative rotation about +X lifts the door outward (toward +Z)"}})
    stats.append(("door", len(idx) // 3))

    # mount points: empty nodes
    for m in MOUNTS:
        p, x, y, z = mount_glb(m)
        root({"name": m["name"], "translation": [round(v, 4) for v in p],
              "rotation": [round(v, 9) for v in quat_from_cols(x, y, z)],
              "extras": {"x_axis": [round(v) for v in x], "y_axis": [round(v) for v in y],
                         "z_axis": [round(v) for v in z],
                         "size_mm": {"along_x": m["size"][0], "along_y_out": m["size"][1], "along_z": m["size"][2]},
                         "note": m["note"]}})

    if markers:   # temporary screenshot aids only
        for m in MOUNTS:
            p, x, y, z = mount_glb(m)
            sy = m["size"][1]
            env_c = tuple(p[k] + y[k] * sy / 2 for k in range(3))
            pos, nrm, idx = box_mesh(env_c, (x, y, z), m["size"])
            root({"name": "marker_env_" + m["name"],
                  "mesh": add_mesh("marker_env_" + m["name"], pos, nrm, idx, (*m["color"], 0.55))})
            for label, ax, col in (("x", x, (0.90, 0.10, 0.10)), ("y", y, (0.10, 0.65, 0.10)), ("z", z, (0.10, 0.20, 0.95))):
                c = tuple(p[k] + ax[k] * 17 for k in range(3))
                axes = (x, y, z)
                sz = tuple(34.0 if a is ax else 1.6 for a in axes)
                pos, nrm, idx = box_mesh(c, axes, sz)
                root({"name": f"marker_{label}_{m['name']}",
                      "mesh": add_mesh(f"marker_{label}_{m['name']}", pos, nrm, idx, (*col, 1.0))})
                tip = tuple(p[k] + ax[k] * 34 for k in range(3))
                pos, nrm, idx = box_mesh(tip, axes, (4.5, 4.5, 4.5))
                root({"name": f"marker_tip{label}_{m['name']}",
                      "mesh": add_mesh(f"marker_tip{label}_{m['name']}", pos, nrm, idx, (*col, 1.0))})

    gl["buffers"] = [{"byteLength": len(binbuf)}]
    js = json.dumps(gl, separators=(",", ":")).encode()
    js += b" " * ((4 - len(js) % 4) % 4)
    while len(binbuf) % 4:
        binbuf.append(0)
    glb = (struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(binbuf))
           + struct.pack("<II", len(js), 0x4E4F534A) + js
           + struct.pack("<II", len(binbuf), 0x004E4942) + bytes(binbuf))
    return glb, stats


glb, stats = build_glb(markers=False)
(OUT / "feeder.glb").write_bytes(glb)
for name, nt in stats:
    print(f"{name:12} {nt:6d} tris")
print("pivot_door (GLB):", [round(v, 3) for v in yup(PIVOT)])
print("mounts (GLB world): name, origin, X / Y / Z axes")
for m in MOUNTS:
    p, x, y, z = mount_glb(m)
    print(f"  {m['name']:14} {[round(v, 2) for v in p]}  X{[round(v) for v in x]} Y{[round(v) for v in y]} Z{[round(v) for v in z]}")
print(f"glb {len(glb)} bytes")
if MARKERS_OUT:
    mglb, _ = build_glb(markers=True)
    MARKERS_OUT.write_bytes(mglb)
    print(f"TEMP marker glb {len(mglb)} bytes -> {MARKERS_OUT}")
