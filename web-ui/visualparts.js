/**
 * Phase F4 (§19.2b): Visual-Only (Non-Simulated) Parts Registry.
 * - 32 real-sized procedural 3D builders (boards, discrete components, modules).
 * - Zero electrical simulation: never enters vhal.json, always carries "chưa mô phỏng" label.
 * - Unknown refs fall back safely to a labeled gray box (size or 30x10x20 mm), never throwing.
 * - Origin at bottom center (y = 0), +Y up, +Z front, units in mm.
 */
import * as THREE from "./vendor/three/three.module.min.js";

export const VISUAL_PARTS_CATALOG = [
  // Boards (8)
  { ref: "breadboard_830", name: "Breadboard 830 lỗ", category: "board", size: [165, 10, 55], color: "#f8fafc" },
  { ref: "breadboard_400", name: "Breadboard 400 lỗ", category: "board", size: [83, 10, 55], color: "#f8fafc" },
  { ref: "arduino_uno", name: "Arduino Uno R3", category: "board", size: [68.6, 12, 53.4], color: "#006699" },
  { ref: "arduino_nano", name: "Arduino Nano", category: "board", size: [45, 9, 18], color: "#0284c7" },
  { ref: "bluepill_f103", name: "STM32 Blue Pill F103", category: "board", size: [53, 9, 23], color: "#1d4ed8" },
  { ref: "esp32_cam", name: "ESP32-CAM", category: "board", size: [40.5, 11, 27], color: "#1e293b" },
  { ref: "esp32_s3_devkit", name: "ESP32-S3 DevKit", category: "board", size: [57, 10, 28], color: "#0f172a" },
  { ref: "rpi_pico", name: "Raspberry Pi Pico", category: "board", size: [51, 6, 21], color: "#15803d" },

  // Discrete components (5)
  { ref: "resistor", name: "Điện trở (axial)", category: "discrete", size: [12, 4, 4], color: "#d6b588" },
  { ref: "capacitor_elec", name: "Tụ điện hóa", category: "discrete", size: [8, 12, 8], color: "#1e3a8a" },
  { ref: "transistor_to92", name: "Transistor TO-92", category: "discrete", size: [5, 10, 5], color: "#111827" },
  { ref: "ic_dip8", name: "IC DIP-8", category: "discrete", size: [10, 6, 8], color: "#0f172a" },
  { ref: "ic_dip16", name: "IC DIP-16", category: "discrete", size: [20, 6, 8], color: "#0f172a" },

  // Modules (19)
  { ref: "relay_1ch", name: "Module Relay 1 kênh", category: "module", size: [43, 18, 17], color: "#1d4ed8" },
  { ref: "pir_hcsr501", name: "Cảm biến PIR HC-SR501", category: "module", size: [32, 24, 24], color: "#15803d" },
  { ref: "mpu6050", name: "Cảm biến gia tốc MPU6050", category: "module", size: [21, 5, 16], color: "#1e40af" },
  { ref: "bme280", name: "Cảm biến áp suất BME280", category: "module", size: [15, 4, 12], color: "#6d28d9" },
  { ref: "mq2", name: "Cảm biến khí gas MQ-2", category: "module", size: [32, 22, 20], color: "#1d4ed8" },
  { ref: "soil_moisture", name: "Cảm biến độ ẩm đất", category: "module", size: [64, 5, 20], color: "#b91c1c" },
  { ref: "ir_receiver", name: "Mắt thu hồng ngoại IR", category: "module", size: [18, 8, 15], color: "#1e293b" },
  { ref: "keypad_4x4", name: "Bàn phím ma trận 4×4", category: "module", size: [69, 4, 77], color: "#1f2937" },
  { ref: "rotary_encoder", name: "Núm xoay Rotary Encoder", category: "module", size: [31, 26, 19], color: "#1e293b" },
  { ref: "l298n", name: "Mạch cầu H L298N", category: "module", size: [43, 27, 43], color: "#b91c1c" },
  { ref: "uln2003_28byj48", name: "Động cơ bước 28BYJ-48 + ULN2003", category: "module", size: [35, 20, 32], color: "#cbd5e1" },
  { ref: "a4988", name: "Driver động cơ bước A4988", category: "module", size: [20, 12, 15], color: "#dc2626" },
  { ref: "nema17", name: "Động cơ bước NEMA 17", category: "module", size: [42, 48, 42], color: "#334155" },
  { ref: "dc_motor", name: "Động cơ DC", category: "module", size: [25, 20, 38], color: "#eab308" },
  { ref: "max7219_8x8", name: "Ma trận LED 8×8 MAX7219", category: "module", size: [32, 14, 32], color: "#15803d" },
  { ref: "ws2812b_strip", name: "Dải LED WS2812B", category: "module", size: [100, 3, 10], color: "#f8fafc" },
  { ref: "tft_ili9341", name: "Màn hình TFT ILI9341", category: "module", size: [77, 9, 43], color: "#b91c1c" },
  { ref: "sd_module", name: "Module thẻ nhớ MicroSD", category: "module", size: [42, 6, 24], color: "#1e40af" },
  { ref: "rc522", name: "Đầu đọc RFID RC522", category: "module", size: [60, 5, 40], color: "#1d4ed8" },
];

