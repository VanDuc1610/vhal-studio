/**
 * Phase F2 (§17.2, §17.4 & §17.4b):
 * - Procedural 3D mesh builders for all 14 catalog part types + unknown-type fallback.
 * - Optional .glb model loader via manifest.json (lazy-loaded, cached per type, strict
 *   300 KB / 6 MB / 10% size validation, anchor_<role> pin overrides, zero-error fallback).
 * - Board 3D geometry strictly from `profile.layout` in boards.json (§17.2).
 * - LCD 1602 and OLED SSD1306 reuse the exact virtual board <canvas> elements via THREE.CanvasTexture.
 */
import * as THREE from "./vendor/three/three.module.min.js";
import { GLTFLoader } from "./vendor/three/GLTFLoader.js";
import { buildVisualPart3D, getVisualPartDef, VISUAL_PARTS_CATALOG } from "./visualparts.js";
export { buildVisualPart3D, getVisualPartDef, VISUAL_PARTS_CATALOG };

/* ========================================================================= */
/* Board Layout Resolution (§17.2 — strictly from boards.json profile.layout) */
/* ========================================================================= */

/**
 * Resolve board 3D layout strictly from `profile.layout` (boards.json §17.2).
 * Boards without a valid `layout` return null and do not show 3D.
 */
export function getBoardLayout(profile) {
  if (
    profile?.layout &&
    Array.isArray(profile.layout.size) &&
    profile.layout.size.length >= 2 &&
    Array.isArray(profile.layout.headers)
  ) {
    return profile.layout;
  }
  return null;
}

/* ========================================================================= */
/* Procedural Helpers (Canvas labels, Pin headers, Shared Geometries)        */
/* ========================================================================= */

function makeLabelTexture(text, { bg = "#0f172a", fg = "#e2e8f0", w = 256, h = 96, fontSize = 34, border = null } = {}) {
  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, w, h);
  if (border) {
    ctx.strokeStyle = border;
    ctx.lineWidth = 4;
    ctx.strokeRect(2, 2, w - 4, h - 4);
  }
  ctx.fillStyle = fg;
  ctx.font = `700 ${fontSize}px ui-monospace, Consolas, monospace`;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  const lines = String(text || "").split("\n");
  const lh = fontSize * 1.18;
  const startY = h / 2 - ((lines.length - 1) * lh) / 2;
  lines.forEach((ln, i) => {
    ctx.fillText(ln.slice(0, 22), w / 2, startY + i * lh);
  });
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.needsUpdate = true;
  return { tex, canvas, ctx };
}

function addPinHeaderStrip(group, anchors, baseY = 1.6) {
  const pinGeo = new THREE.CylinderGeometry(0.42, 0.42, 5.2, 8);
  const pinMat = new THREE.MeshStandardMaterial({ color: 0xfacc15, metalness: 0.78, roughness: 0.25 });
  const housingMat = new THREE.MeshStandardMaterial({ color: 0x111827, roughness: 0.7 });

  const entries = Object.entries(anchors);
  for (const [, pos] of entries) {
    const housing = new THREE.Mesh(new THREE.BoxGeometry(2.3, 2.2, 2.3), housingMat);
    housing.position.set(pos[0], baseY + 1.1, pos[2]);
    group.add(housing);

    const metal = new THREE.Mesh(pinGeo, pinMat);
    metal.position.set(pos[0], pos[1] - 1.2, pos[2]);
    group.add(metal);
  }
}

function makeRowAnchors(pins, zEdge, yTop = 5.4, pitch = 2.54) {
  const list = Array.isArray(pins) ? pins : [];
  const anchors = {};
  const startX = -((list.length - 1) * pitch) / 2;
  list.forEach((p, idx) => {
    anchors[p.role] = [startX + idx * pitch, yTop, zEdge];
  });
  return anchors;
}

function ensureAllCatalogPinAnchors(anchors, partDef, size) {
  const pins = Array.isArray(partDef?.pins) ? partDef.pins : [];
  const missing = pins.filter((p) => !anchors[p.role]);
  if (missing.length === 0) return anchors;
  const pitch = 2.54;
  const startX = -((missing.length - 1) * pitch) / 2;
  const zEdge = (size[2] || 16) / 2 - 2.0;
  missing.forEach((p, i) => {
    anchors[p.role] = [startX + i * pitch, (size[1] || 4) + 3.0, zEdge];
  });
  return anchors;
}

/* ========================================================================= */
/* 14 Procedural Part Builders (§17.4)                                       */
/* ========================================================================= */

function buildLed(partDef) {
  const group = new THREE.Group();
  const base = new THREE.Mesh(
    new THREE.BoxGeometry(10, 1.8, 10),
    new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.6 })
  );
  base.position.y = 0.9;
  group.add(base);

  const domeMat = new THREE.MeshStandardMaterial({
    color: 0x991b1b,
    emissive: 0xef4444,
    emissiveIntensity: 0.05,
    roughness: 0.2,
    metalness: 0.1,
    transparent: true,
    opacity: 0.92,
  });
  const stem = new THREE.Mesh(new THREE.CylinderGeometry(2.6, 2.8, 5.5, 16), domeMat);
  stem.position.set(0, 4.5, -1.0);
  const cap = new THREE.Mesh(new THREE.SphereGeometry(2.6, 16, 12, 0, Math.PI * 2, 0, Math.PI / 2), domeMat);
  cap.position.set(0, 7.25, -1.0);
  group.add(stem, cap);

  const anchors = {
    pin: [-1.8, 4.8, 3.6],
    gnd: [1.8, 4.8, 3.6],
  };
  addPinHeaderStrip(group, anchors, 1.8);

  return {
    group,
    size: [10, 10, 10],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [10, 10, 10]),
    updateState(st) {
      const b = Math.max(0, Math.min(1, Number(st?.brightness) || 0));
      domeMat.emissiveIntensity = 0.05 + b * 2.4;
      domeMat.color.setRGB(0.45 + b * 0.55, 0.08 + b * 0.12, 0.08 + b * 0.08);
    },
  };
}

function buildButton(partDef) {
  const group = new THREE.Group();
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(14, 1.8, 14),
    new THREE.MeshStandardMaterial({ color: 0x1d4ed8, roughness: 0.55 })
  );
  pcb.position.y = 0.9;
  group.add(pcb);

  const body = new THREE.Mesh(
    new THREE.BoxGeometry(9.0, 3.8, 9.0),
    new THREE.MeshStandardMaterial({ color: 0xd1d5db, metalness: 0.4, roughness: 0.4 })
  );
  body.position.set(0, 3.7, -1.2);
  group.add(body);

  const cap = new THREE.Mesh(
    new THREE.CylinderGeometry(3.2, 3.4, 2.8, 18),
    new THREE.MeshStandardMaterial({ color: 0x111827, roughness: 0.4 })
  );
  cap.position.set(0, 6.8, -1.2);
  group.add(cap);

  const anchors = {
    pin: [-1.8, 4.8, 5.2],
    gnd: [1.8, 4.8, 5.2],
  };
  addPinHeaderStrip(group, anchors, 1.8);

  return {
    group,
    size: [14, 8.5, 14],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [14, 8.5, 14]),
    updateState(st) {
      const pressed = Boolean(st?.pressed);
      cap.position.y = pressed ? 5.7 : 6.8;
      cap.material.color.setHex(pressed ? 0x38bdf8 : 0x111827);
    },
  };
}

function buildPot(partDef) {
  const group = new THREE.Group();
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(16, 1.8, 18),
    new THREE.MeshStandardMaterial({ color: 0x1e40af, roughness: 0.5 })
  );
  pcb.position.y = 0.9;
  group.add(pcb);

  const dialBase = new THREE.Mesh(
    new THREE.CylinderGeometry(6.2, 6.5, 6.5, 20),
    new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.45 })
  );
  dialBase.position.set(0, 5.0, -1.5);
  group.add(dialBase);

  const knobPivot = new THREE.Group();
  knobPivot.position.set(0, 8.3, -1.5);
  const knob = new THREE.Mesh(
    new THREE.CylinderGeometry(4.2, 4.5, 4.8, 18),
    new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.35 })
  );
  knob.position.y = 2.4;
  const pointer = new THREE.Mesh(
    new THREE.BoxGeometry(0.9, 0.8, 3.6),
    new THREE.MeshStandardMaterial({ color: 0x38bdf8, emissive: 0x0284c7, emissiveIntensity: 0.4 })
  );
  pointer.position.set(0, 4.9, -1.3);
  knobPivot.add(knob, pointer);
  group.add(knobPivot);

  const anchors = {
    vcc: [-2.54, 4.8, 7.0],
    pin: [0, 4.8, 7.0],
    gnd: [2.54, 4.8, 7.0],
  };
  addPinHeaderStrip(group, anchors, 1.8);

  return {
    group,
    size: [16, 14, 18],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [16, 14, 18]),
    updateState(st) {
      const val = Math.max(0, Math.min(4095, Number(st?.val) || 0));
      const deg = -135 + (val / 4095) * 270;
      knobPivot.rotation.y = -THREE.MathUtils.degToRad(deg);
    },
  };
}

function buildServo(partDef) {
  // SG90 ~23 x 29 x 12 mm
  const group = new THREE.Group();
  const blueMat = new THREE.MeshStandardMaterial({
    color: 0x0284c7,
    roughness: 0.35,
    transparent: true,
    opacity: 0.9,
  });
  const body = new THREE.Mesh(new THREE.BoxGeometry(23, 22, 12), blueMat);
  body.position.set(0, 11, 0);
  group.add(body);

  const tabs = new THREE.Mesh(new THREE.BoxGeometry(32, 2.2, 12), blueMat);
  tabs.position.set(0, 16, 0);
  group.add(tabs);

  const gearTop = new THREE.Mesh(new THREE.CylinderGeometry(5.5, 5.5, 3.5, 18), blueMat);
  gearTop.position.set(-5.5, 23.7, 0);
  group.add(gearTop);

  // Rotating white horn arm (0..180 deg, default 90 deg -> rotation.y = 0)
  const hornPivot = new THREE.Group();
  hornPivot.position.set(-5.5, 26.2, 0);
  const whiteMat = new THREE.MeshLambertMaterial({ color: 0xf8fafc });
  const hub = new THREE.Mesh(new THREE.CylinderGeometry(3.2, 3.2, 2.2, 16), whiteMat);
  const arm = new THREE.Mesh(new THREE.BoxGeometry(15.5, 1.8, 3.4), whiteMat);
  arm.position.set(6.5, 0.2, 0);
  const tip = new THREE.Mesh(new THREE.CylinderGeometry(1.5, 1.5, 2.0, 12), new THREE.MeshLambertMaterial({ color: 0x38bdf8 }));
  tip.position.set(13.5, 0.2, 0);

  // Attachment mount frame at top of servo shaft (§19.3: attach {inst, mount: "horn"})
  const hornMountNode = new THREE.Group();
  hornMountNode.name = "horn";
  hornMountNode.position.set(0, 1.4, 0);
  hornPivot.add(hub, arm, tip, hornMountNode);
  group.add(hornPivot);

  const anchors = {
    pin: [11.5, 4.5, -2.54],
    vcc: [11.5, 4.5, 0],
    gnd: [11.5, 4.5, 2.54],
  };
  addPinHeaderStrip(group, anchors, 0.8);

  return {
    group,
    size: [23, 29, 12],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [23, 29, 12]),
    hornPivot,
    hornMountNode,
    setHornDeg(deg) {
      const clamped = Math.max(0, Math.min(180, Number(deg)));
      hornPivot.rotation.y = -THREE.MathUtils.degToRad((Number.isFinite(clamped) ? clamped : 90) - 90);
    },
    updateState(st) {
      if (typeof st?.deg === "number" && Number.isFinite(st.deg)) {
        hornPivot.rotation.y = -THREE.MathUtils.degToRad(Math.max(0, Math.min(180, st.deg)) - 90);
        return;
      }
      const us = Number(st?.us) || 0;
      if (us > 0) {
        const clamped = Math.max(500, Math.min(2500, us));
        const deg = ((clamped - 500) / 2000) * 180;
        hornPivot.rotation.y = -THREE.MathUtils.degToRad(deg - 90);
      }
    },
  };
}

function buildHx711(partDef) {
  // HX711 breakout ~35 x 21 mm
  const group = new THREE.Group();
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(35, 1.8, 21),
    new THREE.MeshStandardMaterial({ color: 0x15803d, roughness: 0.55 })
  );
  pcb.position.y = 0.9;
  group.add(pcb);

  const ic = new THREE.Mesh(
    new THREE.BoxGeometry(10, 2.2, 6),
    new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.4 })
  );
  ic.position.set(-4, 2.9, -2);
  group.add(ic);

  const { tex, canvas, ctx } = makeLabelTexture("HX711\n0.0 g", { bg: "#052e16", fg: "#86efac", w: 256, h: 128, fontSize: 34 });
  const lblPlane = new THREE.Mesh(
    new THREE.PlaneGeometry(24, 10),
    new THREE.MeshBasicMaterial({ map: tex })
  );
  lblPlane.rotation.x = -Math.PI / 2;
  lblPlane.position.set(3, 1.92, -3.5);
  group.add(lblPlane);

  const anchors = {
    vcc: [-3.81, 4.8, 8.5],
    sck: [-1.27, 4.8, 8.5],
    dt: [1.27, 4.8, 8.5],
    gnd: [3.81, 4.8, 8.5],
  };
  addPinHeaderStrip(group, anchors, 1.8);

  let lastText = "0.0 g";
  return {
    group,
    size: [35, 6, 21],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [35, 6, 21]),
    updateState(st) {
      const mg = Number(st?.mg) || 0;
      const gText = `${(mg / 1000).toFixed(1)} g`;
      if (gText === lastText) return;
      lastText = gText;
      ctx.fillStyle = "#052e16";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.fillStyle = "#86efac";
      ctx.font = "700 32px ui-monospace, Consolas, monospace";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText("HX711", canvas.width / 2, 36);
      ctx.fillStyle = "#fde68a";
      ctx.font = "700 38px ui-monospace, Consolas, monospace";
      ctx.fillText(gText, canvas.width / 2, 86);
      tex.needsUpdate = true;
    },
  };
}

function buildBuzzer(partDef) {
  const group = new THREE.Group();
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(14, 1.8, 16),
    new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.6 })
  );
  pcb.position.y = 0.9;
  group.add(pcb);

  const drum = new THREE.Mesh(
    new THREE.CylinderGeometry(6.0, 6.0, 8.5, 22),
    new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.35 })
  );
  drum.position.set(0, 6.0, -1.2);
  group.add(drum);

  const ringMat = new THREE.MeshStandardMaterial({
    color: 0x38bdf8,
    emissive: 0x38bdf8,
    emissiveIntensity: 0,
    transparent: true,
    opacity: 0.15,
  });
  const ring = new THREE.Mesh(new THREE.TorusGeometry(6.8, 0.55, 8, 24), ringMat);
  ring.rotation.x = Math.PI / 2;
  ring.position.set(0, 10.6, -1.2);
  group.add(ring);

  const anchors = {
    pin: [-1.8, 4.8, 6.2],
    gnd: [1.8, 4.8, 6.2],
  };
  addPinHeaderStrip(group, anchors, 1.8);

  return {
    group,
    size: [14, 11, 16],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [14, 11, 16]),
    updateState(st) {
      const freq = Number(st?.freq) || 0;
      const active = freq > 0;
      ringMat.emissiveIntensity = active ? 1.8 : 0;
      ringMat.opacity = active ? 0.95 : 0.12;
      ring.scale.setScalar(active ? 1.12 : 1.0);
    },
  };
}

function buildSeg7(partDef) {
  // TM1637 42 x 24 mm
  const group = new THREE.Group();
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(42, 1.8, 24),
    new THREE.MeshStandardMaterial({ color: 0x1e3a8a, roughness: 0.5 })
  );
  pcb.position.y = 0.9;
  group.add(pcb);

  const housing = new THREE.Mesh(
    new THREE.BoxGeometry(36, 7.5, 16),
    new THREE.MeshStandardMaterial({ color: 0x090d16, roughness: 0.35 })
  );
  housing.position.set(0, 5.5, -1.5);
  group.add(housing);

  const canvas = document.createElement("canvas");
  canvas.width = 256;
  canvas.height = 96;
  const ctx = canvas.getContext("2d");
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  const drawSeg7 = (hex, on) => {
    ctx.fillStyle = "#080b12";
    ctx.fillRect(0, 0, 256, 96);
    const bytes = [0, 0, 0, 0];
    if (on && typeof hex === "string" && hex.length === 8) {
      for (let d = 0; d < 4; d++) bytes[d] = parseInt(hex.slice(d * 2, d * 2 + 2), 16) || 0;
    }
    const dx = [14, 70, 140, 196];
    const segRects = [
      [8, 10, 32, 7],   // a
      [40, 17, 7, 26],  // b
      [40, 49, 7, 26],  // c
      [8, 76, 32, 7],   // d
      [2, 49, 7, 26],   // e
      [2, 17, 7, 26],   // f
      [8, 43, 32, 7],   // g
    ];
    for (let d = 0; d < 4; d++) {
      for (let bit = 0; bit < 7; bit++) {
        const lit = Boolean((bytes[d] >> bit) & 1);
        ctx.fillStyle = lit ? "#ff3b30" : "#221216";
        const [rx, ry, rw, rh] = segRects[bit];
        ctx.fillRect(dx[d] + rx, ry, rw, rh);
      }
      if (d !== 1) {
        const dpLit = Boolean(bytes[d] & 0x80);
        ctx.fillStyle = dpLit ? "#ff3b30" : "#221216";
        ctx.beginPath();
        ctx.arc(dx[d] + 52, 79, 4, 0, Math.PI * 2);
        ctx.fill();
      }
    }
    const colonLit = Boolean(bytes[1] & 0x80);
    ctx.fillStyle = colonLit ? "#ff3b30" : "#221216";
    for (const cy of [34, 60]) {
      ctx.beginPath();
      ctx.arc(128, cy, 4.5, 0, Math.PI * 2);
      ctx.fill();
    }
    tex.needsUpdate = true;
  };
  drawSeg7("00000000", false);

  const face = new THREE.Mesh(
    new THREE.PlaneGeometry(34, 14),
    new THREE.MeshBasicMaterial({ map: tex })
  );
  face.rotation.x = -Math.PI / 2;
  face.position.set(0, 9.32, -1.5);
  group.add(face);

  const anchors = {
    clk: [-3.81, 4.8, 9.8],
    dio: [-1.27, 4.8, 9.8],
    vcc: [1.27, 4.8, 9.8],
    gnd: [3.81, 4.8, 9.8],
  };
  addPinHeaderStrip(group, anchors, 1.8);

  return {
    group,
    size: [42, 9.5, 24],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [42, 9.5, 24]),
    updateState(st) {
      drawSeg7(st?.data || "00000000", Boolean(st?.on));
    },
  };
}

function buildDht(partDef) {
  // DHT22 ~15 x 25 mm
  const group = new THREE.Group();
  const body = new THREE.Mesh(
    new THREE.BoxGeometry(15, 7.5, 21),
    new THREE.MeshStandardMaterial({ color: 0xe2e8f0, roughness: 0.45 })
  );
  body.position.set(0, 3.75, -1.8);
  group.add(body);

  // Grille texture on top
  const { tex } = makeLabelTexture("DHT22\nTEMP/HUM", { bg: "#cbd5e1", fg: "#0f172a", w: 192, h: 192, fontSize: 28, border: "#64748b" });
  const top = new THREE.Mesh(new THREE.PlaneGeometry(12.5, 16), new THREE.MeshBasicMaterial({ map: tex }));
  top.rotation.x = -Math.PI / 2;
  top.position.set(0, 7.56, -1.8);
  group.add(top);

  const anchors = {
    vcc: [-2.54, 4.8, 10.5],
    pin: [0, 4.8, 10.5],
    gnd: [2.54, 4.8, 10.5],
  };
  addPinHeaderStrip(group, anchors, 0.8);

  return {
    group,
    size: [15, 8, 25],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [15, 8, 25]),
    updateState() {},
  };
}

function buildHcsr04(partDef) {
  // HC-SR04 45 x 20 mm
  const group = new THREE.Group();
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(45, 1.8, 20),
    new THREE.MeshStandardMaterial({ color: 0x1d4ed8, roughness: 0.45 })
  );
  pcb.position.y = 0.9;
  group.add(pcb);

  const cylMat = new THREE.MeshStandardMaterial({ color: 0xd1d5db, metalness: 0.78, roughness: 0.25 });
  const meshCapMat = new THREE.MeshStandardMaterial({ color: 0x475569, metalness: 0.5, roughness: 0.5 });
  for (const sx of [-12.5, 12.5]) {
    const can = new THREE.Mesh(new THREE.CylinderGeometry(7.8, 7.8, 12, 22), cylMat);
    can.position.set(sx, 7.8, -1.2);
    const meshTop = new THREE.Mesh(new THREE.CylinderGeometry(6.8, 6.8, 0.5, 22), meshCapMat);
    meshTop.position.set(sx, 13.9, -1.2);
    group.add(can, meshTop);
  }

  const anchors = {
    vcc: [-3.81, 4.8, 8.2],
    trig: [-1.27, 4.8, 8.2],
    echo: [1.27, 4.8, 8.2],
    gnd: [3.81, 4.8, 8.2],
  };
  addPinHeaderStrip(group, anchors, 1.8);

  return {
    group,
    size: [45, 15, 20],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [45, 15, 20]),
    updateState() {},
  };
}

function buildRgb(partDef) {
  const group = new THREE.Group();
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(16, 1.8, 16),
    new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.55 })
  );
  pcb.position.y = 0.9;
  group.add(pcb);

  const domeMat = new THREE.MeshStandardMaterial({
    color: 0x475569,
    emissive: 0x000000,
    emissiveIntensity: 0.1,
    roughness: 0.18,
    transparent: true,
    opacity: 0.92,
  });
  const dome = new THREE.Mesh(new THREE.SphereGeometry(4.2, 18, 14), domeMat);
  dome.position.set(0, 5.4, -1.5);
  group.add(dome);

  const anchors = {
    r: [-3.81, 4.8, 6.0],
    g: [-1.27, 4.8, 6.0],
    b: [1.27, 4.8, 6.0],
    com: [3.81, 4.8, 6.0],
  };
  addPinHeaderStrip(group, anchors, 1.8);

  return {
    group,
    size: [16, 10, 16],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [16, 10, 16]),
    updateState(st) {
      const r = Math.max(0, Math.min(255, Number(st?.r) || 0)) / 255;
      const g = Math.max(0, Math.min(255, Number(st?.g) || 0)) / 255;
      const b = Math.max(0, Math.min(255, Number(st?.b) || 0)) / 255;
      const lit = Math.max(r, g, b);
      domeMat.emissive.setRGB(r, g, b);
      domeMat.emissiveIntensity = lit > 0 ? 1.8 : 0.05;
      domeMat.color.setRGB(0.25 + r * 0.75, 0.25 + g * 0.75, 0.25 + b * 0.75);
    },
  };
}

function buildOled(partDef, canvases) {
  // OLED 0.96" ~27 x 27 mm — reuses #oled-canvas directly via CanvasTexture (§17.6)
  const group = new THREE.Group();
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(27, 1.8, 27),
    new THREE.MeshStandardMaterial({ color: 0x1e3a8a, roughness: 0.45 })
  );
  pcb.position.y = 0.9;
  group.add(pcb);

  const bezel = new THREE.Mesh(
    new THREE.BoxGeometry(25.5, 2.2, 16.5),
    new THREE.MeshStandardMaterial({ color: 0x050810, roughness: 0.2 })
  );
  bezel.position.set(0, 2.9, 1.8);
  group.add(bezel);

  const srcCanvas = canvases?.oled || document.getElementById("oled-canvas");
  let screenTex = null;
  let screenMat;
  if (srcCanvas) {
    screenTex = new THREE.CanvasTexture(srcCanvas);
    screenTex.minFilter = THREE.NearestFilter;
    screenTex.magFilter = THREE.NearestFilter;
    screenTex.colorSpace = THREE.SRGBColorSpace;
    screenMat = new THREE.MeshBasicMaterial({ map: screenTex });
  } else {
    screenMat = new THREE.MeshBasicMaterial({ color: 0x04121d });
  }
  const screen = new THREE.Mesh(new THREE.PlaneGeometry(23.2, 12.2), screenMat);
  screen.rotation.x = -Math.PI / 2;
  screen.position.set(0, 4.06, 1.8);
  group.add(screen);

  const anchors = {
    gnd: [-3.81, 4.8, -11.2],
    vcc: [-1.27, 4.8, -11.2],
    scl: [1.27, 4.8, -11.2],
    sda: [3.81, 4.8, -11.2],
  };
  addPinHeaderStrip(group, anchors, 1.8);

  return {
    group,
    size: [27, 4.5, 27],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [27, 4.5, 27]),
    updateState() {
      if (screenTex) screenTex.needsUpdate = true;
    },
  };
}

