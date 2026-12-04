(() => {
  "use strict";

  function normPin(val) {
    if (val === null || val === undefined) return "";
    return String(val).trim();
  }

  function normalizeViSearch(val) {
    return String(val || "")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .replace(/[đĐ]/g, "d")
      .toLowerCase();
  }
  window.VhalNormalizeSearch = normalizeViSearch;

  const FALLBACK_POPULAR_PARTS = new Set([
    "led",
    "button",
    "pot",
    "servo",
    "dht",
    "oled",
    "lcd1602",
    "pir",
    "relay",
  ]);

  function boardShortDescVi(board) {
    const fam = String(board?.family || "").toLowerCase();
    const chip = String(board?.chip || "").toLowerCase();
    const model = String(board?.layout?.model || "").toLowerCase();
    const fw = String(board?.framework || "").toLowerCase();
    const lang = String(board?.lang || "").toLowerCase();
    if (chip === "esp32s3" || model === "esp32s3_devkitc") {
      return "ESP32-S3 · Wi-Fi, RGB WS2812 · Arduino / IDF";
    }
    if (chip === "esp32c3" || model === "esp32c3_devkitm") {
      return "ESP32-C3 RISC-V · Wi-Fi, RGB WS2812";
    }
    if (model === "esp32_devkit" || fam === "esp32") {
      return fw === "arduino" || lang === "cpp"
        ? "Có Wi-Fi · viết kiểu Arduino"
        : "Có Wi-Fi · viết kiểu ESP-IDF (C)";
    }
    if (model === "stm32f4_discovery") {
      return "STM32F4 Discovery · 4 LED màu, C/HAL";
    }
    if (model === "bluepill" || fam === "stm32f1") {
      return "STM32F1 C/HAL · Blue Pill nhỏ gọn";
    }
    if (model === "nucleo64") {
      if (fam === "stm32l4") return "STM32L4 C/HAL · NUCLEO-64 tiết kiệm pin";
      if (fam === "stm32f4") return "STM32F4 C/HAL · NUCLEO-64";
      if (fam === "stm32g0") return "STM32G0 C/HAL · NUCLEO-64 (Cortex-M0+, 64 MHz)";
      if (fam === "stm32g4") return "STM32G4 C/HAL · NUCLEO-64 (170 MHz, FDCAN)";
      return "STM32 C/HAL · NUCLEO-64";
    }
    if (model === "nucleo144") {
      if (fam === "stm32h7") return "STM32H7 C/HAL · NUCLEO-144 (480 MHz, ADC 16-bit, FDCAN)";
      if (fam === "stm32h5") return "STM32H5 C/HAL · NUCLEO-144 (Cortex-M33, 250 MHz, FDCAN)";
      return "STM32 C/HAL · NUCLEO-144";
    }
    if (model === "arduino_uno") {
      return "Arduino Uno R3 · ATmega328P, 5V, 16 MHz";
    }
    if (model === "arduino_nano") {
      return "Arduino Nano · ATmega328P, 5V, A6/A7 chỉ ADC";
    }
    if (model === "arduino_mega") {
      return "Arduino Mega 2560 · ATmega2560, 5V, 4 UART";
    }
    if (chip === "rp2350" || model === "pico2") {
      return "RP2350 Cortex-M33 · 150 MHz, 3.3V · Pico SDK / Arduino";
    }
    if (chip === "rp2040" || model === "pico" || fam === "rp2") {
      return "RP2040 Cortex-M0+ · 133 MHz, 3.3V · Pico SDK / Arduino";
    }
    if (fam === "avr") {
      return "Arduino AVR · 5V, 16 MHz, C++ (Arduino)";
    }
    if (fam.startsWith("stm32")) return `${fam.toUpperCase()} · C / HAL`;
    return lang === "cpp" ? "C++ (Arduino)" : "C / HAL";
  }

  function boardFamilySubLabel(board) {
    const fam = String(board?.family || "").toLowerCase();
    if (fam === "avr") return "Arduino AVR";
    if (fam === "stm32f4") return "STM32F4";
    if (fam === "stm32l4") return "STM32L4";
    if (fam === "stm32f1") return "STM32F1";
    if (fam === "stm32g0") return "STM32G0";
    if (fam === "stm32g4") return "STM32G4";
    if (fam === "stm32h7") return "STM32H7";
    if (fam === "stm32h5") return "STM32H5";
    if (fam === "esp32") return "ESP32";
    if (fam === "rp2") return "Raspberry Pi Pico";
    if (fam.startsWith("stm32")) return fam.toUpperCase();
    return "Khác";
  }

  function parseI2cAddr(raw, fallback) {
    if (raw === false || raw === null || raw === undefined || raw === "") return fallback;
    if (typeof raw === "number" && Number.isFinite(raw)) return Math.round(raw);
    const s = String(raw).trim();
    const num = /^0x/i.test(s) ? parseInt(s, 16) : parseInt(s, 10);
    return Number.isFinite(num) ? num : fallback;
  }

  function fmtHexAddr(val) {
    if (typeof val !== "number" || !Number.isFinite(val)) return "";
    return `0x${val.toString(16).toUpperCase().padStart(2, "0")}`;
  }

  class WiringEditor {
    /**
     * Catalog-driven Part Library + Instance Wiring Table (§16.2 & §16.3).
     * Zero hard-coded part lists or max limits — everything is rendered from store.getParts().
     */
    constructor({
      store,
      libraryEl,
      container,
      errorsEl,
      getEngine = () => "native",
      getBoards = () => [],
      getActiveBoardId = () => "",
      hasActiveBoard = () => false,
      onPaletteDragStart = null,
      onBoardPick = null,
      onBoardInfo = null,
    }) {
      this.store = store;
      this.libraryEl = libraryEl;
      this.container = container;
      this.errorsEl = errorsEl;
      this.getEngine = getEngine;
      this.getBoards = getBoards;
      this.getActiveBoardId = getActiveBoardId;
      this.hasActiveBoard = hasActiveBoard;
      this.onPaletteDragStart = typeof onPaletteDragStart === "function" ? onPaletteDragStart : null;
      this.onBoardPick = typeof onBoardPick === "function" ? onBoardPick : null;
      this.onBoardInfo = typeof onBoardInfo === "function" ? onBoardInfo : null;
      this._searchQuery = "";
      this._activeTab = "all"; // popular | all | material (default "all" keeps all items reachable on load)
      this._collapsedGroups = new Set(["visual"]); // keep "Chỉ hình" collapsed by default for clean palette
    }

    setSearchQuery(q) {
      this._searchQuery = String(q || "");
      this._renderPartLibrary();
    }

    setActiveTab(tab) {
      const next = ["popular", "all", "material"].includes(tab) ? tab : "all";
      this._activeTab = next;
      this._renderPartLibrary();
    }

    getActiveTab() {
      return this._activeTab;
    }

    _pinsForNeed(need) {
      const pins = Array.isArray(this.store.profile?.pins) ? this.store.profile.pins : [];
      const isDigitalOut = (p) => {
        const caps = Array.isArray(p?.caps) ? p.caps : [];
        if (caps.length === 0) return true;
        return caps.includes("gpio") && !caps.includes("input_only");
      };
      const isDigitalIn = (p) => {
        const caps = Array.isArray(p?.caps) ? p.caps : [];
        if (caps.length === 0) return true;
        return caps.includes("gpio") || caps.includes("input_only");
      };
      if (need === "adc") {
        return pins.filter((p) => Array.isArray(p.caps) && p.caps.includes("adc"));
      }
      if (need === "pwm") {
        const pwmPins = pins.filter((p) => Array.isArray(p.caps) && p.caps.includes("pwm"));
        if (pwmPins.length > 0) return pwmPins;
        return pins.filter(isDigitalOut);
      }
      if (need === "out") {
        return pins.filter(isDigitalOut);
      }
      if (need === "in") {
        return pins.filter(isDigitalIn);
      }
      // unspecified -> digital-capable pins (exclude ADC-only pins like Nano A6/A7)
      return pins.filter(isDigitalIn);
    }

    _firstFreePinForNeed(need, extraUsed = new Set()) {
      const candidates = this._pinsForNeed(need);
      const used = new Set(extraUsed);
      for (const c of this.store.connections || []) {
        if (c?.pin) used.add(normPin(c.pin));
      }
      for (const inst of this.store.scene.instances || []) {
        if (inst.slot === null && inst.draft) {
          for (const p of Object.values(inst.draft)) {
            if (p) used.add(normPin(p));
          }
        }
      }
      const free = candidates
        .map((p, i) => ({ p, i, risk: this._pinRisk(p) }))
        .sort((a, b) => a.risk - b.risk || a.i - b.i)
        .find(({ p }) => !used.has(p.name));
      return free ? free.p.name : candidates[0]?.name || "";
    }

    // U0 & M1 (§36.6): tự nối tránh chân "nguy hiểm" khi còn chân khác (0 = an toàn).
    // 3: chân strapping (ESP32 GPIO0/2/12/15, F407 PB2 BOOT1 — sai mức lúc cấp nguồn ảnh hưởng boot)
    // 2: chân có phần cứng trên board (p.onboard: LIS3DSH, CS43L22, USB OTG, LED/nút) hoặc SDA/SCL mặc định
    _pinRisk(p) {
      if (!p) return 0;
      const strap = this.store.profile?.power?.strap || {};
      if (Object.prototype.hasOwnProperty.call(strap, p.name)) return 3;
      const label = String(p.label || "");
      if (/BOOT|strapping/i.test(label)) return 3;
      if (p.onboard && String(p.onboard).trim()) return 2;
      if (/\b(LD\d|LED|LED_BUILTIN|USER|SDA|SCL)\b/i.test(label)) return 2;
      return 0;
    }

    _autoWireDraft(inst, part) {
      const liveInst = (inst && this.store.getInstance?.(inst.id)) || inst;
      if (!liveInst || !part) return;
      const nid = this.store.isMultiMode?.() ? liveInst.node || this.store.getActiveNodeId?.() : null;
      const profile = (nid && this.store.getNodeState?.(nid)?.profile) || this.store.profile;
      if (!profile) return;
      if (part.shape === "i2c") {
        const buses = profile.i2c_buses;
        if (buses && typeof buses === "object" && Object.keys(buses).length > 0) {
          const w = (nid && this.store.getNodeState?.(nid)?.vhal?.wiring) || this.store.vhal?.wiring;
          const curBus = w?.i2c?.bus || profile.wiring?.i2c?.bus || Object.keys(buses)[0];
          this.store.setI2cBus(curBus, liveInst.id, nid);
          return;
        }
        const curPins = this.store.getI2cPinsFromWiring();
        const sda = curPins.sda || normPin(profile.wiring?.i2c?.sda) || this._firstFreePinForNeed("out");
        const scl = curPins.scl || normPin(profile.wiring?.i2c?.scl) || this._firstFreePinForNeed("out", new Set([sda]));
        this.store.setInstancePinsBatch(liveInst.id, { sda, scl }, nid);
        return;
      }

      if (part.shape === "spi") {
        const w = (nid && this.store.getNodeState?.(nid)?.vhal?.wiring) || this.store.vhal?.wiring || {};
        const curSpi = this.store.getSpiPinsFromWiring(w, profile);
        const spis = profile.spis && typeof profile.spis === "object" ? profile.spis : {};
        const firstBusName = Object.keys(spis).find((b) => Array.isArray(spis[b]?.sck) && spis[b].sck.length > 0) || Object.keys(spis)[0];
        const firstCfg = firstBusName ? spis[firstBusName] : null;
        const sck = curSpi.sck || normPin(firstCfg?.sck?.[0]) || this._firstFreePinForNeed("out");
        const taken = new Set([sck].filter(Boolean));
        const mosi = curSpi.mosi || normPin(firstCfg?.mosi?.[0]) || this._firstFreePinForNeed("out", taken);
        if (mosi) taken.add(mosi);
        const miso =
          part.type === "mcp3008"
            ? curSpi.miso || normPin(firstCfg?.miso?.[0]) || this._firstFreePinForNeed("in", taken)
            : "";
        if (miso) taken.add(miso);
        if (w.spi?.max7219?.cs) taken.add(normPin(w.spi.max7219.cs));
        if (w.spi?.mcp3008?.cs) taken.add(normPin(w.spi.mcp3008.cs));
        const curCs = this.store.getInstancePinValue(liveInst, "cs");
        const cs = curCs || this._firstFreePinForNeed("out", taken);
        const picked = {};
        if (sck) picked.clk = sck;
        if (mosi) picked.din = mosi;
        if (part.type === "mcp3008" && miso) picked.dout = miso;
        if (cs) picked.cs = cs;
        this.store.setInstancePinsBatch(liveInst.id, picked, nid);
        return;
      }

      if (part.type === "can_xcvr" || part.key === "can") {
        const cans = profile.cans && typeof profile.cans === "object" ? profile.cans : {};
        if (Object.keys(cans).length > 0 && typeof this.store.pickCanPinPair === "function") {
          const chosen = this.store.pickCanPinPair(liveInst, nid);
          if (chosen && chosen.txd && chosen.rxd) {
            this.store.setInstancePinsBatch(liveInst.id, { txd: chosen.txd, rxd: chosen.rxd }, nid);
            return;
          }
        }
      }

      const sigPins = (part.pins || []).filter(
        (p) => !p.power && !p.probe && !p.ext_pin && !p.visual_only && !p.optional && !p.link && !this.store.isExternalBusPin?.(p)
      );
      const picked = {};
      const taken = new Set();
      for (const sp of sigPins) {
        const cur = this.store.getInstancePinValue(liveInst, sp.role);
        if (cur) {
          picked[sp.role] = cur;
          taken.add(cur);
        } else {
          const p = this._firstFreePinForNeed(sp.need, taken);
          if (p) {
            picked[sp.role] = p;
            taken.add(p);
          }
        }
      }
      this.store.setInstancePinsBatch(liveInst.id, picked, nid);
    }

    _renderGlobalErrors(extraErrors = []) {
      if (!this.errorsEl) return;
      const lines = [];
      for (const iss of this.store.issues || []) {
        if (iss && (iss.slot === null || iss.slot === undefined) && iss.message) {
          const prefix = iss.level === "warning" ? "[Cảnh báo] " : "[Lỗi] ";
          lines.push(prefix + iss.message);
        }
      }
      for (const e of extraErrors) {
        if (e && !lines.includes(e)) lines.push(e);
      }
      if (lines.length === 0) {
        this.errorsEl.hidden = true;
        this.errorsEl.textContent = "";
      } else {
        this.errorsEl.hidden = false;
        this.errorsEl.textContent = lines.join("\n");
      }
    }

    _thumbMetaForItem(kind, id) {
      const PART_THUMBS = {
        led: { bg: "#15803d", txt: "LED" },
        relay: { bg: "#1d6fd8", txt: "RLY" },
        rgb: { bg: "#9333ea", txt: "RGB" },
        buzzer: { bg: "#334155", txt: "BUZ" },
        servo: { bg: "#0284c7", txt: "SRV" },
        motor: { bg: "#b91c1c", txt: "DC" },
        stepper: { bg: "#1d4ed8", txt: "STP" },
        sr595: { bg: "#065f46", txt: "595" },
        button: { bg: "#2563eb", txt: "BTN" },
        pot: { bg: "#0369a1", txt: "POT" },
        encoder: { bg: "#1e293b", txt: "ENC" },
        keypad: { bg: "#1e3a8a", txt: "4×4" },
        pir: { bg: "#15803d", txt: "PIR" },
        line: { bg: "#1d4ed8", txt: "IR" },
        obstacle: { bg: "#0f766e", txt: "OBS" },
        reed: { bg: "#334155", txt: "MAG" },
        dht: { bg: "#0284c7", txt: "DHT" },
        hcsr04: { bg: "#0369a1", txt: "SR4" },
        ldr: { bg: "#b45309", txt: "LDR" },
        soil: { bg: "#991b1b", txt: "ĐẤT" },
        mq2: { bg: "#1d4ed8", txt: "GAS" },
        rain: { bg: "#0f172a", txt: "MƯA" },
        lm75: { bg: "#b91c1c", txt: "°C" },
        hx711: { bg: "#166534", txt: "CÂN" },
        oled: { bg: "#0f172a", txt: "OLD" },
        lcd1602: { bg: "#166534", txt: "16×2" },
        lcd2004: { bg: "#14532d", txt: "20×4" },
        seg7: { bg: "#7f1d1d", txt: "8888" },
        ds3231: { bg: "#1e40af", txt: "RTC" },
        ds1307: { bg: "#1d4ed8", txt: "RTC" },
        limit_switch: { bg: "#334155", txt: "LIM" },
        joystick: { bg: "#0f172a", txt: "JOY" },
        hall_a3144: { bg: "#0e7490", txt: "HAL" },
        vibration_sw420: { bg: "#1d4ed8", txt: "VIB" },
        tilt: { bg: "#a16207", txt: "TLT" },
        bme280: { bg: "#6d28d9", txt: "BME" },
        bh1750: { bg: "#0369a1", txt: "LUX" },
        ads1115: { bg: "#0284c7", txt: "ADS" },
        ina219: { bg: "#7c3aed", txt: "INA" },
        mcp23017: { bg: "#1e3a8a", txt: "MCP" },
        pca9685: { bg: "#0f766e", txt: "PCA" },
        ds18b20: { bg: "#0f766e", txt: "1W°C" },
        ws2812: { bg: "#9333ea", txt: "RGB" },
        max7219: { bg: "#15803d", txt: "8×8" },
        mcp3008: { bg: "#1d4ed8", txt: "ADC" },
      };
      if (kind === "board") {
        const b =
          (typeof id === "object" && id !== null ? id : null) ||
          (this.getBoards ? this.getBoards().find((x) => x.id === id) : null);
        const fam = String(b?.family || "").toLowerCase();
        const chip = String(b?.chip || "").toLowerCase();
        const model = String(b?.layout?.model || "").toLowerCase();
        const pcbColor = typeof b?.layout?.color === "string" && b.layout.color.startsWith("#") ? b.layout.color : "";
        if (chip === "esp32s3" || model === "esp32s3_devkitc") return { bg: "#0f172a", txt: "S3" };
        if (chip === "esp32c3" || model === "esp32c3_devkitm") return { bg: "#1e293b", txt: "C3" };
        if (model === "esp32_devkit" || fam === "esp32") return { bg: "#0f172a", txt: "ESP" };
        if (model === "stm32f4_discovery") return { bg: pcbColor || "#0e5a3a", txt: "DISC" };
        if (model === "bluepill" || fam === "stm32f1") return { bg: "#1d4ed8", txt: "F1" };
        if (model === "nucleo64") {
          if (fam === "stm32l4") return { bg: "#0f766e", txt: "L4" };
          if (fam === "stm32f4") return { bg: "#0d9488", txt: "F4" };
          if (fam === "stm32g0") return { bg: "#0284c7", txt: "G0" };
          if (fam === "stm32g4") return { bg: "#0369a1", txt: "G4" };
          return { bg: "#0d9488", txt: "STM" };
        }
        if (model === "nucleo144") {
          if (fam === "stm32h7") return { bg: "#4f46e5", txt: "H7" };
          if (fam === "stm32h5") return { bg: "#7c3aed", txt: "H5" };
          return { bg: "#4338ca", txt: "N144" };
        }
        if (model === "arduino_uno") return { bg: pcbColor || "#006699", txt: "UNO" };
        if (model === "arduino_nano") return { bg: pcbColor || "#006699", txt: "NANO" };
        if (model === "arduino_mega") return { bg: pcbColor || "#006699", txt: "MEGA" };
        if (fam === "avr") return { bg: pcbColor || "#006699", txt: "AVR" };
        if (chip === "rp2350" || model === "pico2") return { bg: pcbColor || "#0f6b3a", txt: "PICO2" };
        if (chip === "rp2040" || model === "pico" || fam === "rp2") return { bg: pcbColor || "#0f6b3a", txt: "PICO" };
        if (fam.startsWith("stm32")) return { bg: "#0d9488", txt: "STM" };
        return { bg: "#475569", txt: "MCU" };
      }
      if (kind === "part") {
        return PART_THUMBS[id] || { bg: "#334155", txt: String(id || "?").slice(0, 3).toUpperCase() };
      }
      if (kind === "prim") return { bg: "#475569", txt: "📐" };
      if (kind === "object") return { bg: "#92400e", txt: "📦" };
      return { bg: "#334155", txt: "IMG" };
    }

    _attachPalettePointer(btn, dragSpec, onClickAction, isDisabled = false) {
      let downState = null;
      btn.addEventListener("pointerdown", (e) => {
        if (isDisabled || btn.disabled) return;
        if (e.button !== 0 && e.pointerType === "mouse") return;
        downState = { x: e.clientX, y: e.clientY, startedDrag: false };

        const onMove = (me) => {
          if (!downState) return;
          if (!downState.startedDrag && Math.hypot(me.clientX - downState.x, me.clientY - downState.y) >= 6) {
            downState.startedDrag = true;
            window.removeEventListener("pointermove", onMove);
            window.removeEventListener("pointerup", onUp);
            window.removeEventListener("pointercancel", onCancel);
            if (this.onPaletteDragStart) {
              this.onPaletteDragStart(dragSpec, me);
            }
          }
        };
        const onUp = () => {
          window.removeEventListener("pointermove", onMove);
          window.removeEventListener("pointerup", onUp);
          window.removeEventListener("pointercancel", onCancel);
          const wasDrag = downState?.startedDrag;
          downState = null;
          if (!wasDrag) {
            btn._paletteSuppressNextClick = true;
            setTimeout(() => { btn._paletteSuppressNextClick = false; }, 0);
            onClickAction();
          }
        };
        const onCancel = () => {
          window.removeEventListener("pointermove", onMove);
          window.removeEventListener("pointerup", onUp);
          window.removeEventListener("pointercancel", onCancel);
          downState = null;
        };

        window.addEventListener("pointermove", onMove);
        window.addEventListener("pointerup", onUp);
        window.addEventListener("pointercancel", onCancel);
      });

      // Fallback for programmatic `.click()` in automated tests / keyboard Enter
      btn.addEventListener("click", () => {
        if (isDisabled || btn.disabled) return;
        if (btn._paletteSuppressNextClick) {
          btn._paletteSuppressNextClick = false;
          return;
        }
        onClickAction();
      });
    }

    _renderPartLibrary() {
      if (!this.libraryEl) return;
      const profile = this.store.profile;
      const activeBoardId = this.getActiveBoardId ? this.getActiveBoardId() : this.store.boardId || "";
      const boardActive = this.hasActiveBoard ? this.hasActiveBoard() : Boolean(profile);
      const isGenericOnly = boardActive && profile && (!Array.isArray(profile.pins) || profile.pins.length === 0);

      this.libraryEl.hidden = false;
      this.libraryEl.textContent = "";

      const engine = this.getEngine();
      const emuAvailable = engine === "emulator" && Boolean(profile?.emulator?.available);
      const emuFeats = new Set(Array.isArray(profile?.emulator?.features) ? profile.emulator.features : []);
      const normQuery = normalizeViSearch(this._searchQuery).trim();
      const queryTokens = normQuery ? normQuery.split(/\s+/).filter(Boolean) : [];
      const matchesQuery = (...fields) => {
        if (queryTokens.length === 0) return true;
        const flat = [];
        for (const f of fields) {
          if (Array.isArray(f)) {
            for (const sub of f) flat.push(normalizeViSearch(sub));
          } else if (f !== null && f !== undefined) {
            flat.push(normalizeViSearch(f));
          }
        }
        const hay = flat.join(" ");
        return queryTokens.every((tok) => hay.includes(tok));
      };
      const activeTab = queryTokens.length > 0 ? "all" : this._activeTab || "all";

      const catalogNoteEl = document.getElementById("palette-catalog-note");
      if (catalogNoteEl) {
        catalogNoteEl.textContent = `${this.store.getParts().length} linh kiện · kéo hoặc click`;
      }

      const makeGroupSection = (groupKey, titleText, itemCount, buildBodyFn, extraDataset = {}) => {
        const isCollapsed = queryTokens.length === 0 && this._collapsedGroups.has(groupKey);
        const grp = document.createElement("div");
        grp.className = `palette-group part-lib-group${isCollapsed ? " is-collapsed" : ""}`;
        grp.dataset.paletteGroup = groupKey;
        grp.dataset.partGroup = extraDataset.partGroup || groupKey;
        for (const [k, v] of Object.entries(extraDataset)) grp.dataset[k] = v;

        const headBtn = document.createElement("button");
        headBtn.type = "button";
        headBtn.className = "palette-group-head";
        headBtn.setAttribute("aria-expanded", String(!isCollapsed));

        const titleWrap = document.createElement("span");
        titleWrap.className = "palette-group-title part-lib-group-title";
        const chev = document.createElement("span");
        chev.className = "palette-group-chev";
        chev.textContent = isCollapsed ? "▸" : "▾";
        const label = document.createElement("span");
        label.textContent = titleText;
        titleWrap.append(chev, label);

        const cnt = document.createElement("span");
        cnt.className = "palette-group-count";
        cnt.textContent = String(itemCount);

        headBtn.append(titleWrap, cnt);
        headBtn.addEventListener("click", () => {
          const nowCollapsed = grp.classList.toggle("is-collapsed");
          headBtn.setAttribute("aria-expanded", String(!nowCollapsed));
          chev.textContent = nowCollapsed ? "▸" : "▾";
          if (nowCollapsed) this._collapsedGroups.add(groupKey);
          else this._collapsedGroups.delete(groupKey);
        });

        const body = document.createElement("div");
        body.className = "palette-group-body";
        buildBodyFn(body);

        grp.append(headBtn, body);
        return grp;
      };

      const groupLabels = this.store.getGroups ? this.store.getGroups() : {};
      const popularBoardIds = new Set(this.store.getPopularBoards ? this.store.getPopularBoards() : ["esp32_arduino", "nucleo_f446re"]);

      // -----------------------------------------------------------------------
      // 1. Board / Vi điều khiển (STM32, ESP32 [single item], Khác) (§22.2 & U1b #1)
      // -----------------------------------------------------------------------
      const allBoards = this.getBoards ? this.getBoards() : [];
      const mcuEntries = [];
      if (activeTab !== "material") {
        const stm32Boards = allBoards.filter((b) => String(b.family || "").startsWith("stm32"));
        const esp32Boards = allBoards.filter((b) => String(b.family || "") === "esp32");
        const avrBoards = allBoards.filter((b) => String(b.family || "").toLowerCase() === "avr");
        const rp2Boards = allBoards.filter((b) => String(b.family || "").toLowerCase() === "rp2");
        const otherBoards = allBoards.filter((b) => {
          const fam = String(b.family || "").toLowerCase();
          return !fam.startsWith("stm32") && fam !== "esp32" && fam !== "avr" && fam !== "rp2";
        });

        if (esp32Boards.length > 0) {
          // Phase M2 (§37.5): group ESP32 boards by chip (1 entry per chip: esp32, esp32s3, esp32c3)
          // Keeps data-board-item="esp32" unique (1 item) so U1b/M1 regression tests stay green.
          const espChipGroups = new Map();
          for (const b of esp32Boards) {
            const model = String(b.layout?.model || "").toLowerCase();
            const chipKey = String(
              b.chip ||
                (model === "esp32s3_devkitc"
                  ? "esp32s3"
                  : model === "esp32c3_devkitm"
                  ? "esp32c3"
                  : "esp32")
            ).toLowerCase();
            if (!espChipGroups.has(chipKey)) espChipGroups.set(chipKey, []);
            espChipGroups.get(chipKey).push(b);
          }

          for (const [chipKey, grpBoards] of espChipGroups.entries()) {
            const activeIsGroup = boardActive && grpBoards.some((b) => b.id === activeBoardId);
            const defaultBoard =
              grpBoards.find((b) => String(b.framework || "").toLowerCase() === "arduino" || b.lang === "cpp") ||
              grpBoards[0];
            const targetEspId = activeIsGroup ? activeBoardId : defaultBoard.id;
            const espObj = grpBoards.find((b) => b.id === targetEspId) || defaultBoard;
            const isPopEsp = grpBoards.some((b) => popularBoardIds.has(b.id));
            const desc = boardShortDescVi(espObj);
            const displayName =
              chipKey === "esp32"
                ? "ESP32 DevKitC"
                : String(defaultBoard.name || chipKey).replace(/\s*·\s*(Arduino|ESP-IDF)$/i, "");
            const model = String(espObj?.layout?.model || "");
            const extraKeys = [chipKey, model, "esp32", "wifi", "arduino", "esp-idf", "idf", "devkit"];
            if (chipKey === "esp32s3" || model === "esp32s3_devkitc") {
              extraKeys.push("s3", "esp32-s3", "devkitc", "devkitc-1", "xtensa", "ws2812", "rgb");
            } else if (chipKey === "esp32c3" || model === "esp32c3_devkitm") {
              extraKeys.push("c3", "esp32-c3", "riscv", "risc-v", "devkitm", "devkitm-1", "ws2812", "rgb");
            } else {
              extraKeys.push("esp32 devkitc");
            }
            for (const gb of grpBoards) {
              extraKeys.push(gb.id, gb.name);
            }
            if (
              (activeTab !== "popular" || isPopEsp) &&
              matchesQuery(displayName, "vi dieu khien", "board", "mcu", desc, extraKeys)
            ) {
              mcuEntries.push({
                sub: "ESP32",
                boardId: targetEspId,
                itemKey: chipKey,
                name: displayName,
                desc,
                popular: isPopEsp,
                active: activeIsGroup,
                boardObj: espObj,
              });
            }
          }
        }
        const stmFamilyRank = (fam) => {
          const f = String(fam || "").toLowerCase();
          if (f === "stm32f4") return 0;
          if (f === "stm32l4") return 1;
          if (f === "stm32f1") return 2;
          if (f === "stm32g0") return 3;
          if (f === "stm32g4") return 4;
          if (f === "stm32h7") return 5;
          if (f === "stm32h5") return 6;
          return 7;
        };
        const sortedStm32 = [...stm32Boards].sort((a, b) => stmFamilyRank(a.family) - stmFamilyRank(b.family));
        for (const b of sortedStm32) {
          const isPop = popularBoardIds.has(b.id);
          const desc = boardShortDescVi(b);
          const famSub = boardFamilySubLabel(b);
          const famLow = String(b.family || "").toLowerCase();
          const model = String(b.layout?.model || "");
          const idName = `${b.id || ""} ${b.name || ""} ${model}`.toLowerCase();
          const extraKeys = [];
          if (idName.includes("nucleo")) extraKeys.push("nucleo");
          if (model === "nucleo64") extraKeys.push("nucleo", "nucleo64");
          if (model === "nucleo144") extraKeys.push("nucleo", "nucleo144", "nucleo-144", "zio");
          if (model === "stm32f4_discovery" || idName.includes("disc")) extraKeys.push("discovery", "disc1", "f407");
          if (idName.includes("f401")) extraKeys.push("f401");
          if (idName.includes("f407")) extraKeys.push("f407", "discovery", "disc1");
          if (idName.includes("f411")) extraKeys.push("f411");
          if (idName.includes("f446")) extraKeys.push("f446");
          if (idName.includes("l476")) extraKeys.push("l476");
          if (idName.includes("f103") || idName.includes("bluepill")) extraKeys.push("f103", "bluepill");
          if (famLow === "stm32g0" || idName.includes("g071")) extraKeys.push("g0", "g071", "stm32g0");
          if (famLow === "stm32g4") extraKeys.push("g4", "stm32g4", "fdcan");
          if (idName.includes("g431")) extraKeys.push("g431", "stm32g431");
          if (idName.includes("g474")) extraKeys.push("g474", "stm32g474");
          if (famLow === "stm32h7") extraKeys.push("h7", "stm32h7", "cortex-m7", "480mhz", "fdcan", "16bit");
          if (idName.includes("h743")) extraKeys.push("h7", "h743", "stm32h7", "stm32h743");
          if (famLow === "stm32h5") extraKeys.push("h5", "stm32h5", "cortex-m33", "250mhz", "fdcan");
          if (idName.includes("h563")) extraKeys.push("h5", "h563", "stm32h5", "stm32h563");
          if (b.uarts && typeof b.uarts === "object" && Object.keys(b.uarts).some((k) => /^lpuart/i.test(k))) {
            extraKeys.push("lpuart");
          }
          if (b.cans && typeof b.cans === "object" && Object.keys(b.cans).some((k) => /^fdcan/i.test(k))) {
            extraKeys.push("fdcan", "can");
          }
          if (
            (activeTab !== "popular" || isPop) &&
            matchesQuery(b.id, b.name, b.family, famSub, model, "stm32", "hal", "vi dieu khien", "board", "mcu", desc, extraKeys)
          ) {
            mcuEntries.push({
              sub: famSub,
              subFamily: String(b.family || "").toLowerCase(),
              boardId: b.id,
              itemKey: b.id,
              name: b.name,
              desc,
              popular: isPop,
              active: boardActive && activeBoardId === b.id,
              boardObj: b,
            });
          }
        }
        const avrRank = (b) => {
          const m = String(b?.layout?.model || b?.id || "").toLowerCase();
          if (m.includes("uno")) return 0;
          if (m.includes("nano")) return 1;
          if (m.includes("mega")) return 2;
          return 3;
        };
        const sortedAvr = [...avrBoards].sort((a, b) => avrRank(a) - avrRank(b));
        for (const b of sortedAvr) {
          const isPop = popularBoardIds.has(b.id);
          const desc = boardShortDescVi(b);
          const model = String(b.layout?.model || "");
          const chip = String(b.chip || "");
          const idName = `${b.id || ""} ${b.name || ""} ${model} ${chip}`.toLowerCase();
          const extraKeys = ["arduino", "avr", "5v", "16mhz"];
          if (idName.includes("uno")) extraKeys.push("uno", "uno r3", "328p", "atmega328p");
          if (idName.includes("nano")) extraKeys.push("nano", "nano v3", "328p", "atmega328p");
          if (idName.includes("mega") || idName.includes("2560")) extraKeys.push("mega", "mega2560", "2560", "atmega2560");
          if (
            (activeTab !== "popular" || isPop) &&
            matchesQuery(b.id, b.name, b.family, "Arduino AVR", chip, model, "vi dieu khien", "board", "mcu", desc, extraKeys)
          ) {
            mcuEntries.push({
              sub: "Arduino AVR",
              subFamily: "avr",
              boardId: b.id,
              itemKey: b.id,
              name: b.name,
              desc,
              popular: isPop,
              active: boardActive && activeBoardId === b.id,
              boardObj: b,
            });
          }
        }
        if (rp2Boards.length > 0) {
          // Phase M4 (§39.5): group Raspberry Pi Pico boards by chip (rp2040, rp2350), default Arduino
          const rp2ChipGroups = new Map();
          for (const b of rp2Boards) {
            const model = String(b.layout?.model || "").toLowerCase();
            const chipKey = String(
              b.chip || (model === "pico2" || String(b.id || "").startsWith("pico2") ? "rp2350" : "rp2040")
            ).toLowerCase();
            if (!rp2ChipGroups.has(chipKey)) rp2ChipGroups.set(chipKey, []);
            rp2ChipGroups.get(chipKey).push(b);
          }
          const rp2ChipOrder = [...rp2ChipGroups.entries()].sort(([a], [b]) => {
            const rank = (k) => (k === "rp2040" ? 0 : k === "rp2350" ? 1 : 2);
            return rank(a) - rank(b);
          });
          for (const [chipKey, grpBoards] of rp2ChipOrder) {
            const activeIsGroup = boardActive && grpBoards.some((b) => b.id === activeBoardId);
            const defaultBoard =
              grpBoards.find((b) => String(b.framework || "").toLowerCase() === "arduino" || b.lang === "cpp") ||
              grpBoards[0];
            const targetId = activeIsGroup ? activeBoardId : defaultBoard.id;
            const rpObj = grpBoards.find((b) => b.id === targetId) || defaultBoard;
            const isPopRp = grpBoards.some((b) => popularBoardIds.has(b.id));
            const desc = boardShortDescVi(rpObj);
            const displayName =
              chipKey === "rp2350"
                ? "Raspberry Pi Pico 2"
                : chipKey === "rp2040"
                ? "Raspberry Pi Pico"
                : String(defaultBoard.name || chipKey).replace(/\s*·\s*(Arduino|Pico SDK)$/i, "");
            const model = String(rpObj?.layout?.model || "");
            const extraKeys = [
              chipKey,
              model,
              "rp2",
              "pico",
              "raspberry",
              "rpi",
              "pico sdk",
              "sdk",
              "arduino",
              "arduino-pico",
              "gp25",
              "3.3v",
            ];
            if (chipKey === "rp2350" || model === "pico2") {
              extraKeys.push("pico2", "pico 2", "rp2350", "rp2350a", "cortex-m33", "150mhz");
            } else {
              extraKeys.push("rp2040", "cortex-m0+", "133mhz", "125mhz");
            }
            for (const gb of grpBoards) {
              extraKeys.push(gb.id, gb.name);
            }
            if (
              (activeTab !== "popular" || isPopRp) &&
              matchesQuery(displayName, "vi dieu khien", "board", "mcu", "Raspberry Pi Pico", desc, extraKeys)
            ) {
              mcuEntries.push({
                sub: "Raspberry Pi Pico",
                subFamily: "rp2",
                boardId: targetId,
                itemKey: chipKey,
                name: displayName,
                desc,
                popular: isPopRp,
                active: activeIsGroup,
                boardObj: rpObj,
              });
            }
          }
        }
        for (const b of otherBoards) {
          const isPop = popularBoardIds.has(b.id);
          const desc = boardShortDescVi(b);
          if (
            (activeTab !== "popular" || isPop) &&
            matchesQuery(b.id, b.name, "generic", "khac", "board", "mcu", desc)
          ) {
            mcuEntries.push({
              sub: "Khác",
              boardId: b.id,
              itemKey: b.id,
              name: b.name,
              desc,
              popular: isPop,
              active: boardActive && activeBoardId === b.id,
              boardObj: b,
            });
          }
        }
      }

      if (mcuEntries.length > 0) {
        const currentNodeCount = this.store.nodes ? this.store.nodes().length : (boardActive ? 1 : 0);
        const atMaxBoards = currentNodeCount >= 4;
        const boardSectionTitle = activeTab === "popular" ? "Board phổ biến" : (groupLabels.board || "Board");
        this.libraryEl.appendChild(
          makeGroupSection("mcu", boardSectionTitle, mcuEntries.length, (body) => {
            let lastSub = "";
            for (const item of mcuEntries) {
              if (activeTab !== "popular" && item.sub !== lastSub) {
                lastSub = item.sub;
                const sh = document.createElement("div");
                sh.className = "palette-subhead";
                sh.textContent = item.sub;
                if (item.subFamily) sh.dataset.boardFamily = item.subFamily;
                else if (item.sub === "ESP32") sh.dataset.boardFamily = "esp32";
                else if (item.sub === "Khác") sh.dataset.boardFamily = "other";
                body.appendChild(sh);
              }
              const wrap = document.createElement("div");
              wrap.className = "palette-item-wrap";

              const btn = document.createElement("button");
              btn.type = "button";
              btn.className = `palette-item${item.active ? " is-active-board" : ""}${atMaxBoards ? " is-at-max" : ""}`;
              btn.disabled = atMaxBoards;
              btn.dataset.boardId = item.boardId;
              btn.dataset.boardItem = item.itemKey;
              btn.dataset.paletteKind = "board";
              btn.dataset.popular = item.popular ? "1" : "0";
              btn.title = atMaxBoards ? "Đã đủ 4 board" : `${item.name} — ${item.desc}. Kéo vào bàn hoặc click để đặt`;

              const th = this._thumbMetaForItem("board", item.boardObj || item.boardId);
              const thumb = document.createElement("span");
              thumb.className = "palette-thumb";
              thumb.style.background = th.bg;
              thumb.textContent = th.txt;

              const meta = document.createElement("div");
              meta.className = "palette-item-meta";
              const nm = document.createElement("span");
              nm.className = "palette-item-name";
              nm.textContent = item.name;

              const descEl = document.createElement("span");
              descEl.className = "palette-item-desc";
              descEl.textContent = item.desc;
              meta.append(nm, descEl);

              if (item.active) {
                const bdg = document.createElement("div");
                bdg.className = "palette-item-badges";
                const tag = document.createElement("span");
                tag.className = "palette-tag-sim is-active";
                tag.textContent = "đang dùng";
                bdg.appendChild(tag);
                meta.appendChild(bdg);
              }
              if (atMaxBoards) {
                const reason = document.createElement("span");
                reason.className = "part-lib-reason";
                reason.textContent = "Đã đủ 4 board";
                meta.appendChild(reason);
              }
              btn.append(thumb, meta);

              const dragSpec = {
                kind: "board",
                boardId: item.boardId,
                itemKey: item.itemKey,
                label: item.name,
                size: item.boardObj?.layout?.size ? [item.boardObj.layout.size[0], 10, item.boardObj.layout.size[1]] : [70, 10, 82],
              };
              this._attachPalettePointer(
                btn,
                dragSpec,
                () => {
                  if (atMaxBoards) return;
                  if (this.onBoardPick) this.onBoardPick(item.boardId, { pos: [0, 0] });
                },
                atMaxBoards
              );

              wrap.appendChild(btn);

              if (this.onBoardInfo) {
                const infoBtn = document.createElement("button");
                infoBtn.type = "button";
                infoBtn.className = "part-info-btn";
                infoBtn.textContent = "i";
                infoBtn.title = `Thông tin board ${item.name}`;
                infoBtn.addEventListener("click", (e) => {
                  e.stopPropagation();
                  this.onBoardInfo(item.boardId);
                });
                wrap.appendChild(infoBtn);
              }
              body.appendChild(wrap);
            }
          }, { partGroup: "board" })
        );
      }

      // -----------------------------------------------------------------------
      // 2. Simulated Parts grouped by functional group (U1b #1 & #2, preserving data-palette-group=category)
      // -----------------------------------------------------------------------
      const categories = this.store.getCategories ? this.store.getCategories() : {};
      const catOrder = ["sensor", "input", "display", "actuator", "module"];
      const allParts = this.store.getParts();
      const catKeys = [
        ...catOrder.filter((k) => k in categories),
        ...Object.keys(categories).filter((k) => !catOrder.includes(k)),
      ];
      const catToGroup = { sensor: "sense", input: "input", display: "display", actuator: "actuator", module: "comm" };

      const renderPartCard = (part) => {
        const count = this.store.countInstancesForPart
          ? this.store.countInstancesForPart(part)
          : this.store.countInstancesOfType(part.type);
        const max = this.store.getEffectivePartMax
          ? this.store.getEffectivePartMax(part)
          : Number(part.max ?? 1);
        const servoUsage =
          part.type === "servo" && this.store.getServoUsageCounts
            ? this.store.getServoUsageCounts()
            : null;
        const servoSplitText =
          servoUsage && (servoUsage.hasPca || servoUsage.pca > 0)
            ? `${servoUsage.mcu}/2 chân MCU · ${servoUsage.pca}/16 kênh PCA9685`
            : "";
        const atMax = count >= max;
        const missingEmuFeat = emuAvailable && Boolean(part.feature) && !emuFeats.has(part.feature);
        const disabled = atMax || isGenericOnly;
        const displayTitle = part.title || part.name || part.type;
        const partGroup = this.store.getPartGroup ? this.store.getPartGroup(part) : (part.group || catToGroup[part.category] || "comm");
        const isPopular = part.popular === true || (part.popular === undefined && FALLBACK_POPULAR_PARTS.has(part.type));

        const wrap = document.createElement("div");
        wrap.className = "palette-item-wrap part-lib-card-wrap";

        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = [
          "palette-item",
          "part-lib-card",
          atMax ? "is-at-max" : "",
          missingEmuFeat ? "is-emu-unsupported is-unsupported" : "",
        ]
          .filter(Boolean)
          .join(" ");
        btn.disabled = disabled;
        btn.dataset.partType = part.type;
        btn.dataset.partKey = part.key || "";
        btn.dataset.partCategory = part.category || "";
        btn.dataset.partGroup = partGroup;
        btn.dataset.popular = isPopular ? "1" : "0";
        btn.dataset.paletteKind = "part";
        btn.dataset.wiringAction = `add-${part.type}`;
        const countSuffix = part.key === "buttons" ? " (ngõ vào số)" : "";
        btn.title = atMax
          ? `Đã đủ ${max} (tối đa)${countSuffix}${servoSplitText ? ` — ${servoSplitText}` : ""}`
          : isGenericOnly
          ? "Board Generic dùng chân cố định"
          : servoSplitText
          ? `${displayTitle} — ${servoSplitText}. Kéo vào bàn hoặc click để đặt`
          : `${displayTitle} — Đã dùng ${count} / tối đa ${max}${countSuffix}. Kéo vào bàn hoặc click để đặt`;

        const th = this._thumbMetaForItem("part", part.type);
        const thumb = document.createElement("span");
        thumb.className = "palette-thumb";
        thumb.style.background = th.bg;
        thumb.textContent = th.txt;

        const meta = document.createElement("div");
        meta.className = "palette-item-meta";
        const nameEl = document.createElement("span");
        nameEl.className = "palette-item-name part-lib-name";
        nameEl.textContent = displayTitle;
        meta.appendChild(nameEl);

        // Count badge: kept in DOM for legacy test assertions, hidden visually when 0 (U1b #1)
        const countEl = document.createElement("span");
        countEl.className = `palette-count part-lib-count${count === 0 && !servoSplitText ? " is-zero" : ""}`;
        countEl.textContent = `${count}/${max}`;
        countEl.title = servoSplitText || `Đã dùng ${count} / tối đa ${max}${countSuffix}`;
        if (count > 0 || servoSplitText) {
          const bdg = document.createElement("div");
          bdg.className = "palette-item-badges";
          bdg.appendChild(countEl);
          if (servoSplitText) {
            const splitEl = document.createElement("span");
            splitEl.className = "palette-servo-split";
            splitEl.dataset.servoCounter = "1";
            splitEl.textContent = servoSplitText;
            bdg.appendChild(splitEl);
          }
          meta.appendChild(bdg);
        } else {
          meta.appendChild(countEl);
        }

        if (atMax) {
          const reason = document.createElement("span");
          reason.className = "part-lib-reason";
          reason.textContent = `Đã đủ ${max}/${max}`;
          meta.appendChild(reason);
        } else if (missingEmuFeat) {
          const warn = document.createElement("span");
          warn.className = "part-lib-emu-warn";
          warn.textContent = "chưa chạy trên Firmware thật";
          meta.appendChild(warn);
        }

        btn.append(thumb, meta);

        const dragSpec = {
          kind: "part",
          partType: part.type,
          label: displayTitle,
          size: [36, 14, 28],
        };
        this._attachPalettePointer(
          btn,
          dragSpec,
          () => {
            if (atMax || isGenericOnly) return;
            this.store.addInstance(part.type);
          },
          disabled
        );

        wrap.appendChild(btn);

        if (window.VhalPartInfo?.[part.type]) {
          const infoBtn = document.createElement("button");
          infoBtn.type = "button";
          infoBtn.className = "part-info-btn";
          infoBtn.textContent = "i";
          infoBtn.title = `Thông tin linh kiện ${displayTitle}`;
          infoBtn.dataset.partInfo = part.type;
          infoBtn.setAttribute("aria-label", `Thông tin linh kiện ${displayTitle}`);
          infoBtn.addEventListener("click", (e) => {
            e.stopPropagation();
            window.VhalOpenPartInfo?.(part.type);
          });
          wrap.appendChild(infoBtn);
        }

        return wrap;
      };

      if (activeTab === "popular") {
        const popParts = allParts.filter((p) => {
          const isPop = p.popular === true || (p.popular === undefined && FALLBACK_POPULAR_PARTS.has(p.type));
          return isPop && matchesQuery(p.type, p.title, p.name, p.key, p.tags);
        });
        if (popParts.length > 0) {
          this.libraryEl.appendChild(
            makeGroupSection("popular", "Linh kiện hay dùng", popParts.length, (body) => {
              for (const part of popParts) body.appendChild(renderPartCard(part));
            }, { partGroup: "popular" })
          );
        }
      } else if (activeTab !== "material") {
        const assignedTypes = new Set();
        for (const catKey of catKeys) {
          const grpKey = catToGroup[catKey] || catKey;
          const grpLabel = groupLabels[grpKey] || categories[catKey] || catKey;
          const items = allParts.filter((p) => {
            if (p.category !== catKey) return false;
            assignedTypes.add(p.type);
            return matchesQuery(p.type, p.title, p.name, p.key, p.tags, catKey, categories[catKey], grpKey, grpLabel);
          });
          if (items.length === 0) continue;
          this.libraryEl.appendChild(
            makeGroupSection(catKey, grpLabel, items.length, (body) => {
              for (const part of items) {
                body.appendChild(renderPartCard(part));
              }
            }, { categoryKey: catKey, partGroup: grpKey })
          );
        }

        const uncategorized = allParts.filter(
          (p) => !assignedTypes.has(p.type) && matchesQuery(p.type, p.title, p.name, p.key, p.tags)
        );
        if (uncategorized.length > 0) {
          this.libraryEl.appendChild(
            makeGroupSection("other", "Khác", uncategorized.length, (body) => {
              for (const part of uncategorized) body.appendChild(renderPartCard(part));
            })
          );
        }
      }

      // -----------------------------------------------------------------------
      // 3. Vật liệu & khung (tấm fomex, khối, thanh, mica + vật thể 3D manifest)
      // -----------------------------------------------------------------------
      if (activeTab === "all" || activeTab === "material") {
      const MATERIAL_PRESETS = [
        { key: "foam-a4", label: "Tấm fomex A4", sub: "210×297×5 mm", prim: { type: "panel", size: [210, 297], thick: 5, material: "foam", color: "#f6f7f9" }, name: "Tấm fomex A4" },
        { key: "foam-300x200", label: "Tấm fomex 300×200", sub: "300×200×5 mm", prim: { type: "panel", size: [300, 200], thick: 5, material: "foam", color: "#f6f7f9" }, name: "Tấm fomex 300×200" },
        { key: "foam-custom", label: "Tấm tùy chỉnh", sub: "250×180×5 mm", prim: { type: "panel", size: [250, 180], thick: 5, material: "foam", color: "#f6f7f9" }, name: "Tấm fomex" },
        { key: "block-50", label: "Khối", sub: "50×50×50 mm", prim: { type: "block", size: [50, 50, 50], material: "foam", color: "#f6f7f9" }, name: "Khối 50×50" },
        { key: "bar-150", label: "Thanh", sub: "150×15×5 mm", prim: { type: "bar", size: [150, 15], thick: 5, material: "foam", color: "#f6f7f9" }, name: "Thanh chắn" },
        { key: "mica-clear", label: "Tấm mica trong", sub: "200×150×3 mm", prim: { type: "panel", size: [200, 150], thick: 3, material: "acrylic", color: "#dff5ff" }, name: "Tấm mica trong" },
      ];
      const objModels = this.store.getObjectModels?.() || [];
      const filteredMats = MATERIAL_PRESETS.filter((p) => matchesQuery(p.key, p.label, p.sub, "fomex", "vat lieu", "khung", "mica"));
      const filteredObjs = objModels.filter((o) => matchesQuery(o.key, o.name, "vo may", "khung", "feeder"));

      if (filteredMats.length + filteredObjs.length > 0) {
        this.libraryEl.appendChild(
          makeGroupSection("materials", groupLabels.material || "Vật liệu & khung", filteredMats.length + filteredObjs.length, (body) => {
            for (const preset of filteredMats) {
              const btn = document.createElement("button");
              btn.type = "button";
              btn.className = "palette-item part-lib-card is-material-card";
              btn.dataset.materialPreset = preset.key;
              btn.dataset.paletteKind = "prim";
              btn.dataset.wiringAction = `add-material-${preset.key}`;
              btn.title = `Kéo vào bàn hoặc click để thêm ${preset.label} (${preset.sub})`;

              const th = this._thumbMetaForItem("prim", preset.key);
              const thumb = document.createElement("span");
              thumb.className = "palette-thumb";
              thumb.style.background = preset.prim.material === "acrylic" ? "#0369a1" : th.bg;
              thumb.textContent = th.txt;

              const meta = document.createElement("div");
              meta.className = "palette-item-meta";
              const nm = document.createElement("span");
              nm.className = "palette-item-name part-lib-name";
              nm.textContent = preset.label;
              const bdg = document.createElement("div");
              bdg.className = "palette-item-badges";
              const tag = document.createElement("span");
              tag.className = "palette-tag-mat";
              tag.textContent = "vật liệu";
              const sub = document.createElement("span");
              sub.className = "palette-count part-lib-count";
              sub.textContent = preset.sub;
              bdg.append(tag, sub);
              meta.append(nm, bdg);
              btn.append(thumb, meta);

              const fp = this.store.getObjectFootprintSize ? this.store.getObjectFootprintSize({ prim: preset.prim }) : [120, 5, 100];
              this._attachPalettePointer(
                btn,
                { kind: "prim", prim: preset.prim, name: preset.name, label: preset.label, size: fp },
                () => this.store.addPrimObject(preset.prim, { name: preset.name })
              );
              body.appendChild(btn);
            }

            for (const om of filteredObjs) {
              const count = (this.store.getObjects?.() || []).filter((o) => o.model === om.key).length;
              const btn = document.createElement("button");
              btn.type = "button";
              btn.className = "palette-item part-lib-card is-object-card";
              btn.dataset.objectModel = om.key;
              btn.dataset.paletteKind = "object";
              btn.dataset.wiringAction = `add-object-${om.key}`;
              btn.title = `Kéo vào bàn hoặc click để thêm ${om.name}`;

              const th = this._thumbMetaForItem("object", om.key);
              const thumb = document.createElement("span");
              thumb.className = "palette-thumb";
              thumb.style.background = th.bg;
              thumb.textContent = th.txt;

              const meta = document.createElement("div");
              meta.className = "palette-item-meta";
              const nm = document.createElement("span");
              nm.className = "palette-item-name part-lib-name";
              nm.textContent = om.name;
              const bdg = document.createElement("div");
              bdg.className = "palette-item-badges";
              const tag = document.createElement("span");
              tag.className = "palette-tag-mat";
              tag.textContent = "vỏ / khung";
              const sub = document.createElement("span");
              sub.className = "palette-count part-lib-count";
              sub.textContent = count > 0 ? `${count} đang đặt` : `${om.size?.[0] || 100}×${om.size?.[2] || 100}`;
              bdg.append(tag, sub);
              meta.append(nm, bdg);
              btn.append(thumb, meta);

              this._attachPalettePointer(
                btn,
                { kind: "object", modelKey: om.key, label: om.name, size: om.size || [120, 100, 120] },
                () => this.store.addObject(om.key)
              );
              body.appendChild(btn);
            }
          }, { partGroup: "material" })
        );
      }

      // -----------------------------------------------------------------------
      // 4. Chỉ hình (chưa mô phỏng) (§22.3)
      // -----------------------------------------------------------------------
      const rawVisCatalog = window.VhalVisualParts?.VISUAL_PARTS_CATALOG || [];
      const visToPart = window.VhalVisualParts?.VISUAL_TO_SIMULATED_PART || {};
      const visToBoard = window.VhalVisualParts?.VISUAL_TO_SIMULATED_BOARD || {};
      const availableBoardIds = new Set(Array.isArray(window.__vhalBoards) ? window.__vhalBoards : []);
      const visCatalog = rawVisCatalog.filter((item) => {
        const simPart = visToPart[item.ref];
        if (simPart && this.store.getPartDef(simPart)) return false;
        const simBoard = visToBoard[item.ref];
        if (simBoard && availableBoardIds.has(simBoard)) return false;
        return matchesQuery(item.ref, item.name, item.category, "chi hinh", "chua mo phong");
      });

      if (visCatalog.length > 0) {
        this.libraryEl.appendChild(
          makeGroupSection("visual", "Chỉ hình (chưa mô phỏng)", visCatalog.length, (body) => {
            for (const item of visCatalog) {
              const btn = document.createElement("button");
              btn.type = "button";
              btn.className = "palette-item part-lib-card is-visual-card";
              btn.dataset.visualRef = item.ref;
              btn.dataset.paletteKind = "visual";
              btn.dataset.wiringAction = `add-visual-${item.ref}`;
              btn.title = `${item.name} (chỉ hình — chưa mô phỏng điện, ${item.size[0]}×${item.size[2]} mm)`;

              const thumb = document.createElement("span");
              thumb.className = "palette-thumb";
              thumb.style.background = item.color || "#334155";
              thumb.textContent = item.category === "board" ? "BRD" : item.category === "discrete" ? "LK" : "MOD";

              const meta = document.createElement("div");
              meta.className = "palette-item-meta";
              const nm = document.createElement("span");
              nm.className = "palette-item-name part-lib-name";
              nm.textContent = item.name;
              const bdg = document.createElement("div");
              bdg.className = "palette-item-badges";
              const tag = document.createElement("span");
              tag.className = "palette-tag-vis";
              tag.textContent = "chưa mô phỏng";
              bdg.appendChild(tag);
              meta.append(nm, bdg);
              btn.append(thumb, meta);

              this._attachPalettePointer(
                btn,
                { kind: "visual", ref: item.ref, name: item.name, label: item.name, size: item.size || [30, 10, 20] },
                () => this.store.addPrimObject({ type: "visual", ref: item.ref, label: item.name }, { name: item.name })
              );
              body.appendChild(btn);
            }
          }, { partGroup: "visual" })
        );
      }
      } // end if activeTab === all || material

      if (this.libraryEl.children.length === 0 && queryTokens.length > 0) {
        const empty = document.createElement("div");
        empty.className = "palette-search-empty";
        empty.textContent = `Không tìm thấy linh kiện phù hợp "${this._searchQuery.trim()}".`;
        this.libraryEl.appendChild(empty);
      }
    }

    _makePinSelect(inst, pinDef, currentVal, issuesForPin) {
      const sel = document.createElement("select");
      sel.className = "wiring-select";
      const slotDash = inst.slot ? inst.slot.replace(/\./g, "-") : `draft-${inst.id}`;
      sel.dataset.instId = inst.id;
      sel.dataset.pinRole = pinDef.role;
      sel.dataset.wiringKey = `${slotDash}-${pinDef.role}`;
      sel.setAttribute("aria-label", `${inst.name} ${pinDef.label || pinDef.role}`);

      const hasErr = issuesForPin.some((i) => i.level === "error");
      const hasWarn = !hasErr && issuesForPin.some((i) => i.level === "warning");
      if (hasErr) sel.classList.add("is-error");
      else if (hasWarn) sel.classList.add("is-warning");

      const emptyOpt = document.createElement("option");
      emptyOpt.value = "";
      emptyOpt.textContent = "— Chưa nối —";
      sel.appendChild(emptyOpt);

      const candidates = this._pinsForNeed(pinDef.need);
      const cur = normPin(currentVal);
      let found = !cur;
      const part = this.store.getPartDef(inst.type);
      const instNode = this.store.isMultiMode?.() ? inst.node || this.store.getActiveNodeId?.() : null;
      const extGroups = this.store.getEligibleExtPinsForPart
        ? this.store.getEligibleExtPinsForPart(part, pinDef, instNode)
        : [];

      const mcuParent = extGroups.length > 0 ? document.createElement("optgroup") : sel;
      if (extGroups.length > 0) {
        mcuParent.label = "Chân MCU";
      }
      const instProf = (instNode && this.store.getNodeProfile?.(instNode)) || this.store.profile;
      const isCanPart = part?.type === "can_xcvr" || part?.key === "can";
      const isSpiPart = part?.shape === "spi";
      for (const p of candidates) {
        const opt = document.createElement("option");
        opt.value = p.name;
        if (isSpiPart && typeof this.store.formatPinFunction === "function") {
          const fnText = this.store.formatPinFunction(p.name, { nodeId: instNode, preferredKind: "spi" });
          const onboardTag = p.onboard ? ` · trên board có ${p.onboard}` : "";
          opt.textContent = `${fnText}${onboardTag}`;
        } else {
          const canTags = isCanPart && this.store.getCanPinLabels ? this.store.getCanPinLabels(instProf, p.name, pinDef.role) : [];
          const canTag = canTags.length > 0 ? ` (${canTags.join(", ")})` : "";
          const capsTag = pinDef.need === "adc" ? " [ADC]" : pinDef.need === "pwm" && Array.isArray(p.caps) && p.caps.includes("pwm") ? " [PWM]" : "";
          const onboardTag = p.onboard ? ` · trên board có ${p.onboard}` : "";
          opt.textContent = `${p.label || p.name}${canTag}${capsTag}${onboardTag}`;
        }
        if (p.onboard) opt.dataset.onboard = p.onboard;
        if (p.name === cur) {
          opt.selected = true;
          found = true;
        }
        mcuParent.appendChild(opt);
      }
      if (extGroups.length > 0) {
        sel.appendChild(mcuParent);
        for (const grp of extGroups) {
          const og = document.createElement("optgroup");
          og.label = grp.label;
          og.dataset.extPrefix = grp.prefix;
          for (const ep of grp.pins) {
            const opt = document.createElement("option");
            opt.value = ep.value;
            opt.textContent = ep.label;
            if (ep.value.toUpperCase() === cur.toUpperCase()) {
              opt.selected = true;
              found = true;
            }
            og.appendChild(opt);
          }
          sel.appendChild(og);
        }
      }

      if (cur && !found) {
        const opt = document.createElement("option");
        opt.value = cur;
        opt.textContent = this.store.isExtPinName?.(cur) ? `${cur} (thiếu module mở rộng)` : `${cur} (không khớp ${pinDef.need || "caps"})`;
        opt.selected = true;
        sel.insertBefore(opt, sel.children[1] || null);
      }

      sel.addEventListener("change", () => {
        this.store.setInstancePin(inst.id, pinDef.role, sel.value);
      });
      return sel;
    }

    _makePropControl(inst, part, propDef) {
      const curVal = this.store.getInstancePropValue(inst, propDef.field);
      const slotDash = inst.slot ? inst.slot.replace(/\./g, "-") : `draft-${inst.id}`;
      const wrap = document.createElement("span");
      wrap.className = "wiring-subpair";

      const lbl = document.createElement("span");
      lbl.className = "wiring-chip-tag";
      lbl.textContent = propDef.label || propDef.field;

      if (propDef.type === "bool" && propDef.nullable) {
        const sel = document.createElement("select");
        sel.className = "wiring-select";
        sel.dataset.wiringKey = `${slotDash}-${propDef.field}`;
        sel.dataset.instId = inst.id;
        sel.dataset.propField = propDef.field;
        for (const [v, text] of [
          ["", "Mặc định"],
          ["true", "Bật"],
          ["false", "Tắt"],
        ]) {
          const opt = document.createElement("option");
          opt.value = v;
          opt.textContent = text;
          const curStr = curVal === null || curVal === undefined ? "" : curVal ? "true" : "false";
          if (curStr === v) opt.selected = true;
          sel.appendChild(opt);
        }
        sel.addEventListener("change", () => {
          const next = sel.value === "" ? null : sel.value === "true";
          this.store.setInstanceProp(inst.id, propDef.field, next);
        });
        wrap.append(lbl, sel);
        return wrap;
      }

      if (propDef.type === "bool") {
        const chkLbl = document.createElement("label");
        chkLbl.className = "wiring-inline-chk";
        const chk = document.createElement("input");
        chk.type = "checkbox";
        chk.checked = Boolean(curVal);
        chk.dataset.wiringKey = `${slotDash}-${propDef.field}`;
        chk.dataset.instId = inst.id;
        chk.dataset.propField = propDef.field;
        chk.addEventListener("change", () => {
          this.store.setInstanceProp(inst.id, propDef.field, chk.checked);
        });
        chkLbl.append(chk, document.createTextNode(propDef.label || propDef.field));
        return chkLbl;
      }

      if (propDef.type === "enum" && Array.isArray(propDef.values)) {
        const sel = document.createElement("select");
        sel.className = "wiring-select";
        sel.dataset.wiringKey = `${slotDash}-${propDef.field}`;
        sel.dataset.instId = inst.id;
        sel.dataset.propField = propDef.field;
        const isI2cAddrEnum = propDef.field === "address" || propDef.field === "addr";
        if (isI2cAddrEnum) {
          sel.dataset.i2cAddr = inst.id;
        }
        if (inst.type === "max7219" && propDef.field === "count") {
          sel.dataset.max7219Count = inst.id;
        }
        for (const v of propDef.values) {
          const opt = document.createElement("option");
          opt.value = String(v);
          opt.textContent =
            isI2cAddrEnum && Number.isFinite(Number(v))
              ? `${fmtHexAddr(Number(v))} (${v})`
              : String(v);
          if (String(curVal) === String(v)) opt.selected = true;
          sel.appendChild(opt);
        }
        sel.addEventListener("change", () => {
          const matched = propDef.values.find((v) => String(v) === sel.value);
          this.store.setInstanceProp(inst.id, propDef.field, matched !== undefined ? matched : sel.value);
        });
        wrap.append(lbl, sel);
        return wrap;
      }

      if (propDef.type === "i2c_addr") {
        const inp = document.createElement("input");
        inp.type = "text";
        inp.className = "wiring-addr";
        inp.dataset.wiringKey = `${slotDash}-${propDef.field}`;
        inp.dataset.instId = inst.id;
        inp.dataset.propField = propDef.field;
        const numVal = parseI2cAddr(curVal, propDef.default ?? 0x27);
        inp.value = fmtHexAddr(numVal);
        inp.setAttribute("aria-label", `${inst.name} ${propDef.label || "Địa chỉ I2C"}`);
        inp.addEventListener("change", () => {
          const parsed = parseI2cAddr(inp.value, numVal);
          const min = Number(propDef.min ?? 3);
          const max = Number(propDef.max ?? 119);
          const clamped = Math.max(min, Math.min(max, parsed));
          inp.value = fmtHexAddr(clamped);
          this.store.setInstanceProp(inst.id, propDef.field, clamped);
        });
        wrap.append(lbl, inp);
        return wrap;
      }

      // int or number
      const inp = document.createElement("input");
      inp.type = "number";
      inp.className = "wiring-num";
      inp.dataset.wiringKey = `${slotDash}-${propDef.field}`;
      inp.dataset.instId = inst.id;
      inp.dataset.propField = propDef.field;
      if (propDef.min !== undefined) inp.min = String(propDef.min);
      if (propDef.max !== undefined) inp.max = String(propDef.max);
      inp.step = propDef.type === "int" ? "1" : "any";
      inp.value = String(curVal ?? propDef.default ?? 0);
      inp.setAttribute("aria-label", `${inst.name} ${propDef.label || propDef.field}`);
      inp.addEventListener("change", () => {
        const raw = Number(inp.value);
        if (!Number.isFinite(raw)) {
          inp.value = String(curVal ?? propDef.default ?? 0);
          return;
        }
        let next = propDef.type === "int" ? Math.round(raw) : raw;
        if (propDef.min !== undefined && next < Number(propDef.min)) next = Number(propDef.min);
        if (propDef.max !== undefined && next > Number(propDef.max)) next = Number(propDef.max);
        if (propDef.nonzero && next === 0) {
          next = propDef.default || 1;
        }
        inp.value = String(next);
        this.store.setInstanceProp(inst.id, propDef.field, next);
      });
      wrap.append(lbl, inp);
      return wrap;
    }

    _renderSerialRow() {
      const profile = this.store.profile;
      const uartKeys =
        profile?.uarts && typeof profile.uarts === "object" ? Object.keys(profile.uarts) : [];
      if (uartKeys.length <= 1) return null;

      const row = document.createElement("div");
      row.className = "wiring-row wiring-serial-row";

      const head = document.createElement("div");
      head.className = "wiring-row-head";
      const lbl = document.createElement("span");
      lbl.className = "wiring-row-label";
      lbl.textContent = "Serial Monitor (UART)";
      head.appendChild(lbl);

      const chips = document.createElement("div");
      chips.className = "wiring-chips";

      const serSel = document.createElement("select");
      serSel.className = "wiring-select";
      serSel.dataset.wiringKey = "serial";
      serSel.setAttribute("aria-label", "Chọn cổng UART hiển thị Serial Monitor");

      const currentSerial = String(this.store.vhal?.wiring?.serial || "").trim();
      const uartOptions = [
        ["", `Tự động (mặc định ${profile.uart || uartKeys[0]})`],
        ...uartKeys.map((u) => [u, u]),
      ];
      for (const [val, text] of uartOptions) {
        const opt = document.createElement("option");
        opt.value = val;
        opt.textContent = text;
        if (currentSerial === val) opt.selected = true;
        serSel.appendChild(opt);
      }
      serSel.addEventListener("change", () => this.store.setSerial(serSel.value));
      chips.appendChild(serSel);

      row.append(head, chips);
      return row;
    }

    _renderBoardLinksSection() {
      const links = this.store.links ? this.store.links() : [];
      const sysErrs = this.store.getSystemErrors ? this.store.getSystemErrors() : [];
      const sysWarns = this.store.getSystemWarnings ? this.store.getSystemWarnings() : [];

      const sec = document.createElement("div");
      sec.className = "wiring-links-section";
      sec.id = "wiring-board-links";

      const hdr = document.createElement("div");
      hdr.className = "wiring-links-header";
      const title = document.createElement("span");
      title.textContent = "Dây giữa các board";
      const cnt = document.createElement("span");
      cnt.className = "link-pill-tag";
      cnt.textContent = `${links.length}/32 dây`;
      hdr.append(title, cnt);
      sec.appendChild(hdr);

      if (sysErrs.length > 0) {
        const eb = document.createElement("div");
        eb.className = "wiring-links-banner is-error";
        eb.textContent = sysErrs.join(" · ");
        sec.appendChild(eb);
      }
      if (sysWarns.length > 0) {
        const wb = document.createElement("div");
        wb.className = "wiring-links-banner is-warn";
        wb.textContent = sysWarns.join(" · ");
        sec.appendChild(wb);
      }

      if (links.length === 0) {
        const empty = document.createElement("div");
        empty.className = "wiring-link-sub";
        empty.textContent = "Chưa có dây nối giữa các board. Click chân trên board A rồi click chân trên board B trong cảnh 3D.";
        sec.appendChild(empty);
        this.container.appendChild(sec);
        return;
      }

      const kindLabel = (lk) => {
        const eff = lk.status?.kind || lk.kind;
        if (eff === "i2c") return "I2C";
        if (eff === "can") return "CAN";
        if (eff === "uart") return "UART";
        if (eff === "gpio") return "GPIO";
        if (eff === "gnd") return "GND";
        if (eff === "power") return "Nguồn";
        if (eff === "signal") return "Tín hiệu";
        return "Dây nối";
      };

      const statusBadgeMeta = (lk) => {
        if (lk.errors && lk.errors.length > 0) return { text: "Lỗi nối", cls: "is-err" };
        const st = lk.status?.state;
        const effKind = lk.status?.kind || lk.kind;
        if (st === "ok") {
          if (effKind === "i2c" && lk.status?.bus) {
            const x = Number(lk.status.bus.xfers) || 0;
            return { text: x > 0 ? `OK · ${x} xfer` : "OK", cls: "is-ok" };
          }
          if (effKind === "can" && lk.status?.bus) {
            const f = Number(lk.status.bus.frames) || 0;
            return { text: f > 0 ? `OK · ${f} khung` : "OK", cls: "is-ok" };
          }
          const b = Number(lk.status?.bytes) || 0;
          return { text: b > 0 ? `OK · ${b} B` : "OK", cls: "is-ok" };
        }
        if (st === "bitrate_mismatch") return { text: "Lệch bitrate", cls: "is-warn" };
        if (st === "baud_mismatch") return { text: "Lệch baud", cls: "is-warn" };
        if (st === "nack") return { text: "NACK", cls: "is-warn" };
        if (st === "timeout") return { text: "Timeout", cls: "is-warn" };
        if (st === "no_ack") return { text: "Thiếu ACK", cls: "is-warn" };
        if (st === "incomplete") return { text: "Thiếu dây", cls: "is-warn" };
        if (st === "conflict") return { text: "Xung đột bus", cls: "is-err" };
        if (st === "no_gnd") return { text: "Thiếu GND", cls: "is-warn" };
        if (st === "idle") return { text: "Đang chờ", cls: "" };
        if (st === "stopped") return { text: "Đã dừng", cls: "" };
        if (lk.warning) {
          if (/canl/i.test(lk.warning)) return { text: "Thiếu CANL", cls: "is-warn" };
          if (/canh/i.test(lk.warning)) return { text: "Thiếu CANH", cls: "is-warn" };
          return { text: "Thiếu GND", cls: "is-warn" };
        }
        return { text: "Sẵn sàng", cls: "" };
      };

      const WARN_STATES_WIRING = new Set([
        "baud_mismatch",
        "bitrate_mismatch",
        "nack",
        "timeout",
        "no_ack",
        "incomplete",
        "no_gnd",
      ]);

      for (const lk of links) {
        const effKind = lk.status?.kind || lk.kind || null;
        const hasErr = Boolean((lk.errors && lk.errors.length > 0) || lk.status?.state === "conflict");
        const hasWarn = !hasErr && Boolean(WARN_STATES_WIRING.has(lk.status?.state) || lk.warning);
        const isSel = this.store.selectedLinkId === lk.id;

        const row = document.createElement("div");
        row.className = `wiring-link-row${isSel ? " is-selected" : ""}${hasErr ? " is-error" : ""}${hasWarn ? " is-warn" : ""}`;
        row.dataset.linkId = lk.id;
        row.addEventListener("click", () => this.store.selectLink?.(lk.id));

        const main = document.createElement("div");
        main.className = "wiring-link-main";

        const fnA = this.store.formatPinFunction
          ? this.store.formatPinFunction(lk.a.node, lk.a.pin, lk.a.part || null, effKind)
          : lk.a.pin;
        const fnB = this.store.formatPinFunction
          ? this.store.formatPinFunction(lk.b.node, lk.b.pin, lk.b.part || null, effKind)
          : lk.b.pin;
        const ep = document.createElement("div");
        ep.className = "wiring-link-endpoints";
        ep.textContent = `${lk.id}: ${lk.a.node} (${fnA}) ↔ ${lk.b.node} (${fnB})`;

        const sub = document.createElement("div");
        sub.className = "wiring-link-sub";
        const kTag = document.createElement("span");
        kTag.className = "link-pill-tag";
        kTag.textContent = kindLabel(lk);
        const sm = statusBadgeMeta(lk);
        const sTag = document.createElement("span");
        sTag.className = `link-pill-tag ${sm.cls}`;
        sTag.textContent = sm.text;
        sub.append(kTag, sTag);

        const detailMsg = lk.error || lk.status?.message || lk.warning || "";
        if (detailMsg) {
          const msgSpan = document.createElement("span");
          msgSpan.textContent = detailMsg;
          sub.appendChild(msgSpan);
        }

        main.append(ep, sub);

        const delBtn = document.createElement("button");
        delBtn.type = "button";
        delBtn.className = "wiring-rm";
        delBtn.textContent = "×";
        delBtn.title = `Xóa dây ${lk.id}`;
        delBtn.addEventListener("click", (e) => {
          e.stopPropagation();
          this.store.removeBoardLink?.(lk.id);
        });

        row.append(main, delBtn);
        sec.appendChild(row);
      }

      this.container.appendChild(sec);
    }

    render(extraErrors = []) {
      this._renderGlobalErrors(extraErrors);
      this._renderPartLibrary();

      if (!this.container) return;
      const profile = this.store.profile;
      const hasPins = Boolean(profile && Array.isArray(profile.pins) && profile.pins.length > 0);
      if (!hasPins) {
        this.container.textContent = "Board này dùng chân cố định (không hỗ trợ bảng đấu dây tùy biến).";
        return;
      }

      this.container.textContent = "";

      const isMulti = Boolean(this.store.isMultiMode?.());
      const activeNid = isMulti ? this.store.getActiveNodeId() : "main";
      if (isMulti) {
        const nodeBar = document.createElement("div");
        nodeBar.className = "wiring-node-bar";
        const lbl = document.createElement("span");
        lbl.textContent = "Đang xem đấu dây của board:";
        const nSel = document.createElement("select");
        nSel.className = "wiring-select";
        nSel.id = "wiring-node-select";
        for (const n of this.store.nodes()) {
          const o = document.createElement("option");
          o.value = n.id;
          o.textContent = `${n.name} (${n.id} · ${n.board})`;
          if (n.id === activeNid) o.selected = true;
          nSel.appendChild(o);
        }
        nSel.addEventListener("change", () => this.store.setActiveNode(nSel.value));
        nodeBar.append(lbl, nSel);
        this.container.appendChild(nodeBar);

        this._renderBoardLinksSection();
      }

      const engine = this.getEngine();
      const unsupportedSet = new Set(
        this.store.getUnsupportedInstances(engine, profile, activeNid).map((x) => x.inst.id)
      );

      // Index issues by slot
      const issuesBySlot = new Map();
      for (const iss of this.store.issues || []) {
        if (iss && iss.slot) {
          if (!issuesBySlot.has(iss.slot)) issuesBySlot.set(iss.slot, []);
          issuesBySlot.get(iss.slot).push(iss);
        }
      }

      const allInstances = this.store.scene.instances || [];
      const instances = isMulti
        ? allInstances.filter((i) => !i.node || i.node === activeNid)
        : allInstances;
      const objects = this.store.getObjects?.() || [];
      if (instances.length === 0 && objects.length === 0) {
        const empty = document.createElement("div");
        empty.className = "wiring-empty-board";
        empty.textContent =
          "Mạch đang trống. Chọn linh kiện từ Thư viện linh kiện ở trên để thêm vào bàn lắp mạch.";
        this.container.appendChild(empty);
      }

      // Phase F3 (§18.4): Render placed Object cards (mounts, board attachment, pivot_* servo animation)
      for (const obj of objects) {
        this.container.appendChild(this._renderObjectRow(obj));
      }

      for (const inst of instances) {
        const part = this.store.getPartDef(inst.type);
        if (!part) continue;

        const isDraft = inst.slot === null || inst.slot === undefined;
        const isSelected = this.store.selectedInstanceId === inst.id;
        const instIssues = inst.slot ? issuesBySlot.get(inst.slot) || [] : [];
        const hasErr = instIssues.some((i) => i.level === "error");
        const isUnsupported = unsupportedSet.has(inst.id);
        const slotDash = inst.slot ? inst.slot.replace(/\./g, "-") : `draft-${inst.id}`;

        const row = document.createElement("div");
        row.className = [
          "wiring-row",
          "wiring-inst-row",
          isDraft ? "is-draft" : "",
          isSelected ? "is-selected" : "",
          hasErr ? "has-issue" : "",
        ]
          .filter(Boolean)
          .join(" ");
        row.dataset.instId = inst.id;
        row.dataset.partType = inst.type;
        if (inst.slot) row.dataset.slot = inst.slot;

        row.addEventListener("click", () => {
          if (this.store.selectedInstanceId !== inst.id) {
            this.store.selectInstance(inst.id);
          }
        });

        // Header: editable name + #id + slot/draft badge + actions
        const head = document.createElement("div");
        head.className = "wiring-row-head";

        const titleWrap = document.createElement("div");
        titleWrap.className = "wiring-inst-title-wrap";

        const nameInp = document.createElement("input");
        nameInp.type = "text";
        nameInp.className = "wiring-inst-name";
        nameInp.maxLength = 40;
        nameInp.value = inst.name || part.name;
        nameInp.setAttribute("aria-label", `Tên linh kiện ${part.name} #${inst.id}`);
        nameInp.addEventListener("change", () => {
          const clean = nameInp.value.trim();
          if (!clean) {
            nameInp.value = inst.name || part.name;
            return;
          }
          this.store.renameInstance(inst.id, clean);
        });
        nameInp.addEventListener("click", (e) => e.stopPropagation());

        const idTag = document.createElement("span");
        idTag.className = "wiring-inst-id";
        idTag.textContent = `#${inst.id}`;

        const slotTag = document.createElement("span");
        slotTag.className = isDraft ? "wiring-slot-badge is-draft" : "wiring-slot-badge";
        slotTag.textContent = isDraft ? "chưa nối" : "đã nối";
        if (!isDraft) slotTag.title = `Kênh nội bộ: ${inst.slot}`;

        titleWrap.append(nameInp, idTag, slotTag);

        if (isUnsupported) {
          const warnTag = document.createElement("span");
          warnTag.className = "wiring-emu-badge";
          warnTag.textContent = "chưa chạy trên Firmware thật";
          titleWrap.appendChild(warnTag);
        }

        const acts = document.createElement("div");
        acts.className = "wiring-inst-actions";

        const isCanPartRow = part.type === "can_xcvr" || part.key === "can";
        const canNeedsFix =
          !isDraft &&
          isCanPartRow &&
          typeof this.store.isValidCanPinPair === "function" &&
          !this.store.isValidCanPinPair(inst, inst.node || null);

        if (isDraft || canNeedsFix) {
          const autoBtn = document.createElement("button");
          autoBtn.type = "button";
          autoBtn.className = "btn btn-xs";
          autoBtn.textContent = "Tự nối tín hiệu";
          autoBtn.title = "Nối chân tín hiệu vào chân trống an toàn (né chân BOOT/strapping, LED/nút có sẵn). VCC/GND chọn riêng.";
          autoBtn.dataset.wiringAction = `autowire-${inst.id}`;
          autoBtn.addEventListener("click", (e) => {
            e.stopPropagation();
            this._autoWireDraft(inst, part);
          });
          acts.appendChild(autoBtn);
        }

        if (window.VhalPartInfo?.[inst.type]) {
          const infoBtn = document.createElement("button");
          infoBtn.type = "button";
          infoBtn.className = "wiring-act-btn part-info-row-btn";
          infoBtn.textContent = "i";
          infoBtn.title = `Thông tin linh kiện ${part.name}`;
          infoBtn.dataset.partInfo = inst.type;
          infoBtn.setAttribute("aria-label", `Thông tin linh kiện ${part.name}`);
          infoBtn.addEventListener("click", (e) => {
            e.stopPropagation();
            window.VhalOpenPartInfo?.(inst.type);
          });
          acts.appendChild(infoBtn);
        }

        const rotBtn = document.createElement("button");
        rotBtn.type = "button";
        rotBtn.className = "wiring-act-btn";
        rotBtn.textContent = "↻";
        rotBtn.title = `Xoay 90° (hiện tại ${inst.rot}°)`;
        rotBtn.addEventListener("click", (e) => {
          e.stopPropagation();
          this.store.rotateInstance(inst.id, 90);
        });

        const dupBtn = document.createElement("button");
        dupBtn.type = "button";
        dupBtn.className = "wiring-act-btn";
        dupBtn.textContent = "⧉";
        dupBtn.title = "Nhân bản linh kiện";
        const curSharedCount = this.store.countInstancesForPart
          ? this.store.countInstancesForPart(part)
          : this.store.countInstancesOfType(inst.type);
        const curSharedMax = this.store.getEffectivePartMax
          ? this.store.getEffectivePartMax(part)
          : Number(part.max ?? 1);
        dupBtn.disabled = curSharedCount >= curSharedMax;
        dupBtn.addEventListener("click", (e) => {
          e.stopPropagation();
          this.store.duplicateInstance(inst.id);
        });

        const rmBtn = document.createElement("button");
        rmBtn.type = "button";
        rmBtn.className = "wiring-rm";
        rmBtn.textContent = "×";
        rmBtn.title = `Xóa ${inst.name}`;
        rmBtn.dataset.wiringAction = `rm-${slotDash}`;
        rmBtn.dataset.removeInstId = inst.id;
        rmBtn.addEventListener("click", (e) => {
          e.stopPropagation();
          this.store.removeInstance(inst.id);
        });

        acts.append(rotBtn, dupBtn, rmBtn);
        head.append(titleWrap, acts);

        // Controls body: signal pins + props
        const body = document.createElement("div");
        body.className = "wiring-chips";

        const sigPins = (part.pins || []).filter(
          (p) => !p.power && !p.probe && !p.ext_pin && !p.visual_only && !p.link && !this.store.isExternalBusPin?.(p)
        );
        if (part.shape === "i2c" && profile.i2c_buses && Object.keys(profile.i2c_buses).length > 0) {
          // STM32 I2C: bus selector (selecting bus sets shared SDA/SCL for all I2C parts)
          const i2cPins = this.store.getI2cPinsFromWiring();
          const curBus = !isDraft
            ? i2cPins.bus || this.store.findI2cBusForPins(i2cPins.sda, i2cPins.scl) || ""
            : this.store.findI2cBusForPins(inst.draft?.sda, inst.draft?.scl) || "";

          const busWrap = document.createElement("span");
          busWrap.className = "wiring-subpair";
          const busLbl = document.createElement("span");
          busLbl.className = "wiring-chip-tag";
          busLbl.textContent = "I2C Bus";
          const busSel = document.createElement("select");
          busSel.className = "wiring-select";
          busSel.dataset.instId = inst.id;
          busSel.dataset.pinRole = "bus";
          busSel.setAttribute("aria-label", `${inst.name} I2C Bus`);

          const emptyOpt = document.createElement("option");
          emptyOpt.value = "";
          emptyOpt.textContent = "— Chưa nối —";
          busSel.appendChild(emptyOpt);

          for (const [bName, pair] of Object.entries(profile.i2c_buses)) {
            const opt = document.createElement("option");
            opt.value = bName;
            opt.textContent = `${bName} (SCL ${pair[0]} / SDA ${pair[1]})`;
            if (curBus === bName) opt.selected = true;
            busSel.appendChild(opt);
          }

          const busIssues = instIssues.filter((i) => i.role === "sda" || i.role === "scl" || i.role === "bus");
          if (busIssues.some((i) => i.level === "error")) busSel.classList.add("is-error");

          busSel.addEventListener("change", () => {
            if (!busSel.value) {
              this.store.setInstancePin(inst.id, "sda", "");
            } else {
              this.store.setI2cBus(busSel.value, inst.id);
            }
          });

          busWrap.append(busLbl, busSel);
          body.appendChild(busWrap);

          for (const iss of busIssues) {
            const msg = document.createElement("span");
            msg.className = `wiring-inline-issue is-${iss.level || "error"}`;
            msg.textContent = iss.message;
            body.appendChild(msg);
          }

          // Optional non-bus MCU signal pins on I2C modules (e.g. MCP23017 INTA/INTB, §34.2)
          for (const pinDef of sigPins.filter((p) => !p.bus)) {
            const curPin = this.store.getInstancePinValue(inst, pinDef.role);
            const pinIssues = instIssues.filter((i) => i.role === pinDef.role);
            const pair = document.createElement("span");
            pair.className = "wiring-subpair";
            const tag = document.createElement("span");
            tag.className = "wiring-chip-tag";
            tag.textContent = pinDef.label || pinDef.role.toUpperCase();
            const sel = this._makePinSelect(inst, pinDef, curPin, pinIssues);
            pair.append(tag, sel);
            const curPinInfo = curPin ? (profile.pins || []).find((x) => x.name === curPin) : null;
            if (curPinInfo?.onboard) {
              const ob = document.createElement("span");
              ob.className = "wiring-onboard-badge";
              ob.dataset.onboardPin = curPinInfo.name;
              ob.textContent = `trên board có ${curPinInfo.onboard}`;
              pair.appendChild(ob);
            }
            for (const iss of pinIssues) {
              const msg = document.createElement("span");
              msg.className = `wiring-inline-issue is-${iss.level || "error"}`;
              msg.textContent = iss.message;
              pair.appendChild(msg);
            }
            body.appendChild(pair);
          }
        } else {
          for (const pinDef of sigPins) {
            const curPin = this.store.getInstancePinValue(inst, pinDef.role);
            const pinIssues = instIssues.filter(
              (i) => i.role === pinDef.role || (part.shape === "spi" && pinDef.bus && i.code === "spi_bus_mismatch")
            );

            const pair = document.createElement("span");
            pair.className = "wiring-subpair";
            const tag = document.createElement("span");
            tag.className = "wiring-chip-tag";
            tag.textContent = pinDef.label || pinDef.role.toUpperCase();

            const sel = this._makePinSelect(inst, pinDef, curPin, pinIssues);
            pair.append(tag, sel);
            const curPinInfo = curPin ? (profile.pins || []).find((x) => x.name === curPin) : null;
            if (curPinInfo?.onboard) {
              const ob = document.createElement("span");
              ob.className = "wiring-onboard-badge";
              ob.dataset.onboardPin = curPinInfo.name;
              ob.textContent = `trên board có ${curPinInfo.onboard}`;
              pair.appendChild(ob);
            }

            for (const iss of pinIssues) {
              const msg = document.createElement("span");
              msg.className = `wiring-inline-issue is-${iss.level || "error"}`;
              msg.textContent = iss.message;
              pair.appendChild(msg);
            }
            body.appendChild(pair);
          }
        }

        // Dynamic props from catalog
        for (const propDef of part.props || []) {
          body.appendChild(this._makePropControl(inst, part, propDef));
        }

        // Phase F3 (§18.4): Mount selector / detach button when objects exist
        if (objects.length > 0 || inst.attach) {
          body.appendChild(this._makeMountSelectPair({ kind: "inst", instId: inst.id }, inst.attach, inst.name));
        }

        row.append(head, body);

        // Shared I2C / SPI bus warning note (§16.3, §42.3)
        if (part.shape === "i2c") {
          const i2cNote = document.createElement("div");
          i2cNote.className = "wiring-i2c-note";
          i2cNote.textContent = "Bus I2C dùng chung: đổi SDA/SCL áp dụng cho mọi thiết bị I2C.";
          row.appendChild(i2cNote);
        } else if (part.shape === "spi") {
          const spiNote = document.createElement("div");
          spiNote.className = "wiring-i2c-note";
          spiNote.textContent = "Bus SPI dùng chung: đổi CLK (SCK) / DIN (MOSI) / DOUT (MISO) áp dụng cho mọi thiết bị SPI; mỗi thiết bị dùng chân CS riêng.";
          row.appendChild(spiNote);
        }

        // Row-level issues without specific role
        const rowIssues = instIssues.filter((i) => !i.role);
        for (const iss of rowIssues) {
          const el = document.createElement("div");
          el.className = `wiring-inline-issue is-${iss.level || "error"}`;
          el.textContent = iss.message;
          row.appendChild(el);
        }

        this.container.appendChild(row);
      }

      const serRow = this._renderSerialRow();
      if (serRow) this.container.appendChild(serRow);
    }

    _getAvailableMountsForObject(obj) {
      const meta = this.store.getObjectModelMeta?.(obj.model);
      if (Array.isArray(meta?.mounts) && meta.mounts.length > 0) {
        return meta.mounts.map((m) => m.name);
      }
      if (obj.model === "feeder") {
        return ["mount_board", "mount_servo", "mount_scale_A", "mount_scale_B", "mount_lcd", "mount_pump"];
      }
      return [];
    }

    _getAvailablePivotsForObject(obj) {
      const meta = this.store.getObjectModelMeta?.(obj.model);
      if (Array.isArray(meta?.pivots) && meta.pivots.length > 0) {
        return meta.pivots;
      }
      const out = [];
      if (obj.model === "feeder") {
        out.push({ name: "pivot_door", minDeg: -90, maxDeg: 0 });
      }
      for (const k of Object.keys(obj.anim || {})) {
        if (!out.some((p) => p.name.toLowerCase() === k.toLowerCase())) {
          out.push({ name: k, minDeg: -90, maxDeg: 0 });
        }
      }
      return out;
    }

    _makeMountSelectPair(target, currentAttach, labelName) {
      const wrap = document.createElement("span");
      wrap.className = "wiring-subpair";
      const tag = document.createElement("span");
      tag.className = "wiring-chip-tag";
      tag.textContent = target?.kind === "board" ? "📌 Gắn Board" : "📌 Gắn";

      const sel = document.createElement("select");
      sel.className = "wiring-select";
      const isBoard = target?.kind === "board";
      const isObj = target?.kind === "object";
      const targetKey = this.store._targetKey(target);
      sel.dataset.mountTarget = isBoard ? "board" : isObj ? `obj:${target.objId}` : target.instId;
      sel.setAttribute("aria-label", `Điểm gắn cho ${labelName}`);

      const optNone = document.createElement("option");
      optNone.value = "";
      optNone.textContent = "— Mặt bàn —";
      sel.appendChild(optNone);

      for (const obj of this.store.getObjects?.() || []) {
        if (isObj && obj.id === target.objId) continue;
        if (!this.store.canAttachHierarchy(targetKey, `obj:${obj.id}`).ok) continue;

        // 1. Named mount_* points (for .glb objects like feeder; keep `${obj.id}::${mName}` value format for F3 compat)
        for (const mName of this._getAvailableMountsForObject(obj)) {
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

        // 2. Free-form surface attachment (center of top +Y face, §19.5)
        const optSurf = document.createElement("option");
        optSurf.value = `surface::${obj.id}`;
        const isSurfHere = Boolean(currentAttach?.object === obj.id && Array.isArray(currentAttach?.at));
        optSurf.textContent = isSurfHere
          ? `${obj.name} · mặt (${Math.round(currentAttach.at[0])},${Math.round(currentAttach.at[1])},${Math.round(currentAttach.at[2])})`
          : `${obj.name} · mặt +Y`;
        if (isSurfHere) optSurf.selected = true;
        sel.appendChild(optSurf);
      }

      // 3. Servo horn attachment (only for objects, §19.3)
      if (isObj) {
        const servos = (this.store.scene.instances || []).filter((i) => i.type === "servo");
        for (const srv of servos) {
          if (!this.store.canAttachHierarchy(targetKey, `inst:${srv.id}`).ok) continue;
          const optHorn = document.createElement("option");
          optHorn.value = `horn::${srv.id}`;
          optHorn.textContent = `⚙ Trục servo ${srv.name} (horn)`;
          if (currentAttach?.inst === srv.id && currentAttach?.mount === "horn") {
            optHorn.selected = true;
          }
          sel.appendChild(optHorn);
        }
      }

      sel.addEventListener("change", (e) => {
        e.stopPropagation();
        if (!sel.value) {
          const wp = window.__vhalScene3d?._instance?.getWorldTablePos?.(target) || null;
          this.store.detachFromMount(target, wp);
          return;
        }
        const parts = sel.value.split("::");
        let res = { ok: false, error: "Không hợp lệ" };
        if (parts[0] === "surface") {
          const parentObj = this.store.getObject(parts[1]);
          const fp = parentObj ? this.store.getObjectFootprintSize(parentObj) : [100, 5, 100];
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
        if (!res.ok) {
          window.__vhalScene3d?._instance?.showToast?.(res.error, "error");
          this.render();
        }
      });

      wrap.append(tag, sel);
      if (currentAttach) {
        const detBtn = document.createElement("button");
        detBtn.type = "button";
        detBtn.className = "btn btn-xs";
        detBtn.textContent = "Gỡ";
        detBtn.title = "Gỡ (giữ nguyên vị trí thế giới)";
        detBtn.dataset.detachTarget = isBoard ? "board" : isObj ? `obj:${target.objId}` : target.instId;
        detBtn.addEventListener("click", (e) => {
          e.stopPropagation();
          const wp = window.__vhalScene3d?._instance?.getWorldTablePos?.(target) || null;
          this.store.detachFromMount(target, wp);
        });
        wrap.appendChild(detBtn);
      }
      return wrap;
    }

    _renderObjectRow(obj) {
      const isSelected = this.store.selectedObjectId === obj.id;
      const isPrim = Boolean(obj.prim && typeof obj.prim === "object");
      const isVisual = isPrim && obj.prim.type === "visual";
      const row = document.createElement("div");
      row.className = `wiring-row wiring-object-row${isSelected ? " is-selected" : ""}${isVisual ? " is-visual-row" : ""}`;
      row.dataset.objectId = obj.id;
      if (obj.model) row.dataset.objectModel = obj.model;
      if (isPrim) row.dataset.primType = obj.prim.type;
      if (isVisual) row.dataset.visualRef = obj.prim.ref;

      row.addEventListener("click", () => {
        if (this.store.selectedObjectId !== obj.id) {
          this.store.selectObject(obj.id);
        }
      });

      const head = document.createElement("div");
      head.className = "wiring-row-head";

      const titleWrap = document.createElement("div");
      titleWrap.className = "wiring-inst-title-wrap";

      const nameInp = document.createElement("input");
      nameInp.type = "text";
      nameInp.className = "wiring-inst-name";
      nameInp.maxLength = 40;
      nameInp.value = obj.name || obj.model || obj.prim?.ref || "Vật liệu";
      nameInp.setAttribute("aria-label", `Tên vật thể #${obj.id}`);
      nameInp.addEventListener("change", () => {
        const clean = nameInp.value.trim();
        if (!clean) {
          nameInp.value = obj.name || obj.model || "Vật thể";
          return;
        }
        this.store.renameObject(obj.id, clean);
      });
      nameInp.addEventListener("click", (e) => e.stopPropagation());

      const idTag = document.createElement("span");
      idTag.className = "wiring-inst-id";
      idTag.textContent = `#${obj.id}`;

      const kindTag = document.createElement("span");
      kindTag.className = isVisual ? "wiring-visual-badge" : "wiring-slot-badge";
      kindTag.textContent = isVisual
        ? `chưa mô phỏng · ${obj.prim.ref}`
        : isPrim
        ? `📐 ${obj.prim.type}`
        : `📦 ${obj.model}`;

      titleWrap.append(nameInp, idTag, kindTag);

      const acts = document.createElement("div");
      acts.className = "wiring-inst-actions";

      if (isPrim) {
        const isStanding = Math.abs((Number(obj.tilt) || 0) % 180) === 90;
        const tiltBtn = document.createElement("button");
        tiltBtn.type = "button";
        tiltBtn.className = "btn btn-xs";
        tiltBtn.dataset.tiltToggle = obj.id;
        tiltBtn.textContent = isStanding ? "Nằm" : "Dựng đứng";
        tiltBtn.title = isStanding ? "Đặt nằm (tilt = 0°)" : "Dựng đứng 90° (tilt = 90°)";
        tiltBtn.addEventListener("click", (e) => {
          e.stopPropagation();
          this.store.setObjectTilt(obj.id, isStanding ? 0 : 90);
        });
        acts.appendChild(tiltBtn);
      }

      const rotBtn = document.createElement("button");
      rotBtn.type = "button";
      rotBtn.className = "wiring-act-btn";
      rotBtn.textContent = "↻";
      rotBtn.title = `Xoay vật thể 90° (hiện tại ${obj.rot || 0}°)`;
      rotBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        this.store.rotateObject(obj.id, 90);
      });

      const dupBtn = document.createElement("button");
      dupBtn.type = "button";
      dupBtn.className = "wiring-act-btn";
      dupBtn.textContent = "⧉";
      dupBtn.title = "Nhân bản vật thể";
      dupBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        this.store.duplicateObject(obj.id);
      });

      const rmBtn = document.createElement("button");
      rmBtn.type = "button";
      rmBtn.className = "wiring-rm";
      rmBtn.textContent = "×";
      rmBtn.title = `Xóa vật thể ${obj.name} (gỡ và giữ nguyên linh kiện)`;
      rmBtn.dataset.removeObjectId = obj.id;
      rmBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        const sc = window.__vhalScene3d?._instance;
        this.store.removeObject(obj.id, sc ? (t) => sc.getWorldTablePos(t) : null);
      });

      acts.append(rotBtn, dupBtn, rmBtn);
      head.append(titleWrap, acts);

      const body = document.createElement("div");
      body.className = "wiring-chips";

      // Phase F4 (§19.5): Material / Prim property controls (size, thick, material, color)
      if (isPrim && !isVisual) {
        const p = obj.prim;
        const makeDimInput = (label, val, min, max, onChange) => {
          const sp = document.createElement("span");
          sp.className = "wiring-subpair";
          const lb = document.createElement("span");
          lb.className = "wiring-chip-tag";
          lb.textContent = label;
          const inp = document.createElement("input");
          inp.type = "number";
          inp.className = "wiring-dim-input";
          inp.min = String(min);
          inp.max = String(max);
          inp.step = "1";
          inp.value = String(val);
          inp.addEventListener("click", (e) => e.stopPropagation());
          inp.addEventListener("change", (e) => {
            e.stopPropagation();
            const n = Number(inp.value);
            if (Number.isFinite(n) && n >= min && n <= max) onChange(n);
            else inp.value = String(val);
          });
          sp.append(lb, inp);
          return sp;
        };

        if (p.type === "panel" || p.type === "bar") {
          body.appendChild(
            makeDimInput("Rộng", p.size[0], 5, 2000, (v) =>
              this.store.updateObjectPrim(obj.id, { size: [v, p.size[1]] })
            )
          );
          body.appendChild(
            makeDimInput("Dài", p.size[1], 5, 2000, (v) =>
              this.store.updateObjectPrim(obj.id, { size: [p.size[0], v] })
            )
          );
          body.appendChild(
            makeDimInput("Dày", p.thick ?? 5, 1, 200, (v) =>
              this.store.updateObjectPrim(obj.id, { thick: v })
            )
          );
        } else if (p.type === "block") {
          body.appendChild(
            makeDimInput("Rộng", p.size[0], 5, 2000, (v) =>
              this.store.updateObjectPrim(obj.id, { size: [v, p.size[1], p.size[2]] })
            )
          );
          body.appendChild(
            makeDimInput("Cao", p.size[1], 5, 2000, (v) =>
              this.store.updateObjectPrim(obj.id, { size: [p.size[0], v, p.size[2]] })
            )
          );
          body.appendChild(
            makeDimInput("Sâu", p.size[2], 5, 2000, (v) =>
              this.store.updateObjectPrim(obj.id, { size: [p.size[0], p.size[1], v] })
            )
          );
        }

        // Material selector
        const matPair = document.createElement("span");
        matPair.className = "wiring-subpair";
        const matLbl = document.createElement("span");
        matLbl.className = "wiring-chip-tag";
        matLbl.textContent = "Chất liệu";
        const matSel = document.createElement("select");
        matSel.className = "wiring-select";
        for (const [mv, mText] of [
          ["foam", "Fomex"],
          ["mdf", "Gỗ MDF"],
          ["acrylic", "Mica"],
          ["plastic", "Nhựa"],
        ]) {
          const opt = document.createElement("option");
          opt.value = mv;
          opt.textContent = mText;
          if ((p.material || "foam") === mv) opt.selected = true;
          matSel.appendChild(opt);
        }
        matSel.addEventListener("click", (e) => e.stopPropagation());
        matSel.addEventListener("change", (e) => {
          e.stopPropagation();
          this.store.updateObjectPrim(obj.id, { material: matSel.value });
        });
        matPair.append(matLbl, matSel);
        body.appendChild(matPair);

        // Color picker
        const colPair = document.createElement("span");
        colPair.className = "wiring-subpair";
        const colLbl = document.createElement("span");
        colLbl.className = "wiring-chip-tag";
        colLbl.textContent = "Màu";
        const colInp = document.createElement("input");
        colInp.type = "color";
        colInp.className = "wiring-color-input";
        colInp.value = /^#[0-9a-f]{6}$/i.test(p.color || "") ? p.color : "#f6f7f9";
        colInp.addEventListener("click", (e) => e.stopPropagation());
        colInp.addEventListener("change", (e) => {
          e.stopPropagation();
          this.store.updateObjectPrim(obj.id, { color: colInp.value });
        });
        colPair.append(colLbl, colInp);
        body.appendChild(colPair);
      }

      // Object-to-object / servo-horn attachment control (§19.3)
      if ((this.store.getObjects?.() || []).length > 1 || (this.store.scene.instances || []).some((i) => i.type === "servo") || obj.attach) {
        body.appendChild(this._makeMountSelectPair({ kind: "object", objId: obj.id }, obj.attach, obj.name));
      }

      // Board attachment control (show on first object card so user can always attach board from table)
      if ((this.store.getObjects?.() || [])[0]?.id === obj.id) {
        body.appendChild(this._makeMountSelectPair({ kind: "board" }, this.store.scene.board?.attach, "Board"));
      }

      // Pivot animation controls (§18.4 & §18.5 — only for .glb objects with pivots)
      const pivots = isPrim ? [] : this._getAvailablePivotsForObject(obj);
      const servos = (this.store.scene.instances || []).filter((i) => i.type === "servo");
      for (const piv of pivots) {
        const curFollow = obj.anim?.[piv.name]?.follow || null;
        const defaultMap = [
          [1000, Number.isFinite(piv.maxDeg) ? piv.maxDeg : 0],
          [2000, Number.isFinite(piv.minDeg) ? piv.minDeg : -90],
        ];
        const curMap = Array.isArray(curFollow?.map) && curFollow.map.length >= 2 ? curFollow.map : defaultMap;

        const pivWrap = document.createElement("span");
        pivWrap.className = "wiring-subpair";

        const pivLbl = document.createElement("span");
        pivLbl.className = "wiring-chip-tag";
        pivLbl.textContent = `⚙ ${piv.name.replace(/^pivot_/i, "")}`;

        const srvSel = document.createElement("select");
        srvSel.className = "wiring-select";
        srvSel.dataset.objectId = obj.id;
        srvSel.dataset.pivotName = piv.name;
        srvSel.setAttribute("aria-label", `Chọn servo điều khiển ${piv.name}`);

        const optNoSrv = document.createElement("option");
        optNoSrv.value = "";
        optNoSrv.textContent = "— Không theo servo —";
        srvSel.appendChild(optNoSrv);

        for (const sInst of servos) {
          const opt = document.createElement("option");
          opt.value = sInst.id;
          opt.textContent = `${sInst.name} (#${sInst.id})`;
          if (curFollow?.inst === sInst.id) opt.selected = true;
          srvSel.appendChild(opt);
        }

        const mapInp = document.createElement("input");
        mapInp.type = "text";
        mapInp.className = "wiring-num";
        mapInp.style.width = "140px";
        mapInp.value = JSON.stringify(curMap);
        mapInp.title = "Bảng ánh xạ [[µs, độ], ...] (VD [[1000,0],[2000,-90]])";
        mapInp.dataset.pivotMapInput = `${obj.id}:${piv.name}`;
        mapInp.addEventListener("click", (e) => e.stopPropagation());

        const applyAnim = () => {
          if (!srvSel.value) {
            this.store.setObjectAnim(obj.id, piv.name, null);
            return;
          }
          let parsedMap = defaultMap;
          try {
            parsedMap = JSON.parse(mapInp.value);
          } catch (_err) {
            mapInp.value = JSON.stringify(curMap);
            return;
          }
          const res = this.store.setObjectAnim(obj.id, piv.name, { inst: srvSel.value, map: parsedMap });
          if (!res.ok) {
            window.__vhalScene3d?._instance?.showToast?.(res.error, "error");
            mapInp.value = JSON.stringify(curMap);
          }
        };

        srvSel.addEventListener("change", (e) => {
          e.stopPropagation();
          applyAnim();
        });
        mapInp.addEventListener("change", (e) => {
          e.stopPropagation();
          applyAnim();
        });

        pivWrap.append(pivLbl, srvSel, mapInp);
        body.appendChild(pivWrap);
      }

      row.append(head, body);
      return row;
    }
  }

  window.WiringEditor = WiringEditor;
})();
