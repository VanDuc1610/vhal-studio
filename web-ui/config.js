(() => {
  "use strict";

  const FUNC_LABELS = {
    gpio_out: "Ngõ ra (OUT)",
    gpio_in: "Ngõ vào (IN)",
    exti: "Ngắt ngoài (EXTI)",
    adc: "ADC (Analog)",
    pwm: "PWM (Timer)",
    uart: "UART",
    i2c: "I2C",
    can: "CAN",
    spi: "SPI",
  };

  const FUNC_SHORT = {
    gpio_out: "OUT",
    gpio_in: "IN",
    exti: "EXTI",
    adc: "ADC",
    pwm: "PWM",
    uart: "UART",
    i2c: "I2C",
    can: "CAN",
    spi: "SPI",
  };

  const LEGEND_FUNCS = [
    ["gpio_out", "OUT"],
    ["gpio_in", "IN"],
    ["exti", "EXTI"],
    ["adc", "ADC"],
    ["pwm", "PWM"],
    ["uart", "UART"],
    ["i2c", "I2C"],
    ["can", "CAN"],
    ["spi", "SPI"],
  ];

  const LEVEL_VI = {
    error: "Lỗi",
    warning: "Cảnh báo",
    info: "Thông tin",
  };

  function fmtMhz(hz) {
    const n = Number(hz);
    if (!Number.isFinite(n) || n <= 0) return "—";
    const mhz = n / 1e6;
    return Number.isInteger(mhz) ? `${mhz} MHz` : `${mhz.toFixed(1)} MHz`;
  }

  function fmtHz(hz) {
    const n = Number(hz);
    if (!Number.isFinite(n) || n <= 0) return "—";
    if (n >= 1000) {
      const khz = n / 1000;
      return Number.isInteger(khz) ? `${khz} kHz` : `${khz.toFixed(2)} kHz`;
    }
    return Number.isInteger(n) ? `${n} Hz` : `${n.toFixed(1)} Hz`;
  }

  function cleanPinCfgForJson(raw) {
    if (!raw || typeof raw !== "object" || !raw.func) return null;
    const out = { func: String(raw.func) };
    if (raw.signal) out.signal = String(raw.signal);
    if (raw.label) out.label = String(raw.label).replace(/[^A-Za-z0-9_]/g, "").slice(0, 24);
    if (raw.pull && ["none", "up", "down"].includes(raw.pull) && raw.pull !== "none") {
      out.pull = raw.pull;
    } else if (raw.pull === "none" && out.func === "exti") {
      out.pull = "none";
    }
    if (out.func === "exti" && raw.edge && ["rising", "falling", "both"].includes(raw.edge)) {
      out.edge = raw.edge;
    }
    if (out.func === "gpio_out") {
      if (raw.level === 0 || raw.level === 1) out.level = raw.level;
      if (raw.od === true) out.od = true;
    }
    return out;
  }

  function cleanPeriphCfgForJson(kind, raw) {
    if (!raw || typeof raw !== "object") return null;
    if (kind === "uart") {
      const out = {};
      if (Number.isFinite(Number(raw.baud)) && Number(raw.baud) > 0) out.baud = Math.round(Number(raw.baud));
      if (Number.isFinite(Number(raw.bits))) out.bits = Number(raw.bits);
      if (raw.parity) out.parity = String(raw.parity);
      if (Number.isFinite(Number(raw.stop))) out.stop = Number(raw.stop);
      return Object.keys(out).length ? out : null;
    }
    if (kind === "i2c") {
      const hz = Number(raw.hz);
      return Number.isFinite(hz) && hz > 0 ? { hz: Math.round(hz) } : null;
    }
    if (kind === "tim") {
      const out = {};
      if (Number.isFinite(Number(raw.psc)) && Number(raw.psc) >= 0) out.psc = Math.round(Number(raw.psc));
      if (Number.isFinite(Number(raw.arr)) && Number(raw.arr) >= 0) out.arr = Math.round(Number(raw.arr));
      return Object.keys(out).length ? out : null;
    }
    if (kind === "adc") {
      const bits = Number(raw.bits);
      return Number.isFinite(bits) && bits > 0 ? { bits: Math.round(bits) } : null;
    }
    return null;
  }

  function inferPeriphFromSignal(signal) {
    const s = String(signal || "").toUpperCase();
    let m = s.match(/^(LPUART\d+|USART\d+|UART\d+)_/);
    if (m) return { name: m[1], kind: "uart" };
    m = s.match(/^(I2C\d+)_/);
    if (m) return { name: m[1], kind: "i2c" };
    m = s.match(/^(TIM\d+|LEDC\d*|PWM\d+)_/);
    if (m) return { name: m[1], kind: "tim" };
    m = s.match(/^(ADC\d+)_/);
    if (m) return { name: m[1], kind: "adc" };
    m = s.match(/^((?:V|H|F)?SPI\d*)_/);
    if (m) return { name: m[1], kind: "spi" };
    m = s.match(/^((?:FD)?CAN\d+)_/);
    if (m) return { name: m[1], kind: "can" };
    return null;
  }

  function formatPinSide(side, { isMeasured = false, isEmulator = false } = {}) {
    if (isMeasured && isEmulator) return { text: "chỉ có ở Mô phỏng nhanh", note: true };
    if (!side) return { text: "—", note: false };
    if (side.why && (side.value === null || side.func === null || side.mode === null)) {
      return { text: String(side.why), note: true };
    }
    const parts = [];
    const fn = side.func || side.mode || "";
    if (fn) parts.push(FUNC_SHORT[fn] || fn);
    if (side.signal || side.af) parts.push(side.signal || side.af);
    if (side.pull && side.pull !== "none") parts.push(`pull-${side.pull}`);
    if (side.edge) parts.push(side.edge);
    if (Number.isFinite(Number(side.hz)) && Number(side.hz) > 0) parts.push(fmtHz(side.hz));
    if (side.label) parts.push(`"${side.label}"`);
    return { text: parts.join(" · ") || "—", note: false };
  }

  function formatPeriphSide(kind, side, { isMeasured = false, isEmulator = false } = {}) {
    if (isMeasured && isEmulator) return { text: "chỉ có ở Mô phỏng nhanh", note: true };
    if (!side) return { text: "—", note: false };
    if (side.why && (side.baud === null || side.hz === null || side.value === null)) {
      return { text: String(side.why), note: true };
    }
    if (kind === "uart") {
      const b = side.baud === null && side.why ? side.why : side.baud ? `${side.baud} baud` : "";
      const frame = side.bits ? `${side.bits}${(side.parity || "N")[0].toUpperCase()}${side.stop || 1}` : "";
      const txt = [b, frame].filter(Boolean).join(" ");
      return { text: txt || "—", note: side.baud === null && Boolean(side.why) };
    }
    if (kind === "i2c") {
      if (side.hz === null && side.why) return { text: String(side.why), note: true };
      return { text: side.hz ? fmtHz(side.hz) : "—", note: false };
    }
    if (kind === "tim") {
      const bits = [];
      if (side.psc !== undefined && side.psc !== null) bits.push(`PSC=${side.psc}`);
      if (side.arr !== undefined && side.arr !== null) bits.push(`ARR=${side.arr}`);
      if (side.hz) bits.push(fmtHz(side.hz));
      return { text: bits.join(" · ") || "—", note: false };
    }
    if (kind === "adc") {
      return { text: side.bits ? `${side.bits}-bit` : "—", note: false };
    }
    return { text: JSON.stringify(side), note: false };
  }

  class VhalConfigController {
    constructor(deps) {
      this.deps = deps;
      this.activeSubTab = "pins"; // pins | clock | periph | compare | issues
      this.selectedNodeId = null;
      this.selectedPin = null;
      this.lastReport = null;
      this.liveNodeReports = new Map(); // nodeId -> node report from WS config_status
      this.pinChoicesCache = new Map(); // boardId -> { board, mcu, pins }
      this.clockTreePreview = null; // latest /api/project/clock_tree response
      this.clockTreeBoard = null;
      this.checkTimer = null;
      this.checkSeq = 0;
      this.pendingCreateAction = null;
      this.pendingCodegen = null;
      this.activeCodegenFileIdx = 0;
      this.expandedIssues = new Set();

      this._bindDom();
    }

    _bindDom() {
      this.sourceBadgeEl = document.getElementById("config-source-badge");
      this.nodeSelectEl = document.getElementById("config-node-select");
      this.subtabsEl = document.getElementById("config-subtabs");
      this.issuesCountEl = document.getElementById("config-issues-count");
      this.errorsBannerEl = document.getElementById("config-errors-banner");
      this.bodyEl = document.getElementById("config-panel-body");
      this.btnCodegen = document.getElementById("btn-config-codegen");
      this.btnRefresh = document.getElementById("btn-config-refresh");

      this.createModalEl = document.getElementById("pinout-create-modal");
      this.createMsgEl = document.getElementById("pinout-create-msg");
      this.btnCreateYes = document.getElementById("btn-pinout-create-yes");
      this.btnCreateNo = document.getElementById("btn-pinout-create-no");
      this.btnCreateClose = document.getElementById("btn-pinout-create-close");

      this.codegenModalEl = document.getElementById("config-codegen-modal");
      this.codegenStyleEl = document.getElementById("config-codegen-style");
      this.codegenNoteEl = document.getElementById("config-codegen-note");
      this.codegenErrEl = document.getElementById("config-codegen-error");
      this.codegenTabsEl = document.getElementById("config-codegen-tabs");
      this.codegenPreviewEl = document.getElementById("config-codegen-preview");
      this.btnCodegenApply = document.getElementById("btn-config-codegen-apply");
      this.btnCodegenCancel = document.getElementById("btn-config-codegen-cancel");
      this.btnCodegenClose = document.getElementById("btn-config-codegen-close");

      if (this.subtabsEl) {
        this.subtabsEl.querySelectorAll(".config-subtab").forEach((btn) => {
          btn.addEventListener("click", () => {
            this.setSubTab(btn.dataset.configTab || "pins");
          });
        });
      }

      if (this.nodeSelectEl) {
        this.nodeSelectEl.addEventListener("change", () => {
          const nid = this.nodeSelectEl.value;
          if (!nid) return;
          this.selectedNodeId = nid;
          this.selectedPin = null;
          this.clockTreePreview = null;
          if (this.deps.store?.isMultiMode?.()) {
            this.deps.store.setActiveNode?.(nid);
          }
          this._ensurePinChoicesForCurrentBoard().then(() => this.render());
        });
      }

      if (this.btnRefresh) {
        this.btnRefresh.addEventListener("click", () => this.scheduleCheck({ immediate: true }));
      }
      if (this.btnCodegen) {
        this.btnCodegen.addEventListener("click", () => this.openCodegenModal());
      }

      const closeCreate = () => this._closeCreateModal(false);
      if (this.btnCreateNo) this.btnCreateNo.addEventListener("click", closeCreate);
      if (this.btnCreateClose) this.btnCreateClose.addEventListener("click", closeCreate);
      if (this.createModalEl) {
        this.createModalEl.addEventListener("click", (e) => {
          if (e.target === this.createModalEl) closeCreate();
        });
      }
      if (this.btnCreateYes) {
        this.btnCreateYes.addEventListener("click", () => this._closeCreateModal(true));
      }

      const closeCodegen = () => this.closeCodegenModal();
      if (this.btnCodegenCancel) this.btnCodegenCancel.addEventListener("click", closeCodegen);
      if (this.btnCodegenClose) this.btnCodegenClose.addEventListener("click", closeCodegen);
      if (this.codegenModalEl) {
        this.codegenModalEl.addEventListener("click", (e) => {
          if (e.target === this.codegenModalEl) closeCodegen();
        });
      }
      if (this.btnCodegenApply) {
        this.btnCodegenApply.addEventListener("click", () => this._applyPendingCodegen());
      }

      window.addEventListener("keydown", (e) => {
        if (e.key === "Escape") {
          if (this.createModalEl && !this.createModalEl.hidden) this._closeCreateModal(false);
          if (this.codegenModalEl && !this.codegenModalEl.hidden) this.closeCodegenModal();
        }
      });
    }

    setSubTab(tab) {
      const valid = ["pins", "clock", "periph", "compare", "issues"].includes(tab) ? tab : "pins";
      this.activeSubTab = valid;
      if (this.subtabsEl) {
        this.subtabsEl.querySelectorAll(".config-subtab").forEach((b) => {
          const isAct = b.dataset.configTab === valid;
          b.classList.toggle("active", isAct);
          b.setAttribute("aria-selected", String(isAct));
        });
      }
      this.render();
    }

    getActiveNodeId() {
      const store = this.deps.store;
      if (store?.isMultiMode?.()) {
        const nodes = store.nodes ? store.nodes() : [];
        if (this.selectedNodeId && nodes.some((n) => n.id === this.selectedNodeId)) {
          return this.selectedNodeId;
        }
        const fromStore = store.selectedBoardNodeId || store.getActiveNodeId?.() || nodes[0]?.id || "main";
        this.selectedNodeId = fromStore;
        return fromStore;
      }
      this.selectedNodeId = "main";
      return "main";
    }

    syncSelectedNode(nodeId) {
      if (!nodeId) return;
      if (this.selectedNodeId !== nodeId) {
        this.selectedNodeId = nodeId;
        this.selectedPin = null;
        this.clockTreePreview = null;
      }
      this._ensurePinChoicesForCurrentBoard().then(() => {
        if (this.deps.isConfigPanelOpen?.()) this.render();
      });
    }

    getBoardProfileForNode(nodeId) {
      const store = this.deps.store;
      const nid = nodeId || this.getActiveNodeId();
      if (store?.isMultiMode?.()) {
        const ns = store.getNodeState?.(nid);
        if (ns?.profile) return ns.profile;
      }
      return this.deps.getSelectedBoardProfile?.() || store?.profile || null;
    }

    getPinoutPath(nodeId) {
      const store = this.deps.store;
      const nid = nodeId || this.getActiveNodeId();
      if (store?.isMultiMode?.() && typeof store.getNodeFilePath === "function") {
        return store.getNodeFilePath(nid, "pinout.json");
      }
      return "pinout.json";
    }

    getPinoutObject(nodeId = null) {
      const path = this.getPinoutPath(nodeId);
      const raw = this.deps.projectFiles?.get(path);
      if (typeof raw !== "string" || !raw.trim()) return null;
      try {
        const parsed = JSON.parse(raw);
        return parsed && typeof parsed === "object" ? parsed : null;
      } catch (_e) {
        return null;
      }
    }

    getNodeReport(nodeId = null) {
      const nid = nodeId || this.getActiveNodeId();
      if (this.liveNodeReports.has(nid)) {
        return this.liveNodeReports.get(nid);
      }
      const list = Array.isArray(this.lastReport?.nodes) ? this.lastReport.nodes : [];
      return list.find((n) => n.id === nid) || list[0] || null;
    }

    getFullReport() {
      if (!this.lastReport) {
        if (this.liveNodeReports.size === 0) return null;
        const nodes = Array.from(this.liveNodeReports.values());
        const issues = nodes.flatMap((n) => Array.isArray(n.issues) ? n.issues : []);
        return {
          nodes,
          errors: [],
          issues,
          summary: {
            error: issues.filter((i) => i.level === "error").length,
            warning: issues.filter((i) => i.level === "warning").length,
            info: issues.filter((i) => i.level === "info").length,
          },
        };
      }
      const mergedNodes = (this.lastReport.nodes || []).map((n) => this.liveNodeReports.get(n.id) || n);
      const issues = mergedNodes.flatMap((n) => Array.isArray(n.issues) ? n.issues : []);
      return {
        ...this.lastReport,
        nodes: mergedNodes,
        issues,
        summary: {
          error: issues.filter((i) => i.level === "error").length,
          warning: issues.filter((i) => i.level === "warning").length,
          info: issues.filter((i) => i.level === "info").length,
        },
      };
    }

    getBoardStatusMap() {
      const map = new Map();
      const rep = this.getFullReport();
      for (const nd of rep?.nodes || []) {
        const iss = Array.isArray(nd.issues) ? nd.issues : [];
        const errCnt = iss.filter((i) => i.level === "error").length;
        const warnCnt = iss.filter((i) => i.level === "warning").length;
        if (errCnt > 0 || warnCnt > 0) {
          map.set(nd.id, {
            level: errCnt > 0 ? "error" : "warning",
            errors: errCnt,
            warnings: warnCnt,
            count: errCnt + warnCnt,
          });
        }
      }
      return map;
    }

    clearForNewProject() {
      clearTimeout(this.checkTimer);
      this.checkSeq += 1;
      this.lastReport = null;
      this.liveNodeReports.clear();
      this.selectedPin = null;
      this.clockTreePreview = null;
      this.expandedIssues.clear();
      this._notifyReportUpdated();
      this.render();
    }

    clearLiveForNode(nodeId = null) {
      if (nodeId) this.liveNodeReports.delete(nodeId);
      else this.liveNodeReports.clear();
    }

    ingestConfigStatus(msg) {
      if (!msg || typeof msg !== "object" || !msg.report) return;
      const nid = String(msg.node || msg.report.id || "main");
      this.liveNodeReports.set(nid, msg.report);
      if (this.lastReport && Array.isArray(this.lastReport.nodes)) {
        const idx = this.lastReport.nodes.findIndex((n) => n.id === nid);
        if (idx >= 0) this.lastReport.nodes[idx] = msg.report;
        else this.lastReport.nodes.push(msg.report);
      }
      this._notifyReportUpdated();
      if (this.deps.isConfigPanelOpen?.()) this.render();
    }

    async fetchPinChoices(boardId) {
      if (!boardId || boardId === "generic") return null;
      if (this.pinChoicesCache.has(boardId)) return this.pinChoicesCache.get(boardId);
      if (this.deps.isOffline?.()) return null;
      try {
        const res = await fetch(`/api/project/pin_choices?board=${encodeURIComponent(boardId)}`);
        if (!res.ok) return null;
        const data = await res.json();
        if (data && data.pins && typeof data.pins === "object") {
          this.pinChoicesCache.set(boardId, data);
          return data;
        }
      } catch (_e) {
        // ignore network error
      }
      return null;
    }

    async _ensurePinChoicesForCurrentBoard() {
      const prof = this.getBoardProfileForNode();
      if (!prof?.id || prof.id === "generic") return null;
      return this.fetchPinChoices(prof.id);
    }

    async fetchClockTree(boardId, clockObj) {
      if (!boardId || boardId === "generic" || this.deps.isOffline?.()) return null;
      try {
        const res = await fetch("/api/project/clock_tree", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ board: boardId, clock: clockObj || {} }),
        });
        const data = await res.json().catch(() => null);
        if (res.ok && data) {
          this.clockTreePreview = data;
          this.clockTreeBoard = boardId;
          return data;
        }
        return data;
      } catch (_e) {
        return null;
      }
    }

    scheduleCheck({ immediate = false, sourceEdited = false } = {}) {
      if (!this.deps.hasActiveBoard?.() || this.deps.isOffline?.()) return Promise.resolve(null);
      if (sourceEdited) this._pendingSourceEdit = true;
      clearTimeout(this.checkTimer);
      const run = async () => {
        const wasSourceEdit = Boolean(this._pendingSourceEdit);
        this._pendingSourceEdit = false;
        const seq = ++this.checkSeq;
        const filesMap = this.deps.buildFilesMap?.();
        if (!filesMap || Object.keys(filesMap).length === 0) return null;
        const prof = this.getBoardProfileForNode();
        if (prof?.id && prof.id !== "generic") {
          this.fetchPinChoices(prof.id);
        }
        try {
          // If user edited source code while firmware is stopped and bridge still holds
          // pre-edit measured telemetry, notify /api/project/analyze first so sync_nodes
          // forgets stale measurements and config_report checks the freshly edited code.
          if (wasSourceEdit) {
            const nid = this.getActiveNodeId();
            const isRunning = this.deps.getFwState?.(nid) === "running";
            const prevNd = this.getNodeReport(nid);
            const hasStaleMeasured = Boolean(
              prevNd &&
                (prevNd.clock?.measured ||
                  (prevNd.periph || []).some((p) => p && p.measured) ||
                  (prevNd.pins || []).some((p) => p && p.measured))
            );
            if (!isRunning && hasStaleMeasured) {
              this.liveNodeReports.delete(nid);
              await fetch("/api/project/analyze", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ files: filesMap }),
              }).catch(() => null);
              if (seq !== this.checkSeq) return null;
            }
          }

          const res = await fetch("/api/project/config", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ files: filesMap }),
          });
          if (seq !== this.checkSeq) return null;
          if (!res.ok) return null;
          const data = await res.json().catch(() => null);
          if (seq !== this.checkSeq || !data || !Array.isArray(data.nodes)) return null;
          this.lastReport = data;
          // Refresh live cache entries with freshly computed report (which already includes bridge measured data)
          for (const nd of data.nodes) {
            if (nd && nd.id) this.liveNodeReports.set(nd.id, nd);
          }
          this._notifyReportUpdated();
          if (this.deps.isConfigPanelOpen?.()) this.render();
          return data;
        } catch (_e) {
          // ignore transient fetch errors
          return null;
        }
      };
      if (immediate) return run();
      this.checkTimer = setTimeout(run, 260);
      return Promise.resolve(null);
    }

    checkNow() {
      return this.scheduleCheck({ immediate: true });
    }

    _notifyReportUpdated() {
      const statusMap = this.getBoardStatusMap();
      this.deps.onConfigUpdated?.(this.getFullReport(), statusMap);
    }

    _buildInitialPinoutFromReport(nodeId) {
      const nid = nodeId || this.getActiveNodeId();
      const prof = this.getBoardProfileForNode(nid);
      const boardId = prof?.id || this.getNodeReport(nid)?.board || "nucleo_f446re";
      const nodeRep = this.getNodeReport(nid);
      const choices = this.pinChoicesCache.get(boardId)?.pins || {};
      const validPinNames = new Set(
        Object.keys(choices).length > 0
          ? Object.keys(choices)
          : (prof?.pins || []).map((p) => p.name)
      );

      const pinout = {
        version: 1,
        board: boardId,
        pins: {},
        clock: {},
        periph: {},
      };

      if (nodeRep) {
        for (const p of nodeRep.pins || []) {
          if (!p?.pin || String(p.pin).includes(":") || !validPinNames.has(p.pin)) continue;
          const src = p.cfg || p.code;
          const clean = cleanPinCfgForJson(src);
          if (clean) {
            if (p.label && !clean.label) clean.label = String(p.label).replace(/[^A-Za-z0-9_]/g, "").slice(0, 24);
            pinout.pins[p.pin] = clean;
          }
        }
        const clkCfg = nodeRep.clock?.config?.config || nodeRep.clock?.code?.config || null;
        if (clkCfg && typeof clkCfg === "object") {
          pinout.clock = JSON.parse(JSON.stringify(clkCfg));
        }
        for (const per of nodeRep.periph || []) {
          const cleanP = cleanPeriphCfgForJson(per.kind, per.cfg || per.code);
          if (cleanP) pinout.periph[per.name] = cleanP;
        }
      }

      if (!pinout.clock || Object.keys(pinout.clock).length === 0) {
        const repTree = nodeRep?.clock?.config || nodeRep?.clock?.code || null;
        const famLower = String(prof?.family || "").toLowerCase();
        if (repTree?.fixed === true || prof?.clock_tree?.fixed === true || famLower === "avr") {
          pinout.clock = { fixed: true, sysclk_mhz: Number(prof?.specs?.clock_mhz) || 16 };
        } else if (famLower === "esp32") {
          const espClk = this._getEsp32ClockInfo(prof, repTree);
          pinout.clock = { cpu_mhz: espClk.defaultMhz };
        } else if (repTree?.mode === "range" || famLower === "rp2") {
          const defMhz =
            Number(repTree?.reset_mhz) ||
            (repTree?.sysclk ? Math.round(Number(repTree.sysclk) / 1e6) : 0) ||
            (String(prof?.chip || "").toLowerCase() === "rp2350"
              ? 150
              : String(prof?.framework || "").toLowerCase() === "arduino"
              ? 133
              : 125);
          pinout.clock = { sysclk_mhz: defMhz };
        } else {
          const defMhz =
            Number(repTree?.reset_mhz) ||
            (repTree?.sysclk ? Math.round(Number(repTree.sysclk) / 1e6) : 0) ||
            16;
          pinout.clock = { sysclk_mhz: defMhz };
        }
      }
      return pinout;
    }

    ensurePinoutAndMutate(nodeId, label, mutatorFn) {
      const nid = nodeId || this.getActiveNodeId();
      const path = this.getPinoutPath(nid);
      const existing = this.getPinoutObject(nid);

      const commitWith = (baseObj) => {
        const nextObj = JSON.parse(JSON.stringify(baseObj));
        if (!nextObj.pins || typeof nextObj.pins !== "object") nextObj.pins = {};
        if (!nextObj.periph || typeof nextObj.periph !== "object") nextObj.periph = {};
        mutatorFn(nextObj);
        const text = JSON.stringify(nextObj, null, 2) + "\n";
        this.deps.store?.commitFileChanges?.(
          label || "Cập nhật pinout.json",
          (files) => {
            files.set(path, text);
          },
          { targetNodeId: nid }
        );
        this.scheduleCheck({ immediate: true });
      };

      if (existing) {
        commitWith(existing);
        return;
      }

      // First edit without pinout.json -> ask user before creating (§29.5)
      this.pendingCreateAction = () => {
        const baseObj = this._buildInitialPinoutFromReport(nid);
        commitWith(baseObj);
      };
      if (this.createMsgEl) {
        const src = this.getNodeReport(nid)?.source;
        const srcHint = src === "ioc" ? ".ioc" : "code/.ioc";
        this.createMsgEl.textContent = `Tạo pinout.json từ cấu hình hiện tại (${srcHint})?`;
      }
      if (this.createModalEl) {
        this.createModalEl.hidden = false;
        this.btnCreateYes?.focus?.();
      } else if (window.confirm("Tạo pinout.json từ cấu hình hiện tại (code/.ioc)?")) {
        const fn = this.pendingCreateAction;
        this.pendingCreateAction = null;
        fn?.();
      }
    }

    _closeCreateModal(confirmed) {
      if (this.createModalEl) this.createModalEl.hidden = true;
      const fn = this.pendingCreateAction;
      this.pendingCreateAction = null;
      if (confirmed && typeof fn === "function") {
        fn();
      }
    }

    selectPin(pinName, nodeId = null) {
      if (nodeId) this.selectedNodeId = nodeId;
      this.selectedPin = pinName ? String(pinName) : null;
      this.activeSubTab = "pins";
      if (this.subtabsEl) {
        this.subtabsEl.querySelectorAll(".config-subtab").forEach((b) => {
          const isAct = b.dataset.configTab === "pins";
          b.classList.toggle("active", isAct);
          b.setAttribute("aria-selected", String(isAct));
        });
      }
      this._ensurePinChoicesForCurrentBoard().then(() => this.render());
      return Boolean(this.selectedPin);
    }

    applyAltPinFix(issue, altObj) {
      if (!issue?.pin || !altObj?.pin) return;
      const nid = issue.node || this.getActiveNodeId();
      const oldPin = issue.pin;
      const newPin = altObj.pin;
      const newSignal = altObj.signal || null;

      this.ensurePinoutAndMutate(nid, `Đổi ${oldPin} → ${newPin}`, (pinout) => {
        const prev = pinout.pins[oldPin] ? { ...pinout.pins[oldPin] } : { func: "gpio_out" };
        delete pinout.pins[oldPin];
        if (newSignal) prev.signal = newSignal;
        else if (prev.func === "gpio_out" || prev.func === "gpio_in" || prev.func === "exti") delete prev.signal;
        pinout.pins[newPin] = prev;
      });
      this.selectedPin = newPin;
    }

    async openCodegenModal() {
      if (!this.codegenModalEl || !this.deps.hasActiveBoard?.()) return;
      const nid = this.getActiveNodeId();
      const filesMap = this.deps.buildFilesMap?.();
      if (!filesMap) return;

      this.pendingCodegen = null;
      this.activeCodegenFileIdx = 0;
      if (this.codegenErrEl) {
        this.codegenErrEl.hidden = true;
        this.codegenErrEl.textContent = "";
      }
      if (this.codegenTabsEl) this.codegenTabsEl.textContent = "";
      if (this.codegenPreviewEl) this.codegenPreviewEl.textContent = "Đang sinh mã cấu hình…";
      if (this.btnCodegenApply) this.btnCodegenApply.disabled = true;
      this.codegenModalEl.hidden = false;

      try {
        const res = await fetch("/api/project/config/codegen", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ files: filesMap, node: nid }),
        });
        const data = await res.json().catch(() => null);
        if (!res.ok || !data || data.ok === false) {
          if (this.codegenErrEl) {
            this.codegenErrEl.textContent = data?.error || "Không thể sinh code từ cấu hình hiện tại.";
            this.codegenErrEl.hidden = false;
          }
          if (this.codegenPreviewEl) this.codegenPreviewEl.textContent = "";
          return;
        }
        this.pendingCodegen = { ...data, node: nid };
        if (this.codegenStyleEl) this.codegenStyleEl.textContent = data.style ? `style: ${data.style}` : "";
        if (this.codegenNoteEl) {
          this.codegenNoteEl.textContent =
            data.style === "hal"
              ? "Xem trước mã STM32 HAL. Khi chèn vào dự án, các khối mã bên trong USER CODE BEGIN/END của bạn được giữ nguyên."
              : "Xem trước mã khởi tạo từ cấu hình hiện tại. Nhấn \"Chèn vào dự án\" để ghi vào tệp nguồn (có Undo).";
        }
        this._renderCodegenPreview();
        if (this.btnCodegenApply) this.btnCodegenApply.disabled = false;
      } catch (err) {
        if (this.codegenErrEl) {
          this.codegenErrEl.textContent = `Lỗi kết nối khi sinh code: ${err.message}`;
          this.codegenErrEl.hidden = false;
        }
        if (this.codegenPreviewEl) this.codegenPreviewEl.textContent = "";
      }
    }

    _renderCodegenPreview() {
      if (!this.pendingCodegen) return;
      const files = Array.isArray(this.pendingCodegen.files) ? this.pendingCodegen.files : [];
      if (this.codegenTabsEl) {
        this.codegenTabsEl.textContent = "";
        files.forEach((f, idx) => {
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = `config-codegen-tab${idx === this.activeCodegenFileIdx ? " active" : ""}`;
          btn.textContent = f.path;
          btn.addEventListener("click", () => {
            this.activeCodegenFileIdx = idx;
            this._renderCodegenPreview();
          });
          this.codegenTabsEl.appendChild(btn);
        });
      }
      const cur = files[this.activeCodegenFileIdx] || files[0];
      if (this.codegenPreviewEl) {
        this.codegenPreviewEl.textContent = cur ? cur.content : (this.pendingCodegen.snippet || "");
      }
    }

    _applyPendingCodegen() {
      if (!this.pendingCodegen || !Array.isArray(this.pendingCodegen.files)) return;
      const nid = this.pendingCodegen.node || this.getActiveNodeId();
      const store = this.deps.store;
      const isMulti = Boolean(store?.isMultiMode?.());
      const nodeDir = isMulti ? (store.getNodeState?.(nid)?.dir || "") : "";
      const genFiles = this.pendingCodegen.files;
      let primaryPath = null;

      store?.commitFileChanges?.(
        "Chèn code cấu hình (H2)",
        (files) => {
          for (const f of genFiles) {
            if (!f || !f.path) continue;
            const targetPath = nodeDir && !f.path.startsWith(`${nodeDir}/`) ? `${nodeDir}/${f.path}` : f.path;
            files.set(targetPath, String(f.content || ""));
            if (!primaryPath && /\.(c|ino|cpp)$/i.test(targetPath) && !/msp\.c$/i.test(targetPath)) {
              primaryPath = targetPath;
            }
          }
        },
        { targetNodeId: nid }
      );

      this.closeCodegenModal();
      if (primaryPath) {
        this.deps.openFileAtLine?.(primaryPath, 1, nid);
      }
      this.deps.setStatusDetail?.("Đã chèn mã cấu hình vào dự án (Ctrl+Z để hoàn tác).");
      this.scheduleCheck({ immediate: true });
    }

    closeCodegenModal() {
      if (this.codegenModalEl) this.codegenModalEl.hidden = true;
      this.pendingCodegen = null;
    }

    render() {
      if (!this.bodyEl) return;
      const hasBoard = Boolean(this.deps.hasActiveBoard?.());
      const store = this.deps.store;

      // Sync multi-board node dropdown
      if (this.nodeSelectEl) {
        const isMulti = Boolean(store?.isMultiMode?.());
        this.nodeSelectEl.hidden = !isMulti;
        if (isMulti) {
          const nodes = store.nodes ? store.nodes() : [];
          const curNid = this.getActiveNodeId();
          this.nodeSelectEl.textContent = "";
          for (const n of nodes) {
            const opt = document.createElement("option");
            opt.value = n.id;
            opt.textContent = `${n.name || n.id} (${n.board})`;
            if (n.id === curNid) opt.selected = true;
            this.nodeSelectEl.appendChild(opt);
          }
        }
      }

      const nid = this.getActiveNodeId();
      const prof = this.getBoardProfileForNode(nid);
      const nodeRep = this.getNodeReport(nid);
      const fullRep = this.getFullReport();

      // Update source badge
      if (this.sourceBadgeEl) {
        if (!hasBoard || !prof) {
          this.sourceBadgeEl.textContent = "—";
          this.sourceBadgeEl.title = "";
        } else if (nodeRep) {
          const srcMap = { pinout: "pinout.json", ioc: ".ioc", code: "code" };
          this.sourceBadgeEl.textContent = srcMap[nodeRep.source] || nodeRep.source || "code";
          this.sourceBadgeEl.dataset.configSource = nodeRep.source || "code";
          this.sourceBadgeEl.title = nodeRep.file ? `Nguồn: ${nodeRep.file}` : "Đọc từ code";
        } else {
          this.sourceBadgeEl.textContent = this.getPinoutObject(nid) ? "pinout.json" : "code";
        }
      }

      // Update issues count pill
      const nodeIssues = Array.isArray(nodeRep?.issues) ? nodeRep.issues : [];
      const errCnt = nodeIssues.filter((i) => i.level === "error").length;
      const warnCnt = nodeIssues.filter((i) => i.level === "warning").length;
      if (this.issuesCountEl) {
        const total = nodeIssues.length;
        this.issuesCountEl.hidden = total === 0;
        this.issuesCountEl.textContent = String(total);
        this.issuesCountEl.classList.toggle("is-error", errCnt > 0);
      }

      // File errors banner
      const fileErrs = Array.isArray(fullRep?.errors) ? fullRep.errors : [];
      if (this.errorsBannerEl) {
        if (fileErrs.length > 0) {
          this.errorsBannerEl.hidden = false;
          this.errorsBannerEl.textContent = fileErrs.join(" · ");
        } else {
          this.errorsBannerEl.hidden = true;
          this.errorsBannerEl.textContent = "";
        }
      }

      this.bodyEl.textContent = "";
      if (!hasBoard || !prof || prof.id === "generic") {
        const empty = document.createElement("div");
        empty.className = "config-empty-hint";
        empty.textContent = hasBoard
          ? "Board Generic dùng chân cố định — hãy chọn STM32 (Nucleo / Blue Pill), ESP32, Arduino AVR hoặc Raspberry Pi Pico để cấu hình chân và clock."
          : "Đặt board lên bàn để xem và chỉnh cấu hình chân, clock và ngoại vi.";
        this.bodyEl.appendChild(empty);
        return;
      }

      // Phase M1 (§36.6): Board hardware summary bar (Flash / RAM / Clock + unsimulated onboard peripherals)
      const specsMeta = typeof window.__vhalGetBoardSpecsMeta === "function" ? window.__vhalGetBoardSpecsMeta(prof) : null;
      const onboardPinsCount = (Array.isArray(prof.pins) ? prof.pins : []).filter((p) => Boolean(p.onboard)).length;
      if (specsMeta && (specsMeta.flash || specsMeta.ram || specsMeta.clock || specsMeta.unsimulated || onboardPinsCount > 0)) {
        const infoBar = document.createElement("div");
        infoBar.className = "config-board-specs-bar";
        infoBar.id = "config-board-specs";
        infoBar.dataset.boardId = prof.id || "";
        const mainLine = document.createElement("div");
        mainLine.className = "config-board-specs-main";
        const parts = [
          specsMeta.mcu,
          specsMeta.flash ? `Flash ${specsMeta.flash}` : "",
          specsMeta.ram,
          specsMeta.psram || "",
          specsMeta.clock,
          specsMeta.adc_bits ? `ADC ${specsMeta.adc_bits}-bit` : "",
        ].filter(Boolean);
        mainLine.textContent = parts.join(" · ");
        infoBar.appendChild(mainLine);
        if (specsMeta.unsimulated) {
          const note = document.createElement("div");
          note.className = "config-board-specs-note";
          note.textContent = `Không mô phỏng: ${specsMeta.unsimulated}`;
          infoBar.appendChild(note);
        } else if (specsMeta.notes) {
          const note = document.createElement("div");
          note.className = "config-board-specs-note";
          note.textContent = specsMeta.notes;
          infoBar.appendChild(note);
        }
        this.bodyEl.appendChild(infoBar);
      }

      if (this.activeSubTab === "pins") {
        this._renderPinsView(prof, nodeRep, nid);
      } else if (this.activeSubTab === "clock") {
        this._renderClockView(prof, nodeRep, nid);
      } else if (this.activeSubTab === "periph") {
        this._renderPeriphView(prof, nodeRep, nid);
      } else if (this.activeSubTab === "compare") {
        this._renderCompareView(prof, nodeRep, nid);
      } else if (this.activeSubTab === "issues") {
        this._renderIssuesView(prof, nodeRep, nid);
      }
    }

    _renderPinsView(prof, nodeRep, nid) {
      const split = document.createElement("div");
      split.className = "config-pins-split";

      const leftWrap = document.createElement("div");
      leftWrap.className = "config-pinmap-wrap";

      // Legend
      const legend = document.createElement("div");
      legend.className = "config-legend";
      for (const [fn, lbl] of LEGEND_FUNCS) {
        const it = document.createElement("span");
        it.className = "config-legend-item";
        const dot = document.createElement("span");
        dot.className = `config-legend-dot fn-${fn}`;
        it.append(dot, document.createTextNode(lbl));
        legend.appendChild(it);
      }
      leftWrap.appendChild(legend);

      // Build map of pin report entries & issues by pin
      const pinInfoByName = new Map();
      for (const p of nodeRep?.pins || []) pinInfoByName.set(p.pin, p);
      const pinIssueLevel = new Map();
      for (const iss of nodeRep?.issues || []) {
        if (!iss.pin) continue;
        const prev = pinIssueLevel.get(iss.pin);
        if (iss.level === "error" || (iss.level === "warning" && prev !== "error")) {
          pinIssueLevel.set(iss.pin, iss.level);
        }
      }
      const validProfilePins = new Set((prof.pins || []).map((p) => p.name));
      const profilePinMap = new Map((prof.pins || []).map((p) => [p.name, p]));

      const headersGrid = document.createElement("div");
      headersGrid.className = "config-headers-grid";

      const baseHeaders = Array.isArray(prof.layout?.headers) && prof.layout.headers.length > 0
        ? prof.layout.headers
        : [{ name: "PINS", cols: 2, pins: (prof.pins || []).map((p) => p.name) }];

      // Phase M4 (§39.5): Include non-header onboard pins (e.g. Pico GP25 LED) in an "Onboard" card
      const headerPinSet = new Set();
      for (const h of baseHeaders) {
        for (const pn of h.pins || []) headerPinSet.add(pn);
      }
      const extraOnboardPins = (prof.pins || [])
        .filter((p) => p && p.name && !headerPinSet.has(p.name))
        .map((p) => p.name);
      const headers =
        extraOnboardPins.length > 0
          ? [...baseHeaders, { name: "Onboard", cols: 1, pins: extraOnboardPins }]
          : baseHeaders;

      for (const hdr of headers) {
        const card = document.createElement("div");
        card.className = "config-header-card";
        card.dataset.headerName = hdr.name || "";

        const hTitle = document.createElement("div");
        hTitle.className = "config-header-title";
        const hName = document.createElement("span");
        hName.textContent = hdr.name || "Header";
        const hCnt = document.createElement("span");
        hCnt.textContent = `${(hdr.pins || []).length}`;
        hTitle.append(hName, hCnt);
        card.appendChild(hTitle);

        const colsNum = Number(hdr.cols) || 1;
        const grid = document.createElement("div");
        grid.className = `config-header-pins ${colsNum === 2 ? "cols-2" : colsNum > 2 ? "cols-row" : "cols-1"}`;

        for (const pName of hdr.pins || []) {
          const isConfigurable = validProfilePins.has(pName);
          const profPin = profilePinMap.get(pName) || null;
          const onboardTxt = profPin?.onboard ? String(profPin.onboard) : "";
          const pRep = pinInfoByName.get(pName) || null;
          const activeCfg = pRep?.cfg || pRep?.code || null;
          const fn = activeCfg?.func || "";
          const issLv = pinIssueLevel.get(pName) || null;
          const stateCls =
            pRep?.state === "conflict" || issLv === "error"
              ? "state-conflict"
              : pRep?.state === "mismatch" || issLv === "warning"
              ? "state-mismatch"
              : "";

          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = [
            "config-pin-btn",
            !isConfigurable ? "is-power" : "",
            onboardTxt ? "has-onboard" : "",
            fn ? `fn-${fn}` : "",
            stateCls,
            this.selectedPin === pName ? "is-selected" : "",
          ].filter(Boolean).join(" ");
          btn.dataset.configPin = pName;
          if (fn) btn.dataset.pinFunc = fn;
          if (pRep?.state) btn.dataset.pinState = pRep.state;
          if (onboardTxt) btn.dataset.onboard = onboardTxt;
          btn.disabled = !isConfigurable;

          const top = document.createElement("span");
          top.className = "config-pin-top";
          top.textContent = onboardTxt ? `${pName} •` : pName;
          const sub = document.createElement("span");
          sub.className = "config-pin-sub";
          const lblTxt =
            pRep?.label ||
            activeCfg?.signal ||
            (fn ? FUNC_SHORT[fn] || fn : onboardTxt ? onboardTxt : isConfigurable ? "—" : "nguồn/NC");
          sub.textContent = lblTxt;
          btn.append(top, sub);

          if (isConfigurable) {
            const obNote = onboardTxt ? ` · trên board có ${onboardTxt}` : "";
            btn.title = `${pName}${pRep?.label ? ` (${pRep.label})` : ""}${fn ? ` · ${FUNC_LABELS[fn] || fn}` : ""}${activeCfg?.signal ? ` · ${activeCfg.signal}` : ""}${obNote}`;
            btn.addEventListener("click", () => {
              this.selectedPin = pName;
              this._ensurePinChoicesForCurrentBoard().then(() => this.render());
            });
          } else {
            btn.title = `${pName} (không cấu hình GPIO)`;
          }
          grid.appendChild(btn);
        }
        card.appendChild(grid);
        headersGrid.appendChild(card);
      }

      leftWrap.appendChild(headersGrid);
      split.appendChild(leftWrap);

      // Right side: Pin Editor (when pin selected) OR compact issue summary
      const rightBox = document.createElement("div");
      rightBox.className = "config-pin-editor";
      rightBox.id = "config-pin-editor";
      if (this.selectedPin && validProfilePins.has(this.selectedPin)) {
        this._renderPinEditor(rightBox, prof, nodeRep, nid, this.selectedPin);
      } else {
        this._renderPinEditorPlaceholder(rightBox, nodeRep);
      }
      split.appendChild(rightBox);

      this.bodyEl.appendChild(split);
    }

    _renderPinEditorPlaceholder(box, nodeRep) {
      const head = document.createElement("div");
      head.className = "config-pin-editor-head";
      const t = document.createElement("span");
      t.className = "config-pin-editor-title";
      t.textContent = "Chọn một chân";
      head.appendChild(t);
      box.appendChild(head);

      const p = document.createElement("div");
      p.className = "config-choice-why";
      p.textContent = "Click vào bất kỳ chân GPIO nào trên sơ đồ bên trái để đổi chức năng, gán label, pull-up/down hoặc cạnh EXTI.";
      box.appendChild(p);

      const iss = Array.isArray(nodeRep?.issues) ? nodeRep.issues : [];
      if (iss.length > 0) {
        const hdr = document.createElement("div");
        hdr.className = "config-card-title";
        hdr.textContent = `Cảnh báo / Lệch (${iss.length})`;
        box.appendChild(hdr);
        for (const item of iss.slice(0, 4)) {
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "config-choice-btn";
          btn.textContent = `${item.level === "error" ? "✕" : "⚠"} ${item.message}`;
          btn.addEventListener("click", () => {
            if (item.pin) this.selectPin(item.pin, item.node || this.getActiveNodeId());
            else this.setSubTab("issues");
          });
          box.appendChild(btn);
        }
      }
    }

    _renderPinEditor(box, prof, nodeRep, nid, pinName) {
      const pinRep = (nodeRep?.pins || []).find((p) => p.pin === pinName) || null;
      const curCfg = this.getPinoutObject(nid)?.pins?.[pinName] || pinRep?.cfg || pinRep?.code || null;
      const choicesData = this.pinChoicesCache.get(prof.id);
      const choices = choicesData?.pins?.[pinName] || null;

      const head = document.createElement("div");
      head.className = "config-pin-editor-head";
      const title = document.createElement("span");
      title.className = "config-pin-editor-title";
      title.textContent = pinName;
      const clearBtn = document.createElement("button");
      clearBtn.type = "button";
      clearBtn.className = "btn btn-xs";
      clearBtn.id = "btn-cfg-pin-clear";
      clearBtn.textContent = "Bỏ dùng";
      clearBtn.title = "Xóa cấu hình của chân này khỏi pinout.json";
      clearBtn.addEventListener("click", () => {
        this.ensurePinoutAndMutate(nid, `Xóa cấu hình chân ${pinName}`, (pinout) => {
          delete pinout.pins[pinName];
        });
      });
      head.append(title, clearBtn);
      box.appendChild(head);

      // Phase M1 (§36.6): onboard hardware badge for pins occupied on the PCB (e.g. LIS3DSH, CS43L22, USB OTG)
      const profPin = (prof.pins || []).find((p) => p.name === pinName) || null;
      if (profPin?.onboard) {
        const obBadge = document.createElement("div");
        obBadge.className = "config-onboard-badge";
        obBadge.dataset.onboardPin = pinName;
        obBadge.dataset.onboard = profPin.onboard;
        obBadge.textContent = `📌 trên board có ${profPin.onboard}`;
        box.appendChild(obBadge);
      }

      // Choices list from /api/project/pin_choices
      const list = document.createElement("div");
      list.className = "config-choices-list";
      list.id = "config-pin-choices";
      if (!choices) {
        const loading = document.createElement("div");
        loading.className = "config-choice-why";
        loading.textContent = "Đang tải danh sách chức năng chân…";
        list.appendChild(loading);
        this.fetchPinChoices(prof.id).then(() => this.render());
      } else {
        for (const ch of choices) {
          const isCur = Boolean(
            curCfg &&
            curCfg.func === ch.func &&
            (!ch.signal || curCfg.signal === ch.signal)
          );
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = `config-choice-btn${isCur ? " is-active" : ""}${!ch.ok ? " is-disabled" : ""}`;
          btn.disabled = !ch.ok;
          btn.dataset.pinChoiceFunc = ch.func;
          btn.dataset.pinChoiceSignal = ch.signal || "";
          btn.dataset.pinChoiceOk = String(Boolean(ch.ok));

          const main = document.createElement("span");
          main.textContent = ch.signal ? `${FUNC_LABELS[ch.func] || ch.func} · ${ch.signal}` : (FUNC_LABELS[ch.func] || ch.func);
          btn.appendChild(main);

          if (!ch.ok && ch.why) {
            const why = document.createElement("span");
            why.className = "config-choice-why";
            why.textContent = ch.why;
            btn.appendChild(why);
          }

          if (ch.ok) {
            btn.addEventListener("click", () => {
              this.ensurePinoutAndMutate(nid, `Đặt ${pinName} = ${ch.signal || ch.func}`, (pinout) => {
                const prev = pinout.pins[pinName] || {};
                const next = { func: ch.func };
                if (ch.signal) next.signal = ch.signal;
                if (prev.label) next.label = prev.label;
                if (ch.func === "exti") next.edge = prev.edge || "falling";
                if (ch.func === "gpio_out") next.level = prev.level === 1 ? 1 : 0;
                if (prev.pull && prev.pull !== "none") next.pull = prev.pull;
                pinout.pins[pinName] = next;
                const inf = inferPeriphFromSignal(ch.signal);
                if (inf && !pinout.periph[inf.name]) {
                  if (inf.kind === "uart") pinout.periph[inf.name] = { baud: 115200, bits: 8, parity: "none", stop: 1 };
                  else if (inf.kind === "i2c") pinout.periph[inf.name] = { hz: 100000 };
                  else if (inf.kind === "tim") pinout.periph[inf.name] = { psc: 89, arr: 999 };
                  else if (inf.kind === "adc") {
                    const defBits = Number(prof?.specs?.adc_bits) || (String(prof?.family || "").toLowerCase() === "avr" ? 10 : 12);
                    pinout.periph[inf.name] = { bits: defBits };
                  }
                }
              });
            });
          }
          list.appendChild(btn);
        }
      }
      box.appendChild(list);

      // Pin attributes: Label, Pull, EXTI Edge, Level, Open-Drain
      if (curCfg && curCfg.func) {
        const form = document.createElement("div");
        form.className = "config-form-grid";

        const mkField = (lbl, el) => {
          const wrap = document.createElement("label");
          wrap.className = "config-field";
          const sp = document.createElement("span");
          sp.textContent = lbl;
          wrap.append(sp, el);
          return wrap;
        };

        const inpLabel = document.createElement("input");
        inpLabel.id = "cfg-pin-label";
        inpLabel.type = "text";
        inpLabel.maxLength = 24;
        inpLabel.placeholder = "VD: LD2, BTN1";
        inpLabel.value = curCfg.label || pinRep?.label || "";
        inpLabel.addEventListener("change", () => {
          const clean = inpLabel.value.replace(/[^A-Za-z0-9_]/g, "").slice(0, 24);
          this.ensurePinoutAndMutate(nid, `Đặt nhãn ${pinName}`, (pinout) => {
            const p = pinout.pins[pinName] || cleanPinCfgForJson(curCfg) || { func: curCfg.func };
            if (clean) p.label = clean;
            else delete p.label;
            pinout.pins[pinName] = p;
          });
        });
        form.appendChild(mkField("Label (#define)", inpLabel));

        const selPull = document.createElement("select");
        selPull.id = "cfg-pin-pull";
        for (const [v, t] of [["none", "Không (none)"], ["up", "Kéo lên (up)"], ["down", "Kéo xuống (down)"]]) {
          const o = document.createElement("option");
          o.value = v;
          o.textContent = t;
          if ((curCfg.pull || "none") === v) o.selected = true;
          selPull.appendChild(o);
        }
        selPull.addEventListener("change", () => {
          this.ensurePinoutAndMutate(nid, `Đặt pull ${pinName}`, (pinout) => {
            const p = pinout.pins[pinName] || cleanPinCfgForJson(curCfg) || { func: curCfg.func };
            p.pull = selPull.value;
            pinout.pins[pinName] = p;
          });
        });
        form.appendChild(mkField("Điện trở kéo", selPull));

        if (curCfg.func === "exti") {
          const selEdge = document.createElement("select");
          selEdge.id = "cfg-pin-edge";
          for (const [v, t] of [["falling", "Cạnh xuống"], ["rising", "Cạnh lên"], ["both", "Cả hai cạnh"]]) {
            const o = document.createElement("option");
            o.value = v;
            o.textContent = t;
            if ((curCfg.edge || "falling") === v) o.selected = true;
            selEdge.appendChild(o);
          }
          selEdge.addEventListener("change", () => {
            this.ensurePinoutAndMutate(nid, `Đặt cạnh EXTI ${pinName}`, (pinout) => {
              const p = pinout.pins[pinName] || cleanPinCfgForJson(curCfg) || { func: "exti" };
              p.edge = selEdge.value;
              pinout.pins[pinName] = p;
            });
          });
          form.appendChild(mkField("Cạnh ngắt EXTI", selEdge));
        }

        if (curCfg.func === "gpio_out") {
          const selLvl = document.createElement("select");
          selLvl.id = "cfg-pin-level";
          for (const [v, t] of [["0", "Thấp (0)"], ["1", "Cao (1)"]]) {
            const o = document.createElement("option");
            o.value = v;
            o.textContent = t;
            if (String(curCfg.level ?? 0) === v) o.selected = true;
            selLvl.appendChild(o);
          }
          selLvl.addEventListener("change", () => {
            this.ensurePinoutAndMutate(nid, `Đặt mức đầu ${pinName}`, (pinout) => {
              const p = pinout.pins[pinName] || cleanPinCfgForJson(curCfg) || { func: "gpio_out" };
              p.level = Number(selLvl.value) ? 1 : 0;
              pinout.pins[pinName] = p;
            });
          });
          form.appendChild(mkField("Mức ban đầu", selLvl));

          const odWrap = document.createElement("label");
          odWrap.className = "config-field config-field-check";
          const chkOd = document.createElement("input");
          chkOd.id = "cfg-pin-od";
          chkOd.type = "checkbox";
          chkOd.checked = Boolean(curCfg.od);
          chkOd.addEventListener("change", () => {
            this.ensurePinoutAndMutate(nid, `Đặt open-drain ${pinName}`, (pinout) => {
              const p = pinout.pins[pinName] || cleanPinCfgForJson(curCfg) || { func: "gpio_out" };
              if (chkOd.checked) p.od = true;
              else delete p.od;
              pinout.pins[pinName] = p;
            });
          });
          odWrap.append(chkOd, document.createTextNode("Open-drain"));
          form.appendChild(odWrap);
        }

        box.appendChild(form);
      }

      // Quick 3-source summary for this pin
      if (pinRep) {
        const isEmu = Boolean(this.deps.isEmulatorEngine?.());
        const sum = document.createElement("div");
        sum.className = "config-choice-why";
        const wiredStr = (pinRep.wired || []).map((w) => `${w.part || w.slot} (${w.role})`).join(", ") || "chưa nối";
        sum.textContent = `Cấu hình: ${formatPinSide(pinRep.cfg).text} · Code: ${formatPinSide(pinRep.code).text} · Đo: ${formatPinSide(pinRep.measured, { isMeasured: true, isEmulator: isEmu }).text} · Dây: ${wiredStr}`;
        box.appendChild(sum);
      }
    }

    _getEsp32ClockInfo(prof, tree = null) {
      const chip = String(prof?.chip || "").toLowerCase();
      const model = String(prof?.layout?.model || "").toLowerCase();
      const rawMax = tree?.max?.sysclk ?? prof?.specs?.clock_mhz ?? prof?.clock_mhz;
      let maxMhz = Number(rawMax) || 0;
      if (maxMhz > 1000) maxMhz = Math.round(maxMhz / 1e6);
      if (!maxMhz) {
        maxMhz = chip === "esp32c3" || model === "esp32c3_devkitm" ? 160 : 240;
      }
      let choices =
        Array.isArray(tree?.cpu) && tree.cpu.length > 0
          ? tree.cpu.map((v) => Number(v)).filter((v) => Number.isFinite(v) && v > 0)
          : [80, 160, 240].filter((m) => m <= maxMhz);
      if (choices.length === 0) choices = [maxMhz];
      const resetMhz = Number(tree?.reset_mhz) || 0;
      const defaultMhz = choices.includes(resetMhz) ? resetMhz : choices[choices.length - 1];
      return { maxMhz, choices, defaultMhz };
    }

    _renderClockView(prof, nodeRep, nid) {
      const fam = String(prof.family || "").toLowerCase();
      const isEsp = fam === "esp32";
      const pinoutClk = this.getPinoutObject(nid)?.clock || null;
      const repClk = nodeRep?.clock?.config || nodeRep?.clock?.code || null;
      const tree =
        this.clockTreeBoard === prof.id && this.clockTreePreview
          ? this.clockTreePreview
          : repClk;
      const treeChip = String(tree?.chip || "").toLowerCase();
      const isL4 = fam === "stm32l4" || treeChip === "l4";
      const isF4 = fam === "stm32f4" || treeChip === "f4";
      const isG0 = fam === "stm32g0" || treeChip === "g0";
      const isG4 = fam === "stm32g4" || treeChip === "g4";
      const isH7 = fam === "stm32h7" || treeChip === "h7";
      const isH5 = fam === "stm32h5" || treeChip === "h5";
      const isHx = isH7 || isH5 || Boolean(tree?.vos_limits);
      const isPllr = isL4 || isG0 || isG4;
      const isSingleApb = isG0 || Boolean(tree && tree.sysclk != null && tree.pclk2 === null);
      const treeBuses = Array.isArray(tree?.buses)
        ? tree.buses.map((b) => String(b).toLowerCase())
        : isH7
        ? ["apb1", "apb2", "apb3", "apb4"]
        : isH5
        ? ["apb1", "apb2", "apb3"]
        : isSingleApb
        ? ["apb1"]
        : ["apb1", "apb2"];
      const hasApb3 = treeBuses.includes("apb3");
      const hasApb4 = treeBuses.includes("apb4");
      const isFixedClock = Boolean(
        tree?.fixed === true ||
          prof?.clock_tree?.fixed === true ||
          fam === "avr"
      );
      const isRangeClock = Boolean(
        !isFixedClock &&
          !isEsp &&
          (tree?.mode === "range" || prof?.clock_tree?.mode === "range" || fam === "rp2")
      );
      const espClkInfo = isEsp ? this._getEsp32ClockInfo(prof, tree) : null;
      const fixedMhz = Math.round(((Number(tree?.sysclk) || 0) / 1e6) || Number(prof?.specs?.clock_mhz) || 16);
      const chipLower = String(prof?.chip || "").toLowerCase();
      const fwLower = String(prof?.framework || "").toLowerCase();
      const rangeResetMhz =
        Number(tree?.reset_mhz) ||
        (chipLower === "rp2350" ? 150 : fwLower === "arduino" ? 133 : 125);
      const rangeMinMhz = Math.round(((Number(tree?.min?.sysclk) || 0) / 1e6) || 12);
      const rangeMaxMhz = Math.round(
        ((Number(tree?.max?.sysclk) || 0) / 1e6) ||
          Number(prof?.specs?.clock_mhz) ||
          (chipLower === "rp2350" ? 150 : 133)
      );
      const cfg =
        pinoutClk ||
        tree?.config ||
        (isFixedClock
          ? { fixed: true, sysclk_mhz: fixedMhz }
          : isEsp
          ? { cpu_mhz: espClkInfo.defaultMhz }
          : isRangeClock
          ? { sysclk_mhz: rangeResetMhz }
          : { source: "hsi" });

      const layout = document.createElement("div");
      layout.className = "config-clock-layout";

      const formCard = document.createElement("div");
      formCard.className = "config-card";
      const fTitle = document.createElement("div");
      fTitle.className = "config-card-title";
      fTitle.textContent = isFixedClock
        ? `Xung nhịp cố định (${prof.name || prof.id})`
        : isEsp || isRangeClock
        ? `Cấu hình xung nhịp (${prof.name || prof.id})`
        : `Cấu hình Clock (${prof.name || prof.id})`;
      formCard.appendChild(fTitle);

      if (isFixedClock) {
        const fixedBox = document.createElement("div");
        fixedBox.id = "cfg-clock-fixed";
        fixedBox.className = "config-clock-fixed";
        fixedBox.dataset.fixedClockMhz = String(fixedMhz);
        const valLine = document.createElement("div");
        valLine.className = "config-clock-fixed-val";
        valLine.textContent = `${fixedMhz} MHz (cố định)`;
        const noteLine = document.createElement("div");
        noteLine.className = "config-choice-why";
        noteLine.textContent =
          tree?.note ||
          "Thạch anh ngoài cố định trên board — không đổi tần số hệ thống trong phần mềm (chỉ đọc).";
        fixedBox.append(valLine, noteLine);
        formCard.appendChild(fixedBox);
      } else if (isEsp) {
        const sel = document.createElement("select");
        sel.id = "cfg-clock-esp-mhz";
        const rawCur = Number(cfg.cpu_mhz || (tree?.sysclk ? Math.round(tree.sysclk / 1e6) : espClkInfo.defaultMhz));
        const curMhz = espClkInfo.choices.includes(rawCur) ? rawCur : espClkInfo.defaultMhz;
        for (const mhz of espClkInfo.choices) {
          const o = document.createElement("option");
          o.value = String(mhz);
          o.textContent = `${mhz} MHz`;
          if (curMhz === mhz) o.selected = true;
          sel.appendChild(o);
        }
        sel.addEventListener("change", async () => {
          const nextClk = { cpu_mhz: Number(sel.value) };
          await this.fetchClockTree(prof.id, nextClk);
          this.ensurePinoutAndMutate(nid, `Đặt CPU ${sel.value} MHz`, (pinout) => {
            pinout.clock = nextClk;
          });
        });
        const fld = document.createElement("label");
        fld.className = "config-field";
        const sp = document.createElement("span");
        sp.textContent = "Tần số CPU (MHz)";
        fld.append(sp, sel);
        formCard.appendChild(fld);
      } else if (isRangeClock) {
        // Phase M4 (§39.2 & §39.5): Range-based SYSCLK form (RP2040 / RP2350 set_sys_clock_khz)
        const quickRow = document.createElement("div");
        quickRow.className = "config-form-grid";
        const inpTarget = document.createElement("input");
        inpTarget.id = "cfg-clock-sysclk-mhz";
        inpTarget.type = "number";
        inpTarget.min = "1";
        inpTarget.max = "500";
        inpTarget.step = "1";
        const curRangeMhz = Number(
          cfg.sysclk_mhz || (tree?.sysclk ? Math.round(tree.sysclk / 1e6) : rangeResetMhz)
        );
        inpTarget.value = String(curRangeMhz);

        const targetFld = document.createElement("label");
        targetFld.className = "config-field";
        const tSp = document.createElement("span");
        tSp.textContent = "SYSCLK (MHz)";
        targetFld.append(tSp, inpTarget);

        const applyRangeMhz = async (mhzVal) => {
          const mhz = Number(mhzVal);
          if (!Number.isFinite(mhz) || mhz <= 0) return;
          const rounded = Math.round(mhz);
          const nextClk = { sysclk_mhz: rounded };
          await this.fetchClockTree(prof.id, nextClk);
          this.render();
          this.ensurePinoutAndMutate(nid, `Đặt SYSCLK ${rounded} MHz`, (pinout) => {
            pinout.clock = nextClk;
          });
        };

        const btnApplyMhz = document.createElement("button");
        btnApplyMhz.id = "btn-cfg-clock-apply-mhz";
        btnApplyMhz.type = "button";
        btnApplyMhz.className = "btn btn-xs btn-primary";
        btnApplyMhz.textContent = "Đặt SYSCLK";
        btnApplyMhz.style.alignSelf = "end";
        btnApplyMhz.addEventListener("click", () => applyRangeMhz(inpTarget.value));
        quickRow.append(targetFld, btnApplyMhz);
        formCard.appendChild(quickRow);

        // Preset buttons (48 / 125 / 133 for RP2040; 48 / 125 / 150 for RP2350)
        const presets = rangeMaxMhz >= 150 ? [48, 125, 150] : [48, 125, 133];
        const presetRow = document.createElement("div");
        presetRow.className = "config-clock-presets";
        presetRow.style.display = "flex";
        presetRow.style.flexWrap = "wrap";
        presetRow.style.gap = "6px";
        presetRow.style.marginTop = "8px";
        for (const pMhz of presets) {
          const pBtn = document.createElement("button");
          pBtn.type = "button";
          pBtn.className = `btn btn-xs${curRangeMhz === pMhz ? " btn-primary" : ""}`;
          pBtn.dataset.clockPresetMhz = String(pMhz);
          const tags = [];
          if (pMhz === rangeResetMhz) tags.push("mặc định");
          if (pMhz === rangeMaxMhz) tags.push("tối đa");
          pBtn.textContent = tags.length > 0 ? `${pMhz} MHz (${tags.join(" / ")})` : `${pMhz} MHz`;
          pBtn.addEventListener("click", () => {
            inpTarget.value = String(pMhz);
            applyRangeMhz(pMhz);
          });
          presetRow.appendChild(pBtn);
        }
        formCard.appendChild(presetRow);

        const noteLine = document.createElement("div");
        noteLine.className = "config-choice-why";
        noteLine.style.marginTop = "8px";
        noteLine.textContent = `Dải cho phép: ${rangeMinMhz}–${rangeMaxMhz} MHz (mặc định ${rangeResetMhz} MHz; đổi trong code bằng set_sys_clock_khz()).`;
        formCard.appendChild(noteLine);
      } else {
        // Target SYSCLK quick input
        const quickRow = document.createElement("div");
        quickRow.className = "config-form-grid";
        const maxSysclkMhz = Math.max(
          Math.round((Number(tree?.max?.sysclk) || 0) / 1e6),
          Number(prof?.specs?.clock_mhz) || 0
        );
        const resetFallbackMhz =
          Number(tree?.reset_mhz) ||
          Number(prof?.clock_tree?.reset_mhz) ||
          (isH7 ? 64 : isH5 ? 32 : 16);
        const inpTarget = document.createElement("input");
        inpTarget.id = "cfg-clock-sysclk-mhz";
        inpTarget.type = "number";
        inpTarget.min = "1";
        inpTarget.max = String(Math.max(300, maxSysclkMhz ? maxSysclkMhz + 120 : 600));
        inpTarget.step = "1";
        inpTarget.value = String(
          cfg.sysclk_mhz || (tree?.sysclk ? Math.round(tree.sysclk / 1e6) : resetFallbackMhz)
        );
        const targetFld = document.createElement("label");
        targetFld.className = "config-field";
        const tSp = document.createElement("span");
        tSp.textContent = "SYSCLK muốn có (MHz)";
        targetFld.append(tSp, inpTarget);

        const btnApplyMhz = document.createElement("button");
        btnApplyMhz.id = "btn-cfg-clock-apply-mhz";
        btnApplyMhz.type = "button";
        btnApplyMhz.className = "btn btn-xs btn-primary";
        btnApplyMhz.textContent = "Đặt SYSCLK";
        btnApplyMhz.style.alignSelf = "end";
        btnApplyMhz.addEventListener("click", async () => {
          const mhz = Number(inpTarget.value);
          if (!Number.isFinite(mhz) || mhz <= 0) return;
          const nextClk = { sysclk_mhz: Math.round(mhz) };
          await this.fetchClockTree(prof.id, nextClk);
          this.render();
          this.ensurePinoutAndMutate(nid, `Đặt SYSCLK ${Math.round(mhz)} MHz`, (pinout) => {
            pinout.clock = nextClk;
          });
        });
        quickRow.append(targetFld, btnApplyMhz);
        formCard.appendChild(quickRow);

        // Detailed Source + PLL + Dividers
        const detGrid = document.createElement("div");
        detGrid.className = "config-form-grid";
        const mkField = (lbl, el) => {
          const wrap = document.createElement("label");
          wrap.className = "config-field";
          const sp = document.createElement("span");
          sp.textContent = lbl;
          wrap.append(sp, el);
          return wrap;
        };

        const detCfg = tree?.config || cfg || {};
        const selSrc = document.createElement("select");
        selSrc.id = "cfg-clock-source";
        const srcOpts =
          Array.isArray(tree?.sources) && tree.sources.length > 0
            ? tree.sources.map((s) => String(s).toLowerCase())
            : isHx
            ? ["hsi", "csi", "hse", "pll"]
            : isL4
            ? ["msi", "hsi", "hse", "pll"]
            : ["hsi", "hse", "pll"];
        for (const v of srcOpts) {
          const o = document.createElement("option");
          o.value = v;
          o.textContent = v.toUpperCase();
          if ((detCfg.source || "hsi") === v) o.selected = true;
          selSrc.appendChild(o);
        }
        detGrid.appendChild(mkField("Nguồn SYSCLK", selSrc));

        const selPllSrc = document.createElement("select");
        selPllSrc.id = "cfg-clock-pll-src";
        const pllSrcOpts =
          Array.isArray(tree?.pll_sources) && tree.pll_sources.length > 0
            ? tree.pll_sources.map((s) => String(s).toLowerCase())
            : isHx
            ? ["hsi", "csi", "hse"]
            : isL4
            ? ["msi", "hsi", "hse"]
            : ["hsi", "hse"];
        for (const v of pllSrcOpts) {
          const o = document.createElement("option");
          o.value = v;
          o.textContent = v.toUpperCase();
          if ((detCfg.pll_src || "hsi") === v) o.selected = true;
          selPllSrc.appendChild(o);
        }
        detGrid.appendChild(mkField("Nguồn PLL", selPllSrc));

        const mkNum = (id, val, min, max) => {
          const inp = document.createElement("input");
          inp.id = id;
          inp.type = "number";
          inp.min = String(min);
          inp.max = String(max);
          inp.value = String(val);
          return inp;
        };

        const defM = isH7 ? 4 : isH5 ? 8 : isG0 ? 1 : isG4 ? 4 : isL4 ? 1 : 8;
        const defN = isH7 ? 60 : isH5 ? 125 : isG0 ? 8 : isG4 ? 85 : isL4 ? 10 : 180;
        const defP = 2;
        const defQ = isHx ? 2 : 7;
        const defAhb = 1;
        const defApb1 = isHx || isG0 || isG4 || isL4 ? 1 : 4;
        const defApb2 = isHx || isG0 || isG4 || isL4 ? 1 : 2;
        const treeCfg = tree?.config || {};

        let selHsidiv = null;
        const hasHsidiv =
          detCfg.hsidiv !== undefined ||
          treeCfg.hsidiv !== undefined ||
          treeChip === "h5" ||
          isH5 ||
          treeChip === "g0" ||
          isG0;
        if (hasHsidiv) {
          selHsidiv = document.createElement("select");
          selHsidiv.id = "cfg-clock-hsidiv";
          const hsiDivChoices = isG0 ? [1, 2, 4, 8, 16, 32, 64, 128] : [1, 2, 4, 8];
          const curHsiDiv = Number(detCfg.hsidiv ?? treeCfg.hsidiv ?? (isH5 ? 2 : 1));
          const hsiBaseMhz = isH5 ? 64 : 16;
          for (const d of hsiDivChoices) {
            const o = document.createElement("option");
            o.value = String(d);
            o.textContent = `/${d} (${hsiBaseMhz / d} MHz)`;
            if (curHsiDiv === d) o.selected = true;
            selHsidiv.appendChild(o);
          }
          selHsidiv.title = isH5
            ? "Bộ chia HSIDIV cho HSI 64 MHz (mặc định /2 = 32 MHz lúc reset)"
            : "Bộ chia HSIDIV cho HSI16 (HSISYS = 16 MHz / HSIDIV)";
          detGrid.appendChild(mkField("Chia HSI (HSIDIV)", selHsidiv));
        }

        const inpM = mkNum("cfg-clock-m", detCfg.m ?? treeCfg.m ?? defM, 1, 63);
        const inpN = mkNum("cfg-clock-n", detCfg.n ?? treeCfg.n ?? defN, 2, 512);
        const inpP = mkNum("cfg-clock-p", detCfg.p ?? treeCfg.p ?? defP, isHx ? 1 : 2, isHx ? 128 : 8);
        inpP.dataset.pllRole = isPllr ? "pllr" : "pllp";
        if (isPllr) {
          inpP.title = "Bộ chia PLLR (lưu qua trường p)";
        } else if (isH7) {
          inpP.title = "Bộ chia DIVP1 (1 hoặc số chẵn 2–128)";
        } else if (isH5) {
          inpP.title = "Bộ chia DIVP1 (1–128)";
        }
        const showQ = isF4 || isHx || detCfg.q !== undefined || treeCfg.q !== undefined;
        const inpQ = showQ
          ? mkNum("cfg-clock-q", detCfg.q ?? treeCfg.q ?? defQ, isHx ? 1 : 2, isHx ? 128 : 15)
          : null;
        if (inpQ) {
          inpQ.title = isHx
            ? "Bộ chia PLL1 Q (DIVQ1, 1–128) cấp clock cho FDCAN / ngoại vi"
            : "Bộ chia PLL Q cho USB OTG FS / SDIO / RNG (cần 48 MHz cho USB)";
        }
        const inpAhb = mkNum("cfg-clock-ahb", detCfg.ahb ?? treeCfg.ahb ?? defAhb, 1, 512);
        const inpApb1 = mkNum("cfg-clock-apb1", detCfg.apb1 ?? treeCfg.apb1 ?? defApb1, 1, 16);
        const inpApb2 = isSingleApb ? null : mkNum("cfg-clock-apb2", detCfg.apb2 ?? treeCfg.apb2 ?? defApb2, 1, 16);
        const inpApb3 = hasApb3 ? mkNum("cfg-clock-apb3", detCfg.apb3 ?? treeCfg.apb3 ?? 1, 1, 16) : null;
        if (inpApb3) {
          inpApb3.title = isH5
            ? "Chia APB3 (PPRE3: 1 / 2 / 4 / 8 / 16)"
            : "Chia APB3 (D1PPRE: 1 / 2 / 4 / 8 / 16)";
        }
        const inpApb4 = hasApb4 ? mkNum("cfg-clock-apb4", detCfg.apb4 ?? treeCfg.apb4 ?? 1, 1, 16) : null;
        if (inpApb4) {
          inpApb4.title = "Chia APB4 (D3PPRE: 1 / 2 / 4 / 8 / 16)";
        }

        detGrid.append(
          mkField(isHx ? "PLL1 M (DIVM1)" : "PLL M", inpM),
          mkField(isHx ? "PLL1 N (DIVN1)" : "PLL N", inpN),
          mkField(isPllr ? "PLL R (PLLR)" : isHx ? "PLL1 P (DIVP1)" : "PLL P", inpP)
        );
        if (inpQ) {
          detGrid.append(mkField(isHx ? "PLL1 Q (DIVQ1)" : "PLL Q", inpQ));
        }
        detGrid.append(
          mkField("Chia AHB", inpAhb),
          mkField(isSingleApb ? "Chia APB" : "Chia APB1", inpApb1)
        );
        if (inpApb2) {
          detGrid.append(mkField("Chia APB2", inpApb2));
        }
        if (inpApb3) {
          detGrid.append(mkField("Chia APB3", inpApb3));
        }
        if (inpApb4) {
          detGrid.append(mkField("Chia APB4", inpApb4));
        }
        formCard.appendChild(detGrid);

        let inpBoost = null;
        if (isG4) {
          inpBoost = document.createElement("input");
          inpBoost.id = "cfg-clock-boost";
          inpBoost.type = "checkbox";
          inpBoost.checked = Boolean(detCfg.boost ?? treeCfg.boost ?? false);
          inpBoost.title = "HAL_PWREx_ControlVoltageScaling(PWR_REGULATOR_VOLTAGE_SCALE1_BOOST)";
          const boostWrap = document.createElement("label");
          boostWrap.className = "config-field config-field-check";
          const boostSpan = document.createElement("span");
          boostSpan.textContent = "Boost mode (Range 1 Boost — cần khi > 150 MHz)";
          boostWrap.append(inpBoost, boostSpan);
          formCard.appendChild(boostWrap);
        }

        let selVos = null;
        const vosLimits = tree?.vos_limits && typeof tree.vos_limits === "object" ? tree.vos_limits : null;
        if (vosLimits || isHx) {
          selVos = document.createElement("select");
          selVos.id = "cfg-clock-vos";
          selVos.title = "__HAL_PWR_VOLTAGESCALING_CONFIG(PWR_REGULATOR_VOLTAGE_SCALEn)";
          const curVos = Number(detCfg.vos ?? treeCfg.vos ?? 3);
          const vosKeys = vosLimits
            ? Object.keys(vosLimits).sort((a, b) => Number(a) - Number(b))
            : ["0", "1", "2", "3"];
          for (const vk of vosKeys) {
            const o = document.createElement("option");
            o.value = String(vk);
            const lim = vosLimits?.[vk];
            const sysMhz = lim?.sysclk ? Math.round(Number(lim.sysclk) / 1e6) : null;
            const hclkMhz = lim?.hclk ? Math.round(Number(lim.hclk) / 1e6) : null;
            if (sysMhz && hclkMhz && hclkMhz !== sysMhz) {
              o.textContent = `VOS${vk} (≤ ${sysMhz} MHz · HCLK ≤ ${hclkMhz} MHz)`;
            } else if (sysMhz) {
              o.textContent = `VOS${vk} (≤ ${sysMhz} MHz)`;
            } else {
              o.textContent = `VOS${vk}`;
            }
            if (Number(vk) === curVos) o.selected = true;
            selVos.appendChild(o);
          }
          formCard.appendChild(mkField("Mức điện áp lõi (VOS)", selVos));
        }

        const applyPll = async () => {
          const nextClk = {
            source: selSrc.value,
            pll_src: selPllSrc.value,
            m: Number(inpM.value) || defM,
            n: Number(inpN.value) || defN,
            p: Number(inpP.value) || defP,
            ...(inpQ ? { q: Number(inpQ.value) || defQ } : {}),
            ...(selHsidiv ? { hsidiv: Number(selHsidiv.value) || (isH5 ? 2 : 1) } : {}),
            ahb: Number(inpAhb.value) || defAhb,
            apb1: Number(inpApb1.value) || defApb1,
            ...(inpApb2 ? { apb2: Number(inpApb2.value) || defApb2 } : { apb2: 1 }),
            ...(inpApb3 ? { apb3: Number(inpApb3.value) || 1 } : {}),
            ...(inpApb4 ? { apb4: Number(inpApb4.value) || 1 } : {}),
            ...(inpBoost ? { boost: Boolean(inpBoost.checked) } : {}),
            ...(selVos ? { vos: Number(selVos.value) } : {}),
          };
          await this.fetchClockTree(prof.id, nextClk);
          this.render();
          this.ensurePinoutAndMutate(nid, "Cập nhật PLL/Clock", (pinout) => {
            pinout.clock = nextClk;
          });
        };

        if (inpBoost) {
          inpBoost.addEventListener("change", () => {
            applyPll();
          });
        }
        if (selVos) {
          selVos.addEventListener("change", () => {
            applyPll();
          });
        }
        if (selHsidiv) {
          selHsidiv.addEventListener("change", () => {
            applyPll();
          });
        }

        const btnApplyPll = document.createElement("button");
        btnApplyPll.id = "btn-cfg-clock-apply-pll";
        btnApplyPll.type = "button";
        btnApplyPll.className = "btn btn-xs";
        btnApplyPll.textContent = "Áp dụng nguồn / PLL";
        btnApplyPll.addEventListener("click", applyPll);
        formCard.appendChild(btnApplyPll);
      }
      layout.appendChild(formCard);

      // Right card: Computed Clock Tree & Limit Checks
      const resCard = document.createElement("div");
      resCard.className = "config-card";
      const rTitle = document.createElement("div");
      rTitle.className = "config-card-title";
      rTitle.textContent = "Cây xung nhịp tính toán (clock_tree)";
      resCard.appendChild(rTitle);

      if (!tree) {
        const loading = document.createElement("div");
        loading.className = "config-choice-why";
        loading.textContent = "Đang tính cây xung nhịp…";
        resCard.appendChild(loading);
        this.fetchClockTree(prof.id, cfg).then(() => this.render());
      } else {
        const maxMap = tree.max || {};
        const metrics = document.createElement("div");
        metrics.className = "config-clock-metrics";
        const items = isFixedClock
          ? [["SYSCLK / F_CPU", tree.sysclk || fixedMhz * 1e6, maxMap.sysclk || null]]
          : isEsp
          ? [["SYSCLK", tree.sysclk, maxMap.sysclk], ["APB", tree.pclk1, maxMap.pclk1]]
          : isRangeClock
          ? [
              ["SYSCLK", tree.sysclk, maxMap.sysclk],
              ...(tree.clk_peri != null ? [["CLK_PERI", tree.clk_peri, maxMap.clk_peri || null]] : []),
              ...(tree.clk_usb != null ? [["CLK_USB", tree.clk_usb, maxMap.clk_usb || null]] : []),
            ]
          : [
              ["SYSCLK", tree.sysclk, maxMap.sysclk],
              ["HCLK", tree.hclk, maxMap.hclk],
              [isSingleApb ? "PCLK" : "PCLK1", tree.pclk1, maxMap.pclk1],
              ...(!isSingleApb ? [["PCLK2", tree.pclk2, maxMap.pclk2]] : []),
              ...(hasApb3 && tree.pclk3 != null ? [["PCLK3", tree.pclk3, maxMap.pclk3]] : []),
              ...(hasApb4 && tree.pclk4 != null ? [["PCLK4", tree.pclk4, maxMap.pclk4]] : []),
              [isSingleApb ? "TIMCLK" : "TIMCLK1", tree.timclk1, null],
              ...(!isSingleApb ? [["TIMCLK2", tree.timclk2, null]] : []),
              ...(tree.pll1q != null ? [["PLL1Q", tree.pll1q, null]] : []),
            ];
        if (isF4) {
          const pll48Hz = tree.pll48 ?? tree.pll48clk ?? tree.usbclk ?? tree.qclk ?? null;
          if (pll48Hz !== null && pll48Hz !== undefined) {
            items.push(["PLL48 (Q)", pll48Hz, maxMap.pll48 || maxMap.usbclk || 48e6]);
          } else if (tree.config?.source === "pll" && tree.config?.m && tree.config?.n && tree.config?.q) {
            const oscMhz = String(tree.config.pll_src || "hsi").toLowerCase() === "hse" ? 8 : 16;
            const calcQHz = ((oscMhz / Number(tree.config.m)) * Number(tree.config.n) / Number(tree.config.q)) * 1e6;
            if (Number.isFinite(calcQHz) && calcQHz > 0) {
              items.push(["PLL48 (Q)", calcQHz, 48e6]);
            }
          }
        }
        for (const [lbl, val, lim] of items) {
          const isOver = Boolean(lim && Number(val) > Number(lim));
          const box = document.createElement("div");
          box.className = `config-clock-box${isOver ? " is-over" : ""}`;
          box.dataset.clockMetric = lbl.toLowerCase();
          box.dataset.clockOver = String(isOver);
          const lEl = document.createElement("span");
          lEl.className = "config-clock-box-lbl";
          lEl.textContent = lbl;
          const vEl = document.createElement("span");
          vEl.className = "config-clock-box-val";
          vEl.textContent = fmtMhz(val);
          box.append(lEl, vEl);
          if (lim) {
            const mEl = document.createElement("span");
            mEl.className = "config-clock-box-max";
            mEl.textContent = `tối đa ${fmtMhz(lim)}`;
            box.appendChild(mEl);
          }
          metrics.appendChild(box);
        }
        resCard.appendChild(metrics);

        for (const err of tree.errors || []) {
          const eBox = document.createElement("div");
          const isWarn = err.level === "warning";
          eBox.className = `config-clock-err${isWarn ? " is-warn" : ""}`;
          eBox.dataset.clockError = err.code || "clock_over";
          eBox.textContent = `${isWarn ? "⚠" : "✕"} ${err.message}${err.fix ? ` — ${err.fix}` : ""}`;
          resCard.appendChild(eBox);
        }
      }

      layout.appendChild(resCard);
      this.bodyEl.appendChild(layout);
    }

    _renderPeriphView(prof, nodeRep, nid) {
      const pinout = this.getPinoutObject(nid);
      const periphMap = new Map();

      // From report
      for (const p of nodeRep?.periph || []) {
        periphMap.set(p.name, { name: p.name, kind: p.kind, cfg: p.cfg || p.code || {}, state: p.state });
      }
      // From pinout.periph
      for (const [k, v] of Object.entries(pinout?.periph || {})) {
        if (!periphMap.has(k)) {
          const inf = inferPeriphFromSignal(`${k}_X`);
          periphMap.set(k, { name: k, kind: inf?.kind || "uart", cfg: v || {}, state: "ok" });
        } else if (v && typeof v === "object") {
          periphMap.get(k).cfg = { ...periphMap.get(k).cfg, ...v };
        }
      }
      // From pins in pinout.json
      for (const pCfg of Object.values(pinout?.pins || {})) {
        const inf = inferPeriphFromSignal(pCfg?.signal);
        if (inf && !periphMap.has(inf.name)) {
          periphMap.set(inf.name, { name: inf.name, kind: inf.kind, cfg: {}, state: "ok" });
        }
      }

      // Quick helper bar to add board's default console UART (from wiring.serial / uart / uarts, §36.6) if not yet present
      const defaultUart = (() => {
        const fromWiring = String(prof.wiring?.serial || "").trim();
        if (fromWiring) return fromWiring;
        const uartDesc = String(prof.uart || "");
        const m = uartDesc.match(/\b((?:LP)?U(?:S)?ART\d+)\b/i);
        if (m) return m[1].toUpperCase();
        const uKeys = prof.uarts && typeof prof.uarts === "object" ? Object.keys(prof.uarts) : [];
        if (uKeys.length > 0) return uKeys[0];
        const famLower = String(prof.family || "").toLowerCase();
        return famLower === "esp32" || famLower === "avr" || famLower === "rp2" ? "UART0" : "USART2";
      })();
      if (!periphMap.has(defaultUart)) {
        const bar = document.createElement("div");
        bar.style.marginBottom = "8px";
        const addUartBtn = document.createElement("button");
        addUartBtn.id = "btn-cfg-add-default-uart";
        addUartBtn.type = "button";
        addUartBtn.className = "btn btn-xs";
        addUartBtn.textContent = `+ Bật ${defaultUart} (115200 baud)`;
        addUartBtn.addEventListener("click", () => {
          this.ensurePinoutAndMutate(nid, `Bật ${defaultUart}`, (po) => {
            po.periph[defaultUart] = { baud: 115200, bits: 8, parity: "none", stop: 1 };
          });
        });
        bar.appendChild(addUartBtn);
        this.bodyEl.appendChild(bar);
      }

      if (periphMap.size === 0) {
        const empty = document.createElement("div");
        empty.className = "config-empty-hint";
        empty.textContent = "Chưa có ngoại vi nào có chân sử dụng. Hãy gán chân UART / I2C / PWM / ADC trên Sơ đồ chân hoặc bật UART mặc định ở trên.";
        this.bodyEl.appendChild(empty);
        return;
      }

      const clkInfo = nodeRep?.clock?.config || nodeRep?.clock?.code || this.clockTreePreview || {};
      const grid = document.createElement("div");
      grid.className = "config-periph-grid";

      for (const item of periphMap.values()) {
        const card = document.createElement("div");
        card.className = "config-card";
        card.dataset.periphName = item.name;
        card.dataset.periphKind = item.kind;

        const title = document.createElement("div");
        title.className = "config-card-title";
        const nm = document.createElement("span");
        nm.textContent = `${item.name} (${item.kind.toUpperCase()})`;
        title.appendChild(nm);

        const form = document.createElement("div");
        form.className = "config-form-grid";
        const mkField = (lbl, el) => {
          const wrap = document.createElement("label");
          wrap.className = "config-field";
          const sp = document.createElement("span");
          sp.textContent = lbl;
          wrap.append(sp, el);
          return wrap;
        };

        const c = item.cfg || {};
        if (item.kind === "uart") {
          const selBaud = document.createElement("select");
          selBaud.dataset.periphField = "baud";
          const bauds = [9600, 19200, 38400, 57600, 115200, 230400, 460800, 921600];
          const curBaud = Number(c.baud) || 115200;
          if (!bauds.includes(curBaud)) bauds.push(curBaud);
          bauds.sort((a, b) => a - b);
          for (const b of bauds) {
            const o = document.createElement("option");
            o.value = String(b);
            o.textContent = String(b);
            if (b === curBaud) o.selected = true;
            selBaud.appendChild(o);
          }
          const selBits = document.createElement("select");
          selBits.dataset.periphField = "bits";
          for (const v of [8, 9]) {
            const o = document.createElement("option");
            o.value = String(v);
            o.textContent = `${v} bit`;
            if (Number(c.bits || 8) === v) o.selected = true;
            selBits.appendChild(o);
          }
          const selPar = document.createElement("select");
          selPar.dataset.periphField = "parity";
          for (const [v, t] of [["none", "None"], ["even", "Even"], ["odd", "Odd"]]) {
            const o = document.createElement("option");
            o.value = v;
            o.textContent = t;
            if ((c.parity || "none") === v) o.selected = true;
            selPar.appendChild(o);
          }
          const selStop = document.createElement("select");
          selStop.dataset.periphField = "stop";
          for (const v of [1, 2]) {
            const o = document.createElement("option");
            o.value = String(v);
            o.textContent = `${v} stop`;
            if (Number(c.stop || 1) === v) o.selected = true;
            selStop.appendChild(o);
          }
          const saveUart = () => {
            this.ensurePinoutAndMutate(nid, `Cập nhật ${item.name}`, (po) => {
              po.periph[item.name] = {
                baud: Number(selBaud.value) || 115200,
                bits: Number(selBits.value) || 8,
                parity: selPar.value || "none",
                stop: Number(selStop.value) || 1,
              };
            });
          };
          selBaud.addEventListener("change", saveUart);
          selBits.addEventListener("change", saveUart);
          selPar.addEventListener("change", saveUart);
          selStop.addEventListener("change", saveUart);
          form.append(
            mkField("Baud rate", selBaud),
            mkField("Độ dài khung", selBits),
            mkField("Chẵn lẻ", selPar),
            mkField("Stop bit", selStop)
          );
        } else if (item.kind === "i2c") {
          const selHz = document.createElement("select");
          selHz.dataset.periphField = "hz";
          for (const [v, t] of [[100000, "100 kHz (Standard)"], [400000, "400 kHz (Fast)"]]) {
            const o = document.createElement("option");
            o.value = String(v);
            o.textContent = t;
            if (Number(c.hz || 100000) === v) o.selected = true;
            selHz.appendChild(o);
          }
          selHz.addEventListener("change", () => {
            this.ensurePinoutAndMutate(nid, `Cập nhật ${item.name}`, (po) => {
              po.periph[item.name] = { hz: Number(selHz.value) || 100000 };
            });
          });
          form.appendChild(mkField("Tốc độ I2C", selHz));
        } else if (item.kind === "tim") {
          const inpPsc = document.createElement("input");
          inpPsc.type = "number";
          inpPsc.min = "0";
          inpPsc.max = "65535";
          inpPsc.dataset.periphField = "psc";
          inpPsc.value = String(c.psc ?? 89);

          const inpArr = document.createElement("input");
          inpArr.type = "number";
          inpArr.min = "1";
          inpArr.max = "65535";
          inpArr.dataset.periphField = "arr";
          inpArr.value = String(c.arr ?? 999);

          const famLower = String(prof?.family || "").toLowerCase();
          const isG0Tim =
            famLower === "stm32g0" ||
            String(clkInfo?.chip || "").toLowerCase() === "g0" ||
            (clkInfo && clkInfo.timclk2 === null);
          const isG4Tim =
            famLower === "stm32g4" || String(clkInfo?.chip || "").toLowerCase() === "g4";
          const isHxTim =
            famLower === "stm32h7" ||
            famLower === "stm32h5" ||
            String(clkInfo?.chip || "").toLowerCase() === "h7" ||
            String(clkInfo?.chip || "").toLowerCase() === "h5";
          const isApb2Tim = isG0Tim
            ? false
            : isG4Tim
            ? /^TIM(1|8|15|16|17|20)$/i.test(item.name)
            : isHxTim
            ? /^TIM(1|8|15|16|17)$/i.test(item.name)
            : /^TIM(1|8|9|10|11)$/i.test(item.name);
          const timClk = Number(isApb2Tim ? clkInfo.timclk2 : clkInfo.timclk1) || Number(clkInfo.sysclk) || 16000000;
          const hzBadge = document.createElement("span");
          hzBadge.className = "config-periph-hz";
          const calcHz = () => {
            const psc = Math.max(0, Number(inpPsc.value) || 0);
            const arr = Math.max(1, Number(inpArr.value) || 1);
            hzBadge.textContent = `→ ${fmtHz(timClk / ((psc + 1) * (arr + 1)))}`;
          };
          calcHz();
          title.appendChild(hzBadge);

          const saveTim = () => {
            calcHz();
            this.ensurePinoutAndMutate(nid, `Cập nhật ${item.name}`, (po) => {
              po.periph[item.name] = {
                psc: Math.max(0, Math.round(Number(inpPsc.value) || 0)),
                arr: Math.max(1, Math.round(Number(inpArr.value) || 1)),
              };
            });
          };
          inpPsc.addEventListener("change", saveTim);
          inpArr.addEventListener("change", saveTim);
          form.append(mkField("PSC (Prescaler)", inpPsc), mkField("ARR (Period)", inpArr));
        } else if (item.kind === "adc") {
          const profAdcBits = Number(prof?.specs?.adc_bits) || (String(prof?.family || "").toLowerCase() === "avr" ? 10 : 12);
          const isFixedAdc = String(prof?.family || "").toLowerCase() === "avr";
          const selBits = document.createElement("select");
          selBits.dataset.periphField = "bits";
          if (isFixedAdc) selBits.disabled = true;
          const bitChoices = isFixedAdc
            ? [profAdcBits]
            : Array.isArray(prof?.specs?.adc_resolutions) && prof.specs.adc_resolutions.length > 0
            ? prof.specs.adc_resolutions
            : profAdcBits === 16
            ? [16, 14, 12, 10, 8]
            : [12, 10, 8, 6];
          for (const v of bitChoices) {
            const o = document.createElement("option");
            o.value = String(v);
            o.textContent = `${v}-bit${isFixedAdc ? " (cố định)" : ""}`;
            if (Number(c.bits || profAdcBits) === v) o.selected = true;
            selBits.appendChild(o);
          }
          selBits.addEventListener("change", () => {
            this.ensurePinoutAndMutate(nid, `Cập nhật ${item.name}`, (po) => {
              po.periph[item.name] = { bits: Number(selBits.value) || profAdcBits };
            });
          });
          form.appendChild(mkField("Độ phân giải", selBits));
        } else if (item.kind === "can") {
          const note = document.createElement("div");
          note.className = "config-choice-why";
          note.textContent = "Bitrate và bộ lọc CAN/FDCAN được cấu hình trong code HAL và quan sát tại tab Bus.";
          form.appendChild(note);
        } else if (item.kind === "spi") {
          const note = document.createElement("div");
          note.className = "config-choice-why";
          note.textContent = "Mode SPI (CPOL/CPHA), thứ tự bit và tần số SCK được cấu hình trong firmware và quan sát tại tab Bus (spi-*).";
          form.appendChild(note);
        }

        card.append(title, form);
        grid.appendChild(card);
      }

      this.bodyEl.appendChild(grid);
    }

    _renderCompareView(prof, nodeRep, nid) {
      if (!nodeRep) {
        const empty = document.createElement("div");
        empty.className = "config-empty-hint";
        empty.textContent = "Chưa có báo cáo cấu hình cho board hiện tại.";
        this.bodyEl.appendChild(empty);
        return;
      }
      const isEmu = Boolean(this.deps.isEmulatorEngine?.());
      const fwRunning = this.deps.getFwState?.(nid) === "running";
      const hasAnyMeasured = Boolean(
        nodeRep.clock?.measured ||
        (nodeRep.periph || []).some((p) => p.measured) ||
        (nodeRep.pins || []).some((p) => p.measured)
      );

      if (hasAnyMeasured && !fwRunning && !isEmu) {
        const note = document.createElement("div");
        note.className = "config-choice-why";
        note.style.marginBottom = "6px";
        note.textContent = "Cột \"Đo khi chạy\" đang hiển thị dữ liệu đo ở lần chạy trước.";
        this.bodyEl.appendChild(note);
      }

      const wrap = document.createElement("div");
      wrap.className = "config-compare-wrap";
      const table = document.createElement("table");
      table.className = "config-compare-table";
      table.id = "config-compare-table";

      const thead = document.createElement("thead");
      const hRow = document.createElement("tr");
      for (const txt of ["Mục", "Cấu hình", "Code", "Đo khi chạy"]) {
        const th = document.createElement("th");
        th.textContent = txt;
        hRow.appendChild(th);
      }
      thead.appendChild(hRow);
      table.appendChild(thead);

      const tbody = document.createElement("tbody");
      const addSection = (title) => {
        const tr = document.createElement("tr");
        tr.className = "is-section-row";
        const td = document.createElement("td");
        td.colSpan = 4;
        td.textContent = title;
        tr.appendChild(td);
        tbody.appendChild(tr);
      };

      const makeFileJumpBtn = (file, line) => {
        if (!file || !line) return null;
        const b = document.createElement("button");
        b.type = "button";
        b.className = "config-file-link";
        b.textContent = `${file}:${line}`;
        b.addEventListener("click", () => this.deps.openFileAtLine?.(file, line, nid));
        return b;
      };

      // 1. Clock rows
      addSection("Clock");
      const clkCfg = nodeRep.clock?.config || null;
      const clkCode = nodeRep.clock?.code || null;
      const clkMeas = nodeRep.clock?.measured || null;
      const isSingleClock = Boolean(
        String(prof.family || "").toLowerCase() === "esp32" ||
          String(prof.family || "").toLowerCase() === "avr" ||
          String(prof.family || "").toLowerCase() === "rp2" ||
          clkCfg?.fixed === true ||
          clkCode?.fixed === true ||
          clkCfg?.mode === "range" ||
          clkCode?.mode === "range" ||
          (clkCfg && clkCfg.hclk == null && clkCfg.pclk1 == null)
      );
      const isSingleApbCompare = Boolean(
        String(prof.family || "").toLowerCase() === "stm32g0" ||
          String(clkCfg?.chip || clkCode?.chip || "").toLowerCase() === "g0" ||
          (clkCfg && clkCfg.sysclk != null && clkCfg.pclk2 === null) ||
          (clkCode && clkCode.sysclk != null && clkCode.pclk2 === null)
      );
      const hasPclk3Compare = Boolean(
        clkCfg?.pclk3 != null ||
          clkCode?.pclk3 != null ||
          (Array.isArray(clkCfg?.buses) && clkCfg.buses.includes("apb3")) ||
          (Array.isArray(clkCode?.buses) && clkCode.buses.includes("apb3"))
      );
      const hasPclk4Compare = Boolean(
        clkCfg?.pclk4 != null ||
          clkCode?.pclk4 != null ||
          (Array.isArray(clkCfg?.buses) && clkCfg.buses.includes("apb4")) ||
          (Array.isArray(clkCode?.buses) && clkCode.buses.includes("apb4"))
      );
      const clkRows = isSingleClock
        ? [["SYSCLK / CPU", "sysclk"]]
        : isSingleApbCompare
        ? [["SYSCLK", "sysclk"], ["HCLK", "hclk"], ["PCLK", "pclk1"]]
        : [
            ["SYSCLK", "sysclk"],
            ["HCLK", "hclk"],
            ["PCLK1", "pclk1"],
            ["PCLK2", "pclk2"],
            ...(hasPclk3Compare ? [["PCLK3", "pclk3"]] : []),
            ...(hasPclk4Compare ? [["PCLK4", "pclk4"]] : []),
          ];
      for (const [lbl, k] of clkRows) {
        const tr = document.createElement("tr");
        tr.dataset.compareRow = `clock:${k}`;
        const vCfg = clkCfg?.[k];
        const vCode = clkCode?.[k];
        const vMeas = clkMeas?.[k];
        const mismatchCode = Boolean(vCfg && vCode && Math.abs(vCfg - vCode) > 1000);
        const mismatchMeas = Boolean(vCfg && vMeas && Math.abs(vCfg - vMeas) > 1000);
        const overCfg = Boolean(clkCfg?.max?.[k] && vCfg > clkCfg.max[k]);

        const td0 = document.createElement("td");
        td0.textContent = lbl;
        const td1 = document.createElement("td");
        td1.textContent = fmtMhz(vCfg);
        if (overCfg) td1.className = "is-conflict";
        const td2 = document.createElement("td");
        td2.textContent = fmtMhz(vCode);
        if (mismatchCode) td2.className = "is-mismatch";
        if (k === "sysclk" && clkCode?.file && clkCode?.line) {
          td2.appendChild(document.createTextNode(" "));
          td2.appendChild(makeFileJumpBtn(clkCode.file, clkCode.line));
        }
        const td3 = document.createElement("td");
        if (isEmu) {
          td3.textContent = "chỉ có ở Mô phỏng nhanh";
          td3.className = "is-runtime-note";
        } else {
          td3.textContent = fmtMhz(vMeas);
          if (mismatchMeas) td3.className = "is-mismatch";
        }
        tr.append(td0, td1, td2, td3);
        tbody.appendChild(tr);
      }

      // 2. Peripherals rows
      const periphs = Array.isArray(nodeRep.periph) ? nodeRep.periph : [];
      if (periphs.length > 0) {
        addSection("Ngoại vi");
        for (const per of periphs) {
          const tr = document.createElement("tr");
          tr.dataset.compareRow = `periph:${per.name}`;
          const td0 = document.createElement("td");
          td0.textContent = per.name;
          const fCfg = formatPeriphSide(per.kind, per.cfg);
          const fCode = formatPeriphSide(per.kind, per.code);
          const fMeas = formatPeriphSide(per.kind, per.measured, { isMeasured: true, isEmulator: isEmu });

          const td1 = document.createElement("td");
          td1.textContent = fCfg.text;
          const td2 = document.createElement("td");
          td2.textContent = fCode.text;
          if (fCode.note) td2.classList.add("is-runtime-note");
          if (per.state === "mismatch") td2.classList.add("is-mismatch");
          if (per.code?.file && per.code?.line) {
            td2.appendChild(document.createTextNode(" "));
            td2.appendChild(makeFileJumpBtn(per.code.file, per.code.line));
          }
          const td3 = document.createElement("td");
          td3.textContent = fMeas.text;
          if (fMeas.note) td3.classList.add("is-runtime-note");
          if (per.state === "mismatch" && per.measured) td3.classList.add("is-mismatch");

          tr.append(td0, td1, td2, td3);
          tbody.appendChild(tr);
        }
      }

      // 3. Pins rows (active/used pins; Phase P2c §34.7: ignore expander endpoints MCP0:*/PCA0:*)
      const activePins = (nodeRep.pins || []).filter(
        (p) =>
          p?.pin &&
          !String(p.pin).includes(":") &&
          (p.cfg || p.code || p.measured || (Array.isArray(p.wired) && p.wired.length > 0) || p.state !== "unused")
      );
      addSection(`Chân (${activePins.length})`);
      if (activePins.length === 0) {
        const tr = document.createElement("tr");
        const td = document.createElement("td");
        td.colSpan = 4;
        td.className = "is-runtime-note";
        td.textContent = "Chưa có chân nào được cấu hình hoặc khởi tạo.";
        tr.appendChild(td);
        tbody.appendChild(tr);
      } else {
        for (const p of activePins) {
          const tr = document.createElement("tr");
          tr.dataset.compareRow = `pin:${p.pin}`;
          const td0 = document.createElement("td");
          const pinBtn = document.createElement("button");
          pinBtn.type = "button";
          pinBtn.className = "config-file-link";
          pinBtn.textContent = p.label ? `${p.pin} (${p.label})` : p.pin;
          pinBtn.addEventListener("click", () => this.selectPin(p.pin, nid));
          td0.appendChild(pinBtn);

          const fCfg = formatPinSide(p.cfg);
          const fCode = formatPinSide(p.code);
          const fMeas = formatPinSide(p.measured, { isMeasured: true, isEmulator: isEmu });

          const stateCellCls = p.state === "conflict" ? "is-conflict" : p.state === "mismatch" ? "is-mismatch" : "";
          const td1 = document.createElement("td");
          td1.textContent = fCfg.text;
          if (p.state === "conflict") td1.className = "is-conflict";

          const td2 = document.createElement("td");
          td2.textContent = fCode.text;
          if (fCode.note) td2.classList.add("is-runtime-note");
          if (stateCellCls) td2.classList.add(stateCellCls);
          if (p.code?.file && p.code?.line) {
            td2.appendChild(document.createTextNode(" "));
            td2.appendChild(makeFileJumpBtn(p.code.file, p.code.line));
          }

          const td3 = document.createElement("td");
          td3.textContent = fMeas.text;
          if (fMeas.note) td3.classList.add("is-runtime-note");
          if (stateCellCls && p.measured) td3.classList.add(stateCellCls);

          tr.append(td0, td1, td2, td3);
          tbody.appendChild(tr);
        }
      }

      table.appendChild(tbody);
      wrap.appendChild(table);
      this.bodyEl.appendChild(wrap);
    }

    _renderIssuesView(prof, nodeRep, nid) {
      const issues = Array.isArray(nodeRep?.issues) ? nodeRep.issues : [];
      if (issues.length === 0) {
        const ok = document.createElement("div");
        ok.className = "config-empty-hint";
        ok.id = "config-issues-empty";
        ok.textContent = "✓ Không có lệch cấu hình chân, ngoại vi hay clock.";
        this.bodyEl.appendChild(ok);
        return;
      }

      const list = document.createElement("div");
      list.className = "config-issues-list";
      list.id = "config-issues-list";

      issues.forEach((iss, idx) => {
        const key = `${iss.code || "iss"}:${iss.pin || ""}:${iss.file || ""}:${iss.line || idx}`;
        const card = document.createElement("div");
        card.className = `config-issue-card is-${iss.level || "info"}`;
        card.dataset.issueCode = iss.code || "";
        card.dataset.issueLevel = iss.level || "info";
        if (iss.pin) card.dataset.issuePin = iss.pin;

        const head = document.createElement("div");
        head.className = "config-issue-head";

        const main = document.createElement("div");
        main.className = "config-issue-main";
        const tag = document.createElement("span");
        tag.className = `elec-level-tag is-${iss.level || "info"}`;
        tag.textContent = LEVEL_VI[iss.level] || iss.level || "Thông tin";
        const msg = document.createElement("span");
        msg.className = "config-issue-msg";
        msg.textContent = iss.message || "";
        main.append(tag, msg);

        const acts = document.createElement("div");
        acts.className = "config-issue-acts";

        if (iss.file && iss.line) {
          const fl = document.createElement("button");
          fl.type = "button";
          fl.className = "config-file-link";
          fl.dataset.issueJump = `${iss.file}:${iss.line}`;
          fl.textContent = `${iss.file}:${iss.line}`;
          fl.addEventListener("click", (e) => {
            e.stopPropagation();
            if (iss.pin) this.selectedPin = iss.pin;
            this.deps.openFileAtLine?.(iss.file, iss.line, iss.node || nid);
          });
          acts.appendChild(fl);
        }

        if (Array.isArray(iss.alt) && iss.alt.length > 0) {
          for (const a of iss.alt.slice(0, 3)) {
            if (!a?.pin) continue;
            const altBtn = document.createElement("button");
            altBtn.type = "button";
            altBtn.className = "btn btn-xs btn-primary";
            altBtn.dataset.configAltPin = a.pin;
            altBtn.dataset.configAltSignal = a.signal || "";
            altBtn.textContent = `Dùng ${a.pin}`;
            altBtn.title = a.signal ? `Đổi sang ${a.pin} (${a.signal}) trong pinout.json` : `Đổi sang ${a.pin} trong pinout.json`;
            altBtn.addEventListener("click", (e) => {
              e.stopPropagation();
              this.applyAltPinFix(iss, a);
            });
            acts.appendChild(altBtn);
          }
        }

        const det = document.createElement("div");
        det.className = "config-issue-details";
        det.hidden = !this.expandedIssues.has(key);
        if (iss.why) {
          const w = document.createElement("div");
          w.textContent = `Vì sao: ${iss.why}`;
          det.appendChild(w);
        }
        if (iss.fix) {
          const fx = document.createElement("div");
          fx.textContent = `Cách sửa: ${iss.fix}`;
          det.appendChild(fx);
        }
        if (iss.from) {
          const fr = document.createElement("div");
          fr.textContent = `Nguồn: ${iss.from === "measured" ? "Đo khi chạy" : iss.from === "code" ? "Code" : "Cấu hình"}`;
          det.appendChild(fr);
        }

        main.addEventListener("click", () => {
          if (this.expandedIssues.has(key)) this.expandedIssues.delete(key);
          else this.expandedIssues.add(key);
          det.hidden = !this.expandedIssues.has(key);
          if (iss.pin) this.selectedPin = iss.pin;
          if (iss.file && iss.line) {
            this.deps.openFileAtLine?.(iss.file, iss.line, iss.node || nid);
          }
        });

        head.append(main, acts);
        card.append(head, det);
        list.appendChild(card);
      });

      this.bodyEl.appendChild(list);
    }

    getHookApi() {
      const self = this;
      return {
        report(node = null) {
          if (node) return self.getNodeReport(node);
          return self.getFullReport();
        },
        choices(pin, board = null) {
          const bId = board || self.getBoardProfileForNode()?.id;
          if (!bId) return null;
          const cached = self.pinChoicesCache.get(bId);
          if (!cached?.pins) return null;
          return pin ? cached.pins[pin] || null : cached.pins;
        },
        select(pin, node = null) {
          return self.selectPin(pin, node);
        },
        pinout(node = null) {
          return self.getPinoutObject(node);
        },
        refresh() {
          self.scheduleCheck({ immediate: true });
        },
      };
    }
  }

  window.VhalConfigController = VhalConfigController;
})();