function buildLm75(partDef) {
  const group = new THREE.Group();
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(22, 1.8, 17),
    new THREE.MeshStandardMaterial({ color: 0x4c1d95, roughness: 0.5 })
  );
  pcb.position.y = 0.9;
  group.add(pcb);

  const { tex, canvas, ctx } = makeLabelTexture("LM75\n25.0 °C", { bg: "#2e1065", fg: "#e9d5ff", w: 224, h: 112, fontSize: 30 });
  const lbl = new THREE.Mesh(new THREE.PlaneGeometry(18, 9), new THREE.MeshBasicMaterial({ map: tex }));
  lbl.rotation.x = -Math.PI / 2;
  lbl.position.set(0, 1.92, -2.5);
  group.add(lbl);

  const anchors = {
    vcc: [-3.81, 4.8, 6.5],
    gnd: [-1.27, 4.8, 6.5],
    scl: [1.27, 4.8, 6.5],
    sda: [3.81, 4.8, 6.5],
  };
  addPinHeaderStrip(group, anchors, 1.8);

  let lastT = "25.0 °C";
  return {
    group,
    size: [22, 5.5, 17],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [22, 5.5, 17]),
    updateState(st) {
      const c = ((Number(st?.tempMc) || 25000) / 1000).toFixed(1) + " °C";
      if (c === lastT) return;
      lastT = c;
      ctx.fillStyle = "#2e1065";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.fillStyle = "#e9d5ff";
      ctx.font = "700 28px ui-monospace, Consolas, monospace";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText("LM75", canvas.width / 2, 32);
      ctx.fillStyle = "#fde68a";
      ctx.font = "700 32px ui-monospace, Consolas, monospace";
      ctx.fillText(c, canvas.width / 2, 76);
      tex.needsUpdate = true;
    },
  };
}

function createResizableCanvasScreen(srcCanvas, fallbackHex = 0x14532d) {
  let screenTex = null;
  let lastW = 0;
  let lastH = 0;
  const screenMat = new THREE.MeshBasicMaterial(
    srcCanvas ? { color: 0xffffff } : { color: fallbackHex }
  );
  const syncTexture = () => {
    const canvas = srcCanvas || document.getElementById("lcd-canvas");
    if (!canvas) return;
    if (!screenTex || canvas.width !== lastW || canvas.height !== lastH) {
      if (screenTex) screenTex.dispose();
      screenTex = new THREE.CanvasTexture(canvas);
      screenTex.minFilter = THREE.NearestFilter;
      screenTex.magFilter = THREE.NearestFilter;
      screenTex.colorSpace = THREE.SRGBColorSpace;
      lastW = canvas.width;
      lastH = canvas.height;
      screenMat.map = screenTex;
      screenMat.needsUpdate = true;
    }
    screenTex.needsUpdate = true;
  };
  syncTexture();
  return { screenMat, syncTexture };
}

function buildLcd1602(partDef, canvases) {
  // LCD 1602 I2C 80 x 36 mm — reuses #lcd-canvas directly via CanvasTexture (§17.6)
  const group = new THREE.Group();
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(80, 1.8, 36),
    new THREE.MeshLambertMaterial({ color: 0x166534 })
  );
  pcb.position.y = 0.9;
  group.add(pcb);

  const bezel = new THREE.Mesh(
    new THREE.BoxGeometry(71, 8.5, 25),
    new THREE.MeshLambertMaterial({ color: 0x0f172a })
  );
  bezel.position.set(0, 6.0, 0);
  group.add(bezel);

  const srcCanvas = canvases?.lcd || document.getElementById("lcd-canvas");
  const { screenMat, syncTexture } = createResizableCanvasScreen(srcCanvas, 0x14532d);

  const screen = new THREE.Mesh(new THREE.PlaneGeometry(64, 15.5), screenMat);
  screen.rotation.x = -Math.PI / 2;
  screen.position.set(0, 10.32, 0);
  group.add(screen);

  // PCF8574 I2C header on left edge
  const anchors = {
    gnd: [-37.5, 5.2, -3.81],
    vcc: [-37.5, 5.2, -1.27],
    sda: [-37.5, 5.2, 1.27],
    scl: [-37.5, 5.2, 3.81],
  };
  addPinHeaderStrip(group, anchors, 1.8);

  return {
    group,
    size: [80, 11, 36],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [80, 11, 36]),
    updateState() {
      syncTexture();
    },
  };
}

function buildDs3231(partDef) {
  // DS3231 RTC ~38 x 22 mm
  const group = new THREE.Group();
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(38, 1.8, 22),
    new THREE.MeshStandardMaterial({ color: 0x1e40af, roughness: 0.5 })
  );
  pcb.position.y = 0.9;
  group.add(pcb);

  // Silver CR2032 coin battery
  const holder = new THREE.Mesh(
    new THREE.CylinderGeometry(8.2, 8.2, 3.6, 24),
    new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.5 })
  );
  holder.position.set(9.5, 3.6, -1.0);
  const coin = new THREE.Mesh(
    new THREE.CylinderGeometry(7.2, 7.2, 3.9, 24),
    new THREE.MeshStandardMaterial({ color: 0xd1d5db, metalness: 0.85, roughness: 0.2 })
  );
  coin.position.set(9.5, 3.7, -1.0);
  group.add(holder, coin);

  const { tex, canvas, ctx } = makeLabelTexture("DS3231\n00:00:00", { bg: "#0f172a", fg: "#38bdf8", w: 256, h: 128, fontSize: 32 });
  const lbl = new THREE.Mesh(new THREE.PlaneGeometry(18, 10), new THREE.MeshBasicMaterial({ map: tex }));
  lbl.rotation.x = -Math.PI / 2;
  lbl.position.set(-8, 1.92, -3.0);
  group.add(lbl);

  const anchors = {
    vcc: [-3.81, 4.8, 8.8],
    gnd: [-1.27, 4.8, 8.8],
    sda: [1.27, 4.8, 8.8],
    scl: [3.81, 4.8, 8.8],
  };
  addPinHeaderStrip(group, anchors, 1.8);

  let lastTime = "";
  return {
    group,
    size: [38, 6, 22],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [38, 6, 22]),
    updateState(st) {
      const clockText = String(st?.clockText || "00:00:00");
      const timeOnly = clockText.includes(" ") ? clockText.split(" ")[1] : clockText;
      if (timeOnly === lastTime) return;
      lastTime = timeOnly;
      ctx.fillStyle = "#0f172a";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.fillStyle = "#94a3b8";
      ctx.font = "700 26px ui-monospace, Consolas, monospace";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText("DS3231", canvas.width / 2, 34);
      ctx.fillStyle = "#38bdf8";
      ctx.font = "700 38px ui-monospace, Consolas, monospace";
      ctx.fillText(timeOnly.slice(0, 10), canvas.width / 2, 84);
      tex.needsUpdate = true;
    },
  };
}

function buildGenericUnknownPart(partDef, inst) {
  const pins = Array.isArray(partDef?.pins) ? partDef.pins : [];
  const w = Math.max(24, pins.length * 3.5 + 10);
  const d = 18;
  const h = 6;
  const group = new THREE.Group();

  const body = new THREE.Mesh(
    new THREE.BoxGeometry(w, h, d),
    new THREE.MeshStandardMaterial({ color: 0x475569, roughness: 0.6 })
  );
  body.position.y = h / 2;
  group.add(body);

  const { tex } = makeLabelTexture(inst?.name || partDef?.name || partDef?.type || "PART", {
    bg: "#334155",
    fg: "#f8fafc",
    w: 256,
    h: 96,
    fontSize: 30,
  });
  const top = new THREE.Mesh(new THREE.PlaneGeometry(w - 2, d - 6), new THREE.MeshBasicMaterial({ map: tex }));
  top.rotation.x = -Math.PI / 2;
  top.position.set(0, h + 0.08, -1.5);
  group.add(top);

  const anchors = makeRowAnchors(pins, d / 2 - 2.0, h + 2.8, 2.54);
  addPinHeaderStrip(group, anchors, h - 0.5);

  return {
    group,
    size: [w, h + 2, d],
    anchors,
    updateState() {},
  };
}

/* ---------- Phase F5 Batch 1: 11 New Simulated Parts (§20.2 & §20.7) ---------- */

function buildPir(partDef) {
  // PIR HC-SR501 ~32 x 24 mm with white Fresnel dome
  const group = new THREE.Group();
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(32, 1.8, 24),
    new THREE.MeshLambertMaterial({ color: 0x15803d })
  );
  pcb.position.y = 0.9;
  group.add(pcb);

  const collar = new THREE.Mesh(
    new THREE.BoxGeometry(23, 3.2, 23),
    new THREE.MeshLambertMaterial({ color: 0xe2e8f0 })
  );
  collar.position.set(0, 3.4, -0.5);
  group.add(collar);

  const dome = new THREE.Mesh(
    new THREE.SphereGeometry(10.8, 16, 10, 0, Math.PI * 2, 0, Math.PI / 2),
    new THREE.MeshLambertMaterial({ color: 0xf8fafc })
  );
  dome.position.set(0, 5.0, -0.5);
  group.add(dome);

  // Two orange trimpots on back edge
  const potMat = new THREE.MeshLambertMaterial({ color: 0xf97316 });
  for (const px of [-6.5, 6.5]) {
    const p = new THREE.Mesh(new THREE.BoxGeometry(4.5, 2.2, 4.5), potMat);
    p.position.set(px, 2.8, -9.2);
    group.add(p);
  }

  // Detection status LED
  const ledMat = new THREE.MeshLambertMaterial({ color: 0x450a0a, emissive: 0xef4444, emissiveIntensity: 0.05 });
  const led = new THREE.Mesh(new THREE.CylinderGeometry(1.4, 1.4, 1.6, 10), ledMat);
  led.position.set(12.2, 2.6, 8.2);
  group.add(led);

  const anchors = {
    vcc: [-2.54, 4.8, 10.0],
    pin: [0, 4.8, 10.0],
    gnd: [2.54, 4.8, 10.0],
  };
  addPinHeaderStrip(group, anchors, 1.8);

  return {
    group,
    size: [32, 16, 24],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [32, 16, 24]),
    updateState(st) {
      const on = Boolean(st?.detected);
      ledMat.color.setHex(on ? 0xef4444 : 0x450a0a);
      ledMat.emissive.setHex(on ? 0xff4444 : 0x000000);
      ledMat.emissiveIntensity = on ? 1.8 : 0.05;
    },
  };
}

function buildLineSensor(partDef) {
  // TCRT5000 line tracking module ~32 x 14 mm
  const group = new THREE.Group();
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(32, 1.8, 14),
    new THREE.MeshLambertMaterial({ color: 0x1d4ed8 })
  );
  pcb.position.y = 0.9;
  group.add(pcb);

  // TCRT5000 black sensor pair housing on left tip
  const sensorBody = new THREE.Mesh(
    new THREE.BoxGeometry(7.2, 5.5, 10.2),
    new THREE.MeshLambertMaterial({ color: 0x0f172a })
  );
  sensorBody.position.set(-14.5, 3.6, 0);
  const irEmit = new THREE.Mesh(
    new THREE.CylinderGeometry(1.6, 1.6, 2.4, 10),
    new THREE.MeshLambertMaterial({ color: 0x38bdf8 })
  );
  irEmit.rotation.z = Math.PI / 2;
  irEmit.position.set(-18.6, 3.6, -2.5);
  const irRecv = new THREE.Mesh(
    new THREE.CylinderGeometry(1.6, 1.6, 2.4, 10),
    new THREE.MeshLambertMaterial({ color: 0x1e293b })
  );
  irRecv.rotation.z = Math.PI / 2;
  irRecv.position.set(-18.6, 3.6, 2.5);
  group.add(sensorBody, irEmit, irRecv);

  // Blue trimpot
  const trimpot = new THREE.Mesh(
    new THREE.BoxGeometry(6.8, 4.5, 6.8),
    new THREE.MeshLambertMaterial({ color: 0x2563eb })
  );
  trimpot.position.set(1.5, 4.0, 0);
  const screw = new THREE.Mesh(
    new THREE.CylinderGeometry(1.6, 1.6, 0.5, 10),
    new THREE.MeshLambertMaterial({ color: 0xe2e8f0 })
  );
  screw.position.set(1.5, 6.4, 0);
  group.add(trimpot, screw);

  const ledMat = new THREE.MeshLambertMaterial({ color: 0x14532d, emissive: 0x22c55e, emissiveIntensity: 0.05 });
  const led = new THREE.Mesh(new THREE.BoxGeometry(2.2, 1.2, 1.4), ledMat);
  led.position.set(-5.0, 2.4, 4.2);
  group.add(led);

  const anchors = {
    vcc: [13.5, 4.8, -2.54],
    gnd: [13.5, 4.8, 0],
    pin: [13.5, 4.8, 2.54],
  };
  addPinHeaderStrip(group, anchors, 1.8);

  return {
    group,
    size: [36, 7.5, 14],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [36, 7.5, 14]),
    updateState(st) {
      const on = Boolean(st?.detected);
      ledMat.color.setHex(on ? 0x22c55e : 0x14532d);
      ledMat.emissive.setHex(on ? 0x4ade80 : 0x000000);
      ledMat.emissiveIntensity = on ? 1.8 : 0.05;
    },
  };
}

function buildObstacle(partDef) {
  // IR obstacle avoidance module ~32 x 14 mm (2 protruding IR LEDs + trimpot)
  const group = new THREE.Group();
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(32, 1.8, 14),
    new THREE.MeshLambertMaterial({ color: 0x0f766e })
  );
  pcb.position.y = 0.9;
  group.add(pcb);

  const txLed = new THREE.Mesh(
    new THREE.CylinderGeometry(2.2, 2.2, 7.0, 12),
    new THREE.MeshLambertMaterial({ color: 0xe2e8f0 })
  );
  txLed.rotation.z = Math.PI / 2;
  txLed.position.set(-18.2, 3.6, -3.2);
  const rxLed = new THREE.Mesh(
    new THREE.CylinderGeometry(2.2, 2.2, 7.0, 12),
    new THREE.MeshLambertMaterial({ color: 0x0f172a })
  );
  rxLed.rotation.z = Math.PI / 2;
  rxLed.position.set(-18.2, 3.6, 3.2);
  group.add(txLed, rxLed);

  const trimpot = new THREE.Mesh(
    new THREE.BoxGeometry(7.0, 4.6, 7.0),
    new THREE.MeshLambertMaterial({ color: 0x2563eb })
  );
  trimpot.position.set(0, 4.1, 0);
  group.add(trimpot);

  const ledMat = new THREE.MeshLambertMaterial({ color: 0x14532d, emissive: 0x22c55e, emissiveIntensity: 0.05 });
  const led = new THREE.Mesh(new THREE.BoxGeometry(2.2, 1.2, 1.4), ledMat);
  led.position.set(-8.5, 2.4, 4.2);
  group.add(led);

  const anchors = {
    vcc: [13.5, 4.8, -2.54],
    gnd: [13.5, 4.8, 0],
    pin: [13.5, 4.8, 2.54],
  };
  addPinHeaderStrip(group, anchors, 1.8);

  return {
    group,
    size: [39, 7.5, 14],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [39, 7.5, 14]),
    updateState(st) {
      const on = Boolean(st?.detected);
      ledMat.color.setHex(on ? 0x22c55e : 0x14532d);
      ledMat.emissive.setHex(on ? 0x4ade80 : 0x000000);
      ledMat.emissiveIntensity = on ? 1.8 : 0.05;
    },
  };
}

function buildReed(partDef) {
  // Magnetic reed switch module ~28 x 12 mm (glass capsule + internal contacts)
  const group = new THREE.Group();
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(28, 1.8, 12),
    new THREE.MeshLambertMaterial({ color: 0x1e293b })
  );
  pcb.position.y = 0.9;
  group.add(pcb);

  const glass = new THREE.Mesh(
    new THREE.CylinderGeometry(2.1, 2.1, 14.5, 12),
    new THREE.MeshLambertMaterial({ color: 0xbaf0ff, transparent: true, opacity: 0.55 })
  );
  glass.rotation.z = Math.PI / 2;
  glass.position.set(-2.5, 4.2, 0);
  group.add(glass);

  const contactMat = new THREE.MeshLambertMaterial({ color: 0xd4a84f, emissive: 0x000000 });
  const bladeL = new THREE.Mesh(new THREE.BoxGeometry(6.2, 0.5, 0.8), contactMat);
  bladeL.position.set(-5.2, 4.4, 0);
  const bladeR = new THREE.Mesh(new THREE.BoxGeometry(6.2, 0.5, 0.8), contactMat);
  bladeR.position.set(0.2, 3.9, 0);
  group.add(bladeL, bladeR);

  const ledMat = new THREE.MeshLambertMaterial({ color: 0x451a03, emissive: 0xf59e0b, emissiveIntensity: 0.05 });
  const led = new THREE.Mesh(new THREE.BoxGeometry(2.0, 1.2, 1.4), ledMat);
  led.position.set(6.5, 2.4, -3.5);
  group.add(led);

  const anchors = {
    pin: [11.5, 4.8, -1.27],
    gnd: [11.5, 4.8, 1.27],
  };
  addPinHeaderStrip(group, anchors, 1.8);

  return {
    group,
    size: [28, 7, 12],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [28, 7, 12]),
    updateState(st) {
      const on = Boolean(st?.detected);
      bladeL.position.y = on ? 4.2 : 4.55;
      bladeR.position.y = on ? 4.15 : 3.85;
      ledMat.color.setHex(on ? 0xf59e0b : 0x451a03);
      ledMat.emissive.setHex(on ? 0xfbbf24 : 0x000000);
      ledMat.emissiveIntensity = on ? 1.8 : 0.05;
    },
  };
}

function buildLdr(partDef) {
  // LDR photoresistor module ~28 x 14 mm
  const group = new THREE.Group();
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(28, 1.8, 14),
    new THREE.MeshLambertMaterial({ color: 0x1d4ed8 })
  );
  pcb.position.y = 0.9;
  group.add(pcb);

  const disk = new THREE.Mesh(
    new THREE.CylinderGeometry(3.4, 3.4, 1.8, 14),
    new THREE.MeshLambertMaterial({ color: 0xd97706 })
  );
  disk.position.set(-9.5, 3.8, 0);
  const { tex } = makeLabelTexture("LDR", { bg: "#b45309", fg: "#fef3c7", w: 128, h: 128, fontSize: 44 });
  const diskTop = new THREE.Mesh(new THREE.CircleGeometry(3.1, 14), new THREE.MeshBasicMaterial({ map: tex }));
  diskTop.rotation.x = -Math.PI / 2;
  diskTop.position.set(-9.5, 4.76, 0);
  group.add(disk, diskTop);

  const trimpot = new THREE.Mesh(
    new THREE.BoxGeometry(6.8, 4.4, 6.8),
    new THREE.MeshLambertMaterial({ color: 0x2563eb })
  );
  trimpot.position.set(1.0, 4.0, 0);
  group.add(trimpot);

  const anchors = {
    vcc: [11.5, 4.8, -2.54],
    gnd: [11.5, 4.8, 0],
    pin: [11.5, 4.8, 2.54],
  };
  addPinHeaderStrip(group, anchors, 1.8);

  return {
    group,
    size: [28, 7, 14],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [28, 7, 14]),
    updateState() {},
  };
}

function buildSoil(partDef) {
  // Soil moisture 2-prong forked probe ~20 x 54 mm
  const group = new THREE.Group();
  const headPcb = new THREE.Mesh(
    new THREE.BoxGeometry(20, 1.8, 18),
    new THREE.MeshLambertMaterial({ color: 0x991b1b })
  );
  headPcb.position.set(0, 0.9, 16);
  group.add(headPcb);

  const prongMat = new THREE.MeshLambertMaterial({ color: 0xd4a84f });
  for (const px of [-5.2, 5.2]) {
    const prong = new THREE.Mesh(new THREE.BoxGeometry(4.6, 1.6, 36), prongMat);
    prong.position.set(px, 0.8, -9.5);
    group.add(prong);
  }

  const trimpot = new THREE.Mesh(
    new THREE.BoxGeometry(6.2, 4.2, 6.2),
    new THREE.MeshLambertMaterial({ color: 0x2563eb })
  );
  trimpot.position.set(0, 3.8, 13.5);
  group.add(trimpot);

  const anchors = {
    vcc: [-2.54, 4.8, 22.8],
    gnd: [0, 4.8, 22.8],
    pin: [2.54, 4.8, 22.8],
  };
  addPinHeaderStrip(group, anchors, 1.8);

  return {
    group,
    size: [20, 7, 54],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [20, 7, 54]),
    updateState() {},
  };
}

function buildMq2(partDef) {
  // MQ-2 gas sensor ~32 x 20 mm with metallic mesh cylinder
  const group = new THREE.Group();
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(32, 1.8, 20),
    new THREE.MeshLambertMaterial({ color: 0x1d4ed8 })
  );
  pcb.position.y = 0.9;
  group.add(pcb);

  const baseRing = new THREE.Mesh(
    new THREE.CylinderGeometry(9.0, 9.0, 3.0, 16),
    new THREE.MeshLambertMaterial({ color: 0x1e293b })
  );
  baseRing.position.set(-4.5, 3.3, 0);
  const meshCan = new THREE.Mesh(
    new THREE.CylinderGeometry(8.2, 8.2, 13.5, 16),
    new THREE.MeshLambertMaterial({ color: 0xcbd5e1 })
  );
  meshCan.position.set(-4.5, 11.4, 0);
  const topCap = new THREE.Mesh(
    new THREE.CylinderGeometry(7.2, 7.6, 1.2, 16),
    new THREE.MeshLambertMaterial({ color: 0x64748b })
  );
  topCap.position.set(-4.5, 18.6, 0);
  group.add(baseRing, meshCan, topCap);

  const pwrLed = new THREE.Mesh(
    new THREE.BoxGeometry(2.0, 1.2, 1.4),
    new THREE.MeshLambertMaterial({ color: 0xef4444, emissive: 0xef4444, emissiveIntensity: 0.7 })
  );
  pwrLed.position.set(8.5, 2.4, -5.5);
  group.add(pwrLed);

  const anchors = {
    vcc: [13.5, 4.8, -2.54],
    gnd: [13.5, 4.8, 0],
    pin: [13.5, 4.8, 2.54],
  };
  addPinHeaderStrip(group, anchors, 1.8);

  return {
    group,
    size: [32, 19.5, 20],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [32, 19.5, 20]),
    updateState() {},
  };
}

function buildRain(partDef) {
  // Raindrop sensor comb pad ~40 x 50 mm
  const group = new THREE.Group();
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(40, 1.8, 50),
    new THREE.MeshLambertMaterial({ color: 0x0f172a })
  );
  pcb.position.y = 0.9;
  group.add(pcb);

  const canvas = document.createElement("canvas");
  canvas.width = 256;
  canvas.height = 256;
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = "#111827";
  ctx.fillRect(0, 0, 256, 256);
  ctx.fillStyle = "#cbd5e1";
  ctx.fillRect(14, 14, 10, 228);
  ctx.fillRect(232, 14, 10, 228);
  for (let i = 0; i < 11; i++) {
    const y = 20 + i * 20;
    if (i % 2 === 0) ctx.fillRect(14, y, 204, 8);
    else ctx.fillRect(38, y, 204, 8);
  }
  const combTex = new THREE.CanvasTexture(canvas);
  combTex.colorSpace = THREE.SRGBColorSpace;
  const padFace = new THREE.Mesh(new THREE.PlaneGeometry(36, 40), new THREE.MeshBasicMaterial({ map: combTex }));
  padFace.rotation.x = -Math.PI / 2;
  padFace.position.set(0, 1.86, -3.5);
  group.add(padFace);

  const anchors = {
    vcc: [-2.54, 4.8, 22.5],
    gnd: [0, 4.8, 22.5],
    pin: [2.54, 4.8, 22.5],
  };
  addPinHeaderStrip(group, anchors, 1.8);

  return {
    group,
    size: [40, 6, 50],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [40, 6, 50]),
    updateState() {},
  };
}

function buildRelay(partDef) {
  // 1-channel 5V relay module ~43 x 20 mm (blue SRD cube + 3-way screw terminal + LED + contact indicator)
  const group = new THREE.Group();
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(43, 1.8, 20),
    new THREE.MeshLambertMaterial({ color: 0x15803d })
  );
  pcb.position.y = 0.9;
  group.add(pcb);

  // Iconic blue SRD-05VDC relay cube
  const cube = new THREE.Mesh(
    new THREE.BoxGeometry(19, 15.2, 15.5),
    new THREE.MeshLambertMaterial({ color: 0x1d6fd8 })
  );
  cube.position.set(1.5, 9.4, 0);
  group.add(cube);

  // Contact state indicator badge on top of relay cube
  const stateCanvas = document.createElement("canvas");
  stateCanvas.width = 160;
  stateCanvas.height = 120;
  const sCtx = stateCanvas.getContext("2d");
  const stateTex = new THREE.CanvasTexture(stateCanvas);
  stateTex.colorSpace = THREE.SRGBColorSpace;
  const drawContact = (closed) => {
    sCtx.fillStyle = "#1d6fd8";
    sCtx.fillRect(0, 0, 160, 120);
    sCtx.fillStyle = "#e0f2fe";
    sCtx.font = "700 22px ui-monospace, Consolas, monospace";
    sCtx.textAlign = "center";
    sCtx.fillText("RELAY 5V", 80, 30);
    sCtx.fillStyle = closed ? "#22c55e" : "#475569";
    sCtx.fillRect(18, 52, 124, 46);
    sCtx.fillStyle = closed ? "#052e16" : "#e2e8f0";
    sCtx.font = "700 26px ui-monospace, Consolas, monospace";
    sCtx.fillText(closed ? "CLOSED" : "OPEN", 80, 84);
    stateTex.needsUpdate = true;
  };
  drawContact(false);
  const topFace = new THREE.Mesh(new THREE.PlaneGeometry(17.5, 13.5), new THREE.MeshBasicMaterial({ map: stateTex }));
  topFace.rotation.x = -Math.PI / 2;
  topFace.position.set(1.5, 17.08, 0);
  group.add(topFace);

  // 3-pin green screw terminal (NO / COM / NC) on right side
  const term = new THREE.Mesh(
    new THREE.BoxGeometry(8.5, 10.2, 15.6),
    new THREE.MeshLambertMaterial({ color: 0x16a34a })
  );
  term.position.set(16.2, 6.9, 0);
  group.add(term);
  const screwMat = new THREE.MeshLambertMaterial({ color: 0xe2e8f0 });
  for (const sz of [-4.8, 0, 4.8]) {
    const sc = new THREE.Mesh(new THREE.CylinderGeometry(1.5, 1.5, 0.8, 10), screwMat);
    sc.position.set(16.2, 12.2, sz);
    group.add(sc);
  }

  // Relay active status LED (glows bright green/red when coil energized / closed)
  const ledMat = new THREE.MeshLambertMaterial({ color: 0x14532d, emissive: 0x22c55e, emissiveIntensity: 0.05 });
  const led = new THREE.Mesh(new THREE.CylinderGeometry(1.6, 1.6, 1.8, 10), ledMat);
  led.position.set(-12.5, 2.7, -5.8);
  group.add(led);

  const anchors = {
    vcc: [-19.0, 4.8, -2.54],
    gnd: [-19.0, 4.8, 0],
    pin: [-19.0, 4.8, 2.54],
  };
  addPinHeaderStrip(group, anchors, 1.8);

  let lastClosed = null;
  return {
    group,
    size: [43, 17.5, 20],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [43, 17.5, 20]),
    updateState(st) {
      const closed = Boolean(st?.closed);
      if (closed !== lastClosed) {
        lastClosed = closed;
        drawContact(closed);
      }
      ledMat.color.setHex(closed ? 0x22c55e : 0x14532d);
      ledMat.emissive.setHex(closed ? 0x4ade80 : 0x000000);
      ledMat.emissiveIntensity = closed ? 2.0 : 0.05;
    },
  };
}

