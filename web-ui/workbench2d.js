(() => {
  "use strict";

  const SVG_NS = "http://www.w3.org/2000/svg";
  const SNAP_MM = 5;
  const WIRE_COLORS_DARK = [
    "#38bdf8",
    "#34d399",
    "#facc15",
    "#f97316",
    "#a78bfa",
    "#f472b6",
    "#22d3ee",
    "#fb7185",
  ];
  const WIRE_COLORS_LIGHT = [
    "#0284c7",
    "#047857",
    "#b45309",
    "#dc2626",
    "#6d28d9",
    "#be185d",
    "#0e7490",
    "#1d4ed8",
  ];
  const POWER_RAIL_COLORS_DARK = {
    "3V3": "#ef4444",
    "5V": "#f97316",
    GND: "#94a3b8",
  };
  const POWER_RAIL_COLORS_LIGHT = {
    "3V3": "#dc2626",
    "5V": "#c2410c",
    GND: "#334155",
  };
  const POWER_RAILS = ["3V3", "5V", "GND"];

  function getBoardPowerRails(profile) {
    const pr = profile?.power_rails;
    if (pr && typeof pr === "object") {
      const present = new Set(Object.values(pr).map((v) => String(v || "").toUpperCase()).filter(Boolean));
      const ordered = POWER_RAILS.filter((r) => present.has(r));
      for (const r of present) {
        if (!ordered.includes(r)) ordered.push(r);
      }
      if (ordered.length > 0) return ordered;
    }
    return [...POWER_RAILS];
  }

  function resolvePowerRail2D(pinName, profile) {
    if (!pinName) return null;
    const raw = String(pinName);
    const up = raw.toUpperCase();
    const pr = profile?.power_rails;
    if (pr && typeof pr === "object") {
      const mapped = pr[raw] ?? pr[up];
      if (mapped) return String(mapped).toUpperCase();
    }
    if (up === "VIN") return "5V";
    return POWER_RAILS.includes(up) ? up : null;
  }

  function isLightTheme() {
    return document.documentElement?.dataset?.theme === "light";
  }

  function getPowerRailColor(rail) {
    const map = isLightTheme() ? POWER_RAIL_COLORS_LIGHT : POWER_RAIL_COLORS_DARK;
    return map[rail] || (isLightTheme() ? "#334155" : "#94a3b8");
  }

  const POWER_RAIL_COLORS = new Proxy(POWER_RAIL_COLORS_DARK, {
    get(_target, prop) {
      return getPowerRailColor(String(prop));
    },
  });

  function hashColor(str) {
    let h = 0;
    const s = String(str || "");
    for (let i = 0; i < s.length; i++) {
      h = (h * 31 + s.charCodeAt(i)) >>> 0;
    }
    const palette = isLightTheme() ? WIRE_COLORS_LIGHT : WIRE_COLORS_DARK;
    return palette[h % palette.length];
  }

  function svgEl(tag, attrs = {}) {
    const el = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v !== undefined && v !== null) el.setAttribute(k, String(v));
    }
    return el;
  }

  function rotatePoint(dx, dy, deg) {
    const r = ((((Number(deg) || 0) % 360) + 360) % 360) * (Math.PI / 180);
    const c = Math.cos(r);
    const s = Math.sin(r);
    return [dx * c - dy * s, dx * s + dy * c];
  }

  function pinMatchesNeed2D(pinInfo, need, allBoardPins = []) {
    if (!pinInfo) return false;
    const caps = Array.isArray(pinInfo.caps) ? pinInfo.caps : [];
    const hasCaps = caps.length > 0;
    const isDigital = !hasCaps || caps.includes("gpio") || caps.includes("input_only");
    const isOut = (!hasCaps || caps.includes("gpio")) && !caps.includes("input_only");
    if (need === "adc") return caps.includes("adc");
    if (need === "pwm") {
      if (caps.includes("pwm")) return true;
      const anyPwm = Array.isArray(allBoardPins) && allBoardPins.some((p) => Array.isArray(p?.caps) && p.caps.includes("pwm"));
      if (anyPwm) return false;
      return isOut;
    }
    if (need === "out") return isOut;
    if (need === "in") return isDigital;
    return isDigital;
  }

  class Workbench2D {
    /**
     * Interactive 2D Workbench (§16.7):
     * - Board centered at (0,0) mm with pin rails + 3V3/5V/GND power rails
     * - Draggable instances in mm coordinates, rotatable in 90° steps
     * - Signal wires drawn from store.connections styled with scene.wires (color, via)
     * - Power wires (to: "3V3"|"5V"|"GND") saved in scene.json -> wires (H1 §26.2)
     * - Draft instances (slot: null) highlighted with "Chưa nối" badge
     */
    constructor({ container, store, getEngine = () => "native" }) {
      this.container = container;
      this.store = store;
      this.getEngine = getEngine;

      this.viewBox = { x: -300, y: -175, w: 600, h: 350 };
      this.selectedWireKey = null; // `${instId}:${role}`
      this.dragState = null;
      this._suppressNextBgClickAt = 0;
      this._activePinPress = null; // { pointerId, startedAt } while a pointer is pressed on a 2D pin/rail
      this._pinPressReleaseTimer = null;
      this._renderDeferred = false;
      this._renderSeq = 0;
      this.wiringStart = null; // { kind: "instPin", instId, role, pinDef, part } | { kind: "boardPin", nodeId, pinName, pinInfo, isRail }
      this._wirePreviewLine = null;
      this._layoutByNode = new Map();
      this._pinTooltipEl = document.getElementById("wb2d-pin-tooltip");
      this.active = true;
      this.radioStatusByNode = new Map();
      this.netStatusByNode = new Map();
      // Phase P3 (§35.6): live state & diff cache for DS18B20 and WS2812 2D cards
      this.ws2812ByNode = new Map();
      this.ds18b20ByNode = new Map();
      this._ws2812SvgNodes = new Map();
      this._onboardWs2812SvgNodes = new Map();
      this._ds18b20SvgLabels = new Map();
      this._ws2812LastFlushMs = 0;
      this._ws2812RafId = null;
      this._ws2812TimerId = null;
      this._ws2812Dirty = false;
      // Phase P4.0 (§42.8): live state & diff cache for MAX7219 8x8 matrix (1..4 chained modules)
      this.max7219ByNode = new Map();
      this._max7219SvgNodes = new Map();
      this._max7219LastFlushMs = 0;
      this._max7219RafId = null;
      this._max7219TimerId = null;
      this._max7219Dirty = false;
      this.configStatusByNode = new Map();
      this._lastRadioFlashAt = 0;

      this._buildDom();
      this._bindEvents();
    }

    setConfigStatusMap(mapOrList) {
      this.configStatusByNode.clear();
      if (mapOrList instanceof Map) {
        for (const [k, v] of mapOrList.entries()) {
          if (k && v) this.configStatusByNode.set(String(k), v);
        }
      } else if (Array.isArray(mapOrList)) {
        for (const item of mapOrList) {
          if (item?.node) this.configStatusByNode.set(String(item.node), item);
        }
      }
      if (this.active) this.render();
    }

    setRadioStatusMap(mapOrList) {
      this.radioStatusByNode.clear();
      if (mapOrList instanceof Map) {
        for (const [k, v] of mapOrList.entries()) {
          if (k && v) this.radioStatusByNode.set(String(k), v);
        }
      } else if (Array.isArray(mapOrList)) {
        for (const item of mapOrList) {
          if (item?.node) this.radioStatusByNode.set(String(item.node), item);
        }
      }
      if (this.active) this.render();
    }

    setNetStatusMap(mapOrList) {
      this.netStatusByNode.clear();
      if (mapOrList instanceof Map) {
        for (const [k, v] of mapOrList.entries()) {
          if (k && v) this.netStatusByNode.set(String(k), v);
        }
      } else if (Array.isArray(mapOrList)) {
        for (const item of mapOrList) {
          if (item?.node) this.netStatusByNode.set(String(item.node), item);
        }
      }
      if (this.active) this.render();
    }

    flashEspnowPacket(item) {
      if (!this.active || !this.svg || !item || typeof item !== "object") return;
      const now = performance.now();
      if (now - this._lastRadioFlashAt < 200) return;
      const fromId = String(item.from || "");
      let targets = Array.isArray(item.to) ? item.to.map((x) => String(x)).filter((x) => x && x !== fromId) : [];
      if (targets.length === 0 && item.dst) {
        const dstUp = String(item.dst).toUpperCase();
        for (const [nid, st] of this.radioStatusByNode.entries()) {
          if (nid !== fromId && String(st?.mac || "").toUpperCase() === dstUp) {
            targets.push(nid);
            break;
          }
        }
      }
      if (targets.length === 0) return;
      this._lastRadioFlashAt = now;
      const [x0, y0] = this._getBoardWorldPos2D(fromId);
      const stroke = item.ok === false ? "#ef4444" : "#38bdf8";
      for (const tid of targets.slice(0, 4)) {
        const [x1, y1] = this._getBoardWorldPos2D(tid);
        const mx = (x0 + x1) / 2;
        const my = (y0 + y1) / 2 - 18;
        const p = svgEl("path", {
          class: "wb2d-espnow-flash",
          d: `M ${x0} ${y0} Q ${mx} ${my} ${x1} ${y1}`,
          stroke,
          opacity: "0.85",
        });
        this.svg.appendChild(p);
        requestAnimationFrame(() => p.setAttribute("opacity", "0"));
        setTimeout(() => p.remove(), 420);
      }
    }

    setActive(isActive) {
      this.active = Boolean(isActive);
      if (!this.active) {
        this._finishPinPress({ flushDeferred: false });
        this.cancelWiring();
        this._hidePinTooltip();
      }
      if (this.container) {
        const profile = this.store?.profile;
        const isGenericBoard = Boolean(profile) && (!Array.isArray(profile.pins) || profile.pins.length === 0);
        this.container.hidden = isGenericBoard || !this.active;
      }
    }

    _beginPinPress(e) {
      if (this._pinPressReleaseTimer !== null) {
        clearTimeout(this._pinPressReleaseTimer);
        this._pinPressReleaseTimer = null;
      }
      this._activePinPress = {
        pointerId: e?.pointerId ?? null,
        startedAt: performance.now(),
      };
    }

    _finishPinPress({ flushDeferred = false } = {}) {
      if (this._pinPressReleaseTimer !== null) {
        clearTimeout(this._pinPressReleaseTimer);
        this._pinPressReleaseTimer = null;
      }
      this._activePinPress = null;
      if (flushDeferred && this._renderDeferred && this.active && !this.dragState) {
        this._renderDeferred = false;
        this.render();
      }
    }

    _schedulePinPressRelease() {
      if (!this._activePinPress) return;
      if (this._pinPressReleaseTimer !== null) {
        clearTimeout(this._pinPressReleaseTimer);
      }
      // Keep the pressed SVG pin element intact until the synchronous click event
      // immediately following pointerup/mouseup has finished dispatching.
      this._pinPressReleaseTimer = setTimeout(() => {
        this._pinPressReleaseTimer = null;
        this._finishPinPress({ flushDeferred: true });
      }, 0);
    }

    _runPinClick(fn) {
      const hadDeferred = this._renderDeferred;
      const beforeSeq = this._renderSeq;
      this._finishPinPress({ flushDeferred: false });
      fn();
      if (hadDeferred && this._renderSeq === beforeSeq && this.active && !this.dragState) {
        this._renderDeferred = false;
        this.render();
      }
    }

    _setActionHint(msg) {
      const hintEl = document.getElementById("stage-action-hint");
      if (!hintEl) return;
      const text = String(msg || "").trim();
      hintEl.textContent = text;
      hintEl.hidden = !text;
    }

    _showPinTooltip(clientX, clientY, text) {
      const tip = this._pinTooltipEl || document.getElementById("wb2d-pin-tooltip");
      if (!tip || !text) return;
      this._pinTooltipEl = tip;
      const host = tip.parentElement;
      const hr = host ? host.getBoundingClientRect() : { left: 0, top: 0, width: window.innerWidth, height: window.innerHeight };
      tip.textContent = text;
      tip.hidden = false;
      const left = Math.max(8, Math.min(hr.width - 220, clientX - hr.left + 12));
      const top = Math.max(8, Math.min(hr.height - 36, clientY - hr.top - 28));
      tip.style.left = `${Math.round(left)}px`;
      tip.style.top = `${Math.round(top)}px`;
    }

    _hidePinTooltip() {
      const tip = this._pinTooltipEl || document.getElementById("wb2d-pin-tooltip");
      if (tip) tip.hidden = true;
    }

    _formatBoardPinTooltip(nodeId, pinName, pinInfo, isRail = false) {
      if (isRail) {
        return this.store?.formatPinFunction?.(nodeId, pinName) || pinName;
      }
      const fnTxt = this.store?.formatPinFunction?.(nodeId, pinName) || pinName;
      const parts = [fnTxt];
      const caps = Array.isArray(pinInfo?.caps) ? pinInfo.caps : [];
      const capLabels = [];
      const isAdcOnly = caps.includes("adc") && !caps.includes("gpio") && !caps.includes("input_only");
      if (caps.includes("pwm") && !/pwm/i.test(fnTxt)) capLabels.push("PWM");
      if (isAdcOnly && !/chỉ adc/i.test(fnTxt)) {
        capLabels.push("Chỉ ADC (không digital)");
      } else if (caps.includes("adc") && !/adc/i.test(fnTxt)) {
        capLabels.push("ADC");
      }
      if (caps.includes("input_only") && !/chỉ vào|input/i.test(fnTxt)) capLabels.push("Chỉ vào");
      if (capLabels.length > 0) parts.push(capLabels.join(" · "));
      if (pinInfo?.label && !fnTxt.toLowerCase().includes(String(pinInfo.label).toLowerCase())) {
        parts.push(String(pinInfo.label));
      }
      if (pinInfo?.onboard) {
        parts.push(`trên board có ${pinInfo.onboard}`);
      }
      return parts.join(" · ");
    }

    _formatInstPinTooltip(inst, pinDef) {
      const needMap = { in: "Ngõ vào số", out: "Ngõ ra số", pwm: "PWM", adc: "ADC tương tự" };
      if (pinDef.ext_pin) {
        const ep = this.store?.getExtPinEndpoint?.(inst, pinDef) || pinDef.label || pinDef.role;
        const caps = Array.isArray(pinDef.ext_caps) ? pinDef.ext_caps.join("/").toUpperCase() : "";
        return `${inst.name || inst.type} · Chân mở rộng ${ep}${caps ? ` (${caps})` : ""} · Click để nối linh kiện`;
      }
      const cur = pinDef.power || pinDef.probe ? "" : this.store?.getInstancePinValue?.(inst, pinDef.role) || "";
      const roleLbl = pinDef.label || String(pinDef.role || "").toUpperCase();
      const parts = [`${inst.name || inst.type} · ${roleLbl}`];
      if (pinDef.probe) parts.push("Đầu đo ảo (nhập giá trị ở bảng Thuộc tính, không nối chân MCU)");
      else if (pinDef.power) parts.push("Chân nguồn (3V3 / 5V / GND)");
      else if (pinDef.need && needMap[pinDef.need]) parts.push(`Cần: ${needMap[pinDef.need]}`);
      if (cur) parts.push(`Đang nối: ${cur}`);
      return parts.join(" · ");
    }

    cancelWiring() {
      if (!this.wiringStart) return;
      this.wiringStart = null;
      this._wirePreviewLine = null;
      this._setActionHint("");
      if (this.active) this.render();
    }

    _isBoardPinValidTarget(start, nodeId, pinName, pinInfo, isRail) {
      if (!start || start.kind !== "instPin") return false;
      const { pinDef, part, role, instId } = start;
      if (pinDef.probe || pinDef.ext_pin) return false;
      const inst = this.store?.getInstance?.(instId);
      const lockedNode = inst && this.store?._isInstanceLockedToNode?.(inst) ? inst.node : null;
      if (lockedNode && lockedNode !== nodeId) return false;
      if (pinDef.power) return Boolean(isRail);
      if (isRail) return false;
      const prof = this.store?.getNodeProfile?.(nodeId) || this.store?.profile;
      if (part?.shape === "i2c" && pinDef.bus && prof?.i2c_buses && Object.keys(prof.i2c_buses).length > 0) {
        return Boolean(this.store.findI2cBusForPinRole?.(role, pinName, prof));
      }
      return pinMatchesNeed2D(pinInfo, pinDef.need, prof?.pins || []);
    }

    _isInstPinValidTarget(start, inst, part, pinDef) {
      if (!start) return false;
      if (pinDef.probe || pinDef.visual_only) return false;
      if (start.kind === "instPin") {
        // Bidirectional P2c (§34.7): child component signal pin -> expander ext_pin
        if (!pinDef.ext_pin) return false;
        if (inst.id === start.instId) return false;
        if (start.pinDef.power || start.pinDef.probe || start.pinDef.ext_pin || start.pinDef.bus) return false;
        const allowed = Array.isArray(start.part?.ext) ? start.part.ext.map((x) => String(x).toUpperCase()) : [];
        const prefix = String(part?.ext_prefix || "").toUpperCase();
        if (!prefix || !allowed.includes(prefix)) return false;
        const childInst = this.store?.getInstance?.(start.instId);
        if (this.store?.isMultiMode?.()) {
          const expNode = inst.node || this.store.getActiveNodeId?.();
          const lockedNode = childInst && this.store._isInstanceLockedToNode?.(childInst) ? childInst.node : null;
          if (lockedNode && expNode && lockedNode !== expNode) return false;
        }
        return true;
      }
      if (start.kind === "extPin") {
        // Bidirectional P2c (§34.7): expander ext_pin -> child component signal pin
        if (pinDef.power || pinDef.probe || pinDef.ext_pin || pinDef.bus) return false;
        if (inst.id === start.instId) return false;
        const allowed = Array.isArray(part?.ext) ? part.ext.map((x) => String(x).toUpperCase()) : [];
        if (!start.prefix || !allowed.includes(start.prefix)) return false;
        if (this.store?.isMultiMode?.()) {
          const lockedNode = inst && this.store._isInstanceLockedToNode?.(inst) ? inst.node : null;
          if (lockedNode && start.nodeId && lockedNode !== start.nodeId) return false;
        }
        return true;
      }
      if (start.kind !== "boardPin") return false;
      if (pinDef.ext_pin) return false;
      const lockedNode = inst && this.store?._isInstanceLockedToNode?.(inst) ? inst.node : null;
      if (lockedNode && lockedNode !== start.nodeId) return false;
      if (pinDef.power) {
        if (!start.isRail) return false;
        if (Array.isArray(pinDef.rails) && pinDef.rails.length > 0) {
          return pinDef.rails.includes(start.pinName);
        }
        return true;
      }
      if (start.isRail) return false;
      const prof = this.store?.getNodeProfile?.(start.nodeId) || this.store?.profile;
      if (part?.shape === "i2c" && pinDef.bus && prof?.i2c_buses && Object.keys(prof.i2c_buses).length > 0) {
        return Boolean(this.store.findI2cBusForPinRole?.(pinDef.role, start.pinName, prof));
      }
      return pinMatchesNeed2D(start.pinInfo, pinDef.need, prof?.pins || []);
    }

    _getWiringStartWorldPos() {
      const st = this.wiringStart;
      if (!st) return null;
      if (st.kind === "instPin" || st.kind === "extPin") {
        const inst = this.store?.getInstance?.(st.instId);
        const part = inst ? this.store.getPartDef(inst.type) : null;
        if (!inst || !part) return null;
        return this._getInstancePinWorldPos(inst, part, st.role);
      }
      if (st.kind === "boardPin") {
        const ne = this._layoutByNode.get(st.nodeId);
        if (!ne) return null;
        const loc = st.isRail ? ne.layout.railPos[st.pinName] : ne.layout.pinPos.get(st.pinName);
        if (!loc) return null;
        const bEntry = this.store.getBoardSceneEntry ? this.store.getBoardSceneEntry(st.nodeId) : this.store.scene.board;
        const [bx, by] = this._getBoardWorldPos2D(st.nodeId);
        const bAtt = bEntry?.attach;
        const bObj = bAtt?.object ? this.store.getObject?.(bAtt.object) : null;
        const brot = ((Number(bEntry?.rot) || 0) + (Number(bAtt?.spin) || 0) + this._getObjectWorldRot2D(bObj)) % 360;
        const [rx, ry] = rotatePoint(loc.x, loc.y, brot);
        return { x: bx + rx, y: by + ry };
      }
      return null;
    }

    _completePinWire(instId, role, pinDef, part, nodeId, pinName, pinInfo, isRail) {
      const inst = this.store?.getInstance?.(instId);
      if (!inst || !part || !pinDef) {
        this.cancelWiring();
        return;
      }
      const valid = this._isBoardPinValidTarget({ kind: "instPin", instId, role, pinDef, part }, nodeId, pinName, pinInfo, isRail);
      if (!valid) {
        const needTxt = pinDef.power ? "chân nguồn (3V3/5V/GND)" : (pinDef.need ? `chân ${pinDef.need.toUpperCase()}` : "chân tín hiệu");
        this._setActionHint(`Chân ${pinName} không hợp lệ cho ${pinDef.label || role} (cần ${needTxt}) · Esc để hủy`);
        return;
      }
      if (pinDef.power && isRail) {
        this.store.setWire(inst.id, role, { to: pinName, color: POWER_RAIL_COLORS[pinName] });
      } else {
        const prof = this.store?.getNodeProfile?.(nodeId) || this.store?.profile;
        if (part.shape === "i2c" && pinDef.bus && prof?.i2c_buses && Object.keys(prof.i2c_buses).length > 0) {
          const busName = this.store.findI2cBusForPinRole?.(role, pinName, prof);
          if (busName) this.store.setI2cBus(busName, inst.id, nodeId);
        } else {
          this.store.setInstancePin(inst.id, role, pinName, nodeId);
        }
      }
      const sd = document.getElementById("status-detail");
      if (sd) sd.textContent = `Đã nối ${inst.name || part.title || part.name} (${String(role).toUpperCase()}) ↔ ${pinName}`;
      this.wiringStart = null;
      this._wirePreviewLine = null;
      this._setActionHint("");
      this.render();
    }

    _completeExtWire(childInstId, childRole, childPinDef, childPart, expInst, expPart, expPinDef) {
      const childInst = this.store?.getInstance?.(childInstId);
      if (!childInst || !childPart || !childPinDef || !expInst || !expPart || !expPinDef) {
        this.cancelWiring();
        return;
      }
      const endpoint = this.store.getExtPinEndpoint?.(expInst, expPinDef);
      if (!endpoint) {
        this.cancelWiring();
        return;
      }
      const valid = this._isInstPinValidTarget(
        { kind: "instPin", instId: childInstId, role: childRole, pinDef: childPinDef, part: childPart },
        expInst,
        expPart,
        expPinDef
      );
      if (!valid) {
        this._setActionHint(`${childInst.name || childPart.name} không nối được vào ${endpoint} · Esc để hủy`);
        return;
      }
      const expNodeId = this.store.isMultiMode?.() ? expInst.node || this.store.getActiveNodeId?.() : null;
      this.store.setInstancePin(childInst.id, childRole, endpoint, expNodeId);
      const sd = document.getElementById("status-detail");
      if (sd) sd.textContent = `Đã nối ${childInst.name || childPart.title || childPart.name} (${String(childRole).toUpperCase()}) ↔ ${endpoint}`;
      this.wiringStart = null;
      this._wirePreviewLine = null;
      this._setActionHint("");
      this.render();
    }

    _handleInstPinClick(inst, part, pinDef) {
      if (pinDef?.visual_only) {
        this.cancelWiring();
        this.store.selectInstance(inst.id);
        window.__vhalStudio?.openRightDrawer?.("inspector");
        this._setActionHint(`${inst.name || part.name}.${pinDef.label || pinDef.role}: chân nối chuỗi (chỉ vẽ trang trí, không nối vào MCU)`);
        return;
      }
      if (pinDef?.probe) {
        this.cancelWiring();
        this.store.selectInstance(inst.id);
        window.__vhalStudio?.openRightDrawer?.("inspector");
        this._setActionHint(`${inst.name || part.name}.${pinDef.label || pinDef.role}: đầu đo ảo — nhập giá trị ở bảng Thuộc tính`);
        return;
      }
      if (pinDef?.ext_pin) {
        if (this.wiringStart?.kind === "extPin" && this.wiringStart.instId === inst.id && this.wiringStart.role === pinDef.role) {
          this.cancelWiring();
          return;
        }
        if (this.wiringStart?.kind === "instPin") {
          const s = this.wiringStart;
          this._completeExtWire(s.instId, s.role, s.pinDef, s.part, inst, part, pinDef);
          return;
        }
        const endpoint = this.store.getExtPinEndpoint?.(inst, pinDef) || `${part?.ext_prefix || "EXT"}0:${pinDef.ext_name || pinDef.role}`;
        const prefix = String(part?.ext_prefix || "").toUpperCase();
        const nodeId = this.store.isMultiMode?.() ? inst.node || this.store.getActiveNodeId?.() : "main";
        this.selectedWireKey = null;
        this.wiringStart = { kind: "extPin", instId: inst.id, role: pinDef.role, pinDef, part, endpoint, prefix, nodeId };
        this._setActionHint(`Đang nối từ ${endpoint} — click chân linh kiện sáng · Esc để hủy`);
        this.render();
        return;
      }
      if (this.wiringStart?.kind === "instPin" && this.wiringStart.instId === inst.id && this.wiringStart.role === pinDef.role) {
        this.cancelWiring();
        return;
      }
      if (this.wiringStart?.kind === "extPin") {
        const s = this.wiringStart;
        const expInst = this.store.getInstance(s.instId);
        if (expInst) {
          this._completeExtWire(inst.id, pinDef.role, pinDef, part, expInst, s.part, s.pinDef);
          return;
        }
      }
      if (this.wiringStart?.kind === "boardPin") {
        const s = this.wiringStart;
        this._completePinWire(inst.id, pinDef.role, pinDef, part, s.nodeId, s.pinName, s.pinInfo, s.isRail);
        return;
      }
      this.selectedWireKey = null;
      this.wiringStart = { kind: "instPin", instId: inst.id, role: pinDef.role, pinDef, part };
      const extHint = Array.isArray(part?.ext) && part.ext.length > 0 ? " hoặc chân module mở rộng" : "";
      this._setActionHint(`Đang nối ${inst.name || part.name}.${pinDef.label || pinDef.role} — click chân board${extHint} sáng · Esc để hủy`);
      this.render();
    }

    _handleBoardPinClick(nodeId, pinName, pinInfo, isRail = false) {
      if (this.wiringStart?.kind === "boardPin" && this.wiringStart.nodeId === nodeId && this.wiringStart.pinName === pinName) {
        this.cancelWiring();
        return;
      }
      if (this.wiringStart?.kind === "instPin") {
        const s = this.wiringStart;
        this._completePinWire(s.instId, s.role, s.pinDef, s.part, nodeId, pinName, pinInfo, isRail);
        return;
      }
      if (this.wiringStart?.kind === "boardPin" && this.store?.isMultiMode?.() && this.wiringStart.nodeId !== nodeId) {
        const s = this.wiringStart;
        this.store.addBoardLink?.({ node: s.nodeId, pin: s.pinName }, { node: nodeId, pin: pinName });
        this.wiringStart = null;
        this._wirePreviewLine = null;
        this._setActionHint("");
        this.render();
        return;
      }
      this.selectedWireKey = null;
      this.wiringStart = { kind: "boardPin", nodeId, pinName, pinInfo, isRail };
      this._setActionHint(`Đang nối từ ${pinName} — click chân linh kiện sáng · Esc để hủy`);
      this.render();
    }

    _buildDom() {
      if (!this.container) return;
      this.container.textContent = "";

      const toolbar = document.createElement("div");
      toolbar.className = "wb2d-toolbar";

      const legend = document.createElement("span");
      legend.className = "wb2d-legend";
      legend.textContent = "Mặt bàn 2D (đơn vị mm) • Kéo thả linh kiện quanh board • Click dây để đổi màu/gấp khúc";

      const controls = document.createElement("div");
      controls.className = "wb2d-controls";

      this.btnFit = document.createElement("button");
      this.btnFit.type = "button";
      this.btnFit.className = "btn btn-xs";
      this.btnFit.textContent = "Vừa khung";
      this.btnFit.addEventListener("click", () => {
        this.fitToContent();
        this.render();
      });

      this.btnZoomIn = document.createElement("button");
      this.btnZoomIn.type = "button";
      this.btnZoomIn.className = "btn btn-xs";
      this.btnZoomIn.textContent = "+";
      this.btnZoomIn.title = "Phóng to";
      this.btnZoomIn.addEventListener("click", () => this._zoom(0.82));

      this.btnZoomOut = document.createElement("button");
      this.btnZoomOut.type = "button";
      this.btnZoomOut.className = "btn btn-xs";
      this.btnZoomOut.textContent = "−";
      this.btnZoomOut.title = "Thu nhỏ";
      this.btnZoomOut.addEventListener("click", () => this._zoom(1.22));

      controls.append(this.btnZoomOut, this.btnZoomIn, this.btnFit);
      toolbar.append(legend, controls);

      this.stageEl = document.createElement("div");
      this.stageEl.className = "wb2d-stage";

      this.svg = svgEl("svg", {
        class: "wb2d-svg",
        viewBox: `${this.viewBox.x} ${this.viewBox.y} ${this.viewBox.w} ${this.viewBox.h}`,
        role: "img",
        "aria-label": "Mặt bàn lắp mạch 2D",
      });

      this.stageEl.appendChild(this.svg);

      this.inspectorEl = document.createElement("div");
      this.inspectorEl.className = "wb2d-inspector";
      this.inspectorEl.hidden = true;

      this.container.append(toolbar, this.stageEl, this.inspectorEl);
    }

    _bindEvents() {
      if (!this.svg) return;

      this.svg.addEventListener("pointermove", (e) => {
        if (this.wiringStart && this._wirePreviewLine) {
          const pt = this._clientToSvg(e.clientX, e.clientY);
          this._wirePreviewLine.setAttribute("x2", pt.x.toFixed(1));
          this._wirePreviewLine.setAttribute("y2", pt.y.toFixed(1));
          this._wirePreviewLine.style.display = "";
        }
        if (!this.dragState) return;
        e.preventDefault();
        const pt = this._clientToSvg(e.clientX, e.clientY);
        const dx = pt.x - this.dragState.startSvgX;
        const dy = pt.y - this.dragState.startSvgY;
        const nx = Math.round((this.dragState.origX + dx) / SNAP_MM) * SNAP_MM;
        const ny = Math.round((this.dragState.origY + dy) / SNAP_MM) * SNAP_MM;
        this.dragState.curX = nx;
        this.dragState.curY = ny;
        this.dragState.moved =
          this.dragState.moved || Math.abs(nx - this.dragState.origX) >= 1 || Math.abs(ny - this.dragState.origY) >= 1;

        if (this.dragState.kind === "linkVia") {
          const st = this.dragState;
          st.curX = nx;
          st.curY = ny;
          if (Array.isArray(st.curVia)) {
            st.curVia[st.viaIdx] = [nx, ny];
          }
          if (st.handleEl) {
            st.handleEl.setAttribute("cx", String(nx));
            st.handleEl.setAttribute("cy", String(ny));
          }
          if (st.pathEl && st.p1 && st.p2) {
            const pts = this._buildWirePoints(st.p1, st.p2, st.curVia);
            st.pathEl.setAttribute(
              "d",
              pts.map((p, i) => `${i === 0 ? "M" : "L"} ${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join(" ")
            );
          }
        } else if (this.dragState.groupEl) {
          this.dragState.groupEl.setAttribute(
            "transform",
            `translate(${nx}, ${ny}) rotate(${this.dragState.rot})`
          );
          if (this._wiresLayer && this._layoutByNode && this._lastIssuesBySlot) {
            this._wiresLayer.textContent = "";
            this._renderWires(
              this._wiresLayer,
              this._layoutByNode,
              this._lastIssuesBySlot,
              Boolean(this.store?.isMultiMode?.())
            );
          }
        }
      });

      const endDrag = (e) => {
        if (!this.dragState) return;
        const st = this.dragState;
        this.dragState = null;
        if (st.pointerId !== undefined && this.svg.hasPointerCapture?.(st.pointerId)) {
          try {
            this.svg.releasePointerCapture(st.pointerId);
          } catch (_err) {
            // ignore
          }
        }
        if (st.moved) {
          this._suppressNextBgClickAt = performance.now();
          if (st.kind === "linkVia") {
            this.store.setBoardLinkStyle?.(st.linkId, { via: st.curVia });
          } else if (st.kind === "object") {
            this.store.moveObject(st.objId, [st.curX, st.curY]);
          } else if (st.kind === "board") {
            this.store.moveBoard([st.curX, st.curY], undefined, st.nodeId || null);
          } else {
            this.store.moveInstance(st.instId, [st.curX, st.curY]);
          }
        } else if (!this.wiringStart) {
          // Clicking an already-selected card/object/board with pointer capture retargets synthetic click to this.svg;
          // open Inspector directly and suppress the retargeted background click.
          this._suppressNextBgClickAt = performance.now();
          if (st.kind === "object" && st.objId) {
            this.store.selectObject?.(st.objId);
            window.__vhalStudio?.openRightDrawer?.("inspector");
          } else if (st.kind === "board") {
            this.store.selectBoard?.(true, st.nodeId || null);
            window.__vhalStudio?.openRightDrawer?.("inspector");
          } else if (!st.kind && st.instId) {
            this.store.selectInstance(st.instId);
            window.__vhalStudio?.openRightDrawer?.("inspector");
          }
        }
        if (this._renderDeferred && this.active && !this._activePinPress) {
          this._renderDeferred = false;
          this.render();
        }
      };

      this.svg.addEventListener("pointerup", endDrag);
      this.svg.addEventListener("pointercancel", endDrag);

      window.addEventListener("pointerup", () => {
        if (this._activePinPress) this._schedulePinPressRelease();
      });
      window.addEventListener("pointercancel", () => {
        if (this._activePinPress) this._finishPinPress({ flushDeferred: true });
      });
      window.addEventListener("blur", () => {
        if (this._activePinPress) this._finishPinPress({ flushDeferred: true });
      });

      this.svg.addEventListener("click", (e) => {
        if (performance.now() - this._suppressNextBgClickAt < 250) return;
        if (e.target === this.svg || e.target.dataset?.wbBg === "1") {
          if (this.wiringStart) {
            this.cancelWiring();
            return;
          }
          this.selectedWireKey = null;
          this.store.selectInstance(null);
          this.store.selectObject?.(null);
          this.store.selectBoard?.(false);
          this.store.selectLink?.(null);
        }
      });

      window.addEventListener("keydown", (e) => {
        if (!this.active) return;
        if (e.key === "Escape" && this.wiringStart) {
          e.preventDefault();
          this.cancelWiring();
        }
      });
    }

    _clientToSvg(clientX, clientY) {
      const rect = this.svg.getBoundingClientRect();
      if (!rect.width || !rect.height) return { x: 0, y: 0 };
      const rx = (clientX - rect.left) / rect.width;
      const ry = (clientY - rect.top) / rect.height;
      return {
        x: this.viewBox.x + rx * this.viewBox.w,
        y: this.viewBox.y + ry * this.viewBox.h,
      };
    }

    _zoom(factor) {
      const cx = this.viewBox.x + this.viewBox.w / 2;
      const cy = this.viewBox.y + this.viewBox.h / 2;
      const nw = Math.max(260, Math.min(1400, this.viewBox.w * factor));
      const nh = Math.max(160, Math.min(900, this.viewBox.h * factor));
      this.viewBox = { x: cx - nw / 2, y: cy - nh / 2, w: nw, h: nh };
      this.svg.setAttribute("viewBox", `${this.viewBox.x} ${this.viewBox.y} ${this.viewBox.w} ${this.viewBox.h}`);
    }

    _getRightDrawerOverlapPx() {
      const drawer = document.getElementById("studio-right-drawer");
      if (!drawer || drawer.hidden || drawer.classList.contains("is-closed")) return 0;
      const dr = drawer.getBoundingClientRect();
      if (!dr || dr.width <= 0 || dr.height <= 0) return 0;
      const cr = this.svg?.getBoundingClientRect?.() || this.stageEl?.getBoundingClientRect?.();
      if (!cr || cr.width <= 0 || cr.height <= 0) return 0;
      const vOverlap = Math.min(cr.bottom, dr.bottom) - Math.max(cr.top, dr.top);
      if (vOverlap <= 0) return 0;
      const rightOverlap = Math.max(0, cr.right - Math.max(cr.left, dr.left));
      return Math.min(rightOverlap, cr.width * 0.85);
    }

    fitToContent() {
      const insts = this.store?.scene?.instances || [];
      const objs = this.store?.getObjects?.() || [];
      let minX = -150;
      let maxX = 150;
      let minY = -100;
      let maxY = 100;
      const nodes = this.store?.isMultiMode?.() ? this.store.nodes() : [];
      if (nodes.length === 0 && this.store?.profile) {
        const [bx, by] = this._getBoardWorldPos2D("main");
        const layout = this._computeBoardLayout(this.store.profile);
        minX = Math.min(minX, bx - layout.bw / 2 - 28);
        maxX = Math.max(maxX, bx + layout.bw / 2 + 28);
        minY = Math.min(minY, by - layout.bh / 2 - 42);
        maxY = Math.max(maxY, by + layout.bh / 2 + 24);
      }
      for (const n of nodes) {
        const [bx, by] = this._getBoardWorldPos2D(n.id);
        minX = Math.min(minX, bx - 75);
        maxX = Math.max(maxX, bx + 75);
        minY = Math.min(minY, by - 115);
        maxY = Math.max(maxY, by + 95);
      }
      for (const obj of objs) {
        const [x, y] = this._getObjectWorldPos2D(obj);
        const [w, d] = this._getObjectSize2D(obj);
        const hw = w / 2 + 25;
        const hd = d / 2 + 25;
        minX = Math.min(minX, x - hw);
        maxX = Math.max(maxX, x + hw);
        minY = Math.min(minY, y - hd);
        maxY = Math.max(maxY, y + hd);
      }
      for (const inst of insts) {
        const [x, y] = this._getInstanceWorldPos2D(inst);
        const part = this.store?.getPartDef?.(inst.type);
        const metrics = part ? this._instanceCardMetrics(part, inst) : { w: 86, h: 48 };
        const hw = Math.max(65, metrics.w / 2 + 16);
        const hh = Math.max(45, metrics.h / 2 + 16);
        minX = Math.min(minX, x - hw);
        maxX = Math.max(maxX, x + hw);
        minY = Math.min(minY, y - hh);
        maxY = Math.max(maxY, y + hh);
      }
      const pad = 35;
      const contentW = Math.max(480, maxX - minX + pad * 2);
      const contentH = Math.max(290, maxY - minY + pad * 2);
      const cx = (minX + maxX) / 2;
      const cy = (minY + maxY) / 2;
      const cr = this.svg?.getBoundingClientRect?.() || this.stageEl?.getBoundingClientRect?.();
      const overlapPx = this._getRightDrawerOverlapPx();
      if (cr && cr.width > 0 && cr.height > 0 && overlapPx > 0) {
        const visW = Math.max(180, cr.width - overlapPx);
        const fullAspect = cr.width / cr.height;
        const visAspect = visW / cr.height;
        const vbH = Math.max(contentH, contentW / visAspect);
        const vbW = vbH * fullAspect;
        const shiftX = (overlapPx / cr.width) * (vbW / 2);
        this.viewBox = {
          x: Math.round(cx + shiftX - vbW / 2),
          y: Math.round(cy - vbH / 2),
          w: Math.round(vbW),
          h: Math.round(vbH),
        };
      } else {
        this.viewBox = {
          x: Math.round(cx - contentW / 2),
          y: Math.round(cy - contentH / 2),
          w: Math.round(contentW),
          h: Math.round(contentH),
        };
      }
    }

    _getObjectSize2D(obj) {
      if (!obj) return [100, 100];
      const fp = this.store.getObjectFootprintSize ? this.store.getObjectFootprintSize(obj) : [100, 100, 100];
      const tilt = Number(obj.tilt) || 0;
      const isStanding = Math.abs(tilt % 180) === 90;
      const w = Math.max(8, Number(fp[0]) || 100);
      const d = Math.max(4, isStanding ? Number(fp[1]) || 5 : Number(fp[2]) || 100);
      return [w, d];
    }

    _getObjectWorldPos2D(obj) {
      if (!obj) return [0, 0];
      if (obj.attach) {
        return this.store.computeFallbackWorldPos({ kind: "object", objId: obj.id }, obj.attach);
      }
      return [Number(obj.pos?.[0]) || 0, Number(obj.pos?.[1]) || 0];
    }

    _getObjectWorldRot2D(obj, depth = 0) {
      if (!obj || depth > 9) return 0;
      const base = Number(obj.rot) || 0;
      if (!obj.attach) return base;
      if (obj.attach.object) {
        const p = this.store.getObject?.(obj.attach.object);
        return (base + (Number(obj.attach.spin) || 0) + this._getObjectWorldRot2D(p, depth + 1)) % 360;
      }
      if (obj.attach.inst) {
        const srv = this.store.getInstance?.(obj.attach.inst);
        return (base + this._getInstanceWorldRot2D(srv)) % 360;
      }
      return base;
    }

    _getBoardWorldPos2D(nodeId = null) {
      const nid = nodeId || "main";
      if (this.dragState?.kind === "board" && (this.dragState.nodeId || "main") === nid) {
        return [this.dragState.curX, this.dragState.curY];
      }
      const b = this.store?.getBoardSceneEntry ? this.store.getBoardSceneEntry(nodeId) : this.store?.scene?.board;
      if (b?.attach) {
        return this.store.computeFallbackWorldPos({ kind: "board", nodeId }, b.attach);
      }
      return [Number(b?.pos?.[0]) || 0, Number(b?.pos?.[1]) || 0];
    }

    _getInstanceWorldPos2D(inst) {
      if (!inst) return [0, 0];
      if (this.dragState && !this.dragState.kind && this.dragState.instId === inst.id) {
        return [this.dragState.curX, this.dragState.curY];
      }
      if (inst.attach) {
        return this.store.computeFallbackWorldPos({ kind: "inst", instId: inst.id }, inst.attach);
      }
      return [Number(inst.pos?.[0]) || 0, Number(inst.pos?.[1]) || 0];
    }

    _getInstanceWorldRot2D(inst) {
      if (!inst) return 0;
      if (inst.attach) {
        const obj = this.store.getObject?.(inst.attach.object);
        return ((Number(inst.rot) || 0) + (Number(inst.attach.spin) || 0) + this._getObjectWorldRot2D(obj)) % 360;
      }
      return Number(inst.rot) || 0;
    }

    _computeBoardLayout(profile) {
      const pins = Array.isArray(profile?.pins) ? profile.pins : [];
      const half = Math.ceil(pins.length / 2);
      const rows = Math.max(8, half);
      // Phase M1 (§36.6): compact pitch for high-pin boards (~72-80 pins, e.g. STM32F4DISCOVERY) so 2D board stays within viewport
      const isDense = rows > 24;
      const pitch = isDense ? Math.min(7.2, Math.max(4.6, 178 / rows)) : 7.2;
      const bw = isDense ? 104 : 96;
      const bh = Math.max(96, rows * pitch + 26);
      const pinPos = new Map();

      pins.forEach((p, idx) => {
        const isLeft = idx < half;
        const row = isLeft ? idx : idx - half;
        const x = isLeft ? -bw / 2 : bw / 2;
        const y = -bh / 2 + 18 + row * pitch;
        pinPos.set(p.name, { x, y, side: isLeft ? "left" : "right", label: p.label || p.name, pinInfo: p });
      });

      const rails = getBoardPowerRails(profile);
      const railPos = {};
      const railSpan = Math.min(bw - 32, Math.max(24, (rails.length - 1) * 24));
      rails.forEach((rail, idx) => {
        const x = rails.length === 1 ? 0 : -railSpan / 2 + (railSpan * idx) / (rails.length - 1);
        railPos[rail] = { x, y: -bh / 2 };
      });

      return { bw, bh, pitch, pinPos, railPos, rails };
    }

    _isExpanderPart(part) {
      return Boolean(part && (part.ext_prefix || (part.pins || []).some((p) => p.ext_pin)));
    }

    _instanceCardMetrics(part, inst = null) {
      const allPins = Array.isArray(part?.pins) ? part.pins : [];
      if (this._isExpanderPart(part)) {
        // Phase P2c (§34.7): compact 2-column card (h <= 130 px, fits 1366x768)
        return { w: 132, h: 114, twoCol: true };
      }
      if (part?.type === "ws2812") {
        const count = Math.max(
          1,
          Math.min(64, Math.round(Number(inst ? this.store.getInstancePropValue(inst, "count") : 8) || 8))
        );
        const rows = Math.ceil(count / 8);
        return { w: 96, h: Math.max(52, 30 + rows * 8), twoCol: false };
      }
      if (part?.type === "ds18b20") {
        return { w: 94, h: 54, twoCol: false };
      }
      if (part?.type === "max7219") {
        const count = Math.max(
          1,
          Math.min(4, Math.round(Number(inst ? this.store.getInstancePropValue(inst, "count") : 1) || 1))
        );
        // §42.8: shrink LED cells when count > 2 so 4 modules fit ~132-138 SVG units
        const modSz = count > 2 ? 24 : 28;
        const modGap = 2;
        const w = Math.max(86, 22 + count * modSz + Math.max(0, count - 1) * modGap + 14);
        const h = 68;
        return { w, h, twoCol: false, max7219Count: count, modSz, modGap };
      }
      if (part?.type === "mcp3008") {
        return { w: 112, h: 102, twoCol: false };
      }
      const w = 86;
      const h = Math.max(44, 24 + Math.max(1, allPins.length) * 9);
      return { w, h, twoCol: false };
    }

    _computeInstancePinSlots(inst, part) {
      const allPins = Array.isArray(part?.pins) ? part.pins : [];
      const { w, h, twoCol } = this._instanceCardMetrics(part, inst);
      const [x0] = this._getInstanceWorldPos2D(inst);
      if (part?.type === "max7219") {
        // §42.8: 5-pin header on left (VCC GND DIN CS CLK), decorative DOUT on right
        const leftPins = allPins.filter((p) => !p.visual_only);
        const rightPins = allPins.filter((p) => p.visual_only);
        const out = leftPins.map((p, idx) => ({
          pin: p,
          lx: -w / 2,
          ly: -h / 2 + 19 + idx * 9,
          side: "left",
        }));
        rightPins.forEach((p, idx) => {
          out.push({
            pin: p,
            lx: w / 2,
            ly: idx * 9,
            side: "right",
          });
        });
        return out;
      }
      if (part?.type === "mcp3008") {
        // §42.8: power + SPI header on left, analog probe channels CH0..CH7 on right
        const leftPins = allPins.filter((p) => !p.probe);
        const rightPins = allPins.filter((p) => p.probe);
        const out = [];
        leftPins.forEach((p, idx) => {
          out.push({
            pin: p,
            lx: -w / 2,
            ly: -h / 2 + 21 + idx * 9.5,
            side: "left",
          });
        });
        rightPins.forEach((p, idx) => {
          out.push({
            pin: p,
            lx: w / 2,
            ly: -h / 2 + 19 + idx * 9.2,
            side: "right",
          });
        });
        return out;
      }
      if (!twoCol) {
        const pinSideLeft = x0 >= 0;
        const lx = pinSideLeft ? -w / 2 : w / 2;
        return allPins.map((p, idx) => ({
          pin: p,
          lx,
          ly: -h / 2 + 20 + idx * 9,
          side: pinSideLeft ? "left" : "right",
        }));
      }
      const topPins = allPins.filter((p) => !p.ext_pin);
      const extPins = allPins.filter((p) => p.ext_pin);
      const half = Math.ceil(extPins.length / 2);
      const out = [];
      const topCount = Math.max(1, topPins.length);
      const topSpan = Math.min(w - 24, (topCount - 1) * 19);
      topPins.forEach((p, i) => {
        const lx = topCount === 1 ? 0 : -topSpan / 2 + (i * topSpan) / (topCount - 1);
        out.push({ pin: p, lx, ly: -h / 2, side: "top" });
      });
      const pitchY = 9.4;
      const startY = -h / 2 + 32;
      extPins.forEach((p, i) => {
        const isLeft = i < half;
        const row = isLeft ? i : i - half;
        out.push({
          pin: p,
          lx: isLeft ? -w / 2 : w / 2,
          ly: startY + row * pitchY,
          side: isLeft ? "left" : "right",
        });
      });
      return out;
    }

    _getInstancePinWorldPos(inst, part, role) {
      const slots = this._computeInstancePinSlots(inst, part);
      const found = slots.find((s) => s.pin.role === role) || slots[0];
      const [x0, y0] = this._getInstanceWorldPos2D(inst);
      if (!found) return { x: x0, y: y0 };
      const rot = this._getInstanceWorldRot2D(inst);
      const [rx, ry] = rotatePoint(found.lx, found.ly, rot);
      return { x: x0 + rx, y: y0 + ry };
    }

    render() {
      if (!this.svg || !this.store) return;
      const pinPressFresh = Boolean(
        this._activePinPress && performance.now() - this._activePinPress.startedAt < 1500
      );
      if (pinPressFresh || this.dragState) {
        this._renderDeferred = true;
        return;
      }
      if (this._activePinPress && !pinPressFresh) {
        this._activePinPress = null;
      }
      this._renderDeferred = false;
      this._renderSeq += 1;
      const profile = this.store.profile;
      const isGenericBoard = Boolean(profile) && (!Array.isArray(profile.pins) || profile.pins.length === 0);
      if (isGenericBoard) {
        this.container.hidden = true;
        return;
      }
      this.container.hidden = !this.active;

      this.svg.setAttribute("viewBox", `${this.viewBox.x} ${this.viewBox.y} ${this.viewBox.w} ${this.viewBox.h}`);
      this.svg.textContent = "";

      // Background grid (theme-aware contrast for light & dark themes)
      const light = isLightTheme();
      const defs = svgEl("defs");
      const pat = svgEl("pattern", {
        id: "wb2d-grid",
        width: 20,
        height: 20,
        patternUnits: "userSpaceOnUse",
      });
      pat.appendChild(
        svgEl("path", {
          d: "M 20 0 L 0 0 0 20",
          fill: "none",
          stroke: light ? "rgba(100,116,139,0.28)" : "rgba(148,163,184,0.11)",
          "stroke-width": light ? 0.7 : 0.6,
        })
      );
      defs.appendChild(pat);
      this.svg.appendChild(defs);

      this.svg.appendChild(
        svgEl("rect", {
          x: this.viewBox.x - 400,
          y: this.viewBox.y - 400,
          width: this.viewBox.w + 800,
          height: this.viewBox.h + 800,
          fill: "url(#wb2d-grid)",
          "data-wb-bg": "1",
        })
      );

      // Empty table in 2D mode: draw clean grid & any decorative objects, then return
      if (!profile) {
        const objectsLayer = svgEl("g", { class: "wb2d-objects-layer" });
        this.svg.appendChild(objectsLayer);
        for (const obj of this.store.getObjects?.() || []) {
          this._renderObject2D(objectsLayer, obj);
        }
        return;
      }

      const isMulti = Boolean(this.store.isMultiMode?.());
      const nodeEntries = isMulti
        ? this.store.nodes().map((n) => {
            const ns = this.store.getNodeState(n.id);
            const prof = ns?.profile || profile;
            return { id: n.id, name: n.name || n.id, profile: prof, layout: this._computeBoardLayout(prof), ns };
          })
        : [{ id: "main", name: profile.name || "main", profile, layout: this._computeBoardLayout(profile), ns: null }];
      const layoutByNode = new Map(nodeEntries.map((ne) => [ne.id, ne]));
      this._layoutByNode = layoutByNode;

      const objectsLayer = svgEl("g", { class: "wb2d-objects-layer" });
      const wiresLayer = svgEl("g", { class: "wb2d-wires-layer" });
      const boardLayer = svgEl("g", { class: "wb2d-board-layer" });
      const partsLayer = svgEl("g", { class: "wb2d-parts-layer" });
      const previewLayer = svgEl("g", { class: "wb2d-preview-layer" });
      this._wiresLayer = wiresLayer;
      this.svg.append(objectsLayer, wiresLayer, boardLayer, partsLayer, previewLayer);

      // 0. Draw decorative objects (enclosures/shells) in top-down footprint (§18.4)
      for (const obj of this.store.getObjects?.() || []) {
        this._renderObject2D(objectsLayer, obj);
      }

      // 1. Draw board(s) at world 2D pos (with node label badge in multi-mode, §23.6)
      this._onboardWs2812SvgNodes.clear();
      for (const ne of nodeEntries) {
        this._renderBoard(boardLayer, ne.profile, ne.layout, ne.id, ne.name, isMulti);
      }

      // 2. Build lookup maps for issues & unsupported features
      const issuesBySlot = new Map();
      for (const ne of nodeEntries) {
        const issList = ne.ns ? ne.ns.issues || [] : this.store.issues || [];
        for (const iss of issList) {
          if (iss && iss.slot) {
            const sk = isMulti ? `${ne.id}:${iss.slot}` : iss.slot;
            if (!issuesBySlot.has(sk)) issuesBySlot.set(sk, []);
            issuesBySlot.get(sk).push(iss);
          }
        }
      }

      const engine = this.getEngine();
      const unsupportedSet = new Set(
        this.store.getUnsupportedInstances(engine, profile).map((x) => x.inst.id)
      );

      // 3. Draw signal wires across all nodes
      this._lastIssuesBySlot = issuesBySlot;
      this._renderWires(wiresLayer, layoutByNode, issuesBySlot, isMulti);

      // 4. Draw instances
      this._ws2812SvgNodes.clear();
      this._ds18b20SvgLabels.clear();
      this._max7219SvgNodes.clear();
      const instances = this.store.scene.instances || [];
      for (const inst of instances) {
        this._renderInstance(partsLayer, inst, issuesBySlot, unsupportedSet);
      }

      // 4b. Live dashed preview wire during 2D click-to-wire (U1b #4)
      this._wirePreviewLine = null;
      if (this.wiringStart) {
        const sp = this._getWiringStartWorldPos();
        if (sp) {
          const line = svgEl("line", {
            x1: sp.x.toFixed(1),
            y1: sp.y.toFixed(1),
            x2: sp.x.toFixed(1),
            y2: sp.y.toFixed(1),
            class: "wb2d-wire-preview",
            "pointer-events": "none",
          });
          line.style.display = "none";
          previewLayer.appendChild(line);
          this._wirePreviewLine = line;
        }
      }

      // 5. Render inspector bar for selected instance or wire
      this._renderInspector(profile);
    }

    _renderObject2D(layer, obj) {
      const [w, h] = this._getObjectSize2D(obj);
      const [x, y] = this._getObjectWorldPos2D(obj);
      const rot = this._getObjectWorldRot2D(obj);
      const isSelected = this.store.selectedObjectId === obj.id;
      const isPrim = Boolean(obj.prim && typeof obj.prim === "object");
      const isVisual = isPrim && obj.prim.type === "visual";
      const isAttached = Boolean(obj.attach);
      const isStanding = Math.abs((Number(obj.tilt) || 0) % 180) === 90;

      const g = svgEl("g", {
        class: `wb2d-object${isSelected ? " is-selected" : ""}${isVisual ? " is-visual" : ""}`,
        transform: `translate(${x}, ${y}) rotate(${rot})`,
        "data-obj-id": obj.id,
      });

      let fill = "rgba(30, 41, 59, 0.36)";
      let stroke = isSelected ? "#38bdf8" : "#64748b";
      let dash = "6 4";
      if (isVisual) {
        fill = "rgba(245, 158, 11, 0.14)";
        stroke = isSelected ? "#38bdf8" : "#f59e0b";
        dash = "4 3";
      } else if (isPrim) {
        const mat = obj.prim.material || "foam";
        if (mat === "acrylic") {
          fill = "rgba(125, 211, 252, 0.16)";
          stroke = isSelected ? "#38bdf8" : "#7dd3fc";
          dash = "none";
        } else if (mat === "mdf") {
          fill = "rgba(196, 154, 108, 0.32)";
          stroke = isSelected ? "#38bdf8" : "#c49a6c";
          dash = "none";
        } else if (mat === "foam") {
          fill = "rgba(246, 247, 249, 0.22)";
          stroke = isSelected ? "#38bdf8" : "#cbd5e1";
          dash = "none";
        } else {
          fill = "rgba(51, 65, 85, 0.42)";
          stroke = isSelected ? "#38bdf8" : "#94a3b8";
          dash = "none";
        }
      }

      g.appendChild(
        svgEl("rect", {
          x: -w / 2,
          y: -h / 2,
          width: w,
          height: h,
          rx: isPrim ? 2 : 8,
          fill,
          stroke,
          "stroke-width": isSelected ? 2.2 : 1.4,
          ...(dash !== "none" ? { "stroke-dasharray": dash } : {}),
        })
      );

      const title = svgEl("text", {
        x: isVisual ? 0 : -w / 2 + 6,
        y: isVisual ? -1 : -h / 2 + 12,
        "text-anchor": isVisual ? "middle" : "start",
        fill: isVisual ? "#fde68a" : "#bae6fd",
        "font-size": isVisual ? "8.5" : "9.5",
        "font-weight": "700",
        "font-family": "ui-monospace, Consolas, monospace",
      });
      const pinPrefix = isAttached ? "📌 " : "";
      title.textContent = isVisual
        ? `${pinPrefix}${obj.name}`
        : `${pinPrefix}${isPrim ? "📐" : "📦"} ${obj.name}${isStanding ? " [đứng]" : ""} (${w}×${h} mm)`;
      g.appendChild(title);

      if (isVisual) {
        const sub = svgEl("text", {
          x: 0,
          y: 8,
          "text-anchor": "middle",
          fill: "#fbbf24",
          "font-size": "7.5",
          "font-family": "ui-monospace, Consolas, monospace",
        });
        sub.textContent = "chưa mô phỏng";
        g.appendChild(sub);
      }

      g.addEventListener("pointerdown", (e) => {
        if (e.button !== 0 && e.pointerType === "mouse") return;
        e.stopPropagation();
        this.store.selectObject(obj.id);
        if (isAttached) return;
        const pt = this._clientToSvg(e.clientX, e.clientY);
        this.dragState = {
          kind: "object",
          objId: obj.id,
          startSvgX: pt.x,
          startSvgY: pt.y,
          origX: x,
          origY: y,
          curX: x,
          curY: y,
          rot,
          moved: false,
          pointerId: e.pointerId,
          groupEl: g,
        };
        try {
          this.svg.setPointerCapture(e.pointerId);
        } catch (_err) {}
      });

      layer.appendChild(g);
    }

    _renderBoard(layer, profile, layout, nodeId = "main", nodeName = "", isMulti = false) {
      const { bw, bh, pitch = 7.2, pinPos, railPos } = layout;
      const isDenseBoard = pitch < 6;
      const bEntry = this.store.getBoardSceneEntry ? this.store.getBoardSceneEntry(nodeId) : this.store.scene.board;
      const [bx, by] = this._getBoardWorldPos2D(nodeId);
      const bAtt = bEntry?.attach;
      const bObj = bAtt?.object ? this.store.getObject?.(bAtt.object) : null;
      const brot = ((Number(bEntry?.rot) || 0) + (Number(bAtt?.spin) || 0) + this._getObjectWorldRot2D(bObj)) % 360;
      const isBoardSel = Boolean(
        this.store.selectedBoard && (!isMulti || (this.store.selectedBoardNodeId || this.store.getActiveNodeId()) === nodeId)
      );
      const g = svgEl("g", {
        class: `wb2d-board${isBoardSel ? " is-selected" : ""}${isDenseBoard ? " is-dense" : ""}`,
        transform: `translate(${bx}, ${by}) rotate(${brot})`,
        "data-board-node": nodeId,
        ...(profile?.layout?.model ? { "data-board-model": profile.layout.model } : {}),
      });
      g.addEventListener("dblclick", (e) => {
        e.stopPropagation();
        if (isMulti && this.store?.setActiveNode) this.store.setActiveNode(nodeId);
        window.__vhalStudio?.openDockTab?.("code", true);
      });

      g.appendChild(
        svgEl("rect", {
          x: -bw / 2,
          y: -bh / 2,
          width: bw,
          height: bh,
          rx: 5,
          class: "wb2d-board-pcb",
          ...(isBoardSel ? { stroke: "#38bdf8", "stroke-width": "2" } : {}),
        })
      );

      if (profile?.layout?.model === "nucleo144") {
        // Subtle Nucleo-144 ST-LINK divider and onboard LED legend in center of 2D PCB (avoids pin columns)
        g.appendChild(
          svgEl("line", {
            x1: -bw / 2 + 18,
            y1: -bh / 2 + 11,
            x2: bw / 2 - 18,
            y2: -bh / 2 + 11,
            stroke: "#64748b",
            "stroke-width": 0.75,
            "stroke-dasharray": "2,2",
          })
        );
        const stLbl = svgEl("text", {
          x: 0,
          y: -bh / 2 + 8.5,
          "text-anchor": "middle",
          fill: "#94a3b8",
          "font-size": "4.6",
          "font-weight": "700",
        });
        stLbl.textContent = "ST-LINK";
        g.appendChild(stLbl);

        const onboardLeds2d = (Array.isArray(profile?.layout?.parts) ? profile.layout.parts : []).filter(
          (p) => String(p?.kind || "").toLowerCase() === "led" && p?.pin
        );
        if (onboardLeds2d.length > 0) {
          const ledRowG = svgEl("g", { class: "wb2d-nucleo144-leds", transform: `translate(0, ${bh / 2 - 14})` });
          const span = Math.min(26, (onboardLeds2d.length - 1) * 10);
          onboardLeds2d.forEach((lp, idx) => {
            const lx = onboardLeds2d.length === 1 ? 0 : -span / 2 + (idx * span) / (onboardLeds2d.length - 1);
            const dot = svgEl("circle", {
              cx: lx,
              cy: 0,
              r: 2.3,
              fill: /^#[0-9a-f]{6}$/i.test(String(lp.color || "")) ? lp.color : "#22c55e",
              stroke: "#0f172a",
              "stroke-width": 0.55,
              "data-onboard-led": lp.name || `LD${idx + 1}`,
              "data-onboard-led-pin": lp.pin,
            });
            const tip = svgEl("title");
            tip.textContent = `${lp.name || `LD${idx + 1}`} (${lp.pin})`;
            dot.appendChild(tip);
            ledRowG.appendChild(dot);
          });
          g.appendChild(ledRowG);
        }
      }

      // Board title ABOVE board rectangle so it never overlaps pin rows (U1b #9.2)
      const titleOffsetY = isMulti ? -bh / 2 - 28 : -bh / 2 - 18;
      const subOffsetY = isMulti ? -bh / 2 - 18 : -bh / 2 - 8;

      if (isMulti) {
        const badgeW = Math.max(66, Math.min(130, (nodeName || nodeId).length * 6.5 + 16));
        g.appendChild(
          svgEl("rect", {
            x: -badgeW / 2,
            y: -bh / 2 - 48,
            width: badgeW,
            height: 15,
            rx: 4,
            fill: isBoardSel ? "#0e7490" : "#0f172a",
            stroke: isBoardSel ? "#38bdf8" : "#64748b",
            "stroke-width": 1,
          })
        );
        const nl = svgEl("text", {
          x: 0,
          y: -bh / 2 - 38,
          "text-anchor": "middle",
          fill: "#f8fafc",
          "font-size": "8.5",
          "font-weight": "700",
          "font-family": "system-ui, sans-serif",
        });
        nl.textContent = (nodeName || nodeId).slice(0, 20);
        g.appendChild(nl);
      }

      const title = svgEl("text", {
        x: 0,
        y: titleOffsetY,
        "text-anchor": "middle",
        class: "wb2d-board-title",
      });
      title.textContent = (profile.name || profile.id || "BOARD").slice(0, 24);
      g.appendChild(title);

      const sub = svgEl("text", {
        x: 0,
        y: subOffsetY,
        "text-anchor": "middle",
        class: "wb2d-board-sub",
      });
      sub.textContent = bAtt
        ? `📌 ${bAtt.mount ? `${bAtt.object}.${bAtt.mount.replace(/^mount_/i, "")}` : `mặt ${bAtt.object}`}`
        : isMulti
        ? `${nodeId} · ${profile.id}`
        : `${profile.id}`;
      g.appendChild(sub);

      // Phase M2 (§37.5): Onboard WS2812 RGB LED indicator in center of 2D PCB
      const onboardWsPart = Array.isArray(profile?.layout?.parts)
        ? profile.layout.parts.find((p) => String(p?.kind || "").toLowerCase() === "ws2812" && p?.pin)
        : null;
      if (onboardWsPart) {
        const initHex = this._resolveOnboardWs2812Hex(nodeId, profile, onboardWsPart.pin);
        const lit = initHex !== "000000";
        const rgbG = svgEl("g", {
          class: "wb2d-onboard-ws2812",
          "data-board-node": nodeId,
          "data-onboard-ws2812-pin": onboardWsPart.pin,
          transform: `translate(0, ${Math.min(18, bh * 0.14)})`,
        });
        rgbG.appendChild(
          svgEl("rect", {
            x: -7,
            y: -7,
            width: 14,
            height: 14,
            rx: 3,
            fill: "#f8fafc",
            stroke: "#64748b",
            "stroke-width": 0.9,
          })
        );
        const dot = svgEl("circle", {
          cx: 0,
          cy: 0,
          r: 4.4,
          fill: lit ? `#${initHex}` : "#1e293b",
          stroke: lit ? "#f8fafc" : "#475569",
          "stroke-width": 0.9,
          class: `wb2d-onboard-rgb-dot${lit ? " is-lit" : ""}`,
          "data-rgb": initHex,
        });
        const tip = svgEl("title");
        tip.textContent = `RGB ${onboardWsPart.pin}: #${initHex.toUpperCase()}`;
        dot.appendChild(tip);
        rgbG.appendChild(dot);
        const rgbLbl = svgEl("text", {
          x: 0,
          y: 13.5,
          "text-anchor": "middle",
          fill: "#94a3b8",
          "font-size": "5.2",
          "font-weight": "700",
        });
        rgbLbl.textContent = `RGB (${onboardWsPart.pin})`;
        rgbG.appendChild(rgbLbl);
        g.appendChild(rgbG);
        this._onboardWs2812SvgNodes.set(nodeId, {
          nodeId,
          profile,
          pin: onboardWsPart.pin,
          dot,
          lastRgb: initHex,
        });
      }

      // Phase G4a/G4b (§27.5, §28.5): 2D ESP-NOW radio wave & Wi-Fi status icons
      const rSt = this.radioStatusByNode?.get(nodeId);
      if (rSt?.on === true) {
        const rg = svgEl("g", {
          class: "wb2d-radio-badge",
          "data-board-node": nodeId,
          transform: `translate(${-bw / 2 + 12}, ${-bh / 2 + 12})`,
        });
        rg.appendChild(svgEl("circle", { cx: 0, cy: 0, r: 7.5, fill: "#0284c7", stroke: "#e0f2fe", "stroke-width": 1.2 }));
        rg.appendChild(svgEl("circle", { cx: 0, cy: 0, r: 1.5, fill: "#ffffff" }));
        rg.appendChild(svgEl("path", { d: "M -4 -3 A 5 5 0 0 0 -4 3 M 4 -3 A 5 5 0 0 1 4 3", fill: "none", stroke: "#ffffff", "stroke-width": 1.3, "stroke-linecap": "round" }));
        g.appendChild(rg);
      }
      const nSt = this.netStatusByNode?.get(nodeId);
      const wState = nSt?.state || "";
      if (wState === "connected" || wState === "connecting" || wState === "wrong_pass" || wState === "no_ssid") {
        const bgMap = { connected: "#16a34a", connecting: "#0284c7", wrong_pass: "#dc2626", no_ssid: "#d97706" };
        const wg = svgEl("g", {
          class: `wb2d-wifi-badge is-${wState}`,
          "data-board-node": nodeId,
          "data-wifi-state": wState,
          transform: `translate(${bw / 2 - 12}, ${-bh / 2 + 12})`,
        });
        wg.appendChild(svgEl("circle", { cx: 0, cy: 0, r: 7.5, fill: bgMap[wState] || "#475569", stroke: "#f8fafc", "stroke-width": 1.2 }));
        wg.appendChild(svgEl("path", { d: "M -4.2 -0.5 A 5.8 5.8 0 0 1 4.2 -0.5 M -2.4 1.6 A 3.4 3.4 0 0 1 2.4 1.6", fill: "none", stroke: "#ffffff", "stroke-width": 1.3, "stroke-linecap": "round" }));
        wg.appendChild(svgEl("circle", { cx: 0, cy: 3.8, r: 1.2, fill: "#ffffff" }));
        g.appendChild(wg);
      }

      // Phase H2 (§29.5): Distinct "Cấu hình" badge on board when pin/clock config has issues
      const cfgSt = this.configStatusByNode?.get(nodeId);
      if (cfgSt && cfgSt.count > 0) {
        const isErr = cfgSt.level === "error";
        const label = `⚙ Cấu hình (${cfgSt.count})`;
        const pillW = Math.max(66, label.length * 4.8 + 12);
        const cg = svgEl("g", {
          class: `wb2d-config-badge is-${isErr ? "error" : "warning"}`,
          "data-board-node": nodeId,
          "data-config-level": isErr ? "error" : "warning",
          "data-config-count": String(cfgSt.count),
          transform: `translate(0, ${-bh / 2 + 11})`,
        });
        const titleEl = svgEl("title");
        titleEl.textContent = `Cấu hình chân/clock: ${cfgSt.errors || 0} lỗi, ${cfgSt.warnings || 0} cảnh báo — Click để mở tab Cấu hình`;
        cg.appendChild(titleEl);
        cg.appendChild(
          svgEl("rect", {
            x: -pillW / 2,
            y: -7.5,
            width: pillW,
            height: 15,
            rx: 7.5,
            fill: isErr ? "#5b21b6" : "#3730a3",
            stroke: isErr ? "#f87171" : "#fbbf24",
            "stroke-width": 1.3,
          })
        );
        const ct = svgEl("text", {
          x: 0,
          y: 2.5,
          "text-anchor": "middle",
          fill: "#ffffff",
          "font-size": "7.5",
          "font-weight": "700",
        });
        ct.textContent = label;
        cg.appendChild(ct);
        cg.addEventListener("pointerdown", (e) => {
          e.stopPropagation();
        });
        cg.addEventListener("click", (e) => {
          e.stopPropagation();
          if (isMulti) this.store.selectBoardNode?.(nodeId);
          else this.store.selectBoard?.(true);
          window.__vhalStudio?.openToolPanel?.("config");
        });
        g.appendChild(cg);
      }

      g.addEventListener("pointerdown", (e) => {
        if (e.button !== 0 && e.pointerType === "mouse") return;
        e.stopPropagation();
        if (isMulti) this.store.selectBoardNode?.(nodeId);
        else this.store.selectBoard?.(true);
        if (bAtt) return; // attached board follows its parent object
        const pt = this._clientToSvg(e.clientX, e.clientY);
        this.dragState = {
          kind: "board",
          nodeId,
          startSvgX: pt.x,
          startSvgY: pt.y,
          origX: bx,
          origY: by,
          curX: bx,
          curY: by,
          rot: brot,
          moved: false,
          pointerId: e.pointerId,
          groupEl: g,
        };
        try {
          this.svg.setPointerCapture(e.pointerId);
        } catch (_err) {}
      });

      // Power rails on top edge (from profile.power_rails or default 3V3 / 5V / GND) — clickable + hover tooltip (U1b #4)
      const boardRails = Array.isArray(layout.rails) && layout.rails.length > 0 ? layout.rails : POWER_RAILS;
      for (const rail of boardRails) {
        const rp = railPos[rail];
        const railValid = this.wiringStart?.kind === "instPin"
          ? this._isBoardPinValidTarget(this.wiringStart, nodeId, rail, null, true)
          : false;
        const railSource = this.wiringStart?.kind === "boardPin" && this.wiringStart.nodeId === nodeId && this.wiringStart.pinName === rail;
        const railDim = Boolean(this.wiringStart?.kind === "instPin" && !railValid);
        const railPad = svgEl("circle", {
          cx: rp.x,
          cy: rp.y,
          r: railValid || railSource ? 3.2 : 2.3,
          fill: POWER_RAIL_COLORS[rail],
          stroke: railValid ? "#22d3ee" : railSource ? "#38bdf8" : "#0b1120",
          "stroke-width": railValid || railSource ? 1.5 : 0.8,
          class: `wb2d-rail-pad${railValid ? " is-wire-valid" : ""}${railSource ? " is-wire-source" : ""}${railDim ? " is-wire-dim" : ""}`,
        });
        g.appendChild(railPad);
        const railHit = svgEl("circle", {
          cx: rp.x,
          cy: rp.y,
          r: 5.2,
          fill: "transparent",
          class: "wb2d-pin-hit",
          "data-pin-kind": "rail",
          "data-board-node": nodeId,
          "data-board-pin": rail,
        });
        railHit.addEventListener("pointerdown", (e) => {
          if (e.button !== 0 && e.pointerType === "mouse") return;
          e.stopPropagation();
          this._beginPinPress(e);
        });
        railHit.addEventListener("click", (e) => {
          e.stopPropagation();
          this._runPinClick(() => this._handleBoardPinClick(nodeId, rail, null, true));
        });
        railHit.addEventListener("pointerenter", (e) => {
          this._showPinTooltip(e.clientX, e.clientY, this._formatBoardPinTooltip(nodeId, rail, null, true));
        });
        railHit.addEventListener("pointermove", (e) => {
          this._showPinTooltip(e.clientX, e.clientY, this._formatBoardPinTooltip(nodeId, rail, null, true));
        });
        railHit.addEventListener("pointerleave", () => this._hidePinTooltip());
        g.appendChild(railHit);
        const railElec = (this.store.getElectricalItemsForPin?.(nodeId, rail) || []).filter(
          (i) => i.level === "danger" || i.level === "error" || i.level === "warning"
        );
        if (railElec.length > 0) {
          const isD = railElec.some((i) => i.level === "danger" || i.level === "error");
          const b = svgEl("circle", {
            cx: rp.x + 3.8,
            cy: rp.y - 3.2,
            r: 3.1,
            fill: isD ? "#dc2626" : "#f59e0b",
            stroke: isD ? "#fef2f2" : "#0f172a",
            "stroke-width": 0.7,
            class: `wb2d-pin-elec-badge ${isD ? "is-danger" : "is-warning"}`,
            "data-elec-level": isD ? "danger" : "warning",
          });
          const bt = svgEl("title");
          bt.textContent = railElec.map((i) => i.message).join("\n");
          b.appendChild(bt);
          g.appendChild(b);
        }
        const rt = svgEl("text", {
          x: rp.x,
          y: rp.y + 8,
          "text-anchor": "middle",
          class: `wb2d-rail-label${railDim ? " is-wire-dim" : ""}`,
        });
        rt.textContent = rail;
        g.appendChild(rt);
      }

      // Active pins connected in this node's connections
      const ns = isMulti ? this.store.getNodeState(nodeId) : null;
      const nodeConns = ns ? ns.connections || [] : this.store.connections || [];
      const usedPins = new Set(nodeConns.map((c) => c.pin));

      for (const [pinName, info] of pinPos.entries()) {
        const isUsed = usedPins.has(pinName);
        const isSource = this.wiringStart?.kind === "boardPin" && this.wiringStart.nodeId === nodeId && this.wiringStart.pinName === pinName;
        const isValid = this.wiringStart?.kind === "instPin"
          ? this._isBoardPinValidTarget(this.wiringStart, nodeId, pinName, info.pinInfo, false)
          : Boolean(this.wiringStart?.kind === "boardPin" && isMulti && this.wiringStart.nodeId !== nodeId);
        const isDim = Boolean(this.wiringStart && !isSource && !isValid);
        const hasOnboard = Boolean(info.pinInfo?.onboard);
        const padCls = [
          "wb2d-pin-pad",
          isUsed ? "is-used" : "",
          hasOnboard ? "is-onboard" : "",
          isValid ? "is-wire-valid" : "",
          isSource ? "is-wire-source" : "",
          isDim ? "is-wire-dim" : "",
        ].filter(Boolean).join(" ");
        const padR = isDenseBoard
          ? (isValid || isSource ? 2.5 : isUsed ? 1.85 : 1.35)
          : (isValid || isSource ? 3.1 : isUsed ? 2.2 : 1.6);
        const hitR = isDenseBoard ? Math.max(2.3, pitch * 0.45) : 4.8;
        g.appendChild(
          svgEl("circle", {
            cx: info.x,
            cy: info.y,
            r: padR,
            class: padCls,
            "data-board-pin": pinName,
            ...(hasOnboard ? { "data-onboard": info.pinInfo.onboard } : {}),
          })
        );
        const pinHit = svgEl("circle", {
          cx: info.x,
          cy: info.y,
          r: hitR,
          fill: "transparent",
          class: `wb2d-pin-hit${hasOnboard ? " is-onboard" : ""}${isValid ? " is-wire-valid" : ""}${isDim ? " is-wire-dim" : ""}`,
          "data-pin-kind": "board",
          "data-board-node": nodeId,
          "data-board-pin": pinName,
          ...(hasOnboard ? { "data-onboard": info.pinInfo.onboard } : {}),
        });
        pinHit.addEventListener("pointerdown", (e) => {
          if (e.button !== 0 && e.pointerType === "mouse") return;
          e.stopPropagation();
          this._beginPinPress(e);
        });
        pinHit.addEventListener("click", (e) => {
          e.stopPropagation();
          this._runPinClick(() => this._handleBoardPinClick(nodeId, pinName, info.pinInfo, false));
        });
        pinHit.addEventListener("pointerenter", (e) => {
          this._showPinTooltip(e.clientX, e.clientY, this._formatBoardPinTooltip(nodeId, pinName, info.pinInfo, false));
        });
        pinHit.addEventListener("pointermove", (e) => {
          this._showPinTooltip(e.clientX, e.clientY, this._formatBoardPinTooltip(nodeId, pinName, info.pinInfo, false));
        });
        pinHit.addEventListener("pointerleave", () => this._hidePinTooltip());
        g.appendChild(pinHit);
        const pinElec = (this.store.getElectricalItemsForPin?.(nodeId, pinName) || []).filter(
          (i) => i.level === "danger" || i.level === "error" || i.level === "warning"
        );
        if (pinElec.length > 0) {
          const isD = pinElec.some((i) => i.level === "danger" || i.level === "error");
          const bx = info.side === "left" ? info.x - 4.5 : info.x + 4.5;
          const b = svgEl("circle", {
            cx: bx,
            cy: info.y,
            r: 2.8,
            fill: isD ? "#dc2626" : "#f59e0b",
            stroke: isD ? "#fef2f2" : "#0f172a",
            "stroke-width": 0.6,
            class: `wb2d-pin-elec-badge ${isD ? "is-danger" : "is-warning"}`,
            "data-elec-level": isD ? "danger" : "warning",
            "data-elec-pin": pinName,
          });
          const bt = svgEl("title");
          bt.textContent = pinElec.map((i) => i.message).join("\n");
          b.appendChild(bt);
          g.appendChild(b);
        }
        const txt = svgEl("text", {
          x: info.side === "left" ? info.x + (isDenseBoard ? 3.8 : 4.5) : info.x - (isDenseBoard ? 3.8 : 4.5),
          y: info.y + (isDenseBoard ? 1.5 : 2),
          "text-anchor": info.side === "left" ? "start" : "end",
          class: `wb2d-pin-label${isUsed ? " is-used" : ""}${hasOnboard ? " is-onboard" : ""}${isValid ? " is-wire-valid" : ""}${isDim ? " is-wire-dim" : ""}`,
          ...(isDenseBoard ? { "font-size": "4.3" } : {}),
        });
        txt.textContent = pinName;
        g.appendChild(txt);
      }

      layer.appendChild(g);
    }

    _renderWires(layer, layoutByNode, issuesBySlot, isMulti = false) {
      const wireStyleByKey = new Map();
      const powerWires = [];
      for (const w of this.store.scene.wires || []) {
        if (!w || !w.inst || !w.role) continue;
        if (w.to) {
          powerWires.push(w);
        } else {
          wireStyleByKey.set(`${w.inst}:${w.role}`, w);
        }
      }

      const toBoardWorldForNode = (nid, lx, ly) => {
        const bEntry = this.store.getBoardSceneEntry ? this.store.getBoardSceneEntry(nid) : this.store.scene.board;
        const [bx, by] = this._getBoardWorldPos2D(nid);
        const bAtt = bEntry?.attach;
        const bObj = bAtt?.object ? this.store.getObject?.(bAtt.object) : null;
        const brot = ((Number(bEntry?.rot) || 0) + (Number(bAtt?.spin) || 0) + this._getObjectWorldRot2D(bObj)) % 360;
        const [rx, ry] = rotatePoint(lx, ly, brot);
        return { x: bx + rx, y: by + ry };
      };

      for (const [nid, ne] of layoutByNode.entries()) {
        const nodeConns = ne.ns ? ne.ns.connections || [] : this.store.connections || [];
        for (const conn of nodeConns) {
          const inst = this.store.getInstanceBySlot(conn.slot, nid);
          if (!inst) continue;
          const part = this.store.getPartDef(inst.type);
          let p2 = null;
          const expMatch = this.store.findExpanderForExtPin?.(conn.pin, nid);
          if (expMatch) {
            p2 = this._getInstancePinWorldPos(expMatch.inst, expMatch.part, expMatch.role);
          } else {
            const boardPin = ne.layout.pinPos.get(conn.pin);
            if (boardPin) p2 = toBoardWorldForNode(nid, boardPin.x, boardPin.y);
          }
          if (!p2) continue;

          const p1 = this._getInstancePinWorldPos(inst, part, conn.role);
          const key = `${inst.id}:${conn.role}`;
          const style = wireStyleByKey.get(key);
          const sk = isMulti ? `${nid}:${conn.slot}` : conn.slot;
          const hasErr = (issuesBySlot.get(sk) || []).some(
            (iss) => iss.level === "error" && (!iss.role || iss.role === conn.role)
          );

          const color = hasErr ? "#ef4444" : style?.color || hashColor(`${nid}:${conn.slot}:${conn.role}`);
          const pts = this._buildWirePoints(p1, p2, style?.via);
          const d = pts.map((p, i) => `${i === 0 ? "M" : "L"} ${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join(" ");

          const isSel = this.selectedWireKey === key;
          const path = svgEl("path", {
            d,
            fill: "none",
            stroke: color,
            "stroke-width": isSel ? 2.6 : 1.7,
            "stroke-linecap": "round",
            "stroke-linejoin": "round",
            class: `wb2d-wire${hasErr ? " is-error" : ""}${isSel ? " is-selected" : ""}`,
            "data-wire-key": key,
          });
          path.addEventListener("click", (e) => {
            e.stopPropagation();
            this.selectedWireKey = key;
            this.store.selectInstance(inst.id);
          });
          layer.appendChild(path);
        }
      }

      // Decorative power wires (scene.wires entries with `to: "3V3"|"5V"|"GND"`)
      const firstNid = this.store.getFirstNodeId?.() || "main";
      for (const pw of powerWires) {
        const inst = this.store.getInstance(pw.inst);
        if (!inst) continue;
        const nid = inst.node || firstNid;
        const ne = layoutByNode.get(nid) || layoutByNode.values().next().value;
        if (!ne) continue;
        const part = this.store.getPartDef(inst.type);
        const railKey = ne.layout.railPos[pw.to] ? pw.to : resolvePowerRail2D(pw.to, ne.profile);
        const rail = railKey ? ne.layout.railPos[railKey] : null;
        if (!rail) continue;

        const p1 = this._getInstancePinWorldPos(inst, part, pw.role);
        const p2 = toBoardWorldForNode(nid, rail.x, rail.y);
        const pts = this._buildWirePoints(p1, p2, pw.via);
        const d = pts.map((p, i) => `${i === 0 ? "M" : "L"} ${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join(" ");
        const color = pw.color || POWER_RAIL_COLORS[pw.to] || "#94a3b8";

        const path = svgEl("path", {
          d,
          fill: "none",
          stroke: color,
          "stroke-width": 1.4,
          "stroke-dasharray": "4 3",
          class: "wb2d-wire wb2d-power-wire",
          "data-power-wire": `${pw.inst}:${pw.role}:${pw.to}`,
        });
        const title = svgEl("title");
        title.textContent = `Dây nguồn ${pw.role.toUpperCase()} → ${pw.to}`;
        path.appendChild(title);
        layer.appendChild(path);
      }

      // Phase G2/G3 (§24.5, §25.5): Inter-board & Bus cables from system.json -> links & scene.json -> links
      const boardLinks = this.store.links ? this.store.links() : [];
      const resolveBoardPin2D = (nid, pinName) => {
        const ne = layoutByNode.get(nid);
        if (!ne) return null;
        const p = ne.layout.pinPos.get(pinName);
        if (p) return toBoardWorldForNode(nid, p.x, p.y);
        const up = String(pinName || "").toUpperCase();
        const mappedRail = resolvePowerRail2D(pinName, ne.profile);
        const rail = ne.layout.railPos[up] || (mappedRail ? ne.layout.railPos[mappedRail] : null);
        if (rail) return toBoardWorldForNode(nid, rail.x, rail.y);
        return toBoardWorldForNode(nid, 0, 0);
      };
      const resolveLinkEnd2D = (end) => {
        if (!end?.node || !end?.pin) return null;
        if (end.part) {
          const inst = this.store.getInstanceBySlot?.(end.part, end.node);
          const part = inst ? this.store.getPartDef(inst.type) : null;
          if (!inst || !part) return null;
          const pinDef =
            (part.pins || []).find((p) => String(p.bus_pin || p.role || "").toUpperCase() === String(end.pin).toUpperCase()) ||
            null;
          return this._getInstancePinWorldPos(inst, part, pinDef?.role || String(end.pin).toLowerCase());
        }
        return resolveBoardPin2D(end.node, end.pin);
      };
      const WARN_STATES_2D = new Set([
        "baud_mismatch",
        "bitrate_mismatch",
        "nack",
        "timeout",
        "no_ack",
        "incomplete",
        "no_gnd",
      ]);

      for (const lk of boardLinks) {
        if (!lk?.a?.node || !lk?.a?.pin || !lk?.b?.node || !lk?.b?.pin) continue;
        const p1 = resolveLinkEnd2D(lk.a);
        const p2 = resolveLinkEnd2D(lk.b);
        if (!p1 || !p2) continue;

        const isSel = this.store.selectedLinkId === lk.id;
        const liveState = lk.status?.state || null;
        const hasErr = Boolean((lk.errors && lk.errors.length > 0) || liveState === "conflict");
        const hasWarn = !hasErr && Boolean(WARN_STATES_2D.has(liveState) || lk.warning);
        const upA = String(lk.a.pin).toUpperCase();
        const upB = String(lk.b.pin).toUpperCase();
        const isCan = Boolean(lk.kind === "can" || lk.a?.part || lk.b?.part);
        const isGnd = !isCan && (lk.kind === "gnd" || (upA === "GND" && upB === "GND"));
        const isPower =
          !isCan &&
          (lk.kind === "power" || (!isGnd && (["3V3", "5V", "VIN"].includes(upA) || ["3V3", "5V", "VIN"].includes(upB))));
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
        const color = hasErr ? "#ef4444" : hasWarn ? "#f59e0b" : isSel ? "#38bdf8" : baseColor;

        const pts = this._buildWirePoints(p1, p2, lk.via);
        const d = pts.map((p, i) => `${i === 0 ? "M" : "L"} ${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join(" ");
        const path = svgEl("path", {
          d,
          fill: "none",
          stroke: color,
          "stroke-width": isSel ? 3.2 : 2.3,
          "stroke-linecap": "round",
          "stroke-linejoin": "round",
          ...(hasWarn ? { "stroke-dasharray": "6 3" } : {}),
          class: `wb2d-wire wb2d-board-link${hasErr ? " is-error" : ""}${hasWarn ? " is-warn" : ""}${isSel ? " is-selected" : ""}`,
          "data-link-id": lk.id,
        });
        const title = svgEl("title");
        title.textContent = `Dây ${lk.id}: ${lk.a.node}.${lk.a.pin} ↔ ${lk.b.node}.${lk.b.pin}`;
        path.appendChild(title);
        path.addEventListener("click", (e) => {
          e.stopPropagation();
          this.store.selectLink?.(lk.id);
        });
        layer.appendChild(path);

        // Draggable via handle in 2D when selected
        if (isSel) {
          const curVia =
            Array.isArray(lk.via) && lk.via.length > 0
              ? lk.via.map((pt) => [Number(pt[0]) || 0, Number(pt[1]) || 0])
              : [[Math.round((p1.x + p2.x) / 2), Math.round((p1.y + p2.y) / 2)]];
          curVia.forEach(([vx, vy], viaIdx) => {
            const handle = svgEl("circle", {
              cx: vx,
              cy: vy,
              r: 3.6,
              fill: "#38bdf8",
              stroke: "#0b1120",
              "stroke-width": 1.1,
              class: "wb2d-link-via-handle",
              "data-link-id": lk.id,
            });
            handle.addEventListener("pointerdown", (e) => {
              if (e.button !== 0) return;
              e.stopPropagation();
              const pt = this._clientToSvg(e.clientX, e.clientY);
              this.dragState = {
                kind: "linkVia",
                linkId: lk.id,
                viaIdx,
                curVia: curVia.map((v) => [...v]),
                p1,
                p2,
                pathEl: path,
                handleEl: handle,
                startSvgX: pt.x,
                startSvgY: pt.y,
                origX: vx,
                origY: vy,
                curX: vx,
                curY: vy,
                moved: false,
                pointerId: e.pointerId,
              };
              try {
                this.svg.setPointerCapture(e.pointerId);
              } catch (_err) {}
            });
            layer.appendChild(handle);
          });
        }
      }
    }

    _buildWirePoints(p1, p2, via) {
      if (Array.isArray(via) && via.length > 0) {
        return [
          [p1.x, p1.y],
          ...via.map((pt) => [Number(pt[0]) || 0, Number(pt[1]) || 0]),
          [p2.x, p2.y],
        ];
      }
      const midX = (p1.x + p2.x) / 2;
      return [
        [p1.x, p1.y],
        [midX, p1.y],
        [midX, p2.y],
        [p2.x, p2.y],
      ];
    }

    _renderInstance(layer, inst, issuesBySlot, unsupportedSet) {
      const part = this.store.getPartDef(inst.type);
      const { w, h } = this._instanceCardMetrics(part, inst);
      const [x, y] = this._getInstanceWorldPos2D(inst);
      const rot = this._getInstanceWorldRot2D(inst);
      const isDraft = inst.slot === null || inst.slot === undefined;
      const isSelected = this.store.selectedInstanceId === inst.id;
      const instIssues = inst.slot ? issuesBySlot.get(inst.slot) || [] : [];
      const hasError = instIssues.some((i) => i.level === "error");
      const isUnsupported = unsupportedSet.has(inst.id);
      const isAttached = Boolean(inst.attach);

      const g = svgEl("g", {
        class: [
          "wb2d-part",
          isDraft ? "is-draft" : "",
          isSelected ? "is-selected" : "",
          hasError ? "is-error" : "",
          isUnsupported ? "is-unsupported" : "",
        ]
          .filter(Boolean)
          .join(" "),
        transform: `translate(${x}, ${y}) rotate(${rot})`,
        "data-inst-id": inst.id,
        "data-slot": inst.slot || "",
      });

      g.appendChild(
        svgEl("rect", {
          x: -w / 2,
          y: -h / 2,
          width: w,
          height: h,
          rx: 4,
          class: "wb2d-part-body",
        })
      );

      // Part name + full technical tooltip (slot & id in <title> only, U1b #9.3, P1 §31.7)
      const fullTitle = part?.title || part?.name || inst.type;
      const cardTip = svgEl("title");
      cardTip.textContent = `${inst.name && inst.name !== fullTitle ? `${inst.name} (${fullTitle})` : fullTitle}${inst.slot ? ` · ${inst.slot}` : " · Chưa nối"} · #${inst.id}`;
      g.appendChild(cardTip);

      // Phase P1 (§31.7): recognizable 2D SVG glyphs for the 5 new parts
      if (inst.type === "joystick") {
        g.appendChild(svgEl("circle", { cx: 6, cy: 1, r: 9, fill: "rgba(15,23,42,0.45)", stroke: "#64748b", "stroke-width": 1 }));
        g.appendChild(svgEl("circle", { cx: 6, cy: 1, r: 4.5, fill: "#334155", stroke: "#94a3b8", "stroke-width": 0.9 }));
      } else if (inst.type === "limit_switch") {
        g.appendChild(svgEl("rect", { x: -2, y: -3, width: 12, height: 6, rx: 1, fill: "#334155", stroke: "#94a3b8", "stroke-width": 0.8 }));
        g.appendChild(svgEl("line", { x1: -2, y1: -5, x2: 11, y2: -7.5, stroke: "#cbd5e1", "stroke-width": 1.3 }));
        g.appendChild(svgEl("circle", { cx: 11.5, cy: -7.5, r: 1.6, fill: "#ef4444" }));
      } else if (inst.type === "hall_a3144") {
        g.appendChild(svgEl("rect", { x: 1, y: -4, width: 8, height: 7, rx: 1, fill: "#0f172a", stroke: "#38bdf8", "stroke-width": 0.9 }));
      } else if (inst.type === "vibration_sw420") {
        g.appendChild(svgEl("rect", { x: -1, y: -3.5, width: 13, height: 6, rx: 3, fill: "#2563eb", stroke: "#93c5fd", "stroke-width": 0.9 }));
      } else if (inst.type === "tilt") {
        g.appendChild(svgEl("rect", { x: 2, y: -6, width: 5, height: 11, rx: 2, fill: "#d4a84f", stroke: "#fef08a", "stroke-width": 0.8 }));
      } else if (inst.type === "bme280") {
        // Phase P2a (§32.7): purple GY-BME280 PCB + silver Bosch LGA sensor can
        g.appendChild(svgEl("rect", { x: -4, y: -7, width: 20, height: 15, rx: 2, fill: "#6d28d9", stroke: "#c4b5fd", "stroke-width": 0.9 }));
        g.appendChild(svgEl("rect", { x: 2, y: -3.5, width: 6, height: 6, rx: 0.8, fill: "#d4d4d8", stroke: "#52525b", "stroke-width": 0.7 }));
        g.appendChild(svgEl("circle", { cx: 4, cy: -1.5, r: 0.9, fill: "#18181b" }));
      } else if (inst.type === "bh1750") {
        // Phase P2a (§32.7): blue GY-302 PCB + optical photodiode dome + ADDR mark
        g.appendChild(svgEl("rect", { x: -4, y: -7, width: 20, height: 15, rx: 2, fill: "#1d4ed8", stroke: "#93c5fd", "stroke-width": 0.9 }));
        g.appendChild(svgEl("circle", { cx: 6, cy: 0, r: 4.5, fill: "#fef08a", stroke: "#f59e0b", "stroke-width": 0.9 }));
        g.appendChild(svgEl("circle", { cx: 6, cy: 0, r: 2.0, fill: "#ffffff", opacity: "0.75" }));
      } else if (inst.type === "ads1115") {
        // Phase P2b (§33): blue 10-pin ADS1115 PCB + TI ADC chip
        g.appendChild(svgEl("rect", { x: -4, y: -7, width: 20, height: 15, rx: 2, fill: "#0284c7", stroke: "#7dd3fc", "stroke-width": 0.9 }));
        g.appendChild(svgEl("rect", { x: 2, y: -3.5, width: 7, height: 7, rx: 0.8, fill: "#0f172a", stroke: "#94a3b8", "stroke-width": 0.7 }));
      } else if (inst.type === "ina219") {
        // Phase P2b (§33): purple INA219 PCB + green VIN+/VIN- screw terminal block + R100 shunt
        g.appendChild(svgEl("rect", { x: -4, y: -7, width: 20, height: 15, rx: 2, fill: "#6d28d9", stroke: "#c4b5fd", "stroke-width": 0.9 }));
        g.appendChild(svgEl("rect", { x: 0, y: -6, width: 12, height: 5.5, rx: 1, fill: "#15803d", stroke: "#86efac", "stroke-width": 0.7 }));
        g.appendChild(svgEl("circle", { cx: 3.5, cy: -3.2, r: 1.2, fill: "#facc15" }));
        g.appendChild(svgEl("circle", { cx: 8.5, cy: -3.2, r: 1.2, fill: "#facc15" }));
        g.appendChild(svgEl("rect", { x: 2, y: 1.5, width: 8, height: 4, rx: 0.6, fill: "#0f172a", stroke: "#cbd5e1", "stroke-width": 0.6 }));
      } else if (inst.type === "mcp23017") {
        // Phase P2c (§34.7): DIP-28 / SOIC-28 GPIO expander IC glyph in center of 2-column card
        g.appendChild(svgEl("rect", { x: -16, y: -12, width: 32, height: 44, rx: 2.5, fill: "#1e3a8a", stroke: "#93c5fd", "stroke-width": 0.9 }));
        g.appendChild(svgEl("rect", { x: -10, y: -5, width: 20, height: 30, rx: 1.5, fill: "#0f172a", stroke: "#64748b", "stroke-width": 0.7 }));
        g.appendChild(svgEl("circle", { cx: 0, cy: -2, r: 2.2, fill: "#334155" }));
        const icTxt = svgEl("text", { x: 0, y: 12, "text-anchor": "middle", fill: "#cbd5e1", "font-size": "5.2", "font-family": "ui-monospace, Consolas, monospace" });
        icTxt.textContent = "16×IO";
        g.appendChild(icTxt);
      } else if (inst.type === "pca9685") {
        // Phase P2c (§34.7): 16-ch PWM driver board glyph with green V+ terminal block
        g.appendChild(svgEl("rect", { x: -17, y: -12, width: 34, height: 44, rx: 2.5, fill: "#0f766e", stroke: "#5eead4", "stroke-width": 0.9 }));
        g.appendChild(svgEl("rect", { x: -11, y: -9, width: 22, height: 8, rx: 1.2, fill: "#15803d", stroke: "#86efac", "stroke-width": 0.7 }));
        g.appendChild(svgEl("circle", { cx: -5, cy: -5, r: 1.6, fill: "#facc15" }));
        g.appendChild(svgEl("circle", { cx: 5, cy: -5, r: 1.6, fill: "#facc15" }));
        g.appendChild(svgEl("rect", { x: -8, y: 4, width: 16, height: 16, rx: 1.5, fill: "#0f172a", stroke: "#64748b", "stroke-width": 0.7 }));
        const pwmTxt = svgEl("text", { x: 0, y: 14, "text-anchor": "middle", fill: "#99f6e4", "font-size": "5.2", "font-family": "ui-monospace, Consolas, monospace" });
        pwmTxt.textContent = "PWM";
        g.appendChild(pwmTxt);
      } else if (inst.type === "ds18b20") {
        // Phase P3 (§35.6): 1..4 DS18B20 stainless/TO-92 probes sharing 1-Wire bus
        const nid = inst.node || this.store.getFirstNodeId?.() || "main";
        const sensors = Math.max(1, Math.min(4, Math.round(Number(this.store.getInstancePropValue(inst, "sensors")) || 1)));
        const dsSt = this.ds18b20ByNode.get(nid) || { temps: [25000], sensors, selectedId: 0 };
        const selIdx = Math.max(0, Math.min(sensors - 1, Number(dsSt.selectedId) || 0));
        const busX = -10;
        const busW = 36;
        g.appendChild(svgEl("line", { x1: busX, y1: 6, x2: busX + busW, y2: 6, stroke: "#38bdf8", "stroke-width": 1.1 }));
        const probeEls = [];
        for (let i = 0; i < sensors; i++) {
          const px = sensors === 1 ? busX + busW / 2 : busX + 4 + (i * (busW - 8)) / (sensors - 1);
          const isCur = i === selIdx;
          const cap = svgEl("rect", {
            x: px - 3,
            y: -7,
            width: 6,
            height: 11,
            rx: 2.5,
            fill: isCur ? "#0d9488" : "#64748b",
            stroke: isCur ? "#5eead4" : "#cbd5e1",
            "stroke-width": isCur ? 1.1 : 0.7,
          });
          g.appendChild(cap);
          probeEls.push(cap);
        }
        const curMc = Number.isFinite(dsSt.temps?.[selIdx]) ? dsSt.temps[selIdx] : 25000;
        const infoTxt = svgEl("text", {
          x: 8,
          y: 14,
          "text-anchor": "middle",
          fill: "#99f6e4",
          "font-size": "4.8",
          "font-family": "ui-monospace, Consolas, monospace",
        });
        infoTxt.textContent = `${sensors}/4 · ${(curMc / 1000).toFixed(1)}°C`;
        g.appendChild(infoTxt);
        this._ds18b20SvgLabels.set(inst.id, { infoTxt, probeEls, sensors, nodeId: nid });
      } else if (inst.type === "ws2812") {
        // Phase P3 (§35.6): WS2812 strip max 8 LEDs per row, diff-updated .ws2812-pixel cells
        const nid = inst.node || this.store.getFirstNodeId?.() || "main";
        const count = Math.max(1, Math.min(64, Math.round(Number(this.store.getInstancePropValue(inst, "count")) || 8)));
        const cols = Math.min(8, count);
        const rows = Math.ceil(count / 8);
        const wsSt = this.ws2812ByNode.get(nid);
        const curPixels = this._parseWs2812Pixels(wsSt?.pixels || [], count);
        const cellSz = 6.2;
        const gap = 1.6;
        const gridW = cols * cellSz + Math.max(0, cols - 1) * gap;
        const gridH = rows * cellSz + Math.max(0, rows - 1) * gap;
        const originX = 8 - gridW / 2;
        const originY = -h / 2 + 15;
        g.appendChild(
          svgEl("rect", {
            x: originX - 2.5,
            y: originY - 2,
            width: gridW + 5,
            height: gridH + 4,
            rx: 2,
            fill: "#0b1120",
            stroke: "#475569",
            "stroke-width": 0.7,
          })
        );
        const cells = [];
        const lastRgb = new Array(count);
        for (let i = 0; i < count; i++) {
          const r = Math.floor(i / 8);
          const c = i % 8;
          const cx = originX + c * (cellSz + gap);
          const cy = originY + r * (cellSz + gap);
          const hex = curPixels[i] || "000000";
          const lit = hex !== "000000";
          const cell = svgEl("rect", {
            x: cx.toFixed(2),
            y: cy.toFixed(2),
            width: cellSz,
            height: cellSz,
            rx: 1.2,
            class: `ws2812-pixel${lit ? " is-lit" : ""}`,
            "data-led-index": String(i),
            "data-rgb": hex,
            fill: lit ? `#${hex}` : "#1e293b",
            stroke: lit ? "#f8fafc" : "#475569",
            "stroke-width": 0.55,
          });
          const tip = svgEl("title");
          tip.textContent = `#${i} #${hex.toUpperCase()}`;
          cell.appendChild(tip);
          g.appendChild(cell);
          cells.push(cell);
          lastRgb[i] = hex;
        }
        this._ws2812SvgNodes.set(inst.id, { cells, lastRgb, count, nodeId: nid });
      } else if (inst.type === "max7219") {
        // Phase P4.0 (§42.8): FC-16 green PCB + 1..4 horizontal 8x8 red LED matrix modules (mod 0 on left)
        const nid = inst.node || this.store.getFirstNodeId?.() || "main";
        const count = Math.max(1, Math.min(4, Math.round(Number(this.store.getInstancePropValue(inst, "count")) || 1)));
        const modSz = count > 2 ? 24 : 28;
        const modGap = 2;
        const totalModW = count * modSz + Math.max(0, count - 1) * modGap;
        const startX = -w / 2 + 22 + Math.max(0, (w - 36 - totalModW) / 2);
        const startY = -modSz / 2 + 2;
        const pad = 1.6;
        const cellPitch = (modSz - pad * 2) / 8;
        const cellSz = Math.max(1.5, cellPitch - 0.55);

        // Green FC-16 PCB backdrop
        g.appendChild(
          svgEl("rect", {
            x: (startX - 2.5).toFixed(2),
            y: (startY - 2.5).toFixed(2),
            width: (totalModW + 5).toFixed(2),
            height: (modSz + 5).toFixed(2),
            rx: 2,
            fill: "#14532d",
            stroke: "#4ade80",
            "stroke-width": 0.85,
          })
        );

        const st = this.max7219ByNode.get(nid);
        const curMods = this._normalizeMax7219Mods(st?.mods || [], count);
        const modCells = [];
        const lastRows = new Array(count);
        const lastIntensity = new Array(count);

        for (let m = 0; m < count; m++) {
          const mx = startX + m * (modSz + modGap);
          g.appendChild(
            svgEl("rect", {
              x: mx.toFixed(2),
              y: startY.toFixed(2),
              width: modSz.toFixed(2),
              height: modSz.toFixed(2),
              rx: 1.2,
              fill: "#0b1120",
              stroke: "#334155",
              "stroke-width": 0.65,
            })
          );
          const rowsHex = curMods[m].rows;
          const intensity = curMods[m].intensity;
          const onOpacity = (0.22 + (0.78 * intensity) / 15).toFixed(3);
          const cells = new Array(64);
          for (let r = 0; r < 8; r++) {
            const byteVal = parseInt(rowsHex.slice(r * 2, r * 2 + 2), 16) || 0;
            for (let c = 0; c < 8; c++) {
              // Bit D7 = left column (c = 0)
              const on = Boolean((byteVal >> (7 - c)) & 1);
              const px = mx + pad + c * cellPitch + (cellPitch - cellSz) / 2;
              const py = startY + pad + r * cellPitch + (cellPitch - cellSz) / 2;
              const cell = svgEl("rect", {
                x: px.toFixed(2),
                y: py.toFixed(2),
                width: cellSz.toFixed(2),
                height: cellSz.toFixed(2),
                rx: (cellSz * 0.42).toFixed(2),
                class: `max7219-pixel${on ? " is-lit" : ""}`,
                "data-mod": String(m),
                "data-row": String(r),
                "data-col": String(c),
                "data-on": on ? "1" : "0",
                fill: on ? "#ef4444" : "#271519",
                "fill-opacity": on ? onOpacity : "1",
              });
              g.appendChild(cell);
              cells[r * 8 + c] = cell;
            }
          }
          modCells.push(cells);
          lastRows[m] = rowsHex;
          lastIntensity[m] = intensity;
        }
        this._max7219SvgNodes.set(inst.id, { modCells, lastRows, lastIntensity, count, nodeId: nid });
      } else if (inst.type === "mcp3008") {
        // Phase P4.0 (§42.8): MCP3008 breakout PCB with DIP-16 IC package
        g.appendChild(
          svgEl("rect", {
            x: -24,
            y: -30,
            width: 48,
            height: 62,
            rx: 2.5,
            fill: "#1e3a8a",
            stroke: "#60a5fa",
            "stroke-width": 0.9,
          })
        );
        // DIP-16 IC legs (8 left, 8 right)
        for (let i = 0; i < 8; i++) {
          const ly = -21 + i * 6.2;
          g.appendChild(svgEl("rect", { x: -16, y: (ly - 1.1).toFixed(1), width: 4, height: 2.2, fill: "#cbd5e1" }));
          g.appendChild(svgEl("rect", { x: 12, y: (ly - 1.1).toFixed(1), width: 4, height: 2.2, fill: "#cbd5e1" }));
        }
        // DIP-16 black plastic body + pin-1 notch
        g.appendChild(
          svgEl("rect", {
            x: -12,
            y: -24,
            width: 24,
            height: 50,
            rx: 1.5,
            fill: "#0f172a",
            stroke: "#64748b",
            "stroke-width": 0.75,
          })
        );
        g.appendChild(svgEl("circle", { cx: 0, cy: -21, r: 2.4, fill: "#334155" }));
        const icTxt = svgEl("text", {
          x: 0,
          y: 2,
          "text-anchor": "middle",
          fill: "#e2e8f0",
          "font-size": "4.6",
          "font-family": "ui-monospace, Consolas, monospace",
        });
        icTxt.textContent = "3008";
        g.appendChild(icTxt);
        const subIc = svgEl("text", {
          x: 0,
          y: 9,
          "text-anchor": "middle",
          fill: "#93c5fd",
          "font-size": "3.8",
          "font-family": "ui-monospace, Consolas, monospace",
        });
        subIc.textContent = "10b ADC";
        g.appendChild(subIc);
      }

      const isTwoColCard = this._isExpanderPart(part);
      const nameTxt = svgEl("text", {
        x: 0,
        y: isTwoColCard ? -h / 2 + 21 : -h / 2 + 10,
        "text-anchor": "middle",
        class: "wb2d-part-name",
      });
      const pinPrefix = isAttached ? "📌 " : "";
      const P1_SHORT_TITLES = {
        limit_switch: "Hành trình",
        hall_a3144: "Hall A3144",
        vibration_sw420: "Rung SW-420",
        tilt: "Nghiêng 520D",
        joystick: "Joystick",
        bme280: "BME280",
        bh1750: "BH1750",
        ads1115: "ADS1115",
        ina219: "INA219",
        mcp23017: "MCP23017",
        pca9685: "PCA9685",
        ds18b20: "DS18B20",
        ws2812: "WS2812",
        max7219: "MAX7219",
        mcp3008: "MCP3008",
      };
      const shortDefault = P1_SHORT_TITLES[inst.type] || null;
      const useShort =
        shortDefault &&
        (!inst.name ||
          inst.name === fullTitle ||
          inst.name === part?.name ||
          inst.name.length > 14);
      const displayLabel = useShort ? shortDefault : inst.name || fullTitle;
      nameTxt.textContent = pinPrefix + String(displayLabel).slice(0, 16);
      g.appendChild(nameTxt);

      // Friendly status / mount badge text (no raw `leds.0 · #fan0` clutter, U1b #9.3)
      const subTxt = svgEl("text", {
        x: 0,
        y: h / 2 - 4,
        "text-anchor": "middle",
        class: isDraft ? "wb2d-part-draft-badge" : "wb2d-part-slot",
      });
      const mountShort = isAttached
        ? (inst.attach.mount ? inst.attach.mount.replace(/^mount_/i, "") : `mặt ${inst.attach.object}`)
        : "";
      subTxt.textContent = isUnsupported
        ? "Chưa hỗ trợ"
        : isDraft
        ? (mountShort ? `Chưa nối · ${mountShort}` : "Chưa nối")
        : mountShort || "Đã nối";
      if (isUnsupported) subTxt.setAttribute("class", "wb2d-unsupported-tag");
      g.appendChild(subTxt);

      // Phase H1 (§26.6): 2D electrical badge on part (danger -> red, warning -> yellow; info -> no badge)
      const instElec = (this.store.getElectricalItemsForInstance?.(inst) || []).filter(
        (i) => i.level === "danger" || i.level === "error" || i.level === "warning"
      );
      if (instElec.length > 0) {
        const isD = instElec.some((i) => i.level === "danger" || i.level === "error");
        const bg = svgEl("g", {
          class: `wb2d-elec-badge ${isD ? "is-danger" : "is-warning"}`,
          "data-elec-level": isD ? "danger" : "warning",
          "data-inst-id": inst.id,
          transform: `translate(${w / 2 - 2}, ${-h / 2 + 2})`,
        });
        bg.appendChild(
          svgEl("circle", {
            cx: 0,
            cy: 0,
            r: 5.2,
            fill: isD ? "#dc2626" : "#f59e0b",
            stroke: isD ? "#fef2f2" : "#0f172a",
            "stroke-width": 1.1,
          })
        );
        const bt = svgEl("text", {
          x: 0,
          y: 2.6,
          "text-anchor": "middle",
          fill: isD ? "#ffffff" : "#0f172a",
          "font-size": "7.8",
          "font-weight": "900",
          "font-family": "system-ui, sans-serif",
        });
        bt.textContent = "!";
        bg.appendChild(bt);
        const tip = svgEl("title");
        tip.textContent = instElec.map((i) => i.message).join("\n");
        bg.appendChild(tip);
        g.appendChild(bg);
      }

      // Pin terminals — clickable for 2D pin-to-pin & bidirectional expander wiring + hover tooltip (U1b #4, P2c §34.7)
      const pinSlots = this._computeInstancePinSlots(inst, part);
      const usedExtEndpoints = new Set();
      if (isTwoColCard) {
        const isMulti = Boolean(this.store.isMultiMode?.());
        const instNid = isMulti ? inst.node || this.store.getFirstNodeId?.() : "main";
        const ns = isMulti ? this.store.getNodeState?.(instNid) : null;
        const conns = ns ? ns.connections || [] : this.store.connections || [];
        for (const c of conns) {
          if (c?.pin && String(c.pin).includes(":")) {
            usedExtEndpoints.add(String(c.pin).toUpperCase());
          }
        }
      }

      pinSlots.forEach(({ pin: p, lx: px, ly: py, side }) => {
        const extEndpoint = p.ext_pin ? this.store.getExtPinEndpoint?.(inst, p) || "" : "";
        const val = p.power || p.probe || p.ext_pin || p.visual_only ? "" : this.store.getInstancePinValue(inst, p.role);
        const extUsed = Boolean(extEndpoint && usedExtEndpoints.has(extEndpoint.toUpperCase()));
        const isSource =
          (this.wiringStart?.kind === "instPin" || this.wiringStart?.kind === "extPin") &&
          this.wiringStart.instId === inst.id &&
          this.wiringStart.role === p.role;
        const isValid = this.wiringStart
          ? this._isInstPinValidTarget(this.wiringStart, inst, part, p)
          : false;
        const isDim = Boolean(this.wiringStart && !isSource && !isValid);
        const pinCls = [
          "wb2d-inst-pin",
          p.ext_pin ? "is-ext-pin" : "",
          p.visual_only ? "is-visual-only" : p.probe ? "is-probe" : p.power ? "is-power" : val || extUsed ? "is-wired" : "",
          isSource ? "is-wire-source" : "",
          isValid ? "is-wire-valid" : "",
          isDim ? "is-wire-dim" : "",
        ].filter(Boolean).join(" ");
        const pinCircleAttrs = {
          cx: px,
          cy: py,
          r: isSource || isValid ? 3.2 : 2.3,
          class: pinCls,
          "data-inst-id": inst.id,
          "data-pin-role": p.role,
          ...(extEndpoint ? { "data-ext-pin": extEndpoint } : {}),
        };
        const pinCircle = svgEl("circle", pinCircleAttrs);
        pinCircle.addEventListener("pointerdown", (e) => {
          if (e.button !== 0 && e.pointerType === "mouse") return;
          e.stopPropagation();
          this._beginPinPress(e);
        });
        pinCircle.addEventListener("click", (e) => {
          e.stopPropagation();
          this._runPinClick(() => this._handleInstPinClick(inst, part, p));
        });
        g.appendChild(pinCircle);
        const pinHit = svgEl("circle", {
          cx: px,
          cy: py,
          r: isTwoColCard ? 4.3 : 5.0,
          fill: "transparent",
          class: `wb2d-pin-hit${isValid ? " is-wire-valid" : ""}${isDim ? " is-wire-dim" : ""}`,
          "data-pin-kind": p.ext_pin ? "ext" : "inst",
          "data-inst-id": inst.id,
          "data-pin-role": p.role,
          ...(extEndpoint ? { "data-ext-pin": extEndpoint } : {}),
        });
        pinHit.addEventListener("pointerdown", (e) => {
          if (e.button !== 0 && e.pointerType === "mouse") return;
          e.stopPropagation();
          this._beginPinPress(e);
        });
        pinHit.addEventListener("click", (e) => {
          e.stopPropagation();
          this._runPinClick(() => this._handleInstPinClick(inst, part, p));
        });
        pinHit.addEventListener("pointerenter", (e) => {
          this._showPinTooltip(e.clientX, e.clientY, this._formatInstPinTooltip(inst, p));
        });
        pinHit.addEventListener("pointermove", (e) => {
          this._showPinTooltip(e.clientX, e.clientY, this._formatInstPinTooltip(inst, p));
        });
        pinHit.addEventListener("pointerleave", () => this._hidePinTooltip());
        g.appendChild(pinHit);
        const lblAttrs =
          side === "top"
            ? { x: px, y: py + 8.5, "text-anchor": "middle" }
            : side === "left"
            ? { x: px + 4.5, y: py + 2, "text-anchor": "start" }
            : { x: px - 4.5, y: py + 2, "text-anchor": "end" };
        const pt = svgEl("text", {
          ...lblAttrs,
          "pointer-events": "none",
          class: `wb2d-inst-pin-lbl${isValid ? " is-wire-valid" : ""}${isDim ? " is-wire-dim" : ""}`,
        });
        const pinDisp =
          p.role === "vplus"
            ? "V+"
            : p.label && p.label.length <= 4
            ? p.label
            : p.role.toUpperCase();
        pt.textContent = p.ext_pin || p.visual_only
          ? pinDisp
          : p.probe
          ? pinDisp
          : p.power
          ? pinDisp
          : side === "top"
          ? pinDisp
          : `${pinDisp}${val ? `:${val}` : ""}`;
        g.appendChild(pt);
      });

      g.addEventListener("click", (e) => {
        if (this.wiringStart) return;
        e.stopPropagation();
        this.store.selectInstance(inst.id);
        window.__vhalStudio?.openRightDrawer?.("inspector");
      });

      g.addEventListener("pointerdown", (e) => {
        if (e.button !== 0 && e.pointerType === "mouse") return;
        e.stopPropagation();
        this.store.selectInstance(inst.id);
        if (isAttached) return; // attached instance follows parent object; detach via inspector
        const pt = this._clientToSvg(e.clientX, e.clientY);
        this.dragState = {
          instId: inst.id,
          startSvgX: pt.x,
          startSvgY: pt.y,
          origX: x,
          origY: y,
          curX: x,
          curY: y,
          rot,
          moved: false,
          pointerId: e.pointerId,
          groupEl: g,
        };
        try {
          this.svg.setPointerCapture(e.pointerId);
        } catch (_err) {
          // ignore
        }
      });

      layer.appendChild(g);
    }

    _buildMountControl(target, currentAttach) {
      const objs = this.store.getObjects?.() || [];
      const isObj = target?.kind === "object";
      const servos = isObj ? (this.store.scene.instances || []).filter((i) => i.type === "servo") : [];
      if (objs.length === 0 && servos.length === 0 && !currentAttach) return null;

      const wrap = document.createElement("div");
      wrap.className = "wb2d-insp-group";
      const lbl = document.createElement("span");
      lbl.className = "wb2d-insp-note";
      lbl.textContent = "Gắn vào:";
      wrap.appendChild(lbl);

      const sel = document.createElement("select");
      sel.className = "wiring-select";
      sel.setAttribute("aria-label", "Chọn vật thể hoặc bề mặt gắn");

      const optNone = document.createElement("option");
      optNone.value = "";
      optNone.textContent = "— Đặt trên mặt bàn —";
      sel.appendChild(optNone);

      const targetKey = this.store._targetKey(target);

      for (const obj of objs) {
        if (isObj && obj.id === target.objId) continue;
        if (!this.store.canAttachHierarchy(targetKey, `obj:${obj.id}`).ok) continue;

        if (obj.model) {
          const meta = this.store.getObjectModelMeta?.(obj.model);
          const mounts = Array.isArray(meta?.mounts) && meta.mounts.length > 0
            ? meta.mounts.map((m) => m.name)
            : obj.model === "feeder"
            ? ["mount_board", "mount_servo", "mount_scale_A", "mount_scale_B", "mount_lcd", "mount_pump"]
            : [];
          for (const mName of mounts) {
            const occ = this.store.getMountOccupant(obj.id, mName, target);
            const opt = document.createElement("option");
            opt.value = `${obj.id}::${mName}`;
            const shortM = mName.replace(/^mount_/i, "");
            opt.textContent = occ ? `${obj.name} · ${shortM} (đã có ${occ.name})` : `${obj.name} · ${shortM}`;
            if (currentAttach?.object === obj.id && String(currentAttach?.mount || "").toLowerCase() === mName.toLowerCase()) {
              opt.selected = true;
            }
            sel.appendChild(opt);
          }
        }

        const optSurf = document.createElement("option");
        optSurf.value = `surface::${obj.id}`;
        const isSurfHere = Boolean(currentAttach?.object === obj.id && Array.isArray(currentAttach?.at));
        optSurf.textContent = `${obj.name} · mặt +Y`;
        if (isSurfHere) optSurf.selected = true;
        sel.appendChild(optSurf);
      }

      if (isObj) {
        for (const srv of servos) {
          if (!this.store.canAttachHierarchy(targetKey, `inst:${srv.id}`).ok) continue;
          const optH = document.createElement("option");
          optH.value = `horn::${srv.id}`;
          optH.textContent = `⚙ Trục servo ${srv.name} (horn)`;
          if (currentAttach?.inst === srv.id && currentAttach?.mount === "horn") optH.selected = true;
          sel.appendChild(optH);
        }
      }

      sel.addEventListener("change", () => {
        if (!sel.value) {
          this.store.detachFromMount(target);
          return;
        }
        const parts = sel.value.split("::");
        let res = { ok: false };
        if (parts[0] === "surface") {
          const pObj = this.store.getObject(parts[1]);
          const fp = pObj ? this.store.getObjectFootprintSize(pObj) : [100, 5, 100];
          res = this.store.attachToSurface(target, parts[1], {
            at: [0, fp[1] || 5, 0],
            normal: [0, 1, 0],
            spin: 0,
          });
        } else if (parts[0] === "horn" && isObj) {
          res = this.store.attachObjectToHorn(target.objId, parts[1]);
        } else if (parts[0] === "mount" && parts.length >= 3) {
          res = this.store.attachToMount(target, parts[1], parts[2]);
        } else if (parts.length === 2) {
          res = this.store.attachToMount(target, parts[0], parts[1]);
        }
        if (!res.ok) this.render();
      });
      wrap.appendChild(sel);

      if (currentAttach) {
        const detBtn = document.createElement("button");
        detBtn.type = "button";
        detBtn.className = "btn btn-xs";
        detBtn.textContent = "📌 Gỡ";
        detBtn.addEventListener("click", () => this.store.detachFromMount(target));
        wrap.appendChild(detBtn);
      }
      return wrap;
    }

    _renderInspector(profile) {
      if (!this.inspectorEl) return;
      const selObj = this.store.selectedObjectId ? this.store.getObject?.(this.store.selectedObjectId) : null;
      const selBoard = Boolean(this.store.selectedBoard);
      const inst = this.store.getInstance(this.store.selectedInstanceId);

      if (selObj) {
        this.inspectorEl.hidden = false;
        this.inspectorEl.textContent = "";
        const [ox, oy] = this._getObjectWorldPos2D(selObj);
        const head = document.createElement("div");
        head.className = "wb2d-insp-group";
        const title = document.createElement("span");
        title.className = "wb2d-insp-title";
        const visTag = selObj.prim?.type === "visual" ? " [chưa mô phỏng]" : "";
        title.textContent = `${selObj.prim ? "📐" : "📦"} ${selObj.name}${visTag} (#${selObj.id}) · (${ox}, ${oy} mm) · ${selObj.rot || 0}°`;
        head.appendChild(title);

        if (selObj.prim) {
          const isStanding = Math.abs((Number(selObj.tilt) || 0) % 180) === 90;
          const tiltBtn = document.createElement("button");
          tiltBtn.type = "button";
          tiltBtn.className = "btn btn-xs";
          tiltBtn.textContent = isStanding ? "Đặt nằm (0°)" : "Dựng đứng (90°)";
          tiltBtn.addEventListener("click", () => this.store.setObjectTilt(selObj.id, isStanding ? 0 : 90));
          head.appendChild(tiltBtn);
        }

        const rotBtn = document.createElement("button");
        rotBtn.type = "button";
        rotBtn.className = "btn btn-xs";
        rotBtn.textContent = "↻ Xoay 90°";
        rotBtn.dataset.wbAction = "rotate-object";
        rotBtn.addEventListener("click", () => this.store.rotateObject(selObj.id, 90));

        const dupBtn = document.createElement("button");
        dupBtn.type = "button";
        dupBtn.className = "btn btn-xs";
        dupBtn.textContent = "Nhân bản";
        dupBtn.addEventListener("click", () => this.store.duplicateObject(selObj.id));

        const delBtn = document.createElement("button");
        delBtn.type = "button";
        delBtn.className = "btn btn-xs btn-danger";
        delBtn.textContent = "Xóa (giữ linh kiện)";
        delBtn.addEventListener("click", () => this.store.removeObject(selObj.id));

        head.append(rotBtn, dupBtn, delBtn);
        this.inspectorEl.appendChild(head);

        const mCtrl = this._buildMountControl({ kind: "object", objId: selObj.id }, selObj.attach);
        if (mCtrl) this.inspectorEl.appendChild(mCtrl);
        return;
      }

      if (selBoard) {
        this.inspectorEl.hidden = false;
        this.inspectorEl.textContent = "";
        const b = this.store.scene.board || { pos: [0, 0], rot: 0 };
        const [bx, by] = this._getBoardWorldPos2D();
        const head = document.createElement("div");
        head.className = "wb2d-insp-group";
        const title = document.createElement("span");
        title.className = "wb2d-insp-title";
        title.textContent = `Board ${profile?.name || profile?.id || ""} · (${bx}, ${by} mm) · ${b.rot || 0}°`;
        head.appendChild(title);

        const rotBtn = document.createElement("button");
        rotBtn.type = "button";
        rotBtn.className = "btn btn-xs";
        rotBtn.textContent = "↻ Xoay 90°";
        rotBtn.addEventListener("click", () => this.store.moveBoard(b.pos || [0, 0], (b.rot || 0) + 90));
        head.appendChild(rotBtn);
        this.inspectorEl.appendChild(head);

        const mCtrl = this._buildMountControl({ kind: "board" }, b.attach);
        if (mCtrl) this.inspectorEl.appendChild(mCtrl);
        return;
      }

      if (!inst) {
        this.inspectorEl.hidden = true;
        this.inspectorEl.textContent = "";
        return;
      }

      const part = this.store.getPartDef(inst.type);
      this.inspectorEl.hidden = false;
      this.inspectorEl.textContent = "";

      const [wx, wy] = this._getInstanceWorldPos2D(inst);
      const head = document.createElement("div");
      head.className = "wb2d-insp-group";

      const title = document.createElement("span");
      title.className = "wb2d-insp-title";
      title.textContent = `${inst.name} (#${inst.id}) · (${wx}, ${wy} mm) · ${inst.rot}°`;
      head.appendChild(title);

      const rotBtn = document.createElement("button");
      rotBtn.type = "button";
      rotBtn.className = "btn btn-xs";
      rotBtn.textContent = "↻ Xoay 90°";
      rotBtn.dataset.wbAction = "rotate";
      rotBtn.addEventListener("click", () => this.store.rotateInstance(inst.id, 90));

      const dupBtn = document.createElement("button");
      dupBtn.type = "button";
      dupBtn.className = "btn btn-xs";
      dupBtn.textContent = "Nhân bản";
      const curSharedCount = part
        ? this.store.countInstancesForPart
          ? this.store.countInstancesForPart(part)
          : this.store.countInstancesOfType(inst.type)
        : 0;
      const curSharedMax = part
        ? this.store.getEffectivePartMax
          ? this.store.getEffectivePartMax(part)
          : Number(part.max ?? 1)
        : 1;
      dupBtn.disabled = part && curSharedCount >= curSharedMax;
      dupBtn.addEventListener("click", () => this.store.duplicateInstance(inst.id));

      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "btn btn-xs btn-danger";
      delBtn.textContent = "Xóa";
      delBtn.addEventListener("click", () => this.store.removeInstance(inst.id));

      head.append(rotBtn, dupBtn, delBtn);
      this.inspectorEl.appendChild(head);

      // Attach / detach mount menu in 2D (§18.4)
      const mountCtrl = this._buildMountControl({ kind: "inst", instId: inst.id }, inst.attach);
      if (mountCtrl) this.inspectorEl.appendChild(mountCtrl);

      // Power wires section (H1 §26.2: meaningful power rails)
      const powerPins = (part?.pins || []).filter((p) => p.power);
      if (powerPins.length > 0) {
        const pwrGroup = document.createElement("div");
        pwrGroup.className = "wb2d-insp-group";
        const pwrLbl = document.createElement("span");
        pwrLbl.className = "wb2d-insp-note";
        pwrLbl.textContent = "Dây nguồn:";
        pwrGroup.appendChild(pwrLbl);

        for (const pp of powerPins) {
          const existing = (this.store.scene.wires || []).find(
            (w) => w.inst === inst.id && w.role === pp.role && w.to
          );
          const sel = document.createElement("select");
          sel.className = "wiring-select";
          sel.setAttribute("aria-label", `Dây nguồn ${pp.label || pp.role}`);

          const optNone = document.createElement("option");
          optNone.value = "";
          optNone.textContent = `${pp.role.toUpperCase()}: Chưa nối`;
          sel.appendChild(optNone);

          const nodeProf =
            (this.store.isMultiMode?.() ? this.store.getNodeProfile?.(inst.node) : this.store.profile) || null;
          const availRails = getBoardPowerRails(nodeProf);
          for (const rail of availRails) {
            const opt = document.createElement("option");
            opt.value = rail;
            opt.textContent = `${pp.role.toUpperCase()} → ${rail}`;
            if (existing?.to === rail) opt.selected = true;
            sel.appendChild(opt);
          }

          sel.addEventListener("change", () => {
            if (!sel.value) {
              this.store.removePowerWire(inst.id, pp.role);
            } else {
              this.store.setWire(inst.id, pp.role, {
                to: sel.value,
                color: POWER_RAIL_COLORS[sel.value],
              });
              const nid = inst.node || this.store.getFirstNodeId?.() || "main";
              const msg =
                pp.role === "vcc" || sel.value !== "GND"
                  ? `${inst.name || part?.name || inst.id} ăn ${sel.value} của ${nid}`
                  : `${inst.name || part?.name || inst.id} nối GND của ${nid}`;
              const sd = document.getElementById("status-detail");
              if (sd) sd.textContent = msg;
            }
          });
          pwrGroup.appendChild(sel);
        }
        this.inspectorEl.appendChild(pwrGroup);
      }

      // Wire style inspector when a signal wire of this instance is selected
      if (this.selectedWireKey && this.selectedWireKey.startsWith(`${inst.id}:`)) {
        const role = this.selectedWireKey.split(":")[1];
        const wGroup = document.createElement("div");
        wGroup.className = "wb2d-insp-group";

        const wLbl = document.createElement("span");
        wLbl.className = "wb2d-insp-note";
        wLbl.textContent = `Dây ${role.toUpperCase()}:`;
        wGroup.appendChild(wLbl);

        for (const c of WIRE_COLORS) {
          const swatch = document.createElement("button");
          swatch.type = "button";
          swatch.className = "wb2d-color-swatch";
          swatch.style.backgroundColor = c;
          swatch.title = `Đổi màu dây ${c}`;
          swatch.addEventListener("click", () => this.store.setWire(inst.id, role, { color: c }));
          wGroup.appendChild(swatch);
        }

        const bendBtn = document.createElement("button");
        bendBtn.type = "button";
        bendBtn.className = "btn btn-xs";
        bendBtn.textContent = "+ Điểm gấp";
        bendBtn.addEventListener("click", () => {
          const midX = Math.round((Number(inst.pos?.[0]) || 0) / 2);
          const midY = Math.round(((Number(inst.pos?.[1]) || 0) / 2) + 20);
          this.store.setWire(inst.id, role, { via: [[midX, midY]] });
        });

        const clearViaBtn = document.createElement("button");
        clearViaBtn.type = "button";
        clearViaBtn.className = "btn btn-xs";
        clearViaBtn.textContent = "Thẳng dây";
        clearViaBtn.addEventListener("click", () => this.store.setWire(inst.id, role, { via: [] }));

        wGroup.append(bendBtn, clearViaBtn);
        this.inspectorEl.appendChild(wGroup);
      }
    }

    /* ---------- Phase P3 (§35.6): Live DS18B20 & WS2812 2D diff updates ---------- */
    _parseWs2812Pixels(pixelsInput, count = 8) {
      const n = Math.max(1, Math.min(64, Math.round(Number(count) || 8)));
      let rawTokens = [];
      if (Array.isArray(pixelsInput)) {
        rawTokens = pixelsInput;
      } else if (typeof pixelsInput === "string") {
        const trimmed = pixelsInput.trim();
        rawTokens = trimmed ? trimmed.split(/\s+/) : [];
      }
      const out = new Array(n);
      for (let i = 0; i < n; i++) {
        const tok = i < rawTokens.length ? String(rawTokens[i] || "").trim().replace(/^#/, "") : "";
        out[i] = /^[0-9a-fA-F]{6}$/.test(tok) ? tok.toLowerCase() : "000000";
      }
      return out;
    }

    _resolveOnboardWs2812Hex(nodeId, profile, onboardPin) {
      if (!onboardPin) return "000000";
      const isMulti = Boolean(this.store?.isMultiMode?.());
      const ns = isMulti ? this.store.getNodeState?.(nodeId) : null;
      const wiring = (ns ? ns.vhal?.wiring : this.store?.vhal?.wiring) || {};
      const rawWs = wiring.ws2812;
      if (rawWs === false) return "000000";
      let activePin = "";
      if (rawWs && typeof rawWs === "object" && rawWs.pin) {
        activePin = String(rawWs.pin).trim();
      } else if (profile?.wiring?.ws2812 && typeof profile.wiring.ws2812 === "object" && profile.wiring.ws2812.pin) {
        activePin = String(profile.wiring.ws2812.pin).trim();
      }
      if (!activePin || activePin.toUpperCase() !== String(onboardPin).trim().toUpperCase()) {
        return "000000";
      }
      const st = this.ws2812ByNode.get(nodeId);
      const pixels = this._parseWs2812Pixels(st?.pixels || [], 1);
      return pixels[0] || "000000";
    }

    _flushWs2812Diff() {
      this._ws2812Dirty = false;
      this._ws2812LastFlushMs = performance.now();
      for (const entry of this._ws2812SvgNodes.values()) {
        const st = this.ws2812ByNode.get(entry.nodeId);
        const nextPixels = this._parseWs2812Pixels(st?.pixels || [], entry.count);
        for (let i = 0; i < entry.count; i++) {
          const hex = nextPixels[i] || "000000";
          if (entry.lastRgb[i] === hex) continue;
          entry.lastRgb[i] = hex;
          const cell = entry.cells[i];
          if (!cell) continue;
          const lit = hex !== "000000";
          cell.setAttribute("data-rgb", hex);
          cell.setAttribute("fill", lit ? `#${hex}` : "#1e293b");
          cell.setAttribute("stroke", lit ? "#f8fafc" : "#475569");
          cell.setAttribute("class", `ws2812-pixel${lit ? " is-lit" : ""}`);
          const tip = cell.querySelector("title");
          if (tip) tip.textContent = `#${i} #${hex.toUpperCase()}`;
        }
      }
      for (const ob of this._onboardWs2812SvgNodes.values()) {
        const hex = this._resolveOnboardWs2812Hex(ob.nodeId, ob.profile, ob.pin);
        if (ob.lastRgb === hex) continue;
        ob.lastRgb = hex;
        const lit = hex !== "000000";
        ob.dot.setAttribute("data-rgb", hex);
        ob.dot.setAttribute("fill", lit ? `#${hex}` : "#1e293b");
        ob.dot.setAttribute("stroke", lit ? "#f8fafc" : "#475569");
        ob.dot.setAttribute("class", `wb2d-onboard-rgb-dot${lit ? " is-lit" : ""}`);
        const tip = ob.dot.querySelector("title");
        if (tip) tip.textContent = `RGB ${ob.pin}: #${hex.toUpperCase()}`;
      }
    }

    _scheduleWs2812Diff({ immediate = false } = {}) {
      if (immediate) {
        if (this._ws2812TimerId !== null) {
          clearTimeout(this._ws2812TimerId);
          this._ws2812TimerId = null;
        }
        if (this._ws2812RafId !== null) {
          cancelAnimationFrame(this._ws2812RafId);
          this._ws2812RafId = null;
        }
        this._flushWs2812Diff();
        return;
      }
      const now = performance.now();
      const elapsed = now - this._ws2812LastFlushMs;
      if (elapsed >= 33 && this._ws2812RafId === null && this._ws2812TimerId === null) {
        this._flushWs2812Diff();
        return;
      }
      this._ws2812Dirty = true;
      if (this._ws2812RafId !== null || this._ws2812TimerId !== null) return;
      const waitMs = Math.max(0, Math.ceil(33 - elapsed));
      const runRaf = () => {
        this._ws2812TimerId = null;
        this._ws2812RafId = requestAnimationFrame(() => {
          this._ws2812RafId = null;
          if (this._ws2812Dirty) this._flushWs2812Diff();
        });
      };
      if (waitMs > 0) this._ws2812TimerId = setTimeout(runRaf, waitMs);
      else runRaf();
    }

    /* ---------- Phase P4.0 (§42.8): Live MAX7219 8x8 matrix 2D diff updates ---------- */
    _normalizeMax7219Mods(modsInput, count = 1) {
      const n = Math.max(1, Math.min(4, Math.round(Number(count) || 1)));
      const arr = Array.isArray(modsInput) ? modsInput : [];
      const out = new Array(n);
      for (let i = 0; i < n; i++) {
        const m = arr[i];
        const rawRows = typeof m?.rows === "string" ? m.rows.trim().toLowerCase() : "";
        const rows = /^[0-9a-f]{16}$/.test(rawRows) ? rawRows : "0000000000000000";
        const rawInt = Number(m?.intensity);
        const intensity = Number.isInteger(rawInt) && rawInt >= 0 && rawInt <= 15 ? rawInt : 0;
        out[i] = { rows, intensity };
      }
      return out;
    }

    getMax7219Rows(instId) {
      const inst = this.store?.getInstance?.(instId);
      if (!inst || inst.type !== "max7219") return null;
      const count = Math.max(1, Math.min(4, Math.round(Number(this.store.getInstancePropValue(inst, "count")) || 1)));
      const nid = inst.node || this.store.getFirstNodeId?.() || "main";
      const st = this.max7219ByNode.get(nid);
      return this._normalizeMax7219Mods(st?.mods || [], count).map((m) => m.rows);
    }

    _flushMax7219Diff() {
      this._max7219Dirty = false;
      this._max7219LastFlushMs = performance.now();
      for (const entry of this._max7219SvgNodes.values()) {
        const st = this.max7219ByNode.get(entry.nodeId);
        const nextMods = this._normalizeMax7219Mods(st?.mods || [], entry.count);
        for (let m = 0; m < entry.count; m++) {
          const rowsHex = nextMods[m].rows;
          const intensity = nextMods[m].intensity;
          if (entry.lastRows[m] === rowsHex && entry.lastIntensity[m] === intensity) continue;
          entry.lastRows[m] = rowsHex;
          entry.lastIntensity[m] = intensity;
          const cells = entry.modCells[m];
          if (!cells) continue;
          const onOpacity = (0.22 + (0.78 * intensity) / 15).toFixed(3);
          for (let r = 0; r < 8; r++) {
            const byteVal = parseInt(rowsHex.slice(r * 2, r * 2 + 2), 16) || 0;
            for (let c = 0; c < 8; c++) {
              const on = Boolean((byteVal >> (7 - c)) & 1);
              const cell = cells[r * 8 + c];
              if (!cell) continue;
              cell.setAttribute("data-on", on ? "1" : "0");
              cell.setAttribute("fill", on ? "#ef4444" : "#271519");
              cell.setAttribute("fill-opacity", on ? onOpacity : "1");
              cell.setAttribute("class", `max7219-pixel${on ? " is-lit" : ""}`);
            }
          }
        }
      }
    }

    _scheduleMax7219Diff({ immediate = false } = {}) {
      if (immediate) {
        if (this._max7219TimerId !== null) {
          clearTimeout(this._max7219TimerId);
          this._max7219TimerId = null;
        }
        if (this._max7219RafId !== null) {
          cancelAnimationFrame(this._max7219RafId);
          this._max7219RafId = null;
        }
        this._flushMax7219Diff();
        return;
      }
      const now = performance.now();
      const elapsed = now - this._max7219LastFlushMs;
      if (elapsed >= 33 && this._max7219RafId === null && this._max7219TimerId === null) {
        this._flushMax7219Diff();
        return;
      }
      this._max7219Dirty = true;
      if (this._max7219RafId !== null || this._max7219TimerId !== null) return;
      const waitMs = Math.max(0, Math.ceil(33 - elapsed));
      const runRaf = () => {
        this._max7219TimerId = null;
        this._max7219RafId = requestAnimationFrame(() => {
          this._max7219RafId = null;
          if (this._max7219Dirty) this._flushMax7219Diff();
        });
      };
      if (waitMs > 0) this._max7219TimerId = setTimeout(runRaf, waitMs);
      else runRaf();
    }

    onHardwareState(ev) {
      if (!ev || typeof ev !== "object") return;
      const nid = ev.node || this.store?.getActiveNodeId?.() || this.store?.getFirstNodeId?.() || "main";
      if (ev.type === "ws2812") {
        const pixels = Array.isArray(ev.pixels)
          ? ev.pixels.map((p) => String(p || "000000").toLowerCase())
          : typeof ev.pixels === "string"
          ? ev.pixels.trim().split(/\s+/).filter(Boolean).map((p) => p.toLowerCase())
          : [];
        this.ws2812ByNode.set(nid, { pixels, ts: Number(ev.ts) || 0 });
        this._scheduleWs2812Diff({ immediate: false });
      } else if (ev.type === "max7219") {
        const mods = Array.isArray(ev.mods) ? ev.mods : [];
        this.max7219ByNode.set(nid, { mods, ts: Number(ev.ts) || 0 });
        this._scheduleMax7219Diff({ immediate: false });
      } else if (ev.type === "reset") {
        if (!ev.keepWs2812) {
          if (ev.all) this.ws2812ByNode.clear();
          else this.ws2812ByNode.delete(nid);
          this._scheduleWs2812Diff({ immediate: true });
        }
        if (!ev.keepMax7219) {
          if (ev.all) this.max7219ByNode.clear();
          else this.max7219ByNode.delete(nid);
          this._scheduleMax7219Diff({ immediate: true });
        }
      } else if (ev.type === "ds18b20") {
        const cur = this.ds18b20ByNode.get(nid) || { temps: [25000], sensors: 1, selectedId: 0 };
        if (Array.isArray(ev.temps)) {
          cur.temps = ev.temps.map((t) => Math.max(-55000, Math.min(125000, Math.round(Number(t) || 0))));
          if (Number.isFinite(Number(ev.sensors))) cur.sensors = Math.max(1, Math.min(4, Math.round(Number(ev.sensors))));
        } else if (Number.isInteger(Number(ev.id)) && Number.isFinite(Number(ev.temp))) {
          const idx = Math.max(0, Math.min(3, Number(ev.id)));
          while (cur.temps.length <= idx) cur.temps.push(25000);
          cur.temps[idx] = Math.max(-55000, Math.min(125000, Math.round(Number(ev.temp))));
        }
        if (Number.isFinite(Number(ev.selectedId))) {
          cur.selectedId = Math.max(0, Math.min(3, Math.round(Number(ev.selectedId))));
        }
        this.ds18b20ByNode.set(nid, cur);
        for (const entry of this._ds18b20SvgLabels.values()) {
          if (entry.nodeId !== nid) continue;
          const sel = Math.max(0, Math.min(entry.sensors - 1, cur.selectedId));
          const mc = Number.isFinite(cur.temps[sel]) ? cur.temps[sel] : 25000;
          if (entry.infoTxt) entry.infoTxt.textContent = `${entry.sensors}/4 · ${(mc / 1000).toFixed(1)}°C`;
          for (let i = 0; i < entry.probeEls.length; i++) {
            const isCur = i === sel;
            entry.probeEls[i].setAttribute("fill", isCur ? "#0d9488" : "#64748b");
            entry.probeEls[i].setAttribute("stroke", isCur ? "#5eead4" : "#cbd5e1");
            entry.probeEls[i].setAttribute("stroke-width", isCur ? "1.1" : "0.7");
          }
        }
      }
    }
  }

  window.Workbench2D = Workbench2D;
})();
