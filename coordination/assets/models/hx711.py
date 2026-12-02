"""HX711 load-cell amplifier module (generic breakout) - text-to-cad trial.

Build frame (build123d, STEP): mm, Z up, origin = centre of the bare PCB (board spans z -0.8..+0.8).
GLB frame (written by this script): mm, Y up (three.js), origin = same point.
    x_glb = x,  y_glb = z,  z_glb = -y

SOURCES (each number):
  [U]  user's spec for this trial: board ~35 x 21 mm, 1.6 mm thick, 2.54 mm header pitch, 6 sensor-side + 4 MCU-side pins.
       Public listings disagree on board size (~33x20, ~35x20, 30x17.3 mm), so 35 x 21 is the user's value.
  [DS] Avia HX711 datasheet, p.9 "Package Dimensions, SOP-16L" (copy: cdn.sparkfun.com/datasheets/
       Sensors/ForceFlex/hx711_english.pdf): body 9.90 (9.70-10.10) x 3.90 (3.70-4.10), lead span
       6.00 (5.80-6.20), pitch 1.27, lead width 0.39-0.48, height 1.20-1.60.
  [EST] estimate - not from a datasheet; measure a real board before relying on it.
"""
import json
import struct
from pathlib import Path

from build123d import Box, Color, Compound, Cylinder, Location, Pos, export_step

OUT = Path(__file__).resolve().parent

# ---- board [U] ----
BOARD_L, BOARD_W, BOARD_T = 35.0, 21.0, 1.6
TOP = BOARD_T / 2

# ---- headers ----
PITCH = 2.54                      # [U] (standard 0.1")
EDGE_TO_PIN = 2.0                 # [EST] board short edge -> pin centre line
HOLE_D = 1.0                      # [EST] plated hole drill
HOUSING_H = 2.5                   # [EST] typical 2.54 mm male header insulator height
PIN_SQ = 0.64                     # [EST] typical square pin size
PIN_ABOVE = 6.0                   # [EST] mating length above the insulator
PIN_TAIL = 3.0                    # [EST] tail length below the insulator (through the board)
SENSOR_PINS = ["E+", "E-", "A-", "A+", "B-", "B+"]   # [U] (order as printed on common modules: [EST])
MCU_PINS = ["GND", "DT", "SCK", "VCC"]   # [U]
SENSOR_X = -(BOARD_L / 2 - EDGE_TO_PIN)
MCU_X = +(BOARD_L / 2 - EDGE_TO_PIN)

# ---- chip SOP-16 [DS] ----
CHIP_L, CHIP_W = 9.90, 3.90       # [DS] typ
LEAD_SPAN = 6.00                  # [DS] typ
LEAD_PITCH = 1.27                 # [DS]
LEAD_W = 0.435                    # [DS] mid of 0.39-0.48
CHIP_H = 1.40                     # [DS] mid of 1.20-1.60 (no typ given)
STANDOFF = 0.10                   # [EST]
LEAD_T = 0.20                     # [EST]
CHIP_POS = (0.0, 0.0)             # [EST] centre of the board, long axis along Y


def pin_ys(n):
    return [(i - (n - 1) / 2) * PITCH for i in range(n)]


parts = []  # (name, shape, rgb)

# board with holes
board = Box(BOARD_L, BOARD_W, BOARD_T)
for x, names in ((SENSOR_X, SENSOR_PINS), (MCU_X, MCU_PINS)):
    for y in pin_ys(len(names)):
        board -= Pos(x, y, 0) * Cylinder(HOLE_D / 2, BOARD_T * 2)
parts.append(("pcb", board, (0.08, 0.42, 0.20)))

# chip body, leads, pin-1 dot
cx, cy = CHIP_POS
body = Pos(cx, cy, TOP + STANDOFF + (CHIP_H - STANDOFF) / 2) * Box(CHIP_W, CHIP_L, CHIP_H - STANDOFF)
parts.append(("hx711_sop16", body, (0.06, 0.06, 0.07)))
leads = None
lead_len = (LEAD_SPAN - CHIP_W) / 2
for side in (-1, 1):
    for i in range(8):
        y = cy + (i - 3.5) * LEAD_PITCH
        x = cx + side * (CHIP_W / 2 + lead_len / 2)
        lead = Pos(x, y, TOP + LEAD_T / 2) * Box(lead_len, LEAD_W, LEAD_T)
        leads = lead if leads is None else leads + lead
parts.append(("sop16_leads", leads, (0.78, 0.78, 0.80)))
dot = Pos(cx - CHIP_W / 2 + 0.7, cy - CHIP_L / 2 + 0.7, TOP + CHIP_H) * Cylinder(0.3, 0.04)
parts.append(("pin1_mark", dot, (0.6, 0.6, 0.6)))

# headers
pin_table = []
for x, names, tag in ((SENSOR_X, SENSOR_PINS, "J1_sensor"), (MCU_X, MCU_PINS, "J2_mcu")):
    n = len(names)
    housing = Pos(x, 0, TOP + HOUSING_H / 2) * Box(PITCH, PITCH * n, HOUSING_H)
    parts.append((f"{tag}_housing", housing, (0.05, 0.05, 0.05)))
    z0 = TOP - PIN_TAIL
    z1 = TOP + HOUSING_H + PIN_ABOVE
    for name, y in zip(names, pin_ys(n)):
        pin = Pos(x, y, (z0 + z1) / 2) * Box(PIN_SQ, PIN_SQ, z1 - z0)
        parts.append((f"pin_{name}", pin, (0.85, 0.68, 0.20)))
        pin_table.append((tag, name, x, y, TOP))