function buildLcd2004(partDef, canvases) {
  // LCD 2004 I2C 98 x 60 mm — reuses #lcd-canvas directly via resizable CanvasTexture
  const group = new THREE.Group();
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(98, 1.8, 60),
    new THREE.MeshLambertMaterial({ color: 0x166534 })
  );
  pcb.position.y = 0.9;
  group.add(pcb);

  const bezel = new THREE.Mesh(
    new THREE.BoxGeometry(92, 8.8, 42),
    new THREE.MeshLambertMaterial({ color: 0x0f172a })
  );
  bezel.position.set(0, 6.2, 0);
  group.add(bezel);

  const srcCanvas = canvases?.lcd || document.getElementById("lcd-canvas");
  const { screenMat, syncTexture } = createResizableCanvasScreen(srcCanvas, 0x14532d);

  const screen = new THREE.Mesh(new THREE.PlaneGeometry(78, 26), screenMat);
  screen.rotation.x = -Math.PI / 2;
  screen.position.set(0, 10.68, 0);
  group.add(screen);

  const anchors = {
    gnd: [-46.5, 5.2, -3.81],
    vcc: [-46.5, 5.2, -1.27],
    sda: [-46.5, 5.2, 1.27],
    scl: [-46.5, 5.2, 3.81],
  };
  addPinHeaderStrip(group, anchors, 1.8);

  return {
    group,
    size: [98, 11.5, 60],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [98, 11.5, 60]),
    updateState() {
      syncTexture();
    },
  };
}

function buildDs1307(partDef) {
  // Tiny RTC DS1307 ~28 x 27 mm (coin cell + 32.768 kHz crystal + live clock label)
  const group = new THREE.Group();
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(28, 1.8, 27),
    new THREE.MeshLambertMaterial({ color: 0x1d4ed8 })
  );
  pcb.position.y = 0.9;
  group.add(pcb);

  const holder = new THREE.Mesh(
    new THREE.CylinderGeometry(9.0, 9.0, 3.8, 18),
    new THREE.MeshLambertMaterial({ color: 0x0f172a })
  );
  holder.position.set(3.2, 3.7, -2.0);
  const coin = new THREE.Mesh(
    new THREE.CylinderGeometry(7.8, 7.8, 4.1, 18),
    new THREE.MeshLambertMaterial({ color: 0xd1d5db })
  );
  coin.position.set(3.2, 3.8, -2.0);
  group.add(holder, coin);

  const xtal = new THREE.Mesh(
    new THREE.CylinderGeometry(1.1, 1.1, 6.2, 10),
    new THREE.MeshLambertMaterial({ color: 0xe2e8f0 })
  );
  xtal.rotation.x = Math.PI / 2;
  xtal.position.set(-10.2, 2.9, -4.0);
  group.add(xtal);

  const { tex, canvas, ctx } = makeLabelTexture("DS1307\n00:00:00", { bg: "#0f172a", fg: "#38bdf8", w: 224, h: 112, fontSize: 28 });
  const lbl = new THREE.Mesh(new THREE.PlaneGeometry(16, 7.5), new THREE.MeshBasicMaterial({ map: tex }));
  lbl.rotation.x = -Math.PI / 2;
  lbl.position.set(-4.5, 1.92, 6.2);
  group.add(lbl);

  const anchors = {
    vcc: [-3.81, 4.8, 11.2],
    gnd: [-1.27, 4.8, 11.2],
    sda: [1.27, 4.8, 11.2],
    scl: [3.81, 4.8, 11.2],
  };
  addPinHeaderStrip(group, anchors, 1.8);

  let lastTime = "";
  return {
    group,
    size: [28, 6.2, 27],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [28, 6.2, 27]),
    updateState(st) {
      const clockText = String(st?.clockText || "00:00:00");
      const timeOnly = clockText.includes(" ") ? clockText.split(" ")[1] : clockText;
      if (timeOnly === lastTime) return;
      lastTime = timeOnly;
      ctx.fillStyle = "#0f172a";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.fillStyle = "#94a3b8";
      ctx.font = "700 24px ui-monospace, Consolas, monospace";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText("DS1307", canvas.width / 2, 30);
      ctx.fillStyle = "#38bdf8";
      ctx.font = "700 34px ui-monospace, Consolas, monospace";
      ctx.fillText(timeOnly.slice(0, 10), canvas.width / 2, 76);
      tex.needsUpdate = true;
    },
  };
}

// =========================================================================
// Phase F6 (§21.6): 5 New Real-Simulated Parts (motor, stepper, sr595, encoder, keypad)
// =========================================================================

function buildMotor(partDef) {
  // L298N red PCB (43x43 mm) with finned aluminum heatsink + yellow DC TT gear motor with spinning shaft
  const group = new THREE.Group();

  // L298N red PCB on left (-X)
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(43, 1.8, 43),
    new THREE.MeshLambertMaterial({ color: 0xb91c1c })
  );
  pcb.position.set(-14, 0.9, 0);
  group.add(pcb);

  // Black aluminum heatsink base + 4 cooling fins
  const hsMat = new THREE.MeshLambertMaterial({ color: 0x1e293b });
  const hsBase = new THREE.Mesh(new THREE.BoxGeometry(16, 22, 11), hsMat);
  hsBase.position.set(-14, 12.8, -8.5);
  group.add(hsBase);
  for (let i = 0; i < 4; i++) {
    const fin = new THREE.Mesh(new THREE.BoxGeometry(16, 22, 1.6), hsMat);
    fin.position.set(-14, 12.8, -14.8 - i * 2.2);
    group.add(fin);
  }

  // L298N Multiwatt IC tucked in front of heatsink
  const ic = new THREE.Mesh(
    new THREE.BoxGeometry(17, 11, 4.5),
    new THREE.MeshLambertMaterial({ color: 0x0f172a })
  );
  ic.position.set(-14, 7.5, -1.5);
  group.add(ic);

  // Blue screw terminal blocks (OUT1/OUT2 + 12V/GND/5V)
  const termMat = new THREE.MeshLambertMaterial({ color: 0x2563eb });
  const termLeft = new THREE.Mesh(new THREE.BoxGeometry(7.5, 9.5, 11), termMat);
  termLeft.position.set(-31.5, 6.5, -1);
  const termRight = new THREE.Mesh(new THREE.BoxGeometry(7.5, 9.5, 11), termMat);
  termRight.position.set(3.5, 6.5, -1);
  group.add(termLeft, termRight);

  // Power LED on L298N
  const pwrLed = new THREE.Mesh(
    new THREE.CylinderGeometry(1.3, 1.3, 1.6, 10),
    new THREE.MeshLambertMaterial({ color: 0xef4444, emissive: 0xef4444, emissiveIntensity: 0.9 })
  );
  pwrLed.position.set(-28.5, 2.6, 12.5);
  group.add(pwrLed);

  // Live direction/duty status label on L298N PCB
  const badgeCanvas = document.createElement("canvas");
  badgeCanvas.width = 160;
  badgeCanvas.height = 80;
  const bCtx = badgeCanvas.getContext("2d");
  const badgeTex = new THREE.CanvasTexture(badgeCanvas);
  badgeTex.colorSpace = THREE.SRGBColorSpace;
  const drawMotorBadge = (dir, duty, brake) => {
    bCtx.fillStyle = "#111827";
    bCtx.fillRect(0, 0, 160, 80);
    bCtx.fillStyle = dir > 0 && duty > 0 && !brake ? "#22c55e" : dir < 0 && duty > 0 && !brake ? "#38bdf8" : brake ? "#ef4444" : "#64748b";
    bCtx.font = "700 24px ui-monospace, Consolas, monospace";
    bCtx.textAlign = "center";
    const lbl = dir > 0 && duty > 0 && !brake ? "FWD" : dir < 0 && duty > 0 && !brake ? "REV" : brake ? "BRAKE" : "STOP";
    bCtx.fillText(lbl, 80, 32);
    bCtx.fillStyle = "#f8fafc";
    bCtx.font = "700 20px ui-monospace, Consolas, monospace";
    bCtx.fillText(`PWM ${duty}`, 80, 62);
    badgeTex.needsUpdate = true;
  };
  drawMotorBadge(0, 0, false);
  const badgePlane = new THREE.Mesh(new THREE.PlaneGeometry(18, 9), new THREE.MeshBasicMaterial({ map: badgeTex }));
  badgePlane.rotation.x = -Math.PI / 2;
  badgePlane.position.set(-14, 1.9, 9.0);
  group.add(badgePlane);

  // Yellow TT DC Gear Motor on right (+X)
  const gearBox = new THREE.Mesh(
    new THREE.BoxGeometry(20, 22, 34),
    new THREE.MeshLambertMaterial({ color: 0xeab308 })
  );
  gearBox.position.set(20, 11, -3);
  const motorCan = new THREE.Mesh(
    new THREE.CylinderGeometry(8.5, 8.5, 16, 16),
    new THREE.MeshLambertMaterial({ color: 0xd1d5db })
  );
  motorCan.rotation.x = Math.PI / 2;
  motorCan.position.set(20, 11, 21);
  const endCap = new THREE.Mesh(
    new THREE.CylinderGeometry(8.2, 8.2, 2.4, 16),
    new THREE.MeshLambertMaterial({ color: 0x334155 })
  );
  endCap.rotation.x = Math.PI / 2;
  endCap.position.set(20, 11, 29.8);
  group.add(gearBox, motorCan, endCap);

  // Rotating output shaft + striped wheel hub protruding on +X side of gearbox
  const shaftGroup = new THREE.Group();
  shaftGroup.position.set(30.2, 11, -11);
  const shaft = new THREE.Mesh(
    new THREE.CylinderGeometry(2.6, 2.6, 8.5, 12),
    new THREE.MeshLambertMaterial({ color: 0xf8fafc })
  );
  shaft.rotation.z = Math.PI / 2;
  shaft.position.x = 3.6;
  const wheel = new THREE.Mesh(
    new THREE.CylinderGeometry(10.2, 10.2, 3.6, 20),
    new THREE.MeshLambertMaterial({ color: 0x0f172a })
  );
  wheel.rotation.z = Math.PI / 2;
  wheel.position.x = 7.4;
  const spoke = new THREE.Mesh(
    new THREE.BoxGeometry(4.0, 17.6, 2.8),
    new THREE.MeshLambertMaterial({ color: 0xfacc15 })
  );
  spoke.position.x = 7.5;
  const pointer = new THREE.Mesh(
    new THREE.BoxGeometry(4.2, 8.2, 3.2),
    new THREE.MeshLambertMaterial({ color: 0xef4444 })
  );
  pointer.position.set(7.6, 4.6, 0);
  shaftGroup.add(shaft, wheel, spoke, pointer);
  group.add(shaftGroup);

  const anchors = {
    vcc: [-24.16, 5.0, 19.2],
    gnd: [-21.62, 5.0, 19.2],
    en: [-19.08, 5.0, 19.2],
    in1: [-16.54, 5.0, 19.2],
    in2: [-14.0, 5.0, 19.2],
  };
  addPinHeaderStrip(group, anchors, 1.8);

  let lastSig = "";
  return {
    group,
    shaftGroup,
    size: [74, 26, 46],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [74, 26, 46]),
    setShaftAngleRad(rad) {
      shaftGroup.rotation.x = Number(rad) || 0;
    },
    updateState(st) {
      const dir = Number(st?.dir) || 0;
      const duty = Math.max(0, Math.min(255, Math.round(Number(st?.duty) || 0)));
      const brake = Boolean(st?.brake);
      const sig = `${dir}:${duty}:${brake}`;
      if (sig !== lastSig) {
        lastSig = sig;
        drawMotorBadge(dir, duty, brake);
      }
      if (Number.isFinite(Number(st?.angleRad))) {
        shaftGroup.rotation.x = Number(st.angleRad);
      }
    },
  };
}

function buildStepper(partDef) {
  // ULN2003 blue driver board (32x35 mm, 4 phase LEDs A..D) + 28BYJ-48 silver stepper motor with top pointer
  const group = new THREE.Group();

  // Blue ULN2003 driver PCB on left (-X)
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(32, 1.8, 35),
    new THREE.MeshLambertMaterial({ color: 0x1d4ed8 })
  );
  pcb.position.set(-16, 0.9, 0);
  group.add(pcb);

  // ULN2003 DIP-16 IC
  const ic = new THREE.Mesh(
    new THREE.BoxGeometry(10, 4.2, 19),
    new THREE.MeshLambertMaterial({ color: 0x0f172a })
  );
  ic.position.set(-18, 3.8, -1.5);
  group.add(ic);

  // White 5-pin JST motor connector on ULN2003
  const jst = new THREE.Mesh(
    new THREE.BoxGeometry(6.5, 5.6, 13.5),
    new THREE.MeshLambertMaterial({ color: 0xf8fafc })
  );
  jst.position.set(-5.5, 4.6, -2.5);
  group.add(jst);

  // 4 distinct phase LEDs (A/IN1, B/IN2, C/IN3, D/IN4) along top of ULN2003 PCB
  const phaseMats = [];
  for (let p = 0; p < 4; p++) {
    const mat = new THREE.MeshLambertMaterial({
      color: 0x450a0a,
      emissive: 0xef4444,
      emissiveIntensity: 0.05,
    });
    const led = new THREE.Mesh(new THREE.CylinderGeometry(1.4, 1.4, 2.0, 10), mat);
    led.position.set(-25.5 + p * 5.2, 2.8, -13.2);
    group.add(led);
    phaseMats.push(mat);
  }

  // Silver cylindrical 28BYJ-48 stepper motor on right (+X)
  const body = new THREE.Mesh(
    new THREE.CylinderGeometry(14, 14, 19, 24),
    new THREE.MeshLambertMaterial({ color: 0xcbd5e1 })
  );
  body.position.set(17, 9.5, 0);
  const ears = new THREE.Mesh(
    new THREE.BoxGeometry(35, 1.4, 7.2),
    new THREE.MeshLambertMaterial({ color: 0x94a3b8 })
  );
  ears.position.set(17, 17.5, 0);
  const blueCap = new THREE.Mesh(
    new THREE.BoxGeometry(15, 16, 6.5),
    new THREE.MeshLambertMaterial({ color: 0x2563eb })
  );
  blueCap.position.set(17, 9.0, -13.5);
  group.add(body, ears, blueCap);

  // Rotating output shaft + crisp pointer flag on top of 28BYJ-48
  const shaftGroup = new THREE.Group();
  shaftGroup.position.set(17, 19.2, 4.5);
  const shaft = new THREE.Mesh(
    new THREE.CylinderGeometry(2.5, 2.5, 6.2, 14),
    new THREE.MeshLambertMaterial({ color: 0xd4a84f })
  );
  shaft.position.y = 3.1;
  const hub = new THREE.Mesh(
    new THREE.CylinderGeometry(4.2, 4.2, 2.2, 14),
    new THREE.MeshLambertMaterial({ color: 0xf8fafc })
  );
  hub.position.y = 5.6;
  const arrow = new THREE.Mesh(
    new THREE.BoxGeometry(3.2, 2.0, 12.5),
    new THREE.MeshLambertMaterial({ color: 0x38bdf8 })
  );
  arrow.position.set(0, 5.6, -5.8);
  const tip = new THREE.Mesh(
    new THREE.BoxGeometry(4.6, 2.2, 3.4),
    new THREE.MeshLambertMaterial({ color: 0xef4444 })
  );
  tip.position.set(0, 5.7, -11.4);
  shaftGroup.add(shaft, hub, arrow, tip);
  group.add(shaftGroup);

  const anchors = {
    vcc: [-26.5, 5.0, 15.0],
    gnd: [-23.96, 5.0, 15.0],
    in1: [-18.88, 5.0, 15.0],
    in2: [-16.34, 5.0, 15.0],
    in3: [-13.8, 5.0, 15.0],
    in4: [-11.26, 5.0, 15.0],
  };
  addPinHeaderStrip(group, anchors, 1.8);

  const HALF_SEQ = [0x1, 0x3, 0x2, 0x6, 0x4, 0xc, 0x8, 0x9];
  const applyStepper = (deg, pos) => {
    shaftGroup.rotation.y = -THREE.MathUtils.degToRad(Number(deg) || 0);
    const pInt = Math.round(Number(pos) || 0);
    const mask = pInt === 0 && Math.abs(Number(deg) || 0) < 0.01 ? 0 : HALF_SEQ[((pInt % 8) + 8) % 8];
    for (let i = 0; i < 4; i++) {
      const on = Boolean((mask >> i) & 1);
      phaseMats[i].color.setHex(on ? 0xef4444 : 0x450a0a);
      phaseMats[i].emissive.setHex(on ? 0xff4444 : 0x000000);
      phaseMats[i].emissiveIntensity = on ? 2.1 : 0.05;
    }
  };

  return {
    group,
    shaftGroup,
    size: [68, 26, 36],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [68, 26, 36]),
    setStepperDeg(deg, pos = 0) {
      applyStepper(deg, pos);
    },
    updateState(st) {
      applyStepper(st?.deg || 0, st?.pos || 0);
    },
  };
}

function buildSr595(partDef) {
  // 74HC595 DIP-16 shift register + 8 LED bar Q0..Q7 (~56 x 24 mm)
  const group = new THREE.Group();
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(56, 1.8, 24),
    new THREE.MeshLambertMaterial({ color: 0x065f46 })
  );
  pcb.position.y = 0.9;
  group.add(pcb);

  // DIP-16 74HC595 IC
  const ic = new THREE.Mesh(
    new THREE.BoxGeometry(19.5, 3.8, 7.5),
    new THREE.MeshLambertMaterial({ color: 0x0f172a })
  );
  ic.position.set(0, 3.7, 2.5);
  group.add(ic);
  const { tex: icTex } = makeLabelTexture("74HC595", { bg: "#0f172a", fg: "#cbd5e1", w: 192, h: 64, fontSize: 32 });
  const icLbl = new THREE.Mesh(new THREE.PlaneGeometry(17.5, 5.5), new THREE.MeshBasicMaterial({ map: icTex }));
  icLbl.rotation.x = -Math.PI / 2;
  icLbl.position.set(0, 5.65, 2.5);
  group.add(icLbl);

  // 8 LEDs Q0..Q7 across back row (-Z)
  const ledMats = [];
  for (let b = 0; b < 8; b++) {
    const x = -22.75 + b * 6.5;
    const mat = new THREE.MeshLambertMaterial({
      color: 0x14532d,
      emissive: 0x22c55e,
      emissiveIntensity: 0.05,
    });
    const dome = new THREE.Mesh(new THREE.SphereGeometry(2.1, 12, 10), mat);
    dome.position.set(x, 3.6, -6.8);
    const rim = new THREE.Mesh(
      new THREE.CylinderGeometry(2.2, 2.4, 1.6, 12),
      new THREE.MeshLambertMaterial({ color: 0x1e293b })
    );
    rim.position.set(x, 2.4, -6.8);
    group.add(rim, dome);
    ledMats.push(mat);
  }

  // Q0..Q7 silkscreen strip
  const { tex: qTex } = makeLabelTexture("Q0 Q1 Q2 Q3 Q4 Q5 Q6 Q7", {
    bg: "#065f46",
    fg: "#ecfdf5",
    w: 512,
    h: 48,
    fontSize: 24,
  });
  const qStrip = new THREE.Mesh(new THREE.PlaneGeometry(52, 3.8), new THREE.MeshBasicMaterial({ map: qTex }));
  qStrip.rotation.x = -Math.PI / 2;
  qStrip.position.set(0, 1.88, -10.4);
  group.add(qStrip);

  const anchors = {
    vcc: [-5.08, 5.0, 9.8],
    gnd: [-2.54, 5.0, 9.8],
    ds: [0, 5.0, 9.8],
    shcp: [2.54, 5.0, 9.8],
    stcp: [5.08, 5.0, 9.8],
  };
  addPinHeaderStrip(group, anchors, 1.8);

  return {
    group,
    size: [56, 8, 24],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [56, 8, 24]),
    updateState(st) {
      const q = (Math.round(Number(st?.q) || 0) & 0xff) >>> 0;
      for (let b = 0; b < 8; b++) {
        const on = Boolean((q >> b) & 1);
        ledMats[b].color.setHex(on ? 0x22c55e : 0x14532d);
        ledMats[b].emissive.setHex(on ? 0x4ade80 : 0x000000);
        ledMats[b].emissiveIntensity = on ? 2.2 : 0.05;
      }
    },
  };
}

function buildEncoder(partDef) {
  // KY-040 rotary encoder module (~31 x 19 mm) with interactive rotatable + clickable knob
  const group = new THREE.Group();
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(31, 1.8, 19),
    new THREE.MeshLambertMaterial({ color: 0x1e293b })
  );
  pcb.position.y = 0.9;
  group.add(pcb);

  // Silver EC11 encoder housing + brass collar
  const housing = new THREE.Mesh(
    new THREE.BoxGeometry(12.2, 6.5, 12.2),
    new THREE.MeshLambertMaterial({ color: 0x94a3b8 })
  );
  housing.position.set(-2.5, 5.0, -1.0);
  const collar = new THREE.Mesh(
    new THREE.CylinderGeometry(3.6, 3.6, 4.2, 14),
    new THREE.MeshLambertMaterial({ color: 0xd4a84f })
  );
  collar.position.set(-2.5, 10.2, -1.0);
  group.add(housing, collar);

  // Rotatable + pressable cylindrical knob
  const knobGroup = new THREE.Group();
  const KNOB_BASE_Y = 12.2;
  knobGroup.position.set(-2.5, KNOB_BASE_Y, -1.0);

  const knobMat = new THREE.MeshLambertMaterial({ color: 0x0f172a });
  const knobCyl = new THREE.Mesh(new THREE.CylinderGeometry(7.2, 7.6, 12.5, 20), knobMat);
  knobCyl.position.y = 6.25;
  const knobCap = new THREE.Mesh(
    new THREE.CylinderGeometry(6.8, 7.1, 0.8, 20),
    new THREE.MeshLambertMaterial({ color: 0x334155 })
  );
  knobCap.position.y = 12.6;
  const stripe = new THREE.Mesh(
    new THREE.BoxGeometry(1.8, 1.1, 6.6),
    new THREE.MeshLambertMaterial({ color: 0xf8fafc })
  );
  stripe.position.set(0, 12.9, -2.5);
  knobGroup.add(knobCyl, knobCap, stripe);
  group.add(knobGroup);

  // Invisible hit cylinder covering knob for wheel/drag/click interaction
  const knobHitMesh = new THREE.Mesh(
    new THREE.CylinderGeometry(8.6, 8.6, 14.5, 14),
    new THREE.MeshBasicMaterial({ visible: false })
  );
  knobHitMesh.position.set(0, 7.0, 0);
  knobGroup.add(knobHitMesh);

  const anchors = {
    clk: [12.5, 5.0, -5.08],
    dt: [12.5, 5.0, -2.54],
    sw: [12.5, 5.0, 0],
    vcc: [12.5, 5.0, 2.54],
    gnd: [12.5, 5.0, 5.08],
  };
  addPinHeaderStrip(group, anchors, 1.8);

  return {
    group,
    knobGroup,
    knobHitMesh,
    interactiveMeshes: [{ mesh: knobHitMesh, subKind: "encoderKnob" }],
    size: [31, 26, 19],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [31, 26, 19]),
    updateState(st) {
      const count = Number(st?.count) || 0;
      const sw = Boolean(st?.sw);
      knobGroup.rotation.y = -THREE.MathUtils.degToRad(count * 18);
      knobGroup.position.y = sw ? KNOB_BASE_Y - 1.5 : KNOB_BASE_Y;
      knobMat.color.setHex(sw ? 0x1d4ed8 : 0x0f172a);
    },
  };
}