const VISUAL_BY_REF = new Map(VISUAL_PARTS_CATALOG.map((item) => [item.ref, item]));

// Phase F5 (§20.7) & F6 (§21.6): visual refs replaced by real simulated parts/boards in the library.
// Kept in VISUAL_PARTS_CATALOG & VISUAL_BY_REF so existing F4/F5 scenes still open intact.
export const VISUAL_TO_SIMULATED_PART = {
  pir_hcsr501: "pir",
  mq2: "mq2",
  soil_moisture: "soil",
  relay_1ch: "relay",
  l298n: "motor",
  dc_motor: "motor",
  uln2003_28byj48: "stepper",
  keypad_4x4: "keypad",
  rotary_encoder: "encoder",
  ws2812b_strip: "ws2812",
};
export const VISUAL_TO_SIMULATED_BOARD = {
  bluepill_f103: "bluepill_f103",
  esp32_s3_devkit: "esp32s3_arduino",
  arduino_uno: "uno_r3",
  arduino_nano: "nano_v3",
  rpi_pico: "pico_arduino",
};

export function getVisualPartDef(ref) {
  if (!ref) return null;
  return VISUAL_BY_REF.get(String(ref).toLowerCase()) || null;
}

function makeVisualLabelPlane(titleText, w, d, { bg = "#1e293b", fg = "#f8fafc" } = {}) {
  const c = document.createElement("canvas");
  c.width = 256;
  c.height = 96;
  const ctx = c.getContext("2d");
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, c.width, c.height);
  ctx.strokeStyle = "#f59e0b";
  ctx.lineWidth = 5;
  ctx.strokeRect(3, 3, c.width - 6, c.height - 6);
  ctx.fillStyle = fg;
  ctx.font = "700 28px ui-monospace, Consolas, monospace";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(String(titleText || "VISUAL").slice(0, 16), c.width / 2, 34);
  ctx.fillStyle = "#fde68a";
  ctx.font = "700 22px ui-monospace, Consolas, monospace";
  ctx.fillText("chưa mô phỏng", c.width / 2, 70);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  const plane = new THREE.Mesh(
    new THREE.PlaneGeometry(Math.max(6, w * 0.86), Math.max(4, d * 0.62)),
    new THREE.MeshBasicMaterial({ map: tex })
  );
  plane.rotation.x = -Math.PI / 2;
  return plane;
}

function addBox(group, w, h, d, color, x, y, z, name = "part") {
  const m = new THREE.Mesh(
    new THREE.BoxGeometry(w, h, d),
    new THREE.MeshLambertMaterial({ color })
  );
  m.position.set(x, y, z);
  m.name = name;
  group.add(m);
  return m;
}

function addCyl(group, rt, rb, h, seg, color, x, y, z, name = "part") {
  const m = new THREE.Mesh(
    new THREE.CylinderGeometry(rt, rb, h, seg),
    new THREE.MeshLambertMaterial({ color })
  );
  m.position.set(x, y, z);
  m.name = name;
  group.add(m);
  return m;
}

/**
 * Build a visual-only 3D part (origin at bottom center y=0, +Y up, +Z front).
 * Always includes a "chưa mô phỏng" badge/label and never throws on unknown refs (§19.2b).
 */