# ---- STEP (mm, Z up) ----
children = []
for name, shape, rgb in parts:
    shape.label = name
    shape.color = Color(*rgb)
    children.append(shape)
assembly = Compound(label="HX711_module", children=children)
export_step(assembly, str(OUT / "hx711.step"))


# ---- GLB (mm, Y up), written by hand so units and axes are explicit ----
def zup_to_yup(v):
    return (v[0], v[2], -v[1])


bin_chunk = bytearray()
gl = {"asset": {"version": "2.0", "generator": "hx711.py (build123d tessellation)",
                "extras": {"units": "mm", "up": "+Y", "origin": "centre of PCB"}},
      "scene": 0, "scenes": [{"name": "HX711_module", "nodes": []}],
      "nodes": [], "meshes": [], "materials": [], "accessors": [], "bufferViews": []}


def add_view(data, target):
    while len(bin_chunk) % 4:
        bin_chunk.append(0)
    gl["bufferViews"].append({"buffer": 0, "byteOffset": len(bin_chunk), "byteLength": len(data), "target": target})
    bin_chunk.extend(data)
    return len(gl["bufferViews"]) - 1


tri_total = 0
for name, shape, rgb in parts:
    verts, tris = shape.tessellate(0.02, 0.3)
    # unshared vertices per triangle -> flat shading with explicit normals
    pos, nrm = [], []
    for a, b, c in tris:
        p = [zup_to_yup(tuple(verts[k])) for k in (a, b, c)]
        u = [p[1][i] - p[0][i] for i in range(3)]
        w = [p[2][i] - p[0][i] for i in range(3)]
        n = (u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0])
        ln = sum(k * k for k in n) ** 0.5 or 1.0
        n = tuple(k / ln for k in n)
        pos += p
        nrm += [n, n, n]
    tri_total += len(tris)
    pb = b"".join(struct.pack("<3f", *v) for v in pos)
    nb = b"".join(struct.pack("<3f", *v) for v in nrm)
    pv = add_view(pb, 34962)
    nv = add_view(nb, 34962)
    mins = [min(v[i] for v in pos) for i in range(3)]
    maxs = [max(v[i] for v in pos) for i in range(3)]
    gl["accessors"].append({"bufferView": pv, "componentType": 5126, "count": len(pos), "type": "VEC3",
                            "min": mins, "max": maxs})
    gl["accessors"].append({"bufferView": nv, "componentType": 5126, "count": len(nrm), "type": "VEC3"})
    gl["materials"].append({"name": name, "pbrMetallicRoughness": {
        "baseColorFactor": [*rgb, 1.0], "metallicFactor": 0.6 if name.startswith(("pin", "sop16")) else 0.0,
        "roughnessFactor": 0.5}})
    mi = len(gl["materials"]) - 1
    gl["meshes"].append({"name": name, "primitives": [{"attributes": {
        "POSITION": len(gl["accessors"]) - 2, "NORMAL": len(gl["accessors"]) - 1}, "material": mi}]})
    gl["nodes"].append({"name": name, "mesh": len(gl["meshes"]) - 1})
    gl["scenes"][0]["nodes"].append(len(gl["nodes"]) - 1)

# empty anchor nodes at each pin (axis x board top surface), for simulation lookup
for tag, name, x, y, z in pin_table:
    gl["nodes"].append({"name": f"anchor_{name}", "translation": list(zup_to_yup((x, y, z))),
                        "extras": {"header": tag}})
    gl["scenes"][0]["nodes"].append(len(gl["nodes"]) - 1)

gl["buffers"] = [{"byteLength": len(bin_chunk)}]
js = json.dumps(gl, separators=(",", ":")).encode()
js += b" " * ((4 - len(js) % 4) % 4)
while len(bin_chunk) % 4:
    bin_chunk.append(0)
glb = (struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(bin_chunk))
       + struct.pack("<II", len(js), 0x4E4F534A) + js
       + struct.pack("<II", len(bin_chunk), 0x004E4942) + bytes(bin_chunk))
(OUT / "hx711.glb").write_bytes(glb)

# ---- pin table ----
lines = ["header,pin,x_glb_mm,y_glb_mm,z_glb_mm,x_step_mm,y_step_mm,z_step_mm"]
for tag, name, x, y, z in pin_table:
    gx, gy, gz = zup_to_yup((x, y, z))
    lines.append(f"{tag},{name},{gx:.3f},{gy:.3f},{gz:.3f},{x:.3f},{y:.3f},{z:.3f}")
(OUT / "pins.csv").write_text("\n".join(lines) + "\n")
print("\n".join(lines))
print(f"triangles {tri_total}, glb {len(glb)} bytes")
bb = assembly.bounding_box()
print("STEP bbox mm:", [round(v, 3) for v in (bb.min.X, bb.min.Y, bb.min.Z, bb.max.X, bb.max.Y, bb.max.Z)])