function buildKeypad(partDef) {
  // 4x4 membrane keypad (~69 x 77 mm + front pin ribbon tab) with 16 clickable 3D keys
  const group = new THREE.Group();

  const pad = new THREE.Mesh(
    new THREE.BoxGeometry(69, 2.4, 77),
    new THREE.MeshLambertMaterial({ color: 0x111827 })
  );
  pad.position.set(0, 1.2, -3.0);
  group.add(pad);

  // Inner border bezel
  const inner = new THREE.Mesh(
    new THREE.BoxGeometry(63, 0.6, 69),
    new THREE.MeshLambertMaterial({ color: 0x1f2937 })
  );
  inner.position.set(0, 2.6, -3.0);
  group.add(inner);

  // Ribbon cable stub at front (+Z) for the 8 pins (r1..r4, c1..c4)
  const ribbon = new THREE.Mesh(
    new THREE.BoxGeometry(30, 1.2, 10),
    new THREE.MeshLambertMaterial({ color: 0x334155 })
  );
  ribbon.position.set(0, 0.8, 39.5);
  group.add(ribbon);

  const LAYOUT = [
    ["1", "2", "3", "A"],
    ["4", "5", "6", "B"],
    ["7", "8", "9", "C"],
    ["*", "0", "#", "D"],
  ];
  const interactiveMeshes = [];
  const keyMeshes = new Map();
  const BASE_Y = 3.6;

  for (let r = 0; r < 4; r++) {
    for (let c = 0; c < 4; c++) {
      const key = LAYOUT[r][c];
      const isAlpha = /[A-D]/.test(key);
      const isSym = key === "*" || key === "#";
      const bgHex = isAlpha ? "#b91c1c" : isSym ? "#475569" : "#1d4ed8";
      const baseColor = isAlpha ? 0xb91c1c : isSym ? 0x475569 : 0x1d4ed8;
      const { tex } = makeLabelTexture(key, { bg: bgHex, fg: "#ffffff", w: 96, h: 96, fontSize: 56 });

      const sideMat = new THREE.MeshLambertMaterial({ color: baseColor });
      const topMat = new THREE.MeshBasicMaterial({ map: tex });
      const mats = [sideMat, sideMat, topMat, sideMat, sideMat, sideMat];

      const keyMesh = new THREE.Mesh(new THREE.BoxGeometry(12.8, 1.8, 13.6), mats);
      const kx = -22.5 + c * 15.0;
      const kz = -26.5 + r * 15.6;
      keyMesh.position.set(kx, BASE_Y, kz);
      group.add(keyMesh);

      interactiveMeshes.push({ mesh: keyMesh, subKind: "keypadKey", key });
      keyMeshes.set(key, { mesh: keyMesh, sideMat, topMat, baseY: BASE_Y, baseColor });
    }
  }

  // 8-pin header along front ribbon (3.2 mm pitch for crisp 3D pin clicking)
  const roles = ["r1", "r2", "r3", "r4", "c1", "c2", "c3", "c4"];
  const anchors = {};
  for (let i = 0; i < roles.length; i++) {
    anchors[roles[i]] = [-11.2 + i * 3.2, 5.0, 41.5];
  }
  addPinHeaderStrip(group, anchors, 1.4);

  return {
    group,
    interactiveMeshes,
    keyMeshes,
    size: [69, 6, 86],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [69, 6, 86]),
    updateState(st) {
      const held = new Set(Array.isArray(st?.heldKeys) ? st.heldKeys : []);
      for (const [k, entry] of keyMeshes.entries()) {
        const down = held.has(k);
        entry.mesh.position.y = down ? entry.baseY - 0.85 : entry.baseY;
        entry.sideMat.color.setHex(down ? 0x38bdf8 : entry.baseColor);
        entry.topMat.color.setHex(down ? 0x7dd3fc : 0xffffff);
      }
    },
  };
}

export const PARTS3D_REGISTRY = {
  led: buildLed,
  button: buildButton,
  pot: buildPot,
  servo: buildServo,
  hx711: buildHx711,
  buzzer: buildBuzzer,
  seg7: buildSeg7,
  dht: buildDht,
  hcsr04: buildHcsr04,
  rgb: buildRgb,
  oled: buildOled,
  lm75: buildLm75,
  lcd1602: buildLcd1602,
  ds3231: buildDs3231,
  // Phase F5 Batch 1
  pir: buildPir,
  line: buildLineSensor,
  obstacle: buildObstacle,
  reed: buildReed,
  ldr: buildLdr,
  soil: buildSoil,
  mq2: buildMq2,
  rain: buildRain,
  relay: buildRelay,
  lcd2004: buildLcd2004,
  ds1307: buildDs1307,
  // Phase F6 Batch 2
  motor: buildMotor,
  stepper: buildStepper,
  sr595: buildSr595,
  encoder: buildEncoder,
  keypad: buildKeypad,
  // Phase G3
  can_xcvr: buildCanTransceiver,
  // Phase P1 (§31.7)
  limit_switch: buildLimitSwitch,
  hall_a3144: buildHallA3144,
  vibration_sw420: buildVibrationSw420,
  tilt: buildTilt,
  joystick: buildJoystick,
  // Phase P2a (§32.7)
  bme280: buildBme280,
  bh1750: buildBh1750,
  // Phase P2b (§33)
  ads1115: buildAds1115,
  ina219: buildIna219,
  mcp23017: buildMcp23017,
  pca9685: buildPca9685,
  // Phase P3 (§35.6)
  ds18b20: buildDs18b20,
  ws2812: buildWs2812,
  // Phase P4.0 (§42.8)
  max7219: buildMax7219,
  mcp3008: buildMcp3008,
};

/* ========================================================================= */
/* Phase P1 (§31.7): 5 New GPIO/ADC Parts                                    */
/* ========================================================================= */

function buildLimitSwitch(partDef) {
  // Microswitch with separate hinged lever (~26 x 13 x 10 mm)
  const group = new THREE.Group();

  const bodyMat = new THREE.MeshLambertMaterial({ color: 0x1e293b });
  const body = new THREE.Mesh(new THREE.BoxGeometry(20, 8.2, 9.6), bodyMat);
  body.position.set(-1.5, 4.1, 0);
  group.add(body);

  // Mounting hole rings on switch body
  const holeMat = new THREE.MeshLambertMaterial({ color: 0x64748b });
  for (const hx of [-7.0, 3.8]) {
    const ring = new THREE.Mesh(new THREE.CylinderGeometry(1.4, 1.4, 9.8, 12), holeMat);
    ring.rotation.x = Math.PI / 2;
    ring.position.set(hx, 3.2, 0);
    group.add(ring);
  }

  // Red actuator plunger underneath the lever
  const plungerMat = new THREE.MeshLambertMaterial({ color: 0xef4444, emissive: 0x000000 });
  const plunger = new THREE.Mesh(new THREE.BoxGeometry(3.2, 2.2, 3.2), plungerMat);
  plunger.position.set(1.5, 8.9, 0);
  group.add(plunger);

  // Separate hinged metal lever + roller tip (interactive sub-mesh)
  const leverPivot = new THREE.Group();
  leverPivot.position.set(-8.8, 8.6, 0);
  const leverMat = new THREE.MeshLambertMaterial({ color: 0xcbd5e1 });
  const blade = new THREE.Mesh(new THREE.BoxGeometry(17.5, 0.7, 4.4), leverMat);
  blade.position.set(8.6, 0.6, 0);
  const roller = new THREE.Mesh(
    new THREE.CylinderGeometry(1.7, 1.7, 4.6, 12),
    new THREE.MeshLambertMaterial({ color: 0x94a3b8 })
  );
  roller.rotation.x = Math.PI / 2;
  roller.position.set(17.2, 1.3, 0);
  const leverHitMesh = new THREE.Mesh(
    new THREE.BoxGeometry(19.5, 4.4, 7.6),
    new THREE.MeshBasicMaterial({ visible: false })
  );
  leverHitMesh.position.set(9.2, 1.6, 0);
  leverPivot.add(blade, roller, leverHitMesh);
  leverPivot.rotation.z = 0.14;
  group.add(leverPivot);

  const anchors = {
    pin: [11.0, 4.8, -1.8],
    gnd: [11.0, 4.8, 1.8],
  };
  addPinHeaderStrip(group, anchors, 1.8);

  let active = false;
  return {
    group,
    size: [26, 13, 10],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [26, 13, 10]),
    partAnchors: { lever: leverHitMesh, base: body },
    interactiveMeshes: [{ mesh: leverHitMesh, subKind: "limitLever", partName: "lever" }],
    updateState(st) {
      active = Boolean(st?.detected);
      leverPivot.rotation.z = active ? -0.16 : 0.14;
      plunger.position.y = active ? 8.1 : 8.9;
      plungerMat.emissive.setHex(active ? 0xef4444 : 0x000000);
      plungerMat.emissiveIntensity = active ? 0.8 : 0;
    },
    getVisualState() {
      return { active };
    },
  };
}

function buildHallA3144(partDef) {
  // KY-003 A3144 Hall sensor module (~26 x 11 x 15 mm)
  const group = new THREE.Group();
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(26, 1.8, 15),
    new THREE.MeshLambertMaterial({ color: 0x0f172a })
  );
  pcb.position.y = 0.9;
  group.add(pcb);

  // Pull-up resistor SMD
  const res = new THREE.Mesh(
    new THREE.BoxGeometry(3.2, 1.0, 1.8),
    new THREE.MeshLambertMaterial({ color: 0x334155 })
  );
  res.position.set(2.5, 2.3, 3.6);
  group.add(res);

  // Status LED
  const ledMat = new THREE.MeshLambertMaterial({ color: 0x064e3b, emissive: 0x10b981, emissiveIntensity: 0.05 });
  const led = new THREE.Mesh(new THREE.BoxGeometry(2.2, 1.2, 1.6), ledMat);
  led.position.set(2.5, 2.4, -3.6);
  group.add(led);

  // Upright TO-92 A3144 Hall element (interactive sensor zone)
  const sensorGroup = new THREE.Group();
  sensorGroup.position.set(-6.5, 1.8, 0);
  const legMat = new THREE.MeshLambertMaterial({ color: 0x94a3b8 });
  for (const lz of [-1.27, 0, 1.27]) {
    const leg = new THREE.Mesh(new THREE.CylinderGeometry(0.28, 0.28, 3.4, 8), legMat);
    leg.position.set(0, 1.7, lz);
    sensorGroup.add(leg);
  }
  const hallMat = new THREE.MeshLambertMaterial({ color: 0x1e293b, emissive: 0x000000 });
  const hallBody = new THREE.Mesh(new THREE.BoxGeometry(3.4, 4.8, 4.6), hallMat);
  hallBody.position.set(0, 5.4, 0);
  const sensorHitMesh = new THREE.Mesh(
    new THREE.BoxGeometry(8.5, 9.2, 8.8),
    new THREE.MeshBasicMaterial({ visible: false })
  );
  sensorHitMesh.position.set(0, 4.6, 0);
  sensorGroup.add(hallBody, sensorHitMesh);
  group.add(sensorGroup);

  const anchors = {
    pin: [10.5, 4.8, -2.54],
    vcc: [10.5, 4.8, 0],
    gnd: [10.5, 4.8, 2.54],
  };
  addPinHeaderStrip(group, anchors, 1.8);

  let active = false;
  return {
    group,
    size: [26, 11, 15],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [26, 11, 15]),
    partAnchors: { sensor: sensorHitMesh, base: pcb },
    interactiveMeshes: [{ mesh: sensorHitMesh, subKind: "p1Sensor", partName: "sensor" }],
    updateState(st) {
      active = Boolean(st?.detected);
      ledMat.color.setHex(active ? 0x34d399 : 0x064e3b);
      ledMat.emissive.setHex(active ? 0x10b981 : 0x000000);
      ledMat.emissiveIntensity = active ? 1.8 : 0.05;
      hallMat.emissive.setHex(active ? 0x38bdf8 : 0x000000);
      hallMat.emissiveIntensity = active ? 0.55 : 0;
    },
    getVisualState() {
      return { active };
    },
  };
}

function buildVibrationSw420(partDef) {
  // SW-420 vibration sensor module (~32 x 11 x 14 mm)
  const group = new THREE.Group();
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(32, 1.8, 14),
    new THREE.MeshLambertMaterial({ color: 0x1d4ed8 })
  );
  pcb.position.y = 0.9;
  group.add(pcb);

  // LM393 comparator + blue trimpot
  const ic = new THREE.Mesh(
    new THREE.BoxGeometry(5.2, 1.6, 4.2),
    new THREE.MeshLambertMaterial({ color: 0x111827 })
  );
  ic.position.set(1.5, 2.6, 2.6);
  const pot = new THREE.Mesh(
    new THREE.BoxGeometry(6.2, 5.2, 6.2),
    new THREE.MeshLambertMaterial({ color: 0x0284c7 })
  );
  pot.position.set(1.2, 4.4, -2.8);
  const screw = new THREE.Mesh(
    new THREE.CylinderGeometry(1.6, 1.6, 0.6, 10),
    new THREE.MeshLambertMaterial({ color: 0xfacc15 })
  );
  screw.position.set(1.2, 7.1, -2.8);
  group.add(ic, pot, screw);

  // Status LED
  const ledMat = new THREE.MeshLambertMaterial({ color: 0x451a03, emissive: 0xf59e0b, emissiveIntensity: 0.05 });
  const led = new THREE.Mesh(new THREE.BoxGeometry(2.2, 1.2, 1.6), ledMat);
  led.position.set(7.5, 2.4, -3.5);
  group.add(led);

  // Blue cylindrical SW-420 vibration tube (interactive hold sensor zone)
  const sensorGroup = new THREE.Group();
  const BASE_X = -8.5;
  sensorGroup.position.set(BASE_X, 4.4, 0);
  const tubeMat = new THREE.MeshLambertMaterial({ color: 0x2563eb, emissive: 0x000000 });
  const tube = new THREE.Mesh(new THREE.CylinderGeometry(2.4, 2.4, 11.5, 14), tubeMat);
  tube.rotation.z = Math.PI / 2;
  const endCap = new THREE.Mesh(
    new THREE.CylinderGeometry(2.5, 2.5, 1.6, 14),
    new THREE.MeshLambertMaterial({ color: 0xd4a84f })
  );
  endCap.rotation.z = Math.PI / 2;
  endCap.position.x = -5.4;
  const sensorHitMesh = new THREE.Mesh(
    new THREE.BoxGeometry(14.0, 7.8, 8.2),
    new THREE.MeshBasicMaterial({ visible: false })
  );
  sensorGroup.add(tube, endCap, sensorHitMesh);
  group.add(sensorGroup);

  const anchors = {
    pin: [13.5, 4.8, -2.54],
    vcc: [13.5, 4.8, 0],
    gnd: [13.5, 4.8, 2.54],
  };
  addPinHeaderStrip(group, anchors, 1.8);

  let active = false;
  return {
    group,
    size: [32, 11, 14],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [32, 11, 14]),
    partAnchors: { sensor: sensorHitMesh, base: pcb },
    interactiveMeshes: [{ mesh: sensorHitMesh, subKind: "p1Sensor", partName: "sensor" }],
    updateState(st) {
      active = Boolean(st?.detected);
      sensorGroup.position.x = active ? BASE_X + 0.9 : BASE_X;
      sensorGroup.rotation.z = active ? 0.08 : 0;
      tubeMat.emissive.setHex(active ? 0xf59e0b : 0x000000);
      tubeMat.emissiveIntensity = active ? 0.6 : 0;
      ledMat.color.setHex(active ? 0xfbbf24 : 0x451a03);
      ledMat.emissive.setHex(active ? 0xf59e0b : 0x000000);
      ledMat.emissiveIntensity = active ? 1.8 : 0.05;
    },
    getVisualState() {
      return { active };
    },
  };
}

function buildTilt(partDef) {
  // SW-520D tilt sensor module (~26 x 18 x 12 mm)
  // §31.7: Only the sensor tube tilts 45 deg around an internal hinge; PCB base & pins stay stationary!
  const group = new THREE.Group();
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(26, 1.8, 12),
    new THREE.MeshLambertMaterial({ color: 0x1e293b })
  );
  pcb.position.y = 0.9;
  group.add(pcb);

  // Fixed hinge bracket on PCB
  const bracket = new THREE.Mesh(
    new THREE.BoxGeometry(4.2, 2.8, 4.8),
    new THREE.MeshLambertMaterial({ color: 0x94a3b8 })
  );
  bracket.position.set(-2.5, 3.0, 0);
  group.add(bracket);

  // Status LED on PCB
  const ledMat = new THREE.MeshLambertMaterial({ color: 0x3b0764, emissive: 0xa855f7, emissiveIntensity: 0.05 });
  const led = new THREE.Mesh(new THREE.BoxGeometry(2.0, 1.2, 1.6), ledMat);
  led.position.set(5.0, 2.4, -3.2);
  group.add(led);

  // Internal hinge pivot holding ONLY the SW-520D metal tube
  const tiltPivot = new THREE.Group();
  tiltPivot.position.set(-2.5, 4.0, 0);
  const tubeMat = new THREE.MeshLambertMaterial({ color: 0xd4a84f, emissive: 0x000000 });
  const tube = new THREE.Mesh(new THREE.CylinderGeometry(2.6, 2.6, 11.8, 16), tubeMat);
  tube.position.set(0, 6.2, 0);
  const capTop = new THREE.Mesh(
    new THREE.CylinderGeometry(2.7, 2.7, 1.4, 16),
    new THREE.MeshLambertMaterial({ color: 0x0f172a })
  );
  capTop.position.set(0, 12.2, 0);
  const sensorHitMesh = new THREE.Mesh(
    new THREE.CylinderGeometry(4.6, 4.6, 13.5, 12),
    new THREE.MeshBasicMaterial({ visible: false })
  );
  sensorHitMesh.position.set(0, 6.8, 0);
  tiltPivot.add(tube, capTop, sensorHitMesh);
  group.add(tiltPivot);

  const anchors = {
    pin: [10.5, 4.8, -1.27],
    gnd: [10.5, 4.8, 1.27],
  };
  addPinHeaderStrip(group, anchors, 1.8);

  let active = false;
  let curTiltDeg = 0;
  return {
    group,
    size: [26, 18, 12],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [26, 18, 12]),
    partAnchors: { sensor: sensorHitMesh, base: pcb },
    interactiveMeshes: [{ mesh: sensorHitMesh, subKind: "p1Sensor", partName: "sensor" }],
    updateState(st) {
      active = Boolean(st?.detected);
      curTiltDeg = active ? 45 : 0;
      tiltPivot.rotation.z = THREE.MathUtils.degToRad(curTiltDeg);
      tubeMat.emissive.setHex(active ? 0xf59e0b : 0x000000);
      tubeMat.emissiveIntensity = active ? 0.45 : 0;
      ledMat.color.setHex(active ? 0xc084fc : 0x3b0764);
      ledMat.emissive.setHex(active ? 0xa855f7 : 0x000000);
      ledMat.emissiveIntensity = active ? 1.8 : 0.05;
    },
    getTiltDeg() {
      return curTiltDeg;
    },
    getVisualState() {
      return { active };
    },
  };
}

function buildJoystick(partDef) {
  // KY-023 2-axis thumbstick module (~34 x 28 x 26 mm)
  const group = new THREE.Group();
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(34, 1.8, 26),
    new THREE.MeshLambertMaterial({ color: 0x111827 })
  );
  pcb.position.y = 0.9;
  group.add(pcb);

  // Corner brass mounting holes
  const ringMat = new THREE.MeshLambertMaterial({ color: 0xd4a84f });
  for (const [mx, mz] of [[-14, -10], [14, -10], [-14, 10], [14, 10]]) {
    const hole = new THREE.Mesh(new THREE.CylinderGeometry(1.6, 1.6, 2.0, 12), ringMat);
    hole.position.set(mx, 0.95, mz);
    group.add(hole);
  }

  // Gimbal housing + 2 side potentiometers
  const gimbal = new THREE.Mesh(
    new THREE.BoxGeometry(16, 9.5, 16),
    new THREE.MeshLambertMaterial({ color: 0x64748b })
  );
  gimbal.position.set(-3.0, 6.4, 0);
  const potMat = new THREE.MeshLambertMaterial({ color: 0x16a34a });
  const potX = new THREE.Mesh(new THREE.BoxGeometry(11, 7.2, 2.6), potMat);
  potX.position.set(-3.0, 5.8, 9.2);
  const potY = new THREE.Mesh(new THREE.BoxGeometry(2.6, 7.2, 11), potMat);
  potY.position.set(-12.2, 5.8, 0);
  group.add(gimbal, potX, potY);

  // Pivoting thumbstick shaft + concave cap (max tilt 28 deg per §31.7)
  const stickPivot = new THREE.Group();
  stickPivot.position.set(-3.0, 9.2, 0);

  const shaft = new THREE.Mesh(
    new THREE.CylinderGeometry(2.4, 2.8, 10.5, 14),
    new THREE.MeshLambertMaterial({ color: 0x1e293b })
  );
  shaft.position.y = 5.2;
  stickPivot.add(shaft);

  const CAP_REST_Y = 12.2;
  const stickCapGroup = new THREE.Group();
  stickCapGroup.position.y = CAP_REST_Y;
  const capMat = new THREE.MeshLambertMaterial({ color: 0x0f172a, emissive: 0x000000 });
  const capDome = new THREE.Mesh(new THREE.CylinderGeometry(9.4, 7.4, 4.4, 20), capMat);
  const capRimMat = new THREE.MeshLambertMaterial({ color: 0x334155, emissive: 0x000000 });
  const capRim = new THREE.Mesh(new THREE.CylinderGeometry(9.6, 9.6, 1.0, 20), capRimMat);
  capRim.position.y = 2.0;
  const capDot = new THREE.Mesh(
    new THREE.CylinderGeometry(3.2, 3.2, 0.5, 14),
    new THREE.MeshLambertMaterial({ color: 0x475569 })
  );
  capDot.position.y = 2.4;
  const stickHitMesh = new THREE.Mesh(
    new THREE.CylinderGeometry(10.6, 9.0, 8.2, 16),
    new THREE.MeshBasicMaterial({ visible: false })
  );
  stickHitMesh.position.y = 1.0;
  stickCapGroup.add(capDome, capRim, capDot, stickHitMesh);
  stickPivot.add(stickCapGroup);
  group.add(stickPivot);

  const anchors = {
    x: [14.0, 4.8, -5.08],
    y: [14.0, 4.8, -2.54],
    sw: [14.0, 4.8, 0],
    vcc: [14.0, 4.8, 2.54],
    gnd: [14.0, 4.8, 5.08],
  };
  addPinHeaderStrip(group, anchors, 1.8);

  let curX = 2048;
  let curY = 2048;
  let curSw = 0;
  let curTiltXDeg = 0;
  let curTiltZDeg = 0;

  return {
    group,
    stickPivot,
    stickHitMesh,
    size: [34, 27, 26],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [34, 27, 26]),
    partAnchors: { stick: stickHitMesh, base: pcb },
    interactiveMeshes: [{ mesh: stickHitMesh, subKind: "joystickStick", partName: "stick" }],
    updateState(st) {
      if (st && st.x !== undefined && st.x !== null) {
        curX = Math.max(0, Math.min(4095, Math.round(Number(st.x))));
      }
      if (st && st.y !== undefined && st.y !== null) {
        curY = Math.max(0, Math.min(4095, Math.round(Number(st.y))));
      }
      if (st && st.sw !== undefined && st.sw !== null) {
        curSw = st.sw ? 1 : 0;
      }
      const nx = (curX - 2048) / 2048;
      const ny = (curY - 2048) / 2048;
      // Right (+nx) tilts stick toward +X (negative rotation around Z); Up (+ny) tilts toward -Z (negative rotation around X)
      curTiltXDeg = Math.round(-ny * 28 * 100) / 100;
      curTiltZDeg = Math.round(-nx * 28 * 100) / 100;
      stickPivot.rotation.x = THREE.MathUtils.degToRad(curTiltXDeg);
      stickPivot.rotation.z = THREE.MathUtils.degToRad(curTiltZDeg);
      stickCapGroup.position.y = curSw ? CAP_REST_Y - 1.5 : CAP_REST_Y;
      capRimMat.color.setHex(curSw ? 0x38bdf8 : 0x334155);
      capRimMat.emissive.setHex(curSw ? 0x0284c7 : 0x000000);
      capRimMat.emissiveIntensity = curSw ? 0.9 : 0;
    },
    getJoystickPose() {
      return {
        x: curX,
        y: curY,
        sw: curSw,
        tiltXDeg: curTiltXDeg,
        tiltZDeg: curTiltZDeg,
      };
    },
    getVisualState() {
      return {
        active: Boolean(curSw || Math.abs(curX - 2048) > 64 || Math.abs(curY - 2048) > 64),
      };
    },
  };
}

/* ========================================================================= */
/* Phase P2a (§32.7): BME280 (GY-BME280) & BH1750 (GY-302) I2C Sensors       */
/* ========================================================================= */