export function buildVisualPart3D(prim, displayName = "", glbEntry = null) {
  const ref = String(prim?.ref || "").toLowerCase();
  const def = getVisualPartDef(ref);
  const defaultSize = def ? [...def.size] : [30, 10, 20];
  const targetSize =
    Array.isArray(prim?.size) && prim.size.length >= 3
      ? prim.size.map((v, i) => Math.max(1, Number(v) || defaultSize[i]))
      : defaultSize;
  const [W, H, D] = targetSize;
  const label = prim?.label || displayName || def?.name || ref || "Linh kiện";

  const group = new THREE.Group();
  const shellMeshes = [];

  if (glbEntry?.status === "ok" && glbEntry.templateScene) {
    const cloned = glbEntry.templateScene.clone(true);
    if (glbEntry.yOffset) cloned.position.y += glbEntry.yOffset;
    cloned.traverse((o) => {
      if (o.isMesh) {
        if (Array.isArray(o.material)) o.material = o.material.map((m) => m.clone());
        else if (o.material) o.material = o.material.clone();
        shellMeshes.push(o);
      }
    });
    group.add(cloned);
    const badge = makeVisualLabelPlane(label, Math.min(W, 28), Math.min(D, 14));
    badge.position.set(0, H + 0.35, 0);
    group.add(badge);
    return {
      group,
      size: [W, H, D],
      source: "glb",
      isVisual: true,
      mountNodes: new Map(),
      pivotNodes: new Map(),
      shellMeshes,
    };
  }

  // Procedural builders normalized to [W, H, D]
  const inner = new THREE.Group();
  const baseColor = def?.color || "#64748b";

  if (ref === "breadboard_830" || ref === "breadboard_400") {
    addBox(inner, W, H, D, 0xf8fafc, 0, H / 2, 0, ref);
    // Red & blue power rail stripes along top & bottom edges
    addBox(inner, W - 4, 0.2, 1.2, 0xef4444, 0, H + 0.1, -D / 2 + 3.2, "rail_pos");
    addBox(inner, W - 4, 0.2, 1.2, 0x3b82f6, 0, H + 0.1, -D / 2 + 6.2, "rail_neg");
    addBox(inner, W - 4, 0.2, 1.2, 0xef4444, 0, H + 0.1, D / 2 - 6.2, "rail_pos2");
    addBox(inner, W - 4, 0.2, 1.2, 0x3b82f6, 0, H + 0.1, D / 2 - 3.2, "rail_neg2");
    // Center DIP ravine
    addBox(inner, W - 4, 0.4, 3.2, 0xcbd5e1, 0, H - 0.1, 0, "center_gap");
  } else if (ref === "resistor") {
    // Wire leads + tan body + color bands
    const lead = addCyl(inner, 0.35, 0.35, W, 8, 0xcbd5e1, 0, H / 2, 0, "leads");
    lead.rotation.z = Math.PI / 2;
    const body = addCyl(inner, D * 0.42, D * 0.42, W * 0.52, 12, 0xd6b588, 0, H / 2, 0, "resistor_body");
    body.rotation.z = Math.PI / 2;
    for (const [bx, col] of [[-W * 0.15, 0x991b1b], [-W * 0.04, 0x111827], [W * 0.07, 0xd97706], [W * 0.17, 0xfacc15]]) {
      const band = addCyl(inner, D * 0.44, D * 0.44, W * 0.05, 10, col, bx, H / 2, 0, "band");
      band.rotation.z = Math.PI / 2;
    }
  } else if (ref === "capacitor_elec") {
    addCyl(inner, W * 0.48, W * 0.48, H * 0.82, 16, 0x1e3a8a, 0, H * 0.55, 0, "cap_body");
    addCyl(inner, W * 0.42, W * 0.42, 0.6, 16, 0xe2e8f0, 0, H * 0.96, 0, "cap_top");
    addCyl(inner, 0.35, 0.35, H * 0.2, 8, 0xcbd5e1, -1.5, H * 0.1, 0, "lead_pos");
    addCyl(inner, 0.35, 0.35, H * 0.2, 8, 0xcbd5e1, 1.5, H * 0.1, 0, "lead_neg");
  } else if (ref === "transistor_to92") {
    addBox(inner, W, H * 0.55, D, 0x111827, 0, H * 0.72, 0, "to92_body");
    for (const lx of [-1.27, 0, 1.27]) {
      addCyl(inner, 0.28, 0.28, H * 0.45, 6, 0xcbd5e1, lx, H * 0.22, 0, "lead");
    }
  } else if (ref === "ic_dip8" || ref === "ic_dip16") {
    addBox(inner, W, H * 0.65, D * 0.8, 0x0f172a, 0, H * 0.62, 0, ref);
    const pinsPerSide = ref === "ic_dip8" ? 4 : 8;
    const pitch = (W - 2.4) / Math.max(1, pinsPerSide - 1);
    for (const sz of [-D * 0.42, D * 0.42]) {
      for (let i = 0; i < pinsPerSide; i++) {
        addBox(inner, 0.6, H * 0.45, 0.6, 0xcbd5e1, -W / 2 + 1.2 + i * pitch, H * 0.22, sz, "pin");
      }
    }
  } else if (ref === "relay_1ch") {
    addBox(inner, W, 1.8, D, 0x1e3a8a, 0, 0.9, 0, "pcb");
    addBox(inner, W * 0.48, H - 2, D * 0.82, 0x0284c7, -W * 0.08, 1.8 + (H - 2) / 2, 0, "relay_cube");
    addBox(inner, W * 0.2, 8, D * 0.78, 0x15803d, W * 0.36, 5.8, 0, "terminal_block");
  } else if (ref === "pir_hcsr501") {
    addBox(inner, W, 1.8, D, 0x15803d, 0, 0.9, 0, "pcb");
    const dome = new THREE.Mesh(
      new THREE.SphereGeometry(Math.min(W, D) * 0.45, 16, 12, 0, Math.PI * 2, 0, Math.PI / 2),
      new THREE.MeshLambertMaterial({ color: 0xf8fafc })
    );
    dome.position.set(0, 1.8, 0);
    dome.name = "fresnel_dome";
    inner.add(dome);
  } else if (ref === "mq2") {
    addBox(inner, W, 1.8, D, 0x1d4ed8, 0, 0.9, 0, "pcb");
    addCyl(inner, 8, 8.5, H - 2, 16, 0x94a3b8, -2, 1.8 + (H - 2) / 2, 0, "mq_mesh");
  } else if (ref === "l298n") {
    addBox(inner, W, 2.0, D, 0xb91c1c, 0, 1.0, 0, "pcb");
    addBox(inner, 24, H - 2, 8, 0x1e293b, 0, 2 + (H - 2) / 2, -6, "heatsink");
    addBox(inner, 10, 10, 14, 0x2563eb, -W / 2 + 5.5, 7, 2, "term_a");
    addBox(inner, 10, 10, 14, 0x2563eb, W / 2 - 5.5, 7, 2, "term_b");
  } else if (ref === "nema17") {
    addBox(inner, W, H * 0.72, D, 0x1e293b, 0, H * 0.36, 0, "stator");
    addBox(inner, W, 4, D, 0x94a3b8, 0, H * 0.72, 0, "front_plate");
    addCyl(inner, 2.5, 2.5, H * 0.28, 12, 0xe2e8f0, 0, H * 0.86, 0, "shaft");
  } else if (ref === "dc_motor") {
    const body = addCyl(inner, H * 0.48, H * 0.48, D * 0.72, 16, 0xeab308, 0, H * 0.5, -D * 0.1, "motor_body");
    body.rotation.x = Math.PI / 2;
    const shaft = addCyl(inner, 1.5, 1.5, D * 0.28, 10, 0xe2e8f0, 0, H * 0.5, D * 0.36, "shaft");
    shaft.rotation.x = Math.PI / 2;
  } else if (ref === "esp32_cam") {
    addBox(inner, W, 2.0, D, 0x1e293b, 0, 1.0, 0, "pcb");
    addBox(inner, 18, 3.0, 16, 0xcbd5e1, -6, 3.5, 0, "rf_shield");
    addBox(inner, 8.5, 6.0, 8.5, 0x0f172a, 10, 5.0, 0, "ov2640_cam");
    addCyl(inner, 3.2, 3.2, 2.0, 14, 0x38bdf8, 10, 8.5, 0, "lens");
  } else if (ref === "max7219_8x8") {
    addBox(inner, W, 1.8, D, 0x15803d, 0, 0.9, 0, "pcb");
    addBox(inner, W - 2, H - 2, D - 2, 0x111827, 0, 1.8 + (H - 2) / 2, 0, "matrix_housing");
  } else if (ref === "tft_ili9341") {
    addBox(inner, W, 2.0, D, 0xb91c1c, 0, 1.0, 0, "pcb");
    addBox(inner, W * 0.78, H - 2.2, D * 0.84, 0x090d16, 2, 2 + (H - 2.2) / 2, 0, "tft_glass");
  } else if (ref === "rotary_encoder") {
    addBox(inner, W, 1.8, D, 0x1e293b, 0, 0.9, 0, "pcb");
    addBox(inner, 12, 6, 12, 0x94a3b8, 0, 4.8, 0, "enc_body");
    addCyl(inner, 3.2, 3.2, H - 7.8, 14, 0xe2e8f0, 0, 7.8 + (H - 7.8) / 2, 0, "knob_shaft");
  } else if (ref === "ws2812b_strip") {
    addBox(inner, W, 1.2, D, 0xf8fafc, 0, 0.6, 0, "strip_pcb");
    const nLeds = Math.max(3, Math.min(12, Math.floor(W / 12)));
    for (let i = 0; i < nLeds; i++) {
      const lx = -W / 2 + ((i + 0.5) * W) / nLeds;
      addBox(inner, 5, 1.6, 5, 0x38bdf8, lx, 2.0, 0, `led_${i}`);
    }
  } else if (def) {
    // Generic board/module PCB + dark IC + gold header accents
    const pcbH = Math.min(2.2, H * 0.45);
    addBox(inner, W, pcbH, D, baseColor, 0, pcbH / 2, 0, ref);
    if (H > pcbH + 1) {
      addBox(inner, W * 0.42, Math.min(H - pcbH, 6), D * 0.42, 0x0f172a, 0, pcbH + Math.min(H - pcbH, 6) / 2, 0, "chip");
    }
    if (def.category === "board") {
      addBox(inner, 8, 3.5, 7, 0xcbd5e1, -W / 2 + 4, pcbH + 1.75, 0, "usb");
      addBox(inner, W * 0.72, 2.5, 2.5, 0x111827, 2, pcbH + 1.25, -D / 2 + 2, "hdr_top");
      addBox(inner, W * 0.72, 2.5, 2.5, 0x111827, 2, pcbH + 1.25, D / 2 - 2, "hdr_bot");
    }
  } else {
    // Unknown ref fallback: gray box (§19.2b)
    addBox(inner, W, H, D, 0x64748b, 0, H / 2, 0, ref || "unknown_visual");
  }

  // Always add top label with "chưa mô phỏng" (visible on top face)
  const lblPlane = makeVisualLabelPlane(label, Math.min(W, 44), Math.min(D, 24), {
    bg: def ? "#0f172a" : "#334155",
  });
  lblPlane.position.set(0, H + 0.18, 0);
  inner.add(lblPlane);

  // Subtle amber dashed/solid footprint border indicating visual-only ("chưa mô phỏng")
  const border = new THREE.LineSegments(
    new THREE.EdgesGeometry(new THREE.BoxGeometry(W + 0.4, Math.max(H, 1.5), D + 0.4)),
    new THREE.LineBasicMaterial({ color: 0xf59e0b, transparent: true, opacity: 0.55 })
  );
  border.position.set(0, Math.max(H, 1.5) / 2, 0);
  inner.add(border);

  inner.traverse((o) => {
    if (o.isMesh) {
      o.userData = {
        ...(o.userData || {}),
        _origOpacity: o.material?.opacity ?? 1,
        _origTransparent: Boolean(o.material?.transparent),
        _origDepthWrite: o.material?.depthWrite !== false,
      };
      shellMeshes.push(o);
    }
  });
  group.add(inner);

  return {
    group,
    size: [W, H, D],
    source: def ? "visual" : "fallback",
    isVisual: true,
    visualBadge: "chưa mô phỏng",
    mountNodes: new Map(),
    pivotNodes: new Map(),
    shellMeshes,
  };
}

// Publish catalog to non-module scripts (projectStore.js, wiring.js, workbench2d.js)
window.VhalVisualParts = {
  VISUAL_PARTS_CATALOG,
  VISUAL_TO_SIMULATED_PART,
  VISUAL_TO_SIMULATED_BOARD,
  getVisualPartDef,
};
window.dispatchEvent(new CustomEvent("vhal-visualparts-ready", { detail: window.VhalVisualParts }));
