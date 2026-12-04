/**
 * Phase F2 (§17): 3D Workbench Renderer & Interaction Layer on top of F1's ProjectStore.
 * - 1 Three.js unit = 1 mm, table plane Y = 0.
 * - scene.pos [x, y, z?] <-> Three.js (X, Y, Z) = (x, z ?? 0, y).
 * - rot (deg) clockwise looking from +Y down -> rotation.y = -degToRad(rot).
 * - All mutations go through ProjectStore commands (shared Undo/Redo with 2D).
 * - On-demand rendering (renders only when dirty, stops when tab hidden).
 * - Automatic 2D fallback on missing WebGL or webglcontextlost.
 * - Mandatory test hook: window.__vhalScene3d { ready, mode, frames, fps, screenPos }.
 */
import * as THREE from "./vendor/three/three.module.min.js";
import { OrbitControls } from "./vendor/three/OrbitControls.js";
import {
  buildPart3D,
  buildPart3DFromGlb,
  buildObject3DFromGlb,
  buildObjectFallback3D,
  buildPrim3D,
  buildVisualPart3D,
  getVisualPartDef,
  VISUAL_PARTS_CATALOG,
  computePrimSize,
  computeTiltLiftY,
  computeSurfaceFrame,
  servoUsToHornDeg,
  PRIM_MATERIALS,
  getBoardLayout,
  modelManager,
  PARTS3D_REGISTRY,
  validateGlbSize,
  validateObjectGlbSize,
  extractAnchorNodes,
  extractObjectNodes,
  evalServoMap,
  MAX_GLB_FILE_BYTES,
  MAX_OBJECT_GLB_FILE_BYTES,
  MAX_GLB_TOTAL_BYTES,
  MAX_GLB_SIZE_DEVIATION,
} from "./parts3d.js";

const WIRE_COLORS = [
  "#38bdf8",
  "#34d399",
  "#facc15",
  "#f97316",
  "#a78bfa",
  "#f472b6",
  "#22d3ee",
  "#fb7185",
];
const POWER_RAIL_COLORS = {
  "3V3": "#ef4444",
  "5V": "#f97316",
  VIN: "#dc2626",
  GND: "#94a3b8",
};
const CONNECTABLE_POWER_RAILS = new Set(["3V3", "5V", "GND", "VIN"]);
const DISPLAY_POWER_LABELS = new Set([
  "3V3", "5V", "GND", "VIN", "E5V", "IOREF", "AREF", "AVDD", "AGND", "U5V", "VBAT", "VDD", "RESET",
  "VBUS", "VSYS", "3V3_EN", "ADC_VREF", "RUN", "NRST", "5V_EXT", "5V_STLK",
]);

function resolvePowerRail(pinName, profile = null) {
  if (!pinName) return null;
  const raw = String(pinName);
  const up = raw.toUpperCase();
  const pr = profile?.power_rails;
  if (pr && typeof pr === "object") {
    const mapped = pr[raw] ?? pr[up];
    return mapped ? String(mapped).toUpperCase() : null;
  }
  return CONNECTABLE_POWER_RAILS.has(up) ? up : null;
}

function hashColor(str) {
  let h = 0;
  const s = String(str || "");
  for (let i = 0; i < s.length; i++) {
    h = (h * 31 + s.charCodeAt(i)) >>> 0;
  }
  return WIRE_COLORS[h % WIRE_COLORS.length];
}

export function sceneToWorld(pos) {
  const x = Number(pos?.[0]) || 0;
  const z = Number(pos?.[1]) || 0;
  const y = Array.isArray(pos) && pos.length >= 3 && Number.isFinite(Number(pos[2])) ? Number(pos[2]) : 0;
  return [x, y, z];
}

export function worldToScene(wx, wz, prevPos = null) {
  const x = Math.round(Number(wx) || 0);
  const y = Math.round(Number(wz) || 0);
  if (Array.isArray(prevPos) && prevPos.length >= 3 && Number.isFinite(Number(prevPos[2]))) {
    return [x, y, Math.round(Number(prevPos[2]))];
  }
  return [x, y];
}

export function rotDegToY(deg) {
  return -THREE.MathUtils.degToRad(((Number(deg) || 0) % 360 + 360) % 360);
}

function pinMatchesNeed(pinInfo, need) {
  if (!pinInfo) return false;
  const caps = Array.isArray(pinInfo.caps) ? pinInfo.caps : [];
  const hasCaps = caps.length > 0;
  const isOut = (!hasCaps || caps.includes("gpio")) && !caps.includes("input_only");
  const isDigital = !hasCaps || caps.includes("gpio") || caps.includes("input_only");
  if (need === "adc") return caps.includes("adc");
  if (need === "pwm") return caps.includes("pwm") || isOut;
  if (need === "out") return isOut;
  return isDigital; // "in" or unspecified (excludes ADC-only pins like Nano A6/A7)
}

function makeBoardLabelTexture(text, bg = "#1e293b", fg = "#f8fafc") {
  const c = document.createElement("canvas");
  c.width = 256;
  c.height = 96;
  const ctx = c.getContext("2d");
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, c.width, c.height);
  ctx.fillStyle = fg;
  ctx.font = "700 32px ui-monospace, Consolas, monospace";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(String(text || "").slice(0, 16), c.width / 2, c.height / 2);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function makeMountSprite(label) {
  const c = document.createElement("canvas");
  c.width = 192;
  c.height = 56;
  const ctx = c.getContext("2d");
  ctx.fillStyle = "rgba(15, 23, 42, 0.88)";
  ctx.fillRect(2, 2, c.width - 4, c.height - 4);
  ctx.strokeStyle = "#38bdf8";
  ctx.lineWidth = 3;
  ctx.strokeRect(2, 2, c.width - 4, c.height - 4);
  ctx.fillStyle = "#e0f2fe";
  ctx.font = "700 26px ui-monospace, Consolas, monospace";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(String(label || "").slice(0, 14), c.width / 2, c.height / 2);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  const mat = new THREE.SpriteMaterial({ map: tex, depthTest: false, transparent: true });
  const sprite = new THREE.Sprite(mat);
  sprite.scale.set(22, 6.4, 1);
  sprite.renderOrder = 999;
  return sprite;
}

function makeNodeLabelSprite(name, nodeId, active = false) {
  const c = document.createElement("canvas");
  c.width = 320;
  c.height = 68;
  const ctx = c.getContext("2d");
  ctx.fillStyle = active ? "rgba(14, 116, 144, 0.94)" : "rgba(15, 23, 42, 0.9)";
  ctx.fillRect(2, 2, c.width - 4, c.height - 4);
  ctx.strokeStyle = active ? "#38bdf8" : "#64748b";
  ctx.lineWidth = 4;
  ctx.strokeRect(2, 2, c.width - 4, c.height - 4);
  const title = String(name || nodeId || "main").slice(0, 22);
  ctx.fillStyle = "#f8fafc";
  ctx.font = "700 24px system-ui, -apple-system, Segoe UI, sans-serif";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  if (nodeId && name && name !== nodeId) {
    ctx.fillText(title, c.width / 2, 24);
    ctx.fillStyle = "#bae6fd";
    ctx.font = "600 17px ui-monospace, Consolas, monospace";
    ctx.fillText(String(nodeId), c.width / 2, 50);
  } else {
    ctx.fillText(title, c.width / 2, c.height / 2);
  }
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  const mat = new THREE.SpriteMaterial({ map: tex, depthTest: false, transparent: true });
  const sprite = new THREE.Sprite(mat);
  sprite.scale.set(44, 9.4, 1);
  sprite.renderOrder = 998;
  return sprite;
}

function makeElectricalBadgeSprite(level, count = 1, compact = false) {
  const isDanger = level === "danger" || level === "error";
  const c = document.createElement("canvas");
  c.width = 72;
  c.height = 72;
  const ctx = c.getContext("2d");
  ctx.beginPath();
  ctx.arc(36, 36, 30, 0, Math.PI * 2);
  ctx.fillStyle = isDanger ? "#dc2626" : "#f59e0b";
  ctx.fill();
  ctx.lineWidth = 5;
  ctx.strokeStyle = isDanger ? "#fef2f2" : "#1e293b";
  ctx.stroke();
  ctx.fillStyle = isDanger ? "#ffffff" : "#0f172a";
  ctx.font = count > 1 ? "900 32px system-ui, -apple-system, Segoe UI, sans-serif" : "900 42px system-ui, -apple-system, Segoe UI, sans-serif";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(count > 1 ? `!${count}` : "!", 36, 38);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  const mat = new THREE.SpriteMaterial({ map: tex, depthTest: false, transparent: true });
  const sprite = new THREE.Sprite(mat);
  const sz = compact ? 4.8 : 7.4;
  sprite.scale.set(sz, sz, 1);
  sprite.renderOrder = 1001;
  return sprite;
}

function makeRadioWaveSprite() {
  const c = document.createElement("canvas");
  c.width = 72;
  c.height = 72;
  const ctx = c.getContext("2d");
  ctx.beginPath();
  ctx.arc(36, 36, 30, 0, Math.PI * 2);
  ctx.fillStyle = "#0284c7";
  ctx.fill();
  ctx.lineWidth = 4;
  ctx.strokeStyle = "#e0f2fe";
  ctx.stroke();
  // Radio center dot + symmetric wave arcs
  ctx.fillStyle = "#ffffff";
  ctx.beginPath();
  ctx.arc(36, 36, 4.5, 0, Math.PI * 2);
  ctx.fill();
  ctx.strokeStyle = "#ffffff";
  ctx.lineWidth = 4;
  ctx.lineCap = "round";
  for (const r of [11, 18]) {
    ctx.beginPath();
    ctx.arc(36, 36, r, -Math.PI * 0.34, Math.PI * 0.34);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(36, 36, r, Math.PI * 0.66, Math.PI * 1.34);
    ctx.stroke();
  }
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  const mat = new THREE.SpriteMaterial({ map: tex, depthTest: false, transparent: true });
  const sprite = new THREE.Sprite(mat);
  sprite.scale.set(7.2, 7.2, 1);
  sprite.renderOrder = 1002;
  return sprite;
}

function makeWifiBadgeSprite(state) {
  const bgMap = {
    connected: "#16a34a",
    connecting: "#0284c7",
    wrong_pass: "#dc2626",
    no_ssid: "#d97706",
  };
  const bg = bgMap[state] || "#475569";
  const c = document.createElement("canvas");
  c.width = 72;
  c.height = 72;
  const ctx = c.getContext("2d");
  ctx.beginPath();
  ctx.arc(36, 36, 30, 0, Math.PI * 2);
  ctx.fillStyle = bg;
  ctx.fill();
  ctx.lineWidth = 4;
  ctx.strokeStyle = "#f8fafc";
  ctx.stroke();
  // Classic Wi-Fi fan arcs
  ctx.strokeStyle = "#ffffff";
  ctx.lineWidth = 4.2;
  ctx.lineCap = "round";
  for (const r of [10, 17, 24]) {
    ctx.beginPath();
    ctx.arc(36, 49, r, -Math.PI * 0.77, -Math.PI * 0.23);
    ctx.stroke();
  }
  ctx.fillStyle = "#ffffff";
  ctx.beginPath();
  ctx.arc(36, 49, 3.8, 0, Math.PI * 2);
  ctx.fill();
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  const mat = new THREE.SpriteMaterial({ map: tex, depthTest: false, transparent: true });
  const sprite = new THREE.Sprite(mat);
  sprite.scale.set(7.2, 7.2, 1);
  sprite.renderOrder = 1002;
  return sprite;
}

function makeConfigBadgeSprite(level, count) {
  const c = document.createElement("canvas");
  c.width = 160;
  c.height = 56;
  const ctx = c.getContext("2d");
  const isErr = level === "error";
  const r = 24;
  ctx.beginPath();
  ctx.moveTo(4 + r, 6);
  ctx.lineTo(156 - r, 6);
  ctx.quadraticCurveTo(156, 6, 156, 6 + r);
  ctx.lineTo(156, 50 - r);
  ctx.quadraticCurveTo(156, 50, 156 - r, 50);
  ctx.lineTo(4 + r, 50);
  ctx.quadraticCurveTo(4, 50, 4, 50 - r);
  ctx.lineTo(4, 6 + r);
  ctx.quadraticCurveTo(4, 6, 4 + r, 6);
  ctx.closePath();
  ctx.fillStyle = isErr ? "#5b21b6" : "#3730a3";
  ctx.fill();
  ctx.lineWidth = 4;
  ctx.strokeStyle = isErr ? "#f87171" : "#fbbf24";
  ctx.stroke();
  ctx.fillStyle = "#ffffff";
  ctx.font = "bold 24px system-ui, -apple-system, sans-serif";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  const lbl = Number(count) > 0 ? `⚙ Cấu hình (${count})` : "⚙ Cấu hình";
  ctx.fillText(lbl, 80, 29, 140);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  const mat = new THREE.SpriteMaterial({ map: tex, depthTest: false, transparent: true });
  const sprite = new THREE.Sprite(mat);
  sprite.scale.set(16, 5.6, 1);
  sprite.renderOrder = 1003;
  return sprite;
}

function createEmptyHwState() {
  return {
    leds: new Array(8).fill(0),
    ledsRaw: new Array(8).fill(0),
    ledsSeen: new Array(8).fill(false),
    btns: new Array(8).fill(false),
    adcs: new Array(4).fill(0),
    servos: new Array(18).fill(0),
    rgb: { r: 0, g: 0, b: 0 },
    seg7: { data: "00000000", on: 0 },
    tone: { freq: 0 },
    tempMc: 25000,
    weightsMg: [0, 0],
    rtcClock: "2000-01-01 00:00:00",
    motors: [
      { dir: 0, duty: 0, brake: false },
      { dir: 0, duty: 0, brake: false },
    ],
    steppers: [
      { pos: 0, deg: 0 },
      { pos: 0, deg: 0 },
    ],
    sr595: [0, 0],
    encoders: [
      { count: 0, sw: false },
      { count: 0, sw: false },
    ],
    joysticks: [
      { x: 2048, y: 2048, sw: 0 },
      { x: 2048, y: 2048, sw: 0 },
    ],
    bme280: { temp: 25000, hum: 50000, press: 101325 },
    bh1750: { lux: 100 },
    ads1115: { a0: 0, a1: 0, a2: 0, a3: 0 },
    ina219: { bus_mv: 5000, current_ma: 0 },
    mcp: { portA: 0, portB: 0 },
    pca: { freq: 50, activeMask: 0 },
    ds18b20: { temps: [25000], sensors: 1, selectedId: 0 },
    ws2812: { pixels: [], ts: 0 },
    max7219: { mods: [], ts: 0 },
    mcp3008: { ch0: 0, ch1: 0, ch2: 0, ch3: 0, ch4: 0, ch5: 0, ch6: 0, ch7: 0 },
    uartActivity: {}, // port -> { txUntil, rxUntil }
    keypadHeldKeys: [],
    motorAnimStates: Array.from({ length: 2 }, () => ({
      dir: 0,
      duty: 0,
      brake: false,
      angleRad: 0,
      lastTime: 0,
    })),
    stepperAnimStates: Array.from({ length: 2 }, () => ({
      currentDeg: 0,
      targetDeg: 0,
      animStartDeg: 0,
      animStartTime: 0,
      animDurationMs: 0,
      pos: 0,
    })),
  };
}

class Scene3DWorkbench {
  constructor({
    container,
    store,
    board,
    getEngine = () => "native",
    onSendEvent = () => {},
    onModeChange = () => {},
    onNotice = () => {},
    onStudioAction = () => {},
  }) {
    this.container = container;
    this.store = store;
    this.board = board;
    this.getEngine = getEngine;
    this.onSendEvent = onSendEvent;
    this.onModeChange = onModeChange;
    this.onNotice = onNotice;
    this.onStudioAction = onStudioAction;
    this._wiringGuideInstId = null;
    this._extDrag = null;
    this._clipboard = null;

    this.mode = "2d"; // "3d" | "2d"
    this.webglAvailable = false;
    this.ready = false;
    this.frames = 0;
    this._frameTimestamps = [];
    this._rafId = null;
    this._dirty = false;
    this._isOrtho = false;
    this._viewSaveTimer = null;

    // Scene object registries
    this.scene = null;
    this.renderer = null;
    this.perspCamera = null;
    this.orthoCamera = null;
    this.camera = null;
    this.controls = null;

    this.boardGroup = null;
    this.boardNodes = new Map(); // nodeId -> { nodeId, group, profile, labelSprite, pinEntries, pinByKey, pinListByName, onboardParts, solidMeshes, bodyHitMeshes, partHitMeshes }
    this.objectsGroup = null;
    this.partsGroup = null;
    this.wiresGroup = null;
    this.previewWireLine = null;

    this.boardPinEntries = []; // [{ nodeId, pinName, headerName, pinIndex, mesh, hitMesh, mat, connectable, powerRail, reserved, pinInfo }]
    this.boardPinByKey = new Map(); // `${nodeId}:${pinName}#${index}` -> entry
    this.boardPinListByName = new Map(); // pinName -> entry[] (first node compat)
    this.boardOnboardParts = []; // [{ nodeId, name, pin, mesh, mat, kind }]
    this.boardSolidMeshes = [];
    this.boardBodyHitMeshes = [];

    this.objectNodes = new Map(); // objId -> { obj, built, root, localSpaceGroup, mountNodes, pivotNodes, shellMeshes, selectRing }
    this.objectSolidMeshes = [];
    this.mountMarkers = []; // [{ objId, mountName, mountNode, ringMesh, ringMat, sprite }]
    this.hornMarkers = []; // [{ instId, hornNode, ringMesh, ringMat, sprite }]
    this.pivotStates = new Map(); // `${objId}:${pivotLower}` -> { currentDeg, targetDeg, animStartDeg, animStartTime, animDurationMs }
    this.hornStates = new Map(); // instId -> { currentDeg, targetDeg, animStartDeg, animStartTime, animDurationMs }
    this._surfaceFrameGroups = []; // temporary frame wrappers attached under object localSpaceGroup
    this._warnedMissingMounts = new Set();

    // F3/F4 view toggles & drag candidates (§18.4, §19.5)
    this.showMounts = false;
    this.shellTransparent = false;
    this._hoveredMountCandidate = null; // { objId, mountName, mountNode }
    this._hoveredHornCandidate = null; // { instId, hornNode }
    this._hoveredSurfaceCandidate = null; // { objId, at, normal, spin, isSlide, targetNode }
    this._dragGhost = null;

    this.instanceNodes = new Map(); // instId -> { inst, partDef, built, root, bodyHitMesh, pinMeshes: Map<role, {mesh, hitMesh, mat}>, selectRing, draftBadge }
    this.wireNodes = new Map(); // `${instId}:${role}` -> { instId, role, isPower, mesh, hitMesh, curve, baseColor, hasErr }
    this.linkNodes = new Map(); // linkId -> { linkId, mesh, hitMesh, curve, baseColor, hasErr, hasWarn }

    this.pinHitMeshes = [];
    this.elecBadgeHitMeshes = [];
    this.configBadgeHitMeshes = [];
    this.pinBadgeSprites = new Map();
    this.configBadgeSprites = new Map();
    this.radioBadgeSprites = new Map();
    this.wifiBadgeSprites = new Map();
    this._configStatusByNode = new Map();
    this._radioStatusByNode = new Map();
    this._netStatusByNode = new Map();
    this._radioFlashes = [];
    this._lastRadioFlashAt = 0;
    this._radioFlashGroup = new THREE.Group();
    this.subInteractHitMeshes = [];
    this.wireHitMeshes = [];
    this.bodyHitMeshes = [];
    this.boardPartHitMeshes = [];

    // Phase F6 (§21.6): motor continuous rotation, stepper smooth interpolation & keypad hover
    this.motorAnimStates = Array.from({ length: 2 }, () => ({
      dir: 0,
      duty: 0,
      brake: false,
      angleRad: 0,
      lastTime: 0,
    }));
    this.stepperAnimStates = Array.from({ length: 2 }, () => ({
      currentDeg: 0,
      targetDeg: 0,
      animStartDeg: 0,
      animStartTime: 0,
      animDurationMs: 0,
      pos: 0,
    }));
    this._hoveredKeypadInstId = null;

    // Interactive state
    this.selectedWire = null; // { instId, role }
    this.wiringStart = null; // { kind: "instPin", instId, role, pinDef, part } | { kind: "boardPin", entry }
    this.hoveredHit = null;
    this.dragState = null; // { instId, startClientX, startClientY, offsetX, offsetZ, origPos, curX, curZ, moved, pressedBtnId }
    this.activePopover = null; // { instId, el, origParent, origNextSibling }

    // Latest hardware runtime outputs cached per node (Phase G1)
    this.hwStateByNode = new Map();
    this.hwState = createEmptyHwState();
    this.hwStateByNode.set("main", this.hwState);
    this.motorAnimStates = this.hwState.motorAnimStates;
    this.stepperAnimStates = this.hwState.stepperAnimStates;
    this._ws28123dLastFlushMs = 0;
    this._ws28123dRafId = null;
    this._ws28123dTimerId = null;
    this._ws28123dDirty = false;

    this._raycaster = new THREE.Raycaster();
    this._tablePlane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
    this._buildDom();
    this._initWebGL();
    this._bindEvents();
    this.board?.setExternalKeypadHoverChecker?.(() => Boolean(this.mode === "3d" && this._hoveredKeypadInstId));
    this._unsubModels = modelManager.onLoaded((key, entry) => {
      if (key && key.startsWith("board_")) {
        this._builtBoardKey = null;
      }
      if (key && key.startsWith("__obj__:") && this.store) {
        const modelKey = key.slice(8);
        this.store.setObjectModelMeta(modelKey, {
          mounts: entry?.mounts || [],
          pivots: entry?.pivots || [],
          size: entry?.size || [100, 100, 100],
          failed: entry?.status !== "ok",
        });
      }
      if (this.renderer && this.store && this.mode === "3d") {
        this.syncFromStore();
      }
    });
    // Preload manifest.json so Object Library knows available kind: "object" models immediately
    modelManager.loadManifest().then(() => {
      if (this.store) {
        const objs = modelManager.getObjectManifestEntries();
        if (Object.keys(objs).length > 0) {
          this.store.setObjectModels(objs);
        }
      }
    });
    this._publishHook();
  }

  _buildDom() {
    if (!this.container) return;
    this.container.textContent = "";

    // Reuse U1a stage-bar / Thao tác ⋯ buttons when already in DOM (avoids duplicate IDs!)
    const extMounts = document.getElementById("btn-3d-mounts");
    const extXray = document.getElementById("btn-3d-xray");
    const extTop = document.getElementById("btn-3d-top");
    const extFit = document.getElementById("btn-3d-fit");
    const hasExternalControls = Boolean(extMounts && extXray && extTop && extFit);

    let toolbar = null;
    if (hasExternalControls) {
      this.btnMounts = extMounts;
      this.btnTransparent = extXray;
      this.btnTopView = extTop;
      this.btnFitView = extFit;
      this.btnMounts.addEventListener("click", () => this.setShowMounts(!this.showMounts));
      this.btnTransparent.addEventListener("click", () => this.setShellTransparent(!this.shellTransparent));
      this.btnTopView.addEventListener("click", () => this.setTopView(!this._isOrtho));
    } else {
      toolbar = document.createElement("div");
      toolbar.className = "wb3d-toolbar";

      const legend = document.createElement("span");
      legend.className = "wb3d-legend";
      legend.textContent =
        "Mặt bàn 3D (mm) • Kéo linh kiện (Shift: 5 mm) • Click chân nối dây • R: xoay • Delete: xóa/tháo dây • Esc: hủy";

      const actions = document.createElement("div");
      actions.className = "wb3d-controls";

      this.btnMounts = document.createElement("button");
      this.btnMounts.type = "button";
      this.btnMounts.className = "btn btn-xs";
      this.btnMounts.id = "btn-3d-mounts";
      this.btnMounts.textContent = "Hiện điểm gắn";
      this.btnMounts.setAttribute("aria-pressed", "false");
      this.btnMounts.addEventListener("click", () => this.setShowMounts(!this.showMounts));

      this.btnTransparent = document.createElement("button");
      this.btnTransparent.type = "button";
      this.btnTransparent.className = "btn btn-xs";
      this.btnTransparent.id = "btn-3d-xray";
      this.btnTransparent.textContent = "Vỏ trong suốt";
      this.btnTransparent.setAttribute("aria-pressed", "false");
      this.btnTransparent.addEventListener("click", () => this.setShellTransparent(!this.shellTransparent));

      this.btnTopView = document.createElement("button");
      this.btnTopView.type = "button";
      this.btnTopView.className = "btn btn-xs";
      this.btnTopView.id = "btn-3d-top";
      this.btnTopView.textContent = "Nhìn từ trên";
      this.btnTopView.setAttribute("aria-pressed", "false");
      this.btnTopView.addEventListener("click", () => this.setTopView(!this._isOrtho));

      this.btnFitView = document.createElement("button");
      this.btnFitView.type = "button";
      this.btnFitView.className = "btn btn-xs";
      this.btnFitView.id = "btn-3d-fit";
      this.btnFitView.textContent = "Vừa khung";
      this.btnFitView.addEventListener("click", () => this.fitToContent());

      actions.append(this.btnMounts, this.btnTransparent, this.btnTopView, this.btnFitView);
      toolbar.append(legend, actions);
    }

    this.toastEl = document.createElement("div");
    this.toastEl.className = "wb3d-toast";
    this.toastEl.hidden = true;

    this.stageEl = document.createElement("div");
    this.stageEl.className = "wb3d-stage";

    this.canvas = document.createElement("canvas");
    this.canvas.className = "wb3d-canvas";
    this.canvas.id = "workbench-3d-canvas";
    this.canvas.tabIndex = 0;
    this.canvas.setAttribute("aria-label", "Mặt bàn lắp mạch 3D WebGL");

    this.tooltipEl = document.createElement("div");
    this.tooltipEl.className = "wb3d-tooltip";
    this.tooltipEl.hidden = true;

    this.popoverEl = document.createElement("div");
    this.popoverEl.className = "wb3d-popover";
    this.popoverEl.hidden = true;
    const popHead = document.createElement("div");
    popHead.className = "wb3d-popover-head";
    this.popoverTitleEl = document.createElement("span");
    this.popoverTitleEl.className = "wb3d-popover-title";
    const popClose = document.createElement("button");
    popClose.type = "button";
    popClose.className = "btn btn-xs";
    popClose.textContent = "×";
    popClose.addEventListener("click", () => this.closePopover());
    popHead.append(this.popoverTitleEl, popClose);
    this.popoverBodyEl = document.createElement("div");
    this.popoverBodyEl.className = "wb3d-popover-body";
    this.popoverEl.append(popHead, this.popoverBodyEl);

    this.contextMenuEl = document.createElement("div");
    this.contextMenuEl.className = "wb3d-context-menu";
    this.contextMenuEl.hidden = true;

    this.stageEl.append(this.canvas, this.toastEl, this.tooltipEl, this.popoverEl, this.contextMenuEl);
    if (toolbar) this.container.append(toolbar, this.stageEl);
    else this.container.append(this.stageEl);
  }

  _initWebGL() {
    try {
      const testGl =
        this.canvas.getContext("webgl2", { antialias: true, preserveDrawingBuffer: true }) ||
        this.canvas.getContext("webgl", { antialias: true, preserveDrawingBuffer: true });
      if (!testGl) {
        this.webglAvailable = false;
        this.mode = "2d";
        this.ready = true;
        return;
      }

      this.renderer = new THREE.WebGLRenderer({
        canvas: this.canvas,
        context: testGl,
        antialias: true,
        preserveDrawingBuffer: true,
        powerPreference: "high-performance",
      });
      this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      this.renderer.setClearColor(0x0b1220, 1);
      this.renderer.outputColorSpace = THREE.SRGBColorSpace;

      this.scene = new THREE.Scene();

      // Lighting (high-efficiency studio workbench lighting)
      const amb = new THREE.AmbientLight(0xe2e8f0, 1.05);
      const dir1 = new THREE.DirectionalLight(0xffffff, 1.15);
      dir1.position.set(140, 260, 180);
      this.scene.add(amb, dir1);

      // Workbench mat + grid at Y = 0 (theme-aware for light & dark themes)
      const matGeo = new THREE.PlaneGeometry(1200, 900);
      this.matMesh = new THREE.Mesh(
        matGeo,
        new THREE.MeshBasicMaterial({ color: 0x0d1626 })
      );
      this.matMesh.rotation.x = -Math.PI / 2;
      this.matMesh.position.y = -0.15;
      this.scene.add(this.matMesh);

      this.gridHelper = new THREE.GridHelper(800, 80, 0x334155, 0x1e293b);
      this.gridHelper.position.y = -0.05;
      this.scene.add(this.gridHelper);

      this.setTheme(document.documentElement?.dataset?.theme || "dark");

      this.boardGroup = new THREE.Group();
      this.objectsGroup = new THREE.Group();
      this.partsGroup = new THREE.Group();
      this.wiresGroup = new THREE.Group();
      this.scene.add(this.objectsGroup, this.boardGroup, this.partsGroup, this.wiresGroup);

      // Live wiring preview line
      const previewGeo = new THREE.BufferGeometry().setFromPoints([
        new THREE.Vector3(),
        new THREE.Vector3(),
      ]);
      this.previewWireLine = new THREE.Line(
        previewGeo,
        new THREE.LineBasicMaterial({ color: 0x38bdf8 })
      );
      this.previewWireLine.visible = false;
      this.scene.add(this.previewWireLine);

      // Phase F4 (§19.5): Translucent ghost preview for drag-to-surface / mount / horn
      const ghostGrp = new THREE.Group();
      const ghostBoxGeo = new THREE.BoxGeometry(1, 1, 1);
      const ghostFill = new THREE.Mesh(
        ghostBoxGeo,
        new THREE.MeshBasicMaterial({
          color: 0x38bdf8,
          transparent: true,
          opacity: 0.24,
          depthWrite: false,
        })
      );
      ghostFill.position.y = 0.5;
      const ghostEdges = new THREE.LineSegments(
        new THREE.EdgesGeometry(ghostBoxGeo),
        new THREE.LineBasicMaterial({ color: 0x7dd3fc })
      );
      ghostEdges.position.y = 0.5;
      ghostGrp.add(ghostFill, ghostEdges);
      ghostGrp.visible = false;
      this._dragGhost = ghostGrp;
      this.scene.add(ghostGrp);

      // Perspective & Orthographic cameras (44 deg compensates for taller U1a viewport without bottom dock bar)
      this.perspCamera = new THREE.PerspectiveCamera(44, 16 / 9, 1, 8000);
      this.perspCamera.position.set(0, 235, 195);
      this.orthoCamera = new THREE.OrthographicCamera(-200, 200, 120, -120, 1, 8000);
      this.orthoCamera.position.set(0, 420, 0.01);
      this.camera = this.perspCamera;

      this.controls = new OrbitControls(this.camera, this.canvas);
      this.controls.enableDamping = false; // Exact crisp frames for on-demand rendering
      this.controls.maxPolarAngle = Math.PI / 2 - 0.04; // Never go below table Y = 0 (§17.5)
      this.controls.minDistance = 45;
      this.controls.maxDistance = 3600;
      this.controls.target.set(0, 0, 0);
      this.controls.update();

      this.controls.addEventListener("change", () => {
        if (this.controls.target.y < 0) this.controls.target.y = 0;
        if (this.camera.position.y < 8) this.camera.position.y = 8;
        this.requestRender();
        if (!this._suppressSaveView) this._scheduleSaveView();
      });

      this.canvas.addEventListener("webglcontextlost", (e) => {
        e.preventDefault();
        this._handleContextLost();
      });

      this.webglAvailable = true;
    } catch (_err) {
      this.webglAvailable = false;
      this.renderer = null;
      this.mode = "2d";
      this.ready = true;
    }
  }

  _handleContextLost() {
    this.webglAvailable = false;
    if (this._rafId !== null) {
      cancelAnimationFrame(this._rafId);
      this._rafId = null;
    }
    this.closePopover();
    this.mode = "2d";
    this.ready = true;
    if (this.container) this.container.hidden = true;
    this.onNotice("Mất ngữ cảnh WebGL — đã tự chuyển về mặt bàn 2D.");
    this.onModeChange("2d", { fallback: true });
  }

  showToast(msg, kind = "error") {
    if (!this.toastEl) return;
    if (!msg) {
      this.toastEl.hidden = true;
      this.toastEl.textContent = "";
      return;
    }
    this.toastEl.hidden = false;
    this.toastEl.className = `wb3d-toast is-${kind}`;
    this.toastEl.textContent = msg;
    clearTimeout(this._toastTimer);
    this._toastTimer = setTimeout(() => {
      if (this.toastEl) this.toastEl.hidden = true;
    }, 3500);
  }

  setMode(nextMode, { persist = false } = {}) {
    const profile = this.store?.profile;
    const isEmptyTable = !profile;
    const isGenericNoPins = Boolean(profile && (!Array.isArray(profile.pins) || profile.pins.length === 0));
    const hasLayout = Boolean(profile && getBoardLayout(profile));
    if (!isEmptyTable && (isGenericNoPins || !hasLayout)) {
      this.mode = "2d";
      if (this.container) this.container.hidden = true;
      this.closePopover();
      this.cancelWiring();
      return "2d";
    }

    if (nextMode === "3d" && !this.webglAvailable) {
      this.mode = "2d";
      this.ready = true;
      if (this.container) this.container.hidden = true;
      this.onNotice("Trình duyệt không hỗ trợ WebGL — đang dùng mặt bàn 2D.");
      this.onModeChange("2d", { fallback: true });
      return "2d";
    }

    this.mode = nextMode === "3d" ? "3d" : "2d";
    if (this.container) this.container.hidden = this.mode !== "3d";
    if (this.mode !== "3d") {
      this.closePopover();
      this.cancelWiring();
    } else {
      this.resize();
      this.syncFromStore();
      this.requestRender();
    }
    if (persist && this.store) {
      this.store.setView({ mode: this.mode });
    }
    this.onModeChange(this.mode, { fallback: false });
    return this.mode;
  }

  /**
   * Measure achievable WebGL render FPS over `durationMs` by pumping frames on demand
   * (for reporting F2 performance benchmark §17.7).
   */
  measureFps(durationMs = 1000) {
    return new Promise((resolve) => {
      if (!this.renderer || this.mode !== "3d") {
        resolve({ fps: 0, frames: 0, elapsedMs: 0 });
        return;
      }
      const start = performance.now();
      let count = 0;
      const step = () => {
        const now = performance.now();
        if (now - start >= durationMs) {
          const elapsed = now - start;
          resolve({ fps: Math.round((count * 1000) / Math.max(1, elapsed)), frames: count, elapsedMs: Math.round(elapsed) });
          return;
        }
        this._dirty = true;
        this._renderFrame();
        count += 1;
        requestAnimationFrame(step);
      };
      requestAnimationFrame(step);
    });
  }

  setTheme(theme) {
    this._theme = theme === "light" ? "light" : "dark";
    if (!this.renderer || !this.scene) return;
    const isLight = this._theme === "light";
    this.renderer.setClearColor(isLight ? 0xeef2f6 : 0x0b1220, 1);
    if (this.matMesh?.material?.color) {
      this.matMesh.material.color.setHex(isLight ? 0xf4f7fb : 0x0d1626);
    }
    if (this.gridHelper) {
      this.scene.remove(this.gridHelper);
      this.gridHelper.geometry?.dispose?.();
      if (Array.isArray(this.gridHelper.material)) {
        this.gridHelper.material.forEach((m) => m.dispose?.());
      } else {
        this.gridHelper.material?.dispose?.();
      }
      this.gridHelper = new THREE.GridHelper(
        800,
        80,
        isLight ? 0x94a3b8 : 0x334155,
        isLight ? 0xcbd5e1 : 0x1e293b
      );
      this.gridHelper.position.y = -0.05;
      this.scene.add(this.gridHelper);
    }
    this.requestRender();
  }

  setShowMounts(enabled) {
    this.showMounts = Boolean(enabled);
    if (this.btnMounts) {
      this.btnMounts.setAttribute("aria-pressed", String(this.showMounts));
      this.btnMounts.setAttribute("aria-checked", String(this.showMounts));
      this.btnMounts.classList.toggle("active", this.showMounts);
    }
    this._updateMountMarkerVisibility();
    this.requestRender();
  }

  setShellTransparent(enabled) {
    this.shellTransparent = Boolean(enabled);
    if (this.btnTransparent) {
      this.btnTransparent.setAttribute("aria-pressed", String(this.shellTransparent));
      this.btnTransparent.setAttribute("aria-checked", String(this.shellTransparent));
      this.btnTransparent.classList.toggle("active", this.shellTransparent);
    }
    this._applyShellTransparency();
    this.requestRender();
  }

  _applyShellTransparency() {
    for (const mesh of this.objectSolidMeshes) {
      const mats = Array.isArray(mesh.material) ? mesh.material : mesh.material ? [mesh.material] : [];
      for (const mat of mats) {
        if (this.shellTransparent) {
          mat.transparent = true;
          mat.opacity = 0.22;
          mat.depthWrite = false;
        } else {
          mat.transparent = Boolean(mesh.userData?._origTransparent);
          mat.opacity = mesh.userData?._origOpacity ?? 1.0;
          mat.depthWrite = mesh.userData?._origDepthWrite !== false;
        }
        mat.needsUpdate = true;
      }
    }
  }

  _updateMountMarkerVisibility() {
    const draggingKind = this.dragState?.kind;
    const extKind = this._extDrag?.spec?.kind || null;
    const draggingAttachable =
      draggingKind === "inst" ||
      draggingKind === "board" ||
      draggingKind === "object" ||
      Boolean(extKind);
    const visible = this.showMounts || draggingAttachable;
    const cand = this._hoveredMountCandidate || this._extDrag?.mount || null;
    for (const mk of this.mountMarkers) {
      const isCand = Boolean(
        cand && cand.objId === mk.objId && cand.mountName.toLowerCase() === mk.mountName.toLowerCase()
      );
      const occupant = this.store?.getMountOccupant?.(mk.objId, mk.mountName);
      mk.ringMesh.visible = visible;
      mk.sprite.visible = visible;
      if (isCand) {
        mk.ringMat.color.setHex(0x22c55e);
        mk.ringMat.emissive.setHex(0x22c55e);
        mk.ringMat.emissiveIntensity = 1.6;
        mk.ringMesh.scale.setScalar(1.45);
      } else if (occupant) {
        mk.ringMat.color.setHex(0xf59e0b);
        mk.ringMat.emissive.setHex(0xf59e0b);
        mk.ringMat.emissiveIntensity = 0.5;
        mk.ringMesh.scale.setScalar(1.0);
      } else {
        mk.ringMat.color.setHex(0x38bdf8);
        mk.ringMat.emissive.setHex(0x38bdf8);
        mk.ringMat.emissiveIntensity = 0.9;
        mk.ringMesh.scale.setScalar(1.0);
      }
    }

    // Phase F4 (§19.5): Glowing servo horn target ring when dragging an object or showMounts is on
    const showHorns =
      this.showMounts ||
      draggingKind === "object" ||
      extKind === "prim" ||
      extKind === "object" ||
      extKind === "visual";
    const hCand = this._hoveredHornCandidate || this._extDrag?.horn || null;
    for (const hm of this.hornMarkers) {
      const isCand = Boolean(hCand && hCand.instId === hm.instId);
      hm.ringMesh.visible = showHorns;
      hm.sprite.visible = showHorns;
      if (isCand) {
        hm.ringMat.color.setHex(0x22c55e);
        hm.ringMat.emissive.setHex(0x22c55e);
        hm.ringMat.emissiveIntensity = 1.8;
        hm.ringMesh.scale.setScalar(1.5);
      } else {
        hm.ringMat.color.setHex(0xf97316);
        hm.ringMat.emissive.setHex(0xf97316);
        hm.ringMat.emissiveIntensity = 1.0;
        hm.ringMesh.scale.setScalar(1.0);
      }
    }
  }

  setCameraView(pos, target = [0, 80, 0]) {
    if (!this.renderer || !this.controls) return;
    if (this._isOrtho) this.setTopView(false);
    this.perspCamera.position.set(Number(pos[0]) || 0, Math.max(12, Number(pos[1]) || 220), Number(pos[2]) || 220);
    this.controls.target.set(Number(target[0]) || 0, Math.max(0, Number(target[1]) || 0), Number(target[2]) || 0);
    this.controls.update();
    this.requestRender();
  }

  setTopView(enableOrtho) {
    if (!this.renderer) return;
    this._isOrtho = Boolean(enableOrtho);
    if (this.btnTopView) {
      this.btnTopView.setAttribute("aria-pressed", String(this._isOrtho));
      this.btnTopView.setAttribute("aria-checked", String(this._isOrtho));
      this.btnTopView.classList.toggle("active", this._isOrtho);
    }

    const target = this.controls.target.clone();
    if (this._isOrtho) {
      this._updateOrthoFrustum();
      this.orthoCamera.position.set(target.x, 420, target.z + 0.01);
      this.orthoCamera.lookAt(target.x, 0, target.z);
      this.camera = this.orthoCamera;
      this.controls.object = this.orthoCamera;
      this.controls.enableRotate = false;
    } else {
      this.perspCamera.position.set(target.x, 225, target.z + 185);
      this.perspCamera.lookAt(target);
      this.camera = this.perspCamera;
      this.controls.object = this.perspCamera;
      this.controls.enableRotate = true;
    }
    this.controls.update();
    this.requestRender();
    this._scheduleSaveView();
  }

  _updateOrthoFrustum() {
    if (!this.orthoCamera || !this.stageEl) return;
    const w = Math.max(1, this.stageEl.clientWidth || 800);
    const h = Math.max(1, this.stageEl.clientHeight || 380);
    const aspect = w / h;
    const curHalfH = Number(this.orthoCamera.top);
    const halfH = Number.isFinite(curHalfH) && curHalfH >= 20 ? curHalfH : 165;
    this.orthoCamera.left = -halfH * aspect;
    this.orthoCamera.right = halfH * aspect;
    this.orthoCamera.top = halfH;
    this.orthoCamera.bottom = -halfH;
    this.orthoCamera.updateProjectionMatrix();
  }

  _getNodeHwState(nodeId = null) {
    const nid = nodeId || this.store?.getFirstNodeId?.() || "main";
    let st = this.hwStateByNode.get(nid);
    if (!st) {
      st = createEmptyHwState();
      this.hwStateByNode.set(nid, st);
    }
    return st;
  }

  _getRightDrawerOverlapPx(canvasRect = null) {
    const drawer = document.getElementById("studio-right-drawer");
    if (!drawer || drawer.hidden || drawer.classList.contains("is-closed")) return 0;
    const dr = drawer.getBoundingClientRect();
    if (!dr || dr.width <= 0 || dr.height <= 0) return 0;
    const cr = canvasRect || this.canvas?.getBoundingClientRect?.() || this.stageEl?.getBoundingClientRect?.();
    if (!cr || cr.width <= 0 || cr.height <= 0) return 0;
    const vOverlap = Math.min(cr.bottom, dr.bottom) - Math.max(cr.top, dr.top);
    if (vOverlap <= 0) return 0;
    const rightOverlap = Math.max(0, cr.right - Math.max(cr.left, dr.left));
    return Math.min(rightOverlap, cr.width * 0.85);
  }

  _isPointCoveredByRightDrawer(clientX, clientY) {
    const drawer = document.getElementById("studio-right-drawer");
    if (!drawer || drawer.hidden || drawer.classList.contains("is-closed")) return false;
    const dr = drawer.getBoundingClientRect();
    if (!dr || dr.width <= 0 || dr.height <= 0) return false;
    return clientX >= dr.left - 2 && clientX <= dr.right + 2 && clientY >= dr.top && clientY <= dr.bottom;
  }

  fitToContent({ saveView = true } = {}) {
    if (!this.renderer || !this.controls) return;
    const box = new THREE.Box3();
    if (this.boardNodes.size > 0) {
      this.scene.updateMatrixWorld(true);
      for (const bNode of this.boardNodes.values()) {
        const layout = getBoardLayout(bNode.profile);
        const bw = layout ? layout.size[0] : 80;
        const bh = layout ? layout.size[1] : 90;
        const wp = new THREE.Vector3();
        bNode.group.getWorldPosition(wp);
        box.expandByPoint(new THREE.Vector3(wp.x - bw / 2 - 20, wp.y, wp.z - bh / 2 - 20));
        box.expandByPoint(new THREE.Vector3(wp.x + bw / 2 + 20, wp.y + 30, wp.z + bh / 2 + 20));
      }
    } else {
      const layout = getBoardLayout(this.store?.profile);
      const bw = layout ? layout.size[0] : 80;
      const bh = layout ? layout.size[1] : 90;
      box.expandByPoint(new THREE.Vector3(-bw / 2 - 20, 0, -bh / 2 - 20));
      box.expandByPoint(new THREE.Vector3(bw / 2 + 20, 25, bh / 2 + 20));
    }

    const hasObjects = (this.store?.getObjects?.() || []).length > 0;
    for (const obj of this.store?.getObjects?.() || []) {
      const oNode = this.objectNodes.get(obj.id);
      if (oNode?.root) {
        const ob = new THREE.Box3().setFromObject(oNode.root);
        if (!ob.isEmpty()) box.union(ob);
      } else {
        const [wx, wy, wz] = sceneToWorld(obj.pos);
        const sz = this.store.objectModels?.[obj.model]?.size || [100, 100, 100];
        box.expandByPoint(new THREE.Vector3(wx - sz[0] / 2, wy, wz - sz[2] / 2));
        box.expandByPoint(new THREE.Vector3(wx + sz[0] / 2, wy + sz[1], wz + sz[2] / 2));
      }
    }

    for (const inst of this.store?.scene?.instances || []) {
      if (inst.attach) continue; // already inside object bbox
      const [wx, wy, wz] = sceneToWorld(inst.pos);
      const node = this.instanceNodes.get(inst.id);
      const hw = Math.max(36, ((node?.built?.size?.[0] || 40) / 2) + 10);
      const hd = Math.max(26, ((node?.built?.size?.[2] || 30) / 2) + 10);
      box.expandByPoint(new THREE.Vector3(wx - hw, wy, wz - hd));
      box.expandByPoint(new THREE.Vector3(wx + hw, wy + 25, wz + hd));
    }

    const center = new THREE.Vector3();
    const size = new THREE.Vector3();
    box.getCenter(center);
    box.getSize(size);
    const span = Math.max(size.x, size.y, size.z, 150);

    const w = Math.max(1, this.stageEl?.clientWidth || 800);
    const h = Math.max(1, this.stageEl?.clientHeight || 380);
    const overlapPx = this._getRightDrawerOverlapPx();
    const visW = Math.max(180, w - overlapPx);
    const fullAspect = w / h;
    const visAspect = visW / h;
    const targetY = hasObjects ? Math.max(0, center.y * 0.55) : 0;

    if (this._isOrtho) {
      const halfH = Math.max(size.z * 0.62, (size.x * 0.62) / visAspect, 95);
      const shiftWorldX = overlapPx > 0 ? (overlapPx / h) * halfH : 0;
      this.orthoCamera.left = -halfH * fullAspect;
      this.orthoCamera.right = halfH * fullAspect;
      this.orthoCamera.top = halfH;
      this.orthoCamera.bottom = -halfH;
      this.orthoCamera.zoom = 1;
      this.orthoCamera.updateProjectionMatrix();
      this.controls.target.set(center.x + shiftWorldX, targetY, center.z);
      this.orthoCamera.position.set(center.x + shiftWorldX, Math.max(420, size.y + 180), center.z + 0.01);
    } else {
      const vFovRad = ((this.perspCamera?.fov || 44) * Math.PI) / 180;
      const tanHalfV = Math.tan(vFovRad / 2);
      const tanHalfHFull = tanHalfV * fullAspect;
      const tanHalfHVis = tanHalfV * visAspect;
      const baseDist = Math.max(175, span * (hasObjects ? 1.05 : 0.85));

      // Compute exact 8-corner camera-space perspective framing so no board/part/object
      // ever clips off the left edge (under palette) or right edge (under right drawer).
      const viewDir = new THREE.Vector3(
        hasObjects ? 0.35 : 0,
        hasObjects ? 0.62 : 0.88,
        hasObjects ? 0.92 : 0.72
      ).normalize();
      const forward = viewDir.clone().negate();
      const right = new THREE.Vector3().crossVectors(forward, new THREE.Vector3(0, 1, 0)).normalize();
      const up = new THREE.Vector3().crossVectors(right, forward).normalize();

      const pivot = new THREE.Vector3(center.x, targetY, center.z);
      const xs = [box.min.x, box.max.x];
      const ys = [box.min.y, box.max.y];
      const zs = [box.min.z, box.max.z];
      const proj = [];
      let minR = Infinity;
      let maxR = -Infinity;
      let minU = Infinity;
      let maxU = -Infinity;
      const tmpCorner = new THREE.Vector3();
      for (const x of xs) {
        for (const y of ys) {
          for (const z of zs) {
            tmpCorner.set(x - pivot.x, y - pivot.y, z - pivot.z);
            const r = tmpCorner.dot(right);
            const u = tmpCorner.dot(up);
            const v = tmpCorner.dot(viewDir);
            proj.push([r, u, v]);
            if (r < minR) minR = r;
            if (r > maxR) maxR = r;
            if (u < minU) minU = u;
            if (u > maxU) maxU = u;
          }
        }
      }
      const midR = (minR + maxR) * 0.5;
      const midU = (minU + maxU) * 0.5;
      const padH = Math.max(0.12, 0.86 * tanHalfHVis);
      const padV = Math.max(0.12, 0.86 * tanHalfV);
      let camDist = baseDist;
      for (const [r, u, v] of proj) {
        const reqR = Math.abs(r - midR) / padH + v;
        const reqU = Math.abs(u - midU) / padV + v;
        if (reqR > camDist) camDist = reqR;
        if (reqU > camDist) camDist = reqU;
      }

      const shiftR = midR + (overlapPx > 0 ? (overlapPx / w) * camDist * tanHalfHFull : 0);
      const baseTarget = pivot.clone().addScaledVector(right, shiftR).addScaledVector(up, midU);
      const baseCamPos = baseTarget.clone().addScaledVector(viewDir, camDist);
      if (baseTarget.y < 0) {
        const dy = -baseTarget.y;
        baseTarget.y = 0;
        baseCamPos.y += dy;
      }
      // Ensure OrbitControls.maxDistance and camera far plane never clamp fitToContent() on wide scenes (e.g. F3)
      const neededMaxDist = Math.ceil(camDist * 1.25);
      if (this.controls.maxDistance < neededMaxDist) {
        this.controls.maxDistance = neededMaxDist;
      }
      const neededFar = Math.ceil(camDist + span * 2.5);
      if (this.perspCamera.far < neededFar) {
        this.perspCamera.far = neededFar;
        this.perspCamera.updateProjectionMatrix();
      }
      this.controls.target.copy(baseTarget);
      this.perspCamera.position.copy(baseCamPos);
    }
    if (!saveView) this._suppressSaveView = true;
    this.controls.update();
    if (!saveView) this._suppressSaveView = false;
    this.requestRender();
    if (saveView) this._scheduleSaveView();
  }

  applyViewFromStore() {
    const view = this.store?.scene?.view;
    if (!view || typeof view !== "object" || !this.renderer) return;
    if (view.camera && typeof view.camera === "object") {
      const cam = view.camera;
      this._suppressSaveView = true;
      if (typeof cam.ortho === "boolean" && cam.ortho !== this._isOrtho) {
        this.setTopView(cam.ortho);
      }
      if (Array.isArray(cam.pos) && cam.pos.length >= 3) {
        this.camera.position.set(
          Number(cam.pos[0]) || 0,
          Math.max(12, Number(cam.pos[1]) || 220),
          Number(cam.pos[2]) || 190
        );
      }
      if (Array.isArray(cam.target) && cam.target.length >= 3) {
        this.controls.target.set(
          Number(cam.target[0]) || 0,
          Math.max(0, Number(cam.target[1]) || 0),
          Number(cam.target[2]) || 0
        );
      }
      this.controls.update();
      this._suppressSaveView = false;
      this.requestRender();
    }
  }

  _scheduleSaveView() {
    if (!this.store || !this.camera || !this.controls) return;
    clearTimeout(this._viewSaveTimer);
    this._viewSaveTimer = setTimeout(() => {
      this.store.setView({
        mode: this.mode,
        camera: {
          pos: [
            Math.round(this.camera.position.x),
            Math.round(this.camera.position.y),
            Math.round(this.camera.position.z),
          ],
          target: [
            Math.round(this.controls.target.x),
            Math.round(this.controls.target.y),
            Math.round(this.controls.target.z),
          ],
          ortho: this._isOrtho,
        },
      });
    }, 300);
  }

  resize() {
    if (!this.renderer || !this.stageEl) return;
    const w = this.stageEl.clientWidth;
    const h = this.stageEl.clientHeight;
    if (!w || !h) return;
    this.renderer.setSize(w, h, false);
    this.perspCamera.aspect = w / h;
    this.perspCamera.updateProjectionMatrix();
    if (this._isOrtho) this._updateOrthoFrustum();
    this.requestRender();
  }

  requestRender() {
    if (!this.renderer || this.mode !== "3d" || document.hidden) return;
    this._dirty = true;
    if (this._rafId === null) {
      this._rafId = requestAnimationFrame(() => this._renderFrame());
    }
  }

  _renderFrame() {
    this._rafId = null;
    if (!this._dirty || !this.renderer || this.mode !== "3d" || document.hidden) return;
    this._dirty = false;

    const nowAnim = performance.now();
    const stillPivot = this._stepPivotAnimations(nowAnim);
    const stillHorn = this._stepHornAnimations(nowAnim);
    const stillMotor = this._stepMotorAnimations(nowAnim);
    const stillStepper = this._stepStepperAnimations(nowAnim);
    const stillRadio = this._stepRadioFlashes(nowAnim);
    const stillAnimating = stillPivot || stillHorn || stillMotor || stillStepper || stillRadio;
    this.renderer.render(this.scene, this.camera);

    this.frames += 1;
    this.ready = true;
    const now = performance.now();
    this._frameTimestamps.push(now);
    while (this._frameTimestamps.length > 0 && now - this._frameTimestamps[0] > 1000) {
      this._frameTimestamps.shift();
    }
    if (stillAnimating) {
      this.requestRender();
    }
  }

  getFps() {
    const now = performance.now();
    while (this._frameTimestamps.length > 0 && now - this._frameTimestamps[0] > 1000) {
      this._frameTimestamps.shift();
    }
    return this._frameTimestamps.length;
  }

  /* ======================================================================= */
  /* Scene Building from ProjectStore                                        */
  /* ======================================================================= */

  _clearGroup(group) {
    if (!group) return;
    while (group.children.length > 0) {
      group.remove(group.children[0]);
    }
  }

  syncFromStore() {
    if (!this.renderer || !this.store) return;
    const profile = this.store.profile;
    const isEmptyTable = !profile;
    const isGenericNoPins = Boolean(profile && (!Array.isArray(profile.pins) || profile.pins.length === 0));
    const hasLayout = Boolean(profile && getBoardLayout(profile));

    // Board placed WITHOUT 3D layout (e.g. generic or board missing layout) -> hide 3D (F2 contract)
    if (!isEmptyTable && (isGenericNoPins || !hasLayout)) {
      this.mode = "2d";
      if (this.container) this.container.hidden = true;
      return;
    }

    // 1. Rebuild decorative/material/visual 3D objects, board(s) (or empty table), and electrical instances
    this._rebuildObjects();

    const isMulti = Boolean(this.store.isMultiMode?.());
    const boardEntries = [];
    if (isMulti) {
      for (const n of this.store.nodes()) {
        const ns = this.store.getNodeState(n.id);
        if (ns?.profile && getBoardLayout(ns.profile)) {
          boardEntries.push({
            nodeId: n.id,
            name: n.name || n.id,
            profile: ns.profile,
            selected: this.store.selectedBoard && (this.store.selectedBoardNodeId || this.store.getActiveNodeId()) === n.id,
          });
        }
      }
    } else if (!isEmptyTable && profile && getBoardLayout(profile)) {
      boardEntries.push({
        nodeId: "main",
        name: profile.name || "main",
        profile,
        selected: Boolean(this.store.selectedBoard),
      });
    }

    if (boardEntries.length === 0) {
      if (this._builtBoardKey !== "__empty__") {
        for (const bn of this.boardNodes.values()) {
          if (bn.group?.parent) bn.group.parent.remove(bn.group);
        }
        this.boardNodes.clear();
        this._clearGroup(this.boardGroup);
        this.boardPinEntries = [];
        this.boardPinByKey.clear();
        this.boardPinListByName.clear();
        this.boardOnboardParts = [];
        this.boardSolidMeshes = [];
        this.boardBodyHitMeshes = [];
        this.boardPartHitMeshes = [];
        this._builtBoardKey = "__empty__";
      }
    } else {
      const boardKey =
        (isMulti ? "M:" : "S:") +
        boardEntries
          .map((be) => {
            const cached = modelManager.getCached(`board_${be.profile.id}`);
            return `${be.nodeId}|${be.profile.id}|${be.name}|${be.selected ? 1 : 0}|${cached?.status || ""}`;
          })
          .join(";;");
      if (this._builtBoardKey !== boardKey) {
        this._rebuildAllBoards(boardEntries, isMulti);
        this._builtBoardKey = boardKey;
      }
    }

    if (this.wiringStart?.kind === "boardPin" && this.wiringStart.entry) {
      const we = this.wiringStart.entry;
      const re = this.boardPinByKey.get(`${we.nodeId || "main"}:${we.pinName}#${we.pinIndex}`);
      if (re) this.wiringStart.entry = re;
      else this.wiringStart = null;
    }
    this._rebuildInstances(profile);

    // 2. Unified hierarchical attachment pass (mount_*, free-form surface, servo horn, multi-level up to 8)
    this._attachAllSceneNodes();
    this.scene.updateMatrixWorld(true);

    // 3. Wires & live state
    this._rebuildWires();
    this.updateElectricalBadges();
    this.updateWirelessOverlays();
    this.updateConfigOverlays();
    this._updatePinHighlights();
    this._updateMountMarkerVisibility();
    this._applyShellTransparency();
    this._applyAllHardwareStates();
    this.scene.updateMatrixWorld(true);
    this.requestRender();
  }

  updateElectricalBadges() {
    if (!this.store) return;
    // Remove previous instance & pin electrical badges cleanly
    for (const node of this.instanceNodes.values()) {
      if (node.elecBadge?.sprite) {
        if (node.elecBadge.sprite.parent) node.elecBadge.sprite.parent.remove(node.elecBadge.sprite);
        node.elecBadge.sprite.material?.map?.dispose?.();
        node.elecBadge.sprite.material?.dispose?.();
        node.elecBadge = null;
      }
    }
    for (const rec of this.pinBadgeSprites.values()) {
      if (rec?.sprite) {
        if (rec.sprite.parent) rec.sprite.parent.remove(rec.sprite);
        rec.sprite.material?.map?.dispose?.();
        rec.sprite.material?.dispose?.();
      }
    }
    this.pinBadgeSprites.clear();
    this.elecBadgeHitMeshes = [];

    // 1. Part instance electrical badges (danger -> red, warning -> yellow; info -> no badge)
    for (const [instId, node] of this.instanceNodes.entries()) {
      const items = this.store.getElectricalItemsForInstance?.(node.inst) || [];
      const bad = items.filter((i) => i.level === "danger" || i.level === "error" || i.level === "warning");
      if (bad.length === 0) continue;
      const level = bad.some((i) => i.level === "danger" || i.level === "error") ? "danger" : "warning";
      const sprite = makeElectricalBadgeSprite(level, bad.length, false);
      const sh = Number(node.built?.size?.[1]) || 8;
      sprite.position.set(0, sh + 6.5, 0);
      sprite.userData = { hitKind: "elecBadge", instId, level, items: bad };
      node.root.add(sprite);
      node.elecBadge = { sprite, level, items: bad };
      this.elecBadgeHitMeshes.push(sprite);
    }

    // 2. Board pin electrical badges (for items carrying `pin`)
    for (const [nodeId, bNode] of this.boardNodes.entries()) {
      for (const [pinName, list] of bNode.pinListByName.entries()) {
        if (!Array.isArray(list) || list.length === 0) continue;
        const items = this.store.getElectricalItemsForPin?.(nodeId, pinName) || [];
        const bad = items.filter((i) => i.level === "danger" || i.level === "error" || i.level === "warning");
        if (bad.length === 0) continue;
        const level = bad.some((i) => i.level === "danger" || i.level === "error") ? "danger" : "warning";
        const sprite = makeElectricalBadgeSprite(level, bad.length, true);
        const pos = list[0].hitMesh.position;
        sprite.position.set(pos.x, pos.y + 4.4, pos.z);
        sprite.userData = { hitKind: "pinBadge", nodeId, pinName, level, items: bad };
        bNode.group.add(sprite);
        this.pinBadgeSprites.set(`${nodeId}:${pinName}`, { sprite, level, items: bad });
        this.elecBadgeHitMeshes.push(sprite);
      }
    }

    if (this.scene) this.scene.updateMatrixWorld(true);
    this.requestRender();
  }

  setRadioStatusMap(mapOrList) {
    this._radioStatusByNode.clear();
    if (mapOrList instanceof Map) {
      for (const [k, v] of mapOrList.entries()) {
        if (k && v) this._radioStatusByNode.set(String(k), v);
      }
    } else if (Array.isArray(mapOrList)) {
      for (const item of mapOrList) {
        if (item?.node) this._radioStatusByNode.set(String(item.node), item);
      }
    }
    this.updateWirelessOverlays();
  }

  setNetStatusMap(mapOrList) {
    this._netStatusByNode.clear();
    if (mapOrList instanceof Map) {
      for (const [k, v] of mapOrList.entries()) {
        if (k && v) this._netStatusByNode.set(String(k), v);
      }
    } else if (Array.isArray(mapOrList)) {
      for (const item of mapOrList) {
        if (item?.node) this._netStatusByNode.set(String(item.node), item);
      }
    }
    this.updateWirelessOverlays();
  }

  updateWirelessOverlays() {
    for (const rec of this.radioBadgeSprites.values()) {
      if (rec?.sprite) {
        if (rec.sprite.parent) rec.sprite.parent.remove(rec.sprite);
        rec.sprite.material?.map?.dispose?.();
        rec.sprite.material?.dispose?.();
      }
    }
    this.radioBadgeSprites.clear();

    for (const rec of this.wifiBadgeSprites.values()) {
      if (rec?.sprite) {
        if (rec.sprite.parent) rec.sprite.parent.remove(rec.sprite);
        rec.sprite.material?.map?.dispose?.();
        rec.sprite.material?.dispose?.();
      }
    }
    this.wifiBadgeSprites.clear();

    for (const [nodeId, bNode] of this.boardNodes.entries()) {
      const layout = getBoardLayout(bNode.profile);
      const [W, H] = Array.isArray(layout?.size) ? layout.size : [40, 60];
      const T = Number(layout?.thickness) || 1.6;

      const rSt = this._radioStatusByNode.get(nodeId);
      if (rSt?.on === true) {
        const sprite = makeRadioWaveSprite();
        sprite.position.set(-W * 0.34, T + 8.5, -H * 0.36);
        sprite.userData = { hitKind: "radioBadge", nodeId };
        bNode.group.add(sprite);
        this.radioBadgeSprites.set(nodeId, { sprite, on: true });
      }

      const nSt = this._netStatusByNode.get(nodeId);
      const wifiState = nSt?.state || "";
      if (
        wifiState === "connected" ||
        wifiState === "connecting" ||
        wifiState === "wrong_pass" ||
        wifiState === "no_ssid"
      ) {
        const sprite = makeWifiBadgeSprite(wifiState);
        sprite.position.set(W * 0.34, T + 8.5, -H * 0.36);
        sprite.userData = { hitKind: "wifiBadge", nodeId, state: wifiState };
        bNode.group.add(sprite);
        this.wifiBadgeSprites.set(nodeId, { sprite, state: wifiState });
      }
    }

    if (this.scene) this.scene.updateMatrixWorld(true);
    this.requestRender();
  }

  setConfigStatusMap(mapOrList) {
    this._configStatusByNode.clear();
    if (mapOrList instanceof Map) {
      for (const [k, v] of mapOrList.entries()) {
        if (k && v) this._configStatusByNode.set(String(k), v);
      }
    } else if (Array.isArray(mapOrList)) {
      for (const item of mapOrList) {
        if (item?.node) this._configStatusByNode.set(String(item.node), item);
      }
    }
    this.updateConfigOverlays();
  }

  updateConfigOverlays() {
    for (const rec of this.configBadgeSprites.values()) {
      if (rec?.sprite) {
        if (rec.sprite.parent) rec.sprite.parent.remove(rec.sprite);
        rec.sprite.material?.map?.dispose?.();
        rec.sprite.material?.dispose?.();
      }
    }
    this.configBadgeSprites.clear();
    this.configBadgeHitMeshes = [];

    for (const [nodeId, bNode] of this.boardNodes.entries()) {
      const st = this._configStatusByNode.get(nodeId);
      if (!st || !st.count) continue;
      const layout = getBoardLayout(bNode.profile);
      const [_W, H] = Array.isArray(layout?.size) ? layout.size : [40, 60];
      const T = Number(layout?.thickness) || 1.6;
      const level = st.level === "error" ? "error" : "warning";
      const sprite = makeConfigBadgeSprite(level, st.count);
      sprite.position.set(0, T + 9.5, -H * 0.40);
      sprite.userData = {
        hitKind: "configBadge",
        nodeId,
        level,
        count: st.count,
        errors: st.errors || 0,
        warnings: st.warnings || 0,
      };
      bNode.group.add(sprite);
      this.configBadgeSprites.set(nodeId, { sprite, level, count: st.count });
      this.configBadgeHitMeshes.push(sprite);
    }

    if (this.scene) this.scene.updateMatrixWorld(true);
    this.requestRender();
  }

  flashEspnowPacket(item) {
    if (!item || typeof item !== "object" || !this.scene || this.mode !== "3d") return;
    const now = performance.now();
    // Strictly <= 5 flashes/sec (decorative only; real log is in Bus tab)
    if (now - this._lastRadioFlashAt < 200) return;
    const fromId = String(item.from || "");
    const fromNode = this.boardNodes.get(fromId);
    if (!fromNode?.group) return;

    let targets = Array.isArray(item.to) ? item.to.map((x) => String(x)).filter((x) => x && x !== fromId) : [];
    if (targets.length === 0 && item.dst) {
      const dstUp = String(item.dst).toUpperCase();
      for (const [nid, st] of this._radioStatusByNode.entries()) {
        if (nid !== fromId && String(st?.mac || "").toUpperCase() === dstUp) {
          targets.push(nid);
          break;
        }
      }
    }
    if (targets.length === 0) return;

    this._lastRadioFlashAt = now;
    if (!this._radioFlashGroup.parent) {
      this.scene.add(this._radioFlashGroup);
    }
    this.scene.updateMatrixWorld(true);
    const p0 = new THREE.Vector3();
    fromNode.group.getWorldPosition(p0);
    p0.y += 10;

    const ok = item.ok !== false;
    const color = ok ? 0x38bdf8 : 0xef4444;
    for (const tid of targets.slice(0, 4)) {
      const toNode = this.boardNodes.get(tid);
      if (!toNode?.group) continue;
      const p1 = new THREE.Vector3();
      toNode.group.getWorldPosition(p1);
      p1.y += 10;
      const mid = p0.clone().add(p1).multiplyScalar(0.5);
      mid.y += Math.max(22, Math.min(48, p0.distanceTo(p1) * 0.22));
      const curve = new THREE.QuadraticBezierCurve3(p0, mid, p1);
      const pts = curve.getPoints(20);
      const geom = new THREE.BufferGeometry().setFromPoints(pts);
      const mat = new THREE.LineDashedMaterial({
        color,
        dashSize: 4,
        gapSize: 3,
        transparent: true,
        opacity: 0.72,
        depthTest: false,
      });
      const line = new THREE.Line(geom, mat);
      line.computeLineDistances();
      line.renderOrder = 998;
      this._radioFlashGroup.add(line);
      this._radioFlashes.push({ line, geom, mat, startTime: now, durationMs: 420 });
    }
    this.requestRender();
  }

  _stepRadioFlashes(now) {
    if (!this._radioFlashes || this._radioFlashes.length === 0) return false;
    let remaining = [];
    for (const fl of this._radioFlashes) {
      const t = (now - fl.startTime) / fl.durationMs;
      if (t >= 1) {
        if (fl.line.parent) fl.line.parent.remove(fl.line);
        fl.geom?.dispose?.();
        fl.mat?.dispose?.();
      } else {
        fl.mat.opacity = 0.72 * (1 - t);
        remaining.push(fl);
      }
    }
    this._radioFlashes = remaining;
    return remaining.length > 0;
  }

  _clearSurfaceFrameGroups() {
    for (const fg of this._surfaceFrameGroups) {
      if (fg?.parent) fg.parent.remove(fg);
    }
    this._surfaceFrameGroups = [];
  }

  _rebuildObjects() {
    // Detach existing object roots and surface frame wrappers cleanly before rebuild
    this._clearSurfaceFrameGroups();
    for (const prev of this.objectNodes.values()) {
      if (prev?.root?.parent) prev.root.parent.remove(prev.root);
    }
    this._clearGroup(this.objectsGroup);
    this.objectNodes.clear();
    this.objectSolidMeshes = [];
    this.mountMarkers = [];

    const ringGeo = new THREE.TorusGeometry(4.5, 0.7, 8, 20);
    for (const obj of this.store.getObjects?.() || []) {
      let built = null;
      if (obj.prim && typeof obj.prim === "object") {
        if (obj.prim.type === "visual") {
          const cachedVis = modelManager.getCachedVisual(obj.prim.ref);
          if (!cachedVis) {
            modelManager.ensureVisualModel(obj.prim.ref, computePrimSize(obj.prim));
          }
          built = buildPrim3D(obj.prim, obj.name, cachedVis);
        } else {
          built = buildPrim3D(obj.prim, obj.name);
        }
      } else {
        const cached = modelManager.getCachedObject(obj.model);
        if (!cached) {
          modelManager.ensureObjectModel(obj.model);
        }
        const manifestEntry = this.store.objectModels?.[obj.model] || null;
        built =
          cached?.status === "ok" && cached.templateScene
            ? buildObject3DFromGlb(cached)
            : buildObjectFallback3D(obj, manifestEntry);
      }

      const root = new THREE.Group();
      const [wx, wy, wz] = sceneToWorld(obj.pos);
      root.position.set(wx, wy, wz);
      root.rotation.y = rotDegToY(obj.rot || 0);

      // localSpaceGroup applies `tilt` (local X rotation after `rot`) + vertical lift so standing panels sit cleanly at Y = 0
      const localSpaceGroup = new THREE.Group();
      const tiltDeg = Number(obj.tilt) || 0;
      localSpaceGroup.position.y = computeTiltLiftY(built.size, tiltDeg);
      localSpaceGroup.rotation.x = THREE.MathUtils.degToRad(tiltDeg);
      localSpaceGroup.add(built.group);
      root.add(localSpaceGroup);

      // Selection bounding outline inside localSpaceGroup so it tilts with the object
      const [sw, sh, sd] = built.size;
      const isSelected = this.store.selectedObjectId === obj.id;
      const selRing = new THREE.LineSegments(
        new THREE.EdgesGeometry(new THREE.BoxGeometry(sw + 3, Math.max(1.2, sh + 1.2), sd + 3)),
        new THREE.LineBasicMaterial({ color: obj.prim?.type === "visual" ? 0xf59e0b : 0x38bdf8 })
      );
      selRing.position.y = Math.max(0.6, sh / 2);
      selRing.visible = isSelected;
      localSpaceGroup.add(selRing);

      const nodeLabel = obj.model || obj.prim?.ref || obj.prim?.type || "object";
      for (const sm of built.shellMeshes) {
        sm.userData = {
          ...(sm.userData || {}),
          hitKind: "object",
          objId: obj.id,
          nodeName: sm.name || nodeLabel,
        };
        this.objectSolidMeshes.push(sm);
      }

      // Add visual mount rings + labels inside each mount_* node (§18.4)
      for (const [mLower, mNode] of built.mountNodes.entries()) {
        const mName = mNode.name || mLower;
        const shortLabel = mName.replace(/^mount_/i, "");
        const ringMat = new THREE.MeshStandardMaterial({
          color: 0x38bdf8,
          emissive: 0x38bdf8,
          emissiveIntensity: 0.9,
          roughness: 0.3,
        });
        const ringMesh = new THREE.Mesh(ringGeo, ringMat);
        ringMesh.rotation.x = Math.PI / 2;
        ringMesh.position.set(0, 0.8, 0);
        ringMesh.visible = this.showMounts;
        mNode.add(ringMesh);

        const sprite = makeMountSprite(shortLabel);
        sprite.position.set(0, 10, 0);
        sprite.visible = this.showMounts;
        mNode.add(sprite);

        this.mountMarkers.push({
          objId: obj.id,
          mountName: mName,
          mountNode: mNode,
          ringMesh,
          ringMat,
          sprite,
        });
      }

      // Restore current pivot angles so rebuilds never reset live door positions (§18.5)
      for (const [pLower, piv] of built.pivotNodes.entries()) {
        const key = `${obj.id}:${pLower}`;
        let st = this.pivotStates.get(key);
        if (!st) {
          st = { currentDeg: 0, targetDeg: 0, animStartDeg: 0, animStartTime: 0, animDurationMs: 120 };
          this.pivotStates.set(key, st);
        }
        piv.node.rotation.x = piv.origRotX + THREE.MathUtils.degToRad(st.currentDeg);
      }

      this.objectsGroup.add(root);
      this.objectNodes.set(obj.id, {
        obj,
        built,
        root,
        localSpaceGroup,
        mountNodes: built.mountNodes,
        pivotNodes: built.pivotNodes,
        shellMeshes: built.shellMeshes,
        selectRing: selRing,
      });
    }
  }

  /**
   * Unified hierarchical parenting for objects, board, and instances (§18.3, §19.3).
   * Supports mount_*, free-form surface {object, at, normal, spin}, and servo horn {inst, mount: "horn"}.
   */
  _attachAllSceneNodes() {
    this._clearSurfaceFrameGroups();

    const attachOne = (nodeObj, cfg, defaultParent, itemLabel) => {
      const att = cfg?.attach;
      if (att && att.inst && att.mount === "horn") {
        const sNode = this.instanceNodes.get(att.inst);
        const hNode = sNode?.built?.hornMountNode;
        if (hNode) {
          if (nodeObj.parent !== hNode) hNode.add(nodeObj);
          const p = cfg.pos || [0, 0, 0];
          nodeObj.position.set(Number(p[0]) || 0, Number(p[1]) || 0, Number(p[2]) || 0);
          nodeObj.rotation.set(0, rotDegToY(cfg.rot || 0), 0);
          return;
        }
      }
      if (att && att.object && Array.isArray(att.at) && Array.isArray(att.normal)) {
        const oNode = this.objectNodes.get(att.object);
        if (oNode?.localSpaceGroup) {
          const frame = computeSurfaceFrame(att.at, att.normal, att.spin || 0);
          const frameGrp = new THREE.Group();
          frameGrp.position.copy(frame.position);
          frameGrp.quaternion.copy(frame.quaternion);
          oNode.localSpaceGroup.add(frameGrp);
          this._surfaceFrameGroups.push(frameGrp);
          frameGrp.add(nodeObj);
          const p = cfg.pos || [0, 0, 0];
          nodeObj.position.set(Number(p[0]) || 0, Number(p[1]) || 0, Number(p[2]) || 0);
          nodeObj.rotation.set(0, rotDegToY(cfg.rot || 0), 0);
          return;
        }
      }
      if (att && att.object && att.mount) {
        const oNode = this.objectNodes.get(att.object);
        const mNode = oNode?.mountNodes.get(String(att.mount).toLowerCase());
        if (mNode) {
          if (nodeObj.parent !== mNode) mNode.add(nodeObj);
          const p = cfg.pos || [0, 0, 0];
          nodeObj.position.set(Number(p[0]) || 0, Number(p[1]) || 0, Number(p[2]) || 0);
          const xAxis = mNode.userData?.x_axis;
          const uprightOffset = itemLabel !== "board" && Array.isArray(xAxis) && Number(xAxis[0]) < -0.5 ? Math.PI : 0;
          nodeObj.rotation.set(0, rotDegToY(cfg.rot || 0) + uprightOffset, 0);
          return;
        }
        if (oNode?.localSpaceGroup) {
          if (nodeObj.parent !== oNode.localSpaceGroup) oNode.localSpaceGroup.add(nodeObj);
          nodeObj.position.set(0, 0, 0);
          nodeObj.rotation.set(0, rotDegToY(cfg.rot || 0), 0);
          const wKey = `${itemLabel}:${att.object}:${att.mount}`;
          if (!this._warnedMissingMounts.has(wKey)) {
            this._warnedMissingMounts.add(wKey);
            console.warn(`[mount] Điểm gắn ${att.mount} không tồn tại trong model ${oNode.obj.model}; đặt ${itemLabel} tại gốc vật thể.`);
          }
          return;
        }
      }

      if (nodeObj.parent !== defaultParent) defaultParent.add(nodeObj);
      const [wx, wy, wz] = sceneToWorld(cfg?.pos || [0, 0]);
      nodeObj.position.set(wx, wy, wz);
      nodeObj.rotation.set(0, rotDegToY(cfg?.rot || 0), 0);
    };

    for (const oNode of this.objectNodes.values()) {
      attachOne(oNode.root, oNode.obj, this.objectsGroup, `object:${oNode.obj.id}`);
    }
    if (this.boardNodes.size > 0) {
      for (const [nid, bNode] of this.boardNodes.entries()) {
        const boardCfg = this.store.getBoardSceneEntry?.(nid) || { pos: [0, 0], rot: 0 };
        attachOne(bNode.group, boardCfg, this.scene, `board:${nid}`);
      }
    } else if (this.boardGroup) {
      const boardCfg = this.store.scene.board || { pos: [0, 0], rot: 0 };
      attachOne(this.boardGroup, boardCfg, this.scene, "board");
    }
    for (const iNode of this.instanceNodes.values()) {
      attachOne(iNode.root, iNode.inst, this.partsGroup, `inst:${iNode.inst.id}`);
    }
  }

  _rebuildAllBoards(boardEntries, isMulti) {
    // Detach previous extra board groups (reuse this.boardGroup for first node)
    for (const bn of this.boardNodes.values()) {
      if (bn.group && bn.group !== this.boardGroup && bn.group.parent) {
        bn.group.parent.remove(bn.group);
      }
    }
    this.boardNodes.clear();
    this._clearGroup(this.boardGroup);
    this.boardPinEntries = [];
    this.boardPinByKey.clear();
    this.boardPinListByName.clear();
    this.boardOnboardParts = [];
    this.boardSolidMeshes = [];
    this.boardBodyHitMeshes = [];
    this.boardPartHitMeshes = [];

    boardEntries.forEach((be, idx) => {
      const grp = idx === 0 ? this.boardGroup : new THREE.Group();
      if (grp.parent !== this.scene) this.scene.add(grp);
      const built = this._buildSingleBoardIntoGroup(grp, be.profile, be.nodeId, be.name, isMulti, be.selected);
      if (built) {
        this.boardNodes.set(be.nodeId, built);
        if (idx === 0) {
          for (const [pn, arr] of built.pinListByName.entries()) {
            this.boardPinListByName.set(pn, arr);
          }
        }
      }
    });
  }

  _buildSingleBoardIntoGroup(targetGroup, profile, nodeId = "main", nodeName = "", isMulti = false, isSelected = false) {
    this._clearGroup(targetGroup);
    const bPinEntries = [];
    const bPinByKey = new Map();
    const bPinListByName = new Map();
    const bOnboardParts = [];
    const bSolidMeshes = [];
    const bBodyHitMeshes = [];
    const bPartHitMeshes = [];

    const layout = getBoardLayout(profile);
    if (!layout) return null;

    const [W, H] = layout.size;
    const T = Number(layout.thickness) || 1.6;

    // Optional board_<board_id>.glb replacement (§17.4b)
    const boardModelKey = `board_${profile.id}`;
    const boardModel = modelManager.getCached(boardModelKey);
    if (!boardModel) {
      modelManager.ensureModel(boardModelKey, [W, T + 6, H], { allowKinds: ["board", "part"] });
    }
    const useBoardGlb = boardModel?.status === "ok" && boardModel.templateScene;

    if (useBoardGlb) {
      const clonedBoard = boardModel.templateScene.clone(true);
      clonedBoard.position.y += boardModel.yOffset || 0;
      clonedBoard.traverse((ch) => {
        if (ch.isMesh) {
          ch.userData = { ...(ch.userData || {}), hitKind: "boardBody", nodeId };
          bBodyHitMeshes.push(ch);
          this.boardBodyHitMeshes.push(ch);
        }
      });
      targetGroup.add(clonedBoard);
      bSolidMeshes.push(clonedBoard);
      this.boardSolidMeshes.push(clonedBoard);
    } else {
      // PCB slab
      const pcbColor = new THREE.Color(layout.color || "#0d3b2e");
      const pcbMesh = new THREE.Mesh(
        new THREE.BoxGeometry(W, T, H),
        new THREE.MeshStandardMaterial({ color: pcbColor, roughness: 0.55, metalness: 0.08 })
      );
      pcbMesh.position.set(0, T / 2, 0);
      pcbMesh.userData = { hitKind: "boardBody", nodeId };
      targetGroup.add(pcbMesh);
      bSolidMeshes.push(pcbMesh);
      bBodyHitMeshes.push(pcbMesh);
      this.boardSolidMeshes.push(pcbMesh);
      this.boardBodyHitMeshes.push(pcbMesh);

      // Subtle silkscreen board label
      const isDarkPcb = pcbColor.r + pcbColor.g + pcbColor.b < 1.2;
      const isDiscovery = layout.model === "stm32f4_discovery";
      const isNucleo144 = layout.model === "nucleo144";
      const isPicoModel = layout.model === "pico" || layout.model === "pico2";
      const hasBottomSwd = (layout.parts || []).some(
        (p) => String(p.kind || "").toLowerCase() === "swd" && (Number(p.pos?.[1]) || 0) > H * 0.7
      );
      const silkText = isDiscovery
        ? "STM32F4DISCOVERY"
        : isNucleo144
        ? String(profile.name || profile.id || "NUCLEO-144").split(/\s*\(/)[0].trim()
        : layout.model === "pico2"
        ? "Pico 2"
        : layout.model === "pico"
        ? "Pico"
        : profile.id || "BOARD";
      const silkTex = makeBoardLabelTexture(
        silkText,
        isDarkPcb ? "#1e293b" : "#e2e8f0",
        isDarkPcb ? "#e2e8f0" : "#0f172a"
      );
      const silkW = isNucleo144 ? Math.min(W * 0.44, 31) : Math.min(W * 0.56, 36);
      const silkH = isDiscovery ? 5.5 : isNucleo144 ? 5.0 : isPicoModel || hasBottomSwd ? 4.2 : 7;
      const silkZ = isDiscovery
        ? 26 - H / 2
        : isNucleo144
        ? 90.0 - H / 2
        : isPicoModel || hasBottomSwd
        ? Math.min(H / 2 - 12.5, 38 - H / 2)
        : H / 2 - 6.5;
      const silkPlane = new THREE.Mesh(
        new THREE.PlaneGeometry(silkW, silkH),
        new THREE.MeshBasicMaterial({ map: silkTex })
      );
      silkPlane.rotation.x = -Math.PI / 2;
      silkPlane.position.set(0, T + 0.05, silkZ);
      targetGroup.add(silkPlane);

      if (isDiscovery || isNucleo144) {
        // Subtle silkscreen divider between ST-LINK and target MCU section
        const divLine = new THREE.Mesh(
          new THREE.PlaneGeometry(W - 4, 0.55),
          new THREE.MeshBasicMaterial({ color: isDarkPcb ? 0xe2e8f0 : 0x64748b })
        );
        divLine.rotation.x = -Math.PI / 2;
        divLine.position.set(0, T + 0.04, (isNucleo144 ? 25.5 : 16.2) - H / 2);
        targetGroup.add(divLine);
      }
    }

    // Floating node name label sprite in multi-board mode (§23.6)
    let labelSprite = null;
    if (isMulti) {
      labelSprite = makeNodeLabelSprite(nodeName || nodeId, nodeId, isSelected);
      labelSprite.position.set(0, T + 22, -H / 2 - 6);
      targetGroup.add(labelSprite);

      // Subtle active/selected outline ring on table under the board
      if (isSelected) {
        const ring = new THREE.LineSegments(
          new THREE.EdgesGeometry(new THREE.BoxGeometry(W + 4, 0.8, H + 4)),
          new THREE.LineBasicMaterial({ color: 0x38bdf8 })
        );
        ring.position.y = 0.4;
        targetGroup.add(ring);
      }
    }

    // Map profile.pins by name + UART-only pins from profile.uarts (e.g. PA2/PA3, TX0/RX0, GPIO9/GPIO10)
    const profilePinMap = new Map();
    for (const p of profile.pins || []) {
      profilePinMap.set(p.name, p);
    }
    const uartPinSet = new Set();
    if (profile.uarts && typeof profile.uarts === "object") {
      for (const cfg of Object.values(profile.uarts)) {
        for (const k of ["tx", "rx"]) {
          const arr = Array.isArray(cfg?.[k]) ? cfg[k] : typeof cfg?.[k] === "string" ? [cfg[k]] : [];
          for (const pn of arr) uartPinSet.add(String(pn).toUpperCase());
        }
      }
    }
    const isEsp32 = profile.family === "esp32";

    // Build headers (§17.2, §38.2 female/male styles & layout.labels)
    const shroudMat = new THREE.MeshStandardMaterial({ color: 0x111827, roughness: 0.72 });
    const femaleHoleMat = new THREE.MeshBasicMaterial({ color: 0x020617 });
    const pinGeo = new THREE.CylinderGeometry(0.45, 0.45, 5.4, 8);
    const femaleRimGeo = new THREE.BoxGeometry(1.55, 0.35, 1.55);
    const femaleHoleGeo = new THREE.BoxGeometry(0.95, 0.45, 0.95);
    const hitGeo = new THREE.SphereGeometry(1.15, 8, 8);
    const hitMat = new THREE.MeshBasicMaterial({ visible: false });
    const castPadGeo = new THREE.CylinderGeometry(0.58, 0.58, T + 0.08, 10);
    const castHoleGeo = new THREE.CylinderGeometry(0.32, 0.32, T + 0.16, 8);
    const castGoldMat = new THREE.MeshStandardMaterial({ color: 0xeab308, metalness: 0.78, roughness: 0.25 });
    const castHoleMat = new THREE.MeshBasicMaterial({ color: 0x0f172a });
    const layoutLabels = layout.labels && typeof layout.labels === "object" ? layout.labels : null;

    const countByName = new Map();

    for (const hdr of layout.headers || []) {
      const rows = Number(hdr.rows) || 1;
      const cols = Number(hdr.cols) || 1;
      const pitch = Number(hdr.pitch) || 2.54;
      const ox = Number(hdr.origin?.[0]) || 0;
      const oy = Number(hdr.origin?.[1]) || 0;
      const pinsArr = Array.isArray(hdr.pins) ? hdr.pins : [];
      const isFemale = String(hdr.style || "male").toLowerCase() === "female";
      const isCastellatedHdr = Boolean(layout.castellated || hdr.castellated);

      const hw = cols * pitch + 0.4;
      const hd = rows * pitch + 0.4;
      const shroudH = isFemale ? 8.4 : 3.0;
      const shroud = new THREE.Mesh(new THREE.BoxGeometry(hw, shroudH, hd), shroudMat);
      const centerBx = ox + ((cols - 1) * pitch) / 2;
      const centerBy = oy + ((rows - 1) * pitch) / 2;
      shroud.position.set(centerBx - W / 2, T + shroudH / 2, centerBy - H / 2);
      targetGroup.add(shroud);
      bSolidMeshes.push(shroud);
      this.boardSolidMeshes.push(shroud);

      for (let r = 0; r < rows; r++) {
        for (let c = 0; c < cols; c++) {
          const flatIdx = r * cols + c;
          const pinName = pinsArr[flatIdx];
          const px = ox + c * pitch - W / 2;
          const pz = oy + r * pitch - H / 2;
          const pyTop = isFemale ? T + shroudH + 0.25 : T + 5.6;

          // Phase M4 (§39.2): gold-plated castellated half-hole edge pads along PCB side edges
          if (isCastellatedHdr && cols === 1 && Math.abs(Math.abs(px) - W / 2) <= 2.4) {
            const edgeX = px < 0 ? -W / 2 : W / 2;
            const cPad = new THREE.Mesh(castPadGeo, castGoldMat);
            cPad.position.set(edgeX, T / 2, pz);
            const cHole = new THREE.Mesh(castHoleGeo, castHoleMat);
            cHole.position.set(edgeX, T / 2, pz);
            targetGroup.add(cPad, cHole);
          }

          const pinInfo = pinName ? profilePinMap.get(pinName) || null : null;
          const upPin = pinName ? String(pinName).toUpperCase() : "";
          const espAlias = isEsp32 ? this._resolveUart0Alias(upPin, profile, true) : upPin;
          const isUartOnlyPin = Boolean(!pinInfo && espAlias && uartPinSet.has(espAlias));
          const connectable = Boolean(pinInfo || isUartOnlyPin);
          const powerRail = resolvePowerRail(pinName, profile);
          const isDisplayPower = pinName && DISPLAY_POWER_LABELS.has(upPin);
          const reserved = !connectable && !powerRail;

          let baseHex = 0x64748b;
          if (connectable) baseHex = 0xfacc15;
          else if (powerRail === "3V3") baseHex = 0xef4444;
          else if (powerRail === "5V" || powerRail === "VIN") baseHex = 0xf97316;
          else if (powerRail === "GND") baseHex = 0x94a3b8;
          else if (isDisplayPower) baseHex = 0x78716c;

          const mat = new THREE.MeshStandardMaterial({
            color: baseHex,
            emissive: 0x000000,
            emissiveIntensity: 0,
            metalness: isFemale ? 0.35 : 0.65,
            roughness: isFemale ? 0.45 : 0.3,
          });
          let pinMesh;
          if (isFemale) {
            pinMesh = new THREE.Mesh(femaleRimGeo, mat);
            pinMesh.position.set(px, T + shroudH + 0.02, pz);
            const hole = new THREE.Mesh(femaleHoleGeo, femaleHoleMat);
            hole.position.set(px, T + shroudH + 0.08, pz);
            targetGroup.add(pinMesh, hole);
          } else {
            pinMesh = new THREE.Mesh(pinGeo, mat);
            pinMesh.position.set(px, T + 2.9, pz);
            targetGroup.add(pinMesh);
          }

          if (pinName) {
            const occIdx = countByName.get(pinName) || 0;
            countByName.set(pinName, occIdx + 1);
            const hdrName = hdr.name || "";
            const hdrLabels = hdr.labels && typeof hdr.labels === "object" ? hdr.labels : null;
            const altLabel =
              (Array.isArray(hdr.labels)
                ? hdr.labels[flatIdx]
                : hdrLabels?.[String(flatIdx)] ?? hdrLabels?.[flatIdx]) ||
              (layoutLabels &&
                (layoutLabels[`${hdrName}:${flatIdx}`] ||
                  layoutLabels[`${hdrName}#${flatIdx}`] ||
                  layoutLabels[`${hdrName}.${flatIdx}`] ||
                  layoutLabels[`${pinName}#${occIdx}`] ||
                  layoutLabels[`${hdrName}:${pinName}`])) ||
              "";
            const altLabelStr = altLabel ? String(altLabel).trim() : "";

            // Optional PCB silkscreen secondary label (e.g. Uno/Mega J_D8_13 {"0":"SCL","1":"SDA"})
            if (altLabelStr) {
              const hdrPcbColor = new THREE.Color(layout.color || "#0d3b2e");
              const isDarkHdrPcb = hdrPcbColor.r + hdrPcbColor.g + hdrPcbColor.b < 1.2;
              const inwardZ = centerBy < H / 2 ? 2.5 : -2.5;
              const pinLblTex = makeBoardLabelTexture(
                altLabelStr,
                isDarkHdrPcb ? "#0f172a" : "#e2e8f0",
                isDarkHdrPcb ? "#f8fafc" : "#0f172a"
              );
              const pinLblMesh = new THREE.Mesh(
                new THREE.PlaneGeometry(2.35, 1.45),
                new THREE.MeshBasicMaterial({ map: pinLblTex })
              );
              pinLblMesh.rotation.x = -Math.PI / 2;
              pinLblMesh.position.set(px, T + 0.06, pz + inwardZ);
              targetGroup.add(pinLblMesh);
            }

            const hitMesh = new THREE.Mesh(hitGeo, hitMat);
            hitMesh.position.set(px, pyTop, pz);

            const entry = {
              nodeId,
              pinName,
              altLabel: altLabelStr,
              headerName: hdrName,
              pinIndex: occIdx,
              logicV: Number(profile?.logic_v) || 3.3,
              mesh: pinMesh,
              hitMesh,
              mat,
              baseHex,
              connectable,
              powerRail,
              reserved,
              pinInfo,
            };
            hitMesh.userData = { hitKind: "boardPin", nodeId, entry };
            targetGroup.add(hitMesh);

            bPinEntries.push(entry);
            bPinByKey.set(`${pinName}#${occIdx}`, entry);
            if (!bPinListByName.has(pinName)) bPinListByName.set(pinName, []);
            bPinListByName.get(pinName).push(entry);

            this.boardPinEntries.push(entry);
            this.boardPinByKey.set(`${nodeId}:${pinName}#${occIdx}`, entry);
          }
        }
      }
    }

    // Build onboard parts (MCU, LEDs, USER/RESET buttons, USB ports, Audio jack, chips, §36.6)
    const parseHexColor = (raw, fallback) => {
      const s = typeof raw === "string" ? raw.trim() : "";
      return /^#[0-9a-f]{6}$/i.test(s) ? s.toLowerCase() : fallback;
    };
    for (const bp of layout.parts || []) {
      const [pw, pd] = Array.isArray(bp.size) ? bp.size : [8, 8];
      const lx = (Number(bp.pos?.[0]) || 0) - W / 2;
      const lz = (Number(bp.pos?.[1]) || 0) - H / 2;
      const nameUpper = String(bp.name || "").toUpperCase();
      const kind = String(bp.kind || "").toLowerCase();

      const isWs2812Part = kind === "ws2812";
      const isLedPart =
        !isWs2812Part &&
        (kind === "led" ||
          (!kind &&
            ((/^LD\d+$/.test(nameUpper) && Boolean(bp.pin)) ||
              nameUpper === "LD2" ||
              nameUpper === "LED" ||
              nameUpper.startsWith("LED_") ||
              nameUpper.startsWith("LED ") ||
              (nameUpper.startsWith("PC13") && Boolean(bp.pin)))));
      const isBtnPart =
        (kind === "button" && Boolean(bp.pin)) ||
        (!kind && (nameUpper === "B1" || (nameUpper === "BOOT" && Boolean(bp.pin))));
      const isResetPart =
        kind === "reset" ||
        (kind === "button" && !bp.pin) ||
        (!kind && (nameUpper === "B2" || nameUpper === "RESET" || nameUpper === "RST" || nameUpper === "EN"));
      const isUsbPart = kind === "usb" || (!kind && nameUpper === "USB");
      const isJackPart = kind === "jack";
      const isIcspPart = kind === "icsp" || (!kind && nameUpper === "ICSP");
      const isSwdPart = kind === "swd";
      const isJumperPart =
        !kind && ((nameUpper === "BOOT" && !bp.pin) || nameUpper === "BOOT0" || nameUpper === "BOOT1" || nameUpper === "JUMPERS");
      const isXtalPart = !kind && (nameUpper === "XTAL" || nameUpper === "CRYSTAL" || nameUpper.includes("8MHZ"));

      if (isWs2812Part) {
        // Phase M2 (§37.2 & §37.5): Onboard addressable RGB LED (WS2812 SMD 5050/3535)
        const pkgW = Math.max(pw, 2.4);
        const pkgD = Math.max(pd, 2.4);
        const pkg = new THREE.Mesh(
          new THREE.BoxGeometry(pkgW, 0.75, pkgD),
          new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.42 })
        );
        pkg.position.set(lx, T + 0.38, lz);
        const lensR = Math.min(pkgW, pkgD) * 0.36;
        const lensMat = new THREE.MeshStandardMaterial({
          color: 0x334155,
          emissive: 0x000000,
          emissiveIntensity: 0,
          roughness: 0.22,
        });
        const lens = new THREE.Mesh(new THREE.CylinderGeometry(lensR, lensR * 1.05, 0.45, 16), lensMat);
        lens.position.set(lx, T + 0.85, lz);
        targetGroup.add(pkg, lens);
        const rec = {
          nodeId,
          name: bp.name || "RGB",
          pin: bp.pin,
          color: "#000000",
          on: false,
          brightness: 0,
          mesh: lens,
          mat: lensMat,
          kind: "ws2812",
        };
        bOnboardParts.push(rec);
        this.boardOnboardParts.push(rec);
      } else if (isLedPart) {
        const ledRole = String(bp.role || (bp.pin ? "gpio" : "power")).toLowerCase();
        const ledUart = bp.uart ? String(bp.uart).toUpperCase() : (ledRole === "uart_tx" || ledRole === "uart_rx" ? "UART0" : null);
        const ledColorHex = parseHexColor(bp.color, ledRole === "power" ? "#22c55e" : "#22c55e");
        const baseColor = new THREE.Color(ledColorHex);
        const offColor = baseColor.clone().multiplyScalar(0.32);
        const initOn = ledRole === "power";
        const initB = initOn ? 1 : 0;
        const onColInit = baseColor.clone().lerp(new THREE.Color(0xffffff), 0.22);
        const mat = new THREE.MeshStandardMaterial({
          color: initOn ? onColInit : offColor.clone(),
          emissive: baseColor.clone(),
          emissiveIntensity: 0.05 + initB * 2.5,
          roughness: 0.25,
        });
        const ledW = Math.max(pw, 1.8);
        const ledD = Math.max(pd, 1.2);
        const smdPad = new THREE.Mesh(
          new THREE.BoxGeometry(ledW + 0.5, 0.35, ledD + 0.4),
          new THREE.MeshStandardMaterial({ color: 0xe2e8f0, roughness: 0.5 })
        );
        smdPad.position.set(lx, T + 0.18, lz);
        const led = new THREE.Mesh(new THREE.BoxGeometry(ledW, 1.4, ledD), mat);
        led.position.set(lx, T + 0.9, lz);
        targetGroup.add(smdPad, led);
        const rec = {
          nodeId,
          name: bp.name,
          pin: bp.pin || null,
          role: ledRole,
          uart: ledUart,
          color: ledColorHex,
          baseColor,
          offColor,
          on: initOn,
          brightness: initB,
          activeLow: bp.active_low !== undefined ? Boolean(bp.active_low) : undefined,
          mesh: led,
          mat,
          kind: "led",
        };
        bOnboardParts.push(rec);
        this.boardOnboardParts.push(rec);
      } else if (isBtnPart) {
        const base = new THREE.Mesh(
          new THREE.BoxGeometry(pw, 2.0, pd),
          new THREE.MeshStandardMaterial({ color: 0xd1d5db, roughness: 0.4 })
        );
        base.position.set(lx, T + 1.0, lz);
        const capHex = parseHexColor(bp.color, nameUpper === "B1" ? "#2563eb" : "#1e293b");
        const capMat = new THREE.MeshStandardMaterial({
          color: new THREE.Color(capHex),
          roughness: 0.4,
        });
        const resolveBtnActiveLow = () => {
          if (bp.active_low !== undefined) return Boolean(bp.active_low);
          const pinUp = String(bp.pin || "").trim().toUpperCase();
          const defBtns = Array.isArray(profile?.wiring?.buttons) ? profile.wiring.buttons : [];
          let matchIdx = -1;
          for (let i = 0; i < defBtns.length; i++) {
            const it = defBtns[i];
            const p = typeof it === "object" && it !== null ? it.pin : it;
            if (String(p || "").trim().toUpperCase() === pinUp) {
              matchIdx = i;
              if (typeof it === "object" && it !== null && it.active_low !== undefined) {
                return Boolean(it.active_low);
              }
              break;
            }
          }
          if (matchIdx >= 0 && profile?.buttons?.[matchIdx]?.default_active_low !== undefined) {
            return Boolean(profile.buttons[matchIdx].default_active_low);
          }
          const metaMatch = Array.isArray(profile?.buttons)
            ? profile.buttons.find((b) => String(b?.label || "").toUpperCase().startsWith(pinUp))
            : null;
          if (metaMatch && metaMatch.default_active_low !== undefined) {
            return Boolean(metaMatch.default_active_low);
          }
          if (profile?.buttons?.[0]?.default_active_low !== undefined) {
            return Boolean(profile.buttons[0].default_active_low);
          }
          return undefined;
        };
        const btnActiveLow = resolveBtnActiveLow();
        const cap = new THREE.Mesh(new THREE.CylinderGeometry(pw * 0.34, pw * 0.36, 2.2, 16), capMat);
        cap.position.set(lx, T + 3.1, lz);
        cap.userData = {
          hitKind: "boardPart",
          kind: "button",
          pin: bp.pin,
          name: bp.label || bp.name,
          activeLow: btnActiveLow,
          nodeId,
        };
        targetGroup.add(base, cap);
        const rec = {
          nodeId,
          name: bp.name,
          pin: bp.pin,
          color: capHex,
          activeLow: btnActiveLow,
          mesh: cap,
          mat: capMat,
          kind: "button",
          baseY: T + 3.1,
        };
        bOnboardParts.push(rec);
        this.boardOnboardParts.push(rec);
        bPartHitMeshes.push(cap);
        this.boardPartHitMeshes.push(cap);
      } else if (isResetPart) {
        const base = new THREE.Mesh(
          new THREE.BoxGeometry(pw, 1.8, pd),
          new THREE.MeshLambertMaterial({ color: 0xd1d5db })
        );
        base.position.set(lx, T + 0.9, lz);
        const resetHex = parseHexColor(bp.color, "#334155");
        const cap = new THREE.Mesh(
          new THREE.CylinderGeometry(Math.min(pw, pd) * 0.3, Math.min(pw, pd) * 0.32, 1.6, 12),
          new THREE.MeshLambertMaterial({ color: new THREE.Color(resetHex) })
        );
        cap.position.set(lx, T + 2.5, lz);
        targetGroup.add(base, cap);
        bSolidMeshes.push(base);
        this.boardSolidMeshes.push(base);
      } else if (isJumperPart) {
        const jmp = new THREE.Mesh(
          new THREE.BoxGeometry(pw, 3.6, pd),
          new THREE.MeshLambertMaterial({ color: 0xfacc15 })
        );
        jmp.position.set(lx, T + 1.8, lz);
        targetGroup.add(jmp);
        bSolidMeshes.push(jmp);
        this.boardSolidMeshes.push(jmp);
      } else if (isXtalPart) {
        const xt = new THREE.Mesh(
          new THREE.BoxGeometry(pw, 2.2, pd),
          new THREE.MeshLambertMaterial({ color: 0xd1d5db })
        );
        xt.position.set(lx, T + 1.1, lz);
        targetGroup.add(xt);
        bSolidMeshes.push(xt);
        this.boardSolidMeshes.push(xt);
      } else if (isIcspPart) {
        // 2x3 male pin header block for ICSP programming (visual-only, §38.2)
        const icspGroup = new THREE.Group();
        icspGroup.position.set(lx, T, lz);
        const baseW = Math.max(pw, 5.2);
        const baseD = Math.max(pd, 7.6);
        const colsI = baseW >= baseD ? 3 : 2;
        const rowsI = baseW >= baseD ? 2 : 3;
        const baseMesh = new THREE.Mesh(
          new THREE.BoxGeometry(colsI * 2.54 + 0.3, 2.4, rowsI * 2.54 + 0.3),
          shroudMat
        );
        baseMesh.position.set(0, 1.2, 0);
        icspGroup.add(baseMesh);
        const icspPinMat = new THREE.MeshStandardMaterial({ color: 0xfacc15, metalness: 0.72, roughness: 0.28 });
        const icspPinGeo = new THREE.CylinderGeometry(0.35, 0.35, 5.2, 6);
        for (let r = 0; r < rowsI; r++) {
          for (let c = 0; c < colsI; c++) {
            const p = new THREE.Mesh(icspPinGeo, icspPinMat);
            p.position.set((c - (colsI - 1) / 2) * 2.54, 2.8, (r - (rowsI - 1) / 2) * 2.54);
            icspGroup.add(p);
          }
        }
        targetGroup.add(icspGroup);
        bSolidMeshes.push(baseMesh);
        this.boardSolidMeshes.push(baseMesh);
      } else if (isSwdPart) {
        // Phase M4 (§39.2): 1x3 horizontal SWD debug header/pads (visual-only, no hitMesh)
        const swdGroup = new THREE.Group();
        swdGroup.position.set(lx, T, lz);
        const swdBase = new THREE.Mesh(
          new THREE.BoxGeometry(Math.max(pw, 7.6), 1.6, Math.max(pd, 2.4)),
          shroudMat
        );
        swdBase.position.set(0, 0.8, 0);
        swdGroup.add(swdBase);
        const swdPinMat = new THREE.MeshStandardMaterial({ color: 0xfacc15, metalness: 0.74, roughness: 0.26 });
        const swdPadGeo = new THREE.CylinderGeometry(0.75, 0.75, 0.14, 12);
        const swdPinGeo = new THREE.CylinderGeometry(0.32, 0.32, 4.0, 8);
        for (let i = 0; i < 3; i++) {
          const oxSwd = (i - 1) * 2.54;
          const pad = new THREE.Mesh(swdPadGeo, swdPinMat);
          pad.position.set(oxSwd, 0.08, 0);
          const p = new THREE.Mesh(swdPinGeo, swdPinMat);
          p.position.set(oxSwd, 2.2, 0);
          swdGroup.add(pad, p);
        }
        targetGroup.add(swdGroup);
        bSolidMeshes.push(swdBase);
        this.boardSolidMeshes.push(swdBase);
      } else if (isUsbPart) {
        const usbVariant = String(bp.variant || "").toLowerCase();
        const isUsbB = usbVariant === "usbb";
        const isUsbMini = usbVariant === "mini";
        const isUsbC = usbVariant === "usbc" || (!usbVariant && /usb-?c/i.test(String(bp.label || "")));
        const isMicro =
          usbVariant === "micro" ||
          (!usbVariant && (nameUpper.includes("OTG") || String(bp.label || "").toLowerCase().includes("micro")));
        const usbH = isUsbB ? 10.8 : isUsbMini ? 4.0 : isUsbC ? 2.6 : isMicro ? 2.8 : 3.8;
        const shellMat = new THREE.MeshStandardMaterial({ color: 0xcbd5e1, metalness: 0.82, roughness: 0.24 });
        const side = String(bp.side || "").toLowerCase();
        const effectiveSide =
          side === "left" || side === "right" || side === "top" || side === "bottom"
            ? side
            : isUsbB && lx < 0
            ? "left"
            : lz >= 0
            ? "bottom"
            : "top";
        const isHorizSide = effectiveSide === "left" || effectiveSide === "right";
        const sideSign = effectiveSide === "right" || effectiveSide === "bottom" ? 1 : -1;

        if (isUsbB) {
          // Arduino Uno / Mega full-size USB-B metallic cube receptacle
          const usb = new THREE.Mesh(new THREE.BoxGeometry(pw, usbH, pd), shellMat);
          usb.position.set(lx, T + usbH / 2, lz);
          const mouthW = isHorizSide ? 0.45 : pw * 0.68;
          const mouthD = isHorizSide ? pd * 0.68 : 0.45;
          const mouth = new THREE.Mesh(
            new THREE.BoxGeometry(mouthW, usbH * 0.64, mouthD),
            new THREE.MeshBasicMaterial({ color: 0x0f172a })
          );
          const core = new THREE.Mesh(
            new THREE.BoxGeometry(isHorizSide ? 0.52 : pw * 0.34, usbH * 0.28, isHorizSide ? pd * 0.34 : 0.52),
            new THREE.MeshStandardMaterial({ color: 0xe2e8f0, roughness: 0.45 })
          );
          if (isHorizSide) {
            mouth.position.set(lx + sideSign * (pw / 2 + 0.04), T + usbH * 0.52, lz);
            core.position.set(lx + sideSign * (pw / 2 + 0.08), T + usbH * 0.52, lz);
          } else {
            mouth.position.set(lx, T + usbH * 0.52, lz + sideSign * (pd / 2 + 0.04));
            core.position.set(lx, T + usbH * 0.52, lz + sideSign * (pd / 2 + 0.08));
          }
          targetGroup.add(usb, mouth, core);
          bSolidMeshes.push(usb);
          this.boardSolidMeshes.push(usb);
        } else if (isUsbC) {
          // USB Type-C metallic receptacle with rounded sides & inner tongue (e.g. ESP32-S3-DevKitC-1 dual USB-C)
          const rSide = usbH * 0.48;
          const coreW = Math.max(2.4, (isHorizSide ? pd : pw) - rSide * 2);
          const usbGroup = new THREE.Group();
          usbGroup.position.set(lx, T + usbH / 2, lz);
          if (effectiveSide === "left") usbGroup.rotation.y = Math.PI / 2;
          else if (effectiveSide === "right") usbGroup.rotation.y = -Math.PI / 2;
          else if (effectiveSide === "top") usbGroup.rotation.y = Math.PI;
          const depthLen = isHorizSide ? pw : pd;
          const widthLen = isHorizSide ? pd : pw;
          const usb = new THREE.Mesh(new THREE.BoxGeometry(coreW, usbH, depthLen), shellMat);
          const sideGeo = new THREE.CylinderGeometry(rSide, rSide, depthLen, 12);
          sideGeo.rotateX(Math.PI / 2);
          const leftSide = new THREE.Mesh(sideGeo, shellMat);
          leftSide.position.set(-coreW / 2, 0, 0);
          const rightSide = new THREE.Mesh(sideGeo, shellMat);
          rightSide.position.set(coreW / 2, 0, 0);
          const mouth = new THREE.Mesh(
            new THREE.BoxGeometry(widthLen * 0.74, usbH * 0.48, 0.42),
            new THREE.MeshBasicMaterial({ color: 0x0f172a })
          );
          mouth.position.set(0, 0, depthLen / 2 + 0.04);
          const tongue = new THREE.Mesh(
            new THREE.BoxGeometry(widthLen * 0.56, usbH * 0.14, 0.46),
            new THREE.MeshStandardMaterial({ color: 0x64748b, roughness: 0.4 })
          );
          tongue.position.set(0, 0, depthLen / 2 + 0.05);
          usbGroup.add(usb, leftSide, rightSide, mouth, tongue);
          targetGroup.add(usbGroup);
          bSolidMeshes.push(usb);
          this.boardSolidMeshes.push(usb);
        } else {
          const usb = new THREE.Mesh(new THREE.BoxGeometry(pw, usbH, pd), shellMat);
          usb.position.set(lx, T + usbH / 2, lz);
          const mouth = new THREE.Mesh(
            new THREE.BoxGeometry(isHorizSide ? 0.4 : pw * 0.72, usbH * 0.55, isHorizSide ? pd * 0.72 : 0.4),
            new THREE.MeshBasicMaterial({ color: 0x0f172a })
          );
          if (isHorizSide) {
            mouth.position.set(lx + sideSign * (pw / 2 + 0.05), T + usbH / 2, lz);
          } else {
            mouth.position.set(lx, T + usbH / 2, lz + sideSign * (pd / 2 + 0.05));
          }
          targetGroup.add(usb, mouth);
          bSolidMeshes.push(usb);
          this.boardSolidMeshes.push(usb);
        }
      } else if (isJackPart) {
        const jackVariant = String(bp.variant || "").toLowerCase();
        const side = String(bp.side || "").toLowerCase();
        if (jackVariant === "dc") {
          // 2.1 mm DC barrel power jack (Arduino Uno / Mega, black housing, §38.2)
          const jackH = 10.8;
          const dcSide =
            side === "left" || side === "right" || side === "top" || side === "bottom" ? side : "left";
          const isHoriz = dcSide === "left" || dcSide === "right";
          const sgn = dcSide === "right" || dcSide === "bottom" ? 1 : -1;
          const jackGroup = new THREE.Group();
          jackGroup.position.set(lx, T, lz);
          const body = new THREE.Mesh(
            new THREE.BoxGeometry(pw, jackH, pd),
            new THREE.MeshStandardMaterial({ color: 0x111827, roughness: 0.6 })
          );
          body.position.set(0, jackH / 2, 0);
          const holeR = Math.min(isHoriz ? pd : pw, jackH) * 0.32;
          const hole = new THREE.Mesh(
            new THREE.CylinderGeometry(holeR, holeR, 0.5, 16),
            new THREE.MeshBasicMaterial({ color: 0x020617 })
          );
          const pin = new THREE.Mesh(
            new THREE.CylinderGeometry(holeR * 0.28, holeR * 0.28, 1.2, 10),
            new THREE.MeshStandardMaterial({ color: 0xcbd5e1, metalness: 0.85, roughness: 0.22 })
          );
          if (isHoriz) {
            hole.rotation.z = Math.PI / 2;
            pin.rotation.z = Math.PI / 2;
            hole.position.set(sgn * (pw / 2 + 0.04), jackH * 0.52, 0);
            pin.position.set(sgn * (pw / 2 - 0.15), jackH * 0.52, 0);
          } else {
            hole.rotation.x = Math.PI / 2;
            pin.rotation.x = Math.PI / 2;
            hole.position.set(0, jackH * 0.52, sgn * (pd / 2 + 0.04));
            pin.position.set(0, jackH * 0.52, sgn * (pd / 2 - 0.15));
          }
          jackGroup.add(body, hole, pin);
          targetGroup.add(jackGroup);
          bSolidMeshes.push(body);
          this.boardSolidMeshes.push(body);
        } else if (jackVariant === "rj45") {
          // RJ45 Ethernet shielded metal receptacle (decorative on Nucleo-144, §41.9)
          const rjH = 13.4;
          const rjSide =
            side === "left" || side === "right" || side === "top" || side === "bottom"
              ? side
              : lz >= 0
              ? "bottom"
              : "top";
          const isHoriz = rjSide === "left" || rjSide === "right";
          const sgn = rjSide === "right" || rjSide === "bottom" ? 1 : -1;
          const jackGroup = new THREE.Group();
          jackGroup.position.set(lx, T, lz);
          const body = new THREE.Mesh(
            new THREE.BoxGeometry(pw, rjH, pd),
            new THREE.MeshStandardMaterial({ color: 0xcbd5e1, metalness: 0.78, roughness: 0.28 })
          );
          body.position.set(0, rjH / 2, 0);
          const spanW = isHoriz ? pd : pw;
          const mouthMain = new THREE.Mesh(
            new THREE.BoxGeometry(isHoriz ? 0.5 : spanW * 0.72, rjH * 0.56, isHoriz ? spanW * 0.72 : 0.5),
            new THREE.MeshBasicMaterial({ color: 0x0f172a })
          );
          const mouthTab = new THREE.Mesh(
            new THREE.BoxGeometry(isHoriz ? 0.52 : spanW * 0.3, rjH * 0.16, isHoriz ? spanW * 0.3 : 0.52),
            new THREE.MeshBasicMaterial({ color: 0x0f172a })
          );
          const ledG = new THREE.Mesh(
            new THREE.BoxGeometry(isHoriz ? 0.45 : 1.9, 1.3, isHoriz ? 1.9 : 0.45),
            new THREE.MeshStandardMaterial({ color: 0x22c55e, roughness: 0.35 })
          );
          const ledY = new THREE.Mesh(
            new THREE.BoxGeometry(isHoriz ? 0.45 : 1.9, 1.3, isHoriz ? 1.9 : 0.45),
            new THREE.MeshStandardMaterial({ color: 0xeab308, roughness: 0.35 })
          );
          if (isHoriz) {
            const faceX = sgn * (pw / 2 + 0.04);
            mouthMain.position.set(faceX, rjH * 0.44, 0);
            mouthTab.position.set(faceX, rjH * 0.76, 0);
            ledG.position.set(faceX, rjH * 0.84, -spanW * 0.33);
            ledY.position.set(faceX, rjH * 0.84, spanW * 0.33);
          } else {
            const faceZ = sgn * (pd / 2 + 0.04);
            mouthMain.position.set(0, rjH * 0.44, faceZ);
            mouthTab.position.set(0, rjH * 0.76, faceZ);
            ledG.position.set(-spanW * 0.33, rjH * 0.84, faceZ);
            ledY.position.set(spanW * 0.33, rjH * 0.84, faceZ);
          }
          jackGroup.add(body, mouthMain, mouthTab, ledG, ledY);
          targetGroup.add(jackGroup);
          bSolidMeshes.push(body);
          this.boardSolidMeshes.push(body);
        } else {
          // 3.5 mm TRS audio jack (e.g. STM32F4DISCOVERY CS43L22 output)
          const jackGroup = new THREE.Group();
          jackGroup.position.set(lx, T, lz);
          const body = new THREE.Mesh(
            new THREE.BoxGeometry(pw, 4.4, pd),
            new THREE.MeshStandardMaterial({ color: 0x14532d, roughness: 0.5 })
          );
          body.position.set(0, 2.2, 0);
          const barrel = new THREE.Mesh(
            new THREE.CylinderGeometry(2.1, 2.1, 2.2, 14),
            new THREE.MeshStandardMaterial({ color: 0xcbd5e1, metalness: 0.75, roughness: 0.25 })
          );
          barrel.rotation.x = Math.PI / 2;
          barrel.position.set(0, 2.3, pd / 2 + 0.9);
          const hole = new THREE.Mesh(
            new THREE.CylinderGeometry(1.2, 1.2, 0.4, 12),
            new THREE.MeshBasicMaterial({ color: 0x020617 })
          );
          hole.rotation.x = Math.PI / 2;
          hole.position.set(0, 2.3, pd / 2 + 1.9);
          jackGroup.add(body, barrel, hole);
          targetGroup.add(jackGroup);
          bSolidMeshes.push(body);
          this.boardSolidMeshes.push(body);
        }
      } else {
        const isMcuPart = kind === "mcu" || nameUpper === "MCU";
        const mcuVariant = String(bp.variant || "").toLowerCase();
        const isDipMcu = isMcuPart && mcuVariant === "dip";
        const isQfnMcu = isMcuPart && mcuVariant === "qfn";
        const isRfModule =
          isMcuPart &&
          !isDipMcu &&
          !isQfnMcu &&
          mcuVariant !== "tqfp" &&
          (isEsp32 || /wroom|mini|esp32/i.test(String(bp.label || "")) || bp.variant === "wroom" || bp.variant === "mini");
        const rotDeg =
          bp.rot !== undefined && bp.rot !== null
            ? Number(bp.rot) || 0
            : layout.model === "stm32f4_discovery" && isMcuPart
            ? 45
            : 0;
        const chipGroup = new THREE.Group();
        chipGroup.position.set(lx, T, lz);
        if (rotDeg) chipGroup.rotation.y = -(rotDeg * Math.PI) / 180;
        if (isDipMcu) {
          // DIP-28 through-hole IC package (Arduino Uno ATmega328P-PU, §38.2)
          const dipH = 3.2;
          const chip = new THREE.Mesh(
            new THREE.BoxGeometry(pw, dipH, pd),
            new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.48 })
          );
          chip.position.set(0, dipH / 2 + 0.4, 0);
          chipGroup.add(chip);
          // Pin-1 notch on left end
          const notch = new THREE.Mesh(
            new THREE.CylinderGeometry(1.1, 1.1, 0.3, 12),
            new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.6 })
          );
          notch.position.set(-pw / 2 + 0.6, dipH + 0.35, 0);
          chipGroup.add(notch);
          // Two rows of metallic DIP pins along the long sides
          const leadMat = new THREE.MeshStandardMaterial({ color: 0xcbd5e1, metalness: 0.78, roughness: 0.28 });
          const longIsX = pw >= pd;
          const span = longIsX ? pw : pd;
          const count = Math.max(4, Math.min(20, Math.round(span / 2.54)));
          const pinSpan = (count - 1) * 2.54;
          const legGeo = longIsX ? new THREE.BoxGeometry(0.6, 1.8, 0.85) : new THREE.BoxGeometry(0.85, 1.8, 0.6);
          for (let i = 0; i < count; i++) {
            const off = -pinSpan / 2 + i * 2.54;
            for (const sideSign of [-1, 1]) {
              const leg = new THREE.Mesh(legGeo, leadMat);
              if (longIsX) leg.position.set(off, 0.9, sideSign * (pd / 2 + 0.35));
              else leg.position.set(sideSign * (pw / 2 + 0.35), 0.9, off);
              chipGroup.add(leg);
            }
          }
          if (bp.label) {
            const tex = makeBoardLabelTexture(bp.label, "#0f172a", "#94a3b8");
            const lbl = new THREE.Mesh(
              new THREE.PlaneGeometry(pw * 0.85, pd * 0.56),
              new THREE.MeshBasicMaterial({ map: tex })
            );
            lbl.rotation.x = -Math.PI / 2;
            lbl.position.set(0, dipH + 0.46, 0);
            chipGroup.add(lbl);
          }
          targetGroup.add(chipGroup);
          bSolidMeshes.push(chip);
          this.boardSolidMeshes.push(chip);
        } else if (isQfnMcu) {
          // Phase M4 (§39.2): Low-profile square QFN package (RP2040 / RP2350), no protruding LQFP leads
          const qfnH = 0.95;
          const chip = new THREE.Mesh(
            new THREE.BoxGeometry(pw, qfnH, pd),
            new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.42 })
          );
          chip.position.set(0, qfnH / 2, 0);
          chipGroup.add(chip);
          // Subtle flush metallic perimeter pads under QFN edges
          const padMat = new THREE.MeshStandardMaterial({ color: 0xcbd5e1, metalness: 0.72, roughness: 0.3 });
          const padX = new THREE.Mesh(new THREE.BoxGeometry(pw + 0.24, 0.16, pd * 0.82), padMat);
          padX.position.set(0, 0.08, 0);
          const padZ = new THREE.Mesh(new THREE.BoxGeometry(pw * 0.82, 0.16, pd + 0.24), padMat);
          padZ.position.set(0, 0.08, 0);
          chipGroup.add(padX, padZ);
          // Pin-1 laser dot in corner
          const pin1 = new THREE.Mesh(
            new THREE.CylinderGeometry(0.32, 0.32, 0.08, 10),
            new THREE.MeshStandardMaterial({ color: 0x94a3b8, roughness: 0.5 })
          );
          pin1.position.set(-pw / 2 + 0.95, qfnH + 0.02, -pd / 2 + 0.95);
          chipGroup.add(pin1);
          if (bp.label) {
            const tex = makeBoardLabelTexture(bp.label, "#0f172a", "#cbd5e1");
            const lbl = new THREE.Mesh(
              new THREE.PlaneGeometry(pw * 0.86, pd * 0.44),
              new THREE.MeshBasicMaterial({ map: tex })
            );
            lbl.rotation.x = -Math.PI / 2;
            lbl.position.set(0, qfnH + 0.06, 0);
            chipGroup.add(lbl);
          }
          targetGroup.add(chipGroup);
          bSolidMeshes.push(chip);
          this.boardSolidMeshes.push(chip);
        } else if (isRfModule) {
          // ESP32 WROOM / MINI RF module: dark PCB carrier + silver metallic RF shield can + PCB antenna at top (-Z)
          const carrier = new THREE.Mesh(
            new THREE.BoxGeometry(pw, 0.9, pd),
            new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.55 })
          );
          carrier.position.set(0, 0.45, 0);
          const shieldD = pd * 0.7;
          const shieldW = pw * 0.92;
          const shieldZ = (pd - shieldD) / 2 - 0.5;
          const shield = new THREE.Mesh(
            new THREE.BoxGeometry(shieldW, 2.2, shieldD),
            new THREE.MeshStandardMaterial({ color: 0xcbd5e1, metalness: 0.78, roughness: 0.28 })
          );
          shield.position.set(0, 1.9, shieldZ);
          // Gold meander PCB antenna strip on top (-Z) edge
          const antZ = -(pd / 2 - (pd - shieldD) * 0.48);
          const ant = new THREE.Mesh(
            new THREE.BoxGeometry(pw * 0.78, 0.14, Math.max(1.2, (pd - shieldD) * 0.5)),
            new THREE.MeshStandardMaterial({ color: 0xd97706, metalness: 0.7, roughness: 0.35 })
          );
          ant.position.set(0, 0.96, antZ);
          chipGroup.add(carrier, shield, ant);
          if (bp.label) {
            const tex = makeBoardLabelTexture(bp.label, "#cbd5e1", "#0f172a");
            const lbl = new THREE.Mesh(
              new THREE.PlaneGeometry(shieldW * 0.9, shieldD * 0.44),
              new THREE.MeshBasicMaterial({ map: tex })
            );
            lbl.rotation.x = -Math.PI / 2;
            lbl.position.set(0, 3.04, shieldZ);
            chipGroup.add(lbl);
          }
          targetGroup.add(chipGroup);
          bSolidMeshes.push(carrier, shield);
          this.boardSolidMeshes.push(carrier, shield);
        } else {
          const chip = new THREE.Mesh(
            new THREE.BoxGeometry(pw, 2.4, pd),
            new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.45 })
          );
          chip.position.set(0, 1.2, 0);
          chipGroup.add(chip);
          if (isMcuPart) {
            const leadMat = new THREE.MeshStandardMaterial({ color: 0xcbd5e1, metalness: 0.75, roughness: 0.3 });
            const leadH = 0.55;
            const leadW = 0.9;
            const topLead = new THREE.Mesh(new THREE.BoxGeometry(pw * 0.86, leadH, leadW), leadMat);
            topLead.position.set(0, leadH / 2, -(pd / 2 + leadW / 2 - 0.1));
            const botLead = topLead.clone();
            botLead.position.z = pd / 2 + leadW / 2 - 0.1;
            const leftLead = new THREE.Mesh(new THREE.BoxGeometry(leadW, leadH, pd * 0.86), leadMat);
            leftLead.position.set(-(pw / 2 + leadW / 2 - 0.1), leadH / 2, 0);
            const rightLead = leftLead.clone();
            rightLead.position.x = pw / 2 + leadW / 2 - 0.1;
            chipGroup.add(topLead, botLead, leftLead, rightLead);
          }
          if (bp.label) {
            const tex = makeBoardLabelTexture(bp.label, "#0f172a", "#94a3b8");
            const lbl = new THREE.Mesh(new THREE.PlaneGeometry(pw * 0.9, pd * 0.42), new THREE.MeshBasicMaterial({ map: tex }));
            lbl.rotation.x = -Math.PI / 2;
            lbl.position.set(0, 2.46, 0);
            chipGroup.add(lbl);
          }
          targetGroup.add(chipGroup);
          bSolidMeshes.push(chip);
          this.boardSolidMeshes.push(chip);
        }
      }
    }

    return {
      nodeId,
      name: nodeName || nodeId,
      group: targetGroup,
      profile,
      labelSprite,
      pinEntries: bPinEntries,
      pinByKey: bPinByKey,
      pinListByName: bPinListByName,
      onboardParts: bOnboardParts,
      solidMeshes: bSolidMeshes,
      bodyHitMeshes: bBodyHitMeshes,
      partHitMeshes: bPartHitMeshes,
    };
  }

  _rebuildInstances(profile) {
    // Remove previously mounted instance roots from mount nodes before clearing
    for (const prev of this.instanceNodes.values()) {
      if (prev?.root?.parent) prev.root.parent.remove(prev.root);
    }
    this._clearGroup(this.partsGroup);
    this.instanceNodes.clear();
    this.hornMarkers = [];
    this.pinHitMeshes = this.boardPinEntries.map((e) => e.hitMesh);
    this.subInteractHitMeshes = [];
    this.bodyHitMeshes = [];
    const hornRingGeo = new THREE.TorusGeometry(3.8, 0.65, 8, 20);

    const canvases = {
      oled: document.getElementById("oled-canvas"),
      lcd: document.getElementById("lcd-canvas"),
    };

    const issuesBySlot = new Map();
    for (const iss of this.store.issues || []) {
      if (iss?.slot) {
        if (!issuesBySlot.has(iss.slot)) issuesBySlot.set(iss.slot, []);
        issuesBySlot.get(iss.slot).push(iss);
      }
    }

    const pinSphereGeo = new THREE.SphereGeometry(0.85, 10, 10);
    const pinHitGeo = new THREE.SphereGeometry(1.15, 10, 10);
    const invisibleHitMat = new THREE.MeshBasicMaterial({ visible: false });

    const engine = typeof this.getEngine === "function" ? this.getEngine() : "native";
    const unsupportedSet = new Set(
      (this.store.getUnsupportedInstances?.(engine, profile) || []).map((x) => x.inst.id)
    );
    this._unsupportedInstIds = unsupportedSet;

    for (const inst of this.store.scene.instances || []) {
      const partDef = this.store.getPartDef(inst.type) || {
        type: inst.type,
        name: inst.name || inst.type,
        pins: [],
        props: [],
      };
      const isUnsupported = unsupportedSet.has(inst.id);
      const instForBuild =
        inst.type === "ds18b20"
          ? {
              ...inst,
              _sensors: Math.max(1, Math.min(4, Math.round(Number(this.store.getInstancePropValue(inst, "sensors")) || 1))),
              _unsupported: isUnsupported,
            }
          : inst.type === "ws2812"
          ? {
              ...inst,
              _count: Math.max(1, Math.min(64, Math.round(Number(this.store.getInstancePropValue(inst, "count")) || 8))),
              _unsupported: isUnsupported,
            }
          : inst.type === "max7219"
          ? {
              ...inst,
              _count: Math.max(1, Math.min(4, Math.round(Number(this.store.getInstancePropValue(inst, "count")) || 1))),
              _unsupported: isUnsupported,
            }
          : inst;
      const procBuilt = buildPart3D(partDef, instForBuild, canvases);
      let built = procBuilt;
      const cachedGlb = modelManager.getCached(inst.type);
      if (cachedGlb?.status === "ok" && cachedGlb.templateScene) {
        built = buildPart3DFromGlb(cachedGlb, partDef, procBuilt);
      } else if (!cachedGlb) {
        built.source = "procedural";
        modelManager.ensureModel(inst.type, procBuilt.size, { allowKinds: ["part"] });
      } else {
        built.source = "procedural";
      }

      const root = new THREE.Group();
      const [wx, wy, wz] = sceneToWorld(inst.pos);
      root.position.set(wx, wy, wz);
      root.rotation.y = rotDegToY(inst.rot || 0);
      this.partsGroup.add(root);
      root.add(built.group);

      // Phase F4 (§19.5): Restore servo horn angle & add glowing horn attachment target ring
      if (inst.type === "servo" && built.hornMountNode) {
        let hSt = this.hornStates.get(inst.id);
        if (!hSt) {
          hSt = { currentDeg: 90, targetDeg: 90, animStartDeg: 90, animStartTime: 0, animDurationMs: 0 };
          this.hornStates.set(inst.id, hSt);
        }
        built.setHornDeg?.(hSt.currentDeg);

        const hRingMat = new THREE.MeshStandardMaterial({
          color: 0xf97316,
          emissive: 0xf97316,
          emissiveIntensity: 1.0,
          roughness: 0.3,
        });
        const hRingMesh = new THREE.Mesh(hornRingGeo, hRingMat);
        hRingMesh.rotation.x = Math.PI / 2;
        hRingMesh.position.set(0, 0.5, 0);
        hRingMesh.visible = this.showMounts;
        built.hornMountNode.add(hRingMesh);

        const hSprite = makeMountSprite("horn");
        hSprite.position.set(0, 8, 0);
        hSprite.visible = this.showMounts;
        built.hornMountNode.add(hSprite);

        this.hornMarkers.push({
          instId: inst.id,
          hornNode: built.hornMountNode,
          ringMesh: hRingMesh,
          ringMat: hRingMat,
          sprite: hSprite,
        });
      }

      // Selection / draft / error footprint outline on table
      const [sw, sh, sd] = built.size;
      const isSelected = this.store.selectedInstanceId === inst.id;
      const isDraft = inst.slot === null || inst.slot === undefined;
      const hasErr = inst.slot && (issuesBySlot.get(inst.slot) || []).some((i) => i.level === "error");

      const ringColor = hasErr ? 0xef4444 : isSelected ? 0x38bdf8 : isDraft ? 0xf59e0b : 0x334155;
      const ringGeo = new THREE.EdgesGeometry(new THREE.BoxGeometry(sw + 3, 0.6, sd + 3));
      const selectRing = new THREE.LineSegments(
        ringGeo,
        new THREE.LineBasicMaterial({ color: ringColor })
      );
      selectRing.position.y = 0.35;
      selectRing.visible = isSelected || isDraft || hasErr;
      root.add(selectRing);

      // Invisible body hitbox for selecting & dragging
      const bodyHitMesh = new THREE.Mesh(
        new THREE.BoxGeometry(sw + 1, Math.max(sh, 6), sd + 1),
        invisibleHitMat
      );
      bodyHitMesh.position.set(0, Math.max(sh, 6) / 2, 0);
      bodyHitMesh.userData = { hitKind: "instBody", instId: inst.id, partDef };
      root.add(bodyHitMesh);
      this.bodyHitMeshes.push(bodyHitMesh);

      // Pin terminals (both signal, power, probe & expander ext_pin)
      const pinMeshes = new Map();
      const usedExtEndpoints = new Set();
      if (partDef.ext_prefix) {
        const isMulti = Boolean(this.store.isMultiMode?.());
        const instNid = isMulti ? inst.node || this.store.getFirstNodeId?.() : "main";
        const ns = isMulti ? this.store.getNodeState?.(instNid) : null;
        const conns = ns ? ns.connections || [] : this.store.connections || [];
        for (const c of conns) {
          if (c?.pin && String(c.pin).includes(":")) usedExtEndpoints.add(String(c.pin).toUpperCase());
        }
      }
      for (const pinDef of partDef.pins || []) {
        const anchor = built.anchors[pinDef.role];
        if (!anchor) continue;
        const isBusPin = Boolean(this.store.isExternalBusPin?.(pinDef));
        const isProbePin = Boolean(this.store.isProbePin?.(pinDef) || pinDef.probe);
        const isExtPin = Boolean(this.store.isExtPin?.(pinDef) || pinDef.ext_pin);
        const extEndpoint = isExtPin ? this.store.getExtPinEndpoint?.(inst, pinDef) || "" : "";
        const busPinName = isBusPin ? String(pinDef.bus_pin || pinDef.label || pinDef.role || "").toUpperCase() : "";
        const pinIssues = inst.slot
          ? (issuesBySlot.get(inst.slot) || []).filter((i) => i.role === pinDef.role)
          : [];
        const pinHasErr = pinIssues.some((i) => i.level === "error");
        const isWired = isProbePin
          ? false
          : isExtPin
          ? Boolean(extEndpoint && usedExtEndpoints.has(extEndpoint.toUpperCase()))
          : isBusPin
          ? Boolean(
              inst.slot &&
                (this.store.links?.() || []).some(
                  (l) =>
                    (l.a?.part === inst.slot && l.a?.node === (inst.node || this.store.getFirstNodeId()) && String(l.a?.pin || "").toUpperCase() === busPinName) ||
                    (l.b?.part === inst.slot && l.b?.node === (inst.node || this.store.getFirstNodeId()) && String(l.b?.pin || "").toUpperCase() === busPinName)
                )
            )
          : pinDef.power
          ? (this.store.scene.wires || []).some((w) => w.inst === inst.id && w.role === pinDef.role && w.to)
          : Boolean(this.store.getInstancePinValue(inst, pinDef.role));

        const baseHex = pinHasErr
          ? 0xef4444
          : isProbePin
          ? 0x06b6d4
          : isExtPin
          ? isWired
            ? 0x22c55e
            : 0x38bdf8
          : isBusPin
          ? busPinName === "CANH"
            ? 0xeab308
            : 0x22c55e
          : pinDef.power
          ? 0xf97316
          : isWired
          ? 0x34d399
          : 0xfacc15;
        const pMat = new THREE.MeshStandardMaterial({
          color: baseHex,
          emissive: pinHasErr ? 0xef4444 : 0x000000,
          emissiveIntensity: pinHasErr ? 0.6 : 0,
          roughness: 0.3,
          metalness: 0.4,
        });
        const pMesh = new THREE.Mesh(pinSphereGeo, pMat);
        pMesh.position.set(anchor[0], anchor[1], anchor[2]);
        root.add(pMesh);

        const pHit = new THREE.Mesh(pinHitGeo, invisibleHitMat);
        pHit.position.set(anchor[0], anchor[1], anchor[2]);
        pHit.userData = { hitKind: "instPin", instId: inst.id, role: pinDef.role, pinDef, partDef, isBusPin, isProbePin, isExtPin, extEndpoint, busPinName };
        root.add(pHit);
        this.pinHitMeshes.push(pHit);

        pinMeshes.set(pinDef.role, { mesh: pMesh, hitMesh: pHit, mat: pMat, baseHex, isBusPin, isProbePin, isExtPin, extEndpoint, busPinName });
      }

      this.instanceNodes.set(inst.id, {
        inst,
        partDef,
        built,
        root,
        bodyHitMesh,
        pinMeshes,
        selectRing,
      });

      // Phase F6 (§21.6) & Phase P1 (§31.7): register interactive sub-meshes (encoder knob, keypad keys, joystick stick, limit lever, sensors)
      if (Array.isArray(built.interactiveMeshes)) {
        for (const item of built.interactiveMeshes) {
          if (!item?.mesh) continue;
          item.mesh.userData = {
            hitKind: "instSubInteract",
            subKind: item.subKind,
            partName: item.partName || null,
            instId: inst.id,
            key: item.key || null,
          };
          this.subInteractHitMeshes.push(item.mesh);
        }
      }
    }
  }

  _getPinWorldPos(instId, role) {
    const node = this.instanceNodes.get(instId);
    const p = node?.pinMeshes.get(role);
    if (!p) return null;
    const v = new THREE.Vector3();
    p.hitMesh.getWorldPosition(v);
    return v;
  }

  _resolveUart0Alias(pinName, profile, toGpioOnly = false) {
    const up = String(pinName || "").trim().toUpperCase();
    if (!up) return "";
    const uart0 = profile?.uarts && !Array.isArray(profile.uarts) ? profile.uarts.UART0 : null;
    const txPin = Array.isArray(uart0?.tx)
      ? String(uart0.tx[0] || "").trim().toUpperCase()
      : typeof uart0?.tx === "string"
      ? uart0.tx.trim().toUpperCase()
      : "";
    const rxPin = Array.isArray(uart0?.rx)
      ? String(uart0.rx[0] || "").trim().toUpperCase()
      : typeof uart0?.rx === "string"
      ? uart0.rx.trim().toUpperCase()
      : "";
    const effTx = txPin || (profile?.family === "esp32" ? "GPIO1" : "");
    const effRx = rxPin || (profile?.family === "esp32" ? "GPIO3" : "");
    if (up === "TX0") return effTx || (toGpioOnly ? up : "");
    if (up === "RX0") return effRx || (toGpioOnly ? up : "");
    if (toGpioOnly) return up;
    if (effTx && up === effTx) return "TX0";
    if (effRx && up === effRx) return "RX0";
    return "";
  }

  _getBoardPinWorldPos(pinName, nearVec = null, index = null, nodeId = null) {
    // Phase P2c (§34.7): Resolve expander endpoints (MCP0:GPB0, PCA0:0) directly to expander module 3D pin
    const expMatch = this.store?.findExpanderForExtPin?.(pinName, nodeId);
    if (expMatch) {
      return this._getPinWorldPos(expMatch.inst.id, expMatch.role);
    }
    const bNode = nodeId ? this.boardNodes.get(nodeId) : null;
    const map = bNode ? bNode.pinListByName : this.boardPinListByName;
    const prof = bNode?.profile || (nodeId ? this.store?.getNodeProfile?.(nodeId) : this.store?.profile) || null;
    let list = map.get(pinName);
    if ((!list || list.length === 0) && pinName) {
      const alt = this._resolveUart0Alias(pinName, prof, false);
      if (alt) list = map.get(alt);
    }
    if ((!list || list.length === 0) && pinName && prof?.power_rails && typeof prof.power_rails === "object") {
      const targetRail = String(pinName).toUpperCase();
      const matched = [];
      for (const [physPin, mappedRail] of Object.entries(prof.power_rails)) {
        if (String(mappedRail || "").toUpperCase() === targetRail) {
          const entries = map.get(physPin);
          if (entries && entries.length > 0) matched.push(...entries);
        }
      }
      if (matched.length > 0) list = matched;
    }
    if (!list || list.length === 0) return null;
    let chosen = list[0];
    if (index !== null && index !== undefined && list[index]) {
      chosen = list[index];
    } else if (nearVec && list.length > 1) {
      let bestDist = Infinity;
      const tmp = new THREE.Vector3();
      for (const entry of list) {
        entry.hitMesh.getWorldPosition(tmp);
        const d = tmp.distanceToSquared(nearVec);
        if (d < bestDist) {
          bestDist = d;
          chosen = entry;
        }
      }
    }
    const out = new THREE.Vector3();
    chosen.hitMesh.getWorldPosition(out);
    return out;
  }

  _rebuildWires() {
    this._clearGroup(this.wiresGroup);
    this.wireNodes.clear();
    this.linkNodes.clear();
    this.wireHitMeshes = [];

    this.scene.updateMatrixWorld(true);

    const styleMap = new Map();
    const powerWires = [];
    for (const w of this.store.scene.wires || []) {
      if (!w?.inst || !w?.role) continue;
      if (w.to) powerWires.push(w);
      else styleMap.set(`${w.inst}:${w.role}`, w);
    }

    const issuesBySlot = new Map();
    for (const iss of this.store.issues || []) {
      if (iss?.slot) {
        if (!issuesBySlot.has(iss.slot)) issuesBySlot.set(iss.slot, []);
        issuesBySlot.get(iss.slot).push(iss);
      }
    }

    const hitMat = new THREE.MeshBasicMaterial({ visible: false });
    let wireIdx = 0;

    const addCurveWire = (instId, role, p0, p1, colorHex, { isPower = false, hasErr = false } = {}) => {
      if (!p0 || !p1) return;
      const key = `${instId}:${role}`;
      const isSelected =
        this.selectedWire && this.selectedWire.instId === instId && this.selectedWire.role === role;
      const archH = Math.max(p0.y, p1.y) + 18 + (wireIdx % 6) * 3.2;
      const spread = ((wireIdx % 5) - 2) * 3.0;
      wireIdx += 1;

      const dx = p1.x - p0.x;
      const dz = p1.z - p0.z;
      const len = Math.hypot(dx, dz) || 1;
      const nx = -dz / len;
      const nz = dx / len;

      const mid = new THREE.Vector3((p0.x + p1.x) / 2 + nx * spread, archH, (p0.z + p1.z) / 2 + nz * spread);
      const lift0 = new THREE.Vector3(p0.x, p0.y + 10, p0.z);
      const lift1 = new THREE.Vector3(p1.x, p1.y + 10, p1.z);
      const curve = new THREE.CatmullRomCurve3([p0, lift0, mid, lift1, p1]);

      const radius = isSelected ? 1.05 : isPower ? 0.58 : 0.72;
      const tubeGeo = new THREE.TubeGeometry(curve, 18, radius, 6, false);
      const mat = new THREE.MeshLambertMaterial({
        color: new THREE.Color(hasErr ? "#ef4444" : isSelected ? "#38bdf8" : colorHex),
        emissive: new THREE.Color(isSelected ? "#38bdf8" : hasErr ? "#ef4444" : "#000000"),
        emissiveIntensity: isSelected ? 0.75 : hasErr ? 0.45 : 0,
        transparent: isPower,
        opacity: isPower ? 0.8 : 1.0,
      });
      const mesh = new THREE.Mesh(tubeGeo, mat);
      this.wiresGroup.add(mesh);

      const hitGeo = new THREE.TubeGeometry(curve, 16, 1.25, 6, false);
      const hitMesh = new THREE.Mesh(hitGeo, hitMat);
      hitMesh.userData = { hitKind: "wire", instId, role, isPower };
      this.wiresGroup.add(hitMesh);
      this.wireHitMeshes.push(hitMesh);

      this.wireNodes.set(key, { instId, role, isPower, mesh, hitMesh, curve, baseColor: colorHex, hasErr });
    };

    // Signal wires across ALL nodes (Phase G1: per-node connections & board pins!)
    const isMulti = Boolean(this.store.isMultiMode?.());
    const nodeList = isMulti ? this.store.nodes() : [{ id: "main" }];
    for (const nd of nodeList) {
      const nid = nd.id;
      const ns = isMulti ? this.store.getNodeState(nid) : null;
      const conns = ns ? ns.connections || [] : this.store.connections || [];
      const nodeIssuesBySlot = new Map();
      for (const iss of (ns ? ns.issues : this.store.issues) || []) {
        if (iss?.slot) {
          if (!nodeIssuesBySlot.has(iss.slot)) nodeIssuesBySlot.set(iss.slot, []);
          nodeIssuesBySlot.get(iss.slot).push(iss);
        }
      }
      const bNode = this.boardNodes.get(nid);
      const bCenter = new THREE.Vector3();
      if (bNode?.group) bNode.group.getWorldPosition(bCenter);

      for (const conn of conns) {
        const inst = this.store.getInstanceBySlot(conn.slot, nid);
        if (!inst) continue;
        const p0 = this._getPinWorldPos(inst.id, conn.role);
        const p1 = this._getBoardPinWorldPos(conn.pin, p0, null, nid);
        const key = `${inst.id}:${conn.role}`;
        const style = styleMap.get(key);
        const hasErr =
          !p1 ||
          (nodeIssuesBySlot.get(conn.slot) || []).some(
            (i) => i.level === "error" && (!i.role || i.role === conn.role)
          );
        const color = style?.color || hashColor(`${nid}:${conn.slot}:${conn.role}`);
        if (p0 && p1) {
          addCurveWire(inst.id, conn.role, p0, p1, color, { isPower: false, hasErr });
        } else if (p0 && !p1 && (ns?.profile || this.store?.profile)) {
          const dir = new THREE.Vector3(bCenter.x - p0.x, 0, bCenter.z - p0.z);
          if (dir.lengthSq() < 1) dir.set(1, 0, 0);
          dir.normalize().multiplyScalar(16);
          const stubEnd = new THREE.Vector3(p0.x + dir.x, Math.max(4, p0.y + 4), p0.z + dir.z);
          addCurveWire(inst.id, conn.role, p0, stubEnd, "#ef4444", { isPower: false, hasErr: true });
        }
      }
    }

    // Draft signal wires (partially wired instances with slot: null)
    const firstNid = this.store.getFirstNodeId?.() || "main";
    for (const inst of this.store.scene.instances || []) {
      if (inst.slot !== null || !inst.draft) continue;
      const nid = inst.node || firstNid;
      for (const [role, pinName] of Object.entries(inst.draft)) {
        if (!pinName) continue;
        const p0 = this._getPinWorldPos(inst.id, role);
        const p1 = this._getBoardPinWorldPos(pinName, p0, null, nid);
        const style = styleMap.get(`${inst.id}:${role}`);
        addCurveWire(inst.id, role, p0, p1, style?.color || "#fbbf24", { isPower: false });
      }
    }

    // Decorative power wires (to: "3V3" | "5V" | "GND")
    for (const pw of powerWires) {
      const inst = this.store.getInstance(pw.inst);
      const nid = inst?.node || firstNid;
      const p0 = this._getPinWorldPos(pw.inst, pw.role);
      const p1 = this._getBoardPinWorldPos(pw.to, p0, null, nid);
      addCurveWire(pw.inst, pw.role, p0, p1, pw.color || POWER_RAIL_COLORS[pw.to] || "#94a3b8", {
        isPower: true,
      });
    }

    // Phase G2 (§24.5): Inter-board cables from system.json -> links & scene.json -> links
    const boardLinks = this.store.links ? this.store.links() : [];
    const POWER_PIN_NAMES = new Set(["3V3", "5V", "VIN"]);
    const makeLinkBadgeSprite = (text, bgHex) => {
      const c = document.createElement("canvas");
      c.width = 256;
      c.height = 48;
      const ctx = c.getContext("2d");
      ctx.clearRect(0, 0, c.width, c.height);
      ctx.fillStyle = bgHex;
      ctx.strokeStyle = "#ffffff";
      ctx.lineWidth = 3;
      const r = 10;
      ctx.beginPath();
      ctx.moveTo(r + 4, 4);
      ctx.lineTo(c.width - r - 4, 4);
      ctx.quadraticCurveTo(c.width - 4, 4, c.width - 4, r + 4);
      ctx.lineTo(c.width - 4, c.height - r - 4);
      ctx.quadraticCurveTo(c.width - 4, c.height - 4, c.width - r - 4, c.height - 4);
      ctx.lineTo(r + 4, c.height - 4);
      ctx.quadraticCurveTo(4, c.height - 4, 4, c.height - r - 4);
      ctx.lineTo(4, r + 4);
      ctx.quadraticCurveTo(4, 4, r + 4, 4);
      ctx.closePath();
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = "#ffffff";
      ctx.font = "bold 22px system-ui, -apple-system, sans-serif";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(String(text || "").slice(0, 22), c.width / 2, c.height / 2 + 1);
      const tex = new THREE.CanvasTexture(c);
      tex.needsUpdate = true;
      const sMat = new THREE.SpriteMaterial({ map: tex, transparent: true, depthTest: false });
      const sp = new THREE.Sprite(sMat);
      sp.scale.set(34, 6.4, 1);
      sp.renderOrder = 25;
      return sp;
    };

    const getBestBoardPinPair = (nodeA, pinA, nodeB, pinB) => {
      const bA = this.boardNodes.get(nodeA);
      const bB = this.boardNodes.get(nodeB);
      const listA = bA?.pinListByName?.get(pinA) || [];
      const listB = bB?.pinListByName?.get(pinB) || [];
      if (listA.length === 0 || listB.length === 0) {
        const p0 = this._getBoardPinWorldPos(pinA, null, null, nodeA);
        const p1 = this._getBoardPinWorldPos(pinB, p0, null, nodeB);
        return [p0, p1];
      }
      let bestA = null;
      let bestB = null;
      let bestD2 = Infinity;
      const va = new THREE.Vector3();
      const vb = new THREE.Vector3();
      for (const ea of listA) {
        ea.hitMesh.getWorldPosition(va);
        for (const eb of listB) {
          eb.hitMesh.getWorldPosition(vb);
          const d2 = va.distanceToSquared(vb);
          if (d2 < bestD2) {
            bestD2 = d2;
            bestA = va.clone();
            bestB = vb.clone();
          }
        }
      }
      return [bestA, bestB];
    };

    const getLinkEndpointWorldPos = (end, nearVec = null) => {
      if (!end || !end.node || !end.pin) return null;
      if (end.part) {
        const firstNid = this.store.getFirstNodeId?.() || "main";
        let targetNode = null;
        for (const node of this.instanceNodes.values()) {
          const inst = node.inst;
          const iNid = this.store.isMultiMode?.() ? inst.node || firstNid : "main";
          if (inst.slot === end.part && iNid === end.node) {
            targetNode = node;
            break;
          }
        }
        if (!targetNode) return null;
        const pinKey = String(end.pin).toLowerCase();
        const pObj = targetNode.pinMeshes.get(end.pin) || targetNode.pinMeshes.get(pinKey);
        if (!pObj) return null;
        const v = new THREE.Vector3();
        pObj.hitMesh.getWorldPosition(v);
        return v;
      }
      return this._getBoardPinWorldPos(end.pin, nearVec, null, end.node);
    };

    const getBestLinkPair = (endA, endB) => {
      if (!endA?.part && !endB?.part) {
        return getBestBoardPinPair(endA.node, endA.pin, endB.node, endB.pin);
      }
      const pa = getLinkEndpointWorldPos(endA, null);
      const pb = getLinkEndpointWorldPos(endB, pa);
      if (pa && !pb) return [pa, null];
      if (!pa && pb) return [getLinkEndpointWorldPos(endA, pb), pb];
      return [pa, pb];
    };

    const WARN_LINK_STATES = new Set([
      "baud_mismatch",
      "bitrate_mismatch",
      "nack",
      "timeout",
      "no_ack",
      "incomplete",
      "no_gnd",
    ]);

    let linkIdx = 0;
    for (const lk of boardLinks) {
      if (!lk || !lk.a?.node || !lk.a?.pin || !lk.b?.node || !lk.b?.pin) continue;
      const [p0, p1] = getBestLinkPair(lk.a, lk.b);
      if (!p0 || !p1) continue;

      const isSelected = this.store.selectedLinkId === lk.id;
      const liveState = lk.status?.state || null;
      const hasErr = Boolean((lk.errors && lk.errors.length > 0) || liveState === "conflict");
      const hasWarn = !hasErr && Boolean(WARN_LINK_STATES.has(liveState) || lk.warning);

      const upA = String(lk.a.pin).toUpperCase();
      const upB = String(lk.b.pin).toUpperCase();
      const isCan = Boolean(lk.kind === "can" || lk.a?.part || lk.b?.part);
      const isGnd = !isCan && (lk.kind === "gnd" || (upA === "GND" && upB === "GND"));
      const isPower = !isCan && (lk.kind === "power" || (!isGnd && (POWER_PIN_NAMES.has(upA) || POWER_PIN_NAMES.has(upB))));
      const isCanH = isCan && upA === "CANH" && upB === "CANH";
      const isCanL = isCan && upA === "CANL" && upB === "CANL";
      const baseColor = isGnd
        ? "#1e293b"
        : isPower
        ? "#dc2626"
        : isCanH
        ? lk.color || "#eab308"
        : isCanL
        ? lk.color || "#22c55e"
        : lk.color || hashColor(`link:${lk.id}`);

      const archH = Math.max(p0.y, p1.y) + 26 + (linkIdx % 5) * 4.5;
      const spread = ((linkIdx % 5) - 2) * 5.0;
      linkIdx += 1;

      const lift0 = new THREE.Vector3(p0.x, p0.y + 13, p0.z);
      const lift1 = new THREE.Vector3(p1.x, p1.y + 13, p1.z);

      const activeVia =
        this.dragState?.kind === "linkVia" && this.dragState.linkId === lk.id && Array.isArray(this.dragState.curVia)
          ? this.dragState.curVia
          : Array.isArray(lk.via) && lk.via.length > 0
          ? lk.via
          : null;

      let ctrlPts;
      if (activeVia && activeVia.length > 0) {
        const viaPts = activeVia.map((pt) => {
          const wv = sceneToWorld([Number(pt[0]) || 0, Number(pt[1]) || 0]);
          return new THREE.Vector3(wv[0], archH, wv[2]);
        });
        ctrlPts = [p0, lift0, ...viaPts, lift1, p1];
      } else {
        const dx = p1.x - p0.x;
        const dz = p1.z - p0.z;
        const len = Math.hypot(dx, dz) || 1;
        const nx = -dz / len;
        const nz = dx / len;
        const mid = new THREE.Vector3((p0.x + p1.x) / 2 + nx * spread, archH, (p0.z + p1.z) / 2 + nz * spread);
        ctrlPts = [p0, lift0, mid, lift1, p1];
      }

      const curve = new THREE.CatmullRomCurve3(ctrlPts);
      const radius = isSelected ? 1.45 : 1.15;
      const tubeGeo = new THREE.TubeGeometry(curve, 24, radius, 8, false);
      const drawColor = hasErr ? "#ef4444" : hasWarn ? "#f59e0b" : isSelected ? "#38bdf8" : baseColor;
      const mat = new THREE.MeshLambertMaterial({
        color: new THREE.Color(drawColor),
        emissive: new THREE.Color(isSelected ? "#38bdf8" : hasErr ? "#ef4444" : hasWarn ? "#f59e0b" : isGnd ? "#334155" : "#000000"),
        emissiveIntensity: isSelected ? 0.8 : hasErr ? 0.65 : hasWarn ? 0.45 : isGnd ? 0.18 : 0.08,
      });
      const mesh = new THREE.Mesh(tubeGeo, mat);
      this.wiresGroup.add(mesh);

      const hitGeo = new THREE.TubeGeometry(curve, 20, 2.0, 6, false);
      const hitMesh = new THREE.Mesh(hitGeo, hitMat);
      hitMesh.userData = { hitKind: "boardLink", linkId: lk.id };
      this.wiresGroup.add(hitMesh);
      this.wireHitMeshes.push(hitMesh);

      // Draggable via handle(s) when selected
      if (isSelected) {
        const handlePts = activeVia && activeVia.length > 0
          ? activeVia.map((pt, idx) => {
              const wv = sceneToWorld([Number(pt[0]) || 0, Number(pt[1]) || 0]);
              return { pos: new THREE.Vector3(wv[0], archH, wv[2]), viaIdx: idx };
            })
          : [{ pos: curve.getPoint(0.5), viaIdx: 0 }];
        const hGeo = new THREE.SphereGeometry(2.4, 12, 10);
        const hMat = new THREE.MeshStandardMaterial({
          color: 0x38bdf8,
          emissive: 0x0284c7,
          emissiveIntensity: 0.7,
        });
        for (const hp of handlePts) {
          const hm = new THREE.Mesh(hGeo, hMat);
          hm.position.copy(hp.pos);
          hm.userData = { hitKind: "linkVia", linkId: lk.id, viaIdx: hp.viaIdx };
          this.wiresGroup.add(hm);
          this.wireHitMeshes.unshift(hm);
        }
      }

      // Error / Warning floating pill directly on the cable (§24.5, §25.5)
      let badgeText = null;
      let badgeBg = "#dc2626";
      if (hasErr) {
        badgeText = liveState === "conflict" ? "✕ Xung đột bus" : "✕ Lỗi nối dây";
        badgeBg = "#dc2626";
      } else if (liveState === "bitrate_mismatch") {
        badgeText = "⚠ Lệch bitrate";
        badgeBg = "#d97706";
      } else if (liveState === "baud_mismatch") {
        badgeText = "⚠ Lệch baud";
        badgeBg = "#d97706";
      } else if (liveState === "nack") {
        badgeText = "⚠ NACK";
        badgeBg = "#d97706";
      } else if (liveState === "timeout") {
        badgeText = "⚠ Timeout";
        badgeBg = "#d97706";
      } else if (liveState === "no_ack") {
        badgeText = "⚠ Thiếu ACK";
        badgeBg = "#d97706";
      } else if (liveState === "incomplete") {
        badgeText = "⚠ Thiếu dây bus";
        badgeBg = "#d97706";
      } else if (liveState === "no_gnd") {
        badgeText = "⚠ Thiếu GND";
        badgeBg = "#d97706";
      } else if (lk.warning) {
        badgeText = /canl/i.test(lk.warning)
          ? "⚠ Thiếu CANL"
          : /canh/i.test(lk.warning)
          ? "⚠ Thiếu CANH"
          : "⚠ Thiếu GND";
        badgeBg = "#d97706";
      }
      if (badgeText) {
        const midPt = curve.getPoint(0.5);
        const sp = makeLinkBadgeSprite(badgeText, badgeBg);
        sp.position.set(midPt.x, midPt.y + 6.5, midPt.z);
        this.wiresGroup.add(sp);
      }

      this.linkNodes.set(lk.id, { linkId: lk.id, mesh, hitMesh, curve, baseColor, hasErr, hasWarn, archH });
    }
  }

  /**
   * Phase F7 (§22.4): Highlight all unwired signal pins of `instId` and matching valid board pins.
   */
  highlightInstanceWiring(instId) {
    const inst = instId ? this.store?.getInstance(instId) : null;
    if (!inst) {
      this._wiringGuideInstId = null;
      this._updatePinHighlights();
      return;
    }
    this.cancelWiring();
    this._wiringGuideInstId = inst.id;
    this._updatePinHighlights();
    this.showToast(`Chế độ nối dây cho ${inst.name}: click một chân đang sáng rồi click chân board hợp lệ.`, "info");
  }

  /**
   * Phase F7 (§22.4): External drag-and-drop preview ghost from Left Component Palette onto 3D stage.
   */
  beginExternalDrag(dragSpec) {
    this.endExternalDrag(false);
    if (!this.scene || this.mode !== "3d") return;
    const sz = Array.isArray(dragSpec?.size) && dragSpec.size.length >= 3 ? dragSpec.size : [40, 12, 30];
    const geo = new THREE.BoxGeometry(Math.max(8, sz[0]), Math.max(3, sz[1]), Math.max(8, sz[2]));
    const mat = new THREE.MeshBasicMaterial({
      color: 0x38bdf8,
      transparent: true,
      opacity: 0.42,
      depthWrite: false,
    });
    const mesh = new THREE.Mesh(geo, mat);
    mesh.visible = false;
    this.scene.add(mesh);
    this._extDrag = {
      spec: dragSpec,
      mesh,
      size: sz,
      inside: false,
      pos: [0, 0],
      surface: null,
      mount: null,
      horn: null,
    };
    this._updateMountMarkerVisibility();
    this.requestRender();
  }

  updateExternalDrag(clientX, clientY) {
    if (!this._extDrag || !this.canvas || this.mode !== "3d") return { inside: false };
    const rect = this.canvas.getBoundingClientRect();
    const inside =
      rect.width > 0 &&
      rect.height > 0 &&
      clientX >= rect.left &&
      clientX <= rect.right &&
      clientY >= rect.top &&
      clientY <= rect.bottom;
    this._extDrag.inside = inside;
    if (!inside) {
      this._extDrag.mesh.visible = false;
      this._extDrag.surface = null;
      this._extDrag.mount = null;
      this._extDrag.horn = null;
      this.requestRender();
      return { inside: false };
    }

    const pt = this._clientToTablePoint(clientX, clientY);
    const fakeTarget =
      this._extDrag.spec?.kind === "board"
        ? { kind: "board" }
        : this._extDrag.spec?.kind === "part"
        ? { kind: "inst", instId: "__ext__" }
        : { kind: "object", objId: "__ext__" };

    const hornCand =
      fakeTarget.kind === "object" ? this._findHornCandidateAtClient(clientX, clientY, null) : null;
    const mountRes = !hornCand
      ? this._findMountCandidateAtClient(clientX, clientY, pt, fakeTarget, null)
      : null;
    const mountCand = mountRes?.free || null;
    const surfCand =
      !hornCand && !mountCand
        ? this._findSurfaceCandidateAtClient(clientX, clientY, 1, fakeTarget, null, 0)
        : null;

    this._extDrag.horn = hornCand || null;
    this._extDrag.mount = mountCand || null;
    this._extDrag.surface = surfCand || null;

    const mesh = this._extDrag.mesh;
    mesh.visible = true;
    if (hornCand?.hornNode) {
      const wp = new THREE.Vector3();
      hornCand.hornNode.getWorldPosition(wp);
      mesh.position.copy(wp);
      mesh.quaternion.identity();
      this._extDrag.pos = [Math.round(wp.x), Math.round(wp.z)];
    } else if (mountCand?.mountNode) {
      const wp = new THREE.Vector3();
      mountCand.mountNode.getWorldPosition(wp);
      mesh.position.copy(wp);
      mesh.quaternion.identity();
      this._extDrag.pos = [Math.round(wp.x), Math.round(wp.z)];
    } else if (surfCand?.targetNode?.localSpaceGroup) {
      this.scene.updateMatrixWorld(true);
      const frame = computeSurfaceFrame(surfCand.at, surfCand.normal, surfCand.spin || 0);
      const localMat = new THREE.Matrix4().compose(frame.position, frame.quaternion, new THREE.Vector3(1, 1, 1));
      const worldMat = new THREE.Matrix4().multiplyMatrices(surfCand.targetNode.localSpaceGroup.matrixWorld, localMat);
      const wp = new THREE.Vector3();
      const wq = new THREE.Quaternion();
      const ws = new THREE.Vector3();
      worldMat.decompose(wp, wq, ws);
      const lift = new THREE.Vector3(0, this._extDrag.size[1] * 0.5, 0).applyQuaternion(wq);
      mesh.position.copy(wp).add(lift);
      mesh.quaternion.copy(wq);
      this._extDrag.pos = [Math.round(wp.x), Math.round(wp.z)];
    } else if (pt) {
      const tx = Math.round(pt.x);
      const tz = Math.round(pt.z);
      mesh.position.set(tx, this._extDrag.size[1] * 0.5, tz);
      mesh.quaternion.identity();
      this._extDrag.pos = [tx, tz];
    }

    this.requestRender();
    return {
      inside: true,
      pos: this._extDrag.pos,
      surface: this._extDrag.surface,
      mount: this._extDrag.mount,
      horn: this._extDrag.horn,
    };
  }

  endExternalDrag(commit = false) {
    if (!this._extDrag) return null;
    const res = commit
      ? {
          inside: this._extDrag.inside,
          pos: this._extDrag.pos,
          surface: this._extDrag.surface,
          mount: this._extDrag.mount,
          horn: this._extDrag.horn,
          spec: this._extDrag.spec,
        }
      : null;
    if (this._extDrag.mesh?.parent) {
      this._extDrag.mesh.parent.remove(this._extDrag.mesh);
    }
    this._extDrag.mesh?.geometry?.dispose?.();
    this._extDrag.mesh?.material?.dispose?.();
    this._extDrag = null;
    this._updateMountMarkerVisibility();
    this.requestRender();
    return res;
  }

  _updatePinHighlights() {
    const start = this.wiringStart;
    if (start) {
      this.onStudioAction?.("actionHint", "Click chân thứ hai để nối dây · Esc để hủy");
    } else if (this._wiringGuideInstId) {
      this.onStudioAction?.("actionHint", "Click một chân đang sáng để bắt đầu nối dây · Esc để hủy");
    } else {
      this.onStudioAction?.("actionHint", "");
    }
    const guideInst = !start && this._wiringGuideInstId ? this.store?.getInstance(this._wiringGuideInstId) : null;
    const guidePart = guideInst ? this.store?.getPartDef(guideInst.type) : null;
    const guideFreePins = guideInst && guidePart
      ? (guidePart.pins || []).filter((p) => !p.power && !p.probe && !p.ext_pin && !this.store.getInstancePinValue(guideInst, p.role))
      : [];
    const profile = this.store?.profile;

    // Reset all board pins (per-board profile & cross-board guard)
    const startInst = start?.kind === "instPin" ? this.store?.getInstance(start.instId) : null;
    const lockedStartNode = startInst && this.store?._isInstanceLockedToNode?.(startInst) ? startInst.node : null;
    const lockedGuideNode = guideInst && this.store?._isInstanceLockedToNode?.(guideInst) ? guideInst.node : null;

    for (const entry of this.boardPinEntries) {
      const entryProf = this.store?.getNodeProfile?.(entry.nodeId) || profile;
      let hex = entry.baseHex;
      let emissive = 0x000000;
      let ei = 0;

      if (start?.kind === "instPin") {
        const { pinDef, part, role } = start;
        let valid = false;
        if (!lockedStartNode || lockedStartNode === entry.nodeId) {
          if (pinDef.power) {
            valid = Boolean(entry.powerRail);
          } else if (part.shape === "i2c" && pinDef.bus && entryProf?.i2c_buses && Object.keys(entryProf.i2c_buses).length > 0) {
            valid = Boolean(this.store.findI2cBusForPinRole(role, entry.pinName, entryProf));
          } else if (
            (part.type === "can_xcvr" || part.key === "can") &&
            (role === "txd" || role === "rxd") &&
            entryProf?.cans &&
            Object.keys(entryProf.cans).length > 0 &&
            String(entryProf.family || "").toLowerCase() !== "esp32"
          ) {
            valid = (this.store.getCanPinLabels?.(entryProf, entry.pinName, role) || []).length > 0;
          } else if (entry.connectable) {
            valid = pinMatchesNeed(entry.pinInfo, pinDef.need);
          }
        }
        if (valid) {
          hex = 0x22d3ee;
          emissive = 0x22d3ee;
          ei = 1.4;
        } else {
          hex = 0x334155;
          ei = 0;
        }
      } else if (start?.kind === "extPin") {
        hex = 0x334155;
        ei = 0;
      } else if (start?.kind === "boardPin" && start.entry === entry) {
        hex = 0x38bdf8;
        emissive = 0x38bdf8;
        ei = 1.6;
      } else if (
        start?.kind === "boardPin" &&
        this.store?.isMultiMode?.() &&
        entry.nodeId !== start.entry.nodeId &&
        !entry.reserved
      ) {
        // Phase G2 (§24.5): highlight clickable target pins on other boards
        hex = 0x22d3ee;
        emissive = 0x22d3ee;
        ei = 1.2;
      } else if (
        start?.kind === "partBusPin" &&
        this.store?.isMultiMode?.() &&
        entry.nodeId !== start.nodeId &&
        !entry.reserved
      ) {
        // Phase G3 (§25.2): board pins stay dim except if clicked intentionally to trigger runtime validation error
        hex = entry.baseHex;
      } else if (guideFreePins.length > 0 && entry.connectable && (!lockedGuideNode || lockedGuideNode === entry.nodeId)) {
        const matchesAny = guideFreePins.some((p) =>
          guidePart.shape === "i2c" && p.bus && entryProf?.i2c_buses && Object.keys(entryProf.i2c_buses).length > 0
            ? Boolean(this.store.findI2cBusForPinRole(p.role, entry.pinName, entryProf))
            : pinMatchesNeed(entry.pinInfo, p.need)
        );
        if (matchesAny) {
          hex = 0x22d3ee;
          emissive = 0x22d3ee;
          ei = 1.25;
        }
      }

      entry.mat.color.setHex(hex);
      entry.mat.emissive.setHex(emissive);
      entry.mat.emissiveIntensity = ei;
    }

    // Reset all instance pins
    for (const [instId, node] of this.instanceNodes.entries()) {
      for (const [role, pObj] of node.pinMeshes.entries()) {
        const pinDef = (node.partDef.pins || []).find((p) => p.role === role);
        let hex = pObj.baseHex;
        let emissive = 0x000000;
        let ei = 0;

        if ((start?.kind === "instPin" || start?.kind === "extPin") && start.instId === instId && start.role === role) {
          hex = 0x38bdf8;
          emissive = 0x38bdf8;
          ei = 1.6;
        } else if (start?.kind === "instPin" && pObj.isExtPin) {
          // Phase P2c (§34.7): highlight compatible expander ext_pins when wiring from a child part
          const allowed = Array.isArray(start.part?.ext) ? start.part.ext.map((x) => String(x).toUpperCase()) : [];
          const expPrefix = String(node.partDef?.ext_prefix || "").toUpperCase();
          const expNode = node.inst?.node || this.store?.getActiveNodeId?.();
          const valid =
            instId !== start.instId &&
            !start.pinDef?.power &&
            !start.pinDef?.probe &&
            !start.pinDef?.bus &&
            Boolean(expPrefix && allowed.includes(expPrefix)) &&
            (!lockedStartNode || !expNode || lockedStartNode === expNode);
          if (valid) {
            hex = 0x22d3ee;
            emissive = 0x22d3ee;
            ei = 1.4;
          } else {
            hex = 0x334155;
          }
        } else if (start?.kind === "extPin" && pinDef) {
          // Phase P2c (§34.7): highlight compatible child part signal pins when wiring from an expander ext_pin
          const allowed = Array.isArray(node.partDef?.ext) ? node.partDef.ext.map((x) => String(x).toUpperCase()) : [];
          const childLocked = node.inst && this.store?._isInstanceLockedToNode?.(node.inst) ? node.inst.node : null;
          const valid =
            instId !== start.instId &&
            !pinDef.power &&
            !pinDef.probe &&
            !pinDef.ext_pin &&
            !pinDef.bus &&
            Boolean(start.prefix && allowed.includes(start.prefix)) &&
            (!childLocked || !start.nodeId || childLocked === start.nodeId);
          if (valid) {
            hex = 0x22d3ee;
            emissive = 0x22d3ee;
            ei = 1.4;
          } else {
            hex = 0x334155;
          }
        } else if (start?.kind === "partBusPin" && start.instId === instId && start.role === role) {
          hex = 0x38bdf8;
          emissive = 0x38bdf8;
          ei = 1.6;
        } else if (start?.kind === "partBusPin" && pObj.isBusPin) {
          const otherInst = this.store.getInstance(instId);
          const otherNode = otherInst?.node || this.store.getFirstNodeId?.();
          if (otherInst?.slot && otherNode && otherNode !== start.nodeId) {
            hex = 0x22d3ee;
            emissive = 0x22d3ee;
            ei = 1.4;
          } else {
            hex = 0x334155;
          }
        } else if (guideInst && guideInst.id === instId && guideFreePins.some((p) => p.role === role)) {
          hex = 0x22d3ee;
          emissive = 0x22d3ee;
          ei = 1.6;
        } else if (start?.kind === "boardPin" && pinDef) {
          const bEntry = start.entry;
          let valid = false;
          if (pinDef.probe || pinDef.ext_pin) {
            valid = false;
          } else if (bEntry.powerRail) {
            valid = Boolean(pinDef.power);
          } else if (bEntry.connectable && !pinDef.power) {
            if (node.partDef.shape === "i2c" && pinDef.bus && profile?.i2c_buses && Object.keys(profile.i2c_buses).length > 0) {
              valid = Boolean(this.store.findI2cBusForPinRole(role, bEntry.pinName));
            } else {
              valid = pinMatchesNeed(bEntry.pinInfo, pinDef.need);
            }
          }
          if (valid) {
            hex = 0x22d3ee;
            emissive = 0x22d3ee;
            ei = 1.4;
          } else {
            hex = 0x334155;
          }
        }

        pObj.mat.color.setHex(hex);
        pObj.mat.emissive.setHex(emissive);
        pObj.mat.emissiveIntensity = ei;

        // Also highlight matching GLB pin_<role> visual mesh when present (§17.4b)
        const glbPinVis = node.built?.pinVisualMats?.get(String(role || "").toLowerCase());
        if (glbPinVis?.mat) {
          if (ei > 0) {
            if (glbPinVis.mat.color) glbPinVis.mat.color.setHex(hex);
            if (glbPinVis.mat.emissive) {
              glbPinVis.mat.emissive.setHex(emissive);
              glbPinVis.mat.emissiveIntensity = Math.min(ei, 1.2);
            }
          } else {
            if (glbPinVis.mat.color && glbPinVis.origColor) glbPinVis.mat.color.copy(glbPinVis.origColor);
            if (glbPinVis.mat.emissive && glbPinVis.origEmissive) {
              glbPinVis.mat.emissive.copy(glbPinVis.origEmissive);
              glbPinVis.mat.emissiveIntensity = glbPinVis.origEmissiveIntensity;
            }
          }
        }
      }
    }
    this.requestRender();
  }

  /* ======================================================================= */
  /* Pointer, Keyboard & Wiring Interactions (§17.5 & §17.6)                 */
  /* ======================================================================= */

  _pointerToNdc(clientX, clientY) {
    const rect = this.canvas.getBoundingClientRect();
    if (!rect.width || !rect.height) return null;
    return {
      x: ((clientX - rect.left) / rect.width) * 2 - 1,
      y: -((clientY - rect.top) / rect.height) * 2 + 1,
      rect,
    };
  }

  _pickAtClient(clientX, clientY) {
    if (!this.camera) return null;
    const ndc = this._pointerToNdc(clientX, clientY);
    if (!ndc || ndc.x < -1 || ndc.x > 1 || ndc.y < -1 || ndc.y > 1) return null;
    this._raycaster.setFromCamera(new THREE.Vector2(ndc.x, ndc.y), this.camera);

    // When shell is NOT transparent, check closest opaque object shell distance for occlusion (§18.4)
    const objHits =
      this.objectSolidMeshes.length > 0
        ? this._raycaster.intersectObjects(this.objectSolidMeshes, false)
        : [];
    const opaqueShellDist =
      !this.shellTransparent && objHits.length > 0 ? objHits[0].distance : Infinity;

    // Priority: 1. Pins -> 2. Interactive board parts -> 2b. Interactive sub-parts (encoder knob, keypad keys) -> 3. Wires -> 4. Instance bodies -> 5. Board body -> 6. Objects
    const pinHits = this._raycaster.intersectObjects(this.pinHitMeshes, false);
    if (pinHits.length > 0 && pinHits[0].distance <= opaqueShellDist + 1.5) {
      return pinHits[0];
    }

    if (!this.wiringStart && this.elecBadgeHitMeshes.length > 0) {
      const badgeHits = this._raycaster.intersectObjects(this.elecBadgeHitMeshes, false);
      if (badgeHits.length > 0) {
        return badgeHits[0];
      }
    }

    if (!this.wiringStart && this.configBadgeHitMeshes.length > 0) {
      const cfgHits = this._raycaster.intersectObjects(this.configBadgeHitMeshes, false);
      if (cfgHits.length > 0) {
        return cfgHits[0];
      }
    }

    const bpHits = this._raycaster.intersectObjects(this.boardPartHitMeshes, false);
    if (bpHits.length > 0 && bpHits[0].distance <= opaqueShellDist + 1.5) {
      return bpHits[0];
    }

    if (this.subInteractHitMeshes.length > 0) {
      const subHits = this._raycaster.intersectObjects(this.subInteractHitMeshes, false);
      if (subHits.length > 0 && subHits[0].distance <= opaqueShellDist + 2.0) {
        return subHits[0];
      }
    }

    const wireHits = this._raycaster.intersectObjects(this.wireHitMeshes, false);
    if (wireHits.length > 0 && wireHits[0].distance <= opaqueShellDist + 1.5) {
      return wireHits[0];
    }

    const bodyHits = this._raycaster.intersectObjects(this.bodyHitMeshes, false);
    if (bodyHits.length > 0 && bodyHits[0].distance <= opaqueShellDist + 2.0) {
      return bodyHits[0];
    }

    const boardBodyHits = this._raycaster.intersectObjects(this.boardBodyHitMeshes, false);
    if (boardBodyHits.length > 0 && boardBodyHits[0].distance <= opaqueShellDist + 2.0) {
      return boardBodyHits[0];
    }

    if (objHits.length > 0) {
      return objHits[0];
    }

    if (bodyHits.length > 0) return bodyHits[0];
    if (boardBodyHits.length > 0) return boardBodyHits[0];
    return null;
  }

  /**
   * Compute current 2D world table position [x, y] (in scene.json mm coordinates)
   * for an attached or unattached instance, board, or object (§18.4, §19.3).
   */
  getWorldTablePos(target) {
    this.scene?.updateMatrixWorld?.(true);
    const v = new THREE.Vector3();
    const isBoard = target === "board" || target?.kind === "board";
    if (isBoard) {
      const nid = target?.nodeId || this.store?.getActiveNodeId?.() || "main";
      const grp = this.boardNodes.get(nid)?.group || this.boardGroup;
      if (grp) {
        grp.getWorldPosition(v);
        return [Math.round(v.x), Math.round(v.z)];
      }
    }
    if (target?.kind === "object" && target.objId) {
      const oNode = this.objectNodes.get(target.objId);
      if (oNode?.root) {
        oNode.root.getWorldPosition(v);
        return [Math.round(v.x), Math.round(v.z)];
      }
    }
    const instId = typeof target === "string" ? target : target?.instId;
    const node = instId ? this.instanceNodes.get(instId) : null;
    if (node?.root) {
      node.root.getWorldPosition(v);
      return [Math.round(v.x), Math.round(v.z)];
    }
    return null;
  }

  /**
   * Collect `rootObjId` and every descendant object ID attached beneath it (directly or via servo horns)
   * so dragging an object never raycasts onto itself or its own subtree (§19.5).
   */
  _collectDescendantObjIds(rootObjId) {
    const out = new Set();
    if (!rootObjId || !this.store) return out;
    out.add(rootObjId);
    let changed = true;
    while (changed) {
      changed = false;
      const instsUnder = new Set();
      for (const inst of this.store.scene.instances || []) {
        if (inst.attach?.object && out.has(inst.attach.object)) {
          instsUnder.add(inst.id);
        }
      }
      for (const obj of this.store.getObjects?.() || []) {
        if (out.has(obj.id)) continue;
        if (obj.attach?.object && out.has(obj.attach.object)) {
          out.add(obj.id);
          changed = true;
        } else if (obj.attach?.inst && instsUnder.has(obj.attach.inst)) {
          out.add(obj.id);
          changed = true;
        }
      }
    }
    return out;
  }

  /**
   * Find closest servo horn within <= 15 mm while dragging an object (§19.5).
   */
  _findHornCandidateAtClient(clientX, clientY, excludeObjIds) {
    if (!this.camera || this.hornMarkers.length === 0) return null;
    const ndc = this._pointerToNdc(clientX, clientY);
    if (!ndc) return null;
    this._raycaster.setFromCamera(new THREE.Vector2(ndc.x, ndc.y), this.camera);
    this.scene.updateMatrixWorld(true);

    let best = null;
    let bestDist = Infinity;
    const wp = new THREE.Vector3();
    for (const hm of this.hornMarkers) {
      const srv = this.store.getInstance(hm.instId);
      if (!srv) continue;
      if (srv.attach?.object && excludeObjIds?.has(srv.attach.object)) continue;
      hm.hornNode.getWorldPosition(wp);
      const rayDist = this._raycaster.ray.distanceToPoint(wp);
      if (rayDist > 15) continue;
      if (rayDist < bestDist) {
        bestDist = rayDist;
        best = { instId: hm.instId, hornNode: hm.hornNode, dist: rayDist };
      }
    }
    return best;
  }

  /**
   * Find closest mount within <= 15 mm of pointer ray (or horizontal table point for low mounts)
   * while dragging an instance, board, or object (§18.4, §19.5).
   */
  _findMountCandidateAtClient(clientX, clientY, tablePt, dragTarget, excludeObjIds = null) {
    if (!this.camera || this.mountMarkers.length === 0) return null;
    const ndc = this._pointerToNdc(clientX, clientY);
    if (!ndc) return null;
    this._raycaster.setFromCamera(new THREE.Vector2(ndc.x, ndc.y), this.camera);
    this.scene.updateMatrixWorld(true);

    let bestFree = null;
    let bestFreeDist = Infinity;
    let bestOccupied = null;
    let bestOccDist = Infinity;
    const wp = new THREE.Vector3();

    for (const mk of this.mountMarkers) {
      if (excludeObjIds && excludeObjIds.has(mk.objId)) continue;
      mk.mountNode.getWorldPosition(wp);
      const rayDist = this._raycaster.ray.distanceToPoint(wp);
      const xzDist = tablePt ? Math.hypot(tablePt.x - wp.x, tablePt.z - wp.z) : Infinity;
      const effDist = wp.y <= 30 ? Math.min(rayDist, xzDist) : rayDist;
      if (effDist > 15) continue;

      const occupant = this.store.getMountOccupant(mk.objId, mk.mountName, dragTarget);
      if (occupant) {
        if (effDist < bestOccDist) {
          bestOccDist = effDist;
          bestOccupied = { objId: mk.objId, mountName: mk.mountName, occupant, dist: effDist };
        }
      } else if (effDist < bestFreeDist) {
        bestFreeDist = effDist;
        bestFree = { objId: mk.objId, mountName: mk.mountName, mountNode: mk.mountNode, dist: effDist };
      }
    }
    return { free: bestFree, occupied: bestOccupied };
  }

  /**
   * Phase F4 (§19.5): Raycast any eligible object surface to compute free-form surface attach
   * `{object, at, normal, spin}` snapped to `snapMm` (1 mm default, 5 mm with Shift).
   */
  _findSurfaceCandidateAtClient(clientX, clientY, snapMm, dragTarget, excludeObjIds, curSpin = 0) {
    if (!this.camera || this.objectSolidMeshes.length === 0) return null;
    const ndc = this._pointerToNdc(clientX, clientY);
    if (!ndc) return null;
    this._raycaster.setFromCamera(new THREE.Vector2(ndc.x, ndc.y), this.camera);
    this.scene.updateMatrixWorld(true);

    const eligible = excludeObjIds && excludeObjIds.size > 0
      ? this.objectSolidMeshes.filter((m) => !excludeObjIds.has(m.userData?.objId))
      : this.objectSolidMeshes;
    if (eligible.length === 0) return null;

    const hits = this._raycaster.intersectObjects(eligible, false);
    if (hits.length === 0) return null;

    const hit = hits[0];
    const targetObjId = hit.object?.userData?.objId;
    if (!targetObjId || !hit.face) return null;
    const targetNode = this.objectNodes.get(targetObjId);
    if (!targetNode?.localSpaceGroup) return null;

    const targetKey = this.store._targetKey(dragTarget);
    const hCheck = this.store.canAttachHierarchy(targetKey, `obj:${targetObjId}`);
    if (!hCheck.ok) return null;

    const invMat = new THREE.Matrix4().copy(targetNode.localSpaceGroup.matrixWorld).invert();
    const localPt = hit.point.clone().applyMatrix4(invMat);

    // Transform face normal from hit mesh local -> world -> target localSpaceGroup
    const worldNormal = hit.face.normal.clone().transformDirection(hit.object.matrixWorld).normalize();
    const localNormal = worldNormal.clone().transformDirection(invMat).normalize();

    // Snap near-axis normals cleanly to exact ±1 on cardinal box faces
    const snapAxis = (v) => (Math.abs(v) > 0.999 ? Math.sign(v) : Math.abs(v) < 1e-4 ? 0 : v);
    localNormal.set(snapAxis(localNormal.x), snapAxis(localNormal.y), snapAxis(localNormal.z)).normalize();

    // Snap point on the 2 tangent axes of the surface by snapMm while preserving exact face plane offset
    const frame0 = computeSurfaceFrame([0, 0, 0], [localNormal.x, localNormal.y, localNormal.z], 0);
    const u = new THREE.Vector3(1, 0, 0).applyQuaternion(frame0.quaternion);
    const v = new THREE.Vector3(0, 0, 1).applyQuaternion(frame0.quaternion);
    const n = new THREE.Vector3(0, 1, 0).applyQuaternion(frame0.quaternion);
    const step = Math.max(1, Number(snapMm) || 1);
    const pu = Math.round(localPt.dot(u) / step) * step;
    const pv = Math.round(localPt.dot(v) / step) * step;
    const pn = localPt.dot(n);
    const snapped = u.multiplyScalar(pu).addScaledVector(v, pv).addScaledVector(n, pn);

    const r3 = (x) => Math.round(x * 1000) / 1000;
    const r4 = (x) => Math.round(x * 10000) / 10000;
    const at = [r3(snapped.x), r3(snapped.y), r3(snapped.z)];
    const normal = [r4(localNormal.x), r4(localNormal.y), r4(localNormal.z)];

    // Check if sliding on the exact same surface
    const item = this.store._getItemByKey(targetKey);
    let isSlide = false;
    if (item?.attach?.object === targetObjId && Array.isArray(item.attach.normal)) {
      const prevN = new THREE.Vector3(item.attach.normal[0], item.attach.normal[1], item.attach.normal[2]).normalize();
      if (prevN.dot(localNormal) > 0.99) isSlide = true;
    }

    return {
      objId: targetObjId,
      at,
      normal,
      spin: ((Number(curSpin) || 0) % 360 + 360) % 360,
      isSlide,
      targetNode,
    };
  }

  _getDraggedGhostSize(st) {
    if (!st) return [20, 10, 20];
    if (st.kind === "inst") {
      const node = this.instanceNodes.get(st.instId);
      return node?.built?.size || [24, 12, 24];
    }
    if (st.kind === "board") {
      const layout = getBoardLayout(this.store?.profile);
      return layout ? [layout.size[0], (Number(layout.thickness) || 1.6) + 6, layout.size[1]] : [60, 8, 70];
    }
    if (st.kind === "object") {
      const oNode = this.objectNodes.get(st.objId);
      const sz = oNode?.built?.size || [40, 10, 40];
      const tilt = Number(oNode?.obj?.tilt) || 0;
      if (Math.abs(tilt % 180) === 90) return [sz[0], sz[2], sz[1]];
      return sz;
    }
    return [20, 10, 20];
  }

  _updateDragGhost() {
    if (!this._dragGhost) return;
    if (!this.dragState || !this.dragState.moved) {
      this._dragGhost.visible = false;
      return;
    }
    const [sw, sh, sd] = this._getDraggedGhostSize(this.dragState);
    this._dragGhost.scale.set(Math.max(4, sw), Math.max(2, sh), Math.max(4, sd));

    if (this._hoveredHornCandidate?.hornNode) {
      this.scene.updateMatrixWorld(true);
      const wp = new THREE.Vector3();
      const wq = new THREE.Quaternion();
      this._hoveredHornCandidate.hornNode.getWorldPosition(wp);
      this._hoveredHornCandidate.hornNode.getWorldQuaternion(wq);
      this._dragGhost.position.copy(wp);
      this._dragGhost.quaternion.copy(wq);
      this._dragGhost.visible = true;
      return;
    }
    if (this._hoveredMountCandidate?.mountNode) {
      this.scene.updateMatrixWorld(true);
      const wp = new THREE.Vector3();
      const wq = new THREE.Quaternion();
      this._hoveredMountCandidate.mountNode.getWorldPosition(wp);
      this._hoveredMountCandidate.mountNode.getWorldQuaternion(wq);
      this._dragGhost.position.copy(wp);
      this._dragGhost.quaternion.copy(wq);
      this._dragGhost.visible = true;
      return;
    }
    if (this._hoveredSurfaceCandidate?.targetNode?.localSpaceGroup) {
      const sc = this._hoveredSurfaceCandidate;
      this.scene.updateMatrixWorld(true);
      const frame = computeSurfaceFrame(sc.at, sc.normal, sc.spin || 0);
      const localMat = new THREE.Matrix4().compose(frame.position, frame.quaternion, new THREE.Vector3(1, 1, 1));
      const worldMat = new THREE.Matrix4().multiplyMatrices(sc.targetNode.localSpaceGroup.matrixWorld, localMat);
      const wp = new THREE.Vector3();
      const wq = new THREE.Quaternion();
      const ws = new THREE.Vector3();
      worldMat.decompose(wp, wq, ws);
      this._dragGhost.position.copy(wp);
      this._dragGhost.quaternion.copy(wq);
      this._dragGhost.visible = true;
      return;
    }
    this._dragGhost.visible = false;
  }

  _hideDragGhost() {
    if (this._dragGhost) this._dragGhost.visible = false;
  }

  closeContextMenu() {
    if (this.contextMenuEl) {
      this.contextMenuEl.hidden = true;
      this.contextMenuEl.textContent = "";
    }
  }

  _openContextMenu(items, clientX, clientY) {
    if (!this.contextMenuEl || !Array.isArray(items) || items.length === 0) return;
    if (this.tooltipEl) this.tooltipEl.hidden = true;
    this.contextMenuEl.textContent = "";
    for (const it of items) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `wb3d-ctx-item${it.danger ? " is-danger" : ""}`;
      btn.textContent = it.label;
      btn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        this.closeContextMenu();
        it.onClick?.();
      });
      this.contextMenuEl.appendChild(btn);
    }
    this.contextMenuEl.hidden = false;
    const rect = this.stageEl.getBoundingClientRect();
    const left = Math.max(6, Math.min(rect.width - 200, clientX - rect.left + 4));
    const top = Math.max(6, Math.min(rect.height - 120, clientY - rect.top + 4));
    this.contextMenuEl.style.left = `${left}px`;
    this.contextMenuEl.style.top = `${top}px`;
  }

  _clientToTablePoint(clientX, clientY) {
    const ndc = this._pointerToNdc(clientX, clientY);
    if (!ndc) return null;
    this._raycaster.setFromCamera(new THREE.Vector2(ndc.x, ndc.y), this.camera);
    const pt = new THREE.Vector3();
    return this._raycaster.ray.intersectPlane(this._tablePlane, pt) ? pt : null;
  }

  _pasteClipboard(dropPos = null) {
    if (!this._clipboard || !this.store) return;
    const cb = this._clipboard;
    if (cb.kind === "inst") {
      const inst = this.store.addInstance(cb.type, {
        pos: Array.isArray(dropPos) && dropPos.length >= 2 ? dropPos : null,
        rot: cb.rot || 0,
      });
      if (inst) {
        this.showToast(`Đã dán ${inst.name}.`, "info");
      } else {
        this.showToast("Đã đạt số lượng tối đa cho linh kiện này.", "error");
      }
    } else if (cb.kind === "prim") {
      const obj = this.store.addPrimObject(cb.prim, {
        name: cb.name,
        pos: Array.isArray(dropPos) && dropPos.length >= 2 ? dropPos : undefined,
        rot: cb.rot || 0,
        tilt: cb.tilt || 0,
      });
      if (obj) this.showToast(`Đã dán ${obj.name}.`, "info");
    } else if (cb.kind === "object") {
      const obj = this.store.addObject(cb.model, {
        name: cb.name,
        pos: Array.isArray(dropPos) && dropPos.length >= 2 ? dropPos : undefined,
        rot: cb.rot || 0,
      });
      if (obj) this.showToast(`Đã dán ${obj.name}.`, "info");
    }
  }

  cancelWiring() {
    const hadGuide = Boolean(this._wiringGuideInstId);
    this._wiringGuideInstId = null;
    this.onStudioAction?.("actionHint", "");
    if (!this.wiringStart) {
      if (hadGuide) this._updatePinHighlights();
      return;
    }
    this.wiringStart = null;
    if (this.previewWireLine) this.previewWireLine.visible = false;
    this._updatePinHighlights();
  }

  _completeWiring(instId, role, pinDef, part, boardEntry) {
    if (boardEntry.reserved) {
      this.showToast(`Chân ${boardEntry.pinName} là chân bị giữ, không thể nối.`);
      this.cancelWiring();
      return;
    }

    const targetNodeId = boardEntry.nodeId || this.store?.getFirstNodeId?.() || "main";
    const instObj = this.store.getInstance(instId);
    const crossErr = this.store._checkCrossBoard?.(instObj, targetNodeId);
    if (crossErr) {
      this.showToast(crossErr, "error");
      this.cancelWiring();
      return;
    }

    // Power pin -> power rail (3V3 / 5V / GND)
    if (pinDef.power) {
      if (!boardEntry.powerRail) {
        this.showToast(`Chân nguồn ${pinDef.label || role} chỉ nối vào 3V3, 5V hoặc GND.`);
        this.cancelWiring();
        return;
      }
      this.store.setWire(instId, role, {
        to: boardEntry.powerRail,
        color: POWER_RAIL_COLORS[boardEntry.powerRail],
      });
      const partLabel = instObj?.name || part?.name || instId;
      const powerMsg =
        role === "vcc" || boardEntry.powerRail !== "GND"
          ? `${partLabel} ăn ${boardEntry.powerRail} của ${targetNodeId}`
          : `${partLabel} nối GND của ${targetNodeId}`;
      this.showToast(powerMsg, "info");
      this.onStudioAction("statusMessage", powerMsg);
      this.cancelWiring();
      return;
    }

    // Signal pin cannot go to a power rail
    if (!boardEntry.connectable) {
      this.showToast(`Chân ${boardEntry.pinName} không phải chân tín hiệu nối được.`);
      this.cancelWiring();
      return;
    }

    // I2C bus pin (§17.5 & §23.6); optional non-bus pins like MCP23017 INTA/INTB fall through to regular GPIO pin
    if (part.shape === "i2c" && pinDef.bus) {
      const res = this.store.connectI2cPin(instId, role, boardEntry.pinName, targetNodeId);
      if (!res.ok) {
        this.showToast(res.error || "Không nối được chân I2C.", "error");
      } else if (res.bus) {
        this.showToast(`Đã chọn bus ${res.bus} cho thiết bị I2C.`, "info");
      }
      this.cancelWiring();
      return;
    }

    // Regular signal pin: check need vs caps before connecting
    if (!pinMatchesNeed(boardEntry.pinInfo, pinDef.need)) {
      this.showToast(
        `Chân ${boardEntry.pinName} không đáp ứng yêu cầu ${pinDef.need} của ${pinDef.label || role}.`,
        "error"
      );
      this.cancelWiring();
      return;
    }

    const ok = this.store.setInstancePin(instId, role, boardEntry.pinName, targetNodeId);
    if (!ok && this.store.lastError) {
      this.showToast(this.store.lastError, "error");
    }
    this.cancelWiring();
  }

  _handlePinClick(hitData) {
    if (hitData.hitKind === "boardPin") {
      const entry = hitData.entry;
      if (entry.reserved) {
        this.showToast(`Chân ${entry.pinName} (${entry.headerName}) không nối được.`, "error");
        return;
      }
      if (this.wiringStart?.kind === "instPin") {
        const s = this.wiringStart;
        this._completeWiring(s.instId, s.role, s.pinDef, s.part, entry);
        return;
      }
      if (this.wiringStart?.kind === "partBusPin") {
        const s = this.wiringStart;
        if (this.store?.isMultiMode?.() && s.nodeId !== entry.nodeId) {
          const res = this.store.addBoardLink(
            { node: s.nodeId, part: s.slot, pin: s.busPin },
            { node: entry.nodeId, pin: entry.pinName }
          );
          if (!res.ok) {
            this.showToast(res.error || "Không thể nối dây.", "error");
          } else {
            this.showToast(`Đã nối dây ${res.link.id}: ${s.nodeId}.${s.slot}.${s.busPin} ↔ ${entry.nodeId}.${entry.pinName}`, "info");
          }
        } else {
          this.showToast(`${s.busPin} chỉ nối sang ${s.busPin} của transceiver CAN ở board khác.`, "error");
        }
        this.cancelWiring();
        return;
      }
      // Phase G2 (§24.5): click board A pin -> board B pin (different node) creates inter-board link!
      if (this.wiringStart?.kind === "boardPin") {
        const startEntry = this.wiringStart.entry;
        if (startEntry === entry) {
          this.cancelWiring();
          return;
        }
        if (this.store?.isMultiMode?.() && startEntry.nodeId !== entry.nodeId) {
          const res = this.store.addBoardLink(startEntry.nodeId, startEntry.pinName, entry.nodeId, entry.pinName);
          if (!res.ok) {
            this.showToast(res.error || "Không thể nối dây giữa hai board.", "error");
          } else {
            this.showToast(
              `Đã nối dây ${res.link.id}: ${startEntry.nodeId}.${startEntry.pinName} ↔ ${entry.nodeId}.${entry.pinName}`,
              "info"
            );
          }
          this.cancelWiring();
          return;
        }
        // Same board: switch starting pin
        this.wiringStart = { kind: "boardPin", entry };
        this._updatePinHighlights();
        return;
      }
      // Start reverse wiring from board pin (or start board-to-board link)
      this.selectedWire = null;
      this._wiringGuideInstId = null;
      this.wiringStart = { kind: "boardPin", entry };
      this._updatePinHighlights();
      return;
    }

    if (hitData.hitKind === "instPin") {
      const { instId, role, pinDef, partDef } = hitData;
      const isProbePin = Boolean(hitData.isProbePin || this.store?.isProbePin?.(pinDef) || pinDef?.probe);
      if (isProbePin) {
        this.cancelWiring();
        this.store.selectInstance(instId);
        this.onStudioAction("openInspector", { kind: "inst", instId });
        this.showToast("Đầu đo ảo — nhập giá trị trong bảng Thuộc tính (không nối vào chân MCU).", "info");
        return;
      }
      const isExtPin = Boolean(hitData.isExtPin || this.store?.isExtPin?.(pinDef) || pinDef?.ext_pin);
      if (isExtPin) {
        const expInst = this.store.getInstance(instId);
        const endpoint = hitData.extEndpoint || this.store.getExtPinEndpoint?.(expInst, pinDef) || "";
        const prefix = String(partDef?.ext_prefix || "").toUpperCase();
        const nodeId = this.store?.isMultiMode?.() ? expInst?.node || this.store.getActiveNodeId?.() || "main" : "main";
        if (this.wiringStart?.kind === "extPin" && this.wiringStart.instId === instId && this.wiringStart.role === role) {
          this.cancelWiring();
          return;
        }
        if (this.wiringStart?.kind === "instPin") {
          const s = this.wiringStart;
          const allowed = Array.isArray(s.part?.ext) ? s.part.ext.map((x) => String(x).toUpperCase()) : [];
          if (!prefix || !allowed.includes(prefix) || s.pinDef?.power || s.pinDef?.probe || s.pinDef?.bus) {
            this.showToast(`Linh kiện này không nối được vào chân mở rộng ${endpoint}.`, "error");
            this.cancelWiring();
            return;
          }
          const ok = this.store.setInstancePin(s.instId, s.role, endpoint, nodeId);
          if (!ok && this.store.lastError) this.showToast(this.store.lastError, "error");
          else this.showToast(`Đã nối ${s.part?.name || s.instId} ↔ ${endpoint}`, "info");
          this.cancelWiring();
          return;
        }
        this.selectedWire = null;
        this._wiringGuideInstId = null;
        this.onStudioAction("suppressNextInspectorOpen");
        this.wiringStart = { kind: "extPin", instId, role, pinDef, part: partDef, endpoint, prefix, nodeId };
        this._updatePinHighlights();
        return;
      }
      const isBusPin = Boolean(hitData.isBusPin || this.store?.isExternalBusPin?.(pinDef));
      if (isBusPin) {
        const inst = this.store.getInstance(instId);
        const busPin = hitData.busPinName || String(pinDef?.bus_pin || pinDef?.label || role || "").toUpperCase();
        const nodeId = this.store?.isMultiMode?.() ? inst?.node || this.store?.getFirstNodeId?.() || "main" : "main";
        if (!inst?.slot) {
          this.showToast("Hãy nối TXD và RXD của transceiver CAN vào một board trước khi nối CANH/CANL.", "error");
          this.cancelWiring();
          return;
        }
        if (this.wiringStart?.kind === "partBusPin") {
          const s = this.wiringStart;
          if (s.instId === instId && s.role === role) {
            this.cancelWiring();
            return;
          }
          if (this.store?.isMultiMode?.() && s.nodeId !== nodeId) {
            const res = this.store.addBoardLink(
              { node: s.nodeId, part: s.slot, pin: s.busPin },
              { node: nodeId, part: inst.slot, pin: busPin }
            );
            if (!res.ok) {
              this.showToast(res.error || "Không thể nối dây CAN.", "error");
            } else {
              this.showToast(
                `Đã nối dây ${res.link.id}: ${s.nodeId}.${s.slot}.${s.busPin} ↔ ${nodeId}.${inst.slot}.${busPin}`,
                "info"
              );
            }
            this.cancelWiring();
            return;
          }
          this.selectedWire = null;
          this._wiringGuideInstId = null;
          this.onStudioAction("suppressNextInspectorOpen");
          this.store.selectInstance(instId);
          this.wiringStart = { kind: "partBusPin", instId, role, pinDef, part: partDef, nodeId, slot: inst.slot, busPin };
          this._updatePinHighlights();
          return;
        }
        if (this.wiringStart?.kind === "boardPin") {
          const startEntry = this.wiringStart.entry;
          if (this.store?.isMultiMode?.() && startEntry.nodeId !== nodeId) {
            const res = this.store.addBoardLink(
              { node: startEntry.nodeId, pin: startEntry.pinName },
              { node: nodeId, part: inst.slot, pin: busPin }
            );
            if (!res.ok) this.showToast(res.error || "Không thể nối dây.", "error");
          } else {
            this.showToast(`${busPin} chỉ nối sang ${busPin} của transceiver CAN ở board khác.`, "error");
          }
          this.cancelWiring();
          return;
        }
        this.selectedWire = null;
        this._wiringGuideInstId = null;
        this.onStudioAction("suppressNextInspectorOpen");
        this.store.selectInstance(instId);
        this.wiringStart = { kind: "partBusPin", instId, role, pinDef, part: partDef, nodeId, slot: inst.slot, busPin };
        this._updatePinHighlights();
        return;
      }

      if (this.wiringStart?.kind === "boardPin") {
        this._completeWiring(instId, role, pinDef, partDef, this.wiringStart.entry);
        return;
      }
      if (this.wiringStart?.kind === "extPin") {
        const s = this.wiringStart;
        const allowed = Array.isArray(partDef?.ext) ? partDef.ext.map((x) => String(x).toUpperCase()) : [];
        if (!s.prefix || !allowed.includes(s.prefix) || pinDef?.power || pinDef?.probe || pinDef?.bus) {
          this.showToast(`${partDef?.name || instId} không nối được vào ${s.endpoint}.`, "error");
          this.cancelWiring();
          return;
        }
        const ok = this.store.setInstancePin(instId, role, s.endpoint, s.nodeId);
        if (!ok && this.store.lastError) this.showToast(this.store.lastError, "error");
        else this.showToast(`Đã nối ${partDef?.name || instId} ↔ ${s.endpoint}`, "info");
        this.cancelWiring();
        return;
      }
      if (this.wiringStart?.kind === "partBusPin") {
        this.showToast("Chỉ nối được CANH/CANL sang transceiver CAN của board khác.", "error");
        this.cancelWiring();
        return;
      }
      if (this.wiringStart?.kind === "instPin" && this.wiringStart.instId === instId && this.wiringStart.role === role) {
        this.cancelWiring();
        return;
      }
      this.selectedWire = null;
      this._wiringGuideInstId = null;
      this.store.selectInstance(instId);
      this.wiringStart = { kind: "instPin", instId, role, pinDef, part: partDef };
      this._updatePinHighlights();
    }
  }

  _findButtonSlotIndexForPin(pinName, nodeId = null) {
    const ns = this.store?.isMultiMode?.() ? this.store.getNodeState(nodeId) : null;
    const w = ns ? ns.vhal?.wiring : this.store?.vhal?.wiring;
    const btns = Array.isArray(w?.buttons) ? w.buttons : [];
    for (let i = 0; i < btns.length; i++) {
      const p = typeof btns[i] === "object" && btns[i] !== null ? btns[i].pin : btns[i];
      if (p === pinName) return i;
    }
    return -1;
  }

  _openSensorPopover(instId, clientX, clientY) {
    this.closePopover();
    this.onStudioAction("releaseInspectorLive");
    const inst = this.store.getInstance(instId);
    if (!inst || !inst.slot) return;
    const part = this.store.getPartDef(inst.type);
    if (!part) return;

    let widgetEl = null;
    if (inst.type === "hx711") {
      const idx = Number(inst.slot.split(".")[1]);
      widgetEl = document.querySelector(`.hx711-channel[data-hx-ch="${idx}"]`);
    } else if (inst.type === "pot" || Boolean(part.analog)) {
      const idx = Number(inst.slot.split(".")[1]);
      widgetEl = document.querySelectorAll("#adc-bank .adc-channel")[idx] || null;
    } else if (inst.type === "dht") {
      widgetEl = document.querySelector("#dht-module .dht-body");
    } else if (inst.type === "hcsr04") {
      widgetEl = document.querySelector("#hcsr04-module .hcsr04-body");
    } else if (inst.type === "lm75") {
      widgetEl = document.querySelector("#temp-module .temp-body");
    } else if (inst.type === "ds3231" || inst.type === "ds1307") {
      widgetEl = document.querySelector("#ds3231-module .ds3231-body");
    } else if (inst.type === "encoder") {
      const idx = Number(inst.slot.split(".")[1]);
      widgetEl = document.querySelector(`.encoder-unit[data-encoder-id="${idx}"]`);
    } else if (inst.type === "joystick") {
      const idx = Number(inst.slot.split(".")[1]);
      widgetEl = document.querySelector(`.joystick-unit[data-joystick-id="${idx}"]`);
    } else if (inst.type === "bme280") {
      widgetEl = document.querySelector("#bme280-module .bme280-body");
    } else if (inst.type === "bh1750") {
      widgetEl = document.querySelector("#bh1750-module .bh1750-body");
    } else if (inst.type === "ads1115") {
      widgetEl = document.querySelector("#ads1115-module .ads1115-body");
    } else if (inst.type === "ina219") {
      widgetEl = document.querySelector("#ina219-module .ina219-body");
    } else if (inst.type === "ds18b20") {
      widgetEl = document.querySelector("#ds18b20-module .ds18b20-body");
    }

    if (!widgetEl || !widgetEl.parentElement) return;

    // Reparent the ACTUAL virtual board widget into the popover (zero duplicated sliders, §17.6!)
    const origParent = widgetEl.parentElement;
    const origNextSibling = widgetEl.nextSibling;
    const wasHidden = widgetEl.hidden;
    widgetEl.hidden = false;

    this.popoverTitleEl.textContent = `${inst.name} (${inst.slot})`;
    this.popoverBodyEl.textContent = "";
    this.popoverBodyEl.appendChild(widgetEl);
    this.popoverEl.hidden = false;

    const stageRect = this.stageEl.getBoundingClientRect();
    const left = Math.max(8, Math.min(stageRect.width - 280, clientX - stageRect.left + 12));
    const top = Math.max(8, Math.min(stageRect.height - 150, clientY - stageRect.top + 12));
    this.popoverEl.style.left = `${left}px`;
    this.popoverEl.style.top = `${top}px`;

    this.activePopover = { instId, el: widgetEl, origParent, origNextSibling, wasHidden };
  }

  closePopover() {
    if (!this.activePopover) return;
    const { el, origParent, origNextSibling, wasHidden } = this.activePopover;
    this.activePopover = null;
    if (el && origParent) {
      if (origNextSibling && origNextSibling.parentElement === origParent) {
        origParent.insertBefore(el, origNextSibling);
      } else {
        origParent.appendChild(el);
      }
      el.hidden = wasHidden;
    }
    if (this.popoverEl) this.popoverEl.hidden = true;
  }

  _updateTooltip(hit, clientX, clientY) {
    if (!this.tooltipEl) return;
    if (!hit) {
      this.tooltipEl.hidden = true;
      return;
    }
    const d = hit.object?.userData;
    if (!d) {
      this.tooltipEl.hidden = true;
      return;
    }

    const lines = [];
    if (d.hitKind === "boardPin") {
      const e = d.entry;
      const fnLbl = this.store?.formatPinFunction ? this.store.formatPinFunction(e.nodeId, e.pinName) : e.pinName;
      const altPrefix = e.altLabel ? `${e.altLabel} → ` : "";
      lines.push(`${this.store?.isMultiMode?.() ? `[${e.nodeId}] ` : ""}${e.headerName ? `${e.headerName} · ` : ""}${altPrefix}${fnLbl}`);
      if (e.altLabel) {
        lines.push(`Nhãn phụ trên header: ${e.altLabel} (chân thật ${e.pinName})`);
      }
      if (e.powerRail) {
        lines.push(`Nguồn: ${e.powerRail} — Click để nối dây nguồn/GND`);
      } else if (e.reserved) {
        lines.push("Chân bị giữ / không nối được");
      } else if (Array.isArray(e.pinInfo?.caps) && e.pinInfo.caps.length > 0) {
        const isAdcOnly =
          e.pinInfo.caps.includes("adc") && !e.pinInfo.caps.includes("gpio") && !e.pinInfo.caps.includes("input_only");
        const capNice = isAdcOnly
          ? "Chỉ ADC (không digital)"
          : e.pinInfo.caps
              .map((c) => (c === "input_only" ? "Chỉ vào" : String(c).toUpperCase()))
              .join(" · ");
        const logicV = Number(e.logicV) || 3.3;
        const ftNote =
          logicV >= 5
            ? " · logic 5V"
            : e.pinInfo.ft === true
            ? " · chịu 5V (FT)"
            : e.pinInfo.ft === false
            ? " · tối đa 3,3V"
            : "";
        lines.push(`${capNice}${ftNote}`);
      }
      if (e.pinInfo?.onboard) {
        lines.push(`📌 trên board có ${e.pinInfo.onboard}`);
      }
      const issList = (this.store.issues || []).filter((i) => i.pin === e.pinName);
      for (const iss of issList) lines.push(`⚠ ${iss.message}`);
      const elecPinList = (this.store.getElectricalItemsForPin?.(e.nodeId, e.pinName) || []).filter(
        (i) => i.level === "danger" || i.level === "error" || i.level === "warning"
      );
      for (const ei of elecPinList) lines.push(`${ei.level === "danger" || ei.level === "error" ? "✕" : "⚠"} ${ei.message}`);
    } else if (d.hitKind === "boardLink" || d.hitKind === "linkVia") {
      const lk = (this.store.links?.() || []).find((x) => x.id === d.linkId);
      if (lk) {
        const effKind = lk.status?.kind || lk.kind || null;
        const fnA = this.store.formatPinFunction
          ? this.store.formatPinFunction(lk.a.node, lk.a.pin, lk.a.part || null, effKind)
          : lk.a.pin;
        const fnB = this.store.formatPinFunction
          ? this.store.formatPinFunction(lk.b.node, lk.b.pin, lk.b.part || null, effKind)
          : lk.b.pin;
        lines.push(`Dây ${lk.id}: ${lk.a.node} (${fnA}) ↔ ${lk.b.node} (${fnB})`);
        if (lk.error) lines.push(`✕ ${lk.error}`);
        else if (lk.status?.message) lines.push(`⚡ ${lk.status.message}`);
        else if (lk.warning) lines.push(`⚠ ${lk.warning}`);
        else lines.push(d.hitKind === "linkVia" ? "Kéo để chỉnh đường dây (via)" : "Click để xem thuộc tính • Delete để xóa");
      }
    } else if (d.hitKind === "instPin") {
      const inst = this.store.getInstance(d.instId);
      const isProbePin = Boolean(d.isProbePin || this.store?.isProbePin?.(d.pinDef) || d.pinDef?.probe);
      const isExtPin = Boolean(d.isExtPin || this.store?.isExtPin?.(d.pinDef) || d.pinDef?.ext_pin);
      const isBusPin = Boolean(d.isBusPin || this.store?.isExternalBusPin?.(d.pinDef));
      if (isProbePin) {
        lines.push(`${inst?.name || d.instId} · ${d.pinDef.label || d.role}`);
        lines.push("Đầu đo ảo — nhập giá trị ở bảng Thuộc tính (không nối chân MCU)");
      } else if (isExtPin) {
        const ep = d.extEndpoint || this.store?.getExtPinEndpoint?.(inst, d.pinDef) || d.pinDef.label || d.role;
        lines.push(`${inst?.name || d.instId} · ${ep}`);
        lines.push("Chân mở rộng — Click để nối với LED / nút / servo");
      } else if (isBusPin) {
        const busPin = d.busPinName || String(d.pinDef.label || d.role || "").toUpperCase();
        lines.push(`${inst?.name || d.instId} · ${busPin}`);
        lines.push(`Chân bus CAN — Click để nối sang ${busPin} của transceiver board khác`);
      } else {
        const cur = d.pinDef.power
          ? (this.store.scene.wires || []).find((w) => w.inst === d.instId && w.role === d.role && w.to)?.to || "chưa vẽ"
          : this.store.getInstancePinValue(inst, d.role) || "chưa nối";
        lines.push(`${inst?.name || d.instId} · ${d.pinDef.label || d.role} (${d.role})`);
        lines.push(d.pinDef.power ? `Nguồn → ${cur}` : `Chân: ${cur} · cần: ${d.pinDef.need || "gpio"}`);
      }
      if (inst?.slot) {
        const issList = (this.store.issues || []).filter(
          (i) => i.slot === inst.slot && (!i.role || i.role === d.role)
        );
        for (const iss of issList) lines.push(`⚠ ${iss.message}`);
      }
    } else if (d.hitKind === "wire") {
      const inst = this.store.getInstance(d.instId);
      lines.push(
        d.isPower
          ? `Dây nguồn ${inst?.name || d.instId}.${d.role} — Click + Delete để tháo`
          : `Dây ${inst?.name || d.instId}.${d.role} — Click + Delete để tháo`
      );
    } else if (d.hitKind === "elecBadge") {
      const inst = this.store.getInstance(d.instId);
      lines.push(`${inst?.name || d.instId} — Kiểm điện (${d.level === "danger" ? "Nguy hiểm" : "Cảnh báo"})`);
      for (const it of (d.items || []).slice(0, 3)) {
        lines.push(`${it.level === "danger" || it.level === "error" ? "✕" : "⚠"} ${it.message}`);
      }
      lines.push("Click để xem chi tiết và cách sửa");
    } else if (d.hitKind === "pinBadge") {
      lines.push(`Chân ${d.pinName} (${d.nodeId}) — ${d.level === "danger" ? "Nguy hiểm" : "Cảnh báo"}`);
      for (const it of (d.items || []).slice(0, 3)) {
        lines.push(`${it.level === "danger" || it.level === "error" ? "✕" : "⚠"} ${it.message}`);
      }
    } else if (d.hitKind === "configBadge") {
      lines.push(`Cấu hình chân / clock (${d.nodeId}) — ${d.errors || 0} lỗi, ${d.warnings || 0} cảnh báo`);
      lines.push("Click để mở tab Cấu hình");
    } else if (d.hitKind === "boardPart") {
      const polNote = d.activeLow === false ? " · kích mức cao" : d.activeLow === true ? " · kích mức thấp" : "";
      lines.push(`${d.name} (${d.pin || ""}${polNote}) — Nhấn để bấm nút`);
    } else if (d.hitKind === "instSubInteract") {
      const inst = this.store.getInstance(d.instId);
      if (d.subKind === "encoderKnob") {
        lines.push(`${inst?.name || "Encoder"} · Núm xoay KY-040`);
        lines.push("Lăn/kéo ngang để xoay (±1 nấc) • Click để nhấn SW");
      } else if (d.subKind === "keypadKey") {
        lines.push(`${inst?.name || "Bàn phím 4×4"} · Phím [ ${d.key} ]`);
        lines.push("Click/nhấn giữ hoặc gõ phím máy tính 0-9 A-D * #");
      } else if (d.subKind === "joystickStick") {
        lines.push(`${inst?.name || "Joystick"} · Mũ cần KY-023`);
        lines.push("Kéo để chỉnh X/Y (Shift + nhả để giữ vị trí) • Click/giữ để nhấn SW");
      } else if (d.subKind === "limitLever") {
        lines.push(`${inst?.name || "Công tắc hành trình"} · Cần gạt`);
        lines.push("Nhấn giữ cần gạt để kích hoạt");
      } else if (d.subKind === "p1Sensor") {
        const pd = inst ? this.store.getPartDef(inst.type) : null;
        const isHold = pd?.detect_mode === "hold";
        lines.push(`${inst?.name || pd?.title || "Cảm biến"} · ${pd?.detect || "Cảm biến"}`);
        lines.push(isHold ? "Nhấn giữ vùng cảm biến để kích hoạt" : "Click vùng cảm biến để bật/tắt");
      } else {
        this.tooltipEl.hidden = true;
        return;
      }
    } else if (d.hitKind === "boardBody") {
      const att = this.store.scene.board?.attach;
      lines.push(`Board ${this.store.profile?.name || this.store.profile?.id || ""}`);
      if (att) {
        const desc = att.mount ? `${att.object}.${att.mount}` : `mặt ${att.object}`;
        lines.push(`📌 Đã gắn vào ${desc} (Chuột phải để gỡ)`);
      } else if ((this.store.getObjects?.() || []).length > 0) {
        lines.push("Kéo tới bất kỳ bề mặt hoặc điểm gắn nào để gắn");
      }
    } else if (d.hitKind === "object") {
      const obj = this.store.getObject(d.objId);
      const isVisual = obj?.prim?.type === "visual";
      lines.push(`${obj?.name || d.objId}${isVisual ? " (chưa mô phỏng)" : ` (${d.nodeName || obj?.model || obj?.prim?.type || "object"})`}`);
      if (obj?.attach) {
        const desc = obj.attach.inst ? `trục servo ${obj.attach.inst}` : obj.attach.mount ? `${obj.attach.object}.${obj.attach.mount}` : `mặt ${obj.attach.object}`;
        lines.push(`📌 Đã gắn vào ${desc} • Kéo trượt hoặc chuột phải để gỡ`);
      } else {
        lines.push("Kéo để di chuyển/gắn • R: xoay • Delete: xóa (giữ linh kiện)");
      }
    } else if (d.hitKind === "instBody") {
      const inst = this.store.getInstance(d.instId);
      if (inst?.attach) {
        lines.push(`${inst.name} (#${inst.id})`);
        const desc = inst.attach.mount ? `${inst.attach.object}.${inst.attach.mount}` : `mặt ${inst.attach.object}`;
        lines.push(`📌 Đã gắn vào ${desc} (Kéo trượt hoặc chuột phải để gỡ)`);
      } else {
        this.tooltipEl.hidden = true;
        return;
      }
    } else {
      this.tooltipEl.hidden = true;
      return;
    }

    this.tooltipEl.textContent = lines.join("\n");
    this.tooltipEl.hidden = false;
    const rect = this.stageEl.getBoundingClientRect();
    this.tooltipEl.style.left = `${Math.min(rect.width - 230, Math.max(6, clientX - rect.left + 14))}px`;
    this.tooltipEl.style.top = `${Math.min(rect.height - 70, Math.max(6, clientY - rect.top + 14))}px`;
  }

  _cancelPendingBoardInspector() {
    if (this._pendingBoardInspectorTimer) {
      clearTimeout(this._pendingBoardInspectorTimer);
      this._pendingBoardInspectorTimer = null;
    }
  }

  _scheduleOrOpenBoardInspector(nodeId, clientX) {
    this._cancelPendingBoardInspector();
    const drawer = document.getElementById("studio-right-drawer");
    const drawerClosed = !drawer || drawer.hidden || drawer.classList.contains("is-closed");
    const drawerW =
      parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--right-drawer-width")) || 360;
    const inRightDrawerZone =
      drawerClosed && Number.isFinite(clientX) && clientX >= window.innerWidth - drawerW - 16;
    if (inRightDrawerZone) {
      // Defer opening right drawer briefly when board sits under where the drawer will appear,
      // so a double-click on a right-edge board still hits <canvas> on click #2 (opens Code tab).
      this._pendingBoardInspectorTimer = setTimeout(() => {
        this._pendingBoardInspectorTimer = null;
        this.onStudioAction("openInspector", { kind: "board", nodeId });
      }, 180);
    } else {
      this.onStudioAction("openInspector", { kind: "board", nodeId });
    }
  }

  _bindEvents() {
    if (!this.canvas) return;

    this.canvas.addEventListener("dblclick", (e) => {
      if (this.mode !== "3d") return;
      this._cancelPendingBoardInspector();
      const hit = this._pickAtClient(e.clientX, e.clientY);
      const d = hit?.object?.userData;
      if (d?.hitKind === "boardBody") {
        e.preventDefault();
        const nid = d.nodeId || this.store.getFirstNodeId?.() || "main";
        this.onStudioAction("suppressNextInspectorOpen");
        if (this.store.isMultiMode?.()) this.store.selectBoardNode(nid);
        this.onStudioAction("openCode", { nodeId: nid });
      } else if (d?.hitKind === "instBody") {
        // Phase F7 G-F7-2: double-click on a sensor opens the 3D floating popover on demand
        const inst = this.store.getInstance(d.instId);
        const partDef = inst ? this.store.getPartDef(inst.type) : null;
        if (
          inst &&
          (["hx711", "pot", "dht", "hcsr04", "lm75", "ds3231", "ds1307", "encoder", "bme280", "bh1750", "ads1115", "ina219", "ds18b20"].includes(inst.type) ||
            Boolean(partDef?.analog))
        ) {
          e.preventDefault();
          this._openSensorPopover(inst.id, e.clientX, e.clientY);
        }
      }
    });

    this._openContextMenuAt = (clientX, clientY) => {
      if (this.mode !== "3d") return;
      const now = performance.now();
      if (this._lastCtxMenuAt && now - this._lastCtxMenuAt < 180) return;
      this._lastCtxMenuAt = now;
      const hit = this._pickAtClient(clientX, clientY);
      const d = hit?.object?.userData || null;

      // Empty table right-click menu (§22.4)
      if (!hit || !d) {
        const tablePt = this._clientToTablePoint(clientX, clientY);
        const dropPos = tablePt ? [Math.round(tablePt.x), Math.round(tablePt.z)] : [0, 0];
        const items = [];
        if (this._clipboard) {
          items.push({
            label: "📋 Dán",
            onClick: () => this._pasteClipboard(dropPos),
          });
        }
        items.push(
          {
            label: "+ Thêm tấm fomex (300×200)",
            onClick: () =>
              this.store.addPrimObject(
                { type: "panel", size: [300, 200], thick: 5, material: "foam", color: "#f6f7f9" },
                { name: "Tấm fomex 300×200", pos: dropPos }
              ),
          },
          {
            label: "⛶ Vừa khung",
            onClick: () => this.fitToContent(),
          },
          {
            label: this._isOrtho ? "🎥 Góc nhìn 3D" : "⬇ Nhìn từ trên",
            onClick: () => this.setTopView(!this._isOrtho),
          }
        );
        this._openContextMenu(items, clientX, clientY);
        return;
      }

      // Part instance right-click menu (also handles right-click on encoder knob / keypad keys!) (§22.4)
      if (d.hitKind === "instBody" || d.hitKind === "instSubInteract") {
        const inst = this.store.getInstance(d.instId);
        if (!inst) return;
        this.onStudioAction("suppressNextInspectorOpen");
        this.store.selectInstance(inst.id);
        const items = [
          {
            label: "⚙ Cấu hình",
            onClick: () => {
              this.store.selectInstance(inst.id);
              this.onStudioAction("openInspector", { kind: "inst", instId: inst.id });
            },
          },
          {
            label: "🔌 Nối dây",
            onClick: () => this.highlightInstanceWiring(inst.id),
          },
        ];
        if (window.VhalPartInfo?.[inst.type]) {
          items.push({
            label: "ℹ Thông tin",
            onClick: () => window.VhalOpenPartInfo?.(inst.type),
          });
        }
        items.push(
          {
            label: "⧉ Nhân bản",
            onClick: () => this.store.duplicateInstance(inst.id),
          },
          {
            label: "↻ Xoay 90°",
            onClick: () => this.store.rotateInstance(inst.id, 90),
          }
        );
        if (inst.attach) {
          const attDesc = inst.attach.mount ? inst.attach.mount.replace(/^mount_/i, "") : `mặt ${inst.attach.object}`;
          items.push({
            label: `📌 Gỡ khỏi vỏ / bề mặt (${attDesc})`,
            onClick: () => {
              const wp = this.getWorldTablePos({ kind: "inst", instId: inst.id });
              this.store.detachFromMount({ kind: "inst", instId: inst.id }, wp);
              this.showToast(`Đã gỡ ${inst.name}.`, "info");
            },
          });
        } else {
          const objs = this.store.getObjects?.() || [];
          if (objs.length > 0) {
            const firstObj = objs[0];
            items.push({
              label: `📌 Gắn lên ${firstObj.name}`,
              onClick: () => {
                const fp = this.store.getObjectFootprintSize(firstObj);
                const res = this.store.attachToSurface(
                  { kind: "inst", instId: inst.id },
                  firstObj.id,
                  { at: [0, fp[1] || 5, 0], normal: [0, 1, 0], spin: 0 }
                );
                if (!res.ok) this.showToast(res.error, "error");
              },
            });
          }
        }
        items.push({
          label: "Xóa",
          danger: true,
          onClick: () => this.store.removeInstance(inst.id),
        });
        this._openContextMenu(items, clientX, clientY);
      } else if (d.hitKind === "boardBody") {
        const nid = d.nodeId || this.store.getFirstNodeId?.() || "main";
        const isMulti = Boolean(this.store.isMultiMode?.());
        this.onStudioAction("suppressNextInspectorOpen");
        if (isMulti) this.store.selectBoardNode(nid);
        else this.store.selectBoard(true);
        const ns = isMulti ? this.store.getNodeState(nid) : null;
        const prof = ns?.profile || this.store.profile;
        const items = [
          {
            label: "✎ Viết code",
            onClick: () => this.onStudioAction("openCode", { nodeId: nid }),
          },
        ];
        const siblings =
          typeof window.__vhalGetSiblingFrameworkBoards === "function"
            ? window.__vhalGetSiblingFrameworkBoards(prof)
            : typeof window.__vhalGetSiblingEsp32Boards === "function" && prof?.family === "esp32"
            ? window.__vhalGetSiblingEsp32Boards(prof)
            : (this.store?.boardsCatalog || []).filter(
                (b) =>
                  String(b.family || "").toLowerCase() === String(prof?.family || "").toLowerCase() &&
                  String(b.chip || b.layout?.model || "").toLowerCase() ===
                    String(prof?.chip || prof?.layout?.model || "").toLowerCase()
              );
        if (siblings.length >= 2) {
          for (const paired of siblings) {
            if (!paired || paired.id === prof?.id) continue;
            const targetFw = String(
              paired.framework ||
                (paired.lang === "cpp"
                  ? "arduino"
                  : String(paired.family || "").toLowerCase() === "rp2"
                  ? "pico_sdk"
                  : "idf")
            ).toLowerCase();
            const targetLabel =
              targetFw === "arduino"
                ? "Arduino (C++ — setup/loop)"
                : targetFw === "pico_sdk"
                ? "Pico SDK (C — main)"
                : targetFw === "idf"
                ? "ESP-IDF (C — app_main)"
                : paired.name || paired.id;
            items.push({
              label: `⚙ Ngôn ngữ: chuyển sang ${targetLabel}`,
              onClick: () =>
                this.onStudioAction("switchBoardFramework", { nodeId: nid, nextBoardId: paired.id }),
            });
          }
        }
        if (isMulti) {
          items.push(
            {
              label: "▶ Run board này",
              onClick: () => this.onStudioAction("runNode", { nodeId: nid }),
            },
            {
              label: "■ Stop board này",
              onClick: () => this.onStudioAction("stopNode", { nodeId: nid }),
            },
            {
              label: "✎ Đổi tên board",
              onClick: () => this.onStudioAction("renameNode", { nodeId: nid }),
            }
          );
        } else {
          items.push({
            label: "▶ Run / ■ Stop",
            onClick: () => this.onStudioAction("toggleRun", { nodeId: nid }),
          });
        }
        items.push(
          {
            label: "🔌 Đấu dây",
            onClick: () => this.onStudioAction("openWiring", { nodeId: nid }),
          },
          {
            label: "ℹ Thông tin",
            onClick: () => this.onStudioAction("boardInfo", { boardId: prof?.id, nodeId: nid }),
          }
        );
        const boardEntry = this.store.getBoardSceneEntry?.(nid) || this.store.scene.board;
        const ba = boardEntry?.attach;
        if (ba) {
          const baDesc = ba.mount ? ba.mount.replace(/^mount_/i, "") : `mặt ${ba.object}`;
          items.push({
            label: `📌 Gỡ board (${baDesc})`,
            onClick: () => {
              const wp = this.getWorldTablePos({ kind: "board", nodeId: nid });
              this.store.detachFromMount({ kind: "board", nodeId: nid }, wp);
              this.showToast("Đã gỡ board.", "info");
            },
          });
        }
        items.push(
          {
            label: "↻ Xoay board 90°",
            onClick: () => {
              const cur = this.store.getBoardSceneEntry?.(nid) || { pos: [0, 0], rot: 0 };
              this.store.moveBoard(cur.pos, (cur.rot || 0) + 90, nid);
            },
          },
          {
            label: "Xóa board",
            danger: true,
            onClick: () => this.onStudioAction("removeBoard", { nodeId: nid }),
          }
        );
        this._openContextMenu(items, clientX, clientY);
      } else if (d.hitKind === "boardLink" || d.hitKind === "linkVia") {
        const lk = (this.store.links?.() || []).find((x) => x.id === d.linkId);
        if (!lk) return;
        this.onStudioAction("suppressNextInspectorOpen");
        this.store.selectLink(lk.id);
        const items = [
          {
            label: "⚙ Thông tin dây",
            onClick: () => {
              this.store.selectLink(lk.id);
              this.onStudioAction("openInspector", { kind: "link", linkId: lk.id });
            },
          },
        ];
        if (Array.isArray(lk.via) && lk.via.length > 0) {
          items.push({
            label: "↺ Đặt lại điểm uốn (via)",
            onClick: () => this.store.setBoardLinkStyle(lk.id, { via: [] }),
          });
        }
        items.push({
          label: "Xóa dây",
          danger: true,
          onClick: () => this.store.removeBoardLink(lk.id),
        });
        this._openContextMenu(items, clientX, clientY);
      } else if (d.hitKind === "object") {
        const obj = this.store.getObject(d.objId);
        if (!obj) return;
        this.onStudioAction("suppressNextInspectorOpen");
        this.store.selectObject(obj.id);
        const items = [
          {
            label: "⚙ Thuộc tính",
            onClick: () => {
              this.store.selectObject(obj.id);
              this.onStudioAction("openInspector", { kind: "object", objId: obj.id });
            },
          },
        ];
        if (obj.attach) {
          const oDesc = obj.attach.inst ? `trục servo` : obj.attach.mount ? obj.attach.mount.replace(/^mount_/i, "") : `mặt ${obj.attach.object}`;
          items.push({
            label: `📌 Gỡ vật thể (${oDesc})`,
            onClick: () => {
              const wp = this.getWorldTablePos({ kind: "object", objId: obj.id });
              this.store.detachFromMount({ kind: "object", objId: obj.id }, wp);
              this.showToast(`Đã gỡ ${obj.name}.`, "info");
            },
          });
        }
        if (obj.prim) {
          const curTilt = Number(obj.tilt) || 0;
          items.push({
            label: curTilt === 90 ? "⬓ Đặt nằm (0°)" : "⬒ Dựng đứng (90°)",
            onClick: () => this.store.setObjectTilt(obj.id, curTilt === 90 ? 0 : 90),
          });
        }
        items.push(
          {
            label: "↻ Xoay vật thể 90°",
            onClick: () => this.store.rotateObject(obj.id, 90),
          },
          {
            label: "⧉ Nhân bản vật thể",
            onClick: () => this.store.duplicateObject(obj.id),
          },
          {
            label: "Xóa vật thể (giữ linh kiện)",
            danger: true,
            onClick: () => this.store.removeObject(obj.id, (t) => this.getWorldTablePos(t)),
          }
        );
        this._openContextMenu(items, clientX, clientY);
      }
    };

    this._rightDownPos = null;
    this.canvas.addEventListener("pointerdown", (e) => {
      if (this.mode === "3d" && e.button === 2) {
        this._rightDownPos = { x: e.clientX, y: e.clientY };
      }
    });
    this.canvas.addEventListener("pointerup", (e) => {
      if (this.mode === "3d" && e.button === 2 && this._rightDownPos) {
        const dist = Math.hypot(e.clientX - this._rightDownPos.x, e.clientY - this._rightDownPos.y);
        this._rightDownPos = null;
        if (dist < 6) {
          this._openContextMenuAt(e.clientX, e.clientY);
        }
      }
    });

    this.canvas.addEventListener("contextmenu", (e) => {
      if (this.mode !== "3d") return;
      e.preventDefault();
      this._openContextMenuAt(e.clientX, e.clientY);
    });

    // Phase F6 (§21.6): Capture-phase wheel on 3D encoder knob/body rotates encoder instead of zooming camera
    this.canvas.addEventListener(
      "wheel",
      (e) => {
        if (this.mode !== "3d") return;
        const hit = this._pickAtClient(e.clientX, e.clientY);
        if (!hit) return;
        const d = hit.object?.userData;
        if (!d) return;
        let encInst = null;
        if (d.hitKind === "instSubInteract" && d.subKind === "encoderKnob") {
          encInst = this.store.getInstance(d.instId);
        } else if (d.hitKind === "instBody") {
          const cand = this.store.getInstance(d.instId);
          if (cand?.type === "encoder") encInst = cand;
        }
        if (encInst && encInst.slot && encInst.slot.startsWith("encoders.")) {
          const encIdx = Number(encInst.slot.split(".")[1]);
          if (Number.isInteger(encIdx) && encIdx >= 0 && encIdx < 2) {
            e.preventDefault();
            e.stopPropagation();
            const step = e.deltaY < 0 ? 1 : -1;
            if (typeof this.board?.stepEncoder === "function") {
              this.board.stepEncoder(encIdx, step, { send: true });
            } else {
              this.onSendEvent({ type: "encoder", id: encIdx, steps: step });
              this.onHardwareState({ type: "encoder", id: encIdx, steps: step });
            }
          }
        }
      },
      { capture: true, passive: false }
    );

    this.canvas.addEventListener("pointerdown", (e) => {
      if (this.mode !== "3d" || (e.button !== 0 && e.pointerType === "mouse")) return;
      this.closeContextMenu();
      this.canvas.focus({ preventScroll: true });
      const hit = this._pickAtClient(e.clientX, e.clientY);

      if (!hit) {
        this.closePopover();
        if (this.wiringStart) {
          this.cancelWiring();
        } else {
          this.selectedWire = null;
          this.store.selectInstance(null);
          this.store.selectObject(null);
          this.store.selectBoard(false);
          this.store.selectLink?.(null);
        }
        return;
      }

      const d = hit.object.userData;
      if (d.hitKind === "boardPin" || d.hitKind === "instPin") {
        e.stopPropagation();
        this._handlePinClick(d);
        return;
      }

      if (d.hitKind === "boardPart" && d.kind === "button") {
        e.stopPropagation();
        const nid = d.nodeId || this.store.getFirstNodeId?.() || "main";
        const btnIdx = this._findButtonSlotIndexForPin(d.pin, nid);
        if (btnIdx >= 0) {
          this.controls.enabled = false;
          this.dragState = { kind: "boardBtn", btnIdx, nodeId: nid };
          const evPayload = this.store.isMultiMode?.()
            ? { type: "btn", id: btnIdx, state: 1, node: nid }
            : { type: "btn", id: btnIdx, state: 1 };
          this.onSendEvent(evPayload);
          this.onHardwareState({ type: "btn", id: btnIdx, state: 1, node: nid });
        }
        return;
      }

      // Phase F6 (§21.6): direct 3D interaction with wired encoder knob & 16 keypad keys
      if (d.hitKind === "instSubInteract") {
        const subInst = this.store.getInstance(d.instId);
        if (d.subKind === "keypadKey" && subInst?.slot === "keypad" && d.key) {
          e.stopPropagation();
          this.cancelWiring();
          this.selectedWire = null;
          this.controls.enabled = false;
          this.dragState = { kind: "keypadKey", instId: subInst.id, key: d.key };
          if (typeof this.board?.setKeypadKey === "function") {
            this.board.setKeypadKey(d.key, true, { send: true });
          } else {
            this.onSendEvent({ type: "keypad", key: d.key, state: 1 });
            this.onHardwareState({ type: "keypad", key: d.key, state: 1 });
          }
          return;
        }
        if (d.subKind === "encoderKnob" && subInst?.slot && subInst.slot.startsWith("encoders.")) {
          const encIdx = Number(subInst.slot.split(".")[1]);
          if (Number.isInteger(encIdx) && encIdx >= 0 && encIdx < 2) {
            e.stopPropagation();
            this.cancelWiring();
            this.selectedWire = null;
            this.controls.enabled = false;
            this.dragState = {
              kind: "encoderKnob",
              instId: subInst.id,
              encIdx,
              startClientX: e.clientX,
              lastStepX: e.clientX,
              swSent: true,
              rotated: false,
            };
            if (typeof this.board?.setEncoderSw === "function") {
              this.board.setEncoderSw(encIdx, true, { send: true });
            } else {
              this.onSendEvent({ type: "encoder", id: encIdx, sw: 1 });
              this.onHardwareState({ type: "encoder", id: encIdx, sw: 1 });
            }
            return;
          }
        }
        // Phase P1 (§31.7): Joystick 3D thumbstick (drag >5px -> X/Y; click <=5px -> 100ms SW; hold >150ms -> held SW)
        if (d.subKind === "joystickStick" && subInst?.slot && subInst.slot.startsWith("joysticks.")) {
          const joyIdx = Number(subInst.slot.split(".")[1]);
          if (Number.isInteger(joyIdx) && joyIdx >= 0 && joyIdx < 2) {
            e.stopPropagation();
            this.cancelWiring();
            this.selectedWire = null;
            this.controls.enabled = false;
            this.store.selectInstance(subInst.id);
            const jDrag = {
              kind: "joystickStick",
              instId: subInst.id,
              joyIdx,
              startClientX: e.clientX,
              startClientY: e.clientY,
              draggingAxes: false,
              swHeld: false,
              swHoldTimer: null,
            };
            jDrag.swHoldTimer = setTimeout(() => {
              jDrag.swHoldTimer = null;
              if (this.dragState !== jDrag || jDrag.draggingAxes) return;
              jDrag.swHeld = true;
              if (typeof this.board?.setJoystickState === "function") {
                this.board.setJoystickState(joyIdx, { sw: 1 }, { send: true, immediate: true, forceSw: true });
              } else {
                this.onSendEvent({ type: "joystick", id: joyIdx, sw: 1 });
                this.onHardwareState({ type: "joystick", id: joyIdx, sw: 1 });
              }
            }, 150);
            this.dragState = jDrag;
            return;
          }
        }
        // Phase P1 (§31.7): Limit switch lever & P1 digital sensors (driven strictly by partDef.detect_mode)
        if (
          (d.subKind === "limitLever" || d.subKind === "p1Sensor") &&
          subInst?.slot &&
          subInst.slot.startsWith("buttons.")
        ) {
          const btnIdx = Number(subInst.slot.split(".")[1]);
          const partDef = this.store.getPartDef(subInst.type);
          if (Number.isInteger(btnIdx) && btnIdx >= 0 && btnIdx < 8) {
            e.stopPropagation();
            this.cancelWiring();
            this.selectedWire = null;
            this.controls.enabled = false;
            this.store.selectInstance(subInst.id);
            const detectMode = partDef?.detect_mode === "hold" ? "hold" : "toggle";
            if (detectMode === "hold") {
              this.dragState = { kind: "p1HoldBtn", instId: subInst.id, btnIdx };
              if (typeof this.board?.setButtonState === "function") {
                this.board.setButtonState(btnIdx, 1);
              } else {
                this.onSendEvent({ type: "btn", id: btnIdx, state: 1 });
                this.onHardwareState({ type: "btn", id: btnIdx, state: 1 });
              }
            } else {
              this.dragState = { kind: "p1ToggleBtn", instId: subInst.id, btnIdx };
            }
            return;
          }
        }
        // Unwired draft sub-interact falls through to dragging the instance body
        if (subInst) {
          d.hitKind = "instBody";
        }
      }

      if (d.hitKind === "linkVia" || d.hitKind === "boardLink") {
        e.stopPropagation();
        this.cancelWiring();
        this.closePopover();
        this.selectedWire = null;
        this.store.selectLink?.(d.linkId);
        this.onStudioAction("openInspector", { kind: "link", linkId: d.linkId });
        const lk = (this.store.links?.() || []).find((x) => x.id === d.linkId);
        const curVia = Array.isArray(lk?.via) && lk.via.length > 0 ? lk.via.map((p) => [...p]) : [];
        const lNode = this.linkNodes.get(d.linkId);
        const midPt = lNode?.curve ? lNode.curve.getPoint(0.5) : null;
        if (curVia.length === 0 && midPt) {
          const sp = worldToScene(midPt.x, midPt.z);
          curVia.push([Math.round(sp[0]), Math.round(sp[1])]);
        }
        this.controls.enabled = false;
        this.dragState = {
          kind: "linkVia",
          linkId: d.linkId,
          viaIdx: Number.isInteger(d.viaIdx) ? d.viaIdx : 0,
          curVia,
          startClientX: e.clientX,
          startClientY: e.clientY,
          moved: false,
        };
        this._rebuildWires();
        this.requestRender();
        return;
      }

      if (d.hitKind === "wire") {
        e.stopPropagation();
        this.cancelWiring();
        this.closePopover();
        this.selectedWire = { instId: d.instId, role: d.role };
        this.store.selectInstance(d.instId);
        this.onStudioAction("openInspector", { kind: "inst", instId: d.instId });
        this._rebuildWires();
        this.requestRender();
        return;
      }

      if (d.hitKind === "object") {
        e.stopPropagation();
        this._cancelPendingBoardInspector();
        this.cancelWiring();
        this.closePopover();
        this.selectedWire = null;
        this.onStudioAction("suppressNextInspectorOpen");
        this.store.selectObject(d.objId);
        const obj = this.store.getObject(d.objId);
        if (!obj) return;
        const tablePt = this._clientToTablePoint(e.clientX, e.clientY);
        const wp = obj.attach
          ? this.getWorldTablePos({ kind: "object", objId: obj.id }) || [0, 0]
          : [sceneToWorld(obj.pos)[0], sceneToWorld(obj.pos)[2]];
        const [wx, wz] = wp;
        this.controls.enabled = false;
        this.dragState = {
          kind: "object",
          objId: obj.id,
          startClientX: e.clientX,
          startClientY: e.clientY,
          offsetX: tablePt ? wx - tablePt.x : 0,
          offsetZ: tablePt ? wz - tablePt.z : 0,
          origPos: [...obj.pos],
          curX: wx,
          curZ: wz,
          spin: Number(obj.attach?.spin) || 0,
          excludeObjIds: this._collectDescendantObjIds(obj.id),
          moved: false,
          skipInspectorOpen: e.detail >= 2,
        };
        this._updateMountMarkerVisibility();
        this.requestRender();
        return;
      }

      if (d.hitKind === "boardBody") {
        this._cancelPendingBoardInspector();
        const nid = d.nodeId || this.store.getFirstNodeId?.() || "main";
        const isMulti = Boolean(this.store.isMultiMode?.());
        const bEntry = this.store.getBoardSceneEntry?.(nid) || this.store.scene.board;
        // Allow dragging board in multi-mode OR when objects exist / board is attached
        const hasObjs = isMulti || (this.store.getObjects?.() || []).length > 0 || Boolean(bEntry?.attach);
        const isDblClickDown = e.detail >= 2;
        this.onStudioAction("suppressNextInspectorOpen");
        if (isMulti) this.store.selectBoardNode(nid);
        else this.store.selectBoard(true);
        if (!hasObjs) {
          if (!isDblClickDown) this._scheduleOrOpenBoardInspector(nid, e.clientX);
          return;
        }
        e.stopPropagation();
        this.cancelWiring();
        this.closePopover();
        this.selectedWire = null;
        const tablePt = this._clientToTablePoint(e.clientX, e.clientY);
        const wp = this.getWorldTablePos({ kind: "board", nodeId: nid }) || [0, 0];
        this.controls.enabled = false;
        this.dragState = {
          kind: "board",
          nodeId: nid,
          startClientX: e.clientX,
          startClientY: e.clientY,
          offsetX: tablePt ? wp[0] - tablePt.x : 0,
          offsetZ: tablePt ? wp[1] - tablePt.z : 0,
          origPos: [...(bEntry?.pos || [0, 0])],
          curX: wp[0],
          curZ: wp[1],
          spin: Number(bEntry?.attach?.spin) || 0,
          moved: false,
          skipInspectorOpen: isDblClickDown,
        };
        this._updateMountMarkerVisibility();
        this.requestRender();
        return;
      }

      if (d.hitKind === "configBadge") {
        e.stopPropagation();
        this._cancelPendingBoardInspector();
        if (this.wiringStart) this.cancelWiring();
        this.selectedWire = null;
        if (this.store.isMultiMode?.()) {
          this.store.selectBoardNode?.(d.nodeId);
        } else {
          this.store.selectBoard?.(true);
        }
        this.onStudioAction("openConfig", { nodeId: d.nodeId });
        return;
      }

      if (d.hitKind === "elecBadge") {
        e.stopPropagation();
        this._cancelPendingBoardInspector();
        if (this.wiringStart) this.cancelWiring();
        this.selectedWire = null;
        this.store.selectInstance(d.instId);
        this.onStudioAction("openInspector", { kind: "inst", instId: d.instId });
        return;
      }

      if (d.hitKind === "pinBadge") {
        e.stopPropagation();
        this._cancelPendingBoardInspector();
        if (this.wiringStart) this.cancelWiring();
        this.selectedWire = null;
        const firstSlot = (d.items || []).find((i) => i.slot)?.slot;
        const targetInst = firstSlot ? this.store.getInstanceBySlot?.(firstSlot, d.nodeId) : null;
        if (targetInst) {
          this.store.selectInstance(targetInst.id);
        } else if (this.store.isMultiMode?.()) {
          this.store.selectBoardNode?.(d.nodeId);
        } else {
          this.store.selectBoard?.(true);
        }
        this.onStudioAction("openInspector");
        return;
      }

      if (d.hitKind === "instBody") {
        e.stopPropagation();
        this._cancelPendingBoardInspector();
        if (this.wiringStart) {
          this.cancelWiring();
        }
        this.selectedWire = null;
        this.onStudioAction("suppressNextInspectorOpen");
        this.store.selectInstance(d.instId);

        const inst = this.store.getInstance(d.instId);
        if (!inst) return;
        const instNodeId = inst.node || this.store.getFirstNodeId?.() || "main";
        const tablePt = this._clientToTablePoint(e.clientX, e.clientY);
        const wp = inst.attach ? this.getWorldTablePos({ kind: "inst", instId: inst.id }) || [0, 0] : [sceneToWorld(inst.pos)[0], sceneToWorld(inst.pos)[2]];
        const [wx, wz] = wp;

        // If instance is a wired button, press immediately on pointerdown (release on pointerup)
        let pressedBtnId = -1;
        if (inst.type === "button" && inst.slot && inst.slot.startsWith("buttons.")) {
          pressedBtnId = Number(inst.slot.split(".")[1]);
          if (Number.isInteger(pressedBtnId) && pressedBtnId >= 0) {
            const evPayload = this.store.isMultiMode?.()
              ? { type: "btn", id: pressedBtnId, state: 1, node: instNodeId }
              : { type: "btn", id: pressedBtnId, state: 1 };
            this.onSendEvent(evPayload);
            this.onHardwareState({ type: "btn", id: pressedBtnId, state: 1, node: instNodeId });
          }
        }

        // If dragging a servo, exclude objects attached to its horn so servo doesn't attach onto its own horn bar
        const excludeObjIds = new Set();
        if (inst.type === "servo") {
          for (const o of this.store.getObjects?.() || []) {
            if (o.attach?.inst === inst.id) {
              for (const subId of this._collectDescendantObjIds(o.id)) excludeObjIds.add(subId);
            }
          }
        }

        this.controls.enabled = false;
        this.dragState = {
          kind: "inst",
          instId: inst.id,
          nodeId: instNodeId,
          startClientX: e.clientX,
          startClientY: e.clientY,
          offsetX: tablePt ? wx - tablePt.x : 0,
          offsetZ: tablePt ? wz - tablePt.z : 0,
          origPos: [...inst.pos],
          curX: wx,
          curZ: wz,
          spin: Number(inst.attach?.spin) || 0,
          excludeObjIds,
          moved: false,
          pressedBtnId,
          skipInspectorOpen: e.detail >= 2,
        };
        this._updateMountMarkerVisibility();
        this.requestRender();
      }
    });

    // Track active 3D drags on window so dragging across floating drawers/toolbars never drops pointermove events
    window.addEventListener("pointermove", (e) => {
      if (this.mode !== "3d" || !this.dragState) return;

      if (this.dragState?.kind === "keypadKey") {
        return;
      }

      if (this.dragState?.kind === "linkVia") {
        const st = this.dragState;
        if (!st.moved && Math.hypot(e.clientX - st.startClientX, e.clientY - st.startClientY) < 5) {
          return;
        }
        st.moved = true;
        const tablePt = this._clientToTablePoint(e.clientX, e.clientY);
        if (tablePt) {
          const snapMm = e.shiftKey ? 5 : 1;
          const sp = worldToScene(tablePt.x, tablePt.z);
          const vx = Math.round(sp[0] / snapMm) * snapMm;
          const vy = Math.round(sp[1] / snapMm) * snapMm;
          if (!Array.isArray(st.curVia) || st.curVia.length === 0) {
            st.curVia = [[vx, vy]];
          } else {
            st.curVia[Math.min(st.viaIdx, st.curVia.length - 1)] = [vx, vy];
          }
          this._rebuildWires();
          this.requestRender();
        }
        return;
      }

      if (this.dragState?.kind === "encoderKnob") {
        const st = this.dragState;
        const dxTotal = e.clientX - st.startClientX;
        if (Math.abs(dxTotal) >= 8 && st.swSent) {
          st.swSent = false;
          if (typeof this.board?.setEncoderSw === "function") {
            this.board.setEncoderSw(st.encIdx, false, { send: true });
          } else {
            this.onSendEvent({ type: "encoder", id: st.encIdx, sw: 0 });
            this.onHardwareState({ type: "encoder", id: st.encIdx, sw: 0 });
          }
        }
        const STEP_PX = 14;
        while (e.clientX - st.lastStepX >= STEP_PX) {
          st.lastStepX += STEP_PX;
          st.rotated = true;
          if (typeof this.board?.stepEncoder === "function") {
            this.board.stepEncoder(st.encIdx, 1, { send: true });
          } else {
            this.onSendEvent({ type: "encoder", id: st.encIdx, steps: 1 });
            this.onHardwareState({ type: "encoder", id: st.encIdx, steps: 1 });
          }
        }
        while (e.clientX - st.lastStepX <= -STEP_PX) {
          st.lastStepX -= STEP_PX;
          st.rotated = true;
          if (typeof this.board?.stepEncoder === "function") {
            this.board.stepEncoder(st.encIdx, -1, { send: true });
          } else {
            this.onSendEvent({ type: "encoder", id: st.encIdx, steps: -1 });
            this.onHardwareState({ type: "encoder", id: st.encIdx, steps: -1 });
          }
        }
        return;
      }

      if (this.dragState?.kind === "joystickStick") {
        const st = this.dragState;
        const dx = e.clientX - st.startClientX;
        const dy = e.clientY - st.startClientY;
        const dist = Math.hypot(dx, dy);
        if (!st.draggingAxes && dist > 5) {
          st.draggingAxes = true;
          if (st.swHoldTimer !== null) {
            clearTimeout(st.swHoldTimer);
            st.swHoldTimer = null;
          }
          if (st.swHeld) {
            st.swHeld = false;
            if (typeof this.board?.setJoystickState === "function") {
              this.board.setJoystickState(st.joyIdx, { sw: 0 }, { send: true, immediate: true, forceSw: true });
            } else {
              this.onSendEvent({ type: "joystick", id: st.joyIdx, sw: 0 });
              this.onHardwareState({ type: "joystick", id: st.joyIdx, sw: 0 });
            }
          }
        }
        if (st.draggingAxes) {
          // §31.3 & §31.7: drag right (+dx) increases x; drag up (-dy) increases y; ref radius ~55px; square clamp 0..4095
          const RADIUS_PX = 55;
          const x = Math.max(0, Math.min(4095, Math.round(2048 + (dx / RADIUS_PX) * 2048)));
          const y = Math.max(0, Math.min(4095, Math.round(2048 + (-dy / RADIUS_PX) * 2048)));
          if (typeof this.board?.setJoystickState === "function") {
            this.board.setJoystickState(st.joyIdx, { x, y }, { send: true, immediate: false });
          } else {
            this.onSendEvent({ type: "joystick", id: st.joyIdx, x, y });
            this.onHardwareState({ type: "joystick", id: st.joyIdx, x, y });
          }
        }
        return;
      }

      if (this.dragState?.kind === "object") {
        const dxPx = e.clientX - this.dragState.startClientX;
        const dyPx = e.clientY - this.dragState.startClientY;
        if (!this.dragState.moved && Math.hypot(dxPx, dyPx) < 4) return;
        this.dragState.moved = true;

        const pt = this._clientToTablePoint(e.clientX, e.clientY);
        const snap = e.shiftKey ? 5 : 1;
        if (pt) {
          this.dragState.curX = Math.round((pt.x + this.dragState.offsetX) / snap) * snap;
          this.dragState.curZ = Math.round((pt.z + this.dragState.offsetZ) / snap) * snap;
        }

        const dragTarget = { kind: "object", objId: this.dragState.objId };
        const excludeIds = this.dragState.excludeObjIds;

        // Priority 1: Servo horn within <= 15 mm (§19.5)
        const hornCand = this._findHornCandidateAtClient(e.clientX, e.clientY, excludeIds);
        this._hoveredHornCandidate = hornCand || null;

        // Priority 2: Named mount_* within <= 15 mm
        const mountRes = !hornCand
          ? this._findMountCandidateAtClient(e.clientX, e.clientY, pt, dragTarget, excludeIds)
          : null;
        this._hoveredMountCandidate = mountRes?.free || null;
        this.dragState.occupiedAttempt = !mountRes?.free && mountRes?.occupied ? mountRes.occupied : null;

        // Priority 3: Any free-form surface of another object
        const surfCand =
          !hornCand && !this._hoveredMountCandidate && !this.dragState.occupiedAttempt
            ? this._findSurfaceCandidateAtClient(e.clientX, e.clientY, snap, dragTarget, excludeIds, this.dragState.spin)
            : null;
        this._hoveredSurfaceCandidate = surfCand || null;

        const oNode = this.objectNodes.get(this.dragState.objId);
        if (oNode) {
          if (!hornCand && !this._hoveredMountCandidate && !surfCand && !oNode.obj.attach && pt) {
            const [, wy] = sceneToWorld(this.dragState.origPos);
            oNode.root.position.set(this.dragState.curX, wy, this.dragState.curZ);
            this._rebuildWires();
          }
          this._updateDragGhost();
          this._updateMountMarkerVisibility();
          this.requestRender();
        }
        return;
      }

      if (this.dragState?.kind === "board") {
        const dxPx = e.clientX - this.dragState.startClientX;
        const dyPx = e.clientY - this.dragState.startClientY;
        if (!this.dragState.moved && Math.hypot(dxPx, dyPx) < 4) return;
        this.dragState.moved = true;

        const nid = this.dragState.nodeId || this.store.getFirstNodeId?.() || "main";
        const bGrp = this.boardNodes.get(nid)?.group || this.boardGroup;
        const bEntry = this.store.getBoardSceneEntry?.(nid) || this.store.scene.board;

        const pt = this._clientToTablePoint(e.clientX, e.clientY);
        const snap = e.shiftKey ? 5 : 1;
        if (pt) {
          this.dragState.curX = Math.round((pt.x + this.dragState.offsetX) / snap) * snap;
          this.dragState.curZ = Math.round((pt.z + this.dragState.offsetZ) / snap) * snap;
        }
        const dragTarget = { kind: "board", nodeId: nid };
        const candRes = this._findMountCandidateAtClient(e.clientX, e.clientY, pt, dragTarget);
        this._hoveredMountCandidate = candRes?.free || null;
        this.dragState.occupiedAttempt = !candRes?.free && candRes?.occupied ? candRes.occupied : null;
        this._hoveredHornCandidate = null;
        this._hoveredSurfaceCandidate =
          !this._hoveredMountCandidate && !this.dragState.occupiedAttempt
            ? this._findSurfaceCandidateAtClient(e.clientX, e.clientY, snap, dragTarget, null, this.dragState.spin)
            : null;

        if (bGrp) {
          if (this._hoveredMountCandidate?.mountNode) {
            if (bGrp.parent !== this._hoveredMountCandidate.mountNode) {
              this._hoveredMountCandidate.mountNode.add(bGrp);
            }
            bGrp.position.set(0, 0, 0);
          } else if (!this._hoveredSurfaceCandidate && !bEntry?.attach && pt) {
            if (bGrp.parent !== this.scene) this.scene.add(bGrp);
            bGrp.position.set(this.dragState.curX, 0, this.dragState.curZ);
          }
        }
        this._updateDragGhost();
        this._updateMountMarkerVisibility();
        this._rebuildWires();
        this.requestRender();
        return;
      }

      if (this.dragState?.kind === "inst") {
        const dxPx = e.clientX - this.dragState.startClientX;
        const dyPx = e.clientY - this.dragState.startClientY;
        if (!this.dragState.moved && Math.hypot(dxPx, dyPx) < 4) return;
        this.dragState.moved = true;

        // If user starts dragging a button, release its click press
        if (this.dragState.pressedBtnId >= 0) {
          const bNid = this.dragState.nodeId || this.store.getFirstNodeId?.() || "main";
          const evPayload = this.store.isMultiMode?.()
            ? { type: "btn", id: this.dragState.pressedBtnId, state: 0, node: bNid }
            : { type: "btn", id: this.dragState.pressedBtnId, state: 0 };
          this.onSendEvent(evPayload);
          this.onHardwareState({ type: "btn", id: this.dragState.pressedBtnId, state: 0, node: bNid });
          this.dragState.pressedBtnId = -1;
        }

        const pt = this._clientToTablePoint(e.clientX, e.clientY);
        const snap = e.shiftKey ? 5 : 1; // §17.5 & §19.5: 1 mm default, 5 mm with Shift
        if (pt) {
          this.dragState.curX = Math.round((pt.x + this.dragState.offsetX) / snap) * snap;
          this.dragState.curZ = Math.round((pt.z + this.dragState.offsetZ) / snap) * snap;
        }

        const dragTarget = { kind: "inst", instId: this.dragState.instId };
        const excludeIds = this.dragState.excludeObjIds;
        const candRes = this._findMountCandidateAtClient(e.clientX, e.clientY, pt, dragTarget, excludeIds);
        this._hoveredMountCandidate = candRes?.free || null;
        this.dragState.occupiedAttempt = !candRes?.free && candRes?.occupied ? candRes.occupied : null;
        this._hoveredHornCandidate = null;
        this._hoveredSurfaceCandidate =
          !this._hoveredMountCandidate && !this.dragState.occupiedAttempt
            ? this._findSurfaceCandidateAtClient(e.clientX, e.clientY, snap, dragTarget, excludeIds, this.dragState.spin)
            : null;

        const node = this.instanceNodes.get(this.dragState.instId);
        if (node) {
          if (this._hoveredMountCandidate?.mountNode) {
            if (node.root.parent !== this._hoveredMountCandidate.mountNode) {
              this._hoveredMountCandidate.mountNode.add(node.root);
            }
            node.root.position.set(0, 0, 0);
          } else if (!this._hoveredSurfaceCandidate && !node.inst.attach && pt) {
            if (node.root.parent !== this.partsGroup) this.partsGroup.add(node.root);
            const [, wy] = sceneToWorld(this.dragState.origPos);
            node.root.position.set(this.dragState.curX, wy, this.dragState.curZ);
          }
          this._updateDragGhost();
          this._updateMountMarkerVisibility();
          this._rebuildWires();
          this.requestRender();
        }
        return;
      }
    });

    this.canvas.addEventListener("pointermove", (e) => {
      if (this.mode !== "3d" || this.dragState) return;

      if (this.wiringStart && this.previewWireLine) {
        const pt = this._clientToTablePoint(e.clientX, e.clientY);
        let p0 = null;
        if (this.wiringStart.kind === "instPin" || this.wiringStart.kind === "partBusPin") {
          p0 = this._getPinWorldPos(this.wiringStart.instId, this.wiringStart.role);
        } else if (this.wiringStart.kind === "boardPin") {
          p0 = new THREE.Vector3();
          this.wiringStart.entry.hitMesh.getWorldPosition(p0);
        }
        if (p0 && pt) {
          const posAttr = this.previewWireLine.geometry.attributes.position;
          posAttr.setXYZ(0, p0.x, p0.y, p0.z);
          posAttr.setXYZ(1, pt.x, 8, pt.z);
          posAttr.needsUpdate = true;
          this.previewWireLine.visible = true;
          this.requestRender();
        }
      }

      const hit = this._pickAtClient(e.clientX, e.clientY);
      this.hoveredHit = hit;
      // Track 3D hover over wired keypad so computer keyboard 0-9 A-D * # routes to keypad (§21.6)
      const hd = hit?.object?.userData;
      if (hd?.hitKind === "instSubInteract" && hd.subKind === "keypadKey") {
        const kpInst = this.store.getInstance(hd.instId);
        this._hoveredKeypadInstId = kpInst?.slot === "keypad" ? kpInst.id : null;
      } else if (hd?.hitKind === "instBody") {
        const kpInst = this.store.getInstance(hd.instId);
        this._hoveredKeypadInstId = kpInst?.type === "keypad" && kpInst.slot === "keypad" ? kpInst.id : null;
      } else {
        this._hoveredKeypadInstId = null;
      }
      this._updateTooltip(hit, e.clientX, e.clientY);
    });

    this.canvas.addEventListener("pointerleave", () => {
      this._hoveredKeypadInstId = null;
    });

    const finishPointer = (e) => {
      if (!this.dragState) return;
      const st = this.dragState;
      const snappedHorn = this._hoveredHornCandidate;
      const snappedMount = this._hoveredMountCandidate;
      const snappedSurface = this._hoveredSurfaceCandidate;
      this._hoveredHornCandidate = null;
      this._hoveredMountCandidate = null;
      this._hoveredSurfaceCandidate = null;
      this.dragState = null;
      this._hideDragGhost();
      if (this.controls) this.controls.enabled = true;
      this._updateMountMarkerVisibility();

      if (st.kind === "boardBtn") {
        const bNid = st.nodeId || this.store.getFirstNodeId?.() || "main";
        const evPayload = this.store.isMultiMode?.()
          ? { type: "btn", id: st.btnIdx, state: 0, node: bNid }
          : { type: "btn", id: st.btnIdx, state: 0 };
        this.onSendEvent(evPayload);
        this.onHardwareState({ type: "btn", id: st.btnIdx, state: 0, node: bNid });
        return;
      }

      if (st.kind === "keypadKey") {
        if (typeof this.board?.setKeypadKey === "function") {
          this.board.setKeypadKey(st.key, false, { send: true });
        } else {
          this.onSendEvent({ type: "keypad", key: st.key, state: 0 });
          this.onHardwareState({ type: "keypad", key: st.key, state: 0 });
        }
        return;
      }

      if (st.kind === "linkVia") {
        if (st.moved && Array.isArray(st.curVia) && st.curVia.length > 0) {
          this.store.setBoardLinkStyle(st.linkId, { via: st.curVia });
        }
        return;
      }

      if (st.kind === "encoderKnob") {
        if (st.swSent) {
          if (typeof this.board?.setEncoderSw === "function") {
            this.board.setEncoderSw(st.encIdx, false, { send: true });
          } else {
            this.onSendEvent({ type: "encoder", id: st.encIdx, sw: 0 });
            this.onHardwareState({ type: "encoder", id: st.encIdx, sw: 0 });
          }
        }
        return;
      }

      if (st.kind === "joystickStick") {
        if (st.swHoldTimer !== null) {
          clearTimeout(st.swHoldTimer);
          st.swHoldTimer = null;
        }
        const isCancel = e?.type === "pointercancel" || e?.type === "blur";
        if (st.draggingAxes) {
          // §31.7: Shift held at release -> stay put (flush immediately); otherwise (or cancel/blur) -> center (2048, 2048)
          if (!isCancel && e?.shiftKey) {
            if (typeof this.board?.setJoystickState === "function") {
              this.board.setJoystickState(st.joyIdx, {}, { send: true, immediate: true });
            }
          } else if (typeof this.board?.setJoystickState === "function") {
            this.board.setJoystickState(st.joyIdx, { x: 2048, y: 2048 }, { send: true, immediate: true });
          } else {
            this.onSendEvent({ type: "joystick", id: st.joyIdx, x: 2048, y: 2048 });
            this.onHardwareState({ type: "joystick", id: st.joyIdx, x: 2048, y: 2048 });
          }
          return;
        }
        // No axis drag (> 5 px): either held SW (>150 ms) or short click (<=5 px -> 100 ms pulse)
        if (st.swHeld) {
          if (typeof this.board?.setJoystickState === "function") {
            this.board.setJoystickState(st.joyIdx, { sw: 0 }, { send: true, immediate: true, forceSw: true });
          } else {
            this.onSendEvent({ type: "joystick", id: st.joyIdx, sw: 0 });
            this.onHardwareState({ type: "joystick", id: st.joyIdx, sw: 0 });
          }
        } else if (!isCancel) {
          const jIdx = st.joyIdx;
          if (typeof this.board?.setJoystickState === "function") {
            this.board.setJoystickState(jIdx, { sw: 1 }, { send: true, immediate: true, forceSw: true });
            setTimeout(() => {
              this.board.setJoystickState(jIdx, { sw: 0 }, { send: true, immediate: true, forceSw: true });
            }, 100);
          } else {
            this.onSendEvent({ type: "joystick", id: jIdx, sw: 1 });
            this.onHardwareState({ type: "joystick", id: jIdx, sw: 1 });
            setTimeout(() => {
              this.onSendEvent({ type: "joystick", id: jIdx, sw: 0 });
              this.onHardwareState({ type: "joystick", id: jIdx, sw: 0 });
            }, 100);
          }
        }
        return;
      }

      if (st.kind === "p1HoldBtn") {
        if (typeof this.board?.setButtonState === "function") {
          this.board.setButtonState(st.btnIdx, 0);
        } else {
          this.onSendEvent({ type: "btn", id: st.btnIdx, state: 0 });
          this.onHardwareState({ type: "btn", id: st.btnIdx, state: 0 });
        }
        return;
      }

      if (st.kind === "p1ToggleBtn") {
        const isCancel = e?.type === "pointercancel" || e?.type === "blur";
        if (!isCancel) {
          if (typeof this.board?.toggleButtonState === "function") {
            this.board.toggleButtonState(st.btnIdx);
          } else {
            const next = this.hwState.btns[st.btnIdx] ? 0 : 1;
            this.onSendEvent({ type: "btn", id: st.btnIdx, state: next });
            this.onHardwareState({ type: "btn", id: st.btnIdx, state: next });
          }
        }
        return;
      }

      if (st.kind === "object") {
        if (st.moved) {
          const obj = this.store.getObject(st.objId);
          const target = { kind: "object", objId: st.objId };
          if (snappedHorn) {
            const res = this.store.attachObjectToHorn(st.objId, snappedHorn.instId);
            if (!res.ok) this.showToast(res.error, "error");
            else this.showToast(`Đã gắn ${obj?.name || st.objId} vào trục servo.`, "info");
          } else if (snappedMount) {
            const res = this.store.attachToMount(target, snappedMount.objId, snappedMount.mountName);
            if (!res.ok) this.showToast(res.error, "error");
            else this.showToast(`Đã gắn ${obj?.name || st.objId} vào ${snappedMount.mountName.replace(/^mount_/i, "")}.`, "info");
          } else if (st.occupiedAttempt) {
            this.showToast(
              `Điểm gắn ${st.occupiedAttempt.mountName.replace(/^mount_/i, "")} đã có ${st.occupiedAttempt.occupant.name}.`,
              "error"
            );
            this.syncFromStore();
          } else if (snappedSurface) {
            if (snappedSurface.isSlide) {
              this.store.slideOnSurface(target, snappedSurface.at, snappedSurface.spin);
            } else {
              const res = this.store.attachToSurface(target, snappedSurface.objId, {
                at: snappedSurface.at,
                normal: snappedSurface.normal,
                spin: snappedSurface.spin,
              });
              if (!res.ok) this.showToast(res.error, "error");
            }
          } else if (obj?.attach) {
            // Dragged off all surfaces onto open table -> detach preserving dropped position (§19.5)
            this.store.detachFromMount(target, [Math.round(st.curX), Math.round(st.curZ)]);
          } else {
            const nextScenePos = worldToScene(st.curX, st.curZ, st.origPos);
            this.store.moveObject(st.objId, nextScenePos);
          }
        } else if (!st.skipInspectorOpen) {
          this.onStudioAction("openInspector", { kind: "object", objId: st.objId });
        }
        return;
      }

      if (st.kind === "board") {
        const nid = st.nodeId || this.store.getFirstNodeId?.() || "main";
        if (st.moved) {
          const bEntry = this.store.getBoardSceneEntry?.(nid) || this.store.scene.board;
          const target = { kind: "board", nodeId: nid };
          if (snappedMount) {
            const res = this.store.attachToMount(target, snappedMount.objId, snappedMount.mountName);
            if (!res.ok) this.showToast(res.error, "error");
            else this.showToast(`Đã gắn board vào ${snappedMount.mountName.replace(/^mount_/i, "")}.`, "info");
          } else if (st.occupiedAttempt) {
            this.showToast(
              `Điểm gắn ${st.occupiedAttempt.mountName.replace(/^mount_/i, "")} đã có ${st.occupiedAttempt.occupant.name}.`,
              "error"
            );
            this.syncFromStore();
          } else if (snappedSurface) {
            if (snappedSurface.isSlide) {
              this.store.slideOnSurface(target, snappedSurface.at, snappedSurface.spin);
            } else {
              const res = this.store.attachToSurface(target, snappedSurface.objId, {
                at: snappedSurface.at,
                normal: snappedSurface.normal,
                spin: snappedSurface.spin,
              });
              if (!res.ok) this.showToast(res.error, "error");
            }
          } else if (bEntry?.attach) {
            this.store.detachFromMount(target, [Math.round(st.curX), Math.round(st.curZ)]);
          } else {
            this.store.moveBoard(worldToScene(st.curX, st.curZ, st.origPos), undefined, nid);
          }
        } else if (!st.skipInspectorOpen) {
          this._scheduleOrOpenBoardInspector(nid, e.clientX);
        }
        return;
      }

      if (st.pressedBtnId >= 0) {
        const bNid = st.nodeId || this.store.getFirstNodeId?.() || "main";
        const evPayload = this.store.isMultiMode?.()
          ? { type: "btn", id: st.pressedBtnId, state: 0, node: bNid }
          : { type: "btn", id: st.pressedBtnId, state: 0 };
        this.onSendEvent(evPayload);
        this.onHardwareState({ type: "btn", id: st.pressedBtnId, state: 0, node: bNid });
      }

      if (st.moved) {
        const inst = this.store.getInstance(st.instId);
        const target = { kind: "inst", instId: st.instId };
        if (snappedMount) {
          const res = this.store.attachToMount(target, snappedMount.objId, snappedMount.mountName);
          if (!res.ok) this.showToast(res.error, "error");
          else this.showToast(`Đã gắn ${inst?.name || st.instId} vào ${snappedMount.mountName.replace(/^mount_/i, "")}.`, "info");
        } else if (st.occupiedAttempt) {
          this.showToast(
            `Điểm gắn ${st.occupiedAttempt.mountName.replace(/^mount_/i, "")} đã có ${st.occupiedAttempt.occupant.name}.`,
            "error"
          );
          this.syncFromStore();
        } else if (snappedSurface) {
          if (snappedSurface.isSlide) {
            this.store.slideOnSurface(target, snappedSurface.at, snappedSurface.spin);
          } else {
            const res = this.store.attachToSurface(target, snappedSurface.objId, {
              at: snappedSurface.at,
              normal: snappedSurface.normal,
              spin: snappedSurface.spin,
            });
            if (!res.ok) this.showToast(res.error, "error");
          }
        } else if (inst?.attach) {
          this.store.detachFromMount(target, [Math.round(st.curX), Math.round(st.curZ)]);
        } else {
          const nextScenePos = worldToScene(st.curX, st.curZ, st.origPos);
          this.store.moveInstance(st.instId, nextScenePos);
        }
      } else {
        if (!st.skipInspectorOpen) {
          this.onStudioAction("openInspector", { kind: "inst", instId: st.instId });
        }
        // Short click on a wired toggle digital sensor toggles state (§20.2, §31.7); hold sensors use their lever/sensor zone
        const inst = this.store.getInstance(st.instId);
        const partDef = inst ? this.store.getPartDef(inst.type) : null;
        if (inst && partDef?.detect && partDef.detect_mode !== "hold" && inst.slot && inst.slot.startsWith("buttons.")) {
          const btnIdx = Number(inst.slot.split(".")[1]);
          if (Number.isInteger(btnIdx) && btnIdx >= 0 && btnIdx < 8) {
            if (typeof this.board?.toggleButtonState === "function") {
              this.board.toggleButtonState(btnIdx);
            } else {
              const next = this.hwState.btns[btnIdx] ? 0 : 1;
              this.onSendEvent({ type: "btn", id: btnIdx, state: next });
              this.onHardwareState({ type: "btn", id: btnIdx, state: next });
            }
          }
        } else if (
          inst &&
          (["hx711", "pot", "dht", "hcsr04", "lm75", "ds3231", "ds1307", "encoder", "joystick", "bme280", "bh1750", "ads1115", "ina219", "ds18b20"].includes(inst.type) || Boolean(partDef?.analog))
        ) {
          // Phase F7 G-F7-2: keep live widget inside Right Inspector when Inspector is open;
          // only open floating 3D popover on single-click if Inspector is closed (double-click always opens popover).
          const inspEl = document.getElementById("studio-inspector");
          const inspectorOpen = Boolean(inspEl && !inspEl.hidden);
          if (!inspectorOpen) {
            this._openSensorPopover(st.instId, e.clientX, e.clientY);
          }
        }
      }
    };

    window.addEventListener("pointerup", finishPointer);
    window.addEventListener("pointercancel", finishPointer);
    window.addEventListener("blur", () => finishPointer({ type: "blur" }));

    // Keyboard shortcuts when NOT in code editor / form inputs (§17.5 & §18.4)
    window.addEventListener("keydown", (e) => {
      if (this.mode !== "3d") return;
      const active = document.activeElement;
      if (active) {
        const tag = active.tagName;
        if (tag === "TEXTAREA" || tag === "INPUT" || tag === "SELECT" || active.isContentEditable) {
          return;
        }
      }

      const key = String(e.key || "");
      const lower = key.toLowerCase();

      if (key === "Escape") {
        this.closeContextMenu();
        if (this._wiringGuideInstId) {
          this._wiringGuideInstId = null;
          this._updatePinHighlights();
        }
        if (this.wiringStart) {
          e.preventDefault();
          this.cancelWiring();
        } else if (this.activePopover) {
          e.preventDefault();
          this.closePopover();
        } else if (this.selectedWire) {
          this.selectedWire = null;
          this._rebuildWires();
          this.requestRender();
        } else if (this.store.selectedLinkId) {
          this.store.selectLink(null);
        }
        return;
      }

      if ((e.ctrlKey || e.metaKey) && lower === "c") {
        if (this.store.selectedInstanceId) {
          const inst = this.store.getInstance(this.store.selectedInstanceId);
          if (inst) {
            this._clipboard = { kind: "inst", type: inst.type, name: inst.name, rot: inst.rot || 0 };
            this.showToast(`Đã sao chép ${inst.name}.`, "info");
          }
        } else if (this.store.selectedObjectId) {
          const obj = this.store.getObject(this.store.selectedObjectId);
          if (obj) {
            this._clipboard = obj.prim
              ? { kind: "prim", prim: JSON.parse(JSON.stringify(obj.prim)), name: obj.name, rot: obj.rot || 0, tilt: obj.tilt || 0 }
              : { kind: "object", model: obj.model, name: obj.name, rot: obj.rot || 0 };
            this.showToast(`Đã sao chép ${obj.name}.`, "info");
          }
        }
        return;
      }

      if ((e.ctrlKey || e.metaKey) && lower === "v") {
        if (this._clipboard) {
          e.preventDefault();
          this._pasteClipboard(null);
        }
        return;
      }

      if ((e.ctrlKey || e.metaKey) && lower === "d") {
        if (this.store.selectedInstanceId) {
          e.preventDefault();
          this.store.duplicateInstance(this.store.selectedInstanceId);
        } else if (this.store.selectedObjectId) {
          e.preventDefault();
          this.store.duplicateObject(this.store.selectedObjectId);
        }
        return;
      }

      if (e.ctrlKey || e.metaKey || e.altKey) return;

      if (lower === "r") {
        // Phase F4 (§19.5): Press R while dragging to rotate surface spin by +90°
        if (this.dragState && (this.dragState.kind === "inst" || this.dragState.kind === "board" || this.dragState.kind === "object")) {
          e.preventDefault();
          this.dragState.spin = ((this.dragState.spin || 0) + 90) % 360;
          if (this._hoveredSurfaceCandidate) {
            this._hoveredSurfaceCandidate.spin = this.dragState.spin;
          }
          this._updateDragGhost();
          this.requestRender();
          return;
        }
        if (this.store.selectedInstanceId) {
          e.preventDefault();
          this.store.rotateInstance(this.store.selectedInstanceId, 90);
        } else if (this.store.selectedObjectId) {
          e.preventDefault();
          this.store.rotateObject(this.store.selectedObjectId, 90);
        }
        return;
      }

      if (key === "Delete" || key === "Backspace") {
        if (this.selectedWire) {
          e.preventDefault();
          const { instId, role } = this.selectedWire;
          this.selectedWire = null;
          this.store.disconnectWire(instId, role);
          return;
        }
        if (this.store.selectedLinkId) {
          e.preventDefault();
          this.store.removeBoardLink(this.store.selectedLinkId);
          return;
        }
        if (this.store.selectedInstanceId) {
          e.preventDefault();
          this.closePopover();
          this.store.removeInstance(this.store.selectedInstanceId);
        } else if (this.store.selectedObjectId) {
          e.preventDefault();
          this.closePopover();
          this.store.removeObject(this.store.selectedObjectId, (t) => this.getWorldTablePos(t));
        }
      }
    });

    // ResizeObserver & tab visibility pause (§17.7)
    if (window.ResizeObserver && this.stageEl) {
      this._resizeObs = new ResizeObserver(() => {
        if (this.mode === "3d") this.resize();
      });
      this._resizeObs.observe(this.stageEl);
    }

    document.addEventListener("visibilitychange", () => {
      if (document.hidden && this._rafId !== null) {
        cancelAnimationFrame(this._rafId);
        this._rafId = null;
      } else if (!document.hidden && this.mode === "3d") {
        this.requestRender();
      }
    });
  }

  /* ======================================================================= */
  /* Live Hardware Output Sync (§17.6)                                       */
  /* ======================================================================= */

  onHardwareState(ev) {
    if (!ev || typeof ev !== "object") return;
    const nid = ev.node || this.store?.getFirstNodeId?.() || "main";
    const hs = this._getNodeHwState(nid);
    const resolveEndpointForSlot = (kind, idx, explicitEp) => {
      if (explicitEp && typeof explicitEp === "string") return explicitEp;
      if (!this.store) return "";
      const ns = this.store.isMultiMode?.() ? this.store.getNodeState(nid) : null;
      const w = (ns ? ns.vhal?.wiring : this.store.vhal?.wiring) || {};
      const arr = w[kind];
      if (!Array.isArray(arr) || idx < 0 || idx >= arr.length) return "";
      const item = arr[idx];
      if (typeof item === "string") return item;
      if (item && typeof item === "object" && typeof item.pin === "string") return item.pin;
      return "";
    };
    const updateExpanderLiveFromEndpoint = (epStr, active, freqOpt = undefined) => {
      const parsed = this.store?.parseExtPinName?.(epStr);
      if (!parsed) return;
      if (parsed.prefix === "MCP" && hs.mcp) {
        const bitMask = 1 << parsed.bit;
        if (parsed.port === "A") {
          hs.mcp.portA = active ? (hs.mcp.portA | bitMask) & 0xff : (hs.mcp.portA & ~bitMask) & 0xff;
        } else if (parsed.port === "B") {
          hs.mcp.portB = active ? (hs.mcp.portB | bitMask) & 0xff : (hs.mcp.portB & ~bitMask) & 0xff;
        }
      } else if (parsed.prefix === "PCA" && hs.pca) {
        const bitMask = 1 << parsed.bit;
        hs.pca.activeMask = active ? (hs.pca.activeMask | bitMask) & 0xffff : (hs.pca.activeMask & ~bitMask) & 0xffff;
        if (Number.isFinite(Number(freqOpt)) && Number(freqOpt) > 0) {
          hs.pca.freq = Math.round(Number(freqOpt));
        }
      }
    };

    switch (ev.type) {
      case "gpio":
        if (ev.pin >= 0 && ev.pin < 8) {
          const raw = ev.val ? 1 : 0;
          hs.leds[ev.pin] = raw;
          hs.ledsRaw[ev.pin] = raw;
          hs.ledsSeen[ev.pin] = true;
          updateExpanderLiveFromEndpoint(resolveEndpointForSlot("leds", ev.pin, ev.endpoint), Boolean(raw));
        }
        break;
      case "pwm":
        if (ev.pin >= 0 && ev.pin < 8) {
          const duty = Math.max(0, Math.min(255, Number(ev.duty) || 0));
          hs.leds[ev.pin] = duty / 255;
          hs.ledsRaw[ev.pin] = duty > 0 ? 1 : 0;
          hs.ledsSeen[ev.pin] = true;
          updateExpanderLiveFromEndpoint(resolveEndpointForSlot("leds", ev.pin, ev.endpoint), duty > 0);
        }
        break;
      case "btn":
        if (ev.id >= 0 && ev.id < 8) {
          hs.btns[ev.id] = Boolean(ev.state);
          updateExpanderLiveFromEndpoint(resolveEndpointForSlot("buttons", ev.id, ev.endpoint), Boolean(ev.state));
        }
        break;
      case "adc":
        if (ev.ch >= 0 && ev.ch < 4) hs.adcs[ev.ch] = Number(ev.val) || 0;
        break;
      case "servo":
        if (ev.id >= 0 && ev.id < 18) {
          const usVal = Number(ev.us) || 0;
          if (usVal > 0) {
            hs.servos[ev.id] = usVal;
          }
          this._updatePivotTargetsFromServo(ev.id, usVal, nid);
          this._updateHornTargetsFromServo(ev.id, usVal, nid);
          updateExpanderLiveFromEndpoint(resolveEndpointForSlot("servo", ev.id, ev.endpoint), usVal > 0, ev.freq);
        }
        break;
      case "rgb":
        hs.rgb = { r: ev.r || 0, g: ev.g || 0, b: ev.b || 0 };
        break;
      case "seg7":
        hs.seg7 = { data: ev.data || "00000000", on: ev.on ? 1 : 0 };
        break;
      case "tone":
        hs.tone = { freq: Number(ev.freq) || 0 };
        break;
      case "temp":
        hs.tempMc = Number(ev.val) || 25000;
        break;
      case "weight":
        if (ev.ch >= 0 && ev.ch < 2) hs.weightsMg[ev.ch] = Number(ev.mg) || 0;
        break;
      case "rtc":
        if (typeof ev.clockText === "string") hs.rtcClock = ev.clockText;
        break;
      case "motor":
        if (ev.id >= 0 && ev.id < 2) {
          const dir = Number(ev.dir) > 0 ? 1 : Number(ev.dir) < 0 ? -1 : 0;
          const duty = Math.max(0, Math.min(255, Math.round(Number(ev.duty) || 0)));
          const brake = Boolean(ev.brake);
          hs.motors[ev.id] = { dir, duty, brake };
          const mSt = hs.motorAnimStates[ev.id];
          mSt.dir = dir;
          mSt.duty = duty;
          mSt.brake = brake;
          mSt.lastTime = performance.now();
        }
        break;
      case "stepper":
        if (ev.id >= 0 && ev.id < 2) {
          const pos = Math.round(Number(ev.pos) || 0);
          const deg = Number.isFinite(Number(ev.deg)) ? Number(ev.deg) : (pos * 360) / 4096;
          hs.steppers[ev.id] = { pos, deg };
          const sSt = hs.stepperAnimStates[ev.id];
          const now = performance.now();
          if (Math.abs(sSt.targetDeg - deg) > 1e-4) {
            sSt.animStartDeg = sSt.currentDeg;
            sSt.targetDeg = deg;
            sSt.animStartTime = now;
            sSt.animDurationMs = 95;
          }
          sSt.pos = pos;
        }
        break;
      case "sr595":
        if (ev.id >= 0 && ev.id < 2) {
          hs.sr595[ev.id] = (Math.round(Number(ev.q) || 0) & 0xff) >>> 0;
        }
        break;
      case "encoder":
        if (ev.id >= 0 && ev.id < 2) {
          const cur = hs.encoders[ev.id];
          if (Number.isFinite(Number(ev.count))) cur.count = Math.round(Number(ev.count));
          else if (Number.isFinite(Number(ev.steps))) cur.count += Math.round(Number(ev.steps));
          if (ev.sw !== undefined) cur.sw = Boolean(ev.sw);
        }
        break;
      case "keypad":
        if (Array.isArray(ev.heldKeys)) {
          hs.keypadHeldKeys = [...ev.heldKeys];
        } else if (typeof ev.key === "string") {
          const s = new Set(hs.keypadHeldKeys);
          if (ev.state) s.add(ev.key);
          else s.delete(ev.key);
          hs.keypadHeldKeys = Array.from(s);
        }
        break;
      case "joystick":
        if (ev.id >= 0 && ev.id < 2) {
          const cur = hs.joysticks[ev.id];
          if (ev.x !== undefined && ev.x !== null) {
            cur.x = Math.max(0, Math.min(4095, Math.round(Number(ev.x))));
          }
          if (ev.y !== undefined && ev.y !== null) {
            cur.y = Math.max(0, Math.min(4095, Math.round(Number(ev.y))));
          }
          if (ev.sw !== undefined && ev.sw !== null) {
            cur.sw = ev.sw ? 1 : 0;
          }
        }
        break;
      case "bme280":
        if (hs.bme280) {
          if (ev.temp !== undefined && ev.temp !== null && Number.isFinite(Number(ev.temp))) {
            hs.bme280.temp = Math.max(-40000, Math.min(85000, Math.round(Number(ev.temp))));
          }
          if (ev.hum !== undefined && ev.hum !== null && Number.isFinite(Number(ev.hum))) {
            hs.bme280.hum = Math.max(0, Math.min(100000, Math.round(Number(ev.hum))));
          }
          if (ev.press !== undefined && ev.press !== null && Number.isFinite(Number(ev.press))) {
            hs.bme280.press = Math.max(30000, Math.min(110000, Math.round(Number(ev.press))));
          }
        }
        break;
      case "bh1750":
        if (hs.bh1750 && ev.lux !== undefined && ev.lux !== null && Number.isFinite(Number(ev.lux))) {
          hs.bh1750.lux = Math.max(0, Math.min(100000, Math.round(Number(ev.lux))));
        }
        break;
      case "ads1115":
        if (hs.ads1115) {
          for (const ch of ["a0", "a1", "a2", "a3"]) {
            if (ev[ch] !== undefined && ev[ch] !== null && Number.isFinite(Number(ev[ch]))) {
              hs.ads1115[ch] = Math.max(-300, Math.min(6000, Math.round(Number(ev[ch]))));
            }
          }
        }
        break;
      case "ina219":
        if (hs.ina219) {
          if (ev.bus_mv !== undefined && ev.bus_mv !== null && Number.isFinite(Number(ev.bus_mv))) {
            hs.ina219.bus_mv = Math.max(0, Math.min(26000, Math.round(Number(ev.bus_mv))));
          }
          if (ev.current_ma !== undefined && ev.current_ma !== null && Number.isFinite(Number(ev.current_ma))) {
            hs.ina219.current_ma = Math.max(-3200, Math.min(3200, Math.round(Number(ev.current_ma))));
          }
        }
        break;
      case "ds18b20":
        if (!hs.ds18b20) hs.ds18b20 = { temps: [25000], sensors: 1, selectedId: 0 };
        if (Array.isArray(ev.temps)) {
          hs.ds18b20.temps = ev.temps.map((t) => Math.max(-55000, Math.min(125000, Math.round(Number(t) || 0))));
          if (Number.isFinite(Number(ev.sensors))) {
            hs.ds18b20.sensors = Math.max(1, Math.min(4, Math.round(Number(ev.sensors))));
          }
        } else if (Number.isInteger(Number(ev.id)) && Number.isFinite(Number(ev.temp))) {
          const idx = Math.max(0, Math.min(3, Number(ev.id)));
          while (hs.ds18b20.temps.length <= idx) hs.ds18b20.temps.push(25000);
          hs.ds18b20.temps[idx] = Math.max(-55000, Math.min(125000, Math.round(Number(ev.temp))));
        }
        if (Number.isFinite(Number(ev.selectedId))) {
          hs.ds18b20.selectedId = Math.max(0, Math.min(3, Math.round(Number(ev.selectedId))));
        }
        break;
      case "ws2812": {
        const pixels = Array.isArray(ev.pixels)
          ? ev.pixels.map((p) => {
              const s = String(p || "").trim().replace(/^#/, "");
              return /^[0-9a-fA-F]{6}$/.test(s) ? s.toLowerCase() : "000000";
            })
          : typeof ev.pixels === "string"
          ? ev.pixels
              .trim()
              .split(/\s+/)
              .filter(Boolean)
              .map((p) => {
                const s = String(p || "").trim().replace(/^#/, "");
                return /^[0-9a-fA-F]{6}$/.test(s) ? s.toLowerCase() : "000000";
              })
          : [];
        hs.ws2812 = { pixels, ts: Number(ev.ts) || 0 };
        if (this.mode !== "3d" || !this.renderer) return;
        this._scheduleWs28123dFlush();
        return;
      }
      case "max7219": {
        const mods = Array.isArray(ev.mods)
          ? ev.mods.map((m) => {
              const rawRows = typeof m?.rows === "string" ? m.rows.trim().toLowerCase() : "";
              const rows = /^[0-9a-f]{16}$/.test(rawRows) ? rawRows : "0000000000000000";
              const rawInt = Number(m?.intensity);
              const intensity = Number.isInteger(rawInt) && rawInt >= 0 && rawInt <= 15 ? rawInt : 0;
              return { rows, intensity };
            })
          : [];
        hs.max7219 = { mods, ts: Number(ev.ts) || 0 };
        if (this.mode !== "3d" || !this.renderer) return;
        this._scheduleWs28123dFlush();
        return;
      }
      case "mcp3008": {
        if (!hs.mcp3008) hs.mcp3008 = { ch0: 0, ch1: 0, ch2: 0, ch3: 0, ch4: 0, ch5: 0, ch6: 0, ch7: 0 };
        let changed = false;
        for (let ch = 0; ch < 8; ch++) {
          const k = `ch${ch}`;
          if (ev[k] !== undefined && Number.isFinite(Number(ev[k]))) {
            const v = Math.max(0, Math.min(5500, Math.round(Number(ev[k]))));
            if (hs.mcp3008[k] !== v) {
              hs.mcp3008[k] = v;
              changed = true;
            }
          }
        }
        if (!changed) return;
        break;
      }
      case "uart_activity": {
        const port = String(ev.port || "UART0").toUpperCase();
        const dir = String(ev.dir || "").toLowerCase();
        if (dir === "tx" || dir === "rx") {
          if (!hs.uartActivity) hs.uartActivity = {};
          const rec = hs.uartActivity[port] || (hs.uartActivity[port] = { txUntil: 0, rxUntil: 0 });
          const pulseMs = Math.max(60, Number(ev.durationMs) || 90);
          const until = performance.now() + pulseMs;
          if (dir === "tx") rec.txUntil = Math.max(rec.txUntil, until);
          else rec.rxUntil = Math.max(rec.rxUntil, until);
          this._scheduleUartLedOff(nid, port, dir, pulseMs + 15);
        }
        break;
      }
      case "reset": {
        const targets = ev.all ? Array.from(this.hwStateByNode.values()) : [hs];
        for (const st of targets) {
          st.leds.fill(0);
          st.ledsRaw.fill(0);
          st.ledsSeen.fill(false);
          st.uartActivity = {};
          st.servos = new Array(18).fill(0);
          st.mcp = { portA: 0, portB: 0 };
          st.pca = { freq: 50, activeMask: 0 };
          st.rgb = { r: 0, g: 0, b: 0 };
          st.seg7 = { data: "00000000", on: 0 };
          st.tone = { freq: 0 };
          if (!ev.keepWs2812) {
            st.ws2812 = { pixels: [], ts: 0 };
          }
          if (!ev.keepMax7219) {
            st.max7219 = { mods: [], ts: 0 };
          }
          for (let i = 0; i < 2; i++) {
            st.motors[i] = { dir: 0, duty: 0, brake: false };
            st.motorAnimStates[i].dir = 0;
            st.motorAnimStates[i].duty = 0;
            st.motorAnimStates[i].brake = false;
            st.steppers[i] = { pos: 0, deg: 0 };
            st.stepperAnimStates[i].currentDeg = 0;
            st.stepperAnimStates[i].targetDeg = 0;
            st.stepperAnimStates[i].animDurationMs = 0;
            st.stepperAnimStates[i].pos = 0;
            st.sr595[i] = 0;
            if (st.joysticks?.[i]) st.joysticks[i].sw = 0;
          }
          st.keypadHeldKeys = [];
        }
        break;
      }
      case "oled":
      case "lcd":
        break;
      default:
        return;
    }

    if (this.mode !== "3d" || !this.renderer) return;
    this._applyAllHardwareStates();
    this.requestRender();
  }

  _scheduleWs28123dFlush() {
    const flushNow = () => {
      this._ws28123dDirty = false;
      this._ws28123dLastFlushMs = performance.now();
      if (this.mode !== "3d" || !this.renderer) return;
      this._applyAllHardwareStates();
      this.requestRender();
    };
    const now = performance.now();
    const elapsed = now - this._ws28123dLastFlushMs;
    if (elapsed >= 33 && this._ws28123dRafId === null && this._ws28123dTimerId === null) {
      flushNow();
      return;
    }
    this._ws28123dDirty = true;
    if (this._ws28123dRafId !== null || this._ws28123dTimerId !== null) return;
    const waitMs = Math.max(0, Math.ceil(33 - elapsed));
    const runRaf = () => {
      this._ws28123dTimerId = null;
      this._ws28123dRafId = requestAnimationFrame(() => {
        this._ws28123dRafId = null;
        if (this._ws28123dDirty) flushNow();
      });
    };
    if (waitMs > 0) this._ws28123dTimerId = setTimeout(runRaf, waitMs);
    else runRaf();
  }

  /**
   * Update target pivot angles for any object pivot following `servo.<servoIdx>` (§18.5).
   * Smoothly interpolates over <= 120 ms (<= 150 ms requirement). Stop holds last angle.
   */
  _updatePivotTargetsFromServo(servoIdx, us, nodeId = null) {
    if (!this.store) return;
    const slotName = `servo.${servoIdx}`;
    const servoInst = this.store.getInstanceBySlot(slotName, nodeId);
    if (!servoInst) return;
    const now = performance.now();

    for (const obj of this.store.getObjects?.() || []) {
      if (!obj.anim || typeof obj.anim !== "object") continue;
      for (const [pivName, cfg] of Object.entries(obj.anim)) {
        const flw = cfg?.follow;
        if (!flw || flw.inst !== servoInst.id || !Array.isArray(flw.map)) continue;
        const key = `${obj.id}:${String(pivName).toLowerCase()}`;
        let st = this.pivotStates.get(key);
        if (Number(us) <= 0 && st) continue; // Phase P2c (§34.4): us=0 holds previous angle
        const targetDeg = evalServoMap(us, flw.map);
        if (!st) {
          st = {
            currentDeg: targetDeg,
            targetDeg,
            animStartDeg: targetDeg,
            animStartTime: now,
            animDurationMs: 0,
          };
          this.pivotStates.set(key, st);
        } else if (Math.abs(st.targetDeg - targetDeg) > 1e-4) {
          st.animStartDeg = st.currentDeg;
          st.targetDeg = targetDeg;
          st.animStartTime = now;
          st.animDurationMs = 90; // <= 150 ms smooth transition (§18.5)
        }
      }
    }
  }

  _stepPivotAnimations(now = performance.now()) {
    let anyActive = false;
    for (const [key, st] of this.pivotStates.entries()) {
      const diff = st.targetDeg - st.currentDeg;
      if (Math.abs(diff) > 0.01 && st.animDurationMs > 0) {
        const t = Math.min(1, Math.max(0, (now - st.animStartTime) / st.animDurationMs));
        if (t >= 1) {
          st.currentDeg = st.targetDeg;
        } else {
          // Smooth cubic ease-out
          const ease = 1 - Math.pow(1 - t, 3);
          st.currentDeg = st.animStartDeg + (st.targetDeg - st.animStartDeg) * ease;
          anyActive = true;
        }
      } else {
        st.currentDeg = st.targetDeg;
      }

      const sep = key.indexOf(":");
      if (sep > 0) {
        const objId = key.slice(0, sep);
        const pivLower = key.slice(sep + 1);
        const oNode = this.objectNodes.get(objId);
        const piv = oNode?.pivotNodes.get(pivLower);
        if (piv?.node) {
          piv.node.rotation.x = piv.origRotX + THREE.MathUtils.degToRad(st.currentDeg);
        }
      }
    }
    return anyActive;
  }

  pivotDeg(objectId, pivotName) {
    if (!objectId || !pivotName) return 0;
    this._stepPivotAnimations(performance.now());
    const key = `${objectId}:${String(pivotName).toLowerCase()}`;
    const st = this.pivotStates.get(key);
    if (st && Number.isFinite(st.currentDeg)) {
      return Math.round(st.currentDeg * 100) / 100;
    }
    return 0;
  }

  /**
   * Phase F4 (§19.5) & P2c (§34.4): Update servo horn rotation target smoothly (<= 150 ms).
   * us <= 0 (pulse lost / PCA SLEEP / full-OFF) -> holds last angle (default 90° if never moved).
   */
  _updateHornTargetsFromServo(servoIdx, us, nodeId = null) {
    if (!this.store) return;
    const servoInst = this.store.getInstanceBySlot(`servo.${servoIdx}`, nodeId);
    if (!servoInst) return;
    if (Number(us) <= 0) {
      // Phase P2c (§34.4): pulse lost -> keep previous horn angle
      return;
    }
    const targetDeg = servoUsToHornDeg(us);
    const now = performance.now();
    let st = this.hornStates.get(servoInst.id);
    if (!st) {
      st = {
        currentDeg: targetDeg,
        targetDeg,
        animStartDeg: targetDeg,
        animStartTime: now,
        animDurationMs: 0,
      };
      this.hornStates.set(servoInst.id, st);
    } else if (Math.abs(st.targetDeg - targetDeg) > 1e-4) {
      st.animStartDeg = st.currentDeg;
      st.targetDeg = targetDeg;
      st.animStartTime = now;
      st.animDurationMs = 90; // <= 150 ms smooth ease-out (§19.5)
    }
  }

  _stepHornAnimations(now = performance.now()) {
    let anyActive = false;
    for (const [instId, st] of this.hornStates.entries()) {
      const diff = st.targetDeg - st.currentDeg;
      if (Math.abs(diff) > 0.01 && st.animDurationMs > 0) {
        const t = Math.min(1, Math.max(0, (now - st.animStartTime) / st.animDurationMs));
        if (t >= 1) {
          st.currentDeg = st.targetDeg;
        } else {
          const ease = 1 - Math.pow(1 - t, 3);
          st.currentDeg = st.animStartDeg + (st.targetDeg - st.animStartDeg) * ease;
          anyActive = true;
        }
      } else {
        st.currentDeg = st.targetDeg;
      }

      const iNode = this.instanceNodes.get(instId);
      if (iNode?.built?.setHornDeg) {
        iNode.built.setHornDeg(st.currentDeg);
      }
    }
    return anyActive;
  }

  hornDeg(instId) {
    if (!instId) return 90;
    this._stepHornAnimations(performance.now());
    const st = this.hornStates.get(instId);
    if (st && Number.isFinite(st.currentDeg)) {
      return Math.round(st.currentDeg * 100) / 100;
    }
    return 90;
  }

  /**
   * Phase F6 (§21.6): Advance continuous DC motor shaft rotation proportional to duty & dir.
   */
  _stepMotorAnimations(now = performance.now()) {
    let anyActive = false;
    for (const hs of this.hwStateByNode.values()) {
      for (let i = 0; i < hs.motorAnimStates.length; i++) {
        const m = hs.motorAnimStates[i];
        if (m.dir !== 0 && m.duty > 0 && !m.brake) {
          const dtSec = m.lastTime > 0 ? Math.min(0.1, Math.max(0, (now - m.lastTime) / 1000)) : 0.016;
          m.lastTime = now;
          const radPerSec = (m.duty / 255) * (10 * Math.PI);
          m.angleRad += m.dir * radPerSec * dtSec;
          anyActive = true;
        } else {
          m.lastTime = now;
        }
      }
    }
    const firstNid = this.store?.getFirstNodeId?.() || "main";
    for (const node of this.instanceNodes.values()) {
      if (node.inst.type !== "motor" || !node.built?.setShaftAngleRad) continue;
      const slot = node.inst.slot || "";
      const idx = slot.startsWith("motors.") ? Number(slot.split(".")[1]) : -1;
      const hs = this._getNodeHwState(node.inst.node || firstNid);
      if (idx >= 0 && idx < hs.motorAnimStates.length) {
        node.built.setShaftAngleRad(hs.motorAnimStates[idx].angleRad);
      }
    }
    return anyActive;
  }

  /**
   * Phase F6 (§21.6): Smoothly interpolate stepper shaft angle over <= 150 ms.
   */
  _stepStepperAnimations(now = performance.now()) {
    let anyActive = false;
    for (const hs of this.hwStateByNode.values()) {
      for (let i = 0; i < hs.stepperAnimStates.length; i++) {
        const st = hs.stepperAnimStates[i];
        const diff = st.targetDeg - st.currentDeg;
        if (Math.abs(diff) > 0.01 && st.animDurationMs > 0) {
          const t = Math.min(1, Math.max(0, (now - st.animStartTime) / st.animDurationMs));
          if (t >= 1) {
            st.currentDeg = st.targetDeg;
          } else {
            const ease = 1 - Math.pow(1 - t, 3);
            st.currentDeg = st.animStartDeg + (st.targetDeg - st.animStartDeg) * ease;
            anyActive = true;
          }
        } else {
          st.currentDeg = st.targetDeg;
        }
      }
    }
    const firstNid = this.store?.getFirstNodeId?.() || "main";
    for (const node of this.instanceNodes.values()) {
      if (node.inst.type !== "stepper" || !node.built?.setStepperDeg) continue;
      const slot = node.inst.slot || "";
      const idx = slot.startsWith("steppers.") ? Number(slot.split(".")[1]) : -1;
      const hs = this._getNodeHwState(node.inst.node || firstNid);
      if (idx >= 0 && idx < hs.stepperAnimStates.length) {
        const st = hs.stepperAnimStates[idx];
        node.built.setStepperDeg(st.currentDeg, st.pos);
      }
    }
    return anyActive;
  }

  motorDeg(instId) {
    if (!instId) return 0;
    this._stepMotorAnimations(performance.now());
    const inst = this.store?.getInstance(instId);
    const slot = inst?.slot || "";
    const idx = slot.startsWith("motors.") ? Number(slot.split(".")[1]) : -1;
    const hs = this._getNodeHwState(inst?.node || this.store?.getFirstNodeId?.() || "main");
    if (idx >= 0 && idx < hs.motorAnimStates.length) {
      return Math.round(THREE.MathUtils.radToDeg(hs.motorAnimStates[idx].angleRad) * 100) / 100;
    }
    return 0;
  }

  stepperDeg(instId) {
    if (!instId) return 0;
    this._stepStepperAnimations(performance.now());
    const inst = this.store?.getInstance(instId);
    const slot = inst?.slot || "";
    const idx = slot.startsWith("steppers.") ? Number(slot.split(".")[1]) : -1;
    const hs = this._getNodeHwState(inst?.node || this.store?.getFirstNodeId?.() || "main");
    if (idx >= 0 && idx < hs.stepperAnimStates.length) {
      return Math.round(hs.stepperAnimStates[idx].currentDeg * 100) / 100;
    }
    return 0;
  }

  /**
   * Phase F4 (§19.6): World pose `{ pos: [x,y,z], quat: [x,y,z,w] }` in mm for inst / object / board.
   */
  worldPose(kind, id = null) {
    if (!this.scene) return null;
    this._stepPivotAnimations(performance.now());
    this._stepHornAnimations(performance.now());
    this.scene.updateMatrixWorld(true);

    let obj3d = null;
    if (kind === "board") {
      const nid = id || this.store?.getFirstNodeId?.() || "main";
      obj3d = this.boardNodes.get(nid)?.group || this.boardGroup;
    } else if (kind === "inst" && id) {
      obj3d = this.instanceNodes.get(id)?.root || null;
    } else if (kind === "object" && id) {
      obj3d = this.objectNodes.get(id)?.localSpaceGroup || this.objectNodes.get(id)?.root || null;
    }
    if (!obj3d) return null;

    const p = new THREE.Vector3();
    const q = new THREE.Quaternion();
    obj3d.getWorldPosition(p);
    obj3d.getWorldQuaternion(q);
    const r3 = (v) => Math.round(v * 1000) / 1000;
    const r4 = (v) => Math.round(v * 10000) / 10000;
    return {
      pos: [r3(p.x), r3(p.y), r3(p.z)],
      quat: [r4(q.x), r4(q.y), r4(q.z), r4(q.w)],
    };
  }

  _computeOnboardWs2812State(nodeId, prof, wiring, hs, onboardPin) {
    const off = { color: "#000000", on: false, brightness: 0 };
    if (!onboardPin) return off;
    const rawWs = wiring && typeof wiring === "object" ? wiring.ws2812 : undefined;
    if (rawWs === false) return off;
    let activePin = "";
    if (rawWs && typeof rawWs === "object" && rawWs.pin) {
      activePin = String(rawWs.pin).trim();
    } else if (prof?.wiring?.ws2812 && typeof prof.wiring.ws2812 === "object" && prof.wiring.ws2812.pin) {
      activePin = String(prof.wiring.ws2812.pin).trim();
    }
    if (!activePin || activePin.toUpperCase() !== String(onboardPin).trim().toUpperCase()) {
      return off;
    }
    const rawPixels = Array.isArray(hs?.ws2812?.pixels) ? hs.ws2812.pixels : [];
    const raw0 = rawPixels.length > 0 ? String(rawPixels[0] || "").trim().replace(/^#/, "") : "";
    const hex = /^[0-9a-f]{6}$/i.test(raw0) ? raw0.toLowerCase() : "000000";
    if (hex === "000000") return off;
    const r = parseInt(hex.slice(0, 2), 16);
    const g = parseInt(hex.slice(2, 4), 16);
    const b = parseInt(hex.slice(4, 6), 16);
    const brightness = Math.round((Math.max(r, g, b) / 255) * 1000) / 1000;
    return {
      color: `#${hex}`,
      on: true,
      brightness,
    };
  }

  _scheduleUartLedOff(nodeId, port, dir, delayMs = 105) {
    if (!this._uartLedTimers) this._uartLedTimers = new Map();
    const key = `${nodeId}:${port}:${dir}`;
    const prev = this._uartLedTimers.get(key);
    if (prev) clearTimeout(prev);
    const tid = setTimeout(() => {
      this._uartLedTimers.delete(key);
      if (this.mode === "3d" && this.renderer) {
        this._applyAllHardwareStates();
        this.requestRender();
      }
    }, Math.max(55, delayMs));
    this._uartLedTimers.set(key, tid);
  }

  _computeOnboardLedState(nodeId, prof, wiring, hs, bp) {
    const role = String(bp?.role || (bp?.pin ? "gpio" : "power")).toLowerCase();
    if (role === "power") {
      // §38.5 & §38.7: ON LED lights when board is powered on bench (USB by default), no Run required.
      return { role, on: true, brightness: 1 };
    }
    if (role === "uart_tx" || role === "uart_rx") {
      const port = String(bp?.uart || "UART0").toUpperCase();
      const rec = hs?.uartActivity?.[port];
      const now = performance.now();
      const active = Boolean(rec && (role === "uart_tx" ? rec.txUntil > now : rec.rxUntil > now));
      return { role, on: active, brightness: active ? 1 : 0 };
    }
    const rawLedPins = Array.isArray(wiring?.leds) ? wiring.leds : [];
    const ledPins = rawLedPins.length > 0 ? rawLedPins : (Array.isArray(prof?.wiring?.leds) ? prof.wiring.leds : []);
    const pin = bp?.pin || null;
    const pinUp = pin ? String(pin).trim().toUpperCase() : "";
    const idx = pinUp ? ledPins.findIndex((p) => String(p || "").trim().toUpperCase() === pinUp) : -1;
    const profLedPins = Array.isArray(prof?.wiring?.leds) ? prof.wiring.leds : [];
    const profIdx = pinUp ? profLedPins.findIndex((p) => String(p || "").trim().toUpperCase() === pinUp) : -1;
    const metaIdx = profIdx >= 0 ? profIdx : idx;
    const profileActiveLow = Boolean(
      bp?.activeLow ?? bp?.active_low ?? (metaIdx >= 0 && prof?.leds?.[metaIdx]?.active_low)
    );
    let b = 0;
    if (idx >= 0) {
      if (profileActiveLow) {
        b = hs.ledsSeen[idx] ? (hs.ledsRaw[idx] === 0 ? 1 : 0) : 0;
      } else {
        b = hs.leds[idx] || 0;
      }
    }
    return { role: "gpio", on: b > 0.05, brightness: b };
  }

  _applyAllHardwareStates() {
    if (!this.store) return;
    const firstNid = this.store.getFirstNodeId?.() || "main";

    // Update onboard LEDs, onboard WS2812 RGB LED & buttons per board node
    for (const bp of this.boardOnboardParts) {
      const nid = bp.nodeId || firstNid;
      const ns = this.store.isMultiMode?.() ? this.store.getNodeState(nid) : null;
      const wiring = (ns ? ns.vhal?.wiring : this.store.vhal?.wiring) || {};
      const prof = ns ? ns.profile : this.store.profile;
      const hs = this._getNodeHwState(nid);

      const btnPins = Array.isArray(wiring.buttons)
        ? wiring.buttons.map((b) => (typeof b === "object" && b !== null ? b.pin : b))
        : [];

      if (bp.kind === "ws2812" && bp.pin) {
        const st = this._computeOnboardWs2812State(nid, prof, wiring, hs, bp.pin);
        bp.color = st.color;
        bp.on = st.on;
        bp.brightness = st.brightness;
        if (st.on) {
          const rgbColor = new THREE.Color(st.color);
          const litColor = rgbColor.clone().lerp(new THREE.Color(0xffffff), 0.18);
          bp.mat.color.copy(litColor);
          bp.mat.emissive.copy(rgbColor);
          bp.mat.emissiveIntensity = 0.65 + st.brightness * 2.2;
        } else {
          bp.mat.color.setHex(0x334155);
          bp.mat.emissive.setHex(0x000000);
          bp.mat.emissiveIntensity = 0;
        }
      } else if (bp.kind === "led") {
        const st = this._computeOnboardLedState(nid, prof, wiring, hs, bp);
        bp.brightness = st.brightness;
        bp.on = st.on;
        bp.mat.emissiveIntensity = 0.05 + st.brightness * 2.5;
        const offC = bp.offColor || new THREE.Color(0x166534);
        const onC = (bp.baseColor || new THREE.Color(0x22c55e)).clone().lerp(new THREE.Color(0xffffff), 0.22);
        bp.mat.color.copy(offC).lerp(onC, st.brightness);
      } else if (bp.kind === "button" && bp.pin) {
        const idx = btnPins.indexOf(bp.pin);
        const pressed = idx >= 0 ? Boolean(hs.btns[idx]) : false;
        bp.mesh.position.y = pressed ? bp.baseY - 0.8 : bp.baseY;
      }
    }

    // Update placed instances using THEIR OWN node's hardware state!
    for (const node of this.instanceNodes.values()) {
      const { inst, built, partDef } = node;
      if (!built?.updateState) continue;
      const slot = inst.slot || "";
      const nid = inst.node || firstNid;
      const hs = this._getNodeHwState(nid);

      if (inst.type === "relay" || partDef?.active_level === 0) {
        const idx = slot.startsWith("leds.") ? Number(slot.split(".")[1]) : -1;
        const closed = idx >= 0 && hs.ledsSeen[idx] ? hs.ledsRaw[idx] === 0 : false;
        built.updateState({ closed });
      } else if (inst.type === "led") {
        const idx = slot.startsWith("leds.") ? Number(slot.split(".")[1]) : -1;
        built.updateState({ brightness: idx >= 0 ? hs.leds[idx] || 0 : 0 });
      } else if (partDef?.detect) {
        const idx = slot.startsWith("buttons.") ? Number(slot.split(".")[1]) : -1;
        built.updateState({ detected: idx >= 0 ? Boolean(hs.btns[idx]) : false });
      } else if (inst.type === "button") {
        const idx = slot.startsWith("buttons.") ? Number(slot.split(".")[1]) : -1;
        built.updateState({ pressed: idx >= 0 ? Boolean(hs.btns[idx]) : false });
      } else if (inst.type === "pot" || partDef?.analog) {
        const idx = slot.startsWith("adc.") ? Number(slot.split(".")[1]) : -1;
        built.updateState({ val: idx >= 0 ? hs.adcs[idx] || 0 : 0 });
      } else if (inst.type === "servo") {
        if (built.setHornDeg) {
          const st = this.hornStates.get(inst.id);
          built.setHornDeg(st ? st.currentDeg : 90);
        } else {
          const idx = slot.startsWith("servo.") ? Number(slot.split(".")[1]) : -1;
          built.updateState({ us: idx >= 0 ? hs.servos[idx] || 0 : 0 });
        }
      } else if (inst.type === "hx711") {
        const idx = slot.startsWith("hx711.") ? Number(slot.split(".")[1]) : -1;
        built.updateState({ mg: idx >= 0 ? hs.weightsMg[idx] || 0 : 0 });
      } else if (inst.type === "rgb") {
        built.updateState(hs.rgb);
      } else if (inst.type === "seg7") {
        built.updateState(hs.seg7);
      } else if (inst.type === "buzzer") {
        built.updateState(hs.tone);
      } else if (inst.type === "lm75") {
        built.updateState({ tempMc: hs.tempMc });
      } else if (inst.type === "ds3231" || inst.type === "ds1307") {
        const clockEl = document.getElementById("ds3231-clock");
        built.updateState({ clockText: clockEl?.textContent?.trim() || hs.rtcClock });
      } else if (inst.type === "oled" || inst.type === "lcd1602" || inst.type === "lcd2004") {
        built.updateState();
      } else if (inst.type === "motor") {
        const idx = slot.startsWith("motors.") ? Number(slot.split(".")[1]) : -1;
        const m = idx >= 0 && idx < 2 ? hs.motorAnimStates[idx] : { dir: 0, duty: 0, brake: false, angleRad: 0 };
        built.updateState(m);
      } else if (inst.type === "stepper") {
        const idx = slot.startsWith("steppers.") ? Number(slot.split(".")[1]) : -1;
        const s = idx >= 0 && idx < 2 ? hs.stepperAnimStates[idx] : { currentDeg: 0, pos: 0 };
        built.updateState({ deg: s.currentDeg, pos: s.pos });
      } else if (inst.type === "sr595") {
        const idx = slot.startsWith("sr595.") ? Number(slot.split(".")[1]) : -1;
        built.updateState({ q: idx >= 0 && idx < 2 ? hs.sr595[idx] || 0 : 0 });
      } else if (inst.type === "encoder") {
        const idx = slot.startsWith("encoders.") ? Number(slot.split(".")[1]) : -1;
        const enc = idx >= 0 && idx < 2 ? hs.encoders[idx] : { count: 0, sw: false };
        built.updateState(enc);
      } else if (inst.type === "keypad") {
        built.updateState({ heldKeys: hs.keypadHeldKeys });
      } else if (inst.type === "joystick") {
        const idx = slot.startsWith("joysticks.") ? Number(slot.split(".")[1]) : -1;
        const j = idx >= 0 && idx < 2 ? hs.joysticks[idx] : { x: 2048, y: 2048, sw: 0 };
        built.updateState(j);
      } else if (inst.type === "bme280") {
        built.updateState(hs.bme280 || { temp: 25000, hum: 50000, press: 101325 });
      } else if (inst.type === "bh1750") {
        built.updateState(hs.bh1750 || { lux: 100 });
      } else if (inst.type === "ads1115") {
        built.updateState(hs.ads1115 || { a0: 0, a1: 0, a2: 0, a3: 0 });
      } else if (inst.type === "ina219") {
        built.updateState(hs.ina219 || { bus_mv: 5000, current_ma: 0 });
      } else if (inst.type === "mcp23017") {
        built.updateState(hs.mcp || { portA: 0, portB: 0 });
      } else if (inst.type === "pca9685") {
        const mask = hs.pca?.activeMask || 0;
        let cnt = 0;
        for (let b = 0; b < 16; b++) if ((mask >> b) & 1) cnt += 1;
        built.updateState({ freq: hs.pca?.freq ?? 50, activeMask: mask, activeCount: cnt });
      } else if (inst.type === "ds18b20") {
        const sensors = Math.max(1, Math.min(4, Math.round(Number(this.store?.getInstancePropValue?.(inst, "sensors")) || 1)));
        const activeNid = this.store?.isMultiMode?.() ? this.store.getActiveNodeId?.() : "main";
        const isActiveNode = !this.store?.isMultiMode?.() || nid === activeNid;
        const src = isActiveNode && this.board?.getDs18b20State ? this.board.getDs18b20State() : hs.ds18b20;
        built.updateState({
          sensors,
          selectedId: src?.selectedId ?? 0,
          temps: src?.temps || [25000],
        });
      } else if (inst.type === "ws2812") {
        const pixels = this.ws2812Pixels(inst.id) || [];
        const unsupported = Boolean(this._unsupportedInstIds?.has(inst.id));
        built.updateState({ pixels, unsupported });
      } else if (inst.type === "max7219") {
        const mods = this._normalizedMax7219Mods(inst.id) || [];
        const unsupported = Boolean(this._unsupportedInstIds?.has(inst.id));
        built.updateState({ mods, unsupported });
      } else if (inst.type === "mcp3008") {
        built.updateState(hs.mcp3008 || { ch0: 0, ch1: 0, ch2: 0, ch3: 0, ch4: 0, ch5: 0, ch6: 0, ch7: 0 });
      }
    }
  }

  /* ======================================================================= */
  /* Mandatory Test Hook: window.__vhalScene3d (§17.8)                       */
  /* ======================================================================= */

  _projectWorldPoint(worldPos, expectedHitMatcher) {
    if (!this.renderer || !this.camera || this.mode !== "3d" || !worldPos) {
      return { x: 0, y: 0, visible: false };
    }
    const rect = this.canvas.getBoundingClientRect();
    if (!rect.width || !rect.height) {
      return { x: 0, y: 0, visible: false };
    }

    this.scene.updateMatrixWorld(true);
    this.camera.updateMatrixWorld(true);

    const ndc = worldPos.clone().project(this.camera);
    const x = rect.left + (ndc.x * 0.5 + 0.5) * rect.width;
    const y = rect.top + (-ndc.y * 0.5 + 0.5) * rect.height;

    const inCanvas =
      ndc.z >= -1 &&
      ndc.z <= 1 &&
      x >= rect.left + 2 &&
      x <= rect.right - 2 &&
      y >= rect.top + 2 &&
      y <= rect.bottom - 2 &&
      x >= 0 &&
      x <= window.innerWidth &&
      y >= 0 &&
      y <= window.innerHeight &&
      !this._isPointCoveredByRightDrawer(x, y);

    if (!inCanvas) {
      return { x: Math.round(x * 10) / 10, y: Math.round(y * 10) / 10, visible: false };
    }

    // Verify real click at (x, y) AND its integer client pixel (Math.round(x), Math.round(y))
    // actually hit the target (browser PointerEvents use integer clientX/clientY).
    let visible = true;
    if (typeof expectedHitMatcher === "function") {
      const hit = this._pickAtClient(x, y);
      const rx = Math.round(x);
      const ry = Math.round(y);
      const hitRounded = rx === x && ry === y ? hit : this._pickAtClient(rx, ry);
      visible = Boolean(
        hit && expectedHitMatcher(hit.object.userData) && hitRounded && expectedHitMatcher(hitRounded.object.userData)
      );
    }

    return {
      x: Math.round(x * 10) / 10,
      y: Math.round(y * 10) / 10,
      visible,
    };
  }

  screenPos(target) {
    if (!target || typeof target !== "object" || this.mode !== "3d" || !this.renderer) {
      return { x: 0, y: 0, visible: false };
    }
    this.scene.updateMatrixWorld(true);

    // 0. { inst, badge: true } -> electrical badge sprite center on instance (Phase H1 §26.6)
    if (typeof target.inst === "string" && target.badge) {
      const node = this.instanceNodes.get(target.inst);
      if (!node?.elecBadge?.sprite || !node.elecBadge.sprite.visible) {
        return { x: 0, y: 0, visible: false, level: null };
      }
      const wp = new THREE.Vector3();
      node.elecBadge.sprite.getWorldPosition(wp);
      const proj = this._projectWorldPoint(wp, null);
      return { ...proj, level: node.elecBadge.level };
    }

    // 0b. { node?, pin, badge: true } -> electrical badge sprite on board pin (Phase H1 §26.6)
    if (typeof target.pin === "string" && target.badge) {
      const nid = target.node || this.store?.getFirstNodeId?.() || "main";
      const rec = this.pinBadgeSprites.get(`${nid}:${target.pin}`);
      if (!rec?.sprite || !rec.sprite.visible) {
        return { x: 0, y: 0, visible: false, level: null };
      }
      const wp = new THREE.Vector3();
      rec.sprite.getWorldPosition(wp);
      const proj = this._projectWorldPoint(wp, null);
      return { ...proj, level: rec.level };
    }

    // 0c. { node?, radio: true } -> ESP-NOW radio wave icon on board (Phase G4a §27.5)
    if (target.radio) {
      const nid = target.node || this.store?.getFirstNodeId?.() || "main";
      const rec = this.radioBadgeSprites.get(nid);
      if (!rec?.sprite || !rec.sprite.visible) {
        return { x: 0, y: 0, visible: false, on: false };
      }
      const wp = new THREE.Vector3();
      rec.sprite.getWorldPosition(wp);
      const proj = this._projectWorldPoint(wp, null);
      return { ...proj, on: Boolean(rec.on) };
    }

    // 0d. { node?, wifi: true } -> Wi-Fi status icon on board (Phase G4b §28.5)
    if (target.wifi) {
      const nid = target.node || this.store?.getFirstNodeId?.() || "main";
      const rec = this.wifiBadgeSprites.get(nid);
      if (!rec?.sprite || !rec.sprite.visible) {
        return { x: 0, y: 0, visible: false, state: null };
      }
      const wp = new THREE.Vector3();
      rec.sprite.getWorldPosition(wp);
      const proj = this._projectWorldPoint(wp, null);
      return { ...proj, state: rec.state || null };
    }

    // 0e. { node?, configBadge: true } -> Pin/Clock config badge on board (Phase H2 §29.5)
    if (target.configBadge) {
      const nid = target.node || this.store?.getFirstNodeId?.() || "main";
      const rec = this.configBadgeSprites.get(nid);
      if (!rec?.sprite || !rec.sprite.visible) {
        return { x: 0, y: 0, visible: false, level: null, count: 0 };
      }
      const wp = new THREE.Vector3();
      rec.sprite.getWorldPosition(wp);
      const proj = this._projectWorldPoint(wp, null);
      return { ...proj, level: rec.level || null, count: rec.count || 0 };
    }

    // 1. { node, pin } (Phase G1 §23.6) OR { board: "PA5", node?: "main", index?: 0 }
    if (typeof target.pin === "string" || typeof target.board === "string") {
      const pinName = typeof target.pin === "string" ? target.pin : target.board;
      const nid = target.node || this.store?.getFirstNodeId?.() || "main";
      const bNode = this.boardNodes.get(nid);
      const map = bNode ? bNode.pinListByName : this.boardPinListByName;
      const prof = bNode?.profile || this.store?.getNodeProfile?.(nid) || this.store?.profile || null;
      let list = map.get(pinName);
      if ((!list || list.length === 0) && pinName) {
        const alt = this._resolveUart0Alias(pinName, prof, false);
        if (alt) list = map.get(alt);
      }
      if (!list || list.length === 0) return { x: 0, y: 0, visible: false };
      const idx = Number.isInteger(target.index) ? target.index : 0;
      const entry = list[idx];
      if (!entry) return { x: 0, y: 0, visible: false };
      const wp = new THREE.Vector3();
      entry.hitMesh.getWorldPosition(wp);
      return this._projectWorldPoint(
        wp,
        (d) => d?.hitKind === "boardPin" && d.entry === entry
      );
    }

    // 2b. { link: linkId } -> inter-board link cable midpoint (§24.5)
    if (typeof target.link === "string") {
      const ln = this.linkNodes.get(target.link);
      if (!ln || !ln.curve) return { x: 0, y: 0, visible: false };
      let fallbackRes = { x: 0, y: 0, visible: false };
      for (const t of [0.5, 0.42, 0.58, 0.35, 0.65, 0.28, 0.72]) {
        const pt = ln.curve.getPoint(t);
        const res = this._projectWorldPoint(
          pt,
          (d) => (d?.hitKind === "boardLink" || d?.hitKind === "linkVia") && d.linkId === target.link
        );
        if (t === 0.5) fallbackRes = res;
        if (res.visible) return res;
      }
      return fallbackRes;
    }

    // 2. { wire: [instId, role] }
    if (Array.isArray(target.wire) && target.wire.length >= 2) {
      const [instId, role] = target.wire;
      const wn = this.wireNodes.get(`${instId}:${role}`);
      if (!wn || !wn.curve) return { x: 0, y: 0, visible: false };
      let fallbackRes = { x: 0, y: 0, visible: false };
      for (const t of [0.5, 0.42, 0.58, 0.35, 0.65, 0.28, 0.72]) {
        const pt = wn.curve.getPoint(t);
        const res = this._projectWorldPoint(
          pt,
          (d) => d?.hitKind === "wire" && d.instId === instId && d.role === role
        );
        if (t === 0.5) fallbackRes = res;
        if (res.visible) return res;
      }
      return fallbackRes;
    }

    // 3. { inst, role } -> instance pin (case-insensitive alias e.g. role: "canh" or "CANH")
    if (typeof target.inst === "string" && typeof target.role === "string") {
      const node = this.instanceNodes.get(target.inst);
      const pObj = node?.pinMeshes.get(target.role) || node?.pinMeshes.get(target.role.toLowerCase());
      if (!pObj) return { x: 0, y: 0, visible: false };
      const wp = new THREE.Vector3();
      pObj.hitMesh.getWorldPosition(wp);
      return this._projectWorldPoint(
        wp,
        (d) => d?.hitKind === "instPin" && d.instId === target.inst && (d.role === target.role || String(d.role).toLowerCase() === target.role.toLowerCase())
      );
    }

    // 3b. { inst, key } -> keypad 3D key cap center (§21.6)
    if (typeof target.inst === "string" && typeof target.key === "string") {
      const node = this.instanceNodes.get(target.inst);
      const kEntry = node?.built?.keyMeshes?.get(target.key.toUpperCase());
      if (!kEntry?.mesh) return { x: 0, y: 0, visible: false };
      const wp = new THREE.Vector3();
      kEntry.mesh.getWorldPosition(wp);
      wp.y += 0.9;
      return this._projectWorldPoint(
        wp,
        (d) => d?.hitKind === "instSubInteract" && d.subKind === "keypadKey" && d.instId === target.inst && d.key === target.key.toUpperCase()
      );
    }

    // 3c. { inst, knob: true } -> encoder 3D rotary knob center (§21.6)
    if (typeof target.inst === "string" && target.knob) {
      const node = this.instanceNodes.get(target.inst);
      const kHit = node?.built?.knobHitMesh;
      if (!kHit) return { x: 0, y: 0, visible: false };
      const wp = new THREE.Vector3();
      kHit.getWorldPosition(wp);
      return this._projectWorldPoint(
        wp,
        (d) => d?.hitKind === "instSubInteract" && d.subKind === "encoderKnob" && d.instId === target.inst
      );
    }

    // 3d. { inst, part: "stick" | "lever" | "sensor" | "base" } -> Phase P1 sub-part hit point (§31.7)
    if (typeof target.inst === "string" && typeof target.part === "string") {
      const node = this.instanceNodes.get(target.inst);
      if (!node) return { x: 0, y: 0, visible: false };
      const pName = String(target.part).toLowerCase();
      if (pName === "base") {
        const bw = Number(node.built?.size?.[0]) || 24;
        const bd = Number(node.built?.size?.[2]) || 14;
        const matchBody = (d) => d?.hitKind === "instBody" && d.instId === target.inst;
        const baseOffsets = [
          [bw * 0.28, 1.5, bd * 0.34],
          [bw * 0.28, 1.5, -bd * 0.34],
          [-bw * 0.34, 1.5, bd * 0.34],
          [-bw * 0.34, 1.5, -bd * 0.34],
          [bw * 0.22, 2.5, 0],
          [0, 1.5, bd * 0.36],
          [0, 1.5, -bd * 0.36],
          [0, 2.0, 0],
        ];
        let fallback = null;
        for (const [ox, oy, oz] of baseOffsets) {
          const wp = new THREE.Vector3(ox, oy, oz).applyMatrix4(node.root.matrixWorld);
          const res = this._projectWorldPoint(wp, matchBody);
          if (!fallback) fallback = { ...this._projectWorldPoint(wp, null), visible: false };
          if (res.visible) return res;
        }
        return fallback || { x: 0, y: 0, visible: false };
      }
      const anchorMesh = node.built?.partAnchors?.[pName] || null;
      if (!anchorMesh) return { x: 0, y: 0, visible: false };
      this.scene?.updateMatrixWorld?.(true);
      const matchSub = (d) =>
        d?.hitKind === "instSubInteract" && d.instId === target.inst && (!d.partName || d.partName === pName);
      const centerWp = new THREE.Vector3();
      anchorMesh.getWorldPosition(centerWp);
      const centerRes = this._projectWorldPoint(centerWp, matchSub);
      if (centerRes.visible) return centerRes;

      if (anchorMesh.geometry) {
        if (!anchorMesh.geometry.boundingBox) anchorMesh.geometry.computeBoundingBox();
        const bb = anchorMesh.geometry.boundingBox;
        if (bb && !bb.isEmpty()) {
          const c = new THREE.Vector3();
          const sz = new THREE.Vector3();
          bb.getCenter(c);
          bb.getSize(sz);
          const hx = sz.x * 0.34;
          const hy = sz.y * 0.34;
          const hz = sz.z * 0.34;
          const sampleOffsets = [
            [0, hy, 0],
            [0, -hy * 0.5, 0],
            [hx, 0, 0],
            [-hx, 0, 0],
            [0, 0, hz],
            [0, 0, -hz],
            [hx, hy, 0],
            [-hx, hy, 0],
            [0, hy, hz],
            [0, hy, -hz],
            [hx, 0, hz],
            [-hx, 0, -hz],
            [hx, 0, -hz],
            [-hx, 0, hz],
          ];
          for (const [ox, oy, oz] of sampleOffsets) {
            const wp = new THREE.Vector3(c.x + ox, c.y + oy, c.z + oz).applyMatrix4(anchorMesh.matrixWorld);
            const res = this._projectWorldPoint(wp, matchSub);
            if (res.visible) return res;
          }
        }
      }
      return centerRes;
    }

    // 4. { inst } -> instance body center (sample offsets if a wire/badge/pin crosses dead center)
    if (typeof target.inst === "string") {
      const node = this.instanceNodes.get(target.inst);
      if (!node) return { x: 0, y: 0, visible: false };
      const matchInst = (d) =>
        (d?.hitKind === "instBody" || d?.hitKind === "instSubInteract") && d.instId === target.inst;
      const bw = Number(node.built?.size?.[0]) || 10;
      const bh = Number(node.built?.size?.[1]) || 6;
      const bd = Number(node.built?.size?.[2]) || 10;
      const hitY = Math.max(bh, 6) * 0.65;
      const offsets = [
        [0, hitY, 0],
        [0, hitY, -bd * 0.26],
        [-bw * 0.26, hitY, 0],
        [bw * 0.26, hitY, 0],
        [0, hitY, bd * 0.26],
        [-bw * 0.28, hitY, -bd * 0.24],
        [bw * 0.28, hitY, -bd * 0.24],
        [-bw * 0.28, hitY, bd * 0.24],
        [bw * 0.28, hitY, bd * 0.24],
        [bw * 0.38, hitY, -bd * 0.32],
        [-bw * 0.38, hitY, -bd * 0.32],
        [bw * 0.38, hitY, 0],
        [-bw * 0.38, hitY, 0],
        [0, hitY, -bd * 0.38],
        [bw * 0.38, 1.5, -bd * 0.34],
        [-bw * 0.38, 1.5, -bd * 0.34],
      ];
      let fallback = null;
      for (const [ox, oy, oz] of offsets) {
        const wp = new THREE.Vector3(ox, oy, oz).applyMatrix4(node.root.matrixWorld);
        const res = this._projectWorldPoint(wp, matchInst);
        if (!fallback) fallback = { ...this._projectWorldPoint(wp, null), visible: false };
        if (res.visible) return res;
      }
      return fallback || { x: 0, y: 0, visible: false };
    }

    // 5. { mount: [objId, mountName] } -> mount node world center
    if (Array.isArray(target.mount) && target.mount.length >= 2) {
      const [objId, mountName] = target.mount;
      const oNode = this.objectNodes.get(objId);
      const mNode = oNode?.mountNodes.get(String(mountName || "").toLowerCase());
      if (!mNode) return { x: 0, y: 0, visible: false };
      const wp = new THREE.Vector3();
      mNode.getWorldPosition(wp);
      return this._projectWorldPoint(wp, null);
    }

    // 5b. { horn: instId } -> servo horn attachment shaft world center (§19.6)
    if (typeof target.horn === "string") {
      const node = this.instanceNodes.get(target.horn);
      const hNode = node?.built?.hornMountNode;
      if (!hNode) return { x: 0, y: 0, visible: false };
      const wp = new THREE.Vector3();
      hNode.getWorldPosition(wp);
      return this._projectWorldPoint(wp, null);
    }

    // 6a. { object: objId, local: [x, y, z] } -> point in object localSpaceGroup coordinates (§19.6)
    if (typeof target.object === "string" && Array.isArray(target.local) && target.local.length >= 3) {
      const oNode = this.objectNodes.get(target.object);
      if (!oNode?.localSpaceGroup) return { x: 0, y: 0, visible: false };
      const wp = new THREE.Vector3(
        Number(target.local[0]) || 0,
        Number(target.local[1]) || 0,
        Number(target.local[2]) || 0
      ).applyMatrix4(oNode.localSpaceGroup.matrixWorld);
      const baseRes = this._projectWorldPoint(wp, null);
      if (!baseRes.visible || this.shellTransparent) return baseRes;
      // Check whether ray to (x, y) is occluded before reaching wp
      const ndc = this._pointerToNdc(baseRes.x, baseRes.y);
      if (ndc && this.objectSolidMeshes.length > 0) {
        this._raycaster.setFromCamera(new THREE.Vector2(ndc.x, ndc.y), this.camera);
        const camDist = this.camera.position.distanceTo(wp);
        const hits = this._raycaster.intersectObjects(this.objectSolidMeshes, false);
        if (hits.length > 0 && hits[0].distance < camDist - 4.0) {
          return { ...baseRes, visible: false };
        }
      }
      return baseRes;
    }

    // 6b. { object: objId } -> object world center
    if (typeof target.object === "string") {
      const oNode = this.objectNodes.get(target.object);
      if (!oNode) return { x: 0, y: 0, visible: false };
      const centerLocal = new THREE.Vector3(0, (oNode.built.size[1] || 20) * 0.5, 0);
      const wp = centerLocal.applyMatrix4(oNode.localSpaceGroup.matrixWorld);
      return this._projectWorldPoint(wp, (d) => d?.hitKind === "object" && d.objId === target.object);
    }

    // 7. { boardBody: true, node?: ... } or { board: true, node?: ... } or { node: "..." } -> board PCB center (unoccluded)
    if (target.boardBody || target.board || typeof target.node === "string") {
      const nid = typeof target.node === "string" ? target.node : this.store?.getFirstNodeId?.() || "main";
      const bNode = this.boardNodes.get(nid);
      const grp = bNode?.group || this.boardGroup;
      if (!grp) return { x: 0, y: 0, visible: false };
      const layout = getBoardLayout(bNode?.profile || this.store?.profile);
      const W = Number(layout?.size?.[0]) || 40;
      const H = Number(layout?.size?.[1]) || 60;
      const T = Number(layout?.thickness) || 1.6;
      const matchBoard = (d) => d?.hitKind === "boardBody" && (!d.nodeId || d.nodeId === nid);
      const offsets = [
        [0, 0],
        [0, H * 0.22],
        [0, -H * 0.22],
        [0, H * 0.36],
        [0, -H * 0.36],
        [W * 0.22, 0],
        [-W * 0.22, 0],
        [W * 0.22, H * 0.22],
        [-W * 0.22, -H * 0.22],
      ];
      let fallback = null;
      for (const [ox, oz] of offsets) {
        const wp = new THREE.Vector3(ox, T * 0.6, oz).applyMatrix4(grp.matrixWorld);
        const res = this._projectWorldPoint(wp, matchBoard);
        if (!fallback) fallback = { ...this._projectWorldPoint(wp, null), visible: false };
        if (res.visible) return res;
      }
      return fallback || { x: 0, y: 0, visible: false };
    }

    return { x: 0, y: 0, visible: false };
  }

  joystickPose(instId) {
    const node = this.instanceNodes.get(instId);
    if (node?.built?.getJoystickPose) {
      return node.built.getJoystickPose();
    }
    const inst = this.store?.getInstance?.(instId);
    if (inst?.slot && inst.slot.startsWith("joysticks.")) {
      const idx = Number(inst.slot.split(".")[1]);
      const nid = inst.node || this.store?.getFirstNodeId?.() || "main";
      const hs = this._getNodeHwState(nid);
      const j = idx >= 0 && idx < 2 ? hs.joysticks[idx] : { x: 2048, y: 2048, sw: 0 };
      const nx = (j.x - 2048) / 2048;
      const ny = (j.y - 2048) / 2048;
      return {
        x: j.x,
        y: j.y,
        sw: j.sw ? 1 : 0,
        tiltXDeg: Math.round(-ny * 28 * 100) / 100,
        tiltZDeg: Math.round(-nx * 28 * 100) / 100,
      };
    }
    return { x: 2048, y: 2048, sw: 0, tiltXDeg: 0, tiltZDeg: 0 };
  }

  tiltDeg(instId) {
    const node = this.instanceNodes.get(instId);
    if (node?.built?.getTiltDeg) {
      return node.built.getTiltDeg();
    }
    const inst = this.store?.getInstance?.(instId);
    if (inst?.type === "tilt" && inst.slot?.startsWith("buttons.")) {
      const idx = Number(inst.slot.split(".")[1]);
      const nid = inst.node || this.store?.getFirstNodeId?.() || "main";
      const hs = this._getNodeHwState(nid);
      return idx >= 0 && hs.btns[idx] ? 45 : 0;
    }
    return 0;
  }

  ws2812Pixels(instId) {
    if (!instId || !this.store) return null;
    const inst = this.store.getInstance(instId);
    if (!inst || inst.type !== "ws2812") return null;
    const count = Math.max(1, Math.min(64, Math.round(Number(this.store.getInstancePropValue(inst, "count")) || 8)));
    const nid = inst.node || this.store.getFirstNodeId?.() || "main";
    const activeNid = this.store.isMultiMode?.() ? this.store.getActiveNodeId?.() : "main";
    const isActiveNode = !this.store.isMultiMode?.() || nid === activeNid;
    const hs = this._getNodeHwState(nid);
    const rawArr =
      isActiveNode && Array.isArray(this.board?.ws2812Pixels)
        ? this.board.ws2812Pixels
        : Array.isArray(hs.ws2812?.pixels)
        ? hs.ws2812.pixels
        : [];
    const out = new Array(count);
    for (let i = 0; i < count; i++) {
      const tok = i < rawArr.length ? String(rawArr[i] || "").trim().replace(/^#/, "") : "";
      out[i] = /^[0-9a-fA-F]{6}$/.test(tok) ? tok.toLowerCase() : "000000";
    }
    return out;
  }

  _normalizedMax7219Mods(instId) {
    if (!instId || !this.store) return null;
    const inst = this.store.getInstance(instId);
    if (!inst || inst.type !== "max7219") return null;
    const count = Math.max(1, Math.min(4, Math.round(Number(this.store.getInstancePropValue(inst, "count")) || 1)));
    const nid = inst.node || this.store.getFirstNodeId?.() || "main";
    const hs = this._getNodeHwState(nid);
    const rawMods = Array.isArray(hs.max7219?.mods) ? hs.max7219.mods : [];
    const out = new Array(count);
    for (let i = 0; i < count; i++) {
      const m = rawMods[i];
      const rawRows = typeof m?.rows === "string" ? m.rows.trim().toLowerCase() : "";
      const rows = /^[0-9a-f]{16}$/.test(rawRows) ? rawRows : "0000000000000000";
      const rawInt = Number(m?.intensity);
      const intensity = Number.isInteger(rawInt) && rawInt >= 0 && rawInt <= 15 ? rawInt : 0;
      out[i] = { rows, intensity };
    }
    return out;
  }

  /**
   * Phase P4.0 (§42.8): Return MAX7219 rows hex array (length = count, default "0000000000000000"),
   * or null if instId is invalid / not a max7219 instance. Consistent across 2D and 3D modes.
   */
  matrixRows(instId) {
    const mods = this._normalizedMax7219Mods(instId);
    if (!mods) return null;
    return mods.map((m) => m.rows);
  }

  partVisualState(instId) {
    const inst = this.store?.getInstance?.(instId);
    if (inst?.type === "ws2812") {
      const pixels = this.ws2812Pixels(instId) || [];
      const count = pixels.length;
      let litCount = 0;
      for (const hex of pixels) {
        if (hex && hex !== "000000") litCount++;
      }
      return { active: litCount > 0, litCount, count };
    }
    if (inst?.type === "max7219") {
      const rows = this.matrixRows(instId) || [];
      let litCount = 0;
      for (const rh of rows) {
        for (let r = 0; r < 8; r++) {
          let b = parseInt(rh.slice(r * 2, r * 2 + 2), 16) || 0;
          while (b) {
            litCount += b & 1;
            b >>= 1;
          }
        }
      }
      return { active: litCount > 0, litCount, count: rows.length };
    }
    const node = this.instanceNodes.get(instId);
    if (this.mode === "3d" && node?.built?.getVisualState) {
      return node.built.getVisualState();
    }
    if (!inst) return { active: false };
    const nid = inst.node || this.store?.getFirstNodeId?.() || "main";
    const hs = this._getNodeHwState(nid);
    const slot = inst.slot || "";
    if (slot.startsWith("buttons.")) {
      const idx = Number(slot.split(".")[1]);
      return { active: idx >= 0 ? Boolean(hs.btns[idx]) : false };
    }
    if (slot.startsWith("leds.")) {
      const idx = Number(slot.split(".")[1]);
      const brightness = idx >= 0 ? hs.leds[idx] || 0 : 0;
      return { active: brightness > 0, brightness };
    }
    if (slot.startsWith("joysticks.")) {
      const idx = Number(slot.split(".")[1]);
      const j = idx >= 0 && idx < 2 ? hs.joysticks[idx] : { x: 2048, y: 2048, sw: 0 };
      return { active: Boolean(j.sw || Math.abs(j.x - 2048) > 64 || Math.abs(j.y - 2048) > 64) };
    }
    return { active: false };
  }

  /**
   * Phase P2a (§32.7): Return currently configured sensor values for an instance ID.
   */
  sensorValues(instId) {
    if (!instId || !this.store) return null;
    const inst = this.store.getInstance(instId);
    if (!inst) return null;
    const nid = inst.node || this.store.getFirstNodeId?.() || "main";
    const activeNid = this.store.isMultiMode?.() ? this.store.getActiveNodeId?.() : "main";
    const isActiveNode = !this.store.isMultiMode?.() || nid === activeNid;
    const hs = this._getNodeHwState(nid);

    if (inst.type === "bme280") {
      const src = isActiveNode && this.board?.bme280State ? this.board.bme280State : hs.bme280;
      const temp = Number.isFinite(Number(src?.temp)) ? Math.round(Number(src.temp)) : 25000;
      const hum = Number.isFinite(Number(src?.hum)) ? Math.round(Number(src.hum)) : 50000;
      const press = Number.isFinite(Number(src?.press)) ? Math.round(Number(src.press)) : 101325;
      return {
        temp,
        hum,
        press,
        tempC: temp / 1000,
        humPct: hum / 1000,
        pressHpa: press / 100,
      };
    }
    if (inst.type === "bh1750") {
      const raw = isActiveNode && this.board?.bh1750Lux !== undefined ? this.board.bh1750Lux : hs.bh1750?.lux;
      const lux = Number.isFinite(Number(raw)) ? Math.round(Number(raw)) : 100;
      return { lux };
    }
    if (inst.type === "ads1115") {
      const src = isActiveNode && this.board?.ads1115State ? this.board.ads1115State : hs.ads1115;
      return {
        a0: Number.isFinite(Number(src?.a0)) ? Math.round(Number(src.a0)) : 0,
        a1: Number.isFinite(Number(src?.a1)) ? Math.round(Number(src.a1)) : 0,
        a2: Number.isFinite(Number(src?.a2)) ? Math.round(Number(src.a2)) : 0,
        a3: Number.isFinite(Number(src?.a3)) ? Math.round(Number(src.a3)) : 0,
      };
    }
    if (inst.type === "mcp3008") {
      const src = hs.mcp3008 || {};
      const out = {};
      for (let ch = 0; ch < 8; ch++) {
        const k = `ch${ch}`;
        out[k] = Number.isFinite(Number(src[k])) ? Math.round(Number(src[k])) : 0;
      }
      return out;
    }
    if (inst.type === "ina219") {
      const src = isActiveNode && this.board?.ina219State ? this.board.ina219State : hs.ina219;
      const bus_mv = Number.isFinite(Number(src?.bus_mv)) ? Math.round(Number(src.bus_mv)) : 5000;
      const current_ma = Number.isFinite(Number(src?.current_ma)) ? Math.round(Number(src.current_ma)) : 0;
      return {
        bus_mv,
        current_ma,
        power_mw: Math.round((bus_mv * Math.abs(current_ma)) / 1000),
      };
    }
    if (inst.type === "ds18b20") {
      const sensors = Math.max(1, Math.min(4, Math.round(Number(this.store.getInstancePropValue(inst, "sensors")) || 1)));
      const src = isActiveNode && this.board?.getDs18b20State ? this.board.getDs18b20State() : hs.ds18b20;
      const temps = [];
      const tempsC = [];
      const roms = [];
      for (let i = 0; i < sensors; i++) {
        const mc = Number.isFinite(Number(src?.temps?.[i])) ? Math.round(Number(src.temps[i])) : 25000;
        temps.push(mc);
        tempsC.push(Number((mc / 1000).toFixed(1)));
        const romLbl =
          typeof src?.roms?.[i] === "string" && src.roms[i]
            ? src.roms[i]
            : typeof window.VhalDs18b20Rom === "function"
            ? window.VhalDs18b20Rom(i).label
            : `28-${(i + 1).toString(16).padStart(12, "0")}`;
        roms.push(romLbl);
      }
      const selectedId = Math.max(0, Math.min(sensors - 1, Math.round(Number(src?.selectedId) || 0)));
      return { temps, tempsC, roms, sensors, selectedId };
    }
    if (inst.type === "lm75") {
      const temp = isActiveNode && this.board?.tempMc !== undefined ? this.board.tempMc : hs.tempMc;
      return { temp, tempC: temp / 1000 };
    }
    if (inst.type === "dht") {
      const temp = this.board?.dhtTempMc ?? 25000;
      const hum = this.board?.dhtHumMpct ?? 60000;
      return { temp, hum, tempC: temp / 1000, humPct: hum / 1000 };
    }
    if (inst.type === "hcsr04") {
      const mm = this.board?.distanceNone ? 0 : (this.board?.distanceMm ?? 1000);
      return { mm };
    }
    return null;
  }

  boardModelId(nodeId) {
    if (!this.store) return null;
    let prof = null;
    if (this.store.isMultiMode?.()) {
      const nid = nodeId || this.store.selectedBoardNodeId || this.store.getActiveNodeId?.();
      prof = nid ? this.store.getNodeState?.(nid)?.profile || null : null;
    } else {
      if (nodeId && nodeId !== "main") return null;
      prof = this.store.profile || null;
    }
    return prof?.layout?.model ?? null;
  }

  onboardLeds(nodeId) {
    if (!this.store) return [];
    const isMulti = Boolean(this.store.isMultiMode?.());
    const nid = nodeId || (isMulti ? this.store.selectedBoardNodeId || this.store.getActiveNodeId?.() : "main");
    if (!nid) return [];
    const ns = isMulti ? this.store.getNodeState?.(nid) : null;
    const prof = isMulti ? ns?.profile : this.store.profile;
    if (!prof) return [];
    const wiring = (ns ? ns.vhal?.wiring : this.store.vhal?.wiring) || {};
    const hs = this._getNodeHwState(nid);

    const builtNode = this.boardNodes.get(nid);
    const use3dBuilt = this.mode === "3d" && builtNode && builtNode.profile?.id === prof.id;
    const builtLeds = use3dBuilt
      ? this.boardOnboardParts.filter((bp) => (bp.kind === "led" || bp.kind === "ws2812") && (bp.nodeId || "main") === nid)
      : [];
    if (builtLeds.length > 0) {
      return builtLeds.map((bp) => {
        if (bp.kind === "ws2812") {
          const st = this._computeOnboardWs2812State(nid, prof, wiring, hs, bp.pin);
          return {
            name: bp.name || "RGB",
            pin: bp.pin,
            color: st.color,
            on: st.on,
            brightness: st.brightness,
            kind: "ws2812",
          };
        }
        const st = this._computeOnboardLedState(nid, prof, wiring, hs, bp);
        return {
          name: bp.name,
          pin: bp.pin || null,
          role: st.role,
          color: bp.color || "#22c55e",
          on: st.on,
          brightness: st.brightness,
        };
      });
    }

    // Fallback when called in 2D mode (or before 3D board meshes are rebuilt for this board)
    const parts = Array.isArray(prof.layout?.parts) ? prof.layout.parts : [];
    const out = [];
    for (const bp of parts) {
      const nameUpper = String(bp.name || "").toUpperCase();
      const kind = String(bp.kind || "").toLowerCase();
      if (kind === "ws2812" && bp.pin) {
        const st = this._computeOnboardWs2812State(nid, prof, wiring, hs, bp.pin);
        out.push({
          name: bp.name || "RGB",
          pin: bp.pin,
          color: st.color,
          on: st.on,
          brightness: st.brightness,
          kind: "ws2812",
        });
        continue;
      }
      const isLed =
        kind === "led" ||
        (!kind &&
          ((/^LD\d+$/.test(nameUpper) && Boolean(bp.pin)) ||
            nameUpper === "LD2" ||
            nameUpper === "LED" ||
            nameUpper.startsWith("LED_") ||
            nameUpper.startsWith("LED ") ||
            (nameUpper.startsWith("PC13") && Boolean(bp.pin))));
      if (!isLed) continue;
      if (!bp.pin && !bp.role && kind !== "led") continue;
      const color =
        typeof bp.color === "string" && /^#[0-9a-f]{6}$/i.test(bp.color.trim())
          ? bp.color.trim().toLowerCase()
          : "#22c55e";
      const st = this._computeOnboardLedState(nid, prof, wiring, hs, bp);
      out.push({
        name: bp.name,
        pin: bp.pin || null,
        role: st.role,
        color,
        on: st.on,
        brightness: st.brightness,
      });
    }
    return out;
  }

  _publishHook() {
    const self = this;
    window.__vhalScene3d = {
      get ready() {
        return self.ready;
      },
      get mode() {
        return self.mode;
      },
      get frames() {
        return self.frames;
      },
      get fps() {
        return self.getFps();
      },
      screenPos(target) {
        return self.screenPos(target);
      },
      pivotDeg(objectId, pivotName) {
        return self.pivotDeg(objectId, pivotName);
      },
      worldPose(kind, id) {
        return self.worldPose(kind, id);
      },
      hornDeg(instId) {
        return self.hornDeg(instId);
      },
      motorDeg(instId) {
        return self.motorDeg(instId);
      },
      stepperDeg(instId) {
        return self.stepperDeg(instId);
      },
      joystickPose(instId) {
        return self.joystickPose(instId);
      },
      tiltDeg(instId) {
        return self.tiltDeg(instId);
      },
      partVisualState(instId) {
        return self.partVisualState(instId);
      },
      sensorValues(instId) {
        return self.sensorValues(instId);
      },
      ws2812Pixels(instId) {
        return self.ws2812Pixels(instId);
      },
      matrixRows(instId) {
        return self.matrixRows(instId);
      },
      boardModelId(nodeId) {
        return self.boardModelId(nodeId);
      },
      onboardLeds(nodeId) {
        return self.onboardLeds(nodeId);
      },
      // Internal helpers for smoke/debug checks
      _instance: self,
    };
  }
}

window.Scene3DWorkbench = Scene3DWorkbench;
window.__vhalScene3dUtils = {
  sceneToWorld,
  worldToScene,
  rotDegToY,
  getBoardLayout,
  buildPart3D,
  buildPart3DFromGlb,
  buildObject3DFromGlb,
  buildObjectFallback3D,
  buildPrim3D,
  buildVisualPart3D,
  getVisualPartDef,
  VISUAL_PARTS_CATALOG,
  computePrimSize,
  computeTiltLiftY,
  computeSurfaceFrame,
  servoUsToHornDeg,
  PRIM_MATERIALS,
  PARTS3D_REGISTRY,
  modelManager,
  validateGlbSize,
  validateObjectGlbSize,
  extractAnchorNodes,
  extractObjectNodes,
  evalServoMap,
  MAX_GLB_FILE_BYTES,
  MAX_OBJECT_GLB_FILE_BYTES,
  MAX_GLB_TOTAL_BYTES,
  MAX_GLB_SIZE_DEVIATION,
};
window.dispatchEvent(new CustomEvent("vhal-scene3d-ready", { detail: { Scene3DWorkbench } }));