function buildBme280(partDef) {
  // GY-BME280: purple PCB (~22 x 6 x 16 mm), 4-pin header (VCC, GND, SCL, SDA) + silver Bosch sensor can
  const group = new THREE.Group();
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(22, 1.8, 16),
    new THREE.MeshLambertMaterial({ color: 0x6d28d9 })
  );
  pcb.position.y = 0.9;
  group.add(pcb);

  // Corner mounting hole ring
  const holeRing = new THREE.Mesh(
    new THREE.CylinderGeometry(1.5, 1.5, 1.9, 12),
    new THREE.MeshLambertMaterial({ color: 0xd4a84f })
  );
  holeRing.position.set(-8.2, 0.95, -5.2);
  group.add(holeRing);

  // Silver Bosch BME280 LGA metal lid + tiny vent hole
  const can = new THREE.Mesh(
    new THREE.BoxGeometry(3.6, 1.3, 3.6),
    new THREE.MeshStandardMaterial({ color: 0xd4d4d8, metalness: 0.72, roughness: 0.25 })
  );
  can.position.set(-5.8, 2.45, 0.2);
  group.add(can);
  const vent = new THREE.Mesh(
    new THREE.CylinderGeometry(0.42, 0.42, 0.25, 10),
    new THREE.MeshLambertMaterial({ color: 0x18181b })
  );
  vent.position.set(-6.5, 3.16, -0.4);
  group.add(vent);

  // 3.3V LDO regulator + SMD pull-ups
  const ldo = new THREE.Mesh(
    new THREE.BoxGeometry(3.0, 1.0, 2.0),
    new THREE.MeshLambertMaterial({ color: 0x111827 })
  );
  ldo.position.set(6.4, 2.3, -4.4);
  group.add(ldo);

  // Live top readout label on purple silkscreen
  const { tex, canvas, ctx } = makeLabelTexture("BME280\n25.0°C 50%\n1013.3 hPa", {
    bg: "#4c1d95",
    fg: "#f5f3ff",
    w: 256,
    h: 128,
    fontSize: 24,
  });
  const lbl = new THREE.Mesh(new THREE.PlaneGeometry(13.5, 7.2), new THREE.MeshBasicMaterial({ map: tex }));
  lbl.rotation.x = -Math.PI / 2;
  lbl.position.set(3.2, 1.92, -0.6);
  group.add(lbl);

  // 4-pin header strip matching catalog pins (VCC, GND, SCL, SDA)
  const anchors = {
    vcc: [-3.81, 4.8, 6.2],
    gnd: [-1.27, 4.8, 6.2],
    scl: [1.27, 4.8, 6.2],
    sda: [3.81, 4.8, 6.2],
  };
  addPinHeaderStrip(group, anchors, 1.8);

  let lastKey = "";
  const redraw = (tempMc, humMpct, pressPa) => {
    const tStr = `${(tempMc / 1000).toFixed(1)}°C`;
    const hStr = `${(humMpct / 1000).toFixed(0)}%`;
    const pStr = `${(pressPa / 100).toFixed(1)} hPa`;
    const key = `${tStr}|${hStr}|${pStr}`;
    if (key === lastKey) return;
    lastKey = key;
    ctx.fillStyle = "#4c1d95";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillStyle = "#e9d5ff";
    ctx.font = "700 24px ui-monospace, Consolas, monospace";
    ctx.fillText("BME280", canvas.width / 2, 24);
    ctx.fillStyle = "#fde68a";
    ctx.font = "700 26px ui-monospace, Consolas, monospace";
    ctx.fillText(`${tStr}  ${hStr}`, canvas.width / 2, 64);
    ctx.fillStyle = "#bae6fd";
    ctx.font = "700 22px ui-monospace, Consolas, monospace";
    ctx.fillText(pStr, canvas.width / 2, 102);
    tex.needsUpdate = true;
  };
  redraw(25000, 50000, 101325);

  return {
    group,
    size: [22, 6, 16],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [22, 6, 16]),
    updateState(st) {
      const t = Number.isFinite(Number(st?.temp)) ? Number(st.temp) : 25000;
      const h = Number.isFinite(Number(st?.hum)) ? Number(st.hum) : 50000;
      const p = Number.isFinite(Number(st?.press)) ? Number(st.press) : 101325;
      redraw(t, h, p);
    },
  };
}

function buildBh1750(partDef) {
  // GY-302: blue PCB (~22 x 6.5 x 17 mm), 5-pin physical header (VCC, GND, SCL, SDA, ADDR) + light dome
  const group = new THREE.Group();
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(22, 1.8, 17),
    new THREE.MeshLambertMaterial({ color: 0x1d4ed8 })
  );
  pcb.position.y = 0.9;
  group.add(pcb);

  // Two corner brass mounting rings
  const ringMat = new THREE.MeshLambertMaterial({ color: 0xd4a84f });
  for (const [mx, mz] of [[-8.4, -5.8], [8.4, -5.8]]) {
    const hole = new THREE.Mesh(new THREE.CylinderGeometry(1.4, 1.4, 1.9, 12), ringMat);
    hole.position.set(mx, 0.95, mz);
    group.add(hole);
  }

  // BH1750 optical photodiode lens / frosted dome
  const domeBase = new THREE.Mesh(
    new THREE.CylinderGeometry(4.0, 4.2, 1.2, 18),
    new THREE.MeshLambertMaterial({ color: 0x0f172a })
  );
  domeBase.position.set(-5.0, 2.4, -1.0);
  group.add(domeBase);

  const domeMat = new THREE.MeshStandardMaterial({
    color: 0xe0f2fe,
    emissive: 0xfef08a,
    emissiveIntensity: 0.12,
    roughness: 0.25,
    metalness: 0.05,
  });
  const dome = new THREE.Mesh(
    new THREE.SphereGeometry(3.2, 16, 12, 0, Math.PI * 2, 0, Math.PI * 0.55),
    domeMat
  );
  dome.position.set(-5.0, 2.9, -1.0);
  group.add(dome);

  // Live lux readout label
  const { tex, canvas, ctx } = makeLabelTexture("BH1750\n100 lx", {
    bg: "#1e3a8a",
    fg: "#e0f2fe",
    w: 224,
    h: 112,
    fontSize: 28,
  });
  const lbl = new THREE.Mesh(new THREE.PlaneGeometry(11.5, 6.4), new THREE.MeshBasicMaterial({ map: tex }));
  lbl.rotation.x = -Math.PI / 2;
  lbl.position.set(4.5, 1.92, -1.0);
  group.add(lbl);

  // 4 catalog-wired pins + 5th physical ADDR header pin on GY-302 (§32.7: "GY-302: xanh, 5 chân, có ADDR")
  const anchors = {
    vcc: [-5.08, 4.8, 6.6],
    gnd: [-2.54, 4.8, 6.6],
    scl: [0, 4.8, 6.6],
    sda: [2.54, 4.8, 6.6],
  };
  const visualFivePins = {
    ...anchors,
    addr: [5.08, 4.8, 6.6],
  };
  addPinHeaderStrip(group, visualFivePins, 1.8);

  let lastLux = -1;
  const redraw = (lux) => {
    const val = Math.max(0, Math.min(100000, Math.round(Number(lux) || 0)));
    if (val === lastLux) return;
    lastLux = val;
    const norm = Math.log10(val + 1) / Math.log10(100001);
    domeMat.emissiveIntensity = 0.04 + norm * 1.15;
    ctx.fillStyle = "#1e3a8a";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillStyle = "#bfdbfe";
    ctx.font = "700 26px ui-monospace, Consolas, monospace";
    ctx.fillText("BH1750", canvas.width / 2, 30);
    ctx.fillStyle = "#fef08a";
    ctx.font = "700 32px ui-monospace, Consolas, monospace";
    ctx.fillText(`${val} lx`, canvas.width / 2, 76);
    tex.needsUpdate = true;
  };
  redraw(100);

  return {
    group,
    size: [22, 6.5, 17],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [22, 6.5, 17]),
    updateState(st) {
      const lx = Number.isFinite(Number(st?.lux)) ? Number(st.lux) : 100;
      redraw(lx);
    },
  };
}

/* ========================================================================= */
/* Phase P2b (§33): ADS1115 (10-pin blue ADC) & INA219 (purple VIN+/VIN-)    */
/* ========================================================================= */

function buildAds1115(partDef) {
  // Blue ADS1115 breakout (~28 x 6 x 18 mm) with 10-pin header strip: VDD, GND, SCL, SDA, ADDR, ALRT, A0, A1, A2, A3
  const group = new THREE.Group();
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(28, 1.8, 18),
    new THREE.MeshLambertMaterial({ color: 0x0284c7 })
  );
  pcb.position.y = 0.9;
  group.add(pcb);

  // Corner mounting rings
  const ringMat = new THREE.MeshLambertMaterial({ color: 0xd4a84f });
  for (const [mx, mz] of [[-11.5, -6.5], [11.5, -6.5]]) {
    const hole = new THREE.Mesh(new THREE.CylinderGeometry(1.4, 1.4, 1.9, 12), ringMat);
    hole.position.set(mx, 0.95, mz);
    group.add(hole);
  }

  // TI ADS1115 MSOP-10 IC
  const ic = new THREE.Mesh(
    new THREE.BoxGeometry(4.4, 1.1, 4.4),
    new THREE.MeshLambertMaterial({ color: 0x111827 })
  );
  ic.position.set(-7.5, 2.35, -1.5);
  group.add(ic);

  // Live 4-channel voltage readout label
  const { tex, canvas, ctx } = makeLabelTexture("ADS1115\nA0:0 A1:0\nA2:0 A3:0 mV", {
    bg: "#075985",
    fg: "#e0f2fe",
    w: 256,
    h: 128,
    fontSize: 22,
  });
  const lbl = new THREE.Mesh(new THREE.PlaneGeometry(17.5, 8.2), new THREE.MeshBasicMaterial({ map: tex }));
  lbl.rotation.x = -Math.PI / 2;
  lbl.position.set(2.8, 1.92, -2.0);
  group.add(lbl);

  // 10-pin header strip along +Z edge (2.54 mm pitch across 22.86 mm)
  // Catalog anchors map all 8 catalog pins (vcc, gnd, scl, sda, a0..a3); addr & alrt are visual header pins
  const anchors = {
    vcc: [-11.43, 4.8, 7.0],
    gnd: [-8.89, 4.8, 7.0],
    scl: [-6.35, 4.8, 7.0],
    sda: [-3.81, 4.8, 7.0],
    a0: [3.81, 4.8, 7.0],
    a1: [6.35, 4.8, 7.0],
    a2: [8.89, 4.8, 7.0],
    a3: [11.43, 4.8, 7.0],
  };
  const visualTenPins = {
    vcc: anchors.vcc,
    gnd: anchors.gnd,
    scl: anchors.scl,
    sda: anchors.sda,
    addr: [-1.27, 4.8, 7.0],
    alrt: [1.27, 4.8, 7.0],
    a0: anchors.a0,
    a1: anchors.a1,
    a2: anchors.a2,
    a3: anchors.a3,
  };
  addPinHeaderStrip(group, visualTenPins, 1.8);

  let lastKey = "";
  const redraw = (a0, a1, a2, a3) => {
    const key = `${a0}|${a1}|${a2}|${a3}`;
    if (key === lastKey) return;
    lastKey = key;
    ctx.fillStyle = "#075985";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillStyle = "#bae6fd";
    ctx.font = "700 22px ui-monospace, Consolas, monospace";
    ctx.fillText("ADS1115 (mV)", canvas.width / 2, 22);
    ctx.fillStyle = "#fde68a";
    ctx.font = "700 22px ui-monospace, Consolas, monospace";
    ctx.fillText(`0:${a0}  1:${a1}`, canvas.width / 2, 62);
    ctx.fillStyle = "#a7f3d0";
    ctx.fillText(`2:${a2}  3:${a3}`, canvas.width / 2, 100);
    tex.needsUpdate = true;
  };
  redraw(0, 0, 0, 0);

  return {
    group,
    size: [28, 6, 18],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [28, 6, 18]),
    updateState(st) {
      const a0 = Number.isFinite(Number(st?.a0)) ? Math.round(Number(st.a0)) : 0;
      const a1 = Number.isFinite(Number(st?.a1)) ? Math.round(Number(st.a1)) : 0;
      const a2 = Number.isFinite(Number(st?.a2)) ? Math.round(Number(st.a2)) : 0;
      const a3 = Number.isFinite(Number(st?.a3)) ? Math.round(Number(st.a3)) : 0;
      redraw(a0, a1, a2, a3);
    },
  };
}

function buildIna219(partDef) {
  // Purple INA219 breakout (~25 x 11 x 22 mm) with green 2-pin VIN+/VIN- screw terminal block + R100 shunt
  const group = new THREE.Group();
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(25, 1.8, 22),
    new THREE.MeshLambertMaterial({ color: 0x6d28d9 })
  );
  pcb.position.y = 0.9;
  group.add(pcb);

  // Corner mounting rings
  const ringMat = new THREE.MeshLambertMaterial({ color: 0xd4a84f });
  for (const [mx, mz] of [[-10.0, -8.2], [10.0, -8.2]]) {
    const hole = new THREE.Mesh(new THREE.CylinderGeometry(1.4, 1.4, 1.9, 12), ringMat);
    hole.position.set(mx, 0.95, mz);
    group.add(hole);
  }

  // Green 2-pin screw terminal block for VIN+ / VIN- on -Z edge
  const termBlk = new THREE.Mesh(
    new THREE.BoxGeometry(10.5, 7.2, 6.2),
    new THREE.MeshStandardMaterial({ color: 0x15803d, roughness: 0.45 })
  );
  termBlk.position.set(0, 1.8 + 3.6, -7.2);
  group.add(termBlk);

  const screwMat = new THREE.MeshStandardMaterial({ color: 0xfacc15, metalness: 0.72, roughness: 0.28 });
  for (const sx of [-2.5, 2.5]) {
    const screw = new THREE.Mesh(new THREE.CylinderGeometry(1.3, 1.3, 0.8, 12), screwMat);
    screw.position.set(sx, 1.8 + 7.5, -7.2);
    group.add(screw);
  }

  // Large R100 (0.1 ohm) SMD shunt resistor + SOT-23-8 INA219 IC
  const shunt = new THREE.Mesh(
    new THREE.BoxGeometry(6.4, 1.0, 3.2),
    new THREE.MeshLambertMaterial({ color: 0x0f172a })
  );
  shunt.position.set(-5.5, 2.3, -1.2);
  group.add(shunt);

  // Live bus V / current mA / power mW readout label
  const { tex, canvas, ctx } = makeLabelTexture("INA219\n5.00 V  0 mA\n0 mW", {
    bg: "#4c1d95",
    fg: "#f5f3ff",
    w: 256,
    h: 128,
    fontSize: 24,
  });
  const lbl = new THREE.Mesh(new THREE.PlaneGeometry(17.0, 7.6), new THREE.MeshBasicMaterial({ map: tex }));
  lbl.rotation.x = -Math.PI / 2;
  lbl.position.set(1.5, 1.92, 2.0);
  group.add(lbl);

  // Bottom 4-pin I2C header (VCC, GND, SCL, SDA) + VIN+/VIN- anchors on screw terminal block
  const i2cPins = {
    vcc: [-3.81, 4.8, 8.6],
    gnd: [-1.27, 4.8, 8.6],
    scl: [1.27, 4.8, 8.6],
    sda: [3.81, 4.8, 8.6],
  };
  addPinHeaderStrip(group, i2cPins, 1.8);

  const anchors = {
    ...i2cPins,
    "vin+": [-2.5, 9.6, -7.2],
    "vin-": [2.5, 9.6, -7.2],
  };

  let lastKey = "";
  const redraw = (busMv, curMa) => {
    const key = `${busMv}|${curMa}`;
    if (key === lastKey) return;
    lastKey = key;
    const vStr = `${(busMv / 1000).toFixed(2)} V`;
    const iStr = `${curMa} mA`;
    const pMw = Math.round((busMv * Math.abs(curMa)) / 1000);
    ctx.fillStyle = "#4c1d95";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillStyle = "#e9d5ff";
    ctx.font = "700 22px ui-monospace, Consolas, monospace";
    ctx.fillText("INA219 (R100)", canvas.width / 2, 22);
    ctx.fillStyle = "#fde68a";
    ctx.font = "700 24px ui-monospace, Consolas, monospace";
    ctx.fillText(`${vStr}  ${iStr}`, canvas.width / 2, 62);
    ctx.fillStyle = "#bae6fd";
    ctx.font = "700 22px ui-monospace, Consolas, monospace";
    ctx.fillText(`${pMw} mW`, canvas.width / 2, 100);
    tex.needsUpdate = true;
  };
  redraw(5000, 0);

  return {
    group,
    size: [25, 11, 22],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [25, 11, 22]),
    updateState(st) {
      const busMv = Number.isFinite(Number(st?.bus_mv)) ? Math.round(Number(st.bus_mv)) : 5000;
      const curMa = Number.isFinite(Number(st?.current_ma)) ? Math.round(Number(st.current_ma)) : 0;
      redraw(busMv, curMa);
    },
  };
}

/* ========================================================================= */
/* Phase P2c (§34.7): MCP23017 (16 GPIO) & PCA9685 (16-ch PWM) Expanders     */
/* ========================================================================= */

function buildMcp23017(partDef) {
  // Deep navy breakout (~46 x 7 x 26 mm): DIP-28/SOIC-28 IC, GPA0..7 (-Z), GPB0..7 (+Z), I2C/INT (-X), live 16-bit A/B label
  const group = new THREE.Group();
  const pcbW = 46;
  const pcbH = 1.8;
  const pcbD = 26;
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(pcbW, pcbH, pcbD),
    new THREE.MeshLambertMaterial({ color: 0x1e3a8a })
  );
  pcb.position.y = pcbH / 2;
  group.add(pcb);

  // Brass corner mounting holes
  const ringMat = new THREE.MeshLambertMaterial({ color: 0xd4a84f });
  for (const [mx, mz] of [[-20.5, -10.5], [20.5, -10.5], [-20.5, 10.5], [20.5, 10.5]]) {
    const hole = new THREE.Mesh(new THREE.CylinderGeometry(1.35, 1.35, 1.9, 12), ringMat);
    hole.position.set(mx, 0.95, mz);
    group.add(hole);
  }

  // Central DIP-28 / SOIC-28 MCP23017 IC package
  const ic = new THREE.Mesh(
    new THREE.BoxGeometry(20, 2.2, 8.2),
    new THREE.MeshLambertMaterial({ color: 0x111827 })
  );
  ic.position.set(2.5, pcbH + 1.1, 0);
  group.add(ic);

  // Pin-1 notch indicator
  const notch = new THREE.Mesh(
    new THREE.CylinderGeometry(1.2, 1.2, 0.4, 12),
    new THREE.MeshLambertMaterial({ color: 0x334155 })
  );
  notch.position.set(-6.5, pcbH + 2.22, 0);
  group.add(notch);

  // Live 16-bit Port A / Port B status readout label on top of IC
  const { tex, canvas, ctx } = makeLabelTexture("MCP23017\nA: 00000000\nB: 00000000", {
    bg: "#0f172a",
    fg: "#e2e8f0",
    w: 320,
    h: 128,
    fontSize: 22,
  });
  const lbl = new THREE.Mesh(new THREE.PlaneGeometry(19.2, 7.6), new THREE.MeshBasicMaterial({ map: tex }));
  lbl.rotation.x = -Math.PI / 2;
  lbl.position.set(2.5, pcbH + 2.26, 0);
  group.add(lbl);

  // Control/I2C/INT header along -X edge (6 pins, 3.2 mm pitch)
  const anchors = {
    vcc: [-19.5, 4.8, -8.0],
    gnd: [-19.5, 4.8, -4.8],
    sda: [-19.5, 4.8, -1.6],
    scl: [-19.5, 4.8, 1.6],
    inta: [-19.5, 4.8, 4.8],
    intb: [-19.5, 4.8, 8.0],
  };
  // GPA0..7 along -Z edge & GPB0..7 along +Z edge (3.6 mm pitch)
  for (let k = 0; k < 8; k++) {
    const px = -10.5 + k * 3.6;
    anchors[`gpa${k}`] = [px, 4.8, -10.6];
    anchors[`gpb${k}`] = [px, 4.8, 10.6];
  }
  addPinHeaderStrip(group, anchors, pcbH);

  let lastKey = "";
  const redraw = (portA, portB) => {
    const a = (Number(portA) || 0) & 0xff;
    const b = (Number(portB) || 0) & 0xff;
    const key = `${a}|${b}`;
    if (key === lastKey) return;
    lastKey = key;
    ctx.fillStyle = "#0f172a";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.textAlign = "left";
    ctx.textBaseline = "middle";
    ctx.fillStyle = "#93c5fd";
    ctx.font = "700 21px ui-monospace, Consolas, monospace";
    ctx.fillText("MCP23017 · 16 GPIO", 14, 22);

    const drawRow = (label, bits, y) => {
      ctx.fillStyle = "#cbd5e1";
      ctx.font = "700 20px ui-monospace, Consolas, monospace";
      ctx.fillText(label, 14, y);
      for (let i = 0; i < 8; i++) {
        const on = Boolean((bits >> i) & 1);
        ctx.beginPath();
        ctx.arc(62 + i * 22, y, 7.5, 0, Math.PI * 2);
        ctx.fillStyle = on ? "#22c55e" : "#1e293b";
        ctx.fill();
        ctx.strokeStyle = on ? "#bbf7d0" : "#475569";
        ctx.lineWidth = 2;
        ctx.stroke();
      }
      ctx.fillStyle = "#fde68a";
      ctx.font = "700 18px ui-monospace, Consolas, monospace";
      ctx.fillText(`0x${bits.toString(16).toUpperCase().padStart(2, "0")}`, 244, y);
    };
    drawRow("A:", a, 62);
    drawRow("B:", b, 102);
    tex.needsUpdate = true;
  };
  redraw(0, 0);

  return {
    group,
    size: [pcbW, 7, pcbD],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [pcbW, 7, pcbD]),
    updateState(st) {
      redraw(st?.portA ?? 0, st?.portB ?? 0);
    },
  };
}

function buildPca9685(partDef) {
  // Classic 16-ch PCA9685 PWM board (~62 x 11 x 25 mm): dark teal PCB, green V+ terminal block, bulk cap, 16 yellow CH0..15 pins, live freq+active label
  const group = new THREE.Group();
  const pcbW = 62;
  const pcbH = 1.8;
  const pcbD = 25;
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(pcbW, pcbH, pcbD),
    new THREE.MeshLambertMaterial({ color: 0x0f5c6e })
  );
  pcb.position.y = pcbH / 2;
  group.add(pcb);

  // Corner mounting holes
  const ringMat = new THREE.MeshLambertMaterial({ color: 0xd4a84f });
  for (const [mx, mz] of [[-28.5, -10.0], [28.5, -10.0], [-28.5, 10.0], [28.5, 10.0]]) {
    const hole = new THREE.Mesh(new THREE.CylinderGeometry(1.4, 1.4, 1.9, 12), ringMat);
    hole.position.set(mx, 0.95, mz);
    group.add(hole);
  }

  // Green 2-pin V+ / GND servo power screw terminal block on -Z edge
  const termBlk = new THREE.Mesh(
    new THREE.BoxGeometry(11.0, 7.2, 6.2),
    new THREE.MeshStandardMaterial({ color: 0x15803d, roughness: 0.45 })
  );
  termBlk.position.set(-14.0, pcbH + 3.6, -8.5);
  group.add(termBlk);
  const screwMat = new THREE.MeshStandardMaterial({ color: 0xfacc15, metalness: 0.72, roughness: 0.28 });
  for (const sx of [-16.6, -11.4]) {
    const screw = new THREE.Mesh(new THREE.CylinderGeometry(1.3, 1.3, 0.8, 12), screwMat);
    screw.position.set(sx, pcbH + 7.5, -8.5);
    group.add(screw);
  }

  // Electrolytic bulk capacitor next to V+ terminal
  const cap = new THREE.Mesh(
    new THREE.CylinderGeometry(3.4, 3.4, 7.6, 16),
    new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.4, metalness: 0.2 })
  );
  cap.position.set(-4.0, pcbH + 3.8, -7.8);
  group.add(cap);
  const capTop = new THREE.Mesh(
    new THREE.CylinderGeometry(3.1, 3.1, 0.3, 16),
    new THREE.MeshStandardMaterial({ color: 0xcbd5e1, metalness: 0.8, roughness: 0.25 })
  );
  capTop.position.set(-4.0, pcbH + 7.7, -7.8);
  group.add(capTop);

  // QFN PCA9685 chip
  const ic = new THREE.Mesh(
    new THREE.BoxGeometry(6.5, 1.2, 6.5),
    new THREE.MeshLambertMaterial({ color: 0x111827 })
  );
  ic.position.set(6.0, pcbH + 0.6, -7.2);
  group.add(ic);

  // Live PWM frequency + active channel count label
  const { tex, canvas, ctx } = makeLabelTexture("PCA9685\n50 Hz · 0/16 kênh", {
    bg: "#083344",
    fg: "#ecfeff",
    w: 320,
    h: 128,
    fontSize: 22,
  });
  const lbl = new THREE.Mesh(new THREE.PlaneGeometry(18.5, 7.4), new THREE.MeshBasicMaterial({ map: tex }));
  lbl.rotation.x = -Math.PI / 2;
  lbl.position.set(19.0, pcbH + 0.14, -7.2);
  group.add(lbl);

  // Visual 3-row servo header rails (GND black + V+ red bars behind the 16 yellow signal pins)
  const gndRail = new THREE.Mesh(
    new THREE.BoxGeometry(50.5, 2.2, 1.8),
    new THREE.MeshLambertMaterial({ color: 0x111827 })
  );
  gndRail.position.set(0, pcbH + 1.1, 3.2);
  group.add(gndRail);
  const vRail = new THREE.Mesh(
    new THREE.BoxGeometry(50.5, 2.2, 1.8),
    new THREE.MeshLambertMaterial({ color: 0xdc2626 })
  );
  vRail.position.set(0, pcbH + 1.1, 5.8);
  group.add(vRail);

  // Left I2C header (-X edge): vcc, gnd, scl, sda
  const i2cAnchors = {
    vcc: [-28.2, 4.8, -4.8],
    gnd: [-28.2, 4.8, -1.6],
    scl: [-28.2, 4.8, 1.6],
    sda: [-28.2, 4.8, 4.8],
  };
  // 16 PWM channel signal pins along +Z edge (3.2 mm pitch across -24.0 .. +24.0)
  const chAnchors = {};
  for (let k = 0; k < 16; k++) {
    chAnchors[`ch${k}`] = [-24.0 + k * 3.2, 4.8, 9.2];
  }
  addPinHeaderStrip(group, { ...i2cAnchors, ...chAnchors }, pcbH);

  const anchors = {
    ...i2cAnchors,
    vplus: [-16.6, pcbH + 8.0, -8.5],
    ...chAnchors,
  };

  let lastKey = "";
  const redraw = (freq, activeMask, activeCount) => {
    const f = Math.max(24, Math.min(1526, Math.round(Number(freq) || 50)));
    const mask = (Number(activeMask) || 0) & 0xffff;
    const cnt = Number.isFinite(Number(activeCount)) ? Math.max(0, Math.min(16, Math.round(Number(activeCount)))) : 0;
    const key = `${f}|${mask}|${cnt}`;
    if (key === lastKey) return;
    lastKey = key;
    ctx.fillStyle = "#083344";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillStyle = "#67e8f9";
    ctx.font = "700 22px ui-monospace, Consolas, monospace";
    ctx.fillText("PCA9685 · 16 PWM", canvas.width / 2, 22);
    ctx.fillStyle = "#fde68a";
    ctx.font = "700 24px ui-monospace, Consolas, monospace";
    ctx.fillText(`${f} Hz · ${cnt}/16 kênh`, canvas.width / 2, 58);

    // 16 mini channel activity bars
    for (let i = 0; i < 16; i++) {
      const on = Boolean((mask >> i) & 1);
      ctx.fillStyle = on ? "#22c55e" : "#164e63";
      ctx.fillRect(16 + i * 18, 86, 13, 26);
    }
    tex.needsUpdate = true;
  };
  redraw(50, 0, 0);

  return {
    group,
    size: [pcbW, 11, pcbD],
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, [pcbW, 11, pcbD]),
    updateState(st) {
      redraw(st?.freq ?? 50, st?.activeMask ?? 0, st?.activeCount ?? 0);
    },
  };
}

/* ========================================================================= */
/* Phase P3 (§35.6): DS18B20 (1-Wire, 1..4 probes) & WS2812 (InstancedMesh)  */
/* ========================================================================= */

const _ws2812TmpColor = new THREE.Color();

function buildDs18b20(partDef, _canvases = null, inst = null) {
  const group = new THREE.Group();
  const initSensors = Math.max(
    1,
    Math.min(4, Math.round(Number(inst?._sensors ?? inst?._draftProps?.sensors ?? 1) || 1))
  );

  // Adapter junction PCB (left side) + shared 3-wire 1-Wire bus bar extending right
  const pcbW = 22;
  const pcbH = 1.6;
  const pcbD = 18;
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(pcbW, pcbH, pcbD),
    new THREE.MeshStandardMaterial({ color: 0x0f766e, roughness: 0.52, metalness: 0.12 })
  );
  pcb.position.set(-14, pcbH / 2, 0);
  group.add(pcb);

  // Visible 4.7k pull-up SMD resistor on junction PCB
  const pullupRes = new THREE.Mesh(
    new THREE.BoxGeometry(3.2, 0.9, 1.5),
    new THREE.MeshLambertMaterial({ color: 0x1e293b })
  );
  pullupRes.position.set(-12, pcbH + 0.45, -4.5);
  group.add(pullupRes);

  // 3-pin MCU header along left edge of junction PCB: DQ (pin), VCC, GND
  const anchors = {
    pin: [-23, 5.2, -3.5],
    vcc: [-23, 5.2, 0],
    gnd: [-23, 5.2, 3.5],
  };
  addPinHeaderStrip(group, anchors, pcbH);

  // Shared 3-wire 1-Wire bus rails (DQ yellow, VCC red, GND dark)
  const busLen = 36;
  const busCenterX = 14;
  const busRailSpecs = [
    { z: -2.2, color: 0xfacc15 },
    { z: 0.0, color: 0xef4444 },
    { z: 2.2, color: 0x334155 },
  ];
  for (const r of busRailSpecs) {
    const rail = new THREE.Mesh(
      new THREE.BoxGeometry(busLen, 0.9, 0.9),
      new THREE.MeshLambertMaterial({ color: r.color })
    );
    rail.position.set(busCenterX, 1.2, r.z);
    group.add(rail);
  }

  // Up to 4 stainless waterproof probe heads (#1..#4) attached to the shared 1-Wire bus
  const probeGeo = new THREE.CylinderGeometry(2.4, 2.4, 13.5, 14);
  const collarGeo = new THREE.CylinderGeometry(2.65, 2.65, 3.0, 12);
  const stemGeo = new THREE.CylinderGeometry(0.55, 0.55, 3.5, 8);
  const collarMat = new THREE.MeshLambertMaterial({ color: 0x111827 });
  const stemMat = new THREE.MeshLambertMaterial({ color: 0x475569 });
  const probes = [];

  for (let i = 0; i < 4; i++) {
    const pGrp = new THREE.Group();
    const px = 2 + i * 8.2;
    pGrp.position.set(px, 0, 0);

    const headMat = new THREE.MeshStandardMaterial({
      color: 0xcbd5e1,
      emissive: 0x000000,
      emissiveIntensity: 0,
      metalness: 0.65,
      roughness: 0.3,
    });
    const head = new THREE.Mesh(probeGeo, headMat);
    head.position.set(0, 11.2, 0);
    pGrp.add(head);

    const collar = new THREE.Mesh(collarGeo, collarMat);
    collar.position.set(0, 4.2, 0);
    pGrp.add(collar);

    const stem = new THREE.Mesh(stemGeo, stemMat);
    stem.position.set(0, 2.2, 0);
    pGrp.add(stem);

    // Probe index label #1..#4
    const { tex: tagTex } = makeLabelTexture(`#${i + 1}`, {
      bg: "#0f172a",
      fg: "#5eead4",
      w: 64,
      h: 48,
      fontSize: 30,
    });
    const tagMesh = new THREE.Mesh(
      new THREE.PlaneGeometry(5.6, 4.2),
      new THREE.MeshBasicMaterial({ map: tagTex, side: THREE.DoubleSide })
    );
    tagMesh.position.set(0, 18.8, 0);
    pGrp.add(tagMesh);

    pGrp.visible = i < initSensors;
    group.add(pGrp);
    probes.push({ group: pGrp, headMat });
  }

  // Live canvas label on PCB showing probe count & selected probe temperature
  const { tex, canvas, ctx } = makeLabelTexture("DS18B20\n25.0 °C", {
    bg: "#0f766e",
    fg: "#ecfeff",
    w: 224,
    h: 112,
    fontSize: 28,
  });
  const lblPlane = new THREE.Mesh(
    new THREE.PlaneGeometry(15.5, 8.2),
    new THREE.MeshBasicMaterial({ map: tex })
  );
  lblPlane.rotation.x = -Math.PI / 2;
  lblPlane.position.set(-12.5, pcbH + 0.08, 2.4);
  group.add(lblPlane);

  let lastSig = "";
  const redraw = (sensors, selectedId, temps) => {
    const n = Math.max(1, Math.min(4, Math.round(Number(sensors) || 1)));
    const sel = Math.max(0, Math.min(n - 1, Math.round(Number(selectedId) || 0)));
    const mc = Array.isArray(temps) && Number.isFinite(Number(temps[sel])) ? Number(temps[sel]) : 25000;
    const sig = `${n}|${sel}|${Math.round(mc / 100)}`;
    if (sig === lastSig) return;
    lastSig = sig;
    for (let i = 0; i < 4; i++) {
      probes[i].group.visible = i < n;
      const isCur = i === sel;
      probes[i].headMat.emissive.setHex(isCur ? 0x38bdf8 : 0x000000);
      probes[i].headMat.emissiveIntensity = isCur ? 0.55 : 0;
    }
    ctx.fillStyle = "#0f766e";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.fillStyle = "#ccfbf1";
    ctx.font = "bold 24px ui-monospace, Consolas, monospace";
    ctx.textAlign = "center";
    ctx.fillText(`DS18B20 (${n}/4)`, canvas.width / 2, 36);
    ctx.fillStyle = "#ffffff";
    ctx.font = "bold 30px ui-monospace, Consolas, monospace";
    ctx.fillText(`#${sel + 1}: ${(mc / 1000).toFixed(1)} °C`, canvas.width / 2, 82);
    tex.needsUpdate = true;
  };
  redraw(initSensors, 0, [25000]);

  const totalSize = [56, 20, 18];
  return {
    group,
    size: totalSize,
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, totalSize),
    updateState(st) {
      if (!st || typeof st !== "object") return;
      redraw(st.sensors ?? initSensors, st.selectedId ?? 0, st.temps || [25000]);
    },
  };
}

function buildWs2812(partDef, _canvases = null, inst = null) {
  const group = new THREE.Group();
  const count = Math.max(
    1,
    Math.min(64, Math.round(Number(inst?._count ?? inst?._draftProps?.count ?? 8) || 8))
  );
  const initUnsupported = Boolean(inst?._unsupported);

  // §35.6: 1..16 LEDs in one straight strip; 17..64 LEDs folded into rows of <= 16 on same base
  const cols = Math.min(16, count);
  const rows = Math.ceil(count / 16);
  const pitchX = 6.2;
  const pitchZ = 7.4;
  const headerPadLeft = 10;
  const marginX = 4;
  const marginZ = 5;
  const stripW = headerPadLeft + cols * pitchX + marginX;
  const stripD = Math.max(12, rows * pitchZ + marginZ * 2);
  const pcbH = 1.4;

  const pcbMat = new THREE.MeshStandardMaterial({
    color: initUnsupported ? 0x334155 : 0x111827,
    roughness: 0.58,
    metalness: 0.15,
    transparent: initUnsupported,
    opacity: initUnsupported ? 0.55 : 1.0,
  });
  const pcb = new THREE.Mesh(new THREE.BoxGeometry(stripW, pcbH, stripD), pcbMat);
  pcb.position.set(0, pcbH / 2, 0);
  group.add(pcb);

  // Subtle copper power trace strips along front & back edges of base
  const traceMat = new THREE.MeshLambertMaterial({ color: 0x334155 });
  for (const tz of [-stripD / 2 + 1.1, stripD / 2 - 1.1]) {
    const tr = new THREE.Mesh(new THREE.BoxGeometry(stripW - 4, 0.15, 0.7), traceMat);
    tr.position.set(0, pcbH + 0.08, tz);
    group.add(tr);
  }

  // 3-pin header on left end (-X): DIN (pin), 5V (vcc), GND (gnd)
  const hx = -stripW / 2 + 3.2;
  const anchors = {
    pin: [hx, 5.0, -2.8],
    vcc: [hx, 5.0, 0.0],
    gnd: [hx, 5.0, 2.8],
  };
  addPinHeaderStrip(group, anchors, pcbH);

  // ONE single THREE.InstancedMesh for all 1..64 LEDs (zero PointLight, zero per-LED material, §35.6)
  const ledGeo = new THREE.BoxGeometry(3.8, 1.6, 3.8);
  const ledMat = new THREE.MeshBasicMaterial({ color: 0xffffff });
  const ledInstanced = new THREE.InstancedMesh(ledGeo, ledMat, count);
  const dummy = new THREE.Object3D();
  const startX = -stripW / 2 + headerPadLeft + pitchX / 2;
  const startZ = -((rows - 1) * pitchZ) / 2;
  const offHex = "000000";
  const offColorInt = 0x222938;
  const lastHex = new Array(count).fill(offHex);

  for (let i = 0; i < count; i++) {
    const r = Math.floor(i / 16);
    const c = i % 16;
    dummy.position.set(startX + c * pitchX, pcbH + 0.85, startZ + r * pitchZ);
    dummy.updateMatrix();
    ledInstanced.setMatrixAt(i, dummy.matrix);
    _ws2812TmpColor.setHex(offColorInt);
    ledInstanced.setColorAt(i, _ws2812TmpColor);
  }
  ledInstanced.instanceMatrix.needsUpdate = true;
  if (ledInstanced.instanceColor) ledInstanced.instanceColor.needsUpdate = true;
  group.add(ledInstanced);

  // Status label plane on base (also shows Renode unsupported badge when dimmed)
  const { tex, canvas, ctx } = makeLabelTexture(`WS2812 ×${count}`, {
    bg: "#0f172a",
    fg: "#e2e8f0",
    w: 256,
    h: 64,
    fontSize: 26,
  });
  const lblPlane = new THREE.Mesh(
    new THREE.PlaneGeometry(Math.min(stripW - 8, 28), 5.2),
    new THREE.MeshBasicMaterial({ map: tex, side: THREE.DoubleSide })
  );
  lblPlane.rotation.x = -Math.PI / 2;
  lblPlane.position.set(0, pcbH + 0.12, stripD / 2 - 2.6);
  group.add(lblPlane);

  let litCount = 0;
  let lastLabelSig = "";
  const redrawLabel = (lit, unsupported) => {
    const sig = `${lit}|${unsupported ? 1 : 0}`;
    if (sig === lastLabelSig) return;
    lastLabelSig = sig;
    pcbMat.color.setHex(unsupported ? 0x334155 : 0x111827);
    pcbMat.transparent = Boolean(unsupported);
    pcbMat.opacity = unsupported ? 0.55 : 1.0;
    ctx.fillStyle = unsupported ? "#451a03" : "#0f172a";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.fillStyle = unsupported ? "#fbbf24" : "#e2e8f0";
    ctx.font = "bold 24px ui-monospace, Consolas, monospace";
    ctx.textAlign = "center";
    ctx.fillText(
      unsupported ? `WS2812 (${count}) · Renode chưa hỗ trợ` : `WS2812 · ${lit}/${count} LED`,
      canvas.width / 2,
      40
    );
    tex.needsUpdate = true;
  };
  redrawLabel(0, initUnsupported);

  const totalSize = [stripW, 6.5, stripD];
  return {
    group,
    size: totalSize,
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, totalSize),
    instancedLedMesh: ledInstanced,
    getVisualState() {
      return { active: litCount > 0, litCount, count };
    },
    updateState(st) {
      const pixels = Array.isArray(st?.pixels) ? st.pixels : [];
      const unsupported = Boolean(st?.unsupported);
      let nextLit = 0;
      let dirty = false;
      for (let i = 0; i < count; i++) {
        const raw = i < pixels.length ? String(pixels[i] || "").trim().replace(/^#/, "") : "";
        const hex = /^[0-9a-fA-F]{6}$/.test(raw) ? raw.toLowerCase() : offHex;
        const isLit = !unsupported && hex !== offHex;
        if (isLit) nextLit++;
        const renderHex = isLit ? hex : offHex;
        if (lastHex[i] !== renderHex) {
          lastHex[i] = renderHex;
          _ws2812TmpColor.setHex(isLit ? parseInt(renderHex, 16) : offColorInt);
          ledInstanced.setColorAt(i, _ws2812TmpColor);
          dirty = true;
        }
      }
      litCount = nextLit;
      if (dirty && ledInstanced.instanceColor) {
        ledInstanced.instanceColor.needsUpdate = true;
      }
      redrawLabel(litCount, unsupported);
    },
  };
}

/* ========================================================================= */
/* Phase P4.0 (§42.8): MAX7219 FC-16 (InstancedMesh) & MCP3008 DIP-16 ADC    */
/* ========================================================================= */

const _max7219TmpColor = new THREE.Color();

function buildMax7219(partDef, _canvases = null, inst = null) {
  const group = new THREE.Group();
  const count = Math.max(
    1,
    Math.min(4, Math.round(Number(inst?._count ?? inst?._draftProps?.count ?? 1) || 1))
  );
  const initUnsupported = Boolean(inst?._unsupported);

  // FC-16 module dimensions: ~32 x 32 mm per module, chained horizontally along X (mod 0 on left / -X)
  const modW = 32;
  const modD = 32;
  const modGap = 0.6;
  const headerPad = 6.0;
  const pcbW = count * modW + Math.max(0, count - 1) * modGap + headerPad * 2;
  const pcbD = modD;
  const pcbH = 1.6;
  const blockH = 5.6;

  const pcbMat = new THREE.MeshStandardMaterial({
    color: initUnsupported ? 0x334155 : 0x166534,
    roughness: 0.55,
    metalness: 0.12,
    transparent: initUnsupported,
    opacity: initUnsupported ? 0.55 : 1.0,
  });
  const pcb = new THREE.Mesh(new THREE.BoxGeometry(pcbW, pcbH, pcbD), pcbMat);
  pcb.position.set(0, pcbH / 2, 0);
  group.add(pcb);

  // Left 5-pin input header (VCC, GND, DIN, CS, CLK) and right decorative DOUT header
  const leftX = -pcbW / 2 + 2.8;
  const rightX = pcbW / 2 - 2.8;
  const anchors = {
    vcc: [leftX, 5.0, -5.08],
    gnd: [leftX, 5.0, -2.54],
    din: [leftX, 5.0, 0.0],
    cs: [leftX, 5.0, 2.54],
    clk: [leftX, 5.0, 5.08],
    dout: [rightX, 5.0, 0.0],
  };
  addPinHeaderStrip(
    group,
    { vcc: anchors.vcc, gnd: anchors.gnd, din: anchors.din, cs: anchors.cs, clk: anchors.clk },
    pcbH
  );
  addPinHeaderStrip(
    group,
    {
      out_vcc: [rightX, 5.0, -5.08],
      out_gnd: [rightX, 5.0, -2.54],
      dout: anchors.dout,
      out_cs: [rightX, 5.0, 2.54],
      out_clk: [rightX, 5.0, 5.08],
    },
    pcbH
  );

  // Dark matrix housing block per module
  const housingMat = new THREE.MeshStandardMaterial({
    color: 0x0f172a,
    roughness: 0.65,
    metalness: 0.08,
  });
  const modsTotalW = count * modW + Math.max(0, count - 1) * modGap;
  const firstModCenterX = -modsTotalW / 2 + modW / 2;

  for (let m = 0; m < count; m++) {
    const mx = firstModCenterX + m * (modW + modGap);
    const housing = new THREE.Mesh(new THREE.BoxGeometry(modW - 1.2, blockH, modD - 1.2), housingMat);
    housing.position.set(mx, pcbH + blockH / 2, 0);
    group.add(housing);
  }

  // ONE single THREE.InstancedMesh for all count * 64 LEDs (§42.8)
  const totalLeds = count * 64;
  const ledGeo = new THREE.CylinderGeometry(1.32, 1.32, 0.7, 12);
  const ledMat = new THREE.MeshBasicMaterial({ color: 0xffffff });
  const ledInstanced = new THREE.InstancedMesh(ledGeo, ledMat, totalLeds);
  const dummy = new THREE.Object3D();
  const pitch = 3.55;
  const offR = 0.16;
  const offG = 0.09;
  const offB = 0.11;
  const onR = 1.0;
  const onG = 0.16;
  const onB = 0.16;

  let idx = 0;
  for (let m = 0; m < count; m++) {
    const mx = firstModCenterX + m * (modW + modGap);
    for (let r = 0; r < 8; r++) {
      const lz = (r - 3.5) * pitch;
      for (let c = 0; c < 8; c++) {
        const lx = mx + (c - 3.5) * pitch;
        dummy.position.set(lx, pcbH + blockH + 0.25, lz);
        dummy.updateMatrix();
        ledInstanced.setMatrixAt(idx, dummy.matrix);
        _max7219TmpColor.setRGB(offR, offG, offB);
        ledInstanced.setColorAt(idx, _max7219TmpColor);
        idx += 1;
      }
    }
  }
  ledInstanced.instanceMatrix.needsUpdate = true;
  if (ledInstanced.instanceColor) ledInstanced.instanceColor.needsUpdate = true;
  group.add(ledInstanced);

  const lastRows = new Array(count).fill("0000000000000000");
  const lastInt = new Array(count).fill(-1);
  let litCount = 0;
  let lastUnsupported = initUnsupported;

  const totalSize = [pcbW, pcbH + blockH + 1.2, pcbD];
  return {
    group,
    size: totalSize,
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, totalSize),
    instancedLedMesh: ledInstanced,
    getVisualState() {
      return { active: litCount > 0, litCount, count };
    },
    updateState(st) {
      const mods = Array.isArray(st?.mods) ? st.mods : [];
      const unsupported = Boolean(st?.unsupported);
      if (unsupported !== lastUnsupported) {
        lastUnsupported = unsupported;
        pcbMat.color.setHex(unsupported ? 0x334155 : 0x166534);
        pcbMat.transparent = unsupported;
        pcbMat.opacity = unsupported ? 0.55 : 1.0;
      }
      let nextLit = 0;
      let dirty = false;
      for (let m = 0; m < count; m++) {
        const raw = mods[m];
        const rawRows = typeof raw?.rows === "string" ? raw.rows.trim().toLowerCase() : "";
        const rowsHex = !unsupported && /^[0-9a-f]{16}$/.test(rawRows) ? rawRows : "0000000000000000";
        const rawInt = Number(raw?.intensity);
        const intensity = Number.isInteger(rawInt) && rawInt >= 0 && rawInt <= 15 ? rawInt : 0;
        const opacity = 0.22 + (0.78 * intensity) / 15;
        const needUpdate = lastRows[m] !== rowsHex || lastInt[m] !== intensity;
        if (needUpdate) {
          lastRows[m] = rowsHex;
          lastInt[m] = intensity;
          dirty = true;
        }
        for (let r = 0; r < 8; r++) {
          const byteVal = parseInt(rowsHex.slice(r * 2, r * 2 + 2), 16) || 0;
          for (let c = 0; c < 8; c++) {
            const on = Boolean((byteVal >> (7 - c)) & 1);
            if (on) nextLit += 1;
            if (needUpdate) {
              const li = m * 64 + r * 8 + c;
              if (on) {
                _max7219TmpColor.setRGB(
                  offR + (onR - offR) * opacity,
                  offG + (onG - offG) * opacity,
                  offB + (onB - offB) * opacity
                );
              } else {
                _max7219TmpColor.setRGB(offR, offG, offB);
              }
              ledInstanced.setColorAt(li, _max7219TmpColor);
            }
          }
        }
      }
      litCount = nextLit;
      if (dirty && ledInstanced.instanceColor) {
        ledInstanced.instanceColor.needsUpdate = true;
      }
    },
  };
}

function buildMcp3008(partDef) {
  // Blue MCP3008 breakout PCB (~30 x 6.5 x 22 mm) with DIP-16 IC, SPI/power header & CH0..CH7 row
  const group = new THREE.Group();
  const pcbW = 30;
  const pcbH = 1.8;
  const pcbD = 22;

  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(pcbW, pcbH, pcbD),
    new THREE.MeshLambertMaterial({ color: 0x1d4ed8 })
  );
  pcb.position.y = pcbH / 2;
  group.add(pcb);

  // Corner brass mounting pads
  const padMat = new THREE.MeshLambertMaterial({ color: 0xd4a84f });
  for (const [mx, mz] of [[-12.5, -8.5], [12.5, -8.5], [-12.5, 8.5], [12.5, 8.5]]) {
    const hole = new THREE.Mesh(new THREE.CylinderGeometry(1.15, 1.15, 1.9, 10), padMat);
    hole.position.set(mx, pcbH / 2 + 0.05, mz);
    group.add(hole);
  }

  // DIP-16 black plastic IC body
  const icW = 19.2;
  const icH = 3.2;
  const icD = 6.6;
  const icBody = new THREE.Mesh(
    new THREE.BoxGeometry(icW, icH, icD),
    new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.52, metalness: 0.14 })
  );
  icBody.position.set(0, pcbH + icH / 2, 0);
  group.add(icBody);

  // Pin-1 notch on left (-X) side of DIP-16
  const notch = new THREE.Mesh(
    new THREE.CylinderGeometry(1.2, 1.2, icH + 0.1, 12),
    new THREE.MeshLambertMaterial({ color: 0x334155 })
  );
  notch.position.set(-icW / 2 + 0.4, pcbH + icH / 2, 0);
  group.add(notch);

  // 16 silver DIP legs (8 along -Z, 8 along +Z)
  const legMat = new THREE.MeshStandardMaterial({ color: 0xcbd5e1, metalness: 0.72, roughness: 0.28 });
  for (let i = 0; i < 8; i++) {
    const lx = -8.89 + i * 2.54;
    for (const sz of [-1, 1]) {
      const leg = new THREE.Mesh(new THREE.BoxGeometry(0.65, 2.2, 1.1), legMat);
      leg.position.set(lx, pcbH + 1.0, sz * (icD / 2 + 0.45));
      group.add(leg);
    }
  }

  // Live readout label on top of DIP-16 IC
  const { tex, canvas, ctx } = makeLabelTexture("MCP3008\n0:0 1:0 mV", {
    bg: "#0f172a",
    fg: "#e2e8f0",
    w: 256,
    h: 96,
    fontSize: 22,
  });
  const lbl = new THREE.Mesh(new THREE.PlaneGeometry(icW - 2.2, icD - 1.2), new THREE.MeshBasicMaterial({ map: tex }));
  lbl.rotation.x = -Math.PI / 2;
  lbl.position.set(0.4, pcbH + icH + 0.06, 0);
  group.add(lbl);

  // Top header (-Z): VDD, VREF, GND, CLK, DOUT, DIN, CS
  const topRoles = ["vcc", "vref", "gnd", "clk", "dout", "din", "cs"];
  const anchors = {};
  const topPins = {};
  topRoles.forEach((role, i) => {
    const pos = [-7.62 + i * 2.54, 4.8, -8.5];
    anchors[role] = pos;
    topPins[role] = pos;
  });
  // Bottom header (+Z): CH0..CH7
  const botPins = {};
  for (let i = 0; i < 8; i++) {
    const role = `ch${i}`;
    const pos = [-8.89 + i * 2.54, 4.8, 8.5];
    anchors[role] = pos;
    botPins[role] = pos;
  }
  addPinHeaderStrip(group, topPins, pcbH);
  addPinHeaderStrip(group, botPins, pcbH);

  let lastKey = "";
  const redraw = (ch0, ch1) => {
    const key = `${ch0}|${ch1}`;
    if (key === lastKey) return;
    lastKey = key;
    ctx.fillStyle = "#0f172a";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillStyle = "#93c5fd";
    ctx.font = "700 24px ui-monospace, Consolas, monospace";
    ctx.fillText("MCP3008 (10b)", canvas.width / 2, 28);
    ctx.fillStyle = "#fde68a";
    ctx.font = "700 22px ui-monospace, Consolas, monospace";
    ctx.fillText(`CH0:${ch0}  CH1:${ch1} mV`, canvas.width / 2, 68);
    tex.needsUpdate = true;
  };
  redraw(0, 0);

  const totalSize = [pcbW, 6.4, pcbD];
  return {
    group,
    size: totalSize,
    anchors: ensureAllCatalogPinAnchors(anchors, partDef, totalSize),
    getVisualState() {
      return { active: true };
    },
    updateState(st) {
      const c0 = Math.round(Number(st?.ch0) || 0);
      const c1 = Math.round(Number(st?.ch1) || 0);
      redraw(c0, c1);
    },
  };
}

/**
 * Build a 3D mesh for any catalog part type. Unknown types fall back to a labeled gray box
 * with pins arranged in a row (§17.4).
 */
function buildCanTransceiver(partDef, inst = null) {
  const group = new THREE.Group();
  const pcbW = 24;
  const pcbH = 1.6;
  const pcbD = 16;

  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(pcbW, pcbH, pcbD),
    new THREE.MeshStandardMaterial({ color: 0x0f766e, roughness: 0.55, metalness: 0.1 })
  );
  pcb.position.y = pcbH / 2;
  group.add(pcb);

  // SOIC-8 CAN transceiver IC in center
  const ic = new THREE.Mesh(
    new THREE.BoxGeometry(6.2, 1.8, 5.0),
    new THREE.MeshStandardMaterial({ color: 0x111827, roughness: 0.5, metalness: 0.15 })
  );
  ic.position.set(-0.5, pcbH + 0.9, -1.2);
  group.add(ic);

  // SMD 120 ohm termination resistor + bypass cap
  const term = new THREE.Mesh(
    new THREE.BoxGeometry(3.2, 0.8, 1.6),
    new THREE.MeshLambertMaterial({ color: 0x334155 })
  );
  term.position.set(4.5, pcbH + 0.4, -1.2);
  group.add(term);

  // Silkscreen label on PCB
  const chipName = String(inst?.chip || partDef?.props?.[0]?.default || "SN65HVD230").toUpperCase();
  const { tex } = makeLabelTexture(`CAN XCVR\n${chipName}`, { bg: "#0f766e", fg: "#ecfeff", w: 192, h: 96, fontSize: 28 });
  const lblPlane = new THREE.Mesh(
    new THREE.PlaneGeometry(14, 6),
    new THREE.MeshBasicMaterial({ map: tex })
  );
  lblPlane.rotation.x = -Math.PI / 2;
  lblPlane.position.set(0.5, pcbH + 0.08, 4.4);
  group.add(lblPlane);

  // 4-pin MCU header along left edge (-X): TXD, RXD, VCC, GND
  const mcuAnchors = {
    tx: [-10.2, 5.2, -4.2],
    txd: [-10.2, 5.2, -4.2],
    rx: [-10.2, 5.2, -1.4],
    rxd: [-10.2, 5.2, -1.4],
    vcc: [-10.2, 5.2, 1.4],
    gnd: [-10.2, 5.2, 4.2],
  };
  addPinHeaderStrip(group, {
    tx: mcuAnchors.tx,
    rx: mcuAnchors.rx,
    vcc: mcuAnchors.vcc,
    gnd: mcuAnchors.gnd,
  }, pcbH);

  // Green 2-pin screw terminal block on right edge (+X) for CANH & CANL
  const termBlk = new THREE.Mesh(
    new THREE.BoxGeometry(5.2, 6.2, 9.4),
    new THREE.MeshStandardMaterial({ color: 0x15803d, roughness: 0.45 })
  );
  termBlk.position.set(9.4, pcbH + 3.1, 0);
  group.add(termBlk);

  const screwMat = new THREE.MeshStandardMaterial({ color: 0xfacc15, metalness: 0.75, roughness: 0.25 });
  for (const sz of [-2.3, 2.3]) {
    const screw = new THREE.Mesh(new THREE.CylinderGeometry(1.1, 1.1, 0.8, 12), screwMat);
    screw.position.set(9.4, pcbH + 6.4, sz);
    group.add(screw);
  }

  const allAnchors = {
    ...mcuAnchors,
    canh: [10.4, pcbH + 6.9, -2.3],
    canl: [10.4, pcbH + 6.9, 2.3],
  };

  return {
    group,
    size: [pcbW, 9, pcbD],
    anchors: ensureAllCatalogPinAnchors(allAnchors, partDef, [pcbW, 9, pcbD]),
    updateState() {},
  };
}

export function buildPart3D(partDef, inst, canvases = null) {
  if (partDef?.type === "can_xcvr") {
    return buildCanTransceiver(partDef, inst);
  }
  const builder = partDef?.type ? PARTS3D_REGISTRY[partDef.type] : null;
  if (typeof builder === "function") {
    return builder(partDef, canvases, inst);
  }
  return buildGenericUnknownPart(partDef, inst);
}

/* ========================================================================= */
/* Optional .glb Model Loading (§17.4b & §18.2 Objects / Mounts / Pivots)    */
/* ========================================================================= */

export const MAX_GLB_FILE_BYTES = 300 * 1024;          // 300 KB per part file (§17.4b)
export const MAX_OBJECT_GLB_FILE_BYTES = 1024 * 1024;  // 1 MB per object file (§18.2)
export const MAX_GLB_TOTAL_BYTES = 8 * 1024 * 1024;    // 8 MB total models/ (§18.2)
export const MAX_GLB_SIZE_DEVIATION = 0.10;            // 10% max deviation

/**
 * Pure linear-interpolation & clamping helper for servo µs -> pivot angle (deg) (§18.3, §18.5).
 * - us === 0 (or <= 0 / invalid) -> 0 deg
 * - Clamps at both ends of map; linearly interpolates between adjacent [us, deg] points.
 */
export function evalServoMap(us, map) {
  const u = Number(us);
  if (!Number.isFinite(u) || u <= 0 || !Array.isArray(map) || map.length < 2) {
    return 0;
  }
  const first = map[0];
  const last = map[map.length - 1];
  if (u <= Number(first[0])) return Number(first[1]) || 0;
  if (u >= Number(last[0])) return Number(last[1]) || 0;
  for (let i = 0; i < map.length - 1; i++) {
    const u0 = Number(map[i][0]);
    const d0 = Number(map[i][1]);
    const u1 = Number(map[i + 1][0]);
    const d1 = Number(map[i + 1][1]);
    if (u >= u0 && u <= u1) {
      if (u1 === u0) return d0;
      const t = (u - u0) / (u1 - u0);
      return d0 + t * (d1 - d0);
    }
  }
  return Number(last[1]) || 0;
}

/**
 * Pure servo pulse (µs) -> horn angle (0..180 deg) per PROJECT_SPEC §13.6 & §19.3.
 * Servo without pulse (us = 0) holds 90°.
 */
export function servoUsToHornDeg(us) {
  const u = Number(us);
  if (!Number.isFinite(u) || u <= 0) return 90;
  return Math.max(0, Math.min(180, ((u - 500) / 2000) * 180));
}

/**
 * Compute surface attachment frame per PROJECT_SPEC §19.3:
 * - Origin at `at` (local coords of parent object)
 * - Local +Y = unit `normal`
 * - Local +Z = projection of parent's +Z onto surface plane (or parent's +Y if normal // ±Z),
 *   then rotated by `spinDeg` clockwise around `normal` (consistent with `rot`).
 * Returns { position, quaternion, matrix, basis: { x, y, z } }.
 */
export function computeSurfaceFrame(at, normal, spinDeg = 0) {
  const pos = new THREE.Vector3(Number(at?.[0]) || 0, Number(at?.[1]) || 0, Number(at?.[2]) || 0);
  const yAxis = new THREE.Vector3(Number(normal?.[0]) || 0, Number(normal?.[1]) || 0, Number(normal?.[2]) || 0);
  if (yAxis.lengthSq() < 1e-8) yAxis.set(0, 1, 0);
  else yAxis.normalize();

  const refZ = Math.abs(yAxis.z) > 0.999 ? new THREE.Vector3(0, 1, 0) : new THREE.Vector3(0, 0, 1);
  // Project refZ onto plane perpendicular to yAxis
  const zAxis = refZ.clone().addScaledVector(yAxis, -refZ.dot(yAxis));
  if (zAxis.lengthSq() < 1e-8) {
    zAxis.set(1, 0, 0).addScaledVector(yAxis, -yAxis.x);
  }
  zAxis.normalize();

  // Right-handed basis: x = y × z  (so x × y = z, det = +1)
  const xAxis = new THREE.Vector3().crossVectors(yAxis, zAxis).normalize();

  const basisMat = new THREE.Matrix4().makeBasis(xAxis, yAxis, zAxis);
  const spinRad = -THREE.MathUtils.degToRad((((Number(spinDeg) || 0) % 360) + 360) % 360);
  if (Math.abs(spinRad) > 1e-9) {
    basisMat.multiply(new THREE.Matrix4().makeRotationY(spinRad));
  }

  const quat = new THREE.Quaternion().setFromRotationMatrix(basisMat);
  const finalX = new THREE.Vector3(1, 0, 0).applyQuaternion(quat);
  const finalY = new THREE.Vector3(0, 1, 0).applyQuaternion(quat);
  const finalZ = new THREE.Vector3(0, 0, 1).applyQuaternion(quat);

  const matrix = new THREE.Matrix4().compose(pos, quat, new THREE.Vector3(1, 1, 1));
  return {
    position: pos,
    quaternion: quat,
    matrix,
    basis: {
      x: [Math.round(finalX.x * 1e4) / 1e4, Math.round(finalX.y * 1e4) / 1e4, Math.round(finalX.z * 1e4) / 1e4],
      y: [Math.round(finalY.x * 1e4) / 1e4, Math.round(finalY.y * 1e4) / 1e4, Math.round(finalY.z * 1e4) / 1e4],
      z: [Math.round(finalZ.x * 1e4) / 1e4, Math.round(finalZ.y * 1e4) / 1e4, Math.round(finalZ.z * 1e4) / 1e4],
    },
  };
}

/* ========================================================================= */
/* Procedural Material Primitives (§19.2: panel, block, bar, visual)         */
/* ========================================================================= */

export const PRIM_MATERIALS = {
  foam: { label: "Fomex", defaultColor: "#ffffff", edgeColor: "#cbd5e1", transparent: false, opacity: 1.0 },
  mdf: { label: "Gỗ MDF", defaultColor: "#c49a6c", edgeColor: "#8f653a", transparent: false, opacity: 1.0 },
  acrylic: { label: "Mica trong", defaultColor: "#d8f3ff", edgeColor: "#93c5fd", transparent: true, opacity: 0.34 },
  plastic: { label: "Nhựa", defaultColor: "#3b82f6", edgeColor: "#1d4ed8", transparent: false, opacity: 1.0 },
};

/**
 * Compute 3D bounding dimensions [W, H, D] in mm for any prim definition (§19.2 & §19.2b).
 */
export function computePrimSize(prim) {
  if (!prim || typeof prim !== "object") return [100, 100, 100];
  if (prim.type === "panel") {
    const w = Math.max(5, Math.min(1000, Number(prim.size?.[0]) || 200));
    const d = Math.max(5, Math.min(1000, Number(prim.size?.[1]) || 150));
    const h = Math.max(1, Math.min(20, Number(prim.thick) || 5));
    return [w, h, d];
  }
  if (prim.type === "bar") {
    const w = Math.max(5, Math.min(1000, Number(prim.size?.[0]) || 150));
    const d = Math.max(5, Math.min(1000, Number(prim.size?.[1]) || 15));
    const h = Math.max(1, Math.min(20, Number(prim.thick) || 3));
    return [w, h, d];
  }
  if (prim.type === "block") {
    const w = Math.max(2, Math.min(1000, Number(prim.size?.[0]) || 50));
    const h = Math.max(2, Math.min(1000, Number(prim.size?.[1]) || 50));
    const d = Math.max(2, Math.min(1000, Number(prim.size?.[2]) || 50));
    return [w, h, d];
  }
  if (prim.type === "visual") {
    const def = getVisualPartDef(prim.ref);
    const fallback = def ? def.size : [30, 10, 20];
    if (Array.isArray(prim.size) && prim.size.length >= 3) {
      return [
        Math.max(1, Math.min(1000, Number(prim.size[0]) || fallback[0])),
        Math.max(1, Math.min(1000, Number(prim.size[1]) || fallback[1])),
        Math.max(1, Math.min(1000, Number(prim.size[2]) || fallback[2])),
      ];
    }
    return [...fallback];
  }
  return [100, 100, 100];
}

/**
 * Compute Y lift needed after rotating a bottom-centered box [W, H, D] around X by `tiltDeg`
 * so its lowest point rests cleanly on y = 0 (table or parent surface).
 */
export function computeTiltLiftY(size, tiltDeg) {
  const t = Number(tiltDeg) || 0;
  if (Math.abs(t % 360) < 1e-6) return 0;
  const h = Number(size?.[1]) || 0;
  const d = Number(size?.[2]) || 0;
  const rad = THREE.MathUtils.degToRad(t);
  const c = Math.cos(rad);
  const s = Math.sin(rad);
  // 4 corners in YZ plane: (0, -d/2), (0, +d/2), (h, -d/2), (h, +d/2)
  // Rotation around +X: y' = y*cos - z*sin
  const ys = [
    0 * c - (-d / 2) * s,
    0 * c - (d / 2) * s,
    h * c - (-d / 2) * s,
    h * c - (d / 2) * s,
  ];
  const minY = Math.min(...ys);
  return minY < 0 ? -minY : 0;
}

/**
 * Build procedural 3D mesh for objects[].prim (panel, block, bar, visual) (§19.2 & §19.2b).
 * Origin at bottom center (y = 0), +Y up, +Z front.
 */
export function buildPrim3D(prim, displayName = "", glbEntry = null) {
  if (prim?.type === "visual") {
    return buildVisualPart3D(prim, displayName, glbEntry);
  }
  const [W, H, D] = computePrimSize(prim);
  const matKey = PRIM_MATERIALS[prim?.material] ? prim.material : "foam";
  const preset = PRIM_MATERIALS[matKey];
  const faceColor = new THREE.Color(
    typeof prim?.color === "string" && /^#[0-9a-fA-F]{6}$/.test(prim.color) ? prim.color : preset.defaultColor
  );
  // Subtle darker/gray edge color so foamcore thickness and stacked plates stand out sharply (§19.2)
  const edgeColor =
    matKey === "foam" && faceColor.getHex() === 0xffffff
      ? new THREE.Color(preset.edgeColor)
      : faceColor.clone().multiplyScalar(0.84);

  const mkMat = (col) =>
    new THREE.MeshLambertMaterial({
      color: col,
      transparent: preset.transparent,
      opacity: preset.opacity,
      depthWrite: !preset.transparent,
    });

  const faceMat = mkMat(faceColor);
  const edgeMat = mkMat(edgeColor);
  // BoxGeometry material groups: +x, -x, +y, -y, +z, -z
  const mats = [edgeMat, edgeMat, faceMat, faceMat, edgeMat, edgeMat];
  const mesh = new THREE.Mesh(new THREE.BoxGeometry(W, H, D), mats);
  mesh.position.set(0, H / 2, 0);
  mesh.name = prim?.type || "prim";
  mesh.userData = {
    _origOpacity: preset.opacity,
    _origTransparent: preset.transparent,
    _origDepthWrite: !preset.transparent,
  };

  const group = new THREE.Group();
  group.add(mesh);

  // Subtle edge outline so white-on-white foamcore walls (5-sided box!) are crystal clear
  const outlineColor = matKey === "acrylic" ? 0x93c5fd : 0x94a3b8;
  const outline = new THREE.LineSegments(
    new THREE.EdgesGeometry(new THREE.BoxGeometry(W, H, D)),
    new THREE.LineBasicMaterial({ color: outlineColor, transparent: true, opacity: matKey === "acrylic" ? 0.65 : 0.45 })
  );
  outline.position.set(0, H / 2, 0);
  group.add(outline);

  return {
    group,
    size: [W, H, D],
    source: "prim",
    isPrim: true,
    isAcrylic: matKey === "acrylic",
    mountNodes: new Map(),
    pivotNodes: new Map(),
    shellMeshes: [mesh],
  };
}

function isSafeRelativeModelFile(file) {
  if (typeof file !== "string") return false;
  const trimmed = file.trim();
  if (!trimmed || trimmed.startsWith("/") || trimmed.startsWith("\\")) return false;
  if (/^[a-zA-Z][a-zA-Z0-9+.-]*:/.test(trimmed)) return false;
  if (trimmed.includes("..")) return false;
  return true;
}

/**
 * Validate model footprint (X width, Z depth) against parts3d.js expectedSize [w, h, d].
 * Returns { ok, reason, actualSize, deviationX, deviationZ }.
 */
export function validateGlbSize(bboxSize, expectedSize, maxDev = MAX_GLB_SIZE_DEVIATION) {
  const ax = Number(bboxSize?.x) || 0;
  const ay = Number(bboxSize?.y) || 0;
  const az = Number(bboxSize?.z) || 0;
  if (ax <= 0 || ay <= 0 || az <= 0 || !Number.isFinite(ax) || !Number.isFinite(ay) || !Number.isFinite(az)) {
    return { ok: false, reason: "bounding box rỗng hoặc không hợp lệ", actualSize: [ax, ay, az] };
  }
  const expW = Number(expectedSize?.[0]) || 0;
  const expH = Number(expectedSize?.[1]) || 0;
  const expD = Number(expectedSize?.[2]) || 0;
  if (expW > 0 && expD > 0) {
    const devX = Math.abs(ax - expW) / expW;
    const devZ = Math.abs(az - expD) / expD;
    if (devX > maxDev || devZ > maxDev) {
      return {
        ok: false,
        reason: `kích thước thân (${ax.toFixed(2)}×${az.toFixed(2)} mm) lệch > ${Math.round(maxDev * 100)}% so với parts3d.js (${expW}×${expD} mm)`,
        actualSize: [ax, ay, az],
        deviationX: devX,
        deviationZ: devZ,
      };
    }
    if (expH > 0 && ay > Math.max(expH * 5, 120)) {
      return {
        ok: false,
        reason: `chiều cao model (${ay.toFixed(2)} mm) bất thường so với parts3d.js (${expH} mm)`,
        actualSize: [ax, ay, az],
        deviationX: devX,
        deviationZ: devZ,
      };
    }
    return { ok: true, actualSize: [ax, ay, az], deviationX: devX, deviationZ: devZ };
  }
  return { ok: true, actualSize: [ax, ay, az], deviationX: 0, deviationZ: 0 };
}

/**
 * Validate object bounding box [x, y, z] against manifest size [sx, sy, sz] (§18.2: > 10% rejected).
 */
export function validateObjectGlbSize(bboxSize, expectedSize, maxDev = MAX_GLB_SIZE_DEVIATION) {
  const ax = Number(bboxSize?.x) || 0;
  const ay = Number(bboxSize?.y) || 0;
  const az = Number(bboxSize?.z) || 0;
  if (ax <= 0 || ay <= 0 || az <= 0 || !Number.isFinite(ax) || !Number.isFinite(ay) || !Number.isFinite(az)) {
    return { ok: false, reason: "bounding box vật thể rỗng hoặc không hợp lệ", actualSize: [ax, ay, az] };
  }
  if (Array.isArray(expectedSize) && expectedSize.length >= 3) {
    const [ex, ey, ez] = expectedSize.map(Number);
    if (ex > 0 && ey > 0 && ez > 0) {
      const dx = Math.abs(ax - ex) / ex;
      const dy = Math.abs(ay - ey) / ey;
      const dz = Math.abs(az - ez) / ez;
      if (dx > maxDev || dy > maxDev || dz > maxDev) {
        return {
          ok: false,
          reason: `kích thước vật thể (${ax.toFixed(1)}×${ay.toFixed(1)}×${az.toFixed(1)} mm) lệch > ${Math.round(maxDev * 100)}% so với manifest (${ex}×${ey}×${ez} mm)`,
          actualSize: [ax, ay, az],
        };
      }
    }
  }
  return { ok: true, actualSize: [ax, ay, az] };
}

/**
 * Extract mount_* and pivot_* node descriptors from a parsed object glTF scene (§18.2).
 */
export function extractObjectNodes(gltfScene, yOffset = 0) {
  const mounts = [];
  const pivots = [];
  if (!gltfScene) return { mounts, pivots };
  gltfScene.updateMatrixWorld(true);
  const invRoot = new THREE.Matrix4().copy(gltfScene.matrixWorld).invert();
  const relMat = new THREE.Matrix4();
  const pos = new THREE.Vector3();
  const quat = new THREE.Quaternion();
  const scl = new THREE.Vector3();

  gltfScene.traverse((obj) => {
    const name = typeof obj.name === "string" ? obj.name : "";
    if (!name) return;
    if (/^mount_/i.test(name)) {
      relMat.multiplyMatrices(invRoot, obj.matrixWorld);
      relMat.decompose(pos, quat, scl);
      mounts.push({
        name,
        pos: [
          Math.round(pos.x * 1000) / 1000,
          Math.round((pos.y + yOffset) * 1000) / 1000,
          Math.round(pos.z * 1000) / 1000,
        ],
        quat: [quat.x, quat.y, quat.z, quat.w],
        extras: obj.userData && typeof obj.userData === "object" ? { ...obj.userData } : {},
      });
    } else if (/^pivot_/i.test(name)) {
      relMat.multiplyMatrices(invRoot, obj.matrixWorld);
      relMat.decompose(pos, quat, scl);
      const ex = obj.userData && typeof obj.userData === "object" ? { ...obj.userData } : {};
      const minDeg = Number.isFinite(Number(ex.min_deg)) ? Number(ex.min_deg) : -90;
      const maxDeg = Number.isFinite(Number(ex.max_deg)) ? Number(ex.max_deg) : 0;
      pivots.push({
        name,
        pos: [
          Math.round(pos.x * 1000) / 1000,
          Math.round((pos.y + yOffset) * 1000) / 1000,
          Math.round(pos.z * 1000) / 1000,
        ],
        minDeg,
        maxDeg,
        extras: ex,
      });
    }
  });
  return { mounts, pivots };
}

/**
 * Fallback labeled gray box for missing or failed object models (§18.3).
 * Never deletes the object from scene.json.
 */
export function buildObjectFallback3D(objDef, manifestEntry = null) {
  const sz = Array.isArray(manifestEntry?.size) && manifestEntry.size.length >= 3
    ? manifestEntry.size.map((v) => Math.max(10, Number(v) || 100))
    : [100, 100, 100];
  const [w, h, d] = sz;
  const group = new THREE.Group();
  const mat = new THREE.MeshStandardMaterial({
    color: 0x64748b,
    roughness: 0.72,
    metalness: 0.08,
  });
  const mesh = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat);
  mesh.name = objDef?.model || "object_fallback";
  mesh.position.set(0, h / 2, 0);
  group.add(mesh);

  const { tex } = makeLabelTexture(`${objDef?.name || objDef?.model || "Vật thể"}\n(chưa nạp model)`, {
    bg: "#334155",
    fg: "#f8fafc",
    w: 256,
    h: 128,
    fontSize: 26,
  });
  const topLbl = new THREE.Mesh(
    new THREE.PlaneGeometry(Math.min(w * 0.85, 160), Math.min(d * 0.5, 80)),
    new THREE.MeshBasicMaterial({ map: tex })
  );
  topLbl.rotation.x = -Math.PI / 2;
  topLbl.position.set(0, h + 0.15, 0);
  group.add(topLbl);

  return {
    group,
    size: [w, h, d],
    source: "fallback",
    mountNodes: new Map(),
    pivotNodes: new Map(),
    shellMeshes: [mesh],
  };
}

/**
 * Instantiate an independent cloned 3D object from a validated cached object GLB entry (§18.2).
 */
export function buildObject3DFromGlb(modelEntry) {
  const group = new THREE.Group();
  const cloned = modelEntry.templateScene.clone(true);
  if (modelEntry.yOffset) {
    cloned.position.y += modelEntry.yOffset;
  }

  const mountNodes = new Map();
  const pivotNodes = new Map();
  const shellMeshes = [];

  cloned.traverse((obj) => {
    const name = typeof obj.name === "string" ? obj.name : "";
    if (obj.isMesh) {
      const convertFastMat = (m) => {
        if (!m) return m;
        if (!m.map && !m.normalMap && m.isMeshStandardMaterial) {
          return new THREE.MeshLambertMaterial({
            color: m.color ? m.color.clone() : new THREE.Color(0xcccccc),
            emissive: m.emissive ? m.emissive.clone() : new THREE.Color(0x000000),
            transparent: Boolean(m.transparent) || (m.opacity !== undefined && m.opacity < 1),
            opacity: m.opacity ?? 1,
            side: m.side,
            depthWrite: m.depthWrite,
          });
        }
        return m.clone();
      };
      if (Array.isArray(obj.material)) {
        obj.material = obj.material.map(convertFastMat);
      } else if (obj.material) {
        obj.material = convertFastMat(obj.material);
      }
      obj.userData = {
        ...(obj.userData || {}),
        _origOpacity: Array.isArray(obj.material) ? 1 : obj.material?.opacity ?? 1,
        _origTransparent: Array.isArray(obj.material) ? false : Boolean(obj.material?.transparent),
        _origDepthWrite: Array.isArray(obj.material) ? true : obj.material?.depthWrite !== false,
      };
      shellMeshes.push(obj);
    }
    if (/^mount_/i.test(name)) {
      mountNodes.set(name.toLowerCase(), obj);
    } else if (/^pivot_/i.test(name)) {
      const ex = obj.userData && typeof obj.userData === "object" ? obj.userData : {};
      const minDeg = Number.isFinite(Number(ex.min_deg)) ? Number(ex.min_deg) : -90;
      const maxDeg = Number.isFinite(Number(ex.max_deg)) ? Number(ex.max_deg) : 0;
      pivotNodes.set(name.toLowerCase(), {
        name,
        node: obj,
        origRotX: obj.rotation.x || 0,
        minDeg,
        maxDeg,
      });
    }
  });

  group.add(cloned);
  return {
    group,
    size: [...modelEntry.size],
    source: "glb",
    modelFile: modelEntry.file,
    mountNodes,
    pivotNodes,
    shellMeshes,
  };
}

/**
 * Extract empty anchor_<role> nodes from a parsed glTF scene in model-root coordinates
 * (shifted by yOffset so the model sits cleanly on table Y = 0).
 */
export function extractAnchorNodes(gltfScene, yOffset = 0) {
  const anchors = {};
  if (!gltfScene) return anchors;
  gltfScene.updateMatrixWorld(true);
  const invRoot = new THREE.Matrix4().copy(gltfScene.matrixWorld).invert();
  const pos = new THREE.Vector3();

  gltfScene.traverse((obj) => {
    const name = typeof obj.name === "string" ? obj.name : "";
    if (!/^anchor_/i.test(name)) return;
    const roleKey = name.slice(7).trim().toLowerCase();
    if (!roleKey) return;
    obj.getWorldPosition(pos);
    pos.applyMatrix4(invRoot);
    anchors[roleKey] = [
      Math.round(pos.x * 1000) / 1000,
      Math.round((pos.y + yOffset) * 1000) / 1000,
      Math.round(pos.z * 1000) / 1000,
    ];
  });
  return anchors;
}

/**
 * Instantiate an independent cloned 3D part from a validated cached GLB model entry,
 * merging anchor_<role> overrides on top of procedural anchors.
 */
export function buildPart3DFromGlb(modelEntry, partDef, proceduralBuilt) {
  const group = new THREE.Group();
  const cloned = modelEntry.templateScene.clone(true);
  cloned.position.y += modelEntry.yOffset;

  // Clone materials on named pin_<role> meshes so per-instance wiring highlights stay isolated
  const pinVisualMats = new Map();
  cloned.traverse((obj) => {
    if (!obj.isMesh || !obj.material) return;
    const toFastPartMat = (m) => {
      if (m && !m.map && !m.normalMap && m.isMeshStandardMaterial) {
        return new THREE.MeshLambertMaterial({
          color: m.color ? m.color.clone() : new THREE.Color(0xcccccc),
          emissive: m.emissive ? m.emissive.clone() : new THREE.Color(0x000000),
          emissiveIntensity: m.emissiveIntensity ?? 0,
          transparent: Boolean(m.transparent),
          opacity: m.opacity ?? 1,
        });
      }
      return m ? m.clone() : m;
    };
    const name = typeof obj.name === "string" ? obj.name : "";
    const m = /^pin_(.+)$/i.exec(name);
    if (Array.isArray(obj.material)) {
      obj.material = obj.material.map(toFastPartMat);
    } else {
      obj.material = toFastPartMat(obj.material);
      if (m) {
        const roleKey = m[1].trim().toLowerCase();
        pinVisualMats.set(roleKey, {
          mat: obj.material,
          origColor: obj.material.color ? obj.material.color.clone() : null,
          origEmissive: obj.material.emissive ? obj.material.emissive.clone() : null,
          origEmissiveIntensity: obj.material.emissiveIntensity ?? 0,
        });
      }
    }
  });
  group.add(cloned);

  // Merge anchors: GLB anchor_<role> (case-insensitive) overrides procedural anchor;
  // any catalog pin missing from GLB keeps parts3d.js anchor (§17.4b).
  const mergedAnchors = { ...(proceduralBuilt?.anchors || {}) };
  const catalogPins = Array.isArray(partDef?.pins) ? partDef.pins : [];
  for (const pinDef of catalogPins) {
    const role = pinDef.role;
    const glbAnchor = modelEntry.anchors[String(role || "").toLowerCase()];
    if (glbAnchor) {
      mergedAnchors[role] = [...glbAnchor];
    }
  }

  return {
    group,
    size: [...modelEntry.size],
    anchors: mergedAnchors,
    source: "glb",
    modelFile: modelEntry.file,
    glbAnchors: { ...modelEntry.anchors },
    pinVisualMats,
    updateState() {},
  };
}

class GlbModelManager {
  constructor(baseUrl = "models/") {
    this.baseUrl = baseUrl;
    this.loader = new GLTFLoader();
    this._manifestPromise = null;
    this._manifest = undefined; // undefined = unloaded, null = missing/invalid, object = loaded
    this._cache = new Map();    // key -> { status: "ok"|"failed"|"none", ... }
    this._pending = new Map();  // key -> Promise
    this._totalBytes = 0;
    this._listeners = new Set();
  }

  onLoaded(fn) {
    if (typeof fn === "function") this._listeners.add(fn);
    return () => this._listeners.delete(fn);
  }

  _emitLoaded(key, entry) {
    for (const fn of this._listeners) {
      try {
        fn(key, entry);
      } catch (_err) {
        // Never break scene updates from listener errors
      }
    }
  }

  reset({ baseUrl = null } = {}) {
    if (typeof baseUrl === "string") this.baseUrl = baseUrl;
    this._manifestPromise = null;
    this._manifest = undefined;
    this._cache.clear();
    this._pending.clear();
    this._totalBytes = 0;
  }

  getCached(key) {
    return this._cache.get(key) || null;
  }

  getStatus(key) {
    const entry = this._cache.get(key);
    if (!entry) return { status: this._pending.has(key) ? "loading" : "idle" };
    return {
      status: entry.status,
      kind: entry.kind || "part",
      file: entry.file || null,
      byteLength: entry.byteLength || 0,
      size: entry.size ? [...entry.size] : null,
      anchors: entry.anchors ? { ...entry.anchors } : null,
      mounts: Array.isArray(entry.mounts) ? entry.mounts.map((m) => ({ ...m })) : null,
      pivots: Array.isArray(entry.pivots) ? entry.pivots.map((p) => ({ ...p })) : null,
      yOffset: entry.yOffset ?? 0,
      reason: entry.reason || null,
      verified: Boolean(entry.verified),
    };
  }

  async whenIdle() {
    if (this._manifestPromise) {
      try {
        await this._manifestPromise;
      } catch (_err) {}
    }
    while (this._pending.size > 0) {
      const list = Array.from(this._pending.values());
      await Promise.allSettled(list);
    }
  }

  async loadManifest() {
    if (this._manifest !== undefined) return this._manifest;
    if (this._manifestPromise) return this._manifestPromise;

    const url = `${this.baseUrl}manifest.json`;
    this._manifestPromise = (async () => {
      try {
        const res = await fetch(url, { cache: "no-store" });
        if (!res.ok) {
          if (res.status !== 404) {
            console.warn(`[models] Không đọc được ${url} (HTTP ${res.status}); dùng hình dựng bằng code.`);
          }
          this._manifest = null;
          return null;
        }
        const data = await res.json();
        if (!data || typeof data !== "object" || typeof data.models !== "object" || data.models === null) {
          console.warn(`[models] ${url} sai định dạng; dùng hình dựng bằng code.`);
          this._manifest = null;
          return null;
        }
        this._manifest = data;
        return data;
      } catch (err) {
        console.warn(`[models] Lỗi nạp ${url}:`, err?.message || err);
        this._manifest = null;
        return null;
      } finally {
        this._manifestPromise = null;
      }
    })();

    return this._manifestPromise;
  }

  getObjectManifestEntries() {
    const out = {};
    const models = this._manifest?.models;
    if (!models || typeof models !== "object") return out;
    const ver = Number(this._manifest?.version) || 1;
    if (ver < 2) return out;
    for (const [key, spec] of Object.entries(models)) {
      if (!spec || typeof spec !== "object") continue;
      if (spec.kind === "object") {
        out[key] = {
          key,
          kind: "object",
          file: spec.file,
          name: spec.name || key,
          size: Array.isArray(spec.size) && spec.size.length >= 3 ? [...spec.size] : [100, 100, 100],
          preview: spec.preview || null,
          source: spec.source || "",
          license: spec.license || "",
        };
      }
    }
    return out;
  }

  getObjectStatus(modelKey) {
    return this.getStatus(`__obj__:${modelKey}`);
  }

  getCachedObject(modelKey) {
    return this._cache.get(`__obj__:${modelKey}`) || null;
  }

  getCachedVisual(ref) {
    return this._cache.get(`__vis__:${String(ref || "").toLowerCase()}`) || null;
  }

  ensureVisualModel(ref, expectedSize = null) {
    const cleanRef = String(ref || "").toLowerCase();
    if (!cleanRef) return null;
    const cacheKey = `__vis__:${cleanRef}`;
    if (this._cache.has(cacheKey)) return this._cache.get(cacheKey);
    if (this._pending.has(cacheKey)) return null;

    const task = (async () => {
      try {
        const manifest = await this.loadManifest();
        const spec = manifest?.models?.[cleanRef];
        if (!spec || typeof spec !== "object" || spec.kind !== "visual") {
          const entry = { status: "none" };
          this._cache.set(cacheKey, entry);
          return entry;
        }
        if (!isSafeRelativeModelFile(spec.file)) {
          const entry = { status: "failed", reason: "đường dẫn không hợp lệ" };
          this._cache.set(cacheKey, entry);
          return entry;
        }
        const res = await fetch(`${this.baseUrl}${spec.file}`, { cache: "no-store" });
        if (!res.ok) {
          console.warn(`[models] Không nạp được visual ${cleanRef} (HTTP ${res.status}); dùng hình code.`);
          const entry = { status: "failed", reason: `HTTP ${res.status}` };
          this._cache.set(cacheKey, entry);
          return entry;
        }
        const buf = await res.arrayBuffer();
        if (buf.byteLength === 0 || buf.byteLength > MAX_GLB_FILE_BYTES) {
          console.warn(`[models] Bỏ qua visual ${cleanRef}: dung lượng không hợp lệ (${buf.byteLength} B > 300 KB).`);
          const entry = { status: "failed", reason: "vượt 300 KB" };
          this._cache.set(cacheKey, entry);
          return entry;
        }
        if (this._totalBytes + buf.byteLength > MAX_GLB_TOTAL_BYTES) {
          const entry = { status: "failed", reason: "tổng models/ vượt 8 MB" };
          this._cache.set(cacheKey, entry);
          return entry;
        }
        const gltf = await new Promise((resolve, reject) => {
          try {
            this.loader.parse(buf, this.baseUrl, resolve, reject);
          } catch (e) {
            reject(e);
          }
        });
        const gltfScene = gltf?.scene;
        if (!gltfScene) {
          const entry = { status: "failed", reason: "không có scene" };
          this._cache.set(cacheKey, entry);
          return entry;
        }
        gltfScene.updateMatrixWorld(true);
        const bbox = new THREE.Box3().setFromObject(gltfScene);
        const bboxSize = new THREE.Vector3();
        bbox.getSize(bboxSize);
        if (expectedSize) {
          const chk = validateGlbSize(bboxSize, expectedSize);
          if (!chk.ok) {
            console.warn(`[models] Bỏ qua visual ${cleanRef}: ${chk.reason}`);
            const entry = { status: "failed", reason: chk.reason };
            this._cache.set(cacheKey, entry);
            return entry;
          }
        }
        const yOffset = bbox.min.y < 0 ? -bbox.min.y : 0;
        this._totalBytes += buf.byteLength;
        const entry = {
          status: "ok",
          kind: "visual",
          file: spec.file,
          byteLength: buf.byteLength,
          templateScene: gltfScene,
          size: [bboxSize.x, bboxSize.y, bboxSize.z],
          yOffset,
        };
        this._cache.set(cacheKey, entry);
        this._emitLoaded(cacheKey, entry);
        return entry;
      } catch (err) {
        console.warn(`[models] Lỗi nạp visual ${cleanRef}:`, err?.message || err);
        const entry = { status: "failed", reason: err?.message || "lỗi" };
        this._cache.set(cacheKey, entry);
        return entry;
      } finally {
        this._pending.delete(cacheKey);
      }
    })();
    this._pending.set(cacheKey, task);
    return null;
  }

  ensureObjectModel(modelKey) {
    if (!modelKey) return null;
    const cacheKey = `__obj__:${modelKey}`;
    if (this._cache.has(cacheKey)) return this._cache.get(cacheKey);
    if (this._pending.has(cacheKey)) return null;

    const task = (async () => {
      try {
        const manifest = await this.loadManifest();
        const ver = Number(manifest?.version) || 1;
        const spec = ver >= 2 ? manifest?.models?.[modelKey] : null;
        if (!spec || typeof spec !== "object" || spec.kind !== "object") {
          const reason = `vật thể '${modelKey}' không có trong manifest.json`;
          console.warn(`[models] ${reason}; vẽ hộp xám dự phòng.`);
          const entry = { status: "failed", reason, size: [100, 100, 100], mounts: [], pivots: [] };
          this._cache.set(cacheKey, entry);
          this._emitLoaded(cacheKey, entry);
          return entry;
        }
        if (!isSafeRelativeModelFile(spec.file)) {
          const reason = `đường dẫn vật thể không hợp lệ (${spec.file})`;
          console.warn(`[models] Bỏ qua vật thể ${modelKey}: ${reason}`);
          const entry = { status: "failed", file: spec.file, reason, size: spec.size || [100, 100, 100], mounts: [], pivots: [] };
          this._cache.set(cacheKey, entry);
          this._emitLoaded(cacheKey, entry);
          return entry;
        }

        const fileUrl = `${this.baseUrl}${spec.file}`;
        const res = await fetch(fileUrl, { cache: "no-store" });
        if (!res.ok) {
          const reason = `HTTP ${res.status} khi tải ${fileUrl}`;
          console.warn(`[models] Không nạp được vật thể ${modelKey} (${reason}); vẽ hộp xám dự phòng.`);
          const entry = { status: "failed", file: spec.file, reason, size: spec.size || [100, 100, 100], mounts: [], pivots: [] };
          this._cache.set(cacheKey, entry);
          this._emitLoaded(cacheKey, entry);
          return entry;
        }

        const contentLenHeader = Number(res.headers?.get?.("content-length") || 0);
        if (contentLenHeader > MAX_OBJECT_GLB_FILE_BYTES) {
          const reason = `dung lượng ${contentLenHeader} B vượt quá giới hạn 1 MB của vật thể`;
          console.warn(`[models] Bỏ qua vật thể ${modelKey} (${spec.file}): ${reason}`);
          const entry = { status: "failed", file: spec.file, byteLength: contentLenHeader, reason, size: spec.size || [100, 100, 100], mounts: [], pivots: [] };
          this._cache.set(cacheKey, entry);
          this._emitLoaded(cacheKey, entry);
          return entry;
        }

        const buf = await res.arrayBuffer();
        const byteLength = buf.byteLength;
        if (byteLength === 0 || byteLength > MAX_OBJECT_GLB_FILE_BYTES) {
          const reason = byteLength === 0 ? "file rỗng (0 B)" : `dung lượng ${byteLength} B vượt quá giới hạn 1 MB của vật thể`;
          console.warn(`[models] Bỏ qua vật thể ${modelKey} (${spec.file}): ${reason}`);
          const entry = { status: "failed", file: spec.file, byteLength, reason, size: spec.size || [100, 100, 100], mounts: [], pivots: [] };
          this._cache.set(cacheKey, entry);
          this._emitLoaded(cacheKey, entry);
          return entry;
        }
        if (this._totalBytes + byteLength > MAX_GLB_TOTAL_BYTES) {
          const reason = `tổng dung lượng thư mục models/ vượt quá giới hạn 8 MB`;
          console.warn(`[models] Bỏ qua vật thể ${modelKey} (${spec.file}): ${reason}`);
          const entry = { status: "failed", file: spec.file, byteLength, reason, size: spec.size || [100, 100, 100], mounts: [], pivots: [] };
          this._cache.set(cacheKey, entry);
          this._emitLoaded(cacheKey, entry);
          return entry;
        }

        const gltf = await new Promise((resolve, reject) => {
          try {
            this.loader.parse(buf, this.baseUrl, resolve, reject);
          } catch (syncErr) {
            reject(syncErr);
          }
        });

        const gltfScene = gltf?.scene;
        if (!gltfScene) {
          const reason = "file .glb vật thể không có scene";
          console.warn(`[models] Bỏ qua vật thể ${modelKey}: ${reason}`);
          const entry = { status: "failed", file: spec.file, byteLength, reason, size: spec.size || [100, 100, 100], mounts: [], pivots: [] };
          this._cache.set(cacheKey, entry);
          this._emitLoaded(cacheKey, entry);
          return entry;
        }

        let meshCount = 0;
        gltfScene.traverse((o) => {
          if (o.isMesh && o.geometry) meshCount += 1;
        });
        if (meshCount === 0) {
          const reason = "file .glb vật thể không có mesh";
          console.warn(`[models] Bỏ qua vật thể ${modelKey}: ${reason}`);
          const entry = { status: "failed", file: spec.file, byteLength, reason, size: spec.size || [100, 100, 100], mounts: [], pivots: [] };
          this._cache.set(cacheKey, entry);
          this._emitLoaded(cacheKey, entry);
          return entry;
        }

        gltfScene.updateMatrixWorld(true);
        const bbox = new THREE.Box3().setFromObject(gltfScene);
        const bboxSize = new THREE.Vector3();
        bbox.getSize(bboxSize);

        const sizeCheck = validateObjectGlbSize(bboxSize, spec.size);
        if (!sizeCheck.ok) {
          console.warn(`[models] Bỏ qua vật thể ${modelKey} (${spec.file}): ${sizeCheck.reason}`);
          const entry = { status: "failed", file: spec.file, byteLength, reason: sizeCheck.reason, size: spec.size || [100, 100, 100], mounts: [], pivots: [] };
          this._cache.set(cacheKey, entry);
          this._emitLoaded(cacheKey, entry);
          return entry;
        }

        const yOffset = bbox.min.y < -0.5 ? -bbox.min.y : 0;
        const { mounts, pivots } = extractObjectNodes(gltfScene, yOffset);

        this._totalBytes += byteLength;
        const entry = {
          status: "ok",
          kind: "object",
          modelKey,
          file: spec.file,
          name: spec.name || modelKey,
          byteLength,
          templateScene: gltfScene,
          size: sizeCheck.actualSize,
          yOffset,
          mounts,
          pivots,
        };
        this._cache.set(cacheKey, entry);
        this._emitLoaded(cacheKey, entry);
        return entry;
      } catch (err) {
        const reason = err?.message || String(err || "lỗi nạp .glb vật thể");
        console.warn(`[models] Lỗi nạp vật thể ${modelKey}: ${reason}; vẽ hộp xám dự phòng.`);
        const entry = { status: "failed", reason, size: [100, 100, 100], mounts: [], pivots: [] };
        this._cache.set(cacheKey, entry);
        this._emitLoaded(cacheKey, entry);
        return entry;
      } finally {
        this._pending.delete(cacheKey);
      }
    })();

    this._pending.set(cacheKey, task);
    return null;
  }

  ensureModel(key, expectedSize, { allowKinds = ["part", "board"] } = {}) {
    if (!key) return null;
    if (this._cache.has(key)) return this._cache.get(key);
    if (this._pending.has(key)) return null;

    const task = (async () => {
      try {
        const manifest = await this.loadManifest();
        const spec = manifest?.models?.[key];
        if (!spec || typeof spec !== "object") {
          const entry = { status: "none" };
          this._cache.set(key, entry);
          return entry;
        }
        if (spec.kind && !allowKinds.includes(spec.kind)) {
          const entry = { status: "none" };
          this._cache.set(key, entry);
          return entry;
        }
        if (!isSafeRelativeModelFile(spec.file)) {
          const reason = `đường dẫn model không hợp lệ (${spec.file})`;
          console.warn(`[models] Bỏ qua ${key}: ${reason}`);
          const entry = { status: "failed", file: spec.file, reason };
          this._cache.set(key, entry);
          return entry;
        }

        const fileUrl = `${this.baseUrl}${spec.file}`;
        const res = await fetch(fileUrl, { cache: "no-store" });
        if (!res.ok) {
          const reason = `HTTP ${res.status} khi tải ${fileUrl}`;
          console.warn(`[models] Không nạp được ${key} (${reason}); giữ hình dựng bằng code.`);
          const entry = { status: "failed", file: spec.file, reason };
          this._cache.set(key, entry);
          return entry;
        }

        const contentLenHeader = Number(res.headers?.get?.("content-length") || 0);
        if (contentLenHeader > MAX_GLB_FILE_BYTES) {
          const reason = `dung lượng ${contentLenHeader} B vượt quá giới hạn 300 KB`;
          console.warn(`[models] Bỏ qua ${key} (${spec.file}): ${reason}`);
          const entry = { status: "failed", file: spec.file, byteLength: contentLenHeader, reason };
          this._cache.set(key, entry);
          return entry;
        }

        const buf = await res.arrayBuffer();
        const byteLength = buf.byteLength;
        if (byteLength === 0) {
          const reason = "file rỗng (0 B)";
          console.warn(`[models] Bỏ qua ${key} (${spec.file}): ${reason}`);
          const entry = { status: "failed", file: spec.file, byteLength, reason };
          this._cache.set(key, entry);
          return entry;
        }
        if (byteLength > MAX_GLB_FILE_BYTES) {
          const reason = `dung lượng ${byteLength} B vượt quá giới hạn 300 KB`;
          console.warn(`[models] Bỏ qua ${key} (${spec.file}): ${reason}`);
          const entry = { status: "failed", file: spec.file, byteLength, reason };
          this._cache.set(key, entry);
          return entry;
        }
        if (this._totalBytes + byteLength > MAX_GLB_TOTAL_BYTES) {
          const reason = `tổng dung lượng thư mục models/ vượt quá giới hạn 8 MB`;
          console.warn(`[models] Bỏ qua ${key} (${spec.file}): ${reason}`);
          const entry = { status: "failed", file: spec.file, byteLength, reason };
          this._cache.set(key, entry);
          return entry;
        }

        const gltf = await new Promise((resolve, reject) => {
          try {
            this.loader.parse(buf, this.baseUrl, resolve, reject);
          } catch (syncErr) {
            reject(syncErr);
          }
        });

        const gltfScene = gltf?.scene;
        if (!gltfScene) {
          const reason = "file .glb không có scene";
          console.warn(`[models] Bỏ qua ${key} (${spec.file}): ${reason}`);
          const entry = { status: "failed", file: spec.file, byteLength, reason };
          this._cache.set(key, entry);
          return entry;
        }

        let meshCount = 0;
        gltfScene.traverse((o) => {
          if (o.isMesh && o.geometry) meshCount += 1;
        });
        if (meshCount === 0) {
          const reason = "file .glb không có mesh";
          console.warn(`[models] Bỏ qua ${key} (${spec.file}): ${reason}`);
          const entry = { status: "failed", file: spec.file, byteLength, reason };
          this._cache.set(key, entry);
          return entry;
        }

        gltfScene.updateMatrixWorld(true);
        const bbox = new THREE.Box3().setFromObject(gltfScene);
        const bboxSize = new THREE.Vector3();
        bbox.getSize(bboxSize);

        const sizeCheck = validateGlbSize(bboxSize, expectedSize);
        if (!sizeCheck.ok) {
          console.warn(`[models] Bỏ qua ${key} (${spec.file}): ${sizeCheck.reason}`);
          const entry = { status: "failed", file: spec.file, byteLength, reason: sizeCheck.reason };
          this._cache.set(key, entry);
          return entry;
        }

        // Lift model so lowest point sits on table plane Y = 0 without clipping below mat
        const yOffset = bbox.min.y < 0 ? -bbox.min.y : 0;
        const anchors = extractAnchorNodes(gltfScene, yOffset);

        this._totalBytes += byteLength;
        const entry = {
          status: "ok",
          file: spec.file,
          byteLength,
          verified: Boolean(spec.verified),
          templateScene: gltfScene,
          size: sizeCheck.actualSize,
          yOffset,
          anchors,
        };
        this._cache.set(key, entry);
        this._emitLoaded(key, entry);
        return entry;
      } catch (err) {
        const reason = err?.message || String(err || "lỗi nạp .glb");
        console.warn(`[models] Lỗi nạp model ${key}: ${reason}; giữ hình dựng bằng code.`);
        const entry = { status: "failed", reason };
        this._cache.set(key, entry);
        return entry;
      } finally {
        this._pending.delete(key);
      }
    })();

    this._pending.set(key, task);
    return null;
  }
}

export const modelManager = new GlbModelManager("models/");
