(() => {
  "use strict";

  /*
   * Các bài lab chính thức được tải động từ GET /api/examples (đọc từ c-runtime/examples/*.c).
   * FALLBACK_EXAMPLES dưới đây chỉ dùng làm mẫu dự phòng gọn nhẹ khi mở trực tiếp qua
   * giao thức file:// hoặc chạy Demo Mode (?mock=1) mà không bật Python bridge.
   */
  const FALLBACK_EXAMPLES = [
    {
      name: "demo_sandbox.c (offline fallback)",
      code: `/*
 * demo_sandbox.c — Mẫu dự phòng khi chạy offline (không có bridge).
 * Khi chạy server thật, danh sách bài lab được nạp từ c-runtime/examples/*.c:
 *   - 01_blink_button.c : BTN0 đảo LED0, giữ BTN1 bật LED2, LED1 heartbeat
 *   - 02_traffic_fsm.c  : FSM đèn giao thông LED0..LED3 + nút xin qua đường
 *   - 03_oled_adc_uart.c: ADC0 -> OLED 128x64, ADC1 -> PWM LED0, lệnh UART
 */
#include <stdio.h>
#include "vhal.h"

int main(void)
{
    uint8_t led0 = 0, prev_btn0 = 0;
    vhal_init();
    vhal_uart_print("VHAL Sandbox ready! Press BTN0 or type 'help'.\\n");

    for (;;) {
        uint8_t btn0 = vhal_button_read(0);
        if (btn0 && !prev_btn0) {
            led0 = (uint8_t)!led0;
            vhal_gpio_write(0, led0);
            vhal_uart_print(led0 ? "LED0 ON\\n" : "LED0 OFF\\n");
        }
        prev_btn0 = btn0;

        vhal_gpio_write(2, vhal_button_read(1));
        vhal_pwm_write(0, (uint8_t)(vhal_adc_read(1) >> 4));
        vhal_delay_ms(10);
    }
}
`,
    },
  ];

  // Compact 5x7 column-major bitmap font (5 bytes/char, bit 0 = top row) for Demo Mode OLED rendering
  const FONT_5X7 = {
    " ": [0x00, 0x00, 0x00, 0x00, 0x00],
    "!": [0x00, 0x00, 0x5f, 0x00, 0x00],
    "%": [0x23, 0x13, 0x08, 0x64, 0x62],
    "(": [0x00, 0x1c, 0x22, 0x41, 0x00],
    ")": [0x00, 0x41, 0x22, 0x1c, 0x00],
    "+": [0x08, 0x08, 0x3e, 0x08, 0x08],
    ",": [0x00, 0x50, 0x30, 0x00, 0x00],
    "-": [0x08, 0x08, 0x08, 0x08, 0x08],
    ".": [0x00, 0x60, 0x60, 0x00, 0x00],
    "/": [0x20, 0x10, 0x08, 0x04, 0x02],
    "0": [0x3e, 0x51, 0x49, 0x45, 0x3e],
    "1": [0x00, 0x42, 0x7f, 0x40, 0x00],
    "2": [0x42, 0x61, 0x51, 0x49, 0x46],
    "3": [0x21, 0x41, 0x45, 0x4b, 0x31],
    "4": [0x18, 0x14, 0x12, 0x7f, 0x10],
    "5": [0x27, 0x45, 0x45, 0x45, 0x39],
    "6": [0x3c, 0x4a, 0x49, 0x49, 0x30],
    "7": [0x01, 0x71, 0x09, 0x05, 0x03],
    "8": [0x36, 0x49, 0x49, 0x49, 0x36],
    "9": [0x06, 0x49, 0x49, 0x29, 0x1e],
    ":": [0x00, 0x36, 0x36, 0x00, 0x00],
    "=": [0x14, 0x14, 0x14, 0x14, 0x14],
    "?": [0x02, 0x01, 0x51, 0x09, 0x06],
    A: [0x7e, 0x11, 0x11, 0x11, 0x7e],
    B: [0x7f, 0x49, 0x49, 0x49, 0x36],
    C: [0x3e, 0x41, 0x41, 0x41, 0x22],
    D: [0x7f, 0x41, 0x41, 0x22, 0x1c],
    E: [0x7f, 0x49, 0x49, 0x49, 0x41],
    F: [0x7f, 0x09, 0x09, 0x09, 0x01],
    G: [0x3e, 0x41, 0x49, 0x49, 0x7a],
    H: [0x7f, 0x08, 0x08, 0x08, 0x7f],
    I: [0x00, 0x41, 0x7f, 0x41, 0x00],
    J: [0x20, 0x40, 0x41, 0x3f, 0x01],
    K: [0x7f, 0x08, 0x14, 0x22, 0x41],
    L: [0x7f, 0x40, 0x40, 0x40, 0x40],
    M: [0x7f, 0x02, 0x0c, 0x02, 0x7f],
    N: [0x7f, 0x04, 0x08, 0x10, 0x7f],
    O: [0x3e, 0x41, 0x41, 0x41, 0x3e],
    P: [0x7f, 0x09, 0x09, 0x09, 0x06],
    Q: [0x3e, 0x41, 0x51, 0x21, 0x5e],
    R: [0x7f, 0x09, 0x19, 0x29, 0x46],
    S: [0x46, 0x49, 0x49, 0x49, 0x31],
    T: [0x01, 0x01, 0x7f, 0x01, 0x01],
    U: [0x3f, 0x40, 0x40, 0x40, 0x3f],
    V: [0x1f, 0x20, 0x40, 0x20, 0x1f],
    W: [0x3f, 0x40, 0x38, 0x40, 0x3f],
    X: [0x63, 0x14, 0x08, 0x14, 0x63],
    Y: [0x07, 0x08, 0x70, 0x08, 0x07],
    Z: [0x61, 0x51, 0x49, 0x45, 0x43],
    _: [0x40, 0x40, 0x40, 0x40, 0x40],
  };

  function countNewlines(str) {
    let count = 0;
    for (let i = 0; i < str.length; i++) {
      if (str.charCodeAt(i) === 10) count++;
    }
    return count;
  }

  const SEG7_DIGITS = {
    " ": 0x00,
    "-": 0x40,
    "0": 0x3f,
    "1": 0x06,
    "2": 0x5b,
    "3": 0x4f,
    "4": 0x66,
    "5": 0x6d,
    "6": 0x7d,
    "7": 0x07,
    "8": 0x7f,
    "9": 0x6f,
  };

  function encodeTempSeg7(tempMc) {
    const tenths = Math.round(tempMc / 100);
    const neg = tenths < 0;
    const abs = Math.abs(tenths);
    const intPart = Math.floor(abs / 10);
    const decPart = abs % 10;
    const str = `${neg ? "-" : ""}${intPart}`.padStart(3, " ") + String(decPart);
    const chars = str.slice(-4);
    let hex = "";
    for (let i = 0; i < 4; i++) {
      let code = SEG7_DIGITS[chars[i]] ?? 0x00;
      if (i === 2) code |= 0x80; // decimal point after digit 2 -> "XX.X"
      hex += code.toString(16).padStart(2, "0");
    }
    return hex;
  }

  /* ===================================================================== */
  /* Demo Mode Offline Simulator (khớp hành vi bài lab 01 & 03 + Phase C)  */
  /* ===================================================================== */
  class DemoSimulator {
    constructor(onEvent) {
      this.onEvent = onEvent;
      this.active = false;
      this.timerId = null;
      this.beatState = 0;
      this.led1ManualOverride = false;
      this.led0State = 0;
      this.pressCount = 0;
      this.hold = false;
      this.footer = "UART: help";
      this.adc = [0, 0];
      this.tempMc = 25000;
    }

    start(initialAdc, initialTempMc = 25000) {
      this.stop();
      this.active = true;
      this.beatState = 0;
      this.led1ManualOverride = false;
      this.led0State = 0;
      this.pressCount = 0;
      this.hold = false;
      this.footer = "UART: help";
      this.adc = [...initialAdc];
      this.tempMc = Number.isFinite(initialTempMc) ? initialTempMc : 25000;

      this.onEvent({ type: "ready", ts: 0 });
      this.onEvent({
        type: "status",
        state: "running",
        message: "Demo Mode đang chạy (mô phỏng offline LED, OLED, 7-seg, Buzzer, LM75).",
      });
      this.onEvent({
        type: "uart_tx",
        text: "Demo ready: BTN0 = toggle LED0, giu BTN1 = LED2, LED1 = heartbeat, ADC0 = OLED, ADC1 = PWM LED0, Temp > 30C = Buzzer.\n",
      });
      if (this.adc[1] > 0) {
        this.onEvent({ type: "pwm", pin: 0, duty: this.adc[1] >> 4 });
      } else {
        this.onEvent({ type: "gpio", pin: 0, val: 0 });
      }
      this._emitTempOutputs();
      this._renderOled();

      this.timerId = setInterval(() => {
        if (!this.active || this.led1ManualOverride) return;
        this.beatState = this.beatState ? 0 : 1;
        this.onEvent({ type: "gpio", pin: 1, val: this.beatState });
      }, 500);
    }

    _emitTempOutputs() {
      this.onEvent({ type: "seg7", data: encodeTempSeg7(this.tempMc), on: 1 });
      this.onEvent({ type: "tone", freq: this.tempMc > 30000 ? 2000 : 0 });
    }

    stop() {
      if (this.timerId !== null) {
        clearInterval(this.timerId);
        this.timerId = null;
      }
      if (this.active) {
        this.active = false;
        this.onEvent({ type: "status", state: "stopped", message: "Demo Mode đã dừng." });
      }
    }

    handleClientEvent(payload) {
      if (!this.active) return;

      if (payload.type === "btn") {
        const { id, state } = payload;
        if (id === 0 && state === 1) {
          // Khớp 01_blink_button.c: BTN0 đảo LED0
          this.led0State = this.led0State ? 0 : 1;
          this.pressCount += 1;
          this.onEvent({ type: "gpio", pin: 0, val: this.led0State });
          this.onEvent({
            type: "uart_tx",
            text: `BTN0 press #${this.pressCount} -> LED0 ${this.led0State ? "ON" : "OFF"}\n`,
          });
        } else if (id === 1) {
          // Khớp 01_blink_button.c: giữ BTN1 bật LED2
          this.onEvent({ type: "gpio", pin: 2, val: state });
          this.onEvent({
            type: "uart_tx",
            text: state ? "BTN1 held -> LED2 ON\n" : "BTN1 released -> LED2 OFF\n",
          });
        } else if (id === 2 || id === 3) {
          this.onEvent({ type: "gpio", pin: id + 1, val: state });
        }
      } else if (payload.type === "adc") {
        const { ch, val } = payload;
        this.adc[ch] = val;
        if (ch === 1) {
          // Khớp 03_oled_adc_uart.c: ADC1 điều khiển PWM LED0
          this.onEvent({ type: "pwm", pin: 0, duty: val >> 4 });
        }
        if (!this.hold) {
          this._renderOled();
        }
      } else if (payload.type === "temp") {
        this.tempMc = Number(payload.val) || 0;
        this._emitTempOutputs();
      } else if (payload.type === "uart_rx") {
        this._handleUartCommand(String(payload.text || "").trim());
      }
    }

    _handleUartCommand(cmd) {
      if (!cmd) return;
      if (cmd === "help") {
        this.onEvent({
          type: "uart_tx",
          text: "commands: help | status | hold | run | led on | led off | msg <text>\n",
        });
      } else if (cmd === "status") {
        this.onEvent({
          type: "uart_tx",
          text: `ADC0=${this.adc[0]} ADC1=${this.adc[1]} mode=${this.hold ? "HOLD" : "RUN"}\n`,
        });
      } else if (cmd === "hold") {
        this.hold = true;
        this.onEvent({ type: "uart_tx", text: "OK display frozen\n" });
        this._renderOled();
      } else if (cmd === "run") {
        this.hold = false;
        this.onEvent({ type: "uart_tx", text: "OK display running\n" });
        this._renderOled();
      } else if (cmd === "led on") {
        // Khớp 03_oled_adc_uart.c: led on bật LED1
        this.led1ManualOverride = true;
        this.onEvent({ type: "gpio", pin: 1, val: 1 });
        this.onEvent({ type: "uart_tx", text: "OK LED1 ON\n" });
      } else if (cmd === "led off") {
        // Khớp 03_oled_adc_uart.c: led off tắt LED1
        this.led1ManualOverride = true;
        this.onEvent({ type: "gpio", pin: 1, val: 0 });
        this.onEvent({ type: "uart_tx", text: "OK LED1 OFF\n" });
      } else if (cmd.startsWith("msg ")) {
        this.footer = cmd.slice(4).slice(0, 21);
        this.hold = false;
        this.onEvent({ type: "uart_tx", text: "OK message shown\n" });
        this._renderOled();
      } else {
        this.onEvent({ type: "uart_tx", text: `ERR unknown command '${cmd}' (try help)\n` });
      }
    }

    _renderOled() {
      const fb = new Uint8Array(1024);
      const setPx = (x, y, on = true) => {
        if (x < 0 || x >= 128 || y < 0 || y >= 64) return;
        const idx = y * 16 + (x >> 3);
        const mask = 1 << (7 - (x & 7));
        if (on) fb[idx] |= mask;
        else fb[idx] &= ~mask;
      };
      const drawText = (x0, y0, str) => {
        let cx = x0;
        for (const ch of str.toUpperCase()) {
          const glyph = FONT_5X7[ch] || FONT_5X7["?"];
          for (let col = 0; col < 5; col++) {
            const bits = glyph[col];
            for (let row = 0; row < 7; row++) {
              if ((bits >> row) & 1) setPx(cx + col, y0 + row, true);
            }
          }
          cx += 6;
        }
      };
      const drawHLine = (x, y, w) => {
        for (let i = 0; i < w; i++) setPx(x + i, y, true);
      };
      const drawRect = (x, y, w, h) => {
        drawHLine(x, y, w);
        drawHLine(x, y + h - 1, w);
        for (let i = 0; i < h; i++) {
          setPx(x, y + i, true);
          setPx(x + w - 1, y + i, true);
        }
      };
      const fillRect = (x, y, w, h) => {
        for (let i = 0; i < h; i++) drawHLine(x, y + i, w);
      };

      const adc0 = this.adc[0];
      const adc1 = this.adc[1];
      const pct = Math.floor((adc0 * 100) / 4095);
      const mv = Math.floor((adc0 * 3300) / 4095);
      const vMajor = Math.floor(mv / 1000);
      const vMinor = String(Math.floor((mv % 1000) / 10)).padStart(2, "0");
      const pwm = adc1 >> 4;
      const fill = Math.floor((adc0 * 116) / 4095);

      drawText(0, 0, "VHAL ADC MONITOR");
      if (this.hold) drawText(104, 0, "HLD");
      drawHLine(0, 9, 128);
      drawText(0, 13, `ADC0 ${String(adc0).padStart(4, " ")}  ${String(pct).padStart(3, " ")}%`);
      drawText(0, 24, `${vMajor}.${vMinor} V   PWM ${String(pwm).padStart(3, " ")}`);
      drawRect(4, 38, 120, 10);
      if (fill > 0) fillRect(6, 40, fill, 6);
      drawText(0, 54, this.footer);

      let hex = "";
      for (let i = 0; i < fb.length; i++) {
        hex += fb[i].toString(16).padStart(2, "0");
      }

      this.onEvent({
        type: "oled",
        w: 128,
        h: 64,
        layout: "row_major_msb",
        data: hex,
      });
    }
  }

  /* ===================================================================== */
  /* Main App Controller                                                   */
  /* ===================================================================== */
  document.addEventListener("DOMContentLoaded", () => {
    const boardSelectorWrap = document.getElementById("board-selector-wrap");
    const boardSelect = document.getElementById("board-select");
    const exampleSelect = document.getElementById("example-select");
    const codeEditor = document.getElementById("code-editor");
    const lineNumbersEl = document.getElementById("line-numbers");
    const editorCursorEl = document.getElementById("editor-cursor");
    const editorLangBadge = document.getElementById("editor-lang-badge");
    const boardHintEl = document.getElementById("board-hint");
    const serialUartInfoEl = document.getElementById("serial-uart-info");

    const btnRun = document.getElementById("btn-run");
    const btnStop = document.getElementById("btn-stop");
    const btnDemo = document.getElementById("btn-demo");
    const btnClearCompiler = document.getElementById("btn-clear-compiler");
    const engineToggleWrap = document.getElementById("engine-toggle-wrap");
    const btnEngineNative = document.getElementById("btn-engine-native");
    const btnEngineEmulator = document.getElementById("btn-engine-emulator");

    const wsIndicator = document.getElementById("ws-indicator");
    const wsLabel = document.getElementById("ws-label");
    const fwStatusBadge = document.getElementById("fw-status-badge");
    const fwStatusText = document.getElementById("fw-status-text");
    const statusDetail = document.getElementById("status-detail");
    const systemLinkStatusPill = document.getElementById("system-link-status-pill");
    const compilerPanel = document.getElementById("compiler-panel");
    const compilerLog = document.getElementById("compiler-log");

    const serialOutput = document.getElementById("serial-output");
    const serialForm = document.getElementById("serial-form");
    const serialInput = document.getElementById("serial-input");
    const serialEol = document.getElementById("serial-eol");
    const btnClearSerial = document.getElementById("btn-clear-serial");
    const chkAutoscroll = document.getElementById("chk-autoscroll");

    const labsPanel = document.getElementById("labs-panel");
    const labListEl = document.getElementById("lab-list");
    const labGradeSupportEl = document.getElementById("lab-grade-support");
    const labProjectWiringNoticeEl = document.getElementById("lab-project-wiring-notice");
    const labReadmeEl = document.getElementById("lab-readme");
    const labMaxScoreBadge = document.getElementById("lab-max-score-badge");
    const btnLoadStarter = document.getElementById("btn-load-starter");
    const btnGrade = document.getElementById("btn-grade");
    const btnGradeCancel = document.getElementById("btn-grade-cancel");
    const gradeSummaryEl = document.getElementById("grade-summary");
    const gradeProgressWrap = document.getElementById("grade-progress-wrap");
    const gradeProgressPhaseEl = document.getElementById("grade-progress-phase");
    const gradeProgressCountEl = document.getElementById("grade-progress-count");
    const gradeProgressTrackEl = document.getElementById("grade-progress-track");
    const gradeProgressBarEl = document.getElementById("grade-progress-bar");
    const labTestsListEl = document.getElementById("lab-tests-list");

    // Phase E1: Project & Wiring DOM refs
    const editorPanelEl = document.querySelector(".editor-panel");
    const btnToggleTree = document.getElementById("btn-toggle-tree");
    const btnOpenFolder = document.getElementById("btn-open-folder");
    const btnOpenZip = document.getElementById("btn-open-zip");
    const btnExportZip = document.getElementById("btn-export-zip");
    const btnToggleWiring = document.getElementById("btn-toggle-wiring");
    const inputOpenFolder = document.getElementById("input-open-folder");
    const inputOpenZip = document.getElementById("input-open-zip");
    const projectDropOverlay = document.getElementById("project-drop-overlay");
    const projectInfoBar = document.getElementById("project-info-bar");
    const projectKindBadge = document.getElementById("project-kind-badge");
    const projectBoardReasonEl = document.getElementById("project-board-reason");
    const projectBoardNotesBadge = document.getElementById("project-board-notes-badge");
    const btnShowIgnored = document.getElementById("btn-show-ignored");
    const projectErrorsBadge = document.getElementById("project-errors-badge");
    const ignoredDrawer = document.getElementById("ignored-files-drawer");
    const ignoredListEl = document.getElementById("ignored-files-list");
    const btnCloseIgnored = document.getElementById("btn-close-ignored");
    const fileTreeSidebar = document.getElementById("file-tree-sidebar");
    const fileTreeListEl = document.getElementById("file-tree-list");
    const btnNewFile = document.getElementById("btn-new-file");
    const editorTabsEl = document.getElementById("editor-tabs");
    const wiringPanelEl = document.getElementById("wiring-panel");
    const wiringTableEl = document.getElementById("wiring-table");
    const wiringErrorsEl = document.getElementById("wiring-errors");
    const partLibraryEl = document.getElementById("part-library");
    const workbench3dEl = document.getElementById("workbench-3d");
    const workbench2dEl = document.getElementById("workbench-2d");
    const wbModeToggle = document.getElementById("wb-mode-toggle");
    const btnView2d = document.getElementById("btn-view-2d");
    const btnView3d = document.getElementById("btn-view-3d");
    const webglFallbackBanner = document.getElementById("webgl-fallback-banner");
    const webglFallbackMsg = document.getElementById("webgl-fallback-msg");
    const sceneCorruptBanner = document.getElementById("scene-corrupt-banner");
    const sceneCorruptMsg = document.getElementById("scene-corrupt-msg");
    const btnSceneOverwrite = document.getElementById("btn-scene-overwrite");
    const systemCorruptBanner = document.getElementById("system-corrupt-banner");
    const systemCorruptMsg = document.getElementById("system-corrupt-msg");
    const btnSystemOverwrite = document.getElementById("btn-system-overwrite");
    const serialNodeSelect = document.getElementById("serial-node-select");
    const busSelect = document.getElementById("bus-select");
    const busFilterNodeSelect = document.getElementById("bus-filter-node");
    const busFilterDeviceSelect = document.getElementById("bus-filter-device");
    const busFilterAddrInput = document.getElementById("bus-filter-addr");
    const btnBusPause = document.getElementById("btn-bus-pause");
    const btnBusClear = document.getElementById("btn-bus-clear");
    const busStatsBadge = document.getElementById("bus-stats-badge");
    const busDroppedBadge = document.getElementById("bus-dropped-badge");
    const busEmptyHint = document.getElementById("bus-empty-hint");
    const busLogHeader = document.getElementById("bus-log-header");
    const busLogList = document.getElementById("bus-log-list");
    // Phase H1 (§26.6): Power tab & Feasibility report modal refs
    const btnFeasibilityReport = document.getElementById("btn-feasibility-report");
    const reportBtnDot = document.getElementById("report-btn-dot");
    const powerModeBadge = document.getElementById("power-mode-badge");
    const btnPowerOpenReport = document.getElementById("btn-power-open-report");
    const powerNodesList = document.getElementById("power-nodes-list");
    const powerEstimateNote = document.getElementById("power-estimate-note");
    const feasibilityModal = document.getElementById("feasibility-modal");
    const feasibilityGenerated = document.getElementById("feasibility-generated");
    const feasibilityBody = document.getElementById("feasibility-body");
    const feasibilityPrintSheet = document.getElementById("feasibility-print-sheet");
    const btnReportExportMd = document.getElementById("btn-report-export-md");
    const btnReportPrint = document.getElementById("btn-report-print");
    const btnReportClose = document.getElementById("btn-report-close");
    // Phase G4a + G4b (§27.5 & §28.5): Wi-Fi Config modal & Network/MQTT dock tab refs
    const btnWifiConfig = document.getElementById("btn-wifi-config");
    const btnMenuWifiConfig = document.getElementById("btn-menu-wifi-config");
    const btnNetWifiConfig = document.getElementById("btn-net-wifi-config");
    const netSummaryBadge = document.getElementById("net-summary-badge");
    const netNodesList = document.getElementById("net-nodes-list");
    const netSocketsCount = document.getElementById("net-sockets-count");
    const netSocketsList = document.getElementById("net-sockets-list");
    const mqttCountBadge = document.getElementById("mqtt-count-badge");
    const mqttFilterTopicInput = document.getElementById("mqtt-filter-topic");
    const btnMqttClear = document.getElementById("btn-mqtt-clear");
    const mqttLogList = document.getElementById("mqtt-log-list");
    const mqttEmptyHint = document.getElementById("mqtt-empty-hint");
    const mqttPublishForm = document.getElementById("mqtt-publish-form");
    const mqttPubTopicInput = document.getElementById("mqtt-pub-topic");
    const mqttPubPayloadInput = document.getElementById("mqtt-pub-payload");
    const mqttPubRetainChk = document.getElementById("mqtt-pub-retain");
    const wifiConfigModal = document.getElementById("wifi-config-modal");
    const btnWifiClose = document.getElementById("btn-wifi-close");
    const wifiConfigErrorsEl = document.getElementById("wifi-config-errors");
    const wifiDefaultNoticeEl = document.getElementById("wifi-default-notice");
    const wifiApTableWrap = document.getElementById("wifi-ap-table-wrap");
    const wifiApTbody = document.getElementById("wifi-ap-tbody");
    const btnWifiAddAp = document.getElementById("btn-wifi-add-ap");
    const chkWifiAllowHost = document.getElementById("chk-wifi-allow-host");
    const btnWifiSave = document.getElementById("btn-wifi-save");
    const btnWifiCancel = document.getElementById("btn-wifi-cancel");
    const boardAddModal = document.getElementById("board-add-modal");
    const boardAddTitle = document.getElementById("board-add-title");
    const boardAddDesc = document.getElementById("board-add-desc");
    const btnBoardChoiceAdd = document.getElementById("btn-board-choice-add");
    const btnBoardChoiceReplace = document.getElementById("btn-board-choice-replace");
    const btnBoardChoiceCancel = document.getElementById("btn-board-choice-cancel");
    const btnCloseBoardAdd = document.getElementById("btn-close-board-add");
    const btnUndo = document.getElementById("btn-undo");
    const btnRedo = document.getElementById("btn-redo");
    const btnWiringClear = document.getElementById("btn-wiring-clear");
    const btnWiringReset = document.getElementById("btn-wiring-reset");
    const btnWiringClose = document.getElementById("btn-wiring-close");

    // Phase F7: Studio single-screen DOM refs
    const btnProjectNew = document.getElementById("btn-project-new");
    const btnOpenMenu = document.getElementById("btn-open-menu");
    const openMenuDropdown = document.getElementById("open-menu-dropdown");
    const btnOpenRecent = document.getElementById("btn-open-recent");
    const btnProjectSave = document.getElementById("btn-project-save");
    const btnSamplesMenu = document.getElementById("btn-samples-menu");
    const samplesMenuDropdown = document.getElementById("samples-menu-dropdown");
    const samplesExamplesList = document.getElementById("samples-examples-list");
    const samplesLabsList = document.getElementById("samples-labs-list");
    const paletteSearchInput = document.getElementById("palette-search");
    const studioBoardPill = document.getElementById("studio-board-pill");
    const emptyTableHintEl = document.getElementById("empty-table-hint");
    const studioInspectorEl = document.getElementById("studio-inspector");
    const inspectorTitleEl = document.getElementById("inspector-title");
    const inspectorSubEl = document.getElementById("inspector-sub");
    const inspectorInfoBtn = document.getElementById("inspector-info-btn");
    const btnInspectorClose = document.getElementById("btn-inspector-close");
    const inspectorBodyEl = document.getElementById("inspector-body");
    const inspectorLiveWrap = document.getElementById("inspector-live-wrap");
    const inspectorLiveControls = document.getElementById("inspector-live-controls");
    const studioDockEl = document.getElementById("studio-dock");
    const studioDockTabsEl = document.getElementById("studio-dock-tabs");
    const btnDockToggle = document.getElementById("btn-dock-toggle");
    const studioDockContentEl = document.getElementById("studio-dock-content");
    const dockTabLabsBtn = document.getElementById("dock-tab-labs");
    const paletteDragGhostEl = document.getElementById("palette-drag-ghost");

    // Phase U1a (§30.2): New topbar, collapsible palette, right drawer, tools, pinned bar & status bar refs
    const btnSidebarToggle = document.getElementById("btn-sidebar-toggle");
    const btnOpenCode = document.getElementById("btn-open-code");
    const btnToolsMenu = document.getElementById("btn-tools-menu");
    const toolsMenuDropdown = document.getElementById("tools-menu-dropdown");
    const toolsBtnDot = document.getElementById("tools-btn-dot");
    const toolBadgeBus = document.getElementById("tool-badge-bus");
    const toolBadgePower = document.getElementById("tool-badge-power");
    const toolBadgeConfig = document.getElementById("tool-badge-config");
    const toolBadgeNetwork = document.getElementById("tool-badge-network");
    const toolBadgeWiring = document.getElementById("tool-badge-wiring");
    const toolBadgeDemo = document.getElementById("tool-badge-demo");
    const btnThemeToggle = document.getElementById("btn-theme-toggle");

    const studioPaletteEl = document.getElementById("studio-palette");
    const btnPaletteCollapse = document.getElementById("btn-palette-collapse");
    const btnPaletteExpand = document.getElementById("btn-palette-expand");
    const paletteCollapsedRail = document.getElementById("palette-collapsed-rail");

    const btnStageFit = document.getElementById("btn-3d-fit");
    const btnStageActions = document.getElementById("btn-stage-actions");
    const stageActionsDropdown = document.getElementById("stage-actions-dropdown");
    const btnRightDrawerToggle = document.getElementById("btn-right-drawer-toggle");
    const rightDrawerAlertDotEl = document.getElementById("right-drawer-alert-dot");
    const codeTabAlertDotEl = document.getElementById("code-tab-alert-dot");
    const avrCheckBannerEl = document.getElementById("avr-check-banner");
    const avrCheckDiagnosticsEl = document.getElementById("avr-check-diagnostics");
    const stageActionHintEl = document.getElementById("stage-action-hint");

    const studioPinnedBarEl = document.getElementById("studio-pinned-bar");
    const toolDrawerTitleEl = document.getElementById("tool-drawer-title");
    const btnToolPin = document.getElementById("btn-tool-pin");

    const studioRightDrawerEl = document.getElementById("studio-right-drawer");
    const rightDrawerResizerEl = document.getElementById("right-drawer-resizer");
    const btnRightDrawerMaximize = document.getElementById("btn-right-drawer-maximize");
    const btnRightDrawerClose = document.getElementById("btn-right-drawer-close");
    const rightTabInspector = document.getElementById("right-tab-inspector");
    const rightTabCode = document.getElementById("dock-tab-code");
    const rightTabSerial = document.getElementById("dock-tab-serial");
    const rightPaneInspector = document.getElementById("right-pane-inspector");
    const rightPaneCode = document.getElementById("dock-pane-code");
    const rightPaneSerial = document.getElementById("dock-pane-serial");
    const inspectorEmptyStateEl = document.getElementById("inspector-empty-state");

    const codeFileSelectEl = document.getElementById("code-file-select");
    const btnCodeFileMore = document.getElementById("btn-code-file-more");
    const codeFileMoreDropdown = document.getElementById("code-file-more-dropdown");
    const btnCodeSetMain = document.getElementById("btn-code-set-main");
    const btnCodeRenameFile = document.getElementById("btn-code-rename-file");
    const btnCodeDeleteFile = document.getElementById("btn-code-delete-file");
    const btnTreeAddFile = document.getElementById("btn-tree-add-file");
    const btnToggleCompilerLog = document.getElementById("btn-toggle-compiler-log");

    const sbWsStatusEl = document.getElementById("sb-ws-status");
    const sbWsTextEl = document.getElementById("sb-ws-text");
    const sbBoardInfoEl = document.getElementById("sb-board-info");
    const sbWarningsBtn = document.getElementById("sb-warnings-btn");
    const sbBuildTimeEl = document.getElementById("sb-build-time");

    const STORAGE_KEY_BOARD = "vhal_selected_board";
    const STORAGE_KEY_LABS = "vhal_selected_labs";
    const STORAGE_KEY_ENGINES = "vhal_selected_engines";
    const STORAGE_KEY_THEME = "vhal_studio_theme";
    const STORAGE_KEY_WB_MODE = "vhal_studio_wb_mode";
    const STORAGE_KEY_PALETTE_COLLAPSED = "vhal_studio_palette_collapsed";
    const STORAGE_KEY_RIGHT_WIDTH = "vhal_studio_right_width";
    const STORAGE_KEY_RIGHT_OPEN = "vhal_studio_right_open";
    const STORAGE_KEY_RIGHT_TAB = "vhal_studio_right_tab";
    const STORAGE_KEY_PINNED_TOOLS = "vhal_studio_pinned_tools";

    const TOOL_META = {
      bus: { label: "Bus (I2C / CAN / ESP-NOW)", short: "⇅ Bus" },
      power: { label: "Nguồn & Dòng tiêu thụ", short: "⚡ Nguồn" },
      config: { label: "Cấu hình chân & ngoại vi", short: "🧩 Cấu hình" },
      network: { label: "Mạng Wi-Fi, Socket & MQTT", short: "📶 Mạng" },
      wiring: { label: "Bảng đấu dây tổng", short: "🔌 Đấu dây" },
      board: { label: "Bảng mạch ảo", short: "🎛 Bảng mạch" },
      labs: { label: "Bài tập & Chấm tự động", short: "✓ Bài tập" },
    };

    let rightDrawerOpen = false;
    let rightDrawerTab = "inspector"; // inspector | code | serial
    let rightDrawerMaximized = false;
    let rightDrawerWidth = 360;
    let paletteCollapsed = false;
    let activeToolTab = null; // bus | power | network | wiring | board | labs | null
    let toolDrawerOpen = false;
    let pinnedTools = [];
    let hasAutoOpenedSerialThisSession = false;
    let compilerLogCollapsed = false;
    let lastBuildDurationMs = null;
    let warningPrimaryTarget = "power";
    const EMPTY_BOARD_RUN_TIP = "Kéo một board từ bảng bên trái vào bàn để bắt đầu";
    const BOARD_HINTS = {
      stm32f1: "Gợi ý: Blue Pill STM32F103C8 (LED PC13 kích mức thấp, USART1 PA9/PA10)",
      stm32f4: "Gợi ý: Dán được main.c từ CubeMX (HAL)",
      stm32f407g_disc1: "Gợi ý: STM32F4DISCOVERY (4 LED PD12–PD15, nút USER PA0 kích mức cao, USART2 PA2/PA3)",
      stm32l4: "Gợi ý: Dán được main.c hoặc mở thư mục CubeMX (STM32L4 HAL)",
      stm32g0: "Gợi ý: STM32G0 C/HAL (Cortex-M0+, HSI16 16 MHz, tối đa 64 MHz)",
      stm32g4: "Gợi ý: STM32G4 C/HAL (Cortex-M4F, HSI16 16 MHz, tối đa 170 MHz, LPUART1, FDCAN)",
      nucleo_g071rb: "Gợi ý: NUCLEO-G071RB (STM32G071RB Cortex-M0+, 64 MHz, LD4 = PA5, B1 = PC13 kích mức thấp, USART2 PA2/PA3, không có CAN)",
      nucleo_g431rb: "Gợi ý: NUCLEO-G431RB (STM32G431RB Cortex-M4F, 170 MHz, LD2 = PA5, B1 = PC13 kích mức cao, LPUART1 PA2/PA3, FDCAN1)",
      nucleo_g474re: "Gợi ý: NUCLEO-G474RE (STM32G474RE Cortex-M4F, 170 MHz, LD2 = PA5, B1 = PC13 kích mức cao, LPUART1 PA2/PA3, FDCAN1–3)",
      stm32h7: "Gợi ý: STM32H7 C/HAL (Cortex-M7F, HSI 64 MHz, tối đa 480 MHz VOS0, ADC 16-bit, FDCAN1–2)",
      stm32h5: "Gợi ý: STM32H5 C/HAL (Cortex-M33, HSI/2 32 MHz, tối đa 250 MHz VOS0, FDCAN1–2, chỉ Mô phỏng nhanh)",
      nucleo_h743zi2: "Gợi ý: NUCLEO-H743ZI2 (STM32H743ZI Cortex-M7F, 480 MHz VOS0, ADC 16-bit, LD1 PB0 / LD2 PE1 / LD3 PB14, B1 PC13 kích mức cao, USART3 PD8/PD9, FDCAN1–2)",
      nucleo_h563zi: "Gợi ý: NUCLEO-H563ZI (STM32H563ZI Cortex-M33, 250 MHz VOS0, LD1 PB0 / LD2 PF4 / LD3 PG4, B1 PC13 kích mức cao, USART3 PD8/PD9, FDCAN1–2, chỉ Mô phỏng nhanh)",
      "esp32:arduino": "Gợi ý: Khai báo hàm trước khi dùng",
      "esp32:idf": "Gợi ý: Viết void app_main(void)",
      "esp32s3:arduino": "Gợi ý: ESP32-S3 (LED RGB WS2812 GPIO48 / RGB_BUILTIN, BOOT GPIO0, khai báo hàm trước khi dùng)",
      "esp32s3:idf": "Gợi ý: ESP32-S3 ESP-IDF (void app_main(void), LED RGB WS2812 GPIO48, BOOT GPIO0)",
      "esp32c3:arduino": "Gợi ý: ESP32-C3 RISC-V (LED RGB WS2812 GPIO8 / RGB_BUILTIN, BOOT GPIO9, khai báo hàm trước khi dùng)",
      "esp32c3:idf": "Gợi ý: ESP32-C3 RISC-V ESP-IDF (void app_main(void), LED RGB WS2812 GPIO8, BOOT GPIO9)",
      uno_r3: "Gợi ý: Arduino Uno R3 (ATmega328P, 5 V, 16 MHz, LED L = D13, I2C = A4/A5, USB-UART D0/D1)",
      nano_v3: "Gợi ý: Arduino Nano (ATmega328P, 5 V, 16 MHz, LED L = D13, A6/A7 chỉ đọc analog)",
      mega2560_r3: "Gợi ý: Arduino Mega 2560 (ATmega2560, 5 V, 16 MHz, LED L = D13, I2C = D20/D21, 4 UART Serial–Serial3)",
      avr: "Gợi ý: Arduino AVR (5 V, 16 MHz cố định, Mô phỏng nhanh + kiểm mã bằng avr-gcc)",
      "rp2040:pico_sdk": "Gợi ý: Raspberry Pi Pico · RP2040 (Pico SDK C, LED GP25, UART0 GP0/GP1, I2C0 GP4/GP5)",
      "rp2040:arduino": "Gợi ý: Raspberry Pi Pico · RP2040 (Arduino-Pico, LED_BUILTIN = 25, Serial = USB CDC, Wire GP4/GP5)",
      "rp2350:pico_sdk": "Gợi ý: Raspberry Pi Pico 2 · RP2350 (Pico SDK C, 150 MHz, LED GP25, UART0 GP0/GP1, I2C0 GP4/GP5)",
      "rp2350:arduino": "Gợi ý: Raspberry Pi Pico 2 · RP2350 (Arduino-Pico, 150 MHz, LED_BUILTIN = 25, Serial = USB CDC, Wire GP4/GP5)",
      rp2: "Gợi ý: Raspberry Pi Pico (3.3 V, LED GP25, Mô phỏng nhanh)",
    };

    const AVR_NATIVE_LIMITS_TOOLTIP =
      "Hạn chế Mô phỏng nhanh (AVR): int chạy 32 bit trên mô phỏng (chỉ một phần tràn số được avr-gcc cảnh báo); không mô phỏng thanh ghi timer/ngắt trực tiếp (TCCR*, TIMSK*, ISR), sleep, watchdog, SoftwareSerial.";

    function getBoardChipKey(prof) {
      if (!prof) return "";
      if (prof.chip) return String(prof.chip).toLowerCase();
      const model = String(prof.layout?.model || "").toLowerCase();
      if (model === "esp32s3_devkitc") return "esp32s3";
      if (model === "esp32c3_devkitm") return "esp32c3";
      if (model === "esp32_devkit" || String(prof.family || "").toLowerCase() === "esp32") return "esp32";
      if (model === "pico2" || String(prof.id || "").toLowerCase().startsWith("pico2")) return "rp2350";
      if (model === "pico" || String(prof.family || "").toLowerCase() === "rp2") return "rp2040";
      return String(prof.family || "").toLowerCase();
    }

    function getBoardFrameworkKey(prof) {
      if (!prof) return "";
      if (prof.framework) return String(prof.framework).toLowerCase();
      const fam = String(prof.family || "").toLowerCase();
      if (fam === "esp32") {
        return prof.lang === "cpp" || String(prof.user_file || "").endsWith(".ino") ? "arduino" : "idf";
      }
      if (fam === "rp2") {
        return prof.lang === "cpp" || String(prof.user_file || "").endsWith(".ino") ? "arduino" : "pico_sdk";
      }
      return "";
    }

    function getFrameworkOptionLabel(fw, prof = null) {
      const k = String(fw || "").toLowerCase();
      if (k === "arduino") return "Arduino (C++ — setup/loop)";
      if (k === "idf") return "ESP-IDF (C — app_main)";
      if (k === "pico_sdk") return "Pico SDK (C — main)";
      return prof?.name || prof?.id || k;
    }

    function getFrameworkShortLabel(fw) {
      const k = String(fw || "").toLowerCase();
      if (k === "arduino") return "Arduino";
      if (k === "idf") return "ESP-IDF";
      if (k === "pico_sdk") return "Pico SDK";
      return k.toUpperCase();
    }

    function getFrameworkToastLabel(fw) {
      const k = String(fw || "").toLowerCase();
      if (k === "arduino") return "Arduino (C++)";
      if (k === "idf") return "ESP-IDF (C)";
      if (k === "pico_sdk") return "Pico SDK (C)";
      return k;
    }

    function getSiblingFrameworkBoards(prof) {
      if (!prof) return [];
      const fam = String(prof.family || "").toLowerCase();
      const chipKey = getBoardChipKey(prof);
      if (!fam || !chipKey) return [];
      const matches = boards.filter(
        (b) => String(b.family || "").toLowerCase() === fam && getBoardChipKey(b) === chipKey
      );
      const frameworks = new Set(matches.map((b) => getBoardFrameworkKey(b)).filter(Boolean));
      return frameworks.size >= 2 ? matches : [];
    }
    window.__vhalGetSiblingFrameworkBoards = getSiblingFrameworkBoards;

    function getSiblingEsp32Boards(prof) {
      if (!prof || String(prof.family || "").toLowerCase() !== "esp32") return [];
      return getSiblingFrameworkBoards(prof);
    }
    window.__vhalGetSiblingEsp32Boards = getSiblingEsp32Boards;

    function getShortChipTitle(prof) {
      const chip = getBoardChipKey(prof);
      if (chip === "esp32s3") return "ESP32-S3";
      if (chip === "esp32c3") return "ESP32-C3";
      if (chip === "esp32") return "ESP32";
      if (chip === "rp2040") return "Pico";
      if (chip === "rp2350") return "Pico 2";
      return prof?.name || prof?.id || "";
    }
    const getEsp32ShortChipTitle = getShortChipTitle;

    const BOARD_FAMILY_GROUPS = [
      { key: "avr", label: "Arduino AVR" },
      { key: "stm32f4", label: "STM32F4" },
      { key: "stm32l4", label: "STM32L4" },
      { key: "stm32f1", label: "STM32F1" },
      { key: "stm32g0", label: "STM32G0" },
      { key: "stm32g4", label: "STM32G4" },
      { key: "stm32h7", label: "STM32H7" },
      { key: "stm32h5", label: "STM32H5" },
      { key: "esp32", label: "ESP32" },
      { key: "rp2", label: "Raspberry Pi Pico" },
      { key: "other", label: "Khác" },
    ];

    function getBoardFamilyGroupKey(board) {
      const fam = String(board?.family || "").toLowerCase();
      if (fam && BOARD_FAMILY_GROUPS.some((g) => g.key === fam && g.key !== "other")) return fam;
      return "other";
    }

    function getBoardFamilyGroupLabel(board) {
      const key = getBoardFamilyGroupKey(board);
      const found = BOARD_FAMILY_GROUPS.find((g) => g.key === key);
      if (found) return found.label;
      const fam = String(board?.family || "").trim();
      return fam ? fam.toUpperCase() : "Khác";
    }

    const BOARD_SPECS_TABLE = {
      nucleo_f446re: {
        mcu: "STM32F446RET6 (LQFP64)",
        clockNote: "mặc định HSI 16 MHz",
      },
      nucleo_f411re: {
        mcu: "STM32F411RET6 (LQFP64)",
        clockNote: "mặc định HSI 16 MHz",
      },
      nucleo_f401re: {
        mcu: "STM32F401RET6 (LQFP64)",
        clockNote: "mặc định HSI 16 MHz",
        notes: "Không có TIM6/TIM7, USART3, UART4/5, ADC2/3, CAN, DAC.",
      },
      stm32f407g_disc1: {
        mcu: "STM32F407VGT6 (LQFP100)",
        ramDetail: "128 KB SRAM + 64 KB CCM (không DMA)",
        clockNote: "mặc định HSI 16 MHz, HSE 8 MHz",
        unsimulated:
          "LIS3DSH (gia tốc kế SPI1 PA5–PA7, CS PE3), CS43L22 (âm thanh I2C1 PB6/PB9 @0x4A, RESET PD4, I2S), MP45DT02 (micro PB10/PC3), USB OTG FS (PA9–PA12, PC0, PD5).",
      },
      nucleo_l476rg: {
        mcu: "STM32L476RGT6 (LQFP64)",
        clockNote: "mặc định MSI 4 MHz",
      },
      bluepill_f103: {
        mcu: "STM32F103C8T6 (LQFP48)",
        clockNote: "mặc định HSI 8 MHz, HSE 8 MHz",
        notes: "Không có FPU phần cứng; không có DAC.",
      },
      nucleo_g071rb: {
        mcu: "STM32G071RBT6 (LQFP64, Cortex-M0+)",
        clockNote: "mặc định HSI16 16 MHz",
        notes: "LD4 = PA5, B1 = PC13 (kích mức thấp), USART2 PA2/PA3 (ST-LINK VCP). Không có bộ CAN.",
      },
      nucleo_g431rb: {
        mcu: "STM32G431RBT6 (LQFP64, Cortex-M4F)",
        ramDetail: "32 KB SRAM (16 + 6 + 10 KB CCM)",
        clockNote: "mặc định HSI16 16 MHz, HSE 24 MHz",
        notes: "LD2 = PA5, B1 = PC13 (kích mức cao), LPUART1 PA2/PA3 (ST-LINK VCP), FDCAN1. > 150 MHz cần Boost mode.",
      },
      nucleo_g474re: {
        mcu: "STM32G474RET6 (LQFP64, Cortex-M4F)",
        ramDetail: "128 KB SRAM (80 + 16 + 32 KB CCM)",
        clockNote: "mặc định HSI16 16 MHz, HSE 24 MHz",
        notes: "LD2 = PA5, B1 = PC13 (kích mức cao), LPUART1 PA2/PA3 (ST-LINK VCP), FDCAN1–3. > 150 MHz cần Boost mode.",
      },
      nucleo_h743zi2: {
        mcu: "STM32H743ZIT6 (LQFP144, Cortex-M7F)",
        ramDetail: "1 MB RAM (DTCM 128 + AXI 512 + SRAM1–3 288 + SRAM4 64 + ITCM 64 KB)",
        clockNote: "mặc định HSI 64 MHz, HSE 8 MHz",
        notes: "LD1 = PB0 (xanh lá), LD2 = PE1 (vàng), LD3 = PB14 (đỏ), B1 = PC13 (kích mức cao), USART3 PD8/PD9 (ST-LINK VCP), ADC 16-bit, FDCAN1–2. 480 MHz cần VOS0.",
      },
      nucleo_h563zi: {
        mcu: "STM32H563ZIT6 (LQFP144, Cortex-M33)",
        clockNote: "mặc định HSI/2 = 32 MHz, HSE 8 MHz",
        notes: "LD1 = PB0 (xanh lá), LD2 = PF4 (vàng), LD3 = PG4 (đỏ), B1 = PC13 (kích mức cao), USART3 PD8/PD9 (ST-LINK VCP), ADC 12-bit, FDCAN1–2 (clock nhân mặc định HSE). 250 MHz cần VOS0.",
      },
      esp32: {
        mcu: "ESP32-WROOM-32 (Xtensa LX6 2 nhân)",
        clockChoices: "80 / 160 / 240 MHz",
      },
      esp32s3: {
        mcu: "ESP32-S3-WROOM-1 (Xtensa LX7 2 nhân)",
        clockChoices: "80 / 160 / 240 MHz",
        notes: "LED RGB WS2812 trên GPIO48 (RGB_BUILTIN), nút BOOT GPIO0, không PSRAM (cấu hình mặc định FQBN esp32s3).",
        unsimulated: "PSRAM, USB native (CDC/JTAG GPIO19/20), Wi-Fi/BLE phần cứng (RF).",
      },
      esp32c3: {
        mcu: "ESP32-C3-MINI-1 (RISC-V 1 nhân)",
        clockChoices: "80 / 160 MHz",
        notes: "LED RGB WS2812 trên GPIO8 (RGB_BUILTIN), nút BOOT GPIO9; kiến trúc RISC-V 32-bit, không DAC.",
        unsimulated: "USB native (CDC/JTAG GPIO18/19), Wi-Fi/BLE phần cứng (RF).",
      },
      uno_r3: {
        mcu: "ATmega328P (DIP-28, 8-bit AVR)",
        notes: "LED L trên D13, USB-UART D0/D1, I2C phần cứng A4 (SDA) / A5 (SCL), logic 5 V.",
      },
      nano_v3: {
        mcu: "ATmega328P (TQFP-32, 8-bit AVR)",
        notes: "LED L trên D13, A6/A7 chỉ đọc analog (không làm GPIO số), logic 5 V.",
      },
      mega2560_r3: {
        mcu: "ATmega2560 (TQFP-100, 8-bit AVR)",
        notes: "LED L trên D13, 4 cổng UART (Serial–Serial3), I2C phần cứng D20 (SDA) / D21 (SCL), logic 5 V.",
      },
      rp2040: {
        mcu: "RP2040 (2 × Cortex-M0+)",
        notes: "LED onboard GP25 (không đưa ra header 40 chân); nút BOOTSEL chỉ hình (không nối GPIO). Không có nút người dùng.",
      },
      rp2350: {
        mcu: "RP2350A (2 × Cortex-M33)",
        clockNote: "mặc định 150 MHz",
        notes: "Cùng sơ đồ 40 chân với Raspberry Pi Pico. LED onboard GP25 (không đưa ra header); nút BOOTSEL chỉ hình.",
      },
    };

    function formatKbSize(kb) {
      const n = Number(kb);
      if (!Number.isFinite(n) || n <= 0) return "";
      if (n >= 1024) {
        const mb = n / 1024;
        return `${Number.isInteger(mb) ? mb : Math.round(mb * 10) / 10} MB`;
      }
      return `${Number.isInteger(n) ? n : Math.round(n * 10) / 10} KB`;
    }

    function getBoardSpecsMeta(prof) {
      if (!prof) return null;
      const chipKey = getBoardChipKey(prof);
      const base = BOARD_SPECS_TABLE[prof.id] || (chipKey ? BOARD_SPECS_TABLE[chipKey] : null) || {};
      const rawSpecs = prof.specs && typeof prof.specs === "object" ? prof.specs : {};
      const flashKb = rawSpecs.flash_kb ?? prof.flash_kb;
      const ramKb = rawSpecs.ram_kb ?? prof.ram_kb;
      const psramKb = rawSpecs.psram_kb ?? prof.psram_kb;
      const eepromKb = rawSpecs.eeprom_kb ?? prof.eeprom_kb;
      const adcBits = rawSpecs.adc_bits ?? prof.adc_bits;
      const clockMhz = rawSpecs.clock_mhz ?? prof.clock_mhz;
      const logicV = Number(prof.logic_v);
      const clockFixed = Boolean(prof.clock_tree?.fixed === true || String(prof.family || "").toLowerCase() === "avr");

      const mcuPart = Array.isArray(prof.layout?.parts)
        ? prof.layout.parts.find((p) => String(p.kind || "").toLowerCase() === "mcu" || String(p.name || "").toUpperCase() === "MCU")
        : null;
      const flash = formatKbSize(flashKb) || base.flash || "";
      let ram = "";
      if (base.ramDetail) {
        ram = base.ramDetail;
      } else if (ramKb) {
        ram = `${formatKbSize(ramKb)} SRAM`;
      } else {
        ram = base.ram || "";
      }
      const psram =
        Number(psramKb) > 0
          ? `${formatKbSize(psramKb)} PSRAM`
          : psramKb === 0 && chipKey === "esp32s3"
          ? "không PSRAM"
          : "";
      const eeprom = Number(eepromKb) > 0 ? `${formatKbSize(eepromKb)} EEPROM` : "";
      const logic = Number.isFinite(logicV) && logicV > 0 ? `Logic ${Number.isInteger(logicV) ? logicV : logicV} V` : "";
      let clock = "";
      const fwKey = getBoardFrameworkKey(prof);
      const dynClockNote =
        base.clockNote ||
        (chipKey === "rp2040"
          ? fwKey === "arduino"
            ? "mặc định 133 MHz"
            : "mặc định 125 MHz"
          : "");
      if (clockMhz) {
        if (clockFixed) clock = `${clockMhz} MHz (cố định)`;
        else if (dynClockNote) clock = `tối đa ${clockMhz} MHz (${dynClockNote})`;
        else if (base.clockChoices) clock = `tối đa ${clockMhz} MHz (${base.clockChoices})`;
        else clock = `tối đa ${clockMhz} MHz`;
      } else {
        clock = base.clock || base.clockChoices || "";
      }
      const rawUnsim = Array.isArray(rawSpecs.unsimulated)
        ? rawSpecs.unsimulated.filter(Boolean).join(", ")
        : typeof rawSpecs.unsimulated === "string"
        ? rawSpecs.unsimulated.trim()
        : "";
      const mcu = base.mcu || mcuPart?.label || prof.name || prof.id;
      return {
        mcu,
        flash,
        ram,
        psram,
        eeprom,
        logic,
        clock,
        clock_fixed: clockFixed,
        clock_mhz: Number(clockMhz) || null,
        flash_kb: Number(flashKb) || null,
        ram_kb: Number(ramKb) || null,
        psram_kb: Number(psramKb) || 0,
        eeprom_kb: Number(eepromKb) || 0,
        logic_v: Number.isFinite(logicV) && logicV > 0 ? logicV : null,
        adc_bits: Number(adcBits) || null,
        notes: base.notes || "",
        unsimulated: rawUnsim || base.unsimulated || "",
      };
    }
    window.__vhalGetBoardSpecsMeta = getBoardSpecsMeta;

    // Phase M3 (§38.7): AVR check state per node, race-protected by build_id & runToken
    const avrCheckByNode = new Map(); // nodeId -> { build_id, state: "pending"|"done", result, board, nativeDiagnostics }
    const avrEarlyByBuildId = new Map(); // build_id -> { node, board, avr_check }
    const avrSupersededBuildIds = new Set();
    const avrPendingTokenByNode = new Map(); // nodeId -> number
    let avrRunTokenSeq = 0;
    let avrUnreadAlertLevel = null; // null | "warn" | "error"
    let activeBoardInfoModalBoardId = null;

    function cloneJsonDeep(obj) {
      if (obj === null || obj === undefined) return obj;
      try {
        return JSON.parse(JSON.stringify(obj));
      } catch (_e) {
        return obj;
      }
    }

    function getActiveAvrNodeId(explicitNodeId = null) {
      if (explicitNodeId) return String(explicitNodeId);
      if (store?.isMultiMode?.()) {
        return store.selectedBoardNodeId || store.getActiveNodeId?.() || store.getFirstNodeId?.() || "main";
      }
      return "main";
    }

    function getNodeProfileForAvr(nodeId = null) {
      if (store?.isMultiMode?.()) {
        const nid = getActiveAvrNodeId(nodeId);
        return store.getNodeState?.(nid)?.profile || null;
      }
      return getSelectedBoardProfile();
    }

    function formatAvrMemLevel(used, max) {
      const u = Number(used);
      const m = Number(max);
      if (!Number.isFinite(u) || !Number.isFinite(m) || m <= 0) return "ok";
      if (u > m) return "error";
      if (u / m > 0.75) return "warn";
      return "ok";
    }

    function formatAvrMemSummaryShort(res) {
      if (!res || typeof res !== "object") return "";
      const parts = [];
      if (res.flash && Number.isFinite(Number(res.flash.used)) && Number.isFinite(Number(res.flash.max)) && res.flash.max > 0) {
        const pct = Math.round((res.flash.used / res.flash.max) * 100);
        parts.push(`Flash ${res.flash.used}/${res.flash.max} B (${pct}%)`);
      }
      if (res.ram && Number.isFinite(Number(res.ram.used)) && Number.isFinite(Number(res.ram.max)) && res.ram.max > 0) {
        const pct = Math.round((res.ram.used / res.ram.max) * 100);
        parts.push(`RAM ${res.ram.used}/${res.ram.max} B (${pct}%)`);
      }
      return parts.join(" · ");
    }

    function buildAvrMemoryBox(rec, prof, boxId = "") {
      const box = document.createElement("div");
      if (boxId) box.id = boxId;
      box.className = "avr-mem-box";
      const title = document.createElement("div");
      title.className = "avr-mem-title";
      const tLeft = document.createElement("span");
      tLeft.textContent = "Bộ nhớ AVR (avr-gcc)";
      const tRight = document.createElement("span");
      const res = rec?.result || null;
      if (res?.tool) {
        tRight.textContent = res.tool;
        tRight.style.fontWeight = "500";
        tRight.style.opacity = "0.78";
        tRight.style.fontSize = "10px";
      }
      title.append(tLeft, tRight);
      box.appendChild(title);

      if (!rec) {
        const note = document.createElement("div");
        note.className = "avr-mem-note";
        note.textContent = "Bấm Run để đo Flash / RAM tĩnh bằng avr-gcc.";
        box.appendChild(note);
        return box;
      }
      if (rec.state === "pending" && !res) {
        const note = document.createElement("div");
        note.className = "avr-mem-note";
        note.textContent = "Đang kiểm với avr-gcc…";
        box.appendChild(note);
        return box;
      }
      if (res?.status === "unavailable") {
        const note = document.createElement("div");
        note.className = "avr-mem-note";
        note.textContent = `Chưa kiểm được với avr-gcc${res.reason ? ` (${res.reason})` : ""}`;
        box.appendChild(note);
        return box;
      }

      const addMemRow = (kind, label, stat) => {
        const used = stat ? Number(stat.used) : NaN;
        const max = stat ? Number(stat.max) : NaN;
        const valid = Number.isFinite(used) && Number.isFinite(max) && max > 0;
        const level = valid ? formatAvrMemLevel(used, max) : "ok";
        const pct = valid ? Math.round((used / max) * 100) : 0;
        const barPct = valid ? Math.max(0, Math.min(100, (used / max) * 100)) : 0;

        const row = document.createElement("div");
        row.className = "avr-mem-row";
        row.dataset.avrMem = kind;
        row.dataset.memLevel = level;

        const head = document.createElement("div");
        head.className = "avr-mem-head";
        const lblEl = document.createElement("span");
        lblEl.textContent = label;
        const valEl = document.createElement("span");
        valEl.className = "avr-mem-val";
        if (valid) {
          const overTxt = used > max ? ` — vượt ${used - max} B` : "";
          valEl.textContent = `${used} / ${max} B (${pct}%${overTxt})`;
        } else {
          valEl.textContent = "không đo được";
        }
        head.append(lblEl, valEl);

        const track = document.createElement("div");
        track.className = "avr-mem-track";
        const fill = document.createElement("div");
        fill.className = "avr-mem-fill";
        fill.style.width = `${barPct.toFixed(1)}%`;
        track.appendChild(fill);

        row.append(head, track);
        box.appendChild(row);
      };

      addMemRow("flash", "Flash", res?.flash || null);
      addMemRow("ram", "RAM (tĩnh)", res?.ram || null);
      return box;
    }

    function syncRightDrawerAlertDots() {
      const showRightDot = Boolean(avrUnreadAlertLevel && !rightDrawerOpen);
      const showCodeDot = Boolean(avrUnreadAlertLevel && (!rightDrawerOpen || rightDrawerTab !== "code"));
      if (rightDrawerAlertDotEl) {
        rightDrawerAlertDotEl.hidden = !showRightDot;
        rightDrawerAlertDotEl.classList.toggle("is-error", avrUnreadAlertLevel === "error");
        rightDrawerAlertDotEl.dataset.alertLevel = avrUnreadAlertLevel || "";
      }
      if (codeTabAlertDotEl) {
        codeTabAlertDotEl.hidden = !showCodeDot;
        codeTabAlertDotEl.classList.toggle("is-error", avrUnreadAlertLevel === "error");
        codeTabAlertDotEl.dataset.alertLevel = avrUnreadAlertLevel || "";
      }
    }

    function jumpToAvrDiagnostic(diag, nodeId) {
      if (!diag) return false;
      const rawFile = String(diag.file || "").trim();
      const line = Number(diag.line);
      if (!rawFile || rawFile.startsWith("<") || !Number.isFinite(line) || line < 1) return false;
      if (openFileAtLine(rawFile, line, nodeId)) return true;
      // Fallback to node's primary .ino file if filename differs
      const nodeDir =
        nodeId && store?.isMultiMode?.()
          ? String(store.getNodeState?.(nodeId)?.dir || "").replace(/\\/g, "/").replace(/^\/+|\/+$/g, "")
          : "";
      const allPaths = Array.from(projectFiles.keys());
      const fallbackPath =
        (nodeDir && allPaths.find((p) => p.startsWith(`${nodeDir}/`) && p.toLowerCase().endsWith(".ino"))) ||
        allPaths.find((p) => p.toLowerCase().endsWith(".ino")) ||
        mainFilePath;
      return fallbackPath ? openFileAtLine(fallbackPath, line, nodeId) : false;
    }

    function renderAvrCheckUI(targetNodeId = null) {
      const nid = getActiveAvrNodeId(targetNodeId);
      const prof = getNodeProfileForAvr(nid);
      const isAvr = String(prof?.family || "").toLowerCase() === "avr";
      const rec = avrCheckByNode.get(nid) || null;

      if (avrCheckBannerEl && avrCheckDiagnosticsEl) {
        if (!isAvr || !rec) {
          avrCheckBannerEl.hidden = true;
          avrCheckBannerEl.removeAttribute("data-avr-status");
          avrCheckBannerEl.textContent = "";
          avrCheckDiagnosticsEl.hidden = true;
          avrCheckDiagnosticsEl.textContent = "";
        } else {
          const res = rec.result;
          const boardName = prof?.name || prof?.id || "Arduino AVR";
          const status = rec.state === "pending" && !res ? "pending" : String(res?.status || "unavailable");
          avrCheckBannerEl.hidden = false;
          avrCheckBannerEl.dataset.avrStatus = status;
          avrCheckBannerEl.textContent = "";

          const titleEl = document.createElement("span");
          titleEl.className = "avr-check-banner-title";
          const memSummary = formatAvrMemSummaryShort(res);

          if (status === "pending") {
            titleEl.textContent = "Đang kiểm với avr-gcc…";
          } else if (status === "error") {
            titleEl.textContent = `Không nạp được vào ${boardName} thật — Mô phỏng nhanh vẫn chạy`;
          } else if (status === "warn") {
            const wCount = Array.isArray(res?.diagnostics) ? res.diagnostics.length : 0;
            titleEl.textContent = `Kiểm AVR: có ${wCount || 1} cảnh báo (${boardName})`;
          } else if (status === "ok") {
            titleEl.textContent = `Kiểm AVR đạt${res?.tool ? ` · ${res.tool}` : ""}`;
          } else {
            const reasonTxt = res?.reason ? ` (${res.reason})` : "";
            titleEl.textContent = `Chưa kiểm được với avr-gcc${reasonTxt}`;
          }
          avrCheckBannerEl.appendChild(titleEl);

          if (memSummary) {
            const memEl = document.createElement("span");
            memEl.className = "avr-check-banner-mem";
            memEl.textContent = memSummary;
            avrCheckBannerEl.appendChild(memEl);
          }

          const allDiags = [
            ...(Array.isArray(rec.nativeDiagnostics) ? rec.nativeDiagnostics : []),
            ...(Array.isArray(res?.diagnostics) ? res.diagnostics : []),
          ];
          avrCheckDiagnosticsEl.textContent = "";
          if (allDiags.length === 0) {
            avrCheckDiagnosticsEl.hidden = true;
          } else {
            avrCheckDiagnosticsEl.hidden = false;
            for (const diag of allDiags) {
              const fileStr = diag?.file ? String(diag.file) : "";
              const lineNum = Number(diag?.line);
              const colNum = Number(diag?.col);
              const jumpable = Boolean(fileStr && !fileStr.startsWith("<") && Number.isFinite(lineNum) && lineNum >= 1);
              const level = String(diag?.level || "warning").toLowerCase();
              const code = String(diag?.code || "avr_gcc");

              const btn = document.createElement("button");
              btn.type = "button";
              btn.className = `avr-diag-item${jumpable ? "" : " is-non-jumpable"}`;
              btn.dataset.diagCode = code;
              btn.dataset.diagLevel = level;
              if (Number.isFinite(lineNum) && lineNum >= 1) btn.dataset.diagLine = String(lineNum);
              if (fileStr) btn.dataset.diagFile = fileStr;
              if (diag?.raw) btn.title = String(diag.raw);
              if (!jumpable) btn.disabled = true;

              const badge = document.createElement("span");
              badge.className = "avr-diag-badge";
              badge.textContent = level === "error" ? "Lỗi" : level === "info" ? "Info" : "Cảnh báo";

              const codeEl = document.createElement("span");
              codeEl.className = "avr-diag-code";
              codeEl.textContent = code;

              btn.append(badge, codeEl);

              if (fileStr) {
                const loc = document.createElement("span");
                loc.className = "avr-diag-loc";
                loc.textContent = Number.isFinite(lineNum) && lineNum >= 1
                  ? `${fileStr}:${lineNum}${Number.isFinite(colNum) && colNum >= 1 ? `:${colNum}` : ""}`
                  : fileStr;
                btn.appendChild(loc);
              }

              const msg = document.createElement("span");
              msg.className = "avr-diag-msg";
              msg.textContent = String(diag?.message || diag?.raw || "");
              btn.appendChild(msg);

              if (jumpable) {
                btn.addEventListener("click", () => {
                  jumpToAvrDiagnostic(diag, nid);
                });
              }
              avrCheckDiagnosticsEl.appendChild(btn);
            }
          }
        }
      }

      // Live-update Inspector memory widget if currently mounted for this board
      const inspMemEl = document.getElementById("inspector-avr-memory");
      if (inspMemEl && inspMemEl.dataset.avrNodeId === nid && isAvr) {
        const freshBox = buildAvrMemoryBox(rec, prof, "inspector-avr-memory");
        freshBox.dataset.avrNodeId = nid;
        inspMemEl.replaceWith(freshBox);
      }

      // Live-update Board Info Modal memory widget if currently open for this board
      const modalMemEl = document.getElementById("board-info-avr-memory");
      if (modalMemEl && !partInfoModalEl?.hidden && activeBoardInfoModalBoardId && prof?.id === activeBoardInfoModalBoardId) {
        const freshModalBox = buildAvrMemoryBox(rec, prof, "board-info-avr-memory");
        modalMemEl.replaceWith(freshModalBox);
      }

      syncRightDrawerAlertDots();
      if (typeof updateToolsIndicatorsAndStatusBar === "function") {
        updateToolsIndicatorsAndStatusBar();
      }
    }

    function notifyAvrCheckAlert(result) {
      const st = String(result?.status || "");
      if (st !== "error" && st !== "warn") return;
      if (rightDrawerOpen && rightDrawerTab === "code") {
        setCompilerLogCollapsed(false);
        avrUnreadAlertLevel = null;
      } else {
        if (st === "error" || avrUnreadAlertLevel !== "error") {
          avrUnreadAlertLevel = st;
        }
      }
      syncRightDrawerAlertDots();
    }

    function beginAvrCheckForNode(nodeId, prof) {
      const nid = String(nodeId || "main");
      const token = ++avrRunTokenSeq;
      avrPendingTokenByNode.set(nid, token);
      const prev = avrCheckByNode.get(nid);
      if (prev?.build_id) avrSupersededBuildIds.add(prev.build_id);
      if (String(prof?.family || "").toLowerCase() === "avr") {
        avrCheckByNode.set(nid, {
          build_id: null,
          state: "pending",
          result: null,
          board: prof.id,
          nativeDiagnostics: [],
          runToken: token,
        });
      } else {
        avrCheckByNode.delete(nid);
      }
      renderAvrCheckUI(nid);
      return token;
    }

    function applyAvrRunResponse(nodeId, data, prof, runToken) {
      const nid = String(nodeId || "main");
      const nativeDiags = Array.isArray(data?.diagnostics) ? data.diagnostics : [];
      if (avrPendingTokenByNode.get(nid) !== runToken) {
        if (data?.build_id) avrSupersededBuildIds.add(String(data.build_id));
        return;
      }
      const state = String(data?.avr_check_state || "none");
      const buildId = data?.build_id ? String(data.build_id) : null;

      if (state === "none" && String(prof?.family || "").toLowerCase() !== "avr") {
        avrCheckByNode.delete(nid);
        renderAvrCheckUI(nid);
        return;
      }

      // Reconcile if WS event with this build_id already arrived before HTTP response
      const early = buildId ? avrEarlyByBuildId.get(buildId) : null;
      const cur = avrCheckByNode.get(nid);
      const alreadyDoneSameBuild = Boolean(cur && buildId && cur.build_id === buildId && cur.state === "done" && cur.result);
      const earlyMatch = early && early.avr_check ? early.avr_check : (alreadyDoneSameBuild ? cur.result : null);

      if (earlyMatch) {
        avrEarlyByBuildId.delete(buildId);
        avrCheckByNode.set(nid, {
          build_id: buildId,
          state: "done",
          result: cloneJsonDeep(earlyMatch),
          board: prof?.id || cur?.board || null,
          nativeDiagnostics: nativeDiags,
          runToken,
        });
        if (!alreadyDoneSameBuild) notifyAvrCheckAlert(earlyMatch);
      } else if (data?.avr_check && typeof data.avr_check === "object") {
        avrCheckByNode.set(nid, {
          build_id: buildId,
          state: "done",
          result: cloneJsonDeep(data.avr_check),
          board: prof?.id || null,
          nativeDiagnostics: nativeDiags,
          runToken,
        });
        notifyAvrCheckAlert(data.avr_check);
      } else if (state === "pending" && buildId) {
        avrCheckByNode.set(nid, {
          build_id: buildId,
          state: "pending",
          result: null,
          board: prof?.id || null,
          nativeDiagnostics: nativeDiags,
          runToken,
        });
      } else if (nativeDiags.length > 0 && String(prof?.family || "").toLowerCase() === "avr") {
        avrCheckByNode.set(nid, {
          build_id: buildId,
          state: cur?.state || "done",
          result: cur?.result || null,
          board: prof?.id || null,
          nativeDiagnostics: nativeDiags,
          runToken,
        });
      } else if (!data?.ok && state === "none" && !buildId) {
        avrCheckByNode.delete(nid);
      }
      renderAvrCheckUI(nid);
    }

    function ingestAvrCheckEvent(msg) {
      if (!msg || typeof msg !== "object") return;
      const nid = String(msg.node || "main");
      const buildId = msg.build_id ? String(msg.build_id) : null;
      const payload = msg.avr_check && typeof msg.avr_check === "object" ? msg.avr_check : null;
      if (!payload) return;
      if (buildId && avrSupersededBuildIds.has(buildId)) return;

      if (buildId) {
        avrEarlyByBuildId.set(buildId, { node: nid, board: msg.board || null, avr_check: cloneJsonDeep(payload) });
        if (avrEarlyByBuildId.size > 32) {
          const oldestKey = avrEarlyByBuildId.keys().next().value;
          if (oldestKey) avrEarlyByBuildId.delete(oldestKey);
        }
      }

      const cur = avrCheckByNode.get(nid);
      // If we already know a newer explicit build_id for this node, ignore mismatched older event
      if (cur && cur.build_id && buildId && cur.build_id !== buildId && cur.state === "pending") {
        return;
      }

      avrCheckByNode.set(nid, {
        build_id: buildId,
        state: "done",
        result: cloneJsonDeep(payload),
        board: msg.board || cur?.board || null,
        nativeDiagnostics: cur?.nativeDiagnostics || [],
        runToken: cur?.runToken || 0,
      });
      notifyAvrCheckAlert(payload);
      renderAvrCheckUI(nid);
    }

    function clearAvrCheckForNode(nodeId = null, { keepDone = false } = {}) {
      if (nodeId === null) {
        if (keepDone) {
          for (const [k, v] of avrCheckByNode.entries()) {
            if (v?.state === "pending" && !v.result) avrCheckByNode.delete(k);
          }
        } else {
          for (const v of avrCheckByNode.values()) {
            if (v?.build_id) avrSupersededBuildIds.add(v.build_id);
          }
          avrCheckByNode.clear();
          avrUnreadAlertLevel = null;
        }
      } else {
        const nid = String(nodeId);
        const cur = avrCheckByNode.get(nid);
        if (cur) {
          if (keepDone && cur.result) {
            cur.state = "done";
          } else {
            if (cur.build_id) avrSupersededBuildIds.add(cur.build_id);
            avrCheckByNode.delete(nid);
          }
        }
      }
      renderAvrCheckUI();
    }

    function getAvrCheckSnapshot(nodeId = null) {
      const nid = getActiveAvrNodeId(nodeId);
      const prof = getNodeProfileForAvr(nid);
      if (String(prof?.family || "").toLowerCase() !== "avr") return null;
      const rec = avrCheckByNode.get(nid);
      if (!rec || !rec.result) return null;
      return {
        ...cloneJsonDeep(rec.result),
        build_id: rec.build_id || null,
      };
    }

    let boards = [];
    let boardsApiSupported = false;
    let selectedBoardId = "";
    let hasActiveBoard = false;
    let activeDockTab = "code";
    let dockExpanded = false;
    let inspectorReparented = null;
    let activePaletteDrag = null;
    let hasSavedRecentProject = (() => {
      try {
        return window.localStorage.getItem("vhal_has_recent_project") === "1";
      } catch (_e) {
        return false;
      }
    })();
    if (btnOpenRecent && hasSavedRecentProject) {
      btnOpenRecent.disabled = false;
      btnOpenRecent.title = "Mở lại dự án đã lưu gần nhất trong trình duyệt";
    }
    let selectedEngine = "native";
    let isBuildingEmulator = false;
    let isRunInFlight = false;
    let runRequestSeq = 0;
    let buildTimerId = null;
    let buildStartedAt = 0;
    let awaitingEmulatorReady = null;

    // Phase E1 project state
    const projectFiles = new Map(); // path -> content
    let openTabs = [];
    let activeFilePath = "firmware.c";
    let mainFilePath = "firmware.c";
    let isCustomProject = false;
    let projectApiSupported = false;
    let resolvedWiring = null;
    let localIgnoredFiles = [];
    let lastIgnoredCombined = [];
    let persistProjectTimer = null;
    let vhalJsonAnalyzeTimer = null;
    let wiringCheckTimer = null;
    let wiringCheckSeq = 0;
    let systemCheckTimer = null;
    let systemCheckSeq = 0;
    let electricalCheckTimer = null;
    let electricalCheckSeq = 0;
    const livePowerByNode = new Map(); // nodeId -> latest WS power_status (§26.5)
    let powerRenderRafId = null;
    let lastFeasibilityReport = null;
    let lastFeasibilityMarkdown = "";
    // Phase G4a/G4b (§27.5 & §28.5): Radio (ESP-NOW), Wi-Fi/TCP/UDP, MQTT state
    const liveRadioByNode = new Map(); // nodeId -> { node, mac, on, channel, peers, tx, rx, fail, last_fail }
    const liveNetByNode = new Map(); // nodeId -> { node, state, ssid, ip, rssi, socks: [...] }
    const MAX_MQTT_ITEMS = 1500;
    const mqttLogItems = [];
    let mqttFilterTopic = "";
    let netRenderRafId = null;
    let lastCopiedMacText = "";
    let wifiModalAps = [];
    let analyzeSeq = 0;
    let lastAnalysisErrors = [];
    let lastRunKey = null;
    let shouldResyncSensorsOnReady = false;

    let allLabs = [];
    let labsApiSupported = false;
    let filteredLabs = [];
    let selectedLabId = null;
    let activeLabContext = false;
    let projectOverridesLabWiring = false;
    let isGrading = false;
    let activeGradeId = null;
    let isCancellingGrade = false;
    let allExamples = [...FALLBACK_EXAMPLES];
    let examples = [...FALLBACK_EXAMPLES];
    let currentExampleIdx = 0;
    let isEditorDirty = false;
    let currentFwState = "stopped";
    let ws = null;
    let wsReconnectTimer = null;
    let wsReconnectDelay = 1000;

    // Phase G1 (§23.6): per-node runtime states, engines, serial log, input/output caches
    const nodeFwStates = new Map(); // nodeId -> { state, message, engine, emuName, inFlight }
    const nodeEngines = new Map(); // nodeId -> "native" | "emulator"
    const nodeLastRunKeys = new Map(); // nodeId -> string
    const nodeShouldResync = new Map(); // nodeId -> boolean
    const nodeInputStates = new Map(); // nodeId -> object
    const nodeOutputSnapshots = new Map(); // nodeId -> { lcd, oled, servos: [0,0], rgb, seg7, tone, rtc }
    const nodeSerialLogs = []; // [{ node, text, raw }]
    let serialFilterNode = "__all__";
    let pendingBoardAddResolve = null;
    const isFileProtocol = window.location.protocol === "file:" || !window.location.host;
    const urlParams = new URLSearchParams(window.location.search);
    const startInMockMode = urlParams.get("mock") === "1";

    const serialHistory = [];
    let serialHistoryIdx = -1;

    /* ---------- High-Throughput rAF Serial Buffer (O(1) tracking) ---------- */
    const MAX_SERIAL_CHARS = 60000;
    const MAX_SERIAL_LINES = 2000;
    const serialNodes = []; // [{ node, chars, lines }]
    let serialDomChars = 0;
    let serialDomLines = 0;

    const pendingSerialChunks = []; // [{ text, raw, chars, lines }]
    let pendingSerialChars = 0;
    let pendingSerialLines = 0;
    let serialRafId = null;
    let isProgrammaticScroll = false;

    function queueSerial(text, raw = false) {
      if (typeof text !== "string" || text.length === 0) return;
      if (typeof onSerialOutputReceived === "function") onSerialOutputReceived();
      const isRaw = Boolean(raw);
      const chars = text.length;
      const lines = countNewlines(text);

      const last = pendingSerialChunks[pendingSerialChunks.length - 1];
      if (last && last.raw === isRaw && last.chars < 8192) {
        last.text += text;
        last.chars += chars;
        last.lines += lines;
      } else {
        pendingSerialChunks.push({ text, raw: isRaw, chars, lines });
      }
      pendingSerialChars += chars;
      pendingSerialLines += lines;

      // Drop oldest pending chunks in memory if flood exceeds capacity before next frame
      while (
        pendingSerialChunks.length > 1 &&
        (pendingSerialChars > MAX_SERIAL_CHARS || pendingSerialLines > MAX_SERIAL_LINES)
      ) {
        const dropped = pendingSerialChunks.shift();
        pendingSerialChars -= dropped.chars;
        pendingSerialLines -= dropped.lines;
      }

      if (serialRafId === null) {
        serialRafId = requestAnimationFrame(flushSerialBuffer);
      }
    }

    function flushSerialBuffer() {
      serialRafId = null;
      if (pendingSerialChunks.length === 0) return;

      const frag = document.createDocumentFragment();
      while (pendingSerialChunks.length > 0) {
        const chunk = pendingSerialChunks.shift();
        let text = chunk.text;
        let chars = chunk.chars;
        let lines = chunk.lines;

        if (chars > MAX_SERIAL_CHARS) {
          text = text.slice(-MAX_SERIAL_CHARS);
          chars = text.length;
          lines = countNewlines(text);
        }

        let domNode;
        if (chunk.raw) {
          const span = document.createElement("span");
          span.className = "raw";
          span.appendChild(document.createTextNode(text));
          domNode = span;
        } else {
          domNode = document.createTextNode(text);
        }

        frag.appendChild(domNode);
        serialNodes.push({ node: domNode, chars, lines });
        serialDomChars += chars;
        serialDomLines += lines;
      }
      pendingSerialChars = 0;
      pendingSerialLines = 0;

      serialOutput.appendChild(frag);

      // Evict oldest DOM nodes in O(1) without reading serialOutput.textContent
      while (
        serialNodes.length > 1 &&
        (serialDomChars > MAX_SERIAL_CHARS || serialDomLines > MAX_SERIAL_LINES)
      ) {
        const oldest = serialNodes.shift();
        oldest.node.remove();
        serialDomChars -= oldest.chars;
        serialDomLines -= oldest.lines;
      }

      if (chkAutoscroll.checked) {
        isProgrammaticScroll = true;
        serialOutput.scrollTop = serialOutput.scrollHeight;
        isProgrammaticScroll = false;
      }
    }

    function clearSerial() {
      if (serialRafId !== null) {
        cancelAnimationFrame(serialRafId);
        serialRafId = null;
      }
      pendingSerialChunks.length = 0;
      pendingSerialChars = 0;
      pendingSerialLines = 0;
      serialNodes.length = 0;
      serialDomChars = 0;
      serialDomLines = 0;
      serialOutput.textContent = "";
      nodeSerialLogs.length = 0;
    }

    function getNodeDisplayName(nodeId) {
      if (!store?.isMultiMode?.()) return nodeId || "main";
      const found = store.nodes().find((n) => n.id === nodeId);
      return found?.name || nodeId || "main";
    }

    function syncSerialNodeDropdown() {
      if (!serialNodeSelect) return;
      const isMulti = Boolean(store?.isMultiMode?.());
      serialNodeSelect.hidden = !isMulti;
      if (!isMulti) {
        serialFilterNode = "__all__";
        return;
      }
      const list = store.nodes();
      const validVals = new Set(["__all__", ...list.map((n) => n.id)]);
      if (!validVals.has(serialFilterNode)) serialFilterNode = "__all__";

      const sig = list.map((n) => `${n.id}:${n.name}`).join("|");
      if (serialNodeSelect.dataset.sig !== sig) {
        serialNodeSelect.dataset.sig = sig;
        serialNodeSelect.textContent = "";
        const allOpt = document.createElement("option");
        allOpt.value = "__all__";
        allOpt.textContent = "Tất cả";
        serialNodeSelect.appendChild(allOpt);
        for (const n of list) {
          const opt = document.createElement("option");
          opt.value = n.id;
          opt.textContent = n.name && n.name !== n.id ? `${n.name} (${n.id})` : n.id;
          serialNodeSelect.appendChild(opt);
        }
      }
      serialNodeSelect.value = serialFilterNode;
    }

    function formatPrefixedSerialChunk(nodeId, text) {
      const prefix = `[${getNodeDisplayName(nodeId)}] `;
      const parts = String(text).split("\n");
      let out = "";
      for (let i = 0; i < parts.length; i++) {
        const seg = parts[i];
        const hasNl = i < parts.length - 1;
        if (seg.length > 0) {
          out += `${prefix}${seg}${hasNl ? "\n" : ""}`;
        } else if (hasNl) {
          out += "\n";
        }
      }
      return out;
    }

    function queueNodeSerial(nodeId, text, raw = false) {
      if (typeof text !== "string" || text.length === 0) return;
      const nid = nodeId || (store?.getFirstNodeId?.() || "main");
      nodeSerialLogs.push({ node: nid, text, raw: Boolean(raw) });
      while (nodeSerialLogs.length > 2000) nodeSerialLogs.shift();

      if (!store?.isMultiMode?.()) {
        queueSerial(text, raw);
        return;
      }
      syncSerialNodeDropdown();
      if (serialFilterNode === "__all__") {
        queueSerial(formatPrefixedSerialChunk(nid, text), raw);
      } else if (serialFilterNode === nid) {
        queueSerial(text, raw);
      }
    }

    function rerenderFilteredSerial() {
      if (serialRafId !== null) {
        cancelAnimationFrame(serialRafId);
        serialRafId = null;
      }
      pendingSerialChunks.length = 0;
      pendingSerialChars = 0;
      pendingSerialLines = 0;
      serialNodes.length = 0;
      serialDomChars = 0;
      serialDomLines = 0;
      serialOutput.textContent = "";

      const isMulti = Boolean(store?.isMultiMode?.());
      for (const entry of nodeSerialLogs) {
        if (!isMulti) {
          queueSerial(entry.text, entry.raw);
        } else if (serialFilterNode === "__all__") {
          queueSerial(formatPrefixedSerialChunk(entry.node, entry.text), entry.raw);
        } else if (serialFilterNode === entry.node) {
          queueSerial(entry.text, entry.raw);
        }
      }
    }

    if (serialNodeSelect) {
      serialNodeSelect.addEventListener("change", () => {
        serialFilterNode = serialNodeSelect.value || "__all__";
        rerenderFilteredSerial();
      });
    }

    /* ---------- Phase G3 (§25.4 & §25.5): Bus Monitor (I2C / CAN) ---------- */
    const MAX_BUS_ITEMS = 2000;
    const MAX_BUS_RENDER_ROWS = 250;
    const busLogsByBus = new Map(); // busId -> { items: Array<object>, serverDropped: number, localDropped: number, nodeIds: Set<string> }
    const busLastRenderedByBus = new Map(); // busId -> { items: Array<object>, serverDropped: number, localDropped: number }
    let selectedBusId = "";
    let busPaused = false;
    let busPausedSnapshot = null;
    let busFilterNode = "__all__";
    let busFilterDevice = "__all__";
    let busFilterAddr = "";
    let busRenderTimerId = null;
    let busRenderRafId = null;
    let busRenderDirty = false;
    let busRenderLastMs = 0;

    function isSpiBusId(busId) {
      return String(busId || "").startsWith("spi-");
    }

    function formatSpiHz(hz) {
      const n = Number(hz);
      if (!Number.isFinite(n) || n <= 0) return "-";
      if (n >= 1000000) {
        const mhz = n / 1000000;
        return `${Number.isInteger(mhz) ? mhz : Number(mhz.toFixed(2))} MHz`;
      }
      if (n >= 1000) {
        const khz = n / 1000;
        return `${Number.isInteger(khz) ? khz : Number(khz.toFixed(1))} kHz`;
      }
      return `${Math.round(n)} Hz`;
    }

    function formatSpiHex(hexStr, totalLen) {
      const clean = typeof hexStr === "string" ? hexStr.trim().toUpperCase() : "";
      if (typeof totalLen === "number" && Number.isFinite(totalLen) && totalLen >= 0) {
        return `${clean || "-"} … (${totalLen} B)`;
      }
      return clean || "-";
    }

    function getOrCreateBusRecord(busId) {
      const key = String(busId || "").trim();
      if (!key) return null;
      let rec = busLogsByBus.get(key);
      if (!rec) {
        rec = { items: [], serverDropped: 0, localDropped: 0, nodeIds: new Set() };
        busLogsByBus.set(key, rec);
      }
      return rec;
    }

    function hexStringToAscii(hexStr) {
      const clean = String(hexStr || "").replace(/[^0-9a-fA-F]/g, "");
      if (clean.length < 2) return "";
      let out = "";
      for (let i = 0; i + 1 < clean.length; i += 2) {
        const code = parseInt(clean.slice(i, i + 2), 16);
        out += code >= 0x20 && code <= 0x7e ? String.fromCharCode(code) : ".";
      }
      return out;
    }

    function formatMacAsCode(macStr) {
      const clean = String(macStr || "").trim().toUpperCase();
      const parts = clean.split(":");
      if (parts.length !== 6) return "";
      return `{${parts.map((p) => `0x${p}`).join(", ")}}`;
    }

    function resolveMacForNode(nodeId) {
      const nid = String(nodeId || "").trim();
      if (!nid) return "";
      const live = liveRadioByNode.get(nid);
      if (live?.mac) return String(live.mac).toUpperCase();
      return store?.getNodeMac?.(nid) || "";
    }

    function resolveNodeForMac(macStr) {
      const target = String(macStr || "").trim().toUpperCase();
      if (!target) return "";
      for (const [nid, st] of liveRadioByNode.entries()) {
        if (String(st?.mac || "").toUpperCase() === target) return nid;
      }
      const sysNodes = store?.systemReport?.nodes;
      if (Array.isArray(sysNodes)) {
        const hit = sysNodes.find((n) => String(n?.mac || "").toUpperCase() === target);
        if (hit?.id) return hit.id;
      }
      return "";
    }

    function formatBusItemAddr(item) {
      if (!item || typeof item !== "object") return { label: "-", tokens: [] };
      const tokens = [];
      if (typeof item.dst === "string" && item.dst.trim() !== "") {
        const dstUp = item.dst.trim().toUpperCase();
        const isBcast = dstUp === "FF:FF:FF:FF:FF:FF";
        const flags = [];
        if (item.enc) flags.push("ENC");
        if (isBcast) flags.push("BCAST");
        tokens.push(dstUp.toLowerCase(), dstUp.replace(/:/g, "").toLowerCase());
        if (isBcast) tokens.push("broadcast", "bcast");
        if (item.enc) tokens.push("enc");
        return { label: flags.length > 0 ? `${dstUp} ${flags.join("/")}` : dstUp, tokens };
      }
      if (item.addr !== undefined && item.addr !== null && item.addr !== "") {
        const num = typeof item.addr === "number" ? item.addr : parseInt(String(item.addr), 10);
        if (Number.isFinite(num)) {
          const hexPlain = num.toString(16).toUpperCase().padStart(2, "0");
          const hex = `0x${hexPlain}`;
          tokens.push(hex.toLowerCase(), hexPlain.toLowerCase(), String(num));
          return { label: hex, tokens };
        }
        const raw = String(item.addr);
        tokens.push(raw.toLowerCase());
        return { label: raw, tokens };
      }
      if (item.id !== undefined && item.id !== null && item.id !== "") {
        const num = typeof item.id === "number" ? item.id : parseInt(String(item.id), 10);
        if (Number.isFinite(num)) {
          const pad = item.ext ? 8 : 3;
          const hexPlain = num.toString(16).toUpperCase().padStart(pad, "0");
          const hex = `0x${hexPlain}`;
          tokens.push(hex.toLowerCase(), hexPlain.toLowerCase(), String(num));
          const flags = [];
          if (item.ext) flags.push("EXT");
          if (item.rtr) flags.push("RTR");
          return { label: flags.length > 0 ? `${hex} ${flags.join("/")}` : hex, tokens };
        }
        const raw = String(item.id);
        tokens.push(raw.toLowerCase());
        return { label: raw, tokens };
      }
      return { label: "-", tokens };
    }

    function formatBusItemData(item) {
      const wr = typeof item?.wr === "string" ? item.wr.trim() : "";
      const hex = typeof item?.hex === "string" ? item.hex.trim() : "";
      let hexLabel = "-";
      if (wr && hex) hexLabel = `W:${wr.toUpperCase()} R:${hex.toUpperCase()}`;
      else if (wr) hexLabel = `W:${wr.toUpperCase()}`;
      else if (hex) hexLabel = hex.toUpperCase();
      else if (item?.rtr) hexLabel = "(RTR)";

      const asciiSrc = hex || wr;
      const ascii = asciiSrc ? hexStringToAscii(asciiSrc) : "";
      return { hexLabel, ascii: ascii || "-" };
    }

    function collectAvailableBusIds() {
      const ids = [];
      const seen = new Set();
      const pushId = (id) => {
        const key = String(id || "").trim();
        if (!key || seen.has(key)) return;
        seen.add(key);
        ids.push(key);
      };
      if (store?.links) {
        for (const link of store.links()) {
          if (link?.status?.bus?.id) pushId(link.status.bus.id);
        }
      }
      const hasRadio =
        Array.from(liveRadioByNode.values()).some((st) => st?.on || st?.tx > 0 || st?.rx > 0 || st?.fail > 0) ||
        (store?.systemReport?.radio?.nodes || []).some((r) => r?.uses_espnow) ||
        (store?.systemReport?.nodes || []).some((n) => n?.radio === true);
      if (hasRadio) pushId("espnow");
      for (const k of busLogsByBus.keys()) pushId(k);
      return ids;
    }

    function syncBusControlsOptions() {
      const busIds = collectAvailableBusIds();
      if (!selectedBusId || (busIds.length > 0 && !busIds.includes(selectedBusId))) {
        selectedBusId = busIds[0] || "";
      }
      if (busSelect) {
        const busSig = busIds.join("|");
        if (busSelect.dataset.sig !== busSig) {
          busSelect.dataset.sig = busSig;
          busSelect.textContent = "";
          if (busIds.length === 0) {
            const opt = document.createElement("option");
            opt.value = "";
            opt.textContent = "(Chưa có bus)";
            busSelect.appendChild(opt);
          } else {
            for (const bid of busIds) {
              const opt = document.createElement("option");
              opt.value = bid;
              opt.textContent = bid;
              busSelect.appendChild(opt);
            }
          }
        }
        if (busSelect.value !== selectedBusId) {
          busSelect.value = selectedBusId;
        }
      }

      if (busFilterDeviceSelect) {
        const isSpi = isSpiBusId(selectedBusId);
        busFilterDeviceSelect.hidden = !isSpi;
        if (!isSpi) {
          busFilterDevice = "__all__";
          busFilterDeviceSelect.value = "__all__";
        }
      }

      if (busFilterNodeSelect) {
        const nodeIds = new Set();
        if (store?.nodes) {
          for (const n of store.nodes()) {
            if (n?.id) nodeIds.add(n.id);
          }
        }
        const rec = selectedBusId ? busLogsByBus.get(selectedBusId) : null;
        if (rec?.nodeIds) {
          for (const nid of rec.nodeIds) nodeIds.add(nid);
        }
        const prev = busFilterNode;
        const nodeSig = Array.from(nodeIds).join("|");
        if (busFilterNodeSelect.dataset.sig !== nodeSig) {
          busFilterNodeSelect.dataset.sig = nodeSig;
          busFilterNodeSelect.textContent = "";
          const allOpt = document.createElement("option");
          allOpt.value = "__all__";
          allOpt.textContent = "Tất cả node";
          busFilterNodeSelect.appendChild(allOpt);
          for (const nid of nodeIds) {
            const opt = document.createElement("option");
            opt.value = nid;
            opt.textContent = nid;
            busFilterNodeSelect.appendChild(opt);
          }
        }
        if (prev !== "__all__" && nodeIds.has(prev)) {
          busFilterNodeSelect.value = prev;
        } else {
          busFilterNode = "__all__";
          busFilterNodeSelect.value = "__all__";
        }
      }
    }

    function matchesBusFilters(item, isSpi = isSpiBusId(selectedBusId)) {
      if (!item || typeof item !== "object") return false;
      if (isSpi && busFilterDevice && busFilterDevice !== "__all__") {
        if (busFilterDevice === "__none__") {
          if (item.to !== null && item.to !== undefined) return false;
        } else {
          const direct = String(item.to || "") === busFilterDevice;
          const inSel =
            Array.isArray(item.selected) &&
            item.selected.some((s) => String(s?.dev || "") === busFilterDevice);
          if (!direct && !inSel) return false;
        }
      }
      if (busFilterNode && busFilterNode !== "__all__") {
        const fromMatch = String(item.from || "") === busFilterNode;
        const toMatch = Array.isArray(item.to)
          ? item.to.some((t) => String(t) === busFilterNode)
          : String(item.to || "") === busFilterNode;
        const dstNodeMatch =
          typeof item.dst === "string" && resolveNodeForMac(item.dst) === busFilterNode;
        if (!fromMatch && !toMatch && !dstNodeMatch) return false;
      }
      const qRaw = String(busFilterAddr || "").trim().toLowerCase();
      if (qRaw) {
        if (isSpi) {
          const hay = [
            item.to == null ? "(không cs)" : String(item.to),
            item.cs || "",
            item.hex || "",
            item.rx || "",
            `m${item.mode ?? ""}`,
          ]
            .join(" ")
            .toLowerCase();
          if (!hay.includes(qRaw)) return false;
        } else {
          const qNoPrefix = qRaw.startsWith("0x") ? qRaw.slice(2) : qRaw;
          const { label, tokens } = formatBusItemAddr(item);
          const hit =
            label.toLowerCase().includes(qRaw) ||
            tokens.some((tok) => tok.includes(qRaw) || (qNoPrefix && tok.includes(qNoPrefix)));
          if (!hit) return false;
        }
      }
      return true;
    }

    function updateBusHeaderMode(isSpi) {
      if (!busLogHeader) return;
      const wantSpi = Boolean(isSpi);
      const curSpi = busLogHeader.classList.contains("is-spi-mode");
      if (curSpi === wantSpi && busLogHeader.children.length === (wantSpi ? 7 : 6)) return;
      busLogHeader.classList.toggle("is-spi-mode", wantSpi);
      busLogHeader.textContent = "";
      const cols = wantSpi
        ? [
            ["Thời gian", "Simulation time (ms)"],
            ["Thiết bị", "SPI device"],
            ["CS", "Chip Select pin"],
            ["TX hex", "MOSI TX hex"],
            ["RX hex", "MISO RX hex"],
            ["Mode", "SPI mode (CPOL/CPHA)"],
            ["Tần số", "SCK frequency"],
          ]
        : [
            ["Thời gian", "Timestamp"],
            ["Từ → Đến", "From → To"],
            ["Addr / ID / MAC", "Address / ID / MAC"],
            ["Hex", "Payload hex"],
            ["ASCII", "ASCII preview"],
            ["TT", "Status", "bus-col-ack"],
          ];
      for (const [text, title, cls] of cols) {
        const sp = document.createElement("span");
        sp.textContent = text;
        if (title) sp.title = title;
        if (cls) sp.className = cls;
        busLogHeader.appendChild(sp);
      }
    }

    function captureBusPausedSnapshot() {
      const snap = new Map();
      for (const [bid, rec] of busLogsByBus.entries()) {
        const last = busLastRenderedByBus.get(bid);
        if (last) {
          snap.set(bid, {
            items: last.items.slice(),
            serverDropped: last.serverDropped,
            localDropped: last.localDropped,
          });
        } else {
          snap.set(bid, {
            items: rec.items.slice(),
            serverDropped: rec.serverDropped,
            localDropped: rec.localDropped,
          });
        }
      }
      busPausedSnapshot = snap;
    }

    function cancelScheduledBusLogRender() {
      if (busRenderTimerId !== null) {
        clearTimeout(busRenderTimerId);
        busRenderTimerId = null;
      }
      if (busRenderRafId !== null) {
        cancelAnimationFrame(busRenderRafId);
        busRenderRafId = null;
      }
      busRenderDirty = false;
    }

    function scheduleBusLogRender() {
      if (busPaused) return;
      if (!busLogList || busLogList.offsetParent === null) {
        const rec = selectedBusId ? busLogsByBus.get(selectedBusId) : null;
        const totalDropped = rec ? rec.serverDropped + rec.localDropped : 0;
        if (busDroppedBadge) {
          busDroppedBadge.hidden = totalDropped <= 0;
          const nextDropText = `Bỏ qua: ${totalDropped}`;
          if (busDroppedBadge.textContent !== nextDropText) busDroppedBadge.textContent = nextDropText;
        }
        return;
      }
      busRenderDirty = true;
      if (busRenderRafId !== null || busRenderTimerId !== null) return;
      const now = performance.now();
      const elapsed = now - busRenderLastMs;
      const runRaf = () => {
        busRenderTimerId = null;
        if (busPaused || !busRenderDirty) return;
        busRenderRafId = requestAnimationFrame(() => {
          busRenderRafId = null;
          if (busPaused || !busRenderDirty) return;
          busRenderDirty = false;
          renderBusLog();
        });
      };
      if (elapsed >= 100) {
        runRaf();
      } else {
        busRenderTimerId = setTimeout(runRaf, Math.max(1, Math.ceil(100 - elapsed)));
      }
    }

    function renderBusLog({ force = false } = {}) {
      if (!busLogList) return;
      if (busPaused && !force) {
        return;
      }
      if (force) cancelScheduledBusLogRender();
      busRenderLastMs = performance.now();
      busRenderDirty = false;
      const isSpi = isSpiBusId(selectedBusId);
      updateBusHeaderMode(isSpi);
      if (busFilterDeviceSelect) busFilterDeviceSelect.hidden = !isSpi;
      const rec =
        busPaused && busPausedSnapshot
          ? selectedBusId
            ? busPausedSnapshot.get(selectedBusId) || null
            : null
          : selectedBusId
          ? busLogsByBus.get(selectedBusId)
          : null;
      const allItems = rec ? rec.items : [];
      const totalDropped = rec ? rec.serverDropped + rec.localDropped : 0;
      if (!busPaused && selectedBusId && rec) {
        busLastRenderedByBus.set(selectedBusId, {
          items: allItems.slice(),
          serverDropped: rec.serverDropped,
          localDropped: rec.localDropped,
        });
      }

      if (busDroppedBadge) {
        if (totalDropped > 0) {
          busDroppedBadge.hidden = false;
          busDroppedBadge.textContent = `Bỏ qua: ${totalDropped}`;
        } else {
          busDroppedBadge.hidden = true;
          busDroppedBadge.textContent = "Bỏ qua: 0";
        }
      }

      const filtered = allItems.filter((it) => matchesBusFilters(it, isSpi));
      if (busStatsBadge) {
        busStatsBadge.textContent =
          filtered.length !== allItems.length
            ? `${filtered.length}/${allItems.length} mục`
            : `${allItems.length} mục`;
      }

      busLogList.textContent = "";
      if (filtered.length === 0) {
        if (busEmptyHint) {
          busEmptyHint.hidden = false;
          busEmptyHint.textContent =
            allItems.length > 0
              ? "Không có mục nào khớp bộ lọc hiện tại."
              : "Chưa có khung I2C / CAN / ESP-NOW / SPI nào được ghi nhận trên bus.";
          busLogList.appendChild(busEmptyHint);
        }
        return;
      }

      const visibleRows =
        filtered.length > MAX_BUS_RENDER_ROWS ? filtered.slice(-MAX_BUS_RENDER_ROWS) : filtered;
      const frag = document.createDocumentFragment();
      if (isSpi) {
        for (const it of visibleRows) {
          const hasConflict = Array.isArray(it.selected) && it.selected.length > 1;
          const row = document.createElement("div");
          row.className = `bus-log-row is-spi-mode${hasConflict ? " is-nack" : ""}`;

          const tCol = document.createElement("span");
          tCol.className = "bus-col-time";
          const tVal = Number(it.t);
          tCol.textContent = Number.isFinite(tVal) ? `${Math.round(tVal)}ms` : String(it.t ?? "-");
          tCol.title = "Thời gian đồng hồ mô phỏng (ms)";

          const devCol = document.createElement("span");
          if (hasConflict) {
            devCol.className = "bus-col-dev is-conflict";
            devCol.textContent = it.selected.map((s) => s.dev).join(" + ");
            devCol.title = "Xung đột CS: hai thiết bị cùng được chọn";
          } else if (it.to === null || it.to === undefined) {
            devCol.className = "bus-col-dev is-no-cs";
            devCol.textContent = "(không CS)";
            devCol.title = "Không có thiết bị nào được kéo CS thấp";
          } else {
            devCol.className = "bus-col-dev";
            devCol.textContent = String(it.to);
            devCol.title = String(it.to);
          }

          const csCol = document.createElement("span");
          csCol.className = "bus-col-cs";
          csCol.textContent = hasConflict
            ? it.selected.map((s) => s.cs).join(",")
            : it.cs
            ? String(it.cs)
            : "-";

          const txCol = document.createElement("span");
          txCol.className = "bus-col-hex";
          const txText = formatSpiHex(it.hex, it.len);
          txCol.textContent = txText;
          txCol.title = txText;

          const rxCol = document.createElement("span");
          rxCol.className = "bus-col-hex";
          const rxText = formatSpiHex(it.rx, it.len);
          rxCol.textContent = rxText;
          rxCol.title = rxText;

          const modeCol = document.createElement("span");
          modeCol.className = "bus-col-mode";
          modeCol.textContent = `M${it.mode ?? 0}${it.lsb ? " LSB" : ""}`;
          modeCol.title = `SPI Mode ${it.mode ?? 0}${it.lsb ? " · LSB-first" : " · MSB-first"}`;

          const hzCol = document.createElement("span");
          hzCol.className = "bus-col-hz";
          hzCol.textContent = formatSpiHz(it.hz);
          hzCol.title = Number.isFinite(Number(it.hz)) ? `${it.hz} Hz` : "";

          row.append(tCol, devCol, csCol, txCol, rxCol, modeCol, hzCol);
          frag.appendChild(row);
        }
        busLogList.appendChild(frag);
        const wrap = busLogList.parentElement;
        if (wrap) wrap.scrollTop = wrap.scrollHeight;
        return;
      }

      for (const it of visibleRows) {
        const row = document.createElement("div");
        const isEspnowItem = selectedBusId === "espnow" || typeof it.dst === "string";
        const hasAckField = typeof it.ack === "boolean";
        const hasOkField = typeof it.ok === "boolean";
        const isFail = (hasAckField && !it.ack) || (hasOkField && !it.ok);
        row.className = `bus-log-row${isFail ? " is-nack" : ""}`;

        const tCol = document.createElement("span");
        tCol.className = "bus-col-time";
        const tVal = Number(it.t);
        tCol.textContent = Number.isFinite(tVal) ? `${Math.round(tVal)}ms` : String(it.t ?? "-");

        const dirCol = document.createElement("span");
        dirCol.className = "bus-col-dir";
        let dirLabel = "";
        if (isEspnowItem) {
          const fromId = it.from || "?";
          const fromMac = resolveMacForNode(fromId);
          const fromPart = fromMac ? `${fromId} (${fromMac})` : fromId;
          const dstUp = String(it.dst || "").toUpperCase();
          const isBcast = dstUp === "FF:FF:FF:FF:FF:FF";
          let toPart = "";
          if (isBcast) {
            const recvList = Array.isArray(it.to) && it.to.length ? it.to.join(",") : "*";
            toPart = `${recvList} (${dstUp})`;
          } else if (Array.isArray(it.to) && it.to.length > 0) {
            toPart = `${it.to.join(",")} (${dstUp})`;
          } else {
            const guessed = resolveNodeForMac(dstUp);
            toPart = guessed ? `${guessed} (${dstUp})` : dstUp || "?";
          }
          dirLabel = `${fromPart} → ${toPart}`;
        } else {
          const toText = Array.isArray(it.to) ? (it.to.length ? it.to.join(",") : "*") : (it.to || "*");
          dirLabel = `${it.from || "?"} → ${toText}`;
        }
        dirCol.textContent = dirLabel;
        dirCol.title = dirLabel;

        const addrCol = document.createElement("span");
        addrCol.className = "bus-col-addr";
        addrCol.textContent = formatBusItemAddr(it).label;

        const { hexLabel, ascii } = formatBusItemData(it);
        const hexCol = document.createElement("span");
        hexCol.className = "bus-col-hex";
        hexCol.textContent = hexLabel;
        hexCol.title = hexLabel;

        const asciiCol = document.createElement("span");
        asciiCol.className = "bus-col-ascii";
        asciiCol.textContent = ascii;
        asciiCol.title = ascii;

        const ackCol = document.createElement("span");
        ackCol.className = "bus-col-ack";
        const badge = document.createElement("span");
        if (hasAckField) {
          badge.className = `bus-ack-badge ${it.ack ? "is-ack" : "is-nack"}`;
          badge.textContent = it.ack ? "ACK" : "NACK";
        } else if (hasOkField) {
          badge.className = `bus-ack-badge ${it.ok ? "is-ok" : "is-nack"}`;
          badge.textContent = it.ok ? "OK" : "FAIL";
        } else {
          badge.className = "bus-ack-badge is-ok";
          badge.textContent = "OK";
        }
        ackCol.appendChild(badge);

        row.append(tCol, dirCol, addrCol, hexCol, asciiCol, ackCol);
        frag.appendChild(row);
      }
      busLogList.appendChild(frag);
      const wrap = busLogList.parentElement;
      if (wrap) wrap.scrollTop = wrap.scrollHeight;
    }

    function ingestBusLog(msg) {
      if (!msg || typeof msg !== "object") return;
      const busId = String(msg.bus || "").trim();
      if (!busId) return;
      const rec = getOrCreateBusRecord(busId);
      if (!rec) return;
      const incoming = Array.isArray(msg.items) ? msg.items : [];
      if (typeof msg.dropped === "number" && Number.isFinite(msg.dropped) && msg.dropped > 0) {
        rec.serverDropped += Math.trunc(msg.dropped);
      }
      for (const item of incoming) {
        if (item && typeof item === "object") {
          rec.items.push(item);
          if (item.from) rec.nodeIds.add(String(item.from));
          if (Array.isArray(item.to)) {
            for (const t of item.to) if (t) rec.nodeIds.add(String(t));
          } else if (item.to) {
            rec.nodeIds.add(String(item.to));
          }
        }
      }
      if (rec.items.length > MAX_BUS_ITEMS) {
        const overflow = rec.items.length - MAX_BUS_ITEMS;
        rec.items.splice(0, overflow);
        rec.localDropped += overflow;
      }
      if (busId === "espnow" && incoming.length > 0) {
        const latest = incoming[incoming.length - 1];
        scene3d?.flashEspnowPacket?.(latest);
        workbench2d?.flashEspnowPacket?.(latest);
      }
      if (!selectedBusId) selectedBusId = busId;
      if (busPaused) return;
      syncBusControlsOptions();
      if (busId === selectedBusId) {
        scheduleBusLogRender();
      }
    }

    function clearBusLog(busId = selectedBusId) {
      const key = String(busId || selectedBusId || "").trim();
      if (!key) return;
      const rec = busLogsByBus.get(key);
      if (rec) {
        rec.items.length = 0;
        rec.serverDropped = 0;
        rec.localDropped = 0;
        rec.nodeIds?.clear();
      }
      if (busPausedSnapshot) {
        busPausedSnapshot.set(key, { items: [], serverDropped: 0, localDropped: 0 });
      }
      busLastRenderedByBus.delete(key);
      cancelScheduledBusLogRender();
      renderBusLog({ force: true });
    }

    function resetBusLogs() {
      cancelScheduledBusLogRender();
      busLogsByBus.clear();
      busLastRenderedByBus.clear();
      selectedBusId = "";
      busPaused = false;
      busPausedSnapshot = null;
      busFilterNode = "__all__";
      busFilterDevice = "__all__";
      busFilterAddr = "";
      if (busFilterDeviceSelect) {
        busFilterDeviceSelect.value = "__all__";
        busFilterDeviceSelect.hidden = true;
      }
      if (busFilterAddrInput) busFilterAddrInput.value = "";
      if (btnBusPause) {
        btnBusPause.textContent = "⏸ Tạm dừng";
        btnBusPause.setAttribute("aria-pressed", "false");
        btnBusPause.classList.remove("is-paused");
      }
      syncBusControlsOptions();
      renderBusLog({ force: true });
    }

    function openBusMonitorFor(busId) {
      const key = String(busId || "").trim();
      if (key) {
        getOrCreateBusRecord(key);
        selectedBusId = key;
      }
      syncBusControlsOptions();
      if (busSelect && selectedBusId) busSelect.value = selectedBusId;
      renderBusLog({ force: true });
      openDockTab("bus", { expand: true });
    }

    if (busSelect) {
      busSelect.addEventListener("change", () => {
        selectedBusId = busSelect.value || "";
        syncBusControlsOptions();
        renderBusLog({ force: true });
      });
    }
    if (busFilterNodeSelect) {
      busFilterNodeSelect.addEventListener("change", () => {
        busFilterNode = busFilterNodeSelect.value || "__all__";
        renderBusLog({ force: true });
      });
    }
    if (busFilterDeviceSelect) {
      busFilterDeviceSelect.addEventListener("change", () => {
        busFilterDevice = busFilterDeviceSelect.value || "__all__";
        renderBusLog({ force: true });
      });
    }
    if (busFilterAddrInput) {
      busFilterAddrInput.addEventListener("input", () => {
        busFilterAddr = busFilterAddrInput.value || "";
        renderBusLog({ force: true });
      });
    }
    if (btnBusPause) {
      btnBusPause.addEventListener("click", () => {
        busPaused = !busPaused;
        btnBusPause.setAttribute("aria-pressed", String(busPaused));
        btnBusPause.classList.toggle("is-paused", busPaused);
        btnBusPause.textContent = busPaused ? "▶ Tiếp tục" : "⏸ Tạm dừng";
        if (busPaused) {
          cancelScheduledBusLogRender();
          captureBusPausedSnapshot();
        } else {
          busPausedSnapshot = null;
          syncBusControlsOptions();
          renderBusLog({ force: true });
        }
      });
    }
    if (btnBusClear) {
      btnBusClear.addEventListener("click", () => clearBusLog(selectedBusId));
    }

    // Pause auto-scroll if user scrolls up; resume when scrolled back to bottom
    serialOutput.addEventListener("scroll", () => {
      if (isProgrammaticScroll) return;
      const distFromBottom =
        serialOutput.scrollHeight - serialOutput.scrollTop - serialOutput.clientHeight;
      if (distFromBottom > 32 && chkAutoscroll.checked) {
        chkAutoscroll.checked = false;
      } else if (distFromBottom <= 8 && !chkAutoscroll.checked) {
        chkAutoscroll.checked = true;
      }
    });

    // Initialize Virtual Hardware Board
    const board = new window.VirtualBoard({
      onSendEvent: sendClientEvent,
      isShortcutBlocked: () => {
        const active = document.activeElement;
        if (!active) return false;
        const tag = active.tagName;
        return tag === "TEXTAREA" || tag === "INPUT" || tag === "SELECT" || active.isContentEditable;
      },
    });

    const demoSim = new DemoSimulator(handleBoardMessage);

    /* ---------- Status Badge & Compiler Log (separated) ---------- */
    function setWsIndicator(mode, label) {
      if (wsIndicator) {
        wsIndicator.classList.remove("ws-connected", "ws-disconnected", "ws-demo");
        wsIndicator.classList.add(`ws-${mode}`);
        wsIndicator.title = `${label} (Server Connection)`;
      }
      if (wsLabel) wsLabel.textContent = label;
      if (sbWsStatusEl) {
        sbWsStatusEl.classList.remove("is-connected", "is-disconnected", "is-demo");
        sbWsStatusEl.classList.add(`is-${mode}`);
        sbWsStatusEl.title = `${label} (Server Connection)`;
      }
      if (sbWsTextEl) sbWsTextEl.textContent = label;
    }

    function setCompilerLogCollapsed(collapsed) {
      compilerLogCollapsed = Boolean(collapsed);
      if (compilerPanel) {
        compilerPanel.classList.toggle("is-collapsed", compilerLogCollapsed);
      }
      if (btnToggleCompilerLog) {
        btnToggleCompilerLog.setAttribute("aria-expanded", String(!compilerLogCollapsed));
      }
    }

    let lastSystemCheckLogText = null;
    let lastSystemCheckStatusText = null;

    function setCompilerLog(kind, text, { fromSystemCheck = false } = {}) {
      compilerPanel.classList.remove("has-error", "has-warning", "has-success");
      if (kind === "error") {
        compilerPanel.classList.add("has-error");
        setCompilerLogCollapsed(false);
      } else if (kind === "warning") {
        compilerPanel.classList.add("has-warning");
      } else if (kind === "success") {
        compilerPanel.classList.add("has-success");
      }
      const str = String(text ?? "");
      compilerLog.textContent = str;
      lastSystemCheckLogText = fromSystemCheck ? str : null;
    }

    function clearSystemCheckStatusLine() {
      if (lastSystemCheckStatusText !== null && statusDetail && statusDetail.textContent === lastSystemCheckStatusText) {
        statusDetail.textContent = "";
      }
      lastSystemCheckStatusText = null;
    }

    function clearSystemCheckFeedback(okLogText = "Hệ thống nhiều board và dây nối hợp lệ.") {
      clearSystemCheckStatusLine();
      if (lastSystemCheckLogText !== null && compilerLog && compilerLog.textContent === lastSystemCheckLogText) {
        setCompilerLog("info", okLogText);
      } else {
        lastSystemCheckLogText = null;
      }
    }

    function updateBuildTimeDisplay(elapsedMs = null, { compiling = false } = {}) {
      if (!sbBuildTimeEl) return;
      if (compiling) {
        const sec = Math.max(1, Math.floor((elapsedMs || 0) / 1000));
        sbBuildTimeEl.textContent = `Build ${sec}s…`;
        return;
      }
      if (elapsedMs !== null && Number.isFinite(elapsedMs) && elapsedMs >= 0) {
        lastBuildDurationMs = elapsedMs;
        const sec = elapsedMs / 1000;
        sbBuildTimeEl.textContent = sec < 10 ? `Build ${sec.toFixed(1)}s` : `Build ${Math.round(sec)}s`;
      } else if (lastBuildDurationMs !== null) {
        const sec = lastBuildDurationMs / 1000;
        sbBuildTimeEl.textContent = sec < 10 ? `Build ${sec.toFixed(1)}s` : `Build ${Math.round(sec)}s`;
      } else {
        sbBuildTimeEl.textContent = "—";
      }
    }

    function stopBuildTimer({ recordElapsed = false } = {}) {
      if (recordElapsed && buildStartedAt > 0) {
        updateBuildTimeDisplay(Math.max(0, performance.now() - buildStartedAt));
        buildStartedAt = 0;
      }
      if (buildTimerId !== null) {
        clearInterval(buildTimerId);
        buildTimerId = null;
      }
    }

    function startBuildTimer(isEmu) {
      stopBuildTimer();
      buildStartedAt = performance.now();
      updateBuildTimeDisplay(1000, { compiling: true });
      buildTimerId = setInterval(() => {
        if (currentFwState !== "compiling") {
          stopBuildTimer();
          return;
        }
        const elapsedMs = performance.now() - buildStartedAt;
        const elapsedSec = Math.max(1, Math.floor(elapsedMs / 1000));
        updateBuildTimeDisplay(elapsedMs, { compiling: true });
        statusDetail.textContent = isEmu
          ? `Đang build / biên dịch firmware thật… (${elapsedSec}s)`
          : `Đang build / biên dịch firmware… (${elapsedSec}s)`;
      }, 1000);
    }

    function updateRunButtonAvailability() {
      if (!btnRun) return;
      const noBoard = !hasActiveBoard && !demoSim.active && !isFileProtocol && !startInMockMode;
      const anyCompiling = store?.isMultiMode?.()
        ? Array.from(nodeFwStates.values()).some((s) => s.state === "compiling" || s.inFlight)
        : currentFwState === "compiling" || isRunInFlight;
      const sysBroken = Boolean(store?.systemCorrupt);
      const sysErrs = store?.isMultiMode?.() && store?.getSystemErrors ? store.getSystemErrors() : [];
      const hasSysErr = sysErrs.length > 0;
      btnRun.disabled = noBoard || anyCompiling || sysBroken || hasSysErr;
      btnRun.title = sysBroken
        ? "system.json bị lỗi — sửa file trước khi chạy"
        : hasSysErr
        ? sysErrs[0]
        : noBoard
        ? EMPTY_BOARD_RUN_TIP
        : "Chạy (Run) — Ctrl+Enter";
    }

    function updateSystemLinkStatusUI() {
      if (!systemLinkStatusPill) return;
      if (!store?.isMultiMode?.()) {
        systemLinkStatusPill.hidden = true;
        systemLinkStatusPill.textContent = "";
        systemLinkStatusPill.classList.remove("is-warn", "is-error");
        if (typeof updateToolsIndicatorsAndStatusBar === "function") updateToolsIndicatorsAndStatusBar();
        return;
      }
      const sysErrs = store.getSystemErrors ? store.getSystemErrors() : [];
      const sysWarns = store.getSystemWarnings ? store.getSystemWarnings() : [];
      const allLinks = store.links ? store.links() : [];
      const conflictLink = allLinks.find((l) => l.status?.state === "conflict");
      const warnLink = allLinks.find((l) =>
        ["baud_mismatch", "bitrate_mismatch", "nack", "timeout", "no_ack", "incomplete"].includes(l.status?.state)
      );
      const noGndLink = allLinks.find((l) => l.status?.state === "no_gnd");

      systemLinkStatusPill.classList.remove("is-warn", "is-error");
      if (sysErrs.length > 0) {
        systemLinkStatusPill.hidden = false;
        systemLinkStatusPill.classList.add("is-error");
        systemLinkStatusPill.textContent = `✕ ${sysErrs[0]}`;
        systemLinkStatusPill.title = sysErrs.join("\n");
        systemLinkStatusPill.onclick = () => openDockTab("wiring", { expand: true });
      } else if (conflictLink) {
        const msg = conflictLink.status?.message || `Xung đột trên dây ${conflictLink.id}`;
        systemLinkStatusPill.hidden = false;
        systemLinkStatusPill.classList.add("is-error");
        systemLinkStatusPill.textContent = `✕ ${msg}`;
        systemLinkStatusPill.title = msg;
        systemLinkStatusPill.onclick = () => store.selectLink?.(conflictLink.id);
      } else if (warnLink) {
        const msg = warnLink.status?.message || `Cảnh báo trên dây ${warnLink.id}`;
        systemLinkStatusPill.hidden = false;
        systemLinkStatusPill.classList.add("is-warn");
        systemLinkStatusPill.textContent = `⚠ ${msg}`;
        systemLinkStatusPill.title = msg;
        systemLinkStatusPill.onclick = () => store.selectLink?.(warnLink.id);
      } else if (noGndLink || sysWarns.length > 0) {
        const msg = noGndLink?.status?.message || sysWarns[0];
        systemLinkStatusPill.hidden = false;
        systemLinkStatusPill.classList.add("is-warn");
        systemLinkStatusPill.textContent = `⚠ ${msg}`;
        systemLinkStatusPill.title = sysWarns.length > 0 ? sysWarns.join("\n") : msg;
        systemLinkStatusPill.onclick = () => {
          if (noGndLink) store.selectLink?.(noGndLink.id);
          else openDockTab("wiring", { expand: true });
        };
      } else {
        systemLinkStatusPill.hidden = true;
        systemLinkStatusPill.textContent = "";
        systemLinkStatusPill.title = "";
        systemLinkStatusPill.onclick = null;
      }
      updateRunButtonAvailability();
      syncBusControlsOptions();
      if (typeof updateToolsIndicatorsAndStatusBar === "function") updateToolsIndicatorsAndStatusBar();
    }

    function formatNodeStateVi(state) {
      if (state === "running") return "đang chạy";
      if (state === "compiling") return "đang biên dịch";
      if (state === "error") return "lỗi";
      return "đã dừng";
    }

    function formatFwStateLabelVi(state) {
      if (state === "running") return "Đang chạy";
      if (state === "compiling") return "Đang biên dịch…";
      if (state === "error") return "Lỗi";
      return "Đã dừng";
    }

    function updateMultiStatusBadge() {
      if (!store?.isMultiMode?.()) return;
      const nodeList = store.nodes();
      const states = nodeList.map((n) => {
        const st = nodeFwStates.get(n.id)?.state || "stopped";
        return { id: n.id, state: st };
      });
      const anyCompiling = states.some((s) => s.state === "compiling");
      const anyError = states.some((s) => s.state === "error");
      const anyRunning = states.some((s) => s.state === "running");
      const overall = anyCompiling ? "compiling" : anyError ? "error" : anyRunning ? "running" : "stopped";
      const prevOverall = currentFwState;
      currentFwState = overall;

      fwStatusBadge.classList.remove("status-compiling", "status-running", "status-stopped", "status-error");
      fwStatusBadge.classList.add(`status-${overall}`, "is-multi-status");
      fwStatusText.dataset.state = overall;
      fwStatusText.textContent = states.map((s) => `${s.id}: ${formatNodeStateVi(s.state)}`).join(" · ");
      fwStatusBadge.title = fwStatusText.textContent;

      if (overall === "running" && prevOverall !== "running" && !hasAutoOpenedSerialThisSession && !demoSim.active) {
        hasAutoOpenedSerialThisSession = true;
        if (typeof openRightDrawer === "function") openRightDrawer("serial");
      } else if (overall === "error" && prevOverall !== "error") {
        if (typeof openRightDrawer === "function") openRightDrawer("code");
        setCompilerLogCollapsed(false);
      }
      if (typeof onFirmwareRunStateChanged === "function") {
        onFirmwareRunStateChanged(overall, prevOverall);
      }

      updateRunButtonAvailability();
      const activeNid = store.getActiveNodeId();
      const activeSt = nodeFwStates.get(activeNid)?.state || "stopped";
      board.setPowerLed(activeSt === "running");
      board.setRtcRunning(activeSt === "running");
    }

    function setNodeFirmwareStatus(nodeId, state, message) {
      const normalized = ["compiling", "running", "stopped", "error"].includes(state)
        ? state
        : "stopped";
      const nid = nodeId || (store?.getFirstNodeId?.() || "main");
      const prev = nodeFwStates.get(nid) || { state: "stopped", message: "", engine: "native", emuName: null, inFlight: false };
      prev.state = normalized;
      if (typeof message === "string") prev.message = message;
      nodeFwStates.set(nid, prev);
      if (normalized === "stopped" || normalized === "error") {
        if (livePowerByNode.delete(nid)) scheduleRenderPowerTab();
      }

      if (!store?.isMultiMode?.()) {
        fwStatusBadge.classList.remove("is-multi-status");
        setFirmwareStatus(normalized, message);
        return;
      }

      updateMultiStatusBadge();
      const locMsg = localizeStatusMessageVi(message, normalized);
      if (locMsg !== "") {
        statusDetail.textContent = `[${nid}] ${locMsg.split("\n")[0].slice(0, 82)}`;
        if (normalized === "error") {
          setCompilerLog("error", `[${nid}] ${message}`);
          if (typeof openRightDrawer === "function") openRightDrawer("code");
        }
      }
    }

    function localizeStatusMessageVi(msg, normalizedState) {
      if (typeof msg !== "string") return "";
      const raw = msg.trim();
      if (!raw) return "";
      const fwStop = raw.match(/^(?:firmware\s+)?stopped(?:\s+by\s+user)?(?:\s*\(([^)]+)\))?\.?$/i);
      if (fwStop) return fwStop[1] ? `Đã dừng (${fwStop[1]})` : "Đã dừng";
      const fwRun = raw.match(/^(?:firmware\s+)?running(?:\s*\(([^)]+)\))?\.?$/i);
      if (fwRun) return fwRun[1] ? `Đang chạy (${fwRun[1]})` : "Đang chạy";
      const fwReady = raw.match(/^(?:firmware\s+)?ready(?:\s*\(([^)]+)\))?\.?$/i);
      if (fwReady) return fwReady[1] ? `Sẵn sàng (${fwReady[1]})` : "Sẵn sàng";
      const fwComp = raw.match(/^(?:firmware\s+)?compil(?:ing|ation)(?:\s*\(([^)]+)\))?\.{0,3}$/i);
      if (fwComp) return fwComp[1] ? `Đang biên dịch (${fwComp[1]})…` : "Đang biên dịch…";
      const emuReady = raw.match(/^(.+?)\s+ready$/i);
      if (emuReady) return `${emuReady[1]} sẵn sàng`;
      if (normalizedState === "stopped" && /^exited with code 0$/i.test(raw)) return "Đã dừng";
      return raw;
    }

    function setFirmwareStatus(state, message) {
      const normalized = ["compiling", "running", "stopped", "error"].includes(state)
        ? state
        : "stopped";
      const localizedMsg = localizeStatusMessageVi(message, normalized);
      const prevState = currentFwState;
      currentFwState = normalized;
      if (normalized === "stopped" || normalized === "error") {
        if (livePowerByNode.size > 0) {
          livePowerByNode.clear();
          scheduleRenderPowerTab();
        }
      }

      if (normalized !== "compiling") {
        stopBuildTimer({ recordElapsed: prevState === "compiling" && (normalized === "running" || normalized === "error") });
      }

      fwStatusBadge.classList.remove(
        "status-compiling",
        "status-running",
        "status-stopped",
        "status-error",
        "is-multi-status"
      );
      fwStatusBadge.classList.add(`status-${normalized}`);
      fwStatusText.dataset.state = normalized;
      fwStatusText.textContent = formatFwStateLabelVi(normalized);
      fwStatusBadge.title = `Trạng thái firmware: ${fwStatusText.textContent} (${normalized})`;

      updateRunButtonAvailability();
      board.setPowerLed(normalized === "running");
      board.setRtcRunning(normalized === "running");

      if (normalized === "compiling" && isBuildingEmulator) {
        statusDetail.textContent = "Đang build / biên dịch firmware thật…";
      } else if (normalized === "running" && awaitingEmulatorReady) {
        statusDetail.textContent = `Đang khởi động ${awaitingEmulatorReady}…`;
      } else if (localizedMsg !== "") {
        const curDetail = (statusDetail.textContent || "").trim();
        const isRedundantStopped =
          normalized === "stopped" &&
          prevState === "stopped" &&
          curDetail !== "" &&
          !/^(firmware stopped\.?|stopped|đã dừng|sẵn sàng\.?)$/i.test(curDetail);
        if (!isRedundantStopped) {
          statusDetail.textContent = localizedMsg.split("\n")[0].slice(0, 90);
        }
        // Only overwrite compiler-log on error status (so warnings from /api/run are never wiped by ready/running/stopped)
        if (normalized === "error") {
          setCompilerLog("error", message);
        }
      } else {
        const curDetail = (statusDetail.textContent || "").trim();
        const preserveDetail =
          normalized === "stopped" &&
          prevState === "stopped" &&
          curDetail !== "" &&
          !/^(firmware stopped\.?|stopped|đã dừng|sẵn sàng\.?)$/i.test(curDetail);
        if (!preserveDetail) {
          statusDetail.textContent = fwStatusText.textContent;
        }
      }

      // §30.2 #3: Auto-open Serial on first successful Run of session; auto-open Code + log on compile error
      if (normalized === "running" && prevState !== "running" && !hasAutoOpenedSerialThisSession && !demoSim.active) {
        hasAutoOpenedSerialThisSession = true;
        if (typeof openRightDrawer === "function") openRightDrawer("serial");
      } else if (normalized === "error" && prevState !== "error") {
        if (typeof openRightDrawer === "function") openRightDrawer("code");
        setCompilerLogCollapsed(false);
      }
      if (typeof onFirmwareRunStateChanged === "function") {
        onFirmwareRunStateChanged(normalized, prevState);
      }
    }

    function getNodeOutputSnap(nodeId) {
      const nid = nodeId || "main";
      let snap = nodeOutputSnapshots.get(nid);
      if (!snap) {
        snap = { lcd: null, oled: null, servos: new Array(18).fill(0), rgb: null, seg7: null, tone: 0, rtc: null, ws2812: null, max7219: null };
        nodeOutputSnapshots.set(nid, snap);
      }
      return snap;
    }

    function isOnlyNodeWithPartType(nodeId, types) {
      if (!store?.isMultiMode?.()) return true;
      const typeSet = new Set(types);
      const owners = new Set();
      for (const inst of store.scene.instances || []) {
        if (inst.slot && typeSet.has(inst.type)) {
          owners.add(inst.node || store.getFirstNodeId());
        }
      }
      return owners.size <= 1 && (owners.size === 0 || owners.has(nodeId));
    }

    /* ---------- Incoming Event Router ---------- */
    function handleBoardMessage(msg) {
      if (!msg || typeof msg !== "object") return;
      const isMulti = Boolean(store?.isMultiMode?.());
      const msgNode = msg.node || (store?.getFirstNodeId?.() || "main");
      const activeNid = isMulti ? store.getActiveNodeId() : "main";
      const forActiveBoard = !isMulti || msgNode === activeNid;

      switch (msg.type) {
        case "ready": {
          stopBuildTimer();
          isBuildingEmulator = false;
          awaitingEmulatorReady = null;
          if (forActiveBoard) board.resetOutputs();
          scene3d?.onHardwareState({ type: "reset", node: msgNode });
          const emuLabel = msg.emulator ? getEmulatorDisplayName(msg.emulator) : null;
          if (forActiveBoard) board.setEmulatorBadge(emuLabel);
          if (isMulti) {
            setNodeFirmwareStatus(msgNode, "running", emuLabel ? `${emuLabel} sẵn sàng` : "Sẵn sàng");
          } else {
            setFirmwareStatus("running", emuLabel ? `${emuLabel} sẵn sàng` : "Sẵn sàng");
          }
          if (demoSim.active) {
            const [adc0, adc1] = board.getAdcValues();
            sendClientEvent({ type: "adc", ch: 0, val: adc0 });
            sendClientEvent({ type: "adc", ch: 1, val: adc1 });
          } else if (isMulti ? nodeShouldResync.get(msgNode) : shouldResyncSensorsOnReady) {
            if (isMulti) nodeShouldResync.set(msgNode, false);
            else shouldResyncSensorsOnReady = false;
            if (forActiveBoard) {
              const ns = isMulti ? store.getNodeState(msgNode) : null;
              const prof = ns ? ns.profile : getSelectedBoardProfile();
              const hasPins = Boolean(prof && Array.isArray(prof.pins) && prof.pins.length > 0);
              const activeWiring = isMulti
                ? store.getWiringObject(msgNode)
                : resolvedWiring || (hasPins ? store?.getWiringObject?.() : null) || prof?.wiring || null;
              for (const ev of board.getCurrentSensorEvents(activeWiring)) {
                sendClientEvent(isMulti ? { ...ev, node: msgNode } : ev);
              }
            }
          }
          break;
        }
        case "status": {
          const nodeInFlight = isMulti ? Boolean(nodeFwStates.get(msgNode)?.inFlight) : isRunInFlight;
          // Ignore transient "stopped" broadcast when /api/run stops the previous process before compiling
          if (nodeInFlight && msg.state === "stopped") {
            if (forActiveBoard) board.resetOutputs();
            scene3d?.onHardwareState({ type: "reset", node: msgNode });
            break;
          }
          if (msg.state === "stopped" || msg.state === "error") {
            if (!isMulti) {
              stopBuildTimer();
              isBuildingEmulator = false;
              awaitingEmulatorReady = null;
            }
            if (forActiveBoard) board.setEmulatorBadge(null);
          } else if (msg.state === "compiling") {
            if (forActiveBoard) board.setEmulatorBadge(null);
          }
          if (isMulti) {
            setNodeFirmwareStatus(msgNode, msg.state, msg.message);
          } else {
            setFirmwareStatus(msg.state, msg.message);
          }
          if (msg.state === "compiling") {
            getNodeOutputSnap(msgNode).ws2812 = null;
            getNodeOutputSnap(msgNode).max7219 = null;
            if (forActiveBoard) board.resetOutputs({ keepWs2812: false, keepMax7219: false });
            scene3d?.onHardwareState({ type: "reset", keepWs2812: false, keepMax7219: false, node: msgNode });
            workbench2d?.onHardwareState?.({ type: "reset", keepWs2812: false, keepMax7219: false, node: msgNode });
          } else if (msg.state === "stopped") {
            if (forActiveBoard) board.resetOutputs({ keepWs2812: true, keepMax7219: true });
            scene3d?.onHardwareState({ type: "reset", keepWs2812: true, keepMax7219: true, node: msgNode });
            workbench2d?.onHardwareState?.({ type: "reset", keepWs2812: true, keepMax7219: true, node: msgNode });
          }
          const resyncFlag = isMulti ? Boolean(nodeShouldResync.get(msgNode)) : shouldResyncSensorsOnReady;
          if (msg.input_state && typeof msg.input_state === "object" && !nodeInFlight && !resyncFlag) {
            nodeInputStates.set(msgNode, msg.input_state);
            if (forActiveBoard) board.applyInputState(msg.input_state);
            if (msg.input_state.bme280 && typeof msg.input_state.bme280 === "object") {
              scene3d?.onHardwareState?.({ type: "bme280", ...msg.input_state.bme280, node: msgNode });
            }
            if (msg.input_state.bh1750 && typeof msg.input_state.bh1750 === "object") {
              scene3d?.onHardwareState?.({ type: "bh1750", ...msg.input_state.bh1750, node: msgNode });
            }
            if (msg.input_state.ads1115 && typeof msg.input_state.ads1115 === "object") {
              scene3d?.onHardwareState?.({ type: "ads1115", ...msg.input_state.ads1115, node: msgNode });
            }
            if (msg.input_state.ina219 && typeof msg.input_state.ina219 === "object") {
              scene3d?.onHardwareState?.({ type: "ina219", ...msg.input_state.ina219, node: msgNode });
            }
            if (Array.isArray(msg.input_state.ds18b20)) {
              scene3d?.onHardwareState?.({ type: "ds18b20", temps: msg.input_state.ds18b20, node: msgNode });
              workbench2d?.onHardwareState?.({ type: "ds18b20", temps: msg.input_state.ds18b20, node: msgNode });
            }
            if (msg.input_state.mcp3008 && typeof msg.input_state.mcp3008 === "object") {
              const fullMcp = forActiveBoard
                ? { ...board.mcp3008State }
                : { ch0: 0, ch1: 0, ch2: 0, ch3: 0, ch4: 0, ch5: 0, ch6: 0, ch7: 0, ...msg.input_state.mcp3008 };
              scene3d?.onHardwareState?.({ type: "mcp3008", ...fullMcp, node: msgNode });
            }
          }
          break;
        }
        case "gpio": {
          let gpioPin = msg.pin;
          if (typeof gpioPin === "string" && store) {
            const w = isMulti ? store.getWiringObject(msgNode) : store.vhal?.wiring;
            const leds = Array.isArray(w?.leds) ? w.leds : [];
            const idx = leds.findIndex((p) => String(p || "").toUpperCase() === gpioPin.toUpperCase());
            if (idx >= 0) gpioPin = idx;
          }
          if (forActiveBoard) board.setGpio(gpioPin, msg.val);
          scene3d?.onHardwareState({
            type: "gpio",
            pin: gpioPin,
            val: msg.val,
            endpoint: msg.endpoint || (typeof msg.pin === "string" ? msg.pin : null),
            node: msgNode,
          });
          break;
        }
        case "pwm": {
          let pwmPin = msg.pin;
          if (typeof pwmPin === "string" && store) {
            const w = isMulti ? store.getWiringObject(msgNode) : store.vhal?.wiring;
            const leds = Array.isArray(w?.leds) ? w.leds : [];
            const idx = leds.findIndex((p) => String(p || "").toUpperCase() === pwmPin.toUpperCase());
            if (idx >= 0) pwmPin = idx;
          }
          if (forActiveBoard) board.setPwm(pwmPin, msg.duty);
          scene3d?.onHardwareState({
            type: "pwm",
            pin: pwmPin,
            duty: msg.duty,
            endpoint: msg.endpoint || (typeof msg.pin === "string" ? msg.pin : null),
            node: msgNode,
          });
          break;
        }
        case "oled":
          getNodeOutputSnap(msgNode).oled = msg.data;
          if (forActiveBoard || isOnlyNodeWithPartType(msgNode, ["oled"])) {
            board.renderOled(msg.data);
          }
          scene3d?.onHardwareState({ type: "oled", node: msgNode });
          break;
        case "seg7":
          getNodeOutputSnap(msgNode).seg7 = { data: msg.data, on: msg.on };
          if (forActiveBoard) board.setSeg7(msg.data, msg.on);
          scene3d?.onHardwareState({ type: "seg7", data: msg.data, on: msg.on, node: msgNode });
          break;
        case "tone":
          getNodeOutputSnap(msgNode).tone = msg.freq;
          if (forActiveBoard) board.setTone(msg.freq);
          scene3d?.onHardwareState({ type: "tone", freq: msg.freq, node: msgNode });
          break;
        case "lcd":
          getNodeOutputSnap(msgNode).lcd = msg;
          if (forActiveBoard || isOnlyNodeWithPartType(msgNode, ["lcd1602", "lcd2004"])) {
            board.setLcd(msg);
          }
          scene3d?.onHardwareState({ type: "lcd", node: msgNode });
          break;
        case "servo": {
          const sid = Number(msg.id);
          const sus = Number(msg.us) || 0;
          if (Number.isInteger(sid) && sid >= 0 && sid < 18 && sus > 0) {
            getNodeOutputSnap(msgNode).servos[sid] = sus;
          }
          if (forActiveBoard || isOnlyNodeWithPartType(msgNode, ["servo"])) {
            board.setServo(sid, sus);
          }
          scene3d?.onHardwareState({
            type: "servo",
            id: sid,
            us: sus,
            endpoint: msg.endpoint || null,
            freq: msg.freq,
            node: msgNode,
          });
          break;
        }
        case "rgb":
          getNodeOutputSnap(msgNode).rgb = { r: msg.r, g: msg.g, b: msg.b };
          if (forActiveBoard) board.setRgb(msg.r, msg.g, msg.b);
          scene3d?.onHardwareState({ type: "rgb", r: msg.r, g: msg.g, b: msg.b, node: msgNode });
          break;
        case "rtc":
          getNodeOutputSnap(msgNode).rtc = msg;
          if (forActiveBoard) board.setRtc(msg);
          break;
        case "motor":
          if (forActiveBoard) board.setMotor(msg.id, msg.dir, msg.duty, msg.brake);
          scene3d?.onHardwareState({ type: "motor", id: msg.id, dir: msg.dir, duty: msg.duty, brake: msg.brake, node: msgNode });
          break;
        case "stepper":
          if (forActiveBoard) board.setStepper(msg.id, msg.pos, msg.deg);
          scene3d?.onHardwareState({ type: "stepper", id: msg.id, pos: msg.pos, deg: msg.deg, node: msgNode });
          break;
        case "sr595":
          if (forActiveBoard) board.setSr595(msg.id, msg.q);
          scene3d?.onHardwareState({ type: "sr595", id: msg.id, q: msg.q, node: msgNode });
          break;
        case "btn":
          if (forActiveBoard) board.setButtonInput(msg.id, msg.state);
          scene3d?.onHardwareState({ type: "btn", id: msg.id, state: msg.state, node: msgNode });
          break;
        case "adc":
          if (forActiveBoard) board.setAdcInput(msg.ch, msg.val);
          scene3d?.onHardwareState({ type: "adc", ch: msg.ch, val: msg.val, node: msgNode });
          break;
        case "temp":
          if (forActiveBoard) board.setTempInput(msg.val);
          scene3d?.onHardwareState({ type: "temp", val: msg.val, node: msgNode });
          break;
        case "dht":
          if (forActiveBoard) board.setDhtInput(msg.temp, msg.hum);
          break;
        case "distance":
          if (forActiveBoard) board.setDistanceInput(msg.mm);
          break;
        case "weight":
          if (forActiveBoard) board.setWeightInput(msg.ch, msg.mg);
          break;
        case "bme280":
          if (forActiveBoard) board.setBme280Input(msg);
          scene3d?.onHardwareState?.({ type: "bme280", temp: msg.temp, hum: msg.hum, press: msg.press, node: msgNode });
          break;
        case "bh1750":
          if (forActiveBoard) board.setBh1750Input(msg);
          scene3d?.onHardwareState?.({ type: "bh1750", lux: msg.lux, node: msgNode });
          break;
        case "ads1115":
          if (forActiveBoard) board.setAds1115Input(msg);
          scene3d?.onHardwareState?.({ type: "ads1115", a0: msg.a0, a1: msg.a1, a2: msg.a2, a3: msg.a3, node: msgNode });
          break;
        case "ina219":
          if (forActiveBoard) board.setIna219Input(msg);
          scene3d?.onHardwareState?.({ type: "ina219", bus_mv: msg.bus_mv, current_ma: msg.current_ma, node: msgNode });
          break;
        case "ds18b20": {
          if (Array.isArray(msg.temps)) {
            if (forActiveBoard) board.setDs18b20Input(msg.temps);
            scene3d?.onHardwareState?.({ type: "ds18b20", temps: msg.temps, node: msgNode });
            workbench2d?.onHardwareState?.({ type: "ds18b20", temps: msg.temps, node: msgNode });
          } else if (Number.isInteger(Number(msg.id)) && Number.isFinite(Number(msg.temp))) {
            const id = Number(msg.id);
            const temp = Math.round(Number(msg.temp));
            if (forActiveBoard && id >= 0 && id < board.ds18b20Sensors) {
              const nextArr = board.ds18b20Temps.slice();
              nextArr[id] = temp;
              board.setDs18b20Input(nextArr);
            }
            scene3d?.onHardwareState?.({ type: "ds18b20", id, temp, node: msgNode });
            workbench2d?.onHardwareState?.({ type: "ds18b20", id, temp, node: msgNode });
          }
          break;
        }
        case "ws2812":
          getNodeOutputSnap(msgNode).ws2812 = { pixels: msg.pixels, ts: msg.ts };
          if (forActiveBoard || isOnlyNodeWithPartType(msgNode, ["ws2812"])) {
            board.setWs2812(msg.pixels, msg.ts);
          }
          scene3d?.onHardwareState?.({ type: "ws2812", pixels: msg.pixels, ts: msg.ts, node: msgNode });
          workbench2d?.onHardwareState?.({ type: "ws2812", pixels: msg.pixels, ts: msg.ts, node: msgNode });
          break;
        case "max7219":
          getNodeOutputSnap(msgNode).max7219 = { mods: msg.mods, ts: msg.ts };
          if (forActiveBoard || isOnlyNodeWithPartType(msgNode, ["max7219"])) {
            board.setMax7219(msg.mods, msg.ts);
          }
          scene3d?.onHardwareState?.({ type: "max7219", mods: msg.mods, ts: msg.ts, node: msgNode });
          workbench2d?.onHardwareState?.({ type: "max7219", mods: msg.mods, ts: msg.ts, node: msgNode });
          break;
        case "mcp3008": {
          if (forActiveBoard) board.setMcp3008Input(msg);
          const mcpSnap = forActiveBoard ? board.mcp3008State : msg;
          scene3d?.onHardwareState?.({ type: "mcp3008", ...mcpSnap, node: msgNode });
          break;
        }
        case "inputs":
        case "input_state":
        case "state": {
          const nodeInFlight = isMulti ? Boolean(nodeFwStates.get(msgNode)?.inFlight) : isRunInFlight;
          const resyncFlag = isMulti ? Boolean(nodeShouldResync.get(msgNode)) : shouldResyncSensorsOnReady;
          if (nodeInFlight || resyncFlag) {
            if (isMulti) nodeShouldResync.set(msgNode, true);
            else shouldResyncSensorsOnReady = true;
            break;
          }
          nodeInputStates.set(msgNode, msg);
          if (forActiveBoard) board.applyInputState(msg);
          if (msg.joysticks && typeof msg.joysticks === "object") {
            for (let ji = 0; ji < 2; ji++) {
              const rec = Array.isArray(msg.joysticks) ? msg.joysticks[ji] : msg.joysticks[String(ji)];
              scene3d?.onHardwareState?.({
                type: "joystick",
                id: ji,
                x: rec?.x ?? 2048,
                y: rec?.y ?? 2048,
                node: msgNode,
              });
            }
          }
          if (msg.bme280 && typeof msg.bme280 === "object") {
            scene3d?.onHardwareState?.({ type: "bme280", ...msg.bme280, node: msgNode });
          }
          if (msg.bh1750 && typeof msg.bh1750 === "object") {
            scene3d?.onHardwareState?.({ type: "bh1750", ...msg.bh1750, node: msgNode });
          }
          if (msg.ads1115 && typeof msg.ads1115 === "object") {
            scene3d?.onHardwareState?.({ type: "ads1115", ...msg.ads1115, node: msgNode });
          }
          if (msg.ina219 && typeof msg.ina219 === "object") {
            scene3d?.onHardwareState?.({ type: "ina219", ...msg.ina219, node: msgNode });
          }
          if (Array.isArray(msg.ds18b20)) {
            scene3d?.onHardwareState?.({ type: "ds18b20", temps: msg.ds18b20, node: msgNode });
            workbench2d?.onHardwareState?.({ type: "ds18b20", temps: msg.ds18b20, node: msgNode });
          }
          if (msg.mcp3008 && typeof msg.mcp3008 === "object") {
            const fullMcp = forActiveBoard
              ? { ...board.mcp3008State }
              : { ch0: 0, ch1: 0, ch2: 0, ch3: 0, ch4: 0, ch5: 0, ch6: 0, ch7: 0, ...msg.mcp3008 };
            scene3d?.onHardwareState?.({ type: "mcp3008", ...fullMcp, node: msgNode });
          }
          break;
        }
        case "uart_tx":
          queueNodeSerial(msgNode, msg.text, Boolean(msg.raw));
          break;
        case "uart_activity":
          scene3d?.onHardwareState?.({
            type: "uart_activity",
            node: msgNode,
            port: msg.port || "UART0",
            dir: msg.dir,
          });
          break;
        case "avr_check":
          ingestAvrCheckEvent(msg);
          break;
        case "link_status":
          if (store?.setLinkStatuses) {
            store.setLinkStatuses(Array.isArray(msg.links) ? msg.links : []);
          }
          updateSystemLinkStatusUI();
          if (store?.getSelectedLinkId?.() && !inspectorBodyEl?.contains(document.activeElement)) {
            renderStudioInspector();
          }
          break;
        case "bus_log":
          ingestBusLog(msg);
          break;
        case "power_status":
          ingestPowerStatus(msg);
          break;
        case "radio_status":
          ingestRadioStatus(msg);
          break;
        case "net_status":
          ingestNetStatus(msg);
          break;
        case "mqtt_log":
          ingestMqttLog(msg);
          break;
        case "config_status":
          configController?.ingestConfigStatus?.(msg);
          break;
        case "gpio_cfg":
        case "clock":
        case "pwm_cfg":
          break;
        case "grade_progress":
          handleGradeProgress(msg);
          break;
        default:
          break;
      }
    }

    /* ---------- Outgoing Client Event ---------- */
    function sendClientEvent(payload) {
      if (!payload || typeof payload !== "object") return false;
      const out =
        store?.isMultiMode?.() && !payload.node
          ? { ...payload, node: store.getActiveNodeId() }
          : payload;
      if (demoSim.active) {
        demoSim.handleClientEvent(out);
        return true;
      }
      if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify(out));
        return true;
      }
      return false;
    }

    /* ---------- WebSocket /ws ---------- */
    function connectWebSocket() {
      if (isFileProtocol || startInMockMode) {
        if (!demoSim.active) {
          setWsIndicator("disconnected", "Mất kết nối máy chủ");
        }
        return;
      }
      if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) {
        return;
      }

      const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
      const url = `${proto}//${window.location.host}/ws`;

      try {
        ws = new WebSocket(url);
      } catch (_err) {
        scheduleReconnect();
        return;
      }

      ws.addEventListener("open", () => {
        wsReconnectDelay = 1000;
        if (!demoSim.active) {
          setWsIndicator("connected", "Đã nối máy chủ");
        }
      });

      ws.addEventListener("message", (event) => {
        if (demoSim.active) return;
        try {
          const msg = JSON.parse(event.data);
          handleBoardMessage(msg);
        } catch (_err) {
          // Ignore malformed frame
        }
      });

      ws.addEventListener("close", () => {
        ws = null;
        if (!demoSim.active) {
          board.muteAudio();
          setWsIndicator("disconnected", "Đang nối lại máy chủ…");
        }
        scheduleReconnect();
      });

      ws.addEventListener("error", () => {
        if (ws && ws.readyState === WebSocket.OPEN) {
          ws.close();
        }
      });
    }

    function scheduleReconnect() {
      if (isFileProtocol || wsReconnectTimer !== null) return;
      wsReconnectTimer = setTimeout(() => {
        wsReconnectTimer = null;
        wsReconnectDelay = Math.min(5000, Math.round(wsReconnectDelay * 1.5));
        connectWebSocket();
      }, wsReconnectDelay);
    }

    /* ---------- Code Editor Logic ---------- */
    function updateLineNumbers() {
      const lineCount = codeEditor.value.split("\n").length;
      const lines = [];
      for (let i = 1; i <= lineCount; i++) {
        lines.push(i);
      }
      lineNumbersEl.textContent = lines.join("\n");
      lineNumbersEl.scrollTop = codeEditor.scrollTop;
    }

    function updateCursorMeta() {
      const pos = codeEditor.selectionStart || 0;
      const before = codeEditor.value.slice(0, pos);
      const lines = before.split("\n");
      const ln = lines.length;
      const col = lines[lines.length - 1].length + 1;
      editorCursorEl.textContent = `Ln ${ln}, Col ${col}`;
    }

    function syncActiveFileFromEditor() {
      if (activeFilePath) {
        projectFiles.set(activeFilePath, codeEditor.value);
      }
      if (isCustomProject || projectFiles.size > 1) {
        schedulePersistProject();
      }
      // G4a/G4b (27.3, 28.2): cảnh báo phụ thuộc code (MAC ESP-NOW sai, SSID lạ, HTTPS) -> kiểm lại system khi sửa code
      if (store?.isMultiMode?.() && activeFilePath && /\.(ino|c|cpp|h|hpp)$/i.test(activeFilePath)) {
        scheduleSystemCheck();
      }
      if (activeFilePath === "vhal.json" || activeFilePath === "scene.json") {
        const isSceneEdit = activeFilePath === "scene.json";
        if (activeFilePath === "vhal.json") {
          projectOverridesLabWiring = true;
          activeLabContext = false;
          updateLabWiringNotice();
        }
        clearTimeout(vhalJsonAnalyzeTimer);
        vhalJsonAnalyzeTimer = setTimeout(() => {
          analyzeProject({ promptBoardSwitch: false, parseSceneFromFiles: isSceneEdit });
        }, 300);
      }
    }

    function setEditorCode(code, { syncProject = true } = {}) {
      codeEditor.value = code;
      codeEditor.scrollTop = 0;
      codeEditor.scrollLeft = 0;
      isEditorDirty = false;
      updateLineNumbers();
      updateCursorMeta();
      if (syncProject && activeFilePath) {
        projectFiles.set(activeFilePath, code);
      }
    }

    codeEditor.addEventListener("input", () => {
      isEditorDirty = true;
      updateLineNumbers();
      updateCursorMeta();
      syncActiveFileFromEditor();
      if (typeof scheduleCodePinSync === "function") scheduleCodePinSync();
      configController?.scheduleCheck?.({ sourceEdited: true });
    });

    codeEditor.addEventListener("scroll", () => {
      lineNumbersEl.scrollTop = codeEditor.scrollTop;
    });

    codeEditor.addEventListener("click", updateCursorMeta);
    codeEditor.addEventListener("keyup", updateCursorMeta);

    codeEditor.addEventListener("keydown", (e) => {
      if (e.key === "Tab") {
        e.preventDefault();
        const start = codeEditor.selectionStart;
        const end = codeEditor.selectionEnd;
        const val = codeEditor.value;

        if (e.shiftKey) {
          const lineStart = val.lastIndexOf("\n", start - 1) + 1;
          const lineEndIdx = val.indexOf("\n", end);
          const blockEnd = lineEndIdx === -1 ? val.length : lineEndIdx;
          const block = val.slice(lineStart, blockEnd);
          const lines = block.split("\n");
          let removedTotal = 0;
          let removedFirst = 0;

          const outdented = lines.map((ln, idx) => {
            const match = ln.match(/^( {1,4}|\t)/);
            if (!match) return ln;
            const len = match[0].length;
            removedTotal += len;
            if (idx === 0) removedFirst = len;
            return ln.slice(len);
          });

          if (removedTotal > 0) {
            codeEditor.value = val.slice(0, lineStart) + outdented.join("\n") + val.slice(blockEnd);
            codeEditor.selectionStart = Math.max(lineStart, start - removedFirst);
            codeEditor.selectionEnd = Math.max(lineStart, end - removedTotal);
            isEditorDirty = true;
          }
        } else if (start !== end && val.slice(start, end).includes("\n")) {
          const lineStart = val.lastIndexOf("\n", start - 1) + 1;
          const block = val.slice(lineStart, end);
          const lines = block.split("\n");
          const indented = lines.map((ln) => "    " + ln).join("\n");
          codeEditor.value = val.slice(0, lineStart) + indented + val.slice(end);
          codeEditor.selectionStart = start + 4;
          codeEditor.selectionEnd = end + lines.length * 4;
          isEditorDirty = true;
        } else {
          codeEditor.value = val.slice(0, start) + "    " + val.slice(end);
          codeEditor.selectionStart = codeEditor.selectionEnd = start + 4;
          isEditorDirty = true;
        }

        updateLineNumbers();
        updateCursorMeta();
      } else if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
        e.preventDefault();
        runFirmware();
      } else if (e.key === "Enter") {
        const start = codeEditor.selectionStart;
        const end = codeEditor.selectionEnd;
        const val = codeEditor.value;
        const lineStart = val.lastIndexOf("\n", start - 1) + 1;
        const currentLine = val.slice(lineStart, start);
        const indentMatch = currentLine.match(/^[\t ]*/);
        const indent = indentMatch ? indentMatch[0] : "";
        const extra = currentLine.trimEnd().endsWith("{") ? "    " : "";

        e.preventDefault();
        const insert = "\n" + indent + extra;
        codeEditor.value = val.slice(0, start) + insert + val.slice(end);
        codeEditor.selectionStart = codeEditor.selectionEnd = start + insert.length;
        isEditorDirty = true;
        updateLineNumbers();
        updateCursorMeta();
      }
    });

    /* ---------- Board & Examples Dropdown ---------- */
    function loadSavedBoardId() {
      try {
        return window.localStorage.getItem(STORAGE_KEY_BOARD) || "generic";
      } catch (_err) {
        return "generic";
      }
    }

    function saveBoardId(boardId) {
      try {
        window.localStorage.setItem(STORAGE_KEY_BOARD, boardId);
      } catch (_err) {
        // Ignore storage errors (private mode / blocked storage)
      }
    }

    function getSelectedBoardProfile() {
      if (!hasActiveBoard && boardsApiSupported) return null;
      return boards.find((b) => b.id === selectedBoardId) || null;
    }

    function getBlankStarterCode(boardId) {
      const prof = boards.find((b) => b.id === boardId) || null;
      const fam = String(prof?.family || "").toLowerCase();
      const fw = prof ? getBoardFrameworkKey(prof) : "";
      const isArduino = prof
        ? fw === "arduino" || prof.lang === "cpp" || String(prof.user_file || "").endsWith(".ino")
        : /_arduino$|^uno_|^nano_|^mega/i.test(String(boardId || ""));
      if (isArduino) {
        return `#include <Arduino.h>\n\nvoid setup() {\n    Serial.begin(115200);\n}\n\nvoid loop() {\n    delay(100);\n}\n`;
      }
      if (fam === "stm32f4" || (!fam && /f4\d\d/i.test(String(boardId || "")))) {
        return `#include "stm32f4xx_hal.h"\n\nint main(void)\n{\n    HAL_Init();\n    while (1) {\n        HAL_Delay(100);\n    }\n}\n`;
      }
      if (fam === "stm32l4" || (!fam && /l4\d\d/i.test(String(boardId || "")))) {
        return `#include "stm32l4xx_hal.h"\n\nint main(void)\n{\n    HAL_Init();\n    while (1) {\n        HAL_Delay(100);\n    }\n}\n`;
      }
      if (fam === "stm32f1" || (!fam && /f103|bluepill/i.test(String(boardId || "")))) {
        return `#include "stm32f1xx_hal.h"\n\nint main(void)\n{\n    HAL_Init();\n    while (1) {\n        HAL_Delay(100);\n    }\n}\n`;
      }
      if (fam === "stm32g0" || (!fam && /g0\d\d/i.test(String(boardId || "")))) {
        return `#include "stm32g0xx_hal.h"\n\nvoid SystemClock_Config(void);\nvoid Error_Handler(void);\n\nint main(void)\n{\n    HAL_Init();\n    SystemClock_Config();\n    while (1) {\n        HAL_Delay(100);\n    }\n}\n\nvoid SystemClock_Config(void)\n{\n    RCC_OscInitTypeDef RCC_OscInitStruct = {0};\n    RCC_ClkInitTypeDef RCC_ClkInitStruct = {0};\n    HAL_PWREx_ControlVoltageScaling(PWR_REGULATOR_VOLTAGE_SCALE1);\n    RCC_OscInitStruct.OscillatorType = RCC_OSCILLATORTYPE_HSI;\n    RCC_OscInitStruct.HSIState = RCC_HSI_ON;\n    RCC_OscInitStruct.HSIDiv = RCC_HSI_DIV1;\n    RCC_OscInitStruct.HSICalibrationValue = RCC_HSICALIBRATION_DEFAULT;\n    RCC_OscInitStruct.PLL.PLLState = RCC_PLL_NONE;\n    if (HAL_RCC_OscConfig(&RCC_OscInitStruct) != HAL_OK) Error_Handler();\n    RCC_ClkInitStruct.ClockType = RCC_CLOCKTYPE_HCLK | RCC_CLOCKTYPE_SYSCLK | RCC_CLOCKTYPE_PCLK1;\n    RCC_ClkInitStruct.SYSCLKSource = RCC_SYSCLKSOURCE_HSI;\n    RCC_ClkInitStruct.AHBCLKDivider = RCC_SYSCLK_DIV1;\n    RCC_ClkInitStruct.APB1CLKDivider = RCC_HCLK_DIV1;\n    if (HAL_RCC_ClockConfig(&RCC_ClkInitStruct, FLASH_LATENCY_0) != HAL_OK) Error_Handler();\n}\n\nvoid Error_Handler(void)\n{\n    __disable_irq();\n    while (1) {}\n}\n`;
      }
      if (fam === "stm32g4" || (!fam && /g4\d\d/i.test(String(boardId || "")))) {
        return `#include "stm32g4xx_hal.h"\n\nvoid SystemClock_Config(void);\nvoid Error_Handler(void);\n\nint main(void)\n{\n    HAL_Init();\n    SystemClock_Config();\n    while (1) {\n        HAL_Delay(100);\n    }\n}\n\nvoid SystemClock_Config(void)\n{\n    RCC_OscInitTypeDef RCC_OscInitStruct = {0};\n    RCC_ClkInitTypeDef RCC_ClkInitStruct = {0};\n    HAL_PWREx_ControlVoltageScaling(PWR_REGULATOR_VOLTAGE_SCALE1);\n    RCC_OscInitStruct.OscillatorType = RCC_OSCILLATORTYPE_HSI;\n    RCC_OscInitStruct.HSIState = RCC_HSI_ON;\n    RCC_OscInitStruct.HSICalibrationValue = RCC_HSICALIBRATION_DEFAULT;\n    RCC_OscInitStruct.PLL.PLLState = RCC_PLL_NONE;\n    if (HAL_RCC_OscConfig(&RCC_OscInitStruct) != HAL_OK) Error_Handler();\n    RCC_ClkInitStruct.ClockType = RCC_CLOCKTYPE_HCLK | RCC_CLOCKTYPE_SYSCLK | RCC_CLOCKTYPE_PCLK1 | RCC_CLOCKTYPE_PCLK2;\n    RCC_ClkInitStruct.SYSCLKSource = RCC_SYSCLKSOURCE_HSI;\n    RCC_ClkInitStruct.AHBCLKDivider = RCC_SYSCLK_DIV1;\n    RCC_ClkInitStruct.APB1CLKDivider = RCC_HCLK_DIV1;\n    RCC_ClkInitStruct.APB2CLKDivider = RCC_HCLK_DIV1;\n    if (HAL_RCC_ClockConfig(&RCC_ClkInitStruct, FLASH_LATENCY_0) != HAL_OK) Error_Handler();\n}\n\nvoid Error_Handler(void)\n{\n    __disable_irq();\n    while (1) {}\n}\n`;
      }
      if (fam === "stm32h7" || (!fam && /h7\d\d/i.test(String(boardId || "")))) {
        return `#include "main.h"\n#include "stm32h7xx_hal.h"\n\nvoid SystemClock_Config(void);\nstatic void MX_GPIO_Init(void);\n\nint main(void)\n{\n  HAL_Init();\n  SystemClock_Config();\n  MX_GPIO_Init();\n  while (1)\n  {\n    HAL_GPIO_TogglePin(LD1_GPIO_Port, LD1_Pin);\n    HAL_Delay(500);\n  }\n}\n\nvoid SystemClock_Config(void)\n{\n  RCC_OscInitTypeDef RCC_OscInitStruct = {0};\n  RCC_ClkInitTypeDef RCC_ClkInitStruct = {0};\n  HAL_PWREx_ConfigSupply(PWR_LDO_SUPPLY);\n  __HAL_PWR_VOLTAGESCALING_CONFIG(PWR_REGULATOR_VOLTAGE_SCALE3);\n  while (!__HAL_PWR_GET_FLAG(PWR_FLAG_VOSRDY)) {}\n  RCC_OscInitStruct.OscillatorType = RCC_OSCILLATORTYPE_HSI;\n  RCC_OscInitStruct.HSIState = RCC_HSI_DIV1;\n  RCC_OscInitStruct.HSICalibrationValue = RCC_HSICALIBRATION_DEFAULT;\n  RCC_OscInitStruct.PLL.PLLState = RCC_PLL_NONE;\n  if (HAL_RCC_OscConfig(&RCC_OscInitStruct) != HAL_OK) Error_Handler();\n  RCC_ClkInitStruct.ClockType = RCC_CLOCKTYPE_HCLK | RCC_CLOCKTYPE_SYSCLK | RCC_CLOCKTYPE_PCLK1 | RCC_CLOCKTYPE_PCLK2\n                              | RCC_CLOCKTYPE_D3PCLK1 | RCC_CLOCKTYPE_D1PCLK1;\n  RCC_ClkInitStruct.SYSCLKSource = RCC_SYSCLKSOURCE_HSI;\n  RCC_ClkInitStruct.SYSCLKDivider = RCC_SYSCLK_DIV1;\n  RCC_ClkInitStruct.AHBCLKDivider = RCC_HCLK_DIV1;\n  RCC_ClkInitStruct.APB3CLKDivider = RCC_APB3_DIV2;\n  RCC_ClkInitStruct.APB1CLKDivider = RCC_APB1_DIV2;\n  RCC_ClkInitStruct.APB2CLKDivider = RCC_APB2_DIV2;\n  RCC_ClkInitStruct.APB4CLKDivider = RCC_APB4_DIV2;\n  if (HAL_RCC_ClockConfig(&RCC_ClkInitStruct, FLASH_LATENCY_1) != HAL_OK) Error_Handler();\n}\n\nstatic void MX_GPIO_Init(void)\n{\n  GPIO_InitTypeDef g = {0};\n  __HAL_RCC_GPIOB_CLK_ENABLE();\n  HAL_GPIO_WritePin(LD1_GPIO_Port, LD1_Pin, GPIO_PIN_RESET);\n  g.Pin = LD1_Pin;\n  g.Mode = GPIO_MODE_OUTPUT_PP;\n  g.Pull = GPIO_NOPULL;\n  g.Speed = GPIO_SPEED_FREQ_LOW;\n  HAL_GPIO_Init(LD1_GPIO_Port, &g);\n}\n\nvoid Error_Handler(void)\n{\n  __disable_irq();\n  while (1) {}\n}\n`;
      }
      if (fam === "stm32h5" || (!fam && /h5\d\d/i.test(String(boardId || "")))) {
        return `#include "main.h"\n#include "stm32h5xx_hal.h"\n\nvoid SystemClock_Config(void);\nstatic void MX_GPIO_Init(void);\n\nint main(void)\n{\n  HAL_Init();\n  SystemClock_Config();\n  MX_GPIO_Init();\n  while (1)\n  {\n    HAL_GPIO_TogglePin(LD1_GPIO_Port, LD1_Pin);\n    HAL_Delay(500);\n  }\n}\n\nvoid SystemClock_Config(void)\n{\n  RCC_OscInitTypeDef RCC_OscInitStruct = {0};\n  RCC_ClkInitTypeDef RCC_ClkInitStruct = {0};\n  __HAL_PWR_VOLTAGESCALING_CONFIG(PWR_REGULATOR_VOLTAGE_SCALE3);\n  while (!__HAL_PWR_GET_FLAG(PWR_FLAG_VOSRDY)) {}\n  RCC_OscInitStruct.OscillatorType = RCC_OSCILLATORTYPE_HSI;\n  RCC_OscInitStruct.HSIState = RCC_HSI_ON;\n  RCC_OscInitStruct.HSIDiv = RCC_HSI_DIV2;\n  RCC_OscInitStruct.HSICalibrationValue = RCC_HSICALIBRATION_DEFAULT;\n  RCC_OscInitStruct.PLL.PLLState = RCC_PLL_NONE;\n  if (HAL_RCC_OscConfig(&RCC_OscInitStruct) != HAL_OK) Error_Handler();\n  RCC_ClkInitStruct.ClockType = RCC_CLOCKTYPE_HCLK | RCC_CLOCKTYPE_SYSCLK | RCC_CLOCKTYPE_PCLK1 | RCC_CLOCKTYPE_PCLK2\n                              | RCC_CLOCKTYPE_PCLK3;\n  RCC_ClkInitStruct.SYSCLKSource = RCC_SYSCLKSOURCE_HSI;\n  RCC_ClkInitStruct.AHBCLKDivider = RCC_SYSCLK_DIV1;\n  RCC_ClkInitStruct.APB1CLKDivider = RCC_HCLK_DIV1;\n  RCC_ClkInitStruct.APB2CLKDivider = RCC_HCLK_DIV1;\n  RCC_ClkInitStruct.APB3CLKDivider = RCC_HCLK_DIV1;\n  if (HAL_RCC_ClockConfig(&RCC_ClkInitStruct, FLASH_LATENCY_1) != HAL_OK) Error_Handler();\n}\n\nstatic void MX_GPIO_Init(void)\n{\n  GPIO_InitTypeDef g = {0};\n  __HAL_RCC_GPIOB_CLK_ENABLE();\n  HAL_GPIO_WritePin(LD1_GPIO_Port, LD1_Pin, GPIO_PIN_RESET);\n  g.Pin = LD1_Pin;\n  g.Mode = GPIO_MODE_OUTPUT_PP;\n  g.Pull = GPIO_NOPULL;\n  g.Speed = GPIO_SPEED_FREQ_LOW;\n  HAL_GPIO_Init(LD1_GPIO_Port, &g);\n}\n\nvoid Error_Handler(void)\n{\n  __disable_irq();\n  while (1) {}\n}\n`;
      }
      if (fam === "esp32" || (!fam && String(boardId || "").startsWith("esp32"))) {
        return `#include <stdio.h>\n#include "freertos/FreeRTOS.h"\n#include "freertos/task.h"\n\nvoid app_main(void)\n{\n    while (1) {\n        vTaskDelay(pdMS_TO_TICKS(100));\n    }\n}\n`;
      }
      if (fw === "pico_sdk" || fam === "rp2" || (!fam && /^pico/i.test(String(boardId || "")))) {
        return `#include <stdio.h>\n#include "pico/stdlib.h"\n\nint main(void)\n{\n    stdio_init_all();\n    while (true) {\n        sleep_ms(100);\n    }\n    return 0;\n}\n`;
      }
      return `#include "vhal.h"\n\nint main(void)\n{\n    vhal_init();\n    for (;;) {\n        vhal_delay_ms(100);\n    }\n}\n`;
    }

    function getFilteredExamples(boardId) {
      if (!boardsApiSupported) return allExamples;
      const hasBoardField = allExamples.some((ex) => typeof ex.board === "string");
      if (!hasBoardField) return allExamples;
      return allExamples.filter((ex) => (ex.board || "generic") === boardId);
    }

    function getDefaultUserFile(profile = getSelectedBoardProfile()) {
      const fw = getBoardFrameworkKey(profile);
      if (fw === "arduino" || (String(profile?.family || "").toLowerCase() === "esp32" && profile?.lang === "cpp")) {
        return "firmware.ino";
      }
      return profile?.user_file || "firmware.c";
    }

    function getProjectFilesArray() {
      if (activeFilePath) {
        projectFiles.set(activeFilePath, codeEditor.value);
      }
      return Array.from(projectFiles.entries())
        .sort(([a], [b]) => a.localeCompare(b))
        .map(([path, content]) => ({ path, content }));
    }

    function schedulePersistProject() {
      if (!window.VhalProject || isFileProtocol || startInMockMode || !hasActiveBoard) return;
      clearTimeout(persistProjectTimer);
      persistProjectTimer = setTimeout(() => {
        window.VhalProject.saveProjectState({
          boardId: selectedBoardId,
          files: getExportProjectFilesArray(),
          openTabs: [...openTabs],
          activeFilePath,
          mainFilePath,
          isCustomProject: true,
          savedAt: Date.now(),
        });
        hasSavedRecentProject = true;
        updateRecentButtonState();
      }, 250);
    }

    function isSystemProjectFile(p) {
      return /(?:^|\/)(scene|vhal|system|pinout)\.json$/i.test(String(p || ""));
    }

    function syncCodeFileDropdown(paths) {
      if (!codeFileSelectEl) return;
      codeFileSelectEl.textContent = "";
      if (!paths || paths.length === 0) {
        const opt = document.createElement("option");
        opt.value = "";
        opt.textContent = "(Chưa có tệp)";
        codeFileSelectEl.appendChild(opt);
        codeFileSelectEl.disabled = true;
        return;
      }
      codeFileSelectEl.disabled = false;
      const userFiles = paths.filter((p) => !isSystemProjectFile(p));
      const sysFiles = paths.filter((p) => isSystemProjectFile(p));
      for (const p of userFiles) {
        const opt = document.createElement("option");
        opt.value = p;
        opt.textContent = p === mainFilePath ? `★ ${p}` : p;
        if (p === activeFilePath) opt.selected = true;
        codeFileSelectEl.appendChild(opt);
      }
      if (sysFiles.length > 0) {
        const grp = document.createElement("optgroup");
        grp.label = "Tệp hệ thống";
        for (const p of sysFiles) {
          const opt = document.createElement("option");
          opt.value = p;
          opt.textContent = p;
          if (p === activeFilePath) opt.selected = true;
          grp.appendChild(opt);
        }
        codeFileSelectEl.appendChild(grp);
      }
      if (activeFilePath && paths.includes(activeFilePath)) {
        codeFileSelectEl.value = activeFilePath;
      }
    }

    function renderFileTree() {
      const paths = Array.from(projectFiles.keys()).sort((a, b) => a.localeCompare(b));
      syncCodeFileDropdown(paths);
      if (!fileTreeListEl) return;
      fileTreeListEl.textContent = "";

      const makeRow = (p, displayName = p) => {
        const row = document.createElement("div");
        row.className = `file-tree-item${p === activeFilePath ? " active" : ""}`;
        row.dataset.path = p;
        row.title = p;

        const nameSpan = document.createElement("span");
        nameSpan.className = "file-tree-name";
        if (p === mainFilePath) {
          const star = document.createElement("span");
          star.className = "file-tree-main-star";
          star.textContent = "★";
          star.title = "File chính";
          nameSpan.appendChild(star);
        }
        nameSpan.appendChild(document.createTextNode(displayName));
        nameSpan.addEventListener("click", () => openProjectFile(p));

        const acts = document.createElement("span");
        acts.className = "file-tree-actions";

        if (p !== mainFilePath) {
          const mainBtn = document.createElement("button");
          mainBtn.type = "button";
          mainBtn.className = "file-tree-act";
          mainBtn.textContent = "☆";
          mainBtn.title = "Đánh dấu file chính";
          mainBtn.addEventListener("click", (e) => {
            e.stopPropagation();
            mainFilePath = p;
            renderFileTree();
            schedulePersistProject();
          });
          acts.appendChild(mainBtn);
        }

        const renBtn = document.createElement("button");
        renBtn.type = "button";
        renBtn.className = "file-tree-act";
        renBtn.textContent = "✎";
        renBtn.title = "Đổi tên file";
        renBtn.addEventListener("click", (e) => {
          e.stopPropagation();
          const next = window.prompt("Tên đường dẫn mới cho file:", p);
          if (!next) return;
          const clean = window.VhalProject ? window.VhalProject.normalizeRelPath(next) : next.trim();
          if (clean === p) return;
          if (window.VhalProject && !window.VhalProject.validatePath(clean)) {
            window.alert("Đường dẫn không hợp lệ.");
            return;
          }
          if (projectFiles.has(clean)) {
            window.alert("File đã tồn tại.");
            return;
          }
          const content = p === activeFilePath ? codeEditor.value : projectFiles.get(p);
          projectFiles.delete(p);
          projectFiles.set(clean, content);
          openTabs = openTabs.map((t) => (t === p ? clean : t));
          if (activeFilePath === p) activeFilePath = clean;
          if (mainFilePath === p) mainFilePath = clean;
          isCustomProject = true;
          renderFileTree();
          renderEditorTabs();
          schedulePersistProject();
          if (p.endsWith("vhal.json") || clean.endsWith("vhal.json") || p === "system.json" || clean === "system.json") {
            analyzeProject({ promptBoardSwitch: false });
          }
        });

        const delBtn = document.createElement("button");
        delBtn.type = "button";
        delBtn.className = "file-tree-act";
        delBtn.textContent = "×";
        delBtn.title = "Xóa file";
        delBtn.addEventListener("click", (e) => {
          e.stopPropagation();
          if (projectFiles.size <= 1) {
            window.alert("Dự án cần có ít nhất 1 file.");
            return;
          }
          if (!window.confirm(`Xóa file '${p}'?`)) return;
          projectFiles.delete(p);
          openTabs = openTabs.filter((t) => t !== p);
          const remaining = Array.from(projectFiles.keys()).sort();
          if (mainFilePath === p) mainFilePath = remaining[0];
          if (activeFilePath === p) {
            const nextOpen = openTabs[0] || remaining[0];
            openProjectFile(nextOpen);
          }
          isCustomProject = true;
          renderFileTree();
          renderEditorTabs();
          schedulePersistProject();
          if (p.endsWith("vhal.json") || p === "system.json") analyzeProject({ promptBoardSwitch: false });
        });

        acts.append(renBtn, delBtn);
        row.append(nameSpan, acts);
        return row;
      };

      const appendSystemGroup = (sysPaths) => {
        if (!sysPaths || sysPaths.length === 0) return;
        const det = document.createElement("details");
        det.className = "file-tree-system-group";
        det.dataset.systemFilesGroup = "1";
        if (sysPaths.includes(activeFilePath)) det.open = true;
        const sum = document.createElement("summary");
        sum.className = "file-tree-system-summary";
        sum.textContent = `Tệp hệ thống (${sysPaths.length})`;
        det.appendChild(sum);
        for (const sp of sysPaths) {
          det.appendChild(makeRow(sp, sp));
        }
        fileTreeListEl.appendChild(det);
      };

      if (store?.isMultiMode?.()) {
        const nodeList = store.nodes();
        const activeNid = store.getActiveNodeId();
        const subdirNodes = nodeList.filter((n) => n.dir);
        const rootNode = nodeList.find((n) => !n.dir) || null;
        const grouped = new Map();
        for (const n of nodeList) grouped.set(n.id, []);
        const systemFiles = [];

        for (const p of paths) {
          if (isSystemProjectFile(p)) {
            systemFiles.push(p);
            continue;
          }
          const matchedSub = subdirNodes.find((n) => p.startsWith(`${n.dir}/`));
          if (matchedSub) {
            grouped.get(matchedSub.id).push(p);
          } else if (rootNode) {
            grouped.get(rootNode.id).push(p);
          } else {
            systemFiles.push(p);
          }
        }

        for (const n of nodeList) {
          const grp = document.createElement("div");
          grp.className = "file-tree-node-group";
          grp.dataset.fileTreeNode = n.id;
          const hdr = document.createElement("div");
          hdr.className = `file-tree-node-hdr${n.id === activeNid ? " is-active-node" : ""}`;
          const lbl = document.createElement("span");
          lbl.textContent = `${n.name} (${n.dir ? `${n.dir}/` : "gốc"})`;
          const bdg = document.createElement("span");
          bdg.className = "file-tree-node-badge";
          bdg.textContent = n.board || n.id;
          hdr.append(lbl, bdg);
          hdr.addEventListener("click", () => {
            store.setActiveNode(n.id);
            openNodeCodeFolder(n.id, { expand: false });
          });
          grp.appendChild(hdr);
          const nodePaths = grouped.get(n.id) || [];
          for (const p of nodePaths) {
            const disp = n.dir && p.startsWith(`${n.dir}/`) ? p.slice(n.dir.length + 1) : p;
            grp.appendChild(makeRow(p, disp));
          }
          fileTreeListEl.appendChild(grp);
        }

        appendSystemGroup(systemFiles);
        return;
      }

      const userFiles = paths.filter((p) => !isSystemProjectFile(p));
      const systemFiles = paths.filter((p) => isSystemProjectFile(p));
      userFiles.forEach((p) => {
        fileTreeListEl.appendChild(makeRow(p, p));
      });
      appendSystemGroup(systemFiles);
    }

    function openNodeCodeFolder(nodeId, { expand = true } = {}) {
      const isMulti = Boolean(store?.isMultiMode?.());
      if (isMulti && nodeId) {
        store.setActiveNode(nodeId);
        const ns = store.getNodeState(nodeId);
        const dir = ns?.dir || "";
        const allPaths = Array.from(projectFiles.keys()).sort((a, b) => a.localeCompare(b));
        const subdirDirs = store.nodes().map((n) => n.dir).filter(Boolean);
        const nodePaths = dir
          ? allPaths.filter((p) => p.startsWith(`${dir}/`))
          : allPaths.filter((p) => p !== "system.json" && p !== "scene.json" && !subdirDirs.some((d) => p.startsWith(`${d}/`)));
        const codePaths = nodePaths.filter((p) => /\.(c|cpp|ino|h|hpp)$/i.test(p));
        const chosen =
          codePaths.find((p) => /(?:^|\/)(main|firmware)\.(c|cpp|ino)$/i.test(p)) ||
          codePaths[0] ||
          nodePaths[0];
        if (chosen) openProjectFile(chosen);
        setFileTreeVisible(true);
        renderAvrCheckUI(nodeId);
      }
      if (expand) openDockTab("code", { expand: true });
    }

    function renderEditorTabs() {
      if (!editorTabsEl) return;
      const showTabs = projectFiles.size > 1 || openTabs.length > 1;
      editorTabsEl.hidden = !showTabs;
      editorTabsEl.textContent = "";
      if (!showTabs) return;

      openTabs.forEach((p) => {
        const tab = document.createElement("div");
        tab.className = `editor-tab${p === activeFilePath ? " active" : ""}`;
        tab.setAttribute("role", "tab");
        tab.setAttribute("aria-selected", String(p === activeFilePath));
        tab.dataset.path = p;
        tab.title = p;

        const name = document.createElement("span");
        name.textContent = p.split("/").pop() || p;
        tab.appendChild(name);

        if (openTabs.length > 1) {
          const close = document.createElement("button");
          close.type = "button";
          close.className = "editor-tab-close";
          close.textContent = "×";
          close.title = `Đóng tab ${p}`;
          close.addEventListener("click", (e) => {
            e.stopPropagation();
            const idx = openTabs.indexOf(p);
            openTabs.splice(idx, 1);
            if (activeFilePath === p) {
              openProjectFile(openTabs[Math.max(0, idx - 1)] || Array.from(projectFiles.keys())[0]);
            } else {
              renderEditorTabs();
            }
          });
          tab.appendChild(close);
        }

        tab.addEventListener("click", () => openProjectFile(p));
        editorTabsEl.appendChild(tab);
      });
    }

    function setFileTreeVisible(visible) {
      if (!fileTreeSidebar) return;
      fileTreeSidebar.hidden = !visible;
      if (btnToggleTree) btnToggleTree.setAttribute("aria-expanded", String(visible));
    }

    function openProjectFile(path) {
      if (!projectFiles.has(path)) return;
      if (activeFilePath && projectFiles.has(activeFilePath)) {
        projectFiles.set(activeFilePath, codeEditor.value);
      }
      activeFilePath = path;
      if (!openTabs.includes(path)) openTabs.push(path);
      const prevDirty = isEditorDirty;
      setEditorCode(projectFiles.get(path) || "", { syncProject: false });
      isEditorDirty = prevDirty;
      renderFileTree();
      renderEditorTabs();
      schedulePersistProject();
    }

    function openFileAtLine(filePath, lineNum, nodeId = null) {
      const targetRaw = String(filePath || "").replace(/\\/g, "/").replace(/^\/+/, "");
      if (!targetRaw) return false;
      let resolved = null;
      if (projectFiles.has(targetRaw)) {
        resolved = targetRaw;
      } else {
        const nodeDir =
          nodeId && store?.isMultiMode?.()
            ? String(store.getNodeState?.(nodeId)?.dir || "").replace(/\\/g, "/").replace(/^\/+|\/+$/g, "")
            : "";
        if (nodeDir && projectFiles.has(`${nodeDir}/${targetRaw}`)) {
          resolved = `${nodeDir}/${targetRaw}`;
        } else {
          const allPaths = Array.from(projectFiles.keys());
          resolved =
            allPaths.find((p) => p === targetRaw || p.endsWith(`/${targetRaw}`)) ||
            allPaths.find((p) => p.toLowerCase().endsWith(`/${targetRaw.toLowerCase()}`)) ||
            null;
        }
      }
      if (!resolved) return false;
      openProjectFile(resolved);
      openRightDrawer("code");
      const ln = Math.max(1, Number(lineNum) || 1);
      const text = codeEditor?.value || "";
      const lines = text.split("\n");
      const clamped = Math.min(ln, Math.max(1, lines.length));
      let start = 0;
      for (let i = 0; i < clamped - 1; i++) {
        start += lines[i].length + 1;
      }
      const end = start + (lines[clamped - 1]?.length || 0);
      if (codeEditor) {
        codeEditor.focus();
        codeEditor.setSelectionRange(start, end);
        const lineHeight = parseFloat(window.getComputedStyle(codeEditor).lineHeight) || 20;
        codeEditor.scrollTop = Math.max(0, (clamped - 4) * lineHeight);
        if (lineNumbersEl) lineNumbersEl.scrollTop = codeEditor.scrollTop;
        updateCursorMeta();
      }
      window.__vhalConfigLastJump = { file: resolved, line: clamped };
      return true;
    }

    function buildConfigFilesPayload() {
      const filesArr = store?.isMultiMode?.() ? getExportProjectFilesArray() : getProjectFilesArray();
      const map = {};
      for (const f of filesArr) {
        if (f && f.path) map[f.path] = f.content;
      }
      if (!store?.isMultiMode?.() && !map["vhal.json"] && selectedBoardId && selectedBoardId !== "generic") {
        const hasIoc = Object.keys(map).some((k) => k.toLowerCase().endsWith(".ioc"));
        if (!hasIoc) {
          map["vhal.json"] = JSON.stringify({ board: selectedBoardId }, null, 2) + "\n";
        }
      }
      return map;
    }

    function setSingleFileProject(code, filename) {
      const name = filename || getDefaultUserFile();
      projectFiles.clear();
      projectFiles.set(name, code || "");
      openTabs = [name];
      activeFilePath = name;
      mainFilePath = name;
      isCustomProject = false;
      activeLabContext = false;
      projectOverridesLabWiring = false;
      localIgnoredFiles = [];
      lastAnalysisErrors = [];
      const profile = getSelectedBoardProfile();
      resolvedWiring = profile?.wiring || null;
      setEditorCode(code || "", { syncProject: false });
      setFileTreeVisible(false);
      renderFileTree();
      renderEditorTabs();
      updateProjectInfoBar(null, [], []);
      updateLabWiringNotice();
      if (store) {
        store.syncFromExternal({
          boardId: selectedBoardId,
          profile,
          files: projectFiles,
          resolvedWiring,
          resetHistory: true,
          parseSceneFromFiles: true,
        });
      }
      applyResolvedWiringUI([]);
      configController?.clearLiveForNode?.();
      configController?.scheduleCheck?.();
    }

    function loadMultiFileProject(files, { openPath = null, mainPath = null, custom = true, localIgnored = [] } = {}) {
      if (!Array.isArray(files) || files.length === 0) return;
      resetBusLogs();
      resetWirelessLiveState();
      configController?.clearLiveForNode?.();
      projectFiles.clear();
      for (const f of files) {
        projectFiles.set(f.path, String(f.content ?? ""));
      }
      mainFilePath = mainPath && projectFiles.has(mainPath)
        ? mainPath
        : (window.VhalProject ? window.VhalProject.pickMainFile(files) : files[0].path);
      const target = openPath && projectFiles.has(openPath) ? openPath : mainFilePath;
      openTabs = [target];
      activeFilePath = target;
      isCustomProject = custom;
      activeLabContext = false;
      projectOverridesLabWiring = Boolean(custom || projectFiles.has("vhal.json") || projectFiles.size > 1);
      localIgnoredFiles = Array.isArray(localIgnored) ? [...localIgnored] : [];
      setEditorCode(projectFiles.get(target) || "", { syncProject: false });
      setFileTreeVisible(projectFiles.size > 1);
      renderFileTree();
      renderEditorTabs();
      updateLabWiringNotice();
      if (custom) schedulePersistProject();
    }

    function updateProjectInfoBar(analysis, ignoredList, errorsList) {
      if (!projectInfoBar) return;
      lastIgnoredCombined = Array.isArray(ignoredList) ? ignoredList : [];
      const errs = Array.isArray(errorsList) ? errorsList.filter(Boolean) : [];
      const boardNotes = Array.isArray(analysis?.board_notes)
        ? analysis.board_notes.filter((n) => n && (n.message || n.code))
        : [];
      const hasInfo = Boolean(analysis) || lastIgnoredCombined.length > 0 || errs.length > 0 || boardNotes.length > 0;
      projectInfoBar.hidden = !hasInfo;
      if (!hasInfo) {
        if (projectBoardNotesBadge) {
          projectBoardNotesBadge.hidden = true;
          projectBoardNotesBadge.textContent = "";
          projectBoardNotesBadge.removeAttribute("data-board-note-codes");
        }
        if (ignoredDrawer) ignoredDrawer.hidden = true;
        return;
      }

      if (projectKindBadge) {
        projectKindBadge.textContent = analysis?.kind || (projectFiles.size > 1 ? "project" : "single");
      }
      if (projectBoardReasonEl) {
        projectBoardReasonEl.textContent = analysis?.board_reason ? `(${analysis.board_reason})` : "";
      }
      if (projectBoardNotesBadge) {
        projectBoardNotesBadge.hidden = boardNotes.length === 0;
        if (boardNotes.length > 0) {
          const noteMsgs = boardNotes.map((n) => String(n.message || n.code || "").trim()).filter(Boolean);
          const noteCodes = boardNotes.map((n) => String(n.code || "").trim()).filter(Boolean);
          projectBoardNotesBadge.dataset.boardNoteCodes = noteCodes.join(",");
          projectBoardNotesBadge.textContent =
            boardNotes.length === 1 ? `⚠ ${noteMsgs[0]}` : `⚠ ${boardNotes.length} cảnh báo board`;
          projectBoardNotesBadge.title = noteMsgs.join("\n");
        } else {
          projectBoardNotesBadge.textContent = "";
          projectBoardNotesBadge.title = "";
          projectBoardNotesBadge.removeAttribute("data-board-note-codes");
        }
      }
      if (btnShowIgnored) {
        btnShowIgnored.hidden = lastIgnoredCombined.length === 0;
        btnShowIgnored.textContent = `Bỏ qua: ${lastIgnoredCombined.length} file`;
      }
      if (projectErrorsBadge) {
        projectErrorsBadge.hidden = errs.length === 0;
        projectErrorsBadge.textContent = errs.length > 0 ? `${errs.length} lỗi` : "";
        projectErrorsBadge.title = errs.join("\n");
      }

      if (ignoredListEl) {
        ignoredListEl.textContent = "";
        lastIgnoredCombined.forEach((item) => {
          const li = document.createElement("li");
          li.textContent = `${item.path} — ${item.reason || "bị bỏ qua"}`;
          ignoredListEl.appendChild(li);
        });
      }
    }

    let configController = null;
    const store = window.ProjectStore
      ? new window.ProjectStore({
          onFilesChanged: (changedPaths, { affectsVhal, affectsScene, affectsSystem, affectsFiles, viewOnly } = {}) => {
            analyzeSeq += 1; // Invalidate any stale in-flight analyzeProject so it never clobbers store edits
            isCustomProject = true;
            if (activeFilePath && changedPaths.includes(activeFilePath)) {
              setEditorCode(projectFiles.get(activeFilePath) || "", { syncProject: false });
            } else if (activeFilePath && !projectFiles.has(activeFilePath) && projectFiles.size > 0) {
              const fallbackPath = Array.from(projectFiles.keys()).sort()[0];
              openTabs = openTabs.filter((t) => projectFiles.has(t));
              openProjectFile(fallbackPath);
            }
            if (projectFiles.size > 1) setFileTreeVisible(true);
            renderFileTree();
            renderEditorTabs();
            schedulePersistProject();
            if (affectsSystem) {
              syncSerialNodeDropdown();
              if (store?.isMultiMode?.()) {
                updateMultiStatusBadge();
                scheduleSystemCheck();
              } else {
                fwStatusBadge?.classList.remove("is-multi-status");
                setFirmwareStatus(currentFwState, "");
                clearSystemCheckFeedback("Sẵn sàng.");
                updateSystemLinkStatusUI();
                scheduleElectricalCheck();
              }
            }
            if (affectsVhal) {
              if (projectFiles.has("vhal.json")) {
                projectOverridesLabWiring = true;
                activeLabContext = false;
                updateLabWiringNotice();
              }
              resolvedWiring = store.getWiringObject();
              scheduleWiringCheck();
              if (store?.isMultiMode?.()) {
                scheduleSystemCheck();
              } else {
                scheduleElectricalCheck();
              }
            } else if (affectsScene && !viewOnly) {
              // H1 (§26.2): power wires in scene.json -> wires affect electrical check (skip view-only camera/mode saves)
              if (store?.isMultiMode?.()) {
                scheduleSystemCheck();
              } else {
                scheduleElectricalCheck();
              }
            }
            if (!viewOnly && (affectsFiles || affectsVhal || affectsScene || affectsSystem)) {
              configController?.scheduleCheck?.({ immediate: Boolean(affectsFiles) });
            }
          },
          onChange: ({ reason } = {}) => {
            if (reason === "view") return;
            if (reason === "select") {
              if (store?.isMultiMode?.()) {
                const nid = store.selectedBoardNodeId || store.getActiveNodeId?.();
                if (nid) configController?.syncSelectedNode?.(nid);
              }
            }
            if (reason === "electrical") {
              scene3d?.updateElectricalBadges?.();
              workbench2d?.render?.();
              renderPowerTab();
              updateReportButtonIndicator();
              if (!studioInspectorEl?.hidden && !inspectorBodyEl?.contains(document.activeElement)) {
                renderStudioInspector();
              }
              return;
            }
            if (reason === "link-status" || reason === "system-report") {
              scene3d?.syncFromStore?.();
              workbench2d?.render?.();
              wiringEditor?.render?.(lastAnalysisErrors);
              renderPowerTab();
              renderNetworkTab();
              syncBusControlsOptions();
              updateReportButtonIndicator();
              if (!inspectorBodyEl?.contains(document.activeElement)) {
                renderStudioInspector();
              }
              updateSystemLinkStatusUI();
              return;
            }
            renderBuilderViews({ reason });
          },
        })
      : null;

    if (store) {
      store.files = projectFiles;
      // Fetch models/manifest.json for Phase F3 Object Library even in 2D / No-WebGL mode
      if (!isFileProtocol) {
        fetch("models/manifest.json", { cache: "no-store" })
          .then((r) => (r.ok ? r.json() : null))
          .then((data) => {
            if (!data || Number(data.version) < 2 || !data.models) return;
            const objs = {};
            for (const [k, spec] of Object.entries(data.models)) {
              if (spec && spec.kind === "object") {
                objs[k] = {
                  key: k,
                  kind: "object",
                  file: spec.file,
                  name: spec.name || k,
                  size: Array.isArray(spec.size) && spec.size.length >= 3 ? [...spec.size] : [100, 100, 100],
                  preview: spec.preview || null,
                };
              }
            }
            if (Object.keys(objs).length > 0) {
              store.setObjectModels(objs);
            }
          })
          .catch(() => {});
      }
    }

    const wiringEditor =
      window.WiringEditor && wiringTableEl && store
        ? new window.WiringEditor({
            store,
            libraryEl: partLibraryEl,
            container: wiringTableEl,
            errorsEl: wiringErrorsEl,
            getEngine: () => getEffectiveEngine(),
            getBoards: () => boards,
            getActiveBoardId: () => (hasActiveBoard ? selectedBoardId : ""),
            hasActiveBoard: () => hasActiveBoard,
            onPaletteDragStart: (dragSpec, ev) => startPaletteDrag(dragSpec, ev),
            onBoardPick: (boardId) => placeSimulatedBoard(boardId),
            onBoardInfo: (boardId) => openBoardInfoModal(boardId),
          })
        : null;

    const workbench2d =
      window.Workbench2D && workbench2dEl && store
        ? new window.Workbench2D({
            container: workbench2dEl,
            store,
            getEngine: () => getEffectiveEngine(),
          })
        : null;

    let scene3d = null;
    board.setVisualChangeListener((ev) => {
      scene3d?.onHardwareState(ev);
      workbench2d?.onHardwareState?.(ev);
    });
    configController = window.VhalConfigController
      ? new window.VhalConfigController({
          store,
          projectFiles,
          getSelectedBoardProfile,
          hasActiveBoard: () => hasActiveBoard,
          isOffline: () => isFileProtocol || startInMockMode || demoSim.active,
          isEmulatorEngine: () => getEffectiveEngine() === "emulator",
          isConfigPanelOpen: () => Boolean(toolDrawerOpen && activeToolTab === "config"),
          getFwState: (nid) => (store?.isMultiMode?.() ? nodeFwStates.get(nid)?.state || "stopped" : currentFwState),
          buildFilesMap: () => buildConfigFilesPayload(),
          openFileAtLine,
          setStatusDetail: (msg) => {
            if (statusDetail && msg) statusDetail.textContent = msg;
          },
          onConfigUpdated: (_report, statusMap) => {
            scene3d?.setConfigStatusMap?.(statusMap);
            workbench2d?.setConfigStatusMap?.(statusMap);
            if (typeof updateToolsIndicatorsAndStatusBar === "function") {
              updateToolsIndicatorsAndStatusBar();
            }
          },
        })
      : null;
    const urlViewParam = (() => {
      try {
        const v = String(new URLSearchParams(window.location.search).get("view") || "").trim().toLowerCase();
        return v === "2d" || v === "3d" ? v : null;
      } catch (_e) {
        return null;
      }
    })();
    let urlForcedWbMode = urlViewParam;
    let preferredWbMode = (() => {
      try {
        const saved = window.localStorage.getItem(STORAGE_KEY_WB_MODE);
        return saved === "2d" || saved === "3d" ? saved : null;
      } catch (_e) {
        return null;
      }
    })(); // §30.2: default 2D on first load, remember user choice in localStorage

    function resolveDesiredWbMode(requestedMode = null) {
      return requestedMode || urlForcedWbMode || preferredWbMode || "2d";
    }

    function savePreferredWbMode(mode) {
      if (mode !== "2d" && mode !== "3d") return;
      urlForcedWbMode = null;
      preferredWbMode = mode;
      if (urlViewParam) return; // ?view=3d/2d session does not overwrite localStorage
      try {
        window.localStorage.setItem(STORAGE_KEY_WB_MODE, mode);
      } catch (_e) {
        // ignore storage errors
      }
    }

    function showWebglNotice(msg) {
      if (!webglFallbackBanner || !webglFallbackMsg) return;
      if (!msg) {
        webglFallbackBanner.hidden = true;
        webglFallbackMsg.textContent = "";
      } else {
        webglFallbackBanner.hidden = false;
        webglFallbackMsg.textContent = msg;
      }
    }

    function updateWorkbenchModeButtons(activeMode) {
      const is3d = activeMode === "3d";
      if (btnView2d) {
        btnView2d.classList.toggle("active", !is3d);
        btnView2d.setAttribute("aria-pressed", String(!is3d));
      }
      if (btnView3d) {
        btnView3d.classList.toggle("active", is3d);
        btnView3d.setAttribute("aria-pressed", String(is3d));
      }
      if (workbench2d) {
        workbench2d.setActive(!is3d);
        if (!is3d) workbench2d.render();
      }
    }

    function hasBoard3dLayout(profile) {
      return Boolean(
        profile?.layout &&
        Array.isArray(profile.layout.size) &&
        profile.layout.size.length >= 2 &&
        Array.isArray(profile.layout.headers)
      );
    }

    function applyWorkbenchMode(requestedMode = null, { persist = false } = {}) {
      const profile = getSelectedBoardProfile();
      // Empty table (§30.2): 2D default on first visit, ?view=3d/2d overrides without saving
      if (!profile) {
        if (wbModeToggle) wbModeToggle.hidden = false;
        const desired = resolveDesiredWbMode(requestedMode);
        if (scene3d) {
          const actual = scene3d.setMode(desired, { persist: false });
          updateWorkbenchModeButtons(actual);
          if (actual === "3d") showWebglNotice("");
          else if (desired === "3d" && !scene3d.webglAvailable) {
            showWebglNotice("Trình duyệt không hỗ trợ WebGL — đang dùng mặt bàn 2D.");
          } else {
            showWebglNotice("");
          }
        } else {
          if (workbench3dEl) workbench3dEl.hidden = desired !== "3d";
          updateWorkbenchModeButtons(desired === "3d" ? "3d" : "2d");
        }
        return;
      }

      const hasPins = Boolean(profile && Array.isArray(profile.pins) && profile.pins.length > 0);
      const has3dLayout = hasPins && hasBoard3dLayout(profile);
      if (wbModeToggle) wbModeToggle.hidden = !has3dLayout;
      if (!hasPins) {
        if (workbench3dEl) workbench3dEl.hidden = true;
        if (workbench2d) workbench2d.setActive(false);
        showWebglNotice("");
        return;
      }
      if (!has3dLayout) {
        if (scene3d) scene3d.setMode("2d", { persist: false });
        if (workbench3dEl) workbench3dEl.hidden = true;
        updateWorkbenchModeButtons("2d");
        showWebglNotice("");
        return;
      }

      const desired = resolveDesiredWbMode(requestedMode);

      if (scene3d) {
        const actual = scene3d.setMode(desired, { persist });
        updateWorkbenchModeButtons(actual);
        if (actual === "3d") {
          showWebglNotice("");
        } else if (desired === "3d" && !scene3d.webglAvailable) {
          showWebglNotice("Trình duyệt không hỗ trợ WebGL — đang dùng mặt bàn 2D.");
        } else {
          showWebglNotice("");
        }
      } else {
        updateWorkbenchModeButtons(desired === "3d" ? "3d" : "2d");
      }
    }

    function initScene3D(Scene3DClass) {
      if (scene3d || !Scene3DClass || !workbench3dEl || !store) return;
      scene3d = new Scene3DClass({
        container: workbench3dEl,
        store,
        board,
        getEngine: () => getEffectiveEngine(),
        onSendEvent: sendClientEvent,
        onNotice: (msg) => showWebglNotice(msg),
        onModeChange: (actualMode) => {
          updateWorkbenchModeButtons(actualMode);
        },
        onStudioAction: (action, detail) => handleStudioSceneAction(action, detail),
      });
      board.setVisualChangeListener((ev) => {
        scene3d?.onHardwareState(ev);
        workbench2d?.onHardwareState?.(ev);
      });
      scene3d.setTheme?.(document.documentElement.dataset.theme || "dark");
      applyWorkbenchMode(null, { persist: false });
      scene3d.syncFromStore();
      if (configController) scene3d.setConfigStatusMap?.(configController.getBoardStatusMap());
      scene3d.applyViewFromStore();
    }

    if (window.Scene3DWorkbench) {
      initScene3D(window.Scene3DWorkbench);
    } else {
      window.addEventListener(
        "vhal-scene3d-ready",
        (e) => initScene3D(e.detail?.Scene3DWorkbench || window.Scene3DWorkbench),
        { once: true }
      );
    }

    if (btnView2d) {
      btnView2d.addEventListener("click", () => {
        savePreferredWbMode("2d");
        applyWorkbenchMode("2d", { persist: true });
      });
    }
    if (btnView3d) {
      btnView3d.addEventListener("click", () => {
        savePreferredWbMode("3d");
        applyWorkbenchMode("3d", { persist: true });
      });
    }
    // Apply initial 2D/3D workbench mode immediately before Scene3D module finishes loading
    applyWorkbenchMode(null, { persist: false });

    window.__vhalStore = store;
    window.__vhalWorkbench = workbench2d;
    window.__vhalWiringEditor = wiringEditor;

    function updateHistoryButtons() {
      if (btnUndo) btnUndo.disabled = !store || !store.canUndo();
      if (btnRedo) btnRedo.disabled = !store || !store.canRedo();
    }

    function updateSceneCorruptBanner() {
      if (sceneCorruptBanner && sceneCorruptMsg) {
        if (store?.sceneCorrupt) {
          sceneCorruptBanner.hidden = false;
          sceneCorruptMsg.textContent = `scene.json lỗi (${store.sceneCorrupt.warnings.join("; ")}). Đang mở ở chế độ không có scene và chưa ghi đè file gốc.`;
        } else {
          sceneCorruptBanner.hidden = true;
          sceneCorruptMsg.textContent = "";
        }
      }
      if (systemCorruptBanner && systemCorruptMsg) {
        if (store?.systemCorrupt) {
          systemCorruptBanner.hidden = false;
          systemCorruptMsg.textContent = `system.json lỗi (${store.systemCorrupt.warnings.join("; ")}). Không thể Run và chưa ghi đè file gốc.`;
        } else {
          systemCorruptBanner.hidden = true;
          systemCorruptMsg.textContent = "";
        }
      }
    }

    function renderBuilderViews({ reason = null } = {}) {
      updateHistoryButtons();
      updateSceneCorruptBanner();
      if (store?.isMultiMode?.()) {
        const activeNs = store.getNodeState(store.getActiveNodeId());
        if (activeNs?.boardId && selectedBoardId !== activeNs.boardId) {
          selectedBoardId = activeNs.boardId;
          if (boardSelect) boardSelect.value = selectedBoardId;
        }
        syncSerialNodeDropdown();
        renderFileTree();
      } else {
        syncSerialNodeDropdown();
      }
      updateStudioChrome();
      // Preserve an actively dragged/focused slider widget during background /api/wiring/check
      // so reparenting does not cancel browser pointer capture mid-drag.
      const preserveLiveWidget = Boolean(
        reason === "check" &&
          inspectorReparented?.el &&
          inspectorLiveControls?.contains(inspectorReparented.el) &&
          (board?.isSliderDragging?.() || inspectorLiveControls.contains(document.activeElement))
      );
      if (!preserveLiveWidget) {
        // Always restore reparented live widget BEFORE VirtualBoard updates DOM children!
        restoreInspectorLiveWidget();
      }
      const profile = getSelectedBoardProfile();
      const isMulti = Boolean(store?.isMultiMode?.());
      const activeNid = isMulti ? store.getActiveNodeId() : "main";
      const activeWiring = isMulti
        ? store.getWiringObject(activeNid)
        : resolvedWiring || store?.getWiringObject?.() || profile?.wiring || null;
      board.applyWiring(activeWiring, profile, { forceShowE1: demoSim.active });
      if (store) {
        const boardInsts = isMulti
          ? (store.scene.instances || []).filter((i) => !i.node || i.node === activeNid)
          : store.scene.instances;
        const draftDs = (boardInsts || []).find((i) => i.type === "ds18b20" && !i.slot);
        const draftWs = (boardInsts || []).find((i) => i.type === "ws2812" && !i.slot);
        const draftMax = (boardInsts || []).find((i) => i.type === "max7219" && !i.slot);
        const anyMcp = (boardInsts || []).find((i) => i.type === "mcp3008");
        board.syncDraftP3?.({
          dsSensors: draftDs ? store.getInstancePropValue(draftDs, "sensors") : null,
          wsCount: draftWs ? store.getInstancePropValue(draftWs, "count") : null,
          maxCount: draftMax ? store.getInstancePropValue(draftMax, "count") : null,
          mcpVrefMv: anyMcp ? store.getMcp3008VrefMv?.(activeNid) : null,
        });
        board.applyInstanceNames(boardInsts, store);
        if (isMulti) {
          const cachedIn = nodeInputStates.get(activeNid);
          if (cachedIn) board.applyInputState(cachedIn);
          const snap = nodeOutputSnapshots.get(activeNid);
          if (snap) {
            if (snap.lcd) board.setLcd(snap.lcd);
            if (snap.oled) board.renderOled(snap.oled);
            if (snap.rgb) board.setRgb(snap.rgb.r, snap.rgb.g, snap.rgb.b);
            if (snap.seg7) board.setSeg7(snap.seg7.data, snap.seg7.on);
            if (snap.rtc) board.setRtc(snap.rtc);
            if (snap.ws2812) board.setWs2812(snap.ws2812.pixels, snap.ws2812.ts, { immediate: true });
            if (snap.max7219) board.setMax7219(snap.max7219.mods, snap.max7219.ts, { immediate: true });
            for (let si = 0; si < (snap.servos?.length || 0); si++) {
              if (snap.servos[si]) board.setServo(si, snap.servos[si]);
            }
          }
        }
      }
      if (serialUartInfoEl) {
        if (activeWiring && typeof activeWiring.serial === "string" && activeWiring.serial.trim() !== "") {
          serialUartInfoEl.textContent = `Serial: ${activeWiring.serial.trim()}`;
        } else {
          serialUartInfoEl.textContent = profile?.uart || "UART";
        }
      }
      if (isMulti) {
        applyEngineUI(profile);
      }
      if (wiringEditor) {
        wiringEditor.render(lastAnalysisErrors);
      }
      if (workbench2d) {
        workbench2d.render();
      }
      if (scene3d) {
        const expectedMode =
          !profile || hasBoard3dLayout(profile)
            ? resolveDesiredWbMode()
            : "2d";
        if (scene3d.mode !== expectedMode || (wbModeToggle && wbModeToggle.hidden !== Boolean(profile && !hasBoard3dLayout(profile)))) {
          applyWorkbenchMode(null, { persist: false });
        }
        scene3d.syncFromStore();
      }
      renderStudioInspector({ preserveLiveWidget });
      if (typeof updateToolsIndicatorsAndStatusBar === "function") updateToolsIndicatorsAndStatusBar();
    }

    function scheduleSystemCheck({ immediate = false } = {}) {
      if (!store || !store.isMultiMode?.() || isFileProtocol || startInMockMode) return;
      clearTimeout(systemCheckTimer);
      const runCheck = async () => {
        const seq = ++systemCheckSeq;
        try {
          const res = await fetch("/api/project/system", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ files: getExportProjectFilesArray() }),
          });
          if (seq !== systemCheckSeq) return;
          if (res.status === 404 || res.status === 405) return;
          const data = await res.json().catch(() => null);
          if (seq !== systemCheckSeq || !data || typeof data !== "object") return;
          const sysInfo = data.system || null;
          if (sysInfo) {
            store.setSystemReport(sysInfo);
            const errs = Array.isArray(sysInfo.errors) ? sysInfo.errors : [];
            const warns = Array.isArray(sysInfo.warnings) ? sysInfo.warnings : [];
            if (errs.length > 0) {
              clearSystemCheckStatusLine();
              setCompilerLog("error", errs.join("\n"), { fromSystemCheck: true });
              scene3d?.showToast?.(errs[0], "error");
            } else if (warns.length > 0) {
              setCompilerLog("warning", warns.join("\n"), { fromSystemCheck: true });
              if (statusDetail) {
                const statusWarn = `⚠ ${warns[0]}`;
                statusDetail.textContent = statusWarn;
                lastSystemCheckStatusText = statusWarn;
              }
            } else {
              clearSystemCheckFeedback("Hệ thống nhiều board và dây nối hợp lệ.");
            }
            updateSystemLinkStatusUI();
          }
        } catch (_err) {
          // Ignore transient network errors
        }
      };
      if (immediate) runCheck();
      else systemCheckTimer = setTimeout(runCheck, 120);
    }

    /* ---------- Phase H1 (§26.6): Electrical Check, Power Tab & Feasibility Report ---------- */
    const H1_BATTERY_SPECS = [
      { kind: "aa4", name: "4×AA", vLabel: "4,4–6,4 V", mah: 2000 },
      { kind: "aa6", name: "6×AA", vLabel: "6,6–9,6 V", mah: 2000 },
      { kind: "liion1s", name: "Li-ion 1S", vLabel: "3,0–4,2 V", mah: 2000 },
      { kind: "liion2s", name: "Li-ion 2S", vLabel: "6,0–8,4 V", mah: 2000 },
      { kind: "9v", name: "Pin 9 V", vLabel: "6,5–9,6 V", mah: 500 },
      { kind: "lipo1s", name: "LiPo 1S", vLabel: "3,0–4,2 V", mah: 1000 },
    ];

    function formatNumVi(val, decimals = 1) {
      if (val === null || val === undefined || !Number.isFinite(Number(val))) return "?";
      const n = Number(val);
      if (Math.abs(n - Math.round(n)) < 0.05) return String(Math.round(n));
      return n.toFixed(decimals).replace(/\.0+$/, "").replace(".", ",");
    }

    function escapeHtmlStr(s) {
      return String(s ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
    }

    function scheduleElectricalCheck({ immediate = false } = {}) {
      if (!store || !hasActiveBoard || isFileProtocol || startInMockMode) return;
      clearTimeout(electricalCheckTimer);
      const runElec = async () => {
        const seq = ++electricalCheckSeq;
        try {
          const filesArr = getExportProjectFilesArray();
          if (!Array.isArray(filesArr) || filesArr.length === 0) return;
          const res = await fetch("/api/project/system", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ files: filesArr }),
          });
          if (seq !== electricalCheckSeq) return;
          if (res.status === 404 || res.status === 405) return;
          const data = await res.json().catch(() => null);
          if (seq !== electricalCheckSeq || !data || typeof data !== "object") return;
          const sysInfo = data.system || null;
          if (sysInfo && typeof sysInfo === "object") {
            store.setSystemReport(sysInfo);
          } else if (data.system?.electrical) {
            store.setElectricalReport(data.system.electrical);
          }
        } catch (_err) {
          // Ignore transient network errors
        }
      };
      if (immediate) runElec();
      else electricalCheckTimer = setTimeout(runElec, 150);
    }

    function updateReportButtonIndicator() {
      if (reportBtnDot) {
        const elec = store?.electrical?.();
        if (!hasActiveBoard || !elec) {
          reportBtnDot.hidden = true;
          reportBtnDot.className = "report-btn-dot";
        } else {
          const items = Array.isArray(elec.items) ? elec.items : [];
          const hasDanger = items.some((i) => i.level === "danger" || i.level === "error") || (elec.errors || []).length > 0;
          const hasWarn = items.some((i) => i.level === "warning");
          reportBtnDot.hidden = false;
          reportBtnDot.className = `report-btn-dot ${hasDanger ? "is-fail" : hasWarn ? "is-risky" : "is-ok"}`;
        }
      }
      if (typeof updateToolsIndicatorsAndStatusBar === "function") updateToolsIndicatorsAndStatusBar();
    }

    function scheduleRenderPowerTab() {
      if (powerRenderRafId !== null) return;
      powerRenderRafId = requestAnimationFrame(() => {
        powerRenderRafId = null;
        renderPowerTab();
      });
    }

    function ingestPowerStatus(msg) {
      if (!msg || typeof msg !== "object") return;
      const nid = msg.node || (store?.isMultiMode?.() ? store.getActiveNodeId() : "main");
      livePowerByNode.set(nid, msg);
      scheduleRenderPowerTab();
    }

    function formatNodeSourceLabel(srcObj) {
      if (!srcObj || typeof srcObj !== "object") return "USB";
      const src = srcObj.source || "usb";
      if (src === "usb") return "USB";
      if (src === "link") return "Từ board khác";
      if (src === "adapter") {
        return `Adapter ${formatNumVi(srcObj.v)} V → ${srcObj.pin || "?"}`;
      }
      if (src === "battery") {
        const spec = H1_BATTERY_SPECS.find((b) => b.kind === srcObj.battery?.kind);
        const nm = spec ? spec.name : srcObj.battery?.kind || "Pin";
        const mah = srcObj.battery?.mah || spec?.mah || "";
        return `Pin ${nm}${mah ? ` ${mah} mAh` : ""} → ${srcObj.pin || "?"}`;
      }
      return src;
    }

    function renderPowerTab() {
      if (!powerNodesList) return;
      powerNodesList.textContent = "";

      const elec = store?.electrical?.();
      const anyLive = livePowerByNode.size > 0;
      if (powerModeBadge) {
        powerModeBadge.textContent = anyLive ? "Đo trực tiếp (Live)" : "Ước lượng tĩnh";
        powerModeBadge.classList.toggle("is-live", anyLive);
      }

      if (powerEstimateNote) {
        if (elec?.estimate_note) {
          powerEstimateNote.textContent = elec.estimate_note;
          powerEstimateNote.hidden = false;
        } else {
          powerEstimateNote.hidden = true;
        }
      }

      const nodes = Array.isArray(elec?.nodes) ? elec.nodes : [];
      if (!hasActiveBoard || nodes.length === 0) {
        const hint = document.createElement("div");
        hint.className = "power-empty-hint";
        hint.textContent = hasActiveBoard
          ? "Chưa có dữ liệu nguồn cho board hiện tại."
          : "Đặt board và linh kiện lên bàn để xem ước lượng nguồn và dòng điện.";
        powerNodesList.appendChild(hint);
        return;
      }

      for (const nd of nodes) {
        const live = livePowerByNode.get(nd.node) || null;
        const card = document.createElement("div");
        card.className = "power-node-card";
        card.dataset.powerNode = nd.node;

        const head = document.createElement("div");
        head.className = "power-node-head";
        const title = document.createElement("span");
        title.className = "power-node-title";
        title.textContent = `${nd.node} (${nd.board})`;
        const srcEl = document.createElement("span");
        srcEl.className = "power-node-src";
        srcEl.textContent = formatNodeSourceLabel(nd.source);
        head.append(title, srcEl);
        card.appendChild(head);

        const rails = Array.isArray(nd.rails) ? nd.rails : [];
        for (const rl of rails) {
          const liveRail = Array.isArray(live?.rails) ? live.rails.find((r) => r.rail === rl.rail) : null;
          const isLive = Boolean(liveRail);
          const curMa = isLive ? Number(liveRail.ma) || 0 : Number(rl.ma?.typ) || 0;
          const peakMa = isLive ? Number(liveRail.peak_ma) || 0 : Number(rl.ma?.peak) || 0;
          const limitMa = liveRail?.limit_ma != null ? Number(liveRail.limit_ma) : rl.limit_ma != null ? Number(rl.limit_ma) : null;

          let state = "ok";
          if (!rl.powered) {
            state = "unpowered";
          } else if (isLive && liveRail.state) {
            state = liveRail.state;
          } else if (limitMa && curMa > limitMa) {
            state = "over";
          } else if (limitMa && peakMa > limitMa) {
            state = "peak_over";
          }

          const row = document.createElement("div");
          row.className = "power-rail-row";
          row.dataset.powerRail = rl.rail;
          row.dataset.powerState = state;

          const top = document.createElement("div");
          top.className = "power-rail-top";
          const rName = document.createElement("span");
          rName.className = "power-rail-name";
          rName.textContent = rl.rail;
          if (rl.reg) {
            const regSpan = document.createElement("span");
            regSpan.className = "power-rail-reg";
            regSpan.textContent = `(${rl.reg})`;
            rName.appendChild(regSpan);
          }

          const rNums = document.createElement("span");
          rNums.className = `power-rail-nums${state === "over" ? " is-over" : state === "peak_over" ? " is-peak-over" : ""}`;
          const limTxt = !rl.powered ? "không có điện" : limitMa ? `/ ${formatNumVi(limitMa)} mA` : "/ theo nguồn";
          const peakTxt = peakMa > curMa ? ` · đỉnh ${formatNumVi(peakMa)} mA` : "";
          rNums.textContent = isLive
            ? `${formatNumVi(curMa)} mA ${limTxt}${peakTxt}`
            : `${formatNumVi(curMa)} mA ${limTxt}${peakTxt}`;
          top.append(rName, rNums);
          row.appendChild(top);

          // Progress bar with limit line & peak marker
          const track = document.createElement("div");
          track.className = "power-bar-track";
          const scaleMax = Math.max(limitMa ? limitMa * 1.25 : 0, curMa * 1.1, peakMa * 1.1, 50);
          const fillPct = rl.powered ? Math.min(100, Math.max(0, (curMa / scaleMax) * 100)) : 0;
          const fill = document.createElement("div");
          const stateCls =
            state === "over"
              ? "is-over"
              : state === "peak_over"
              ? "is-peak-over"
              : state === "unpowered"
              ? "is-unpowered"
              : "is-ok";
          fill.className = `power-bar-fill ${stateCls}`;
          fill.style.width = `${fillPct.toFixed(1)}%`;
          track.appendChild(fill);

          if (limitMa && rl.powered) {
            const limPct = Math.min(100, Math.max(0, (limitMa / scaleMax) * 100));
            const limMark = document.createElement("div");
            limMark.className = "power-bar-limit";
            limMark.style.left = `${limPct.toFixed(1)}%`;
            limMark.title = `Giới hạn ${formatNumVi(limitMa)} mA`;
            track.appendChild(limMark);
          }
          if (peakMa > 0 && rl.powered) {
            const peakPct = Math.min(100, Math.max(0, (peakMa / scaleMax) * 100));
            const peakMark = document.createElement("div");
            peakMark.className = "power-bar-peak";
            peakMark.style.left = `${peakPct.toFixed(1)}%`;
            peakMark.title = `Đỉnh ${formatNumVi(peakMa)} mA`;
            track.appendChild(peakMark);
          }
          row.appendChild(track);

          // Parts on this rail
          const partsArr = Array.isArray(rl.parts) ? rl.parts : [];
          if (partsArr.length > 0) {
            const pList = document.createElement("div");
            pList.className = "power-parts-list";
            for (const p of partsArr) {
              const chip = document.createElement("span");
              chip.className = `power-part-chip${p.assumed ? " is-assumed" : ""}`;
              const maTyp = p.ma?.on ?? p.ma?.idle ?? 0;
              chip.textContent = `${p.name || p.slot}: ${formatNumVi(maTyp)} mA${p.assumed ? " (giả định)" : ""}`;
              pList.appendChild(chip);
            }
            row.appendChild(pList);
          }
          card.appendChild(row);
        }

        // Battery block
        const liveBat = live?.battery || null;
        const staticBat = nd.battery || null;
        if (liveBat || staticBat) {
          const bBox = document.createElement("div");
          bBox.className = "power-battery-box";
          bBox.dataset.powerBattery = nd.node;
          if (liveBat) {
            const mahTotal = Number(liveBat.mah) || Number(staticBat?.mah) || 2000;
            const used = Number(liveBat.used_mah) || 0;
            const remain = Math.max(0, mahTotal - used);
            const l1 = document.createElement("div");
            l1.style.fontWeight = "700";
            l1.textContent = `🔋 Pin ${staticBat?.name || liveBat.kind || ""}: còn ${formatNumVi(remain)} / ${formatNumVi(mahTotal)} mAh`;
            const l2 = document.createElement("div");
            l2.textContent = `Còn lại khoảng ${formatNumVi(liveBat.hours_left)} giờ (TB ${formatNumVi(liveBat.avg_ma)} mA · đã dùng ${formatNumVi(used, 2)} mAh)`;
            bBox.append(l1, l2);
          } else if (staticBat) {
            const l1 = document.createElement("div");
            l1.style.fontWeight = "700";
            l1.textContent = `🔋 Pin ${staticBat.name || staticBat.kind || ""} · ${formatNumVi(staticBat.mah)} mAh`;
            const l2 = document.createElement("div");
            l2.textContent = `Ước lượng: ~${formatNumVi(staticBat.hours_typ)} giờ (điển hình ${formatNumVi(staticBat.ma_typ)} mA) · ~${formatNumVi(staticBat.hours_min)} giờ (liên tục ở đỉnh)`;
            bBox.append(l1, l2);
          }
          card.appendChild(bBox);
        }

        powerNodesList.appendChild(card);
      }
    }

    function buildFallbackFeasibilityFromSystem(sysInfo) {
      const el = sysInfo?.electrical || store?.electrical?.() || { nodes: [], items: [], errors: [], estimate_note: "" };
      const items = Array.isArray(el.items) ? el.items.map((i) => ({ ...i })) : [];
      for (const e of [...(sysInfo?.errors || []), ...(el.errors || [])]) {
        items.push({ level: "error", code: "wiring", node: null, message: e, why: "", fix: "" });
      }
      for (const nd of sysInfo?.nodes || []) {
        for (const e of nd.errors || []) {
          if (!(el.errors || []).includes(e)) {
            items.push({ level: "error", code: "wiring", node: nd.id, message: e, why: "", fix: "" });
          }
        }
      }
      for (const w of sysInfo?.warnings || []) {
        items.push({ level: "warning", code: "wiring", node: null, message: w, why: "", fix: "" });
      }
      const order = { error: 0, danger: 0, warning: 1, info: 2 };
      items.sort((a, b) => (order[a.level] ?? 3) - (order[b.level] ?? 3));
      const counts = { error: 0, danger: 0, warning: 0, info: 0 };
      for (const it of items) {
        if (counts[it.level] !== undefined) counts[it.level] += 1;
      }
      const verdict = counts.error || counts.danger ? "fail" : counts.warning ? "risky" : "ok";
      const parts = [];
      if (counts.error) parts.push(`${counts.error} lỗi đấu dây/cấu hình (không Run được)`);
      if (counts.danger) parts.push(`${counts.danger} điểm có thể làm hỏng linh kiện hoặc chip`);
      if (counts.warning) parts.push(`${counts.warning} điểm mạch thật có thể không chạy hoặc chạy sai`);
      const rawSummary = (parts.length ? parts.join(", ") : "Không thấy vấn đề điện nào theo ước lượng") + ".";
      const summary = rawSummary.charAt(0).toUpperCase() + rawSummary.slice(1);
      return {
        verdict,
        summary,
        counts,
        items,
        electrical: el,
        generated: new Date().toISOString().slice(0, 19),
        estimate_note:
          el.estimate_note ||
          "Số liệu ước lượng theo giá trị điển hình trong datasheet; mạch thực tế còn phụ thuộc linh kiện, dây nối và nhiệt độ.",
      };
    }

    function buildFallbackFeasibilityMarkdown(report) {
      const verdictVi = {
        ok: "OK — mạch có vẻ chạy được",
        risky: "Rủi ro — mạch thật có thể không chạy đúng",
        fail: "Sẽ lỗi — có điểm làm hỏng linh kiện hoặc dự án chưa chạy được",
      };
      const levelVi = {
        error: "Lỗi",
        danger: "Nguy hiểm (có thể hỏng)",
        warning: "Cảnh báo (có thể không chạy)",
        info: "Cần biết",
      };
      const L = [
        "# Báo cáo khả thi",
        "",
        `**Kết luận:** ${verdictVi[report.verdict] || report.verdict}`,
        "",
        report.summary || "",
        "",
        `_Tạo lúc ${report.generated || ""}._`,
        "",
      ];
      for (const nd of report.electrical?.nodes || []) {
        L.push(`## Nguồn — ${nd.node} (${nd.board})`, "", `Cấp nguồn: ${formatNodeSourceLabel(nd.source)}.`, "");
        if (Array.isArray(nd.rails) && nd.rails.length > 0) {
          L.push("| Đường | Giới hạn | Nghỉ | Điển hình | Đỉnh | Linh kiện |", "| :--- | ---: | ---: | ---: | ---: | :--- |");
          for (const rl of nd.rails) {
            const lim = rl.limit_ma ? `${rl.limit_ma} mA` : !rl.powered ? "không có điện" : "theo nguồn";
            const names = (rl.parts || [])
              .map((p) => `${p.name || p.slot} ${formatNumVi(p.ma?.on)} mA${p.assumed ? " (giả định)" : ""}`)
              .join(", ");
            L.push(
              `| ${rl.rail} | ${lim} | ${formatNumVi(rl.ma?.idle)} | ${formatNumVi(rl.ma?.typ)} | ${formatNumVi(rl.ma?.peak)} | ${names || "—"} |`
            );
          }
          L.push("");
        }
        if (nd.battery) {
          L.push(
            `Pin ${nd.battery.name} ${nd.battery.mah} mAh: khoảng ${formatNumVi(nd.battery.hours_typ)} giờ (điển hình), ${formatNumVi(nd.battery.hours_min)} giờ (luôn ở đỉnh).`,
            ""
          );
        }
      }
      for (const lv of ["error", "danger", "warning", "info"]) {
        const its = (report.items || []).filter((i) => i.level === lv);
        if (!its.length) continue;
        L.push(`## ${levelVi[lv]} (${its.length})`, "");
        for (const i of its) {
          const where = [i.node, i.slot, i.pin].filter(Boolean).join(" · ");
          L.push(`- **${i.message}**${where ? ` _(${where})_` : ""}`);
          if (i.why) L.push(`  - Vì sao: ${i.why}`);
          if (i.fix) L.push(`  - Cách sửa: ${i.fix}`);
        }
        L.push("");
      }
      L.push("---", "", `_${report.estimate_note || ""}_`, "");
      return L.join("\n");
    }

    function selectTargetFromReportItem(item) {
      if (!item || !store) return;
      closeFeasibilityReport();
      const nid = item.node || (store.isMultiMode?.() ? store.getFirstNodeId() : "main");
      if (item.slot) {
        const inst = store.getInstanceBySlot?.(item.slot, nid);
        if (inst) {
          store.selectInstance(inst.id);
          renderStudioInspector({ forceOpen: true });
          return;
        }
      }
      if (item.pin) {
        const lk = (store.links?.() || []).find((l) => l.id === item.pin);
        if (lk) {
          store.selectLink?.(lk.id);
          renderStudioInspector({ forceOpen: true });
          return;
        }
        // Highlight board/pin
        if (store.isMultiMode?.()) {
          store.selectBoardNode?.(nid);
        } else {
          store.selectBoard?.(true);
        }
        renderStudioInspector({ forceOpen: true });
        scene3d?.showToast?.(`Mục ở chân ${item.pin} (${nid})`, "info");
        return;
      }
      if (item.node) {
        if (store.isMultiMode?.()) {
          store.selectBoardNode?.(item.node);
        } else {
          store.selectBoard?.(true);
        }
        renderStudioInspector({ forceOpen: true });
      }
    }

    function closeFeasibilityReport() {
      if (feasibilityModal) feasibilityModal.hidden = true;
    }

    function renderFeasibilityReportModal(report) {
      if (!feasibilityModal || !feasibilityBody) return;
      lastFeasibilityReport = report;
      if (feasibilityGenerated) {
        feasibilityGenerated.textContent = report?.generated ? report.generated.replace("T", " ") : "";
      }
      feasibilityBody.textContent = "";

      const verdictMeta = {
        ok: { cls: "is-ok", label: "✓ OK — Mạch có vẻ chạy được" },
        risky: { cls: "is-risky", label: "⚠ Rủi ro — Mạch thật có thể không chạy đúng" },
        fail: { cls: "is-fail", label: "✕ Sẽ lỗi — Có điểm làm hỏng linh kiện hoặc chưa chạy được" },
      };
      const vm = verdictMeta[report?.verdict] || verdictMeta.ok;

      // 1. Verdict Banner
      const banner = document.createElement("div");
      banner.id = "report-verdict-banner";
      banner.className = `report-verdict-banner ${vm.cls}`;
      banner.dataset.verdict = report?.verdict || "ok";

      const vTitle = document.createElement("div");
      vTitle.className = "report-verdict-title";
      vTitle.textContent = vm.label;
      const vSum = document.createElement("div");
      vSum.className = "report-verdict-summary";
      vSum.textContent = report?.summary || "";
      banner.append(vTitle, vSum);

      const counts = report?.counts || {};
      const countsRow = document.createElement("div");
      countsRow.className = "report-counts-row";
      for (const [k, lbl] of [
        ["error", "Lỗi"],
        ["danger", "Nguy hiểm"],
        ["warning", "Cảnh báo"],
        ["info", "Cần biết"],
      ]) {
        const pill = document.createElement("span");
        pill.className = "report-count-pill";
        pill.textContent = `${lbl}: ${counts[k] ?? 0}`;
        countsRow.appendChild(pill);
      }
      banner.appendChild(countsRow);
      feasibilityBody.appendChild(banner);

      // 2. Items grouped by level (clickable -> selects part/wire/pin on scene)
      const groups = [
        { level: "error", title: "Lỗi đấu dây / cấu hình (chặn Run)" },
        { level: "danger", title: "Nguy hiểm (có thể hỏng linh kiện / chip)" },
        { level: "warning", title: "Cảnh báo (mạch thật có thể không chạy)" },
        { level: "info", title: "Cần biết" },
      ];
      const allItems = Array.isArray(report?.items) ? report.items : [];
      for (const grp of groups) {
        const list = allItems.filter((i) => i.level === grp.level);
        if (list.length === 0) continue;
        const sec = document.createElement("div");
        sec.className = "report-group";
        const h = document.createElement("h4");
        h.className = "report-section-title";
        h.textContent = `${grp.title} (${list.length})`;
        sec.appendChild(h);

        for (const it of list) {
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = `report-item-row is-${it.level}`;
          btn.dataset.reportCode = it.code || "";
          btn.dataset.reportLevel = it.level || "";
          if (it.node) btn.dataset.reportNode = it.node;
          if (it.slot) btn.dataset.reportSlot = it.slot;
          if (it.pin) btn.dataset.reportPin = it.pin;

          const top = document.createElement("div");
          top.className = "report-item-top";
          const msgEl = document.createElement("span");
          msgEl.className = "report-item-msg";
          msgEl.textContent = it.message || "";
          const where = [it.node, it.slot, it.pin].filter(Boolean).join(" · ");
          top.appendChild(msgEl);
          if (where) {
            const wEl = document.createElement("span");
            wEl.className = "report-item-where";
            wEl.textContent = where;
            top.appendChild(wEl);
          }
          btn.appendChild(top);

          if (it.why) {
            const whyEl = document.createElement("div");
            whyEl.className = "elec-item-why";
            whyEl.textContent = `Vì sao: ${it.why}`;
            btn.appendChild(whyEl);
          }
          if (it.fix) {
            const fixEl = document.createElement("div");
            fixEl.className = "elec-item-fix";
            fixEl.textContent = `Cách sửa: ${it.fix}`;
            btn.appendChild(fixEl);
          }

          btn.addEventListener("click", () => selectTargetFromReportItem(it));
          sec.appendChild(btn);
        }
        feasibilityBody.appendChild(sec);
      }

      // 3. Power tables per board
      const eNodes = Array.isArray(report?.electrical?.nodes) ? report.electrical.nodes : [];
      if (eNodes.length > 0) {
        const pWrap = document.createElement("div");
        pWrap.className = "report-group";
        const ph = document.createElement("h4");
        ph.className = "report-section-title";
        ph.textContent = "Bảng nguồn theo board";
        pWrap.appendChild(ph);

        for (const nd of eNodes) {
          const blk = document.createElement("div");
          blk.className = "report-power-block";
          const nh = document.createElement("div");
          nh.style.fontWeight = "700";
          nh.style.fontSize = "12px";
          nh.textContent = `${nd.node} (${nd.board}) — Nguồn: ${formatNodeSourceLabel(nd.source)}`;
          blk.appendChild(nh);

          if (Array.isArray(nd.rails) && nd.rails.length > 0) {
            const tbl = document.createElement("table");
            tbl.className = "report-power-table";
            const thead = document.createElement("thead");
            const htr = document.createElement("tr");
            [
              ["Đường", false],
              ["Giới hạn", true],
              ["Nghỉ", true],
              ["Điển hình", true],
              ["Đỉnh", true],
              ["Linh kiện", false],
            ].forEach(([txt, isNum]) => {
              const th = document.createElement("th");
              if (isNum) th.className = "num";
              th.textContent = txt;
              htr.appendChild(th);
            });
            thead.appendChild(htr);
            tbl.appendChild(thead);

            const tbody = document.createElement("tbody");
            for (const rl of nd.rails) {
              const tr = document.createElement("tr");
              const lim = rl.limit_ma ? `${formatNumVi(rl.limit_ma)} mA` : !rl.powered ? "không có điện" : "theo nguồn";
              const names = (rl.parts || [])
                .map((p) => `${p.name || p.slot} ${formatNumVi(p.ma?.on)} mA${p.assumed ? " (giả định)" : ""}`)
                .join(", ");
              [
                [rl.rail, false],
                [lim, true],
                [`${formatNumVi(rl.ma?.idle)} mA`, true],
                [`${formatNumVi(rl.ma?.typ)} mA`, true],
                [`${formatNumVi(rl.ma?.peak)} mA`, true],
                [names || "—", false],
              ].forEach(([val, isNum]) => {
                const td = document.createElement("td");
                if (isNum) td.className = "num";
                td.textContent = val;
                tr.appendChild(td);
              });
              tbody.appendChild(tr);
            }
            tbl.appendChild(tbody);
            blk.appendChild(tbl);
          }

          if (nd.battery) {
            const bLine = document.createElement("div");
            bLine.style.fontSize = "11.5px";
            bLine.style.color = "#7dd3fc";
            bLine.textContent = `Pin ${nd.battery.name} ${nd.battery.mah} mAh: khoảng ${formatNumVi(nd.battery.hours_typ)} giờ (điển hình), ${formatNumVi(nd.battery.hours_min)} giờ (liên tục ở đỉnh).`;
            blk.appendChild(bLine);
          }
          pWrap.appendChild(blk);
        }
        feasibilityBody.appendChild(pWrap);
      }

      // 3b. Phase H2 (§29.5): Read-only Pin / Clock Configuration section
      const cfgRep = configController?.getFullReport?.() || null;
      if (cfgRep && Array.isArray(cfgRep.nodes) && cfgRep.nodes.length > 0) {
        const cSec = document.createElement("div");
        cSec.id = "report-config-section";
        cSec.className = "report-group";
        const ch = document.createElement("h4");
        ch.className = "report-section-title";
        const cErr = Number(cfgRep.summary?.error || 0);
        const cWarn = Number(cfgRep.summary?.warning || 0);
        ch.textContent =
          cErr + cWarn > 0
            ? `Cấu hình chân / clock (${cErr} lỗi, ${cWarn} cảnh báo)`
            : "Cấu hình chân / clock (khớp)";
        cSec.appendChild(ch);

        const cIssues = Array.isArray(cfgRep.issues) ? cfgRep.issues : [];
        if (cIssues.length === 0) {
          const okRow = document.createElement("div");
          okRow.className = "report-config-ok";
          okRow.style.fontSize = "12px";
          okRow.style.color = "var(--text-muted)";
          const boardsTxt = cfgRep.nodes
            .map((nd) => {
              const clk = nd.clock?.config || nd.clock?.code || null;
              const mhz = clk?.sysclk ? ` · SYSCLK ${(clk.sysclk / 1e6).toFixed(0)} MHz` : "";
              return `${nd.id} (${nd.board}, nguồn: ${nd.source || "code"}${mhz})`;
            })
            .join("; ");
          okRow.textContent = `Không có lỗi hoặc cảnh báo cấu hình chân/clock. ${boardsTxt}`;
          cSec.appendChild(okRow);
        } else {
          for (const iss of cIssues) {
            const row = document.createElement("div");
            row.className = `report-item-row is-${iss.level === "error" ? "error" : iss.level === "warning" ? "warning" : "info"}`;
            row.style.cursor = "default";
            row.dataset.configCode = iss.code || "";
            const top = document.createElement("div");
            top.className = "report-item-top";
            const msgEl = document.createElement("span");
            msgEl.className = "report-item-msg";
            msgEl.textContent = iss.message || "";
            const where = [iss.node, iss.pin, iss.periph, iss.file && iss.line ? `${iss.file}:${iss.line}` : iss.file]
              .filter(Boolean)
              .join(" · ");
            top.appendChild(msgEl);
            if (where) {
              const wEl = document.createElement("span");
              wEl.className = "report-item-where";
              wEl.textContent = where;
              top.appendChild(wEl);
            }
            row.appendChild(top);
            if (iss.why) {
              const whyEl = document.createElement("div");
              whyEl.className = "elec-item-why";
              whyEl.textContent = `Vì sao: ${iss.why}`;
              row.appendChild(whyEl);
            }
            if (iss.fix) {
              const fixEl = document.createElement("div");
              fixEl.className = "elec-item-fix";
              fixEl.textContent = `Cách sửa: ${iss.fix}`;
              row.appendChild(fixEl);
            }
            cSec.appendChild(row);
          }
        }
        feasibilityBody.appendChild(cSec);
      }

      // 4. Estimate note (always shown)
      const note = document.createElement("div");
      note.id = "report-estimate-note";
      note.className = "report-estimate-note";
      note.textContent =
        report?.estimate_note ||
        "Số liệu ước lượng theo giá trị điển hình trong datasheet; mạch thực tế còn phụ thuộc linh kiện, dây nối và nhiệt độ.";
      feasibilityBody.appendChild(note);

      feasibilityModal.hidden = false;
    }

    let prefetchedFeasibilityMd = { key: "", text: "" };

    async function openFeasibilityReport() {
      if (!feasibilityModal) return null;
      if (!hasActiveBoard) {
        scene3d?.showToast?.("Hãy đặt ít nhất một board lên bàn để tạo báo cáo khả thi.", "info");
        return null;
      }
      const filesArr = getExportProjectFilesArray();
      const filesKey = JSON.stringify(filesArr);
      let report = null;
      if (!isFileProtocol && !startInMockMode) {
        try {
          const [res, mdRes] = await Promise.all([
            fetch("/api/project/feasibility", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ files: filesArr }),
            }),
            fetch("/api/project/feasibility?format=md", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ files: filesArr }),
            }).catch(() => null),
          ]);
          if (res.ok) {
            report = await res.json().catch(() => null);
          } else if (res.status === 404 || res.status === 405) {
            // Bridge endpoint not yet deployed -> fetch runtime electrical via /api/project/system
            const sysRes = await fetch("/api/project/system", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ files: filesArr }),
            });
            const sysData = await sysRes.json().catch(() => null);
            report = buildFallbackFeasibilityFromSystem(sysData?.system || null);
          }
          if (mdRes && mdRes.ok) {
            const mdBody = await mdRes.text().catch(() => "");
            if (mdBody) prefetchedFeasibilityMd = { key: filesKey, text: mdBody };
          }
        } catch (_err) {
          report = buildFallbackFeasibilityFromSystem(null);
        }
      } else {
        report = buildFallbackFeasibilityFromSystem(null);
      }

      if (!report) {
        scene3d?.showToast?.("Không lấy được báo cáo khả thi từ server.", "error");
        return null;
      }
      if (report.electrical && store?.setElectricalReport) {
        store.setElectricalReport(report.electrical);
      }
      if (configController && !configController.getFullReport()) {
        await configController.checkNow().catch(() => null);
      }
      renderFeasibilityReportModal(report);
      return report;
    }

    function triggerMarkdownDownload(mdText) {
      if (!mdText) return "";
      lastFeasibilityMarkdown = mdText;
      const blob = new Blob([mdText], { type: "text/markdown;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "bao_cao_kha_thi.md";
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 15000);
      scene3d?.showToast?.("Đã xuất bao_cao_kha_thi.md", "info");
      return mdText;
    }

    async function exportFeasibilityMarkdown() {
      const filesArr = getExportProjectFilesArray();
      const filesKey = JSON.stringify(filesArr);
      // Fast synchronous download within click user-gesture when modal already prefetched matching Markdown
      if (prefetchedFeasibilityMd.text && prefetchedFeasibilityMd.key === filesKey) {
        return triggerMarkdownDownload(prefetchedFeasibilityMd.text);
      }
      let mdText = "";
      if (!isFileProtocol && !startInMockMode) {
        try {
          const res = await fetch("/api/project/feasibility?format=md", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ files: filesArr }),
          });
          if (res.ok) {
            mdText = await res.text();
            if (mdText) prefetchedFeasibilityMd = { key: filesKey, text: mdText };
          }
        } catch (_err) {}
      }
      if (!mdText) {
        const rep = lastFeasibilityReport || (await openFeasibilityReport());
        if (rep) mdText = buildFallbackFeasibilityMarkdown(rep);
      }
      return triggerMarkdownDownload(mdText);
    }

    function buildPrintableFeasibilityHtml(report) {
      const verdictVi = {
        ok: "OK — Mạch có vẻ chạy được",
        risky: "Rủi ro — Mạch thật có thể không chạy đúng",
        fail: "Sẽ lỗi — Có điểm làm hỏng linh kiện hoặc chưa chạy được",
      };
      const levelVi = {
        error: "Lỗi đấu dây / cấu hình",
        danger: "Nguy hiểm (có thể hỏng)",
        warning: "Cảnh báo (có thể không chạy)",
        info: "Cần biết",
      };
      const itemsHtml = ["error", "danger", "warning", "info"]
        .map((lv) => {
          const list = (report.items || []).filter((i) => i.level === lv);
          if (!list.length) return "";
          const rows = list
            .map((i) => {
              const where = [i.node, i.slot, i.pin].filter(Boolean).join(" · ");
              return `<li class="item item-${lv}"><strong>${escapeHtmlStr(i.message)}</strong>${where ? ` <span class="where">(${escapeHtmlStr(where)})</span>` : ""}${i.why ? `<div class="sub">Vì sao: ${escapeHtmlStr(i.why)}</div>` : ""}${i.fix ? `<div class="sub fix">Cách sửa: ${escapeHtmlStr(i.fix)}</div>` : ""}</li>`;
            })
            .join("");
          return `<h2>${escapeHtmlStr(levelVi[lv])} (${list.length})</h2><ul>${rows}</ul>`;
        })
        .join("");

      const nodesHtml = (report.electrical?.nodes || [])
        .map((nd) => {
          const rows = (nd.rails || [])
            .map((rl) => {
              const lim = rl.limit_ma ? `${formatNumVi(rl.limit_ma)} mA` : !rl.powered ? "không có điện" : "theo nguồn";
              const names = (rl.parts || [])
                .map((p) => `${p.name || p.slot} ${formatNumVi(p.ma?.on)} mA${p.assumed ? " (giả định)" : ""}`)
                .join(", ");
              return `<tr><td>${escapeHtmlStr(rl.rail)}</td><td class="num">${escapeHtmlStr(lim)}</td><td class="num">${escapeHtmlStr(formatNumVi(rl.ma?.idle))}</td><td class="num">${escapeHtmlStr(formatNumVi(rl.ma?.typ))}</td><td class="num">${escapeHtmlStr(formatNumVi(rl.ma?.peak))}</td><td>${escapeHtmlStr(names || "—")}</td></tr>`;
            })
            .join("");
          const bat = nd.battery
            ? `<p>Pin ${escapeHtmlStr(nd.battery.name)} ${escapeHtmlStr(nd.battery.mah)} mAh: khoảng ${escapeHtmlStr(formatNumVi(nd.battery.hours_typ))} giờ (điển hình), ${escapeHtmlStr(formatNumVi(nd.battery.hours_min))} giờ (ở đỉnh).</p>`
            : "";
          return `<h3>Nguồn — ${escapeHtmlStr(nd.node)} (${escapeHtmlStr(nd.board)})</h3><p>Cấp nguồn: ${escapeHtmlStr(formatNodeSourceLabel(nd.source))}.</p><table><thead><tr><th>Đường</th><th class="num">Giới hạn</th><th class="num">Nghỉ</th><th class="num">Điển hình</th><th class="num">Đỉnh</th><th>Linh kiện</th></tr></thead><tbody>${rows}</tbody></table>${bat}`;
        })
        .join("");

      return `<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8"><title>Báo cáo khả thi</title><style>body{font-family:system-ui,-apple-system,Segoe UI,sans-serif;color:#0f172a;margin:24px;line-height:1.45}h1{margin:0 0 8px}h2{margin:18px 0 6px;border-bottom:1px solid #cbd5e1;padding-bottom:3px}table{border-collapse:collapse;width:100%;margin:8px 0;font-size:13px}th,td{border:1px solid #cbd5e1;padding:5px 7px;text-align:left}.num{text-align:right;white-space:nowrap}.verdict{padding:10px 12px;border-radius:6px;margin:10px 0;font-weight:700}.verdict-ok{background:#dcfce7;border:1px solid #16a34a}.verdict-risky{background:#fef3c7;border:1px solid #d97706}.verdict-fail{background:#fee2e2;border:1px solid #dc2626}.item{margin:6px 0}.where{color:#0369a1;font-size:12px}.sub{font-size:13px;color:#334155}.fix{color:#15803d}.note{margin-top:16px;padding-top:8px;border-top:1px solid #cbd5e1;font-style:italic;color:#475569;font-size:12px}</style></head><body><h1>Báo cáo khả thi</h1><div class="verdict verdict-${escapeHtmlStr(report.verdict || "ok")}">${escapeHtmlStr(verdictVi[report.verdict] || report.verdict)}</div><p>${escapeHtmlStr(report.summary || "")}</p><p><em>Tạo lúc ${escapeHtmlStr(report.generated || "")}.</em></p>${nodesHtml}${itemsHtml}<div class="note">${escapeHtmlStr(report.estimate_note || "")}</div></body></html>`;
    }

    function printFeasibilityReport() {
      const rep = lastFeasibilityReport;
      if (!rep) return "";
      const html = buildPrintableFeasibilityHtml(rep);
      // Populate DOM print sheet for @media print fallback (and inspection)
      if (feasibilityPrintSheet) {
        feasibilityPrintSheet.textContent = "";
        const h1 = document.createElement("h1");
        h1.textContent = "Báo cáo khả thi";
        const p = document.createElement("p");
        p.textContent = `${rep.verdict?.toUpperCase() || ""}: ${rep.summary || ""}`;
        const note = document.createElement("p");
        note.textContent = rep.estimate_note || "";
        feasibilityPrintSheet.append(h1, p, note);
      }
      const win = window.open("", "_blank", "width=900,height=720");
      if (win && win.document) {
        win.document.open();
        win.document.write(html);
        win.document.close();
        win.focus();
        setTimeout(() => {
          try {
            win.print();
          } catch (_e) {}
        }, 120);
      } else {
        window.print();
      }
      return html;
    }

    function scheduleWiringCheck() {
      if (!store || isFileProtocol || startInMockMode) return;
      const isMulti = Boolean(store.isMultiMode?.());
      const checkNodeId = isMulti ? store.getActiveNodeId() : "main";
      const ns = isMulti ? store.getNodeState(checkNodeId) : null;
      const profile = ns ? ns.profile : getSelectedBoardProfile();
      if (!profile || !Array.isArray(profile.pins) || profile.pins.length === 0) return;

      clearTimeout(wiringCheckTimer);
      wiringCheckTimer = setTimeout(async () => {
        const seq = ++wiringCheckSeq;
        try {
          const res = await fetch("/api/wiring/check", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              board: profile.id || selectedBoardId,
              wiring: store.getWiringObject(checkNodeId),
            }),
          });
          if (seq !== wiringCheckSeq) return;
          if (res.status === 404 || res.status === 405) {
            // Older bridge without /api/wiring/check -> fallback to /api/project/analyze
            analyzeProject({ promptBoardSwitch: false });
            return;
          }
          const data = await res.json().catch(() => null);
          if (seq !== wiringCheckSeq || !data || typeof data !== "object") return;
          if (data.wiring && !isMulti) {
            resolvedWiring = data.wiring;
          }
          lastAnalysisErrors = [];
          store.setIssuesAndConnections(data.issues || [], data.connections || [], checkNodeId);
          const errs = (data.issues || []).filter((i) => i.level === "error").map((i) => i.message);
          if (errs.length > 0) {
            setCompilerLog("error", errs.join("\n"));
            if (!isMulti && statusDetail) {
              const statusErr = `⚠ ${errs[0]}`;
              statusDetail.textContent = statusErr;
              lastSystemCheckStatusText = statusErr;
            }
            if (!isMulti) scene3d?.showToast?.(errs[0], "error");
          } else {
            if (!isMulti) clearSystemCheckStatusLine();
            if (compilerPanel.classList.contains("has-error")) {
              setCompilerLog("info", "Đấu dây hợp lệ.");
            }
          }
          if (typeof updateToolsIndicatorsAndStatusBar === "function") updateToolsIndicatorsAndStatusBar();
        } catch (_err) {
          // Ignore network errors during debounced check
        }
      }, 180);
    }

    function applyResolvedWiringUI(errors = []) {
      lastAnalysisErrors = Array.isArray(errors) ? errors : [];
      const profile = getSelectedBoardProfile();
      renderBuilderViews();
      applyEngineUI(profile);
    }

    async function analyzeProject({
      promptBoardSwitch = false,
      explicitBoard = null,
      parseSceneFromFiles = false,
      resetHistory = false,
    } = {}) {
      if (isFileProtocol || startInMockMode || projectFiles.size === 0) return null;

      const reqSeq = ++analyzeSeq;
      const hasSystemJson = projectFiles.has("system.json");
      const reqBody = { files: getProjectFilesArray() };
      const hintBoard = explicitBoard || selectedBoardId;
      if (!hasSystemJson && hintBoard && boards.some((b) => b.id === hintBoard)) {
        reqBody.board = hintBoard;
      }

      try {
        const res = await fetch("/api/project/analyze", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(reqBody),
        });
        if (reqSeq !== analyzeSeq) return null;
        if (res.status === 404) {
          projectApiSupported = false;
          return null;
        }
        const data = await res.json().catch(() => null);
        if (reqSeq !== analyzeSeq) return null;
        if (!data || typeof data !== "object") return null;

        projectApiSupported = true;

        // Phase G1 (§23.2–23.5): Multi-board project (`system.json` present or bridge returned `system.multi`)
        if (hasSystemJson || data.system?.multi) {
          hasActiveBoard = true;
          const sysInfo = data.system || null;
          const nodesData = data.nodes || {};
          const errors = [];
          if (Array.isArray(sysInfo?.errors)) {
            for (const e of sysInfo.errors) if (e && !errors.includes(e)) errors.push(e);
          }
          if (!data.ok && data.error && !errors.includes(data.error)) errors.push(data.error);
          for (const [nid, nd] of Object.entries(nodesData)) {
            for (const e of nd?.analysis?.errors || []) {
              const tagged = `[${nid}] ${e}`;
              if (!errors.includes(tagged)) errors.push(tagged);
            }
          }
          if (store) {
            store.syncFromSystemExternal({
              systemInfo: sysInfo,
              nodesData,
              files: projectFiles,
              boardsCatalog: boards,
              sceneReport: data.analysis?.scene || null,
              resetHistory,
              parseSceneFromFiles,
            });
            const activeNs = store.getNodeState(store.getActiveNodeId());
            if (activeNs?.boardId) {
              selectedBoardId = activeNs.boardId;
              if (boardSelect) boardSelect.value = selectedBoardId;
              applyBoardProfileUI(activeNs.profile, { skipWiring: true });
            }
            resolvedWiring = store.getWiringObject();
          }
          updateProjectInfoBar({ kind: "multi", board_reason: `${store?.nodes()?.length || 0} board` }, localIgnoredFiles, errors);
          applyResolvedWiringUI(errors);
          syncSerialNodeDropdown();
          updateMultiStatusBadge();
          updateSystemLinkStatusUI();
          renderFileTree();
          configController?.scheduleCheck?.();
          if (errors.length > 0) {
            clearSystemCheckStatusLine();
            setCompilerLog("error", errors.join("\n"), { fromSystemCheck: true });
          } else if (store?.sceneCorrupt && Array.isArray(store.sceneCorrupt.warnings)) {
            clearSystemCheckStatusLine();
            setCompilerLog("warning", `scene.json lỗi: ${store.sceneCorrupt.warnings.join("; ")}`);
          } else if (sysInfo?.warnings?.length) {
            setCompilerLog("warning", sysInfo.warnings.join("\n"), { fromSystemCheck: true });
            if (statusDetail) {
              const statusWarn = `⚠ ${sysInfo.warnings[0]}`;
              statusDetail.textContent = statusWarn;
              lastSystemCheckStatusText = statusWarn;
            }
          } else {
            clearSystemCheckFeedback("Dự án nhiều board hợp lệ.");
          }
          return data;
        }

        const analysis = data.analysis || null;
        const plan = data.plan || null;

        // If opening a new project and detected board differs from current board, ask before switching
        if (
          promptBoardSwitch &&
          analysis?.board &&
          analysis.board !== selectedBoardId &&
          boards.some((b) => b.id === analysis.board)
        ) {
          const targetBoard = boards.find((b) => b.id === analysis.board);
          const ok = window.confirm(
            `Dự án được nhận diện cho board "${targetBoard?.name || analysis.board}" (${analysis.board_reason || ""}). Chuyển sang board này?`
          );
          if (ok) {
            saveBoardId(analysis.board);
            selectedBoardId = analysis.board;
            if (boardSelect) boardSelect.value = analysis.board;
            applyBoardProfileUI(getSelectedBoardProfile(), { skipWiring: true });
            populateExamples(getFilteredExamples(analysis.board), { loadCode: false });
            if (labsApiSupported) refreshLabsForBoard(analysis.board);
            schedulePersistProject();
          } else {
            return analyzeProject({
              promptBoardSwitch: false,
              explicitBoard: selectedBoardId,
              parseSceneFromFiles,
              resetHistory,
            });
          }
        }

        // Merge browser-skipped + server-skipped ignored files (deduplicated by path)
        const serverIgnored = plan?.ignored || analysis?.ignored || [];
        const seen = new Set();
        const combinedIgnored = [];
        for (const it of [...localIgnoredFiles, ...serverIgnored]) {
          if (it && it.path && !seen.has(it.path)) {
            seen.add(it.path);
            combinedIgnored.push(it);
          }
        }

        const errors = [];
        if (!data.ok && data.error) errors.push(data.error);
        if (Array.isArray(analysis?.errors)) {
          for (const e of analysis.errors) {
            if (!errors.includes(e)) errors.push(e);
          }
        }

        updateProjectInfoBar(analysis, combinedIgnored, errors);

        if (data.ok && plan?.wiring) {
          resolvedWiring = plan.wiring;
        } else if (projectFiles.has("vhal.json")) {
          // Preserve explicit vhal.json wiring even if a pin has a validation error (e.g. after board swap)
          let parsedVhalWiring = null;
          try {
            const parsedVhal = JSON.parse(projectFiles.get("vhal.json") || "{}");
            if (parsedVhal && typeof parsedVhal.wiring === "object" && parsedVhal.wiring !== null) {
              parsedVhalWiring = parsedVhal.wiring;
            }
          } catch (_e) {}
          if (parsedVhalWiring) {
            resolvedWiring = parsedVhalWiring;
          } else if (analysis?.config?.wiring && typeof analysis.config.wiring === "object") {
            resolvedWiring = analysis.config.wiring;
          } else {
            resolvedWiring = getSelectedBoardProfile()?.wiring || null;
          }
        } else if (analysis?.config?.wiring && typeof analysis.config.wiring === "object") {
          resolvedWiring = { ...(getSelectedBoardProfile()?.wiring || {}), ...analysis.config.wiring };
        } else if (getSelectedBoardProfile()?.wiring) {
          resolvedWiring = getSelectedBoardProfile().wiring;
        }

        if (store) {
          store.syncFromExternal({
            boardId: selectedBoardId,
            profile: getSelectedBoardProfile(),
            files: projectFiles,
            resolvedWiring,
            connections: analysis?.connections || plan?.connections || null,
            issues: analysis?.issues || null,
            sceneReport: analysis?.scene || null,
            electrical: analysis?.electrical || null,
            powerConfig: analysis?.config?.power || null,
            resetHistory,
            parseSceneFromFiles,
          });
          scheduleElectricalCheck();
        }
        configController?.scheduleCheck?.();

        applyResolvedWiringUI(errors);

        const boardNoteMsgs = Array.isArray(analysis?.board_notes)
          ? analysis.board_notes.map((n) => String(n?.message || n?.code || "").trim()).filter(Boolean)
          : [];
        const combinedWarnings = [
          ...boardNoteMsgs,
          ...(Array.isArray(plan?.warnings) ? plan.warnings : []),
        ];

        if (errors.length > 0) {
          setCompilerLog("error", errors.join("\n"));
        } else if (store?.sceneCorrupt && Array.isArray(store.sceneCorrupt.warnings)) {
          setCompilerLog("warning", `scene.json lỗi: ${store.sceneCorrupt.warnings.join("; ")}`);
        } else if (combinedWarnings.length > 0) {
          setCompilerLog("warning", combinedWarnings.join("\n"));
          if (boardNoteMsgs.length > 0) {
            scene3d?.showToast?.(boardNoteMsgs[0], "warning");
          }
        } else if (compilerPanel.classList.contains("has-error")) {
          setCompilerLog("info", "Đấu dây hợp lệ.");
        }
        return data;
      } catch (_err) {
        return null;
      }
    }

    function loadExampleIntoProject(ex) {
      clearAvrCheckForNode();
      if (!ex) {
        setSingleFileProject("", getDefaultUserFile());
        return;
      }
      if (Array.isArray(ex.files) && ex.files.length > 0) {
        loadMultiFileProject(ex.files, { custom: false });
        analyzeProject({ promptBoardSwitch: false, parseSceneFromFiles: true, resetHistory: true });
      } else {
        setSingleFileProject(ex.code || "", getDefaultUserFile());
      }
    }

    function populateExamples(list, { loadCode = true } = {}) {
      examples = list;
      exampleSelect.innerHTML = "";
      if (list.length === 0) {
        const opt = document.createElement("option");
        opt.value = "";
        opt.textContent = "(Chưa có bài mẫu)";
        exampleSelect.appendChild(opt);
        if (loadCode) setSingleFileProject("", getDefaultUserFile());
        return;
      }
      list.forEach((ex, idx) => {
        const opt = document.createElement("option");
        opt.value = String(idx);
        opt.textContent = ex.name;
        exampleSelect.appendChild(opt);
      });
      currentExampleIdx = 0;
      exampleSelect.value = "0";
      if (loadCode) {
        loadExampleIntoProject(list[0]);
      }
    }

    function getEmulatorDisplayName(emuId) {
      const key = String(emuId || "").toLowerCase();
      if (key === "renode") return "Renode";
      if (key === "qemu") return "QEMU";
      return emuId ? String(emuId) : "Emulator";
    }

    function loadSavedEnginesMap() {
      try {
        const raw = window.localStorage.getItem(STORAGE_KEY_ENGINES);
        const parsed = raw ? JSON.parse(raw) : {};
        return parsed && typeof parsed === "object" ? parsed : {};
      } catch (_err) {
        return {};
      }
    }

    function saveEngineForBoard(boardId, engine) {
      try {
        const map = loadSavedEnginesMap();
        map[boardId] = engine;
        window.localStorage.setItem(STORAGE_KEY_ENGINES, JSON.stringify(map));
      } catch (_err) {
        // Ignore storage errors
      }
    }

    function getEffectiveEngine(profile = getSelectedBoardProfile(), nodeId = null) {
      if (demoSim.active) return "native";
      if (store?.isMultiMode?.()) {
        const nid = nodeId || store.getActiveNodeId();
        const ns = store.getNodeState(nid);
        const prof = profile || ns?.profile;
        const nEng = nodeEngines.get(nid) || "native";
        if (prof?.emulator?.available && nEng === "emulator") return "emulator";
        return "native";
      }
      if (profile?.emulator?.available && selectedEngine === "emulator") {
        return "emulator";
      }
      return "native";
    }

    function setNodeEngine(nodeId, nextEngine) {
      if (!nodeId) return;
      const ns = store?.getNodeState?.(nodeId);
      const prof = ns?.profile || getSelectedBoardProfile();
      const val = nextEngine === "emulator" && prof?.emulator?.available ? "emulator" : "native";
      nodeEngines.set(nodeId, val);
      if (store?.isMultiMode?.() && nodeId === store.getActiveNodeId()) {
        selectedEngine = val;
        applyEngineUI(prof);
      }
      renderStudioInspector();
    }

    function applyEngineUI(profile = getSelectedBoardProfile()) {
      const emuAvailable = Boolean(profile?.emulator?.available);
      if (engineToggleWrap) {
        engineToggleWrap.hidden = !emuAvailable;
      }

      const activeEngine = getEffectiveEngine(profile);
      if (btnEngineNative) {
        const isNative = activeEngine === "native";
        btnEngineNative.classList.toggle("active", isNative);
        btnEngineNative.setAttribute("aria-pressed", String(isNative));
      }
      if (btnEngineEmulator) {
        const isEmu = activeEngine === "emulator";
        btnEngineEmulator.classList.toggle("active", isEmu);
        btnEngineEmulator.setAttribute("aria-pressed", String(isEmu));
        if (emuAvailable) {
          const emuName = getEmulatorDisplayName(profile.emulator.emulator);
          btnEngineEmulator.title = `Biên dịch & chạy firmware thật trên ${emuName}`;
        }
      }

      if (activeEngine === "emulator" && emuAvailable) {
        const emuName = getEmulatorDisplayName(profile.emulator.emulator);
        board.applyFeatureSupport(profile.emulator.features || [], emuName);
      } else {
        board.applyFeatureSupport(null);
      }

      if (wiringEditor) wiringEditor.render(lastAnalysisErrors);
      if (workbench2d) workbench2d.render();
      if (scene3d) scene3d.syncFromStore();
      updateGradeButtonState();
      updateStudioChrome();
    }

    function setEngineSelection(nextEngine, { persist = true } = {}) {
      const profile = getSelectedBoardProfile();
      if (nextEngine === "emulator" && !profile?.emulator?.available) {
        selectedEngine = "native";
      } else {
        selectedEngine = nextEngine === "emulator" ? "emulator" : "native";
      }
      if (store?.isMultiMode?.()) {
        nodeEngines.set(store.getActiveNodeId(), selectedEngine);
      }
      if (persist && profile?.emulator?.available) {
        saveEngineForBoard(selectedBoardId, selectedEngine);
      }
      applyEngineUI(profile);
    }

    if (btnEngineNative) {
      btnEngineNative.addEventListener("click", () => setEngineSelection("native", { persist: true }));
    }
    if (btnEngineEmulator) {
      btnEngineEmulator.addEventListener("click", () => setEngineSelection("emulator", { persist: true }));
    }

    function applyBoardProfileUI(profile, { skipWiring = false } = {}) {
      board.applyProfile(profile);

      if (serialUartInfoEl) {
        serialUartInfoEl.textContent = profile?.uart || "UART";
      }

      if (editorLangBadge) {
        const isCpp = profile?.lang === "cpp";
        editorLangBadge.textContent = isCpp ? "C++" : "C";
        editorLangBadge.classList.toggle("is-cpp", isCpp);
        editorLangBadge.title = isCpp ? "Ngôn ngữ C++ (gnu++17)" : "Ngôn ngữ C (C11)";
      }

      if (boardHintEl) {
        const chipKey = getBoardChipKey(profile);
        const fwKey = getBoardFrameworkKey(profile);
        const chipFwKey = chipKey && fwKey ? `${chipKey}:${fwKey}` : "";
        const famFwKey = profile?.family && fwKey ? `${profile.family}:${fwKey}` : "";
        const hint =
          (profile &&
            (BOARD_HINTS[profile.id] ||
              (chipFwKey && BOARD_HINTS[chipFwKey]) ||
              (famFwKey && BOARD_HINTS[famFwKey]) ||
              BOARD_HINTS[profile.family])) ||
          "";
        boardHintEl.textContent = hint;
        boardHintEl.hidden = !hint;
      }

      if (profile?.emulator?.available) {
        const savedMap = loadSavedEnginesMap();
        selectedEngine = savedMap[profile.id] === "emulator" ? "emulator" : "native";
      } else {
        selectedEngine = "native";
      }
      if (!skipWiring) {
        resolvedWiring = profile?.wiring || null;
        if (store) {
          store.syncFromExternal({
            boardId: selectedBoardId,
            profile,
            files: projectFiles,
            resolvedWiring,
            resetHistory: true,
            parseSceneFromFiles: false,
          });
        }
        applyResolvedWiringUI([]);
      } else {
        applyEngineUI(profile);
      }
    }

    function applyBoardSelection(boardId, { loadFirstExample = true } = {}) {
      const prevBoardId = selectedBoardId;
      hasActiveBoard = Boolean(boardId);
      selectedBoardId = boardId;
      if (boardSelect && boardsApiSupported) {
        boardSelect.value = boardId;
      }
      if (prevBoardId && prevBoardId !== boardId) {
        const activeNid = store?.isMultiMode?.() ? store.getActiveNodeId() : "main";
        getNodeOutputSnap(activeNid).ws2812 = null;
        getNodeOutputSnap(activeNid).max7219 = null;
        clearAvrCheckForNode(activeNid);
        board.resetOutputs({ keepWs2812: false, keepMax7219: false });
        scene3d?.onHardwareState?.({ type: "reset", keepWs2812: false, keepMax7219: false, node: activeNid });
        workbench2d?.onHardwareState?.({ type: "reset", keepWs2812: false, keepMax7219: false, node: activeNid });
      }
      const profile = getSelectedBoardProfile();
      applyBoardProfileUI(profile);
      renderAvrCheckUI();
      populateExamples(getFilteredExamples(boardId), { loadCode: loadFirstExample });
      if (labsApiSupported) {
        refreshLabsForBoard(boardId);
      }
      updateStudioChrome();
    }

    /* ---------- Panel Bài tập & Chấm tự động ---------- */
    function loadSavedLabsMap() {
      try {
        const raw = window.localStorage.getItem(STORAGE_KEY_LABS);
        const parsed = raw ? JSON.parse(raw) : {};
        return parsed && typeof parsed === "object" ? parsed : {};
      } catch (_err) {
        return {};
      }
    }

    function saveLabForBoard(boardId, labId) {
      try {
        const map = loadSavedLabsMap();
        map[boardId] = labId;
        window.localStorage.setItem(STORAGE_KEY_LABS, JSON.stringify(map));
      } catch (_err) {
        // Ignore storage errors
      }
    }

    function getSelectedLab() {
      return filteredLabs.find((l) => l.id === selectedLabId) || null;
    }

    function isUsingProjectWiringForLab() {
      return Boolean(projectOverridesLabWiring && (projectFiles.has("vhal.json") || projectFiles.size > 1));
    }

    function updateLabWiringNotice() {
      if (!labProjectWiringNoticeEl) return;
      const show = Boolean(selectedLabId && isUsingProjectWiringForLab());
      labProjectWiringNoticeEl.hidden = !show;
      labProjectWiringNoticeEl.textContent = show
        ? "Đang chấm theo đấu dây của dự án, không phải của lab"
        : "";
    }

    function getEffectiveLabWiring(lab, boardId = selectedBoardId) {
      if (!lab || typeof lab !== "object") return null;
      const base = lab.wiring && typeof lab.wiring === "object" ? lab.wiring : null;
      const byBoard =
        boardId && lab.wiring_by_board && typeof lab.wiring_by_board === "object"
          ? lab.wiring_by_board[boardId]
          : null;
      const override = byBoard && typeof byBoard === "object" ? byBoard : null;
      if (!base && !override) return null;
      return { ...(base || {}), ...(override || {}) };
    }

    function applyLabContextWiring(lab) {
      activeLabContext = true;
      projectOverridesLabWiring = false;
      updateLabWiringNotice();

      const profile = getSelectedBoardProfile();
      const labWiring = getEffectiveLabWiring(lab, selectedBoardId);
      const hasPins = Boolean(profile && Array.isArray(profile.pins) && profile.pins.length > 0);

      if (!labWiring || !hasPins) {
        resolvedWiring = profile?.wiring || null;
        if (store) {
          store.syncFromExternal({
            boardId: selectedBoardId,
            profile,
            files: projectFiles,
            resolvedWiring,
            resetHistory: true,
            parseSceneFromFiles: false,
          });
        }
        applyResolvedWiringUI([]);
        return;
      }

      // Immediately reflect lab.wiring on board & workbench without writing a user vhal.json
      const baseWiring = profile.wiring && typeof profile.wiring === "object" ? profile.wiring : {};
      resolvedWiring = { ...baseWiring, ...labWiring };
      if (labWiring.i2c && typeof labWiring.i2c === "object") {
        resolvedWiring.i2c = { ...labWiring.i2c };
      }
      if (store) {
        store.syncFromExternal({
          boardId: selectedBoardId,
          profile,
          files: projectFiles,
          resolvedWiring,
          resetHistory: true,
          parseSceneFromFiles: false,
        });
      }
      applyResolvedWiringUI([]);

      // Resolve exact connections & wiring via runtime /api/wiring/check
      if (!isFileProtocol && !startInMockMode) {
        const seq = ++wiringCheckSeq;
        const targetLabId = lab.id;
        const targetBoardId = selectedBoardId;
        fetch("/api/wiring/check", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ board: targetBoardId, wiring: labWiring }),
        })
          .then((res) => (res.ok ? res.json() : null))
          .then((data) => {
            if (
              seq !== wiringCheckSeq ||
              !data ||
              !activeLabContext ||
              projectOverridesLabWiring ||
              selectedLabId !== targetLabId ||
              selectedBoardId !== targetBoardId
            ) {
              return;
            }
            if (data.wiring) {
              resolvedWiring = data.wiring;
            }
            if (store) {
              store.syncFromExternal({
                boardId: selectedBoardId,
                profile: getSelectedBoardProfile(),
                files: projectFiles,
                resolvedWiring,
                connections: data.connections || null,
                issues: data.issues || null,
                resetHistory: true,
                parseSceneFromFiles: false,
              });
            }
            applyResolvedWiringUI([]);
          })
          .catch(() => {});
      }
    }

    function switchToLabContext(lab) {
      const keepCode =
        activeFilePath && activeFilePath !== "vhal.json" && activeFilePath !== "scene.json"
          ? codeEditor.value
          : projectFiles.get(mainFilePath) || "";
      if (window.VhalProject) window.VhalProject.clearProjectState();
      setSingleFileProject(keepCode, getDefaultUserFile());
      applyLabContextWiring(lab);
    }

    function getLabGradingSupport(lab, profile) {
      const emu = profile?.emulator;
      if (!emu?.available) {
        return {
          native: true,
          hasEmulator: false,
          emulator: false,
          emuName: null,
          missing: [],
          noVirtualClock: false,
        };
      }
      const feats = Array.isArray(emu.features) ? emu.features : [];
      const emuName = getEmulatorDisplayName(emu.emulator);
      const noVirtualClock = !feats.includes("virtual_clock");
      const requires = Array.isArray(lab?.requires) ? lab.requires : [];
      const missing = requires.filter((req) => !feats.includes(req));
      return {
        native: true,
        hasEmulator: true,
        emulator: !noVirtualClock && missing.length === 0,
        emuName,
        missing,
        noVirtualClock,
      };
    }

    function renderLabGradeSupport(lab, profile = getSelectedBoardProfile()) {
      if (!labGradeSupportEl) return;
      if (!lab) {
        labGradeSupportEl.hidden = true;
        labGradeSupportEl.textContent = "";
        return;
      }

      const support = getLabGradingSupport(lab, profile);
      labGradeSupportEl.hidden = false;
      labGradeSupportEl.textContent = "";

      const labelEl = document.createElement("span");
      labelEl.className = "lab-grade-support-label";
      labelEl.textContent = "Chấm được:";

      const enginesEl = document.createElement("span");
      enginesEl.className = "lab-grade-support-engines";
      enginesEl.textContent =
        support.hasEmulator && support.emulator
          ? `Mô phỏng nhanh · ${support.emuName}`
          : "Mô phỏng nhanh";

      labGradeSupportEl.append(labelEl, enginesEl);

      if (support.hasEmulator && !support.emulator) {
        const noteEl = document.createElement("span");
        noteEl.className = "lab-grade-support-note";
        noteEl.textContent = support.noVirtualClock
          ? `${support.emuName}: chưa có đồng hồ ảo`
          : `${support.emuName}: thiếu ${support.missing.join(", ")}`;
        labGradeSupportEl.appendChild(noteEl);
      }
    }

    function updateGradeButtonState() {
      if (!btnGrade) return;
      const profile = getSelectedBoardProfile();
      const engine = getEffectiveEngine(profile);
      if (demoSim.active) {
        btnGrade.disabled = true;
        btnGrade.title = "Cần bridge để chấm bài";
      } else if (isGrading) {
        btnGrade.disabled = true;
        btnGrade.title = "Đang chấm bài...";
      } else if (!selectedLabId) {
        btnGrade.disabled = true;
        btnGrade.title = "Chưa chọn bài tập";
      } else if (engine === "emulator") {
        const support = getLabGradingSupport(getSelectedLab(), profile);
        if (!support.emulator) {
          btnGrade.disabled = true;
          btnGrade.title = support.noVirtualClock
            ? `Chấm bài trên ${support.emuName} chưa hỗ trợ — dùng Mô phỏng nhanh`
            : `Chấm bài trên ${support.emuName} chưa hỗ trợ (thiếu: ${support.missing.join(", ")}) — dùng Mô phỏng nhanh`;
        } else {
          btnGrade.disabled = false;
          btnGrade.title = `Chấm bài bằng ${support.emuName} (POST /api/grade)`;
        }
      } else {
        btnGrade.disabled = false;
        btnGrade.title = "Chấm bài tự động bằng đồng hồ ảo (POST /api/grade)";
      }
    }

    function setGradeSummary(kind, labelText, scoreText = "") {
      if (!gradeSummaryEl) return;
      gradeSummaryEl.className = "grade-summary";
      if (kind) gradeSummaryEl.classList.add(`grade-${kind}`);
      gradeSummaryEl.textContent = "";

      const span = document.createElement("span");
      span.className = "grade-summary-text";
      span.textContent = labelText;
      gradeSummaryEl.appendChild(span);

      if (scoreText) {
        const pill = document.createElement("span");
        pill.className = "grade-score-pill";
        pill.textContent = scoreText;
        gradeSummaryEl.appendChild(pill);
      }
    }

    function renderLabTestSpecs(lab) {
      if (!labTestsListEl) return;
      labTestsListEl.textContent = "";
      if (!lab || !Array.isArray(lab.tests) || lab.tests.length === 0) {
        const empty = document.createElement("div");
        empty.className = "grade-summary-text";
        empty.textContent = "Chưa có danh sách test cho bài tập này.";
        labTestsListEl.appendChild(empty);
        return;
      }

      lab.tests.forEach((t, idx) => {
        const item = document.createElement("div");
        item.className = "grade-test-item";
        item.dataset.testIndex = String(idx);

        const row = document.createElement("div");
        row.className = "grade-test-btn";
        row.style.cursor = "default";

        const main = document.createElement("div");
        main.className = "grade-test-main";

        const head = document.createElement("div");
        head.className = "grade-test-head";

        const icon = document.createElement("span");
        icon.className = "grade-icon pending";
        icon.textContent = "•";

        const nameEl = document.createElement("span");
        nameEl.className = "grade-test-name";
        nameEl.textContent = t.name || "Test";

        head.append(icon, nameEl);
        main.appendChild(head);

        const pts = document.createElement("span");
        pts.className = "grade-test-points";
        pts.textContent = `${t.points ?? 1} đ`;

        row.append(main, pts);
        item.appendChild(row);
        labTestsListEl.appendChild(item);
      });
    }

    function renderGradeResults(report) {
      if (!labTestsListEl) return;
      labTestsListEl.textContent = "";

      const tests = Array.isArray(report.tests) ? report.tests : [];
      tests.forEach((t) => {
        const item = document.createElement("div");
        item.className = `grade-test-item ${t.passed ? "is-pass" : "is-fail"}`;

        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "grade-test-btn";
        btn.setAttribute("aria-expanded", "false");

        const main = document.createElement("div");
        main.className = "grade-test-main";

        const head = document.createElement("div");
        head.className = "grade-test-head";

        const icon = document.createElement("span");
        icon.className = `grade-icon ${t.passed ? "pass" : "fail"}`;
        icon.textContent = t.passed ? "✓" : "✗";

        const nameEl = document.createElement("span");
        nameEl.className = "grade-test-name";
        nameEl.textContent = t.name || "Test";

        head.append(icon, nameEl);
        main.appendChild(head);

        if (!t.passed && t.failure && typeof t.failure === "object") {
          const failEl = document.createElement("div");
          failEl.className = "grade-test-failure";
          const parts = [];
          if (t.failure.desc) parts.push(t.failure.desc);
          if (t.failure.message) parts.push(t.failure.message);
          if (typeof t.failure.t === "number") {
            const tTag = `t=${t.failure.t} ms`;
            if (!parts.some((p) => p.includes(tTag))) {
              parts.push(`(${tTag})`);
            }
          }
          failEl.textContent = parts.join(" — ");
          main.appendChild(failEl);
        }

        const pts = document.createElement("span");
        pts.className = "grade-test-points";
        pts.textContent = `${t.earned ?? 0} / ${t.points ?? 0} đ ▸`;

        btn.append(main, pts);

        // Expandable details: UART output + warnings
        const details = document.createElement("div");
        details.className = "grade-test-details";
        details.hidden = true;

        const uartLabel = document.createElement("div");
        uartLabel.className = "grade-detail-label";
        uartLabel.textContent = "UART Output";

        const uartPre = document.createElement("pre");
        uartPre.className = "grade-test-uart";
        uartPre.textContent = typeof t.uart === "string" && t.uart.length > 0 ? t.uart : "(Không có dữ liệu UART)";

        details.append(uartLabel, uartPre);

        const warns = Array.isArray(t.warnings) ? t.warnings : [];
        if (warns.length > 0) {
          const warnLabel = document.createElement("div");
          warnLabel.className = "grade-detail-label";
          warnLabel.textContent = `Warnings (${warns.length})`;

          const warnList = document.createElement("ul");
          warnList.className = "grade-test-warnings";
          warns.forEach((w) => {
            const li = document.createElement("li");
            li.textContent = String(w);
            warnList.appendChild(li);
          });
          details.append(warnLabel, warnList);
        }

        btn.addEventListener("click", () => {
          const opening = details.hidden;
          details.hidden = !opening;
          btn.setAttribute("aria-expanded", String(opening));
          pts.textContent = `${t.earned ?? 0} / ${t.points ?? 0} đ ${opening ? "▾" : "▸"}`;
        });

        item.append(btn, details);
        labTestsListEl.appendChild(item);
      });
    }

    function selectLab(labId, { persist = true, userTriggered = false } = {}) {
      const nextLab = filteredLabs.find((l) => l.id === labId) || null;

      if (userTriggered && nextLab) {
        const hasOtherProject = Boolean(
          isCustomProject ||
          projectFiles.has("vhal.json") ||
          projectFiles.has("scene.json") ||
          projectFiles.size > 1 ||
          (store && store.canUndo())
        );
        const switchingDirty = Boolean(
          isEditorDirty && (hasOtherProject || (activeLabContext && labId !== selectedLabId))
        );
        if (hasOtherProject || switchingDirty) {
          const ok = window.confirm(
            `Dự án đang mở có thay đổi chưa lưu (code, đấu dây hoặc cảnh). Chuyển sang "${nextLab.title || labId}" sẽ chuyển về bối cảnh lab (code một file + đấu dây của lab) và bỏ vhal.json/scene.json của dự án cũ?`
          );
          if (!ok) return;
        }
      }

      selectedLabId = labId;
      if (persist && labId) {
        saveLabForBoard(selectedBoardId, labId);
      }

      if (labListEl) {
        labListEl.querySelectorAll(".lab-card").forEach((card) => {
          const isActive = card.dataset.labId === labId;
          card.classList.toggle("active", isActive);
          card.setAttribute("aria-selected", String(isActive));
        });
      }

      const lab = getSelectedLab();
      if (userTriggered && lab) {
        switchToLabContext(lab);
      }

      renderLabGradeSupport(lab);
      updateLabWiringNotice();
      if (!lab) {
        if (labReadmeEl) labReadmeEl.textContent = "Board hiện tại chưa có bài tập nào.";
        if (labMaxScoreBadge) labMaxScoreBadge.textContent = "";
        if (btnLoadStarter) btnLoadStarter.hidden = true;
        setGradeSummary("", "Không có bài tập cho board này.");
        renderLabTestSpecs(null);
        updateGradeButtonState();
        return;
      }

      if (labMaxScoreBadge) {
        labMaxScoreBadge.textContent = `Tối đa ${lab.max_score ?? 0} điểm • ${(lab.tests || []).length} test`;
      }

      if (labReadmeEl) {
        const mdHtml =
          typeof window.renderSafeMarkdown === "function"
            ? window.renderSafeMarkdown(lab.readme || "")
            : "";
        labReadmeEl.innerHTML = mdHtml;
        labReadmeEl.scrollTop = 0;
      }

      const hasStarter = Boolean(
        lab.starters && typeof lab.starters[selectedBoardId] === "string"
      );
      if (btnLoadStarter) {
        btnLoadStarter.hidden = !hasStarter;
      }

      setGradeSummary(
        "",
        `Sẵn sàng chấm: ${lab.title}`,
        `0 / ${lab.max_score ?? 0} đ`
      );
      renderLabTestSpecs(lab);
      updateGradeButtonState();
      updateStudioChrome();
    }

    function refreshLabsForBoard(boardId) {
      if (!labsPanel || !labListEl) return;
      filteredLabs = allLabs
        .filter((lab) => Array.isArray(lab.boards) && lab.boards.includes(boardId))
        .sort((a, b) => (a.order ?? 0) - (b.order ?? 0) || String(a.id).localeCompare(String(b.id)));

      labListEl.textContent = "";
      filteredLabs.forEach((lab) => {
        const card = document.createElement("button");
        card.type = "button";
        card.className = "lab-card";
        card.dataset.labId = lab.id;
        card.setAttribute("role", "option");
        card.setAttribute("aria-selected", "false");

        const titleEl = document.createElement("span");
        titleEl.className = "lab-card-title";
        titleEl.textContent = lab.title || lab.id;

        const sumEl = document.createElement("span");
        sumEl.className = "lab-card-summary";
        sumEl.textContent = lab.summary || "";

        card.append(titleEl, sumEl);
        card.addEventListener("click", () => selectLab(lab.id, { persist: true, userTriggered: true }));
        labListEl.appendChild(card);
      });

      const savedMap = loadSavedLabsMap();
      const savedLabId = savedMap[boardId];
      if (savedLabId && filteredLabs.some((l) => l.id === savedLabId)) {
        selectLab(savedLabId, { persist: false });
      } else if (filteredLabs.length > 0) {
        selectLab(filteredLabs[0].id, { persist: false });
      } else {
        selectLab(null, { persist: false });
      }
    }

    if (btnLoadStarter) {
      btnLoadStarter.addEventListener("click", () => {
        const lab = getSelectedLab();
        const starter = lab && lab.starters ? lab.starters[selectedBoardId] : null;
        if (typeof starter !== "string") return;

        if (isEditorDirty) {
          const ok = window.confirm(
            "Code trong editor đã được chỉnh sửa. Bạn có chắc muốn nạp code mẫu của bài tập này và ghi đè thay đổi?"
          );
          if (!ok) return;
        }

        setSingleFileProject(starter, getDefaultUserFile());
        // Phase F1 (§16.4 & §15.8) + G-F5-1: stay in single-file lab context with lab.wiring
        applyLabContextWiring(lab);
        setCompilerLog("info", `Đã nạp code mẫu cho ${lab.title} (${selectedBoardId}).`);
      });
    }

    function createGradeId() {
      if (window.crypto && typeof window.crypto.randomUUID === "function") {
        return window.crypto.randomUUID();
      }
      return `g_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 10)}`;
    }

    function setGradeProgress({ phaseText, countText = "", percent = 0, indeterminate = false }) {
      if (!gradeProgressWrap) return;
      gradeProgressWrap.hidden = false;
      if (gradeProgressPhaseEl) {
        gradeProgressPhaseEl.textContent = phaseText || "";
      }
      if (gradeProgressCountEl) {
        gradeProgressCountEl.textContent = countText;
      }
      if (gradeProgressBarEl) {
        gradeProgressBarEl.classList.toggle("is-indeterminate", Boolean(indeterminate));
        gradeProgressBarEl.style.width = indeterminate
          ? ""
          : `${Math.max(0, Math.min(100, Math.round(percent)))}%`;
      }
      if (gradeProgressTrackEl) {
        gradeProgressTrackEl.setAttribute(
          "aria-valuenow",
          indeterminate ? "0" : String(Math.max(0, Math.min(100, Math.round(percent))))
        );
      }
    }

    function hideGradeProgress() {
      if (!gradeProgressWrap) return;
      gradeProgressWrap.hidden = true;
      if (gradeProgressBarEl) {
        gradeProgressBarEl.classList.remove("is-indeterminate");
        gradeProgressBarEl.style.width = "0%";
      }
      if (gradeProgressCountEl) gradeProgressCountEl.textContent = "";
    }

    function updateLiveGradeTestItem(index, testName, passed) {
      if (!labTestsListEl || !Number.isInteger(index) || index < 0) return;
      const item = labTestsListEl.querySelector(`.grade-test-item[data-test-index="${index}"]`);
      if (!item) return;

      item.classList.remove("is-pass", "is-fail");
      item.classList.add(passed ? "is-pass" : "is-fail");

      const icon = item.querySelector(".grade-icon");
      if (icon) {
        icon.classList.remove("pending", "pass", "fail");
        icon.classList.add(passed ? "pass" : "fail");
        icon.textContent = passed ? "✓" : "✗";
      }

      if (typeof testName === "string" && testName.length > 0) {
        const nameEl = item.querySelector(".grade-test-name");
        if (nameEl) nameEl.textContent = testName;
      }
    }

    function handleGradeProgress(msg) {
      if (!isGrading || !activeGradeId || msg.grade_id !== activeGradeId) return;

      const phase = msg.phase;
      if (phase === "queued") {
        setGradeProgress({ phaseText: "Đang chờ…", indeterminate: true });
        setGradeSummary("running", "Đang chờ lượt chấm…");
      } else if (phase === "build") {
        setGradeProgress({ phaseText: "Đang biên dịch…", indeterminate: true });
        setGradeSummary("running", "Đang biên dịch…");
      } else if (phase === "tests") {
        const done = Math.max(0, Number(msg.done) || 0);
        const total = Math.max(0, Number(msg.total) || 0);
        const pct = total > 0 ? (done / total) * 100 : 0;
        const phaseText = total > 0 ? `Đang chạy test ${done}/${total}` : "Đang chạy test…";
        setGradeProgress({
          phaseText,
          countText: total > 0 ? `${done}/${total}` : "",
          percent: pct,
          indeterminate: false,
        });
        setGradeSummary("running", phaseText);
        if (typeof msg.index === "number" && typeof msg.passed === "boolean") {
          updateLiveGradeTestItem(msg.index, msg.test, msg.passed);
        }
      }
    }

    async function cancelCurrentGrade() {
      if (demoSim.active || !isGrading || !activeGradeId || isCancellingGrade) return;
      isCancellingGrade = true;
      if (btnGradeCancel) {
        btnGradeCancel.disabled = true;
        btnGradeCancel.textContent = "Đang hủy…";
      }
      setGradeProgress({ phaseText: "Đang hủy chấm bài…", indeterminate: true });
      try {
        await fetch("/api/grade/cancel", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ grade_id: activeGradeId }),
        });
      } catch (_err) {
        // Ignore network errors on cancel; /api/grade will resolve or reject
      }
    }

    async function gradeCurrentLab() {
      if (demoSim.active || isGrading || !selectedLabId) return;
      const lab = getSelectedLab();
      if (!lab) return;

      const gradeId = createGradeId();
      isGrading = true;
      activeGradeId = gradeId;
      isCancellingGrade = false;
      btnGrade.textContent = "Đang chấm…";
      if (btnGradeCancel) {
        btnGradeCancel.hidden = false;
        btnGradeCancel.disabled = false;
        btnGradeCancel.textContent = "✕ Hủy";
      }
      updateGradeButtonState();
      renderLabTestSpecs(lab);
      setGradeProgress({ phaseText: "Đang chờ…", indeterminate: true });
      setGradeSummary("running", "Đang chấm…");

      const engine = getEffectiveEngine();
      try {
        // Phase F5 G-F5-1 (§15.8): in single-file lab context (no project override/vhal.json),
        // send {code} so bridge/runtime applies lab.wiring (or board default).
        // When user opened a project after selecting lab, send {files} so project wiring wins.
        const useFiles =
          isUsingProjectWiringForLab() || projectFiles.size > 1 || projectFiles.has("vhal.json");
        const bodyObj = useFiles
          ? { files: getProjectFilesArray(), board: selectedBoardId, lab: selectedLabId, engine, grade_id: gradeId }
          : { code: codeEditor.value, board: selectedBoardId, lab: selectedLabId, engine, grade_id: gradeId };
        const res = await fetch("/api/grade", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(bodyObj),
        });
        const data = await res.json().catch(() => null);

        if (!res.ok || !data || typeof data !== "object") {
          setGradeSummary("error", `Lỗi chấm bài (HTTP ${res.status}). Hãy thử lại.`);
          return;
        }

        if (data.cancelled) {
          setGradeSummary("cancelled", data.error || "Đã hủy chấm bài");
          renderLabTestSpecs(lab);
          return;
        }

        if (!data.ok) {
          const errMsg = data.error || "Biên dịch thất bại khi chấm bài.";
          setCompilerLog("error", errMsg);
          const maxSc = data.max_score ?? lab.max_score ?? 0;
          setGradeSummary(
            "error",
            "Build lỗi — xem chi tiết trong Compiler & Build Output.",
            `0 / ${maxSc} đ`
          );
          renderLabTestSpecs(lab);
          return;
        }

        if (typeof data.build_log === "string" && data.build_log.trim() !== "") {
          setCompilerLog("warning", data.build_log.trim());
        }

        const score = Number(data.score ?? 0);
        const maxScore = Number(data.max_score ?? lab.max_score ?? 0);
        if (maxScore > 0 && score >= maxScore) {
          setGradeSummary("perfect", "Xuất sắc! Đạt điểm tối đa.", `${score} / ${maxScore} đ`);
        } else if (score > 0) {
          setGradeSummary("partial", "Chưa đạt tối đa — kiểm tra các test bị trượt.", `${score} / ${maxScore} đ`);
        } else {
          setGradeSummary("zero", "Chưa đạt test nào — kiểm tra lỗi bên dưới.", `${score} / ${maxScore} đ`);
        }

        renderGradeResults(data);
      } catch (err) {
        setGradeSummary("error", `Lỗi kết nối tới /api/grade: ${err.message}`);
      } finally {
        isGrading = false;
        activeGradeId = null;
        isCancellingGrade = false;
        hideGradeProgress();
        if (btnGradeCancel) {
          btnGradeCancel.hidden = true;
          btnGradeCancel.disabled = false;
          btnGradeCancel.textContent = "✕ Hủy";
        }
        btnGrade.textContent = "✓ Chấm bài";
        updateGradeButtonState();
      }
    }

    if (btnGrade) {
      btnGrade.addEventListener("click", gradeCurrentLab);
    }
    if (btnGradeCancel) {
      btnGradeCancel.addEventListener("click", cancelCurrentGrade);
    }

    async function loadBoardsAndExamples() {
      if (isFileProtocol || startInMockMode) {
        boardsApiSupported = false;
        labsApiSupported = false;
        if (boardSelectorWrap) boardSelectorWrap.hidden = true;
        if (labsPanel) labsPanel.hidden = true;
        applyBoardProfileUI(null);
        allExamples = [...FALLBACK_EXAMPLES];
        populateExamples(allExamples);
        return;
      }

      const [boardsRes, examplesRes, labsRes, partsRes, savedProjRes] = await Promise.allSettled([
        fetch("/api/boards"),
        fetch("/api/examples"),
        fetch("/api/labs"),
        fetch("/api/parts"),
        window.VhalProject ? window.VhalProject.loadProjectState() : Promise.resolve(null),
      ]);

      // Resolve recent-project state BEFORE rendering #part-library so Mở gần đây is never racing boot
      const savedProj = savedProjRes.status === "fulfilled" ? savedProjRes.value : null;
      hasSavedRecentProject = Boolean(
        savedProj && Array.isArray(savedProj.files) && savedProj.files.length > 0
      );
      updateRecentButtonState();

      // 0. Parse /api/parts (Phase F1 §16.2; fallback catalog if 404 on old bridge)
      if (partsRes.status === "fulfilled" && partsRes.value.ok && store) {
        try {
          const partsData = await partsRes.value.json();
          if (partsData && Array.isArray(partsData.parts)) {
            store.setCatalog(partsData, { fromServer: true });
          }
        } catch (_err) {
          // Keep fallback catalog
        }
      }

      // 1. Parse /api/boards (gracefully degrade on 404 / old bridge)
      if (boardsRes.status === "fulfilled" && boardsRes.value.ok) {
        try {
          const data = await boardsRes.value.json();
          if (Array.isArray(data) && data.length > 0) {
            boards = data;
            if (store?.setBoardsCatalog) store.setBoardsCatalog(boards);
            window.__vhalBoards = boards.map((b) => b.id);
            boardsApiSupported = true;
            boardSelect.innerHTML = "";
            const groupedBoards = new Map();
            for (const g of BOARD_FAMILY_GROUPS) groupedBoards.set(g.key, []);
            for (const b of boards) {
              const gKey = getBoardFamilyGroupKey(b);
              if (!groupedBoards.has(gKey)) groupedBoards.set(gKey, []);
              groupedBoards.get(gKey).push(b);
            }
            for (const g of BOARD_FAMILY_GROUPS) {
              const list = groupedBoards.get(g.key) || [];
              if (list.length === 0) continue;
              const og = document.createElement("optgroup");
              og.label = g.label;
              og.dataset.boardFamily = g.key;
              for (const b of list) {
                const opt = document.createElement("option");
                opt.value = b.id;
                opt.textContent = b.name;
                og.appendChild(opt);
              }
              boardSelect.appendChild(og);
            }
            boardSelectorWrap.hidden = false;

            const saved = loadSavedBoardId();
            if (boards.some((b) => b.id === saved)) {
              selectedBoardId = saved;
            } else if (boards.some((b) => b.id === "generic")) {
              selectedBoardId = "generic";
            } else {
              selectedBoardId = boards[0].id;
            }
          }
        } catch (_err) {
          boardsApiSupported = false;
        }
      }

      if (!boardsApiSupported) {
        boards = [];
        selectedBoardId = "generic";
        if (boardSelectorWrap) boardSelectorWrap.hidden = true;
      }

      // 2. Parse /api/examples
      let loadedExamples = null;
      if (examplesRes.status === "fulfilled" && examplesRes.value.ok) {
        try {
          const data = await examplesRes.value.json();
          if (Array.isArray(data) && data.length > 0) {
            loadedExamples = data;
          }
        } catch (_err) {
          // Ignore parse error and fallback
        }
      }

      // 3. Parse /api/labs (gracefully degrade on 404 / old bridge)
      labsApiSupported = false;
      allLabs = [];
      if (labsRes.status === "fulfilled" && labsRes.value.ok) {
        try {
          const data = await labsRes.value.json();
          if (Array.isArray(data) && data.length > 0) {
            allLabs = data;
            labsApiSupported = true;
          }
        } catch (_err) {
          labsApiSupported = false;
        }
      }
      if (labsPanel) {
        labsPanel.hidden = !labsApiSupported;
      }

      allExamples = loadedExamples || [...FALLBACK_EXAMPLES];
      renderSamplesMenu();

      // Phase F7 (§22.4): Always start on a clean empty table (no board, no example, no lab).
      // Any previously saved project stays available under "Dự án → Mở gần đây".
      updateRecentButtonState();

      if (!hasActiveBoard) {
        resetToEmptyStudio({ confirm: false });
        setDockExpanded(false);
      }
    }

    /* ---------- Project Bar Events (Open Folder / Zip / Drag-Drop / Export / Wiring) ---------- */
    if (btnToggleTree) {
      btnToggleTree.addEventListener("click", () => {
        setFileTreeVisible(fileTreeSidebar ? fileTreeSidebar.hidden : false);
      });
    }

    if (btnNewFile) {
      btnNewFile.addEventListener("click", () => {
        const raw = window.prompt("Nhập đường dẫn file mới (vd: Core/Src/helper.c hoặc vhal.json):");
        if (!raw) return;
        const clean = window.VhalProject ? window.VhalProject.normalizeRelPath(raw) : raw.trim();
        if (window.VhalProject && !window.VhalProject.validatePath(clean)) {
          window.alert("Đường dẫn không hợp lệ.");
          return;
        }
        if (projectFiles.has(clean)) {
          openProjectFile(clean);
          return;
        }
        projectFiles.set(clean, "");
        isCustomProject = true;
        openProjectFile(clean);
        setFileTreeVisible(true);
        schedulePersistProject();
      });
    }

    async function handleImportedProject(result, sourceLabel) {
      if (bootReadyPromise) {
        try {
          await bootReadyPromise;
        } catch (_e) {}
      }
      if (!result || !Array.isArray(result.files) || result.files.length === 0) {
        setCompilerLog("error", `Không tìm thấy file mã nguồn hợp lệ trong ${sourceLabel}.`);
        return;
      }
      const isMultiImport = result.files.some((f) => f.path === "system.json");
      // Determine target board from vhal.json when importing onto an empty table
      if (!hasActiveBoard && boards.length > 0) {
        let detectedBoard = "";
        const vhalFile = result.files.find((f) => f.path === "vhal.json");
        if (vhalFile) {
          try {
            const parsed = JSON.parse(vhalFile.content);
            if (parsed?.board && boards.some((b) => b.id === parsed.board)) {
              detectedBoard = parsed.board;
            }
          } catch (_e) {}
        }
        if (!detectedBoard) {
          detectedBoard = boards.some((b) => b.id === "nucleo_f446re") ? "nucleo_f446re" : boards[0].id;
        }
        hasActiveBoard = true;
        selectedBoardId = detectedBoard;
        if (boardSelect) boardSelect.value = detectedBoard;
        applyBoardProfileUI(getSelectedBoardProfile(), { skipWiring: true });
      }
      loadMultiFileProject(result.files, { custom: true, localIgnored: result.ignored || [] });
      projectOverridesLabWiring = true;
      activeLabContext = false;
      updateLabWiringNotice();
      setCompilerLog(
        "info",
        `Đã mở ${result.files.length} file từ ${sourceLabel}` +
          (result.ignored?.length ? ` (bỏ qua ${result.ignored.length} file không cần thiết).` : ".")
      );
      await analyzeProject({ promptBoardSwitch: !isMultiImport, parseSceneFromFiles: true, resetHistory: true });
      updateLabWiringNotice();
      updateStudioChrome();
      if (store?.scene?.view?.camera) {
        scene3d?.applyViewFromStore();
      } else {
        scene3d?.fitToContent({ saveView: false });
      }
    }

    if (btnOpenFolder && inputOpenFolder) {
      btnOpenFolder.addEventListener("click", () => inputOpenFolder.click());
      inputOpenFolder.addEventListener("change", async () => {
        if (!inputOpenFolder.files || inputOpenFolder.files.length === 0) return;
        try {
          const res = await window.VhalProject.readFromFileList(inputOpenFolder.files);
          await handleImportedProject(res, "thư mục");
        } catch (err) {
          setCompilerLog("error", `Lỗi mở thư mục: ${err.message}`);
        } finally {
          inputOpenFolder.value = "";
        }
      });
    }

    if (btnOpenZip && inputOpenZip) {
      btnOpenZip.addEventListener("click", () => inputOpenZip.click());
      inputOpenZip.addEventListener("change", async () => {
        const file = inputOpenZip.files && inputOpenZip.files[0];
        if (!file) return;
        try {
          const res = await window.VhalProject.readFromZipFile(file);
          await handleImportedProject(res, file.name);
        } catch (err) {
          setCompilerLog("error", `Lỗi giải nén ${file.name}: ${err.message}`);
        } finally {
          inputOpenZip.value = "";
        }
      });
    }

    function getExportProjectFilesArray() {
      const arr = getProjectFilesArray();
      if (store?.isMultiMode?.()) {
        let added = false;
        if (!arr.some((f) => f.path === "system.json") && (!store.systemCorrupt || store.systemOverwriteConfirmed)) {
          const sysTxt = store.serializeSystemJson();
          if (sysTxt) {
            arr.push({ path: "system.json", content: sysTxt });
            added = true;
          }
        }
        for (const n of store.nodes()) {
          const vhalPath = store.getNodeFilePath(n.id, "vhal.json");
          if (!arr.some((f) => f.path === vhalPath)) {
            arr.push({ path: vhalPath, content: store.serializeVhalJson(n.id) });
            added = true;
          }
        }
        if (!arr.some((f) => f.path === "scene.json") && (!store.sceneCorrupt || store.sceneOverwriteConfirmed)) {
          arr.push({ path: "scene.json", content: store.serializeSceneJson() });
          added = true;
        }
        if (added) arr.sort((a, b) => a.path.localeCompare(b.path));
        return arr;
      }

      const profile = getSelectedBoardProfile();
      const hasPins = Boolean(profile && Array.isArray(profile.pins) && profile.pins.length > 0);
      let added = false;
      // Phase F4 (§19.4, G-F4-1): ensure selected board travels with exported zip when vhal.json is absent;
      // existing vhal.json is preserved byte-for-byte.
      if (hasPins && selectedBoardId && !arr.some((f) => f.path === "vhal.json")) {
        arr.push({
          path: "vhal.json",
          content: JSON.stringify({ board: selectedBoardId, wiring: "default" }, null, 2) + "\n",
        });
        added = true;
      }
      if (hasPins && store && !arr.some((f) => f.path === "scene.json") && (!store.sceneCorrupt || store.sceneOverwriteConfirmed)) {
        arr.push({ path: "scene.json", content: store.serializeSceneJson() });
        added = true;
      }
      if (added) {
        arr.sort((a, b) => a.path.localeCompare(b.path));
      }
      return arr;
    }

    if (btnExportZip) {
      btnExportZip.addEventListener("click", () => {
        if (!window.VhalZip) return;
        const blob = window.VhalZip.zipStore(getExportProjectFilesArray());
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `vhal-project-${selectedBoardId}.zip`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      });
    }

    // Drag & Drop folder or .zip onto editor panel
    if (editorPanelEl && projectDropOverlay) {
      let dragDepth = 0;
      editorPanelEl.addEventListener("dragenter", (e) => {
        if (!e.dataTransfer || !Array.from(e.dataTransfer.types || []).includes("Files")) return;
        e.preventDefault();
        dragDepth++;
        projectDropOverlay.hidden = false;
      });
      editorPanelEl.addEventListener("dragover", (e) => {
        if (!e.dataTransfer || !Array.from(e.dataTransfer.types || []).includes("Files")) return;
        e.preventDefault();
        e.dataTransfer.dropEffect = "copy";
      });
      editorPanelEl.addEventListener("dragleave", () => {
        dragDepth = Math.max(0, dragDepth - 1);
        if (dragDepth === 0) projectDropOverlay.hidden = true;
      });
      editorPanelEl.addEventListener("drop", async (e) => {
        e.preventDefault();
        dragDepth = 0;
        projectDropOverlay.hidden = true;
        if (!e.dataTransfer || !window.VhalProject) return;
        try {
          const res = await window.VhalProject.readFromDataTransfer(e.dataTransfer);
          await handleImportedProject(res, "kéo-thả");
        } catch (err) {
          setCompilerLog("error", `Lỗi mở dự án kéo-thả: ${err.message}`);
        }
      });
    }

    if (btnShowIgnored && ignoredDrawer) {
      btnShowIgnored.addEventListener("click", () => {
        ignoredDrawer.hidden = !ignoredDrawer.hidden;
      });
    }
    if (btnCloseIgnored && ignoredDrawer) {
      btnCloseIgnored.addEventListener("click", () => {
        ignoredDrawer.hidden = true;
      });
    }

    if (btnToggleWiring && wiringPanelEl) {
      btnToggleWiring.addEventListener("click", () => {
        openDockTab("wiring", { expand: true });
        if (scene3d) {
          applyWorkbenchMode(null, { persist: false });
          if (scene3d.mode === "3d") {
            scene3d.resize();
            scene3d.syncFromStore();
            scene3d.fitToContent();
          }
        }
      });
    }
    if (btnWiringClose && wiringPanelEl) {
      btnWiringClose.addEventListener("click", () => {
        setDockExpanded(false);
      });
    }
    if (btnWiringReset && store) {
      btnWiringReset.addEventListener("click", () => store.resetToBoardDefault());
    }
    if (btnWiringClear && store) {
      btnWiringClear.addEventListener("click", () => store.clearToEmptyCircuit());
    }
    if (btnUndo && store) {
      btnUndo.addEventListener("click", () => store.undo());
    }
    if (btnRedo && store) {
      btnRedo.addEventListener("click", () => store.redo());
    }
    if (btnSceneOverwrite && store) {
      btnSceneOverwrite.addEventListener("click", () => store.confirmOverwriteCorruptScene());
    }
    if (btnSystemOverwrite && store) {
      btnSystemOverwrite.addEventListener("click", () => store.confirmOverwriteCorruptSystem());
    }

    // Global Ctrl+Z / Ctrl+Y for Workbench/Store Undo & Redo (strictly separate from code editor history, §16.7)
    window.addEventListener("keydown", (e) => {
      if (!store) return;
      if (!(e.ctrlKey || e.metaKey) || e.altKey) return;
      const active = document.activeElement;
      if (active) {
        const tag = active.tagName;
        if (active === codeEditor || tag === "TEXTAREA" || tag === "INPUT" || tag === "SELECT" || active.isContentEditable) {
          return;
        }
      }
      const key = String(e.key || "").toLowerCase();
      if (key === "z" && !e.shiftKey) {
        if (store.canUndo()) {
          e.preventDefault();
          store.undo();
        }
      } else if (key === "y" || (key === "z" && e.shiftKey)) {
        if (store.canRedo()) {
          e.preventDefault();
          store.redo();
        }
      }
    });

    // Helper hook for automated E1/F1 UI tests (import virtual project / export zip / inspect files)
    window.__vhalProjectDebug = {
      getFiles: () => getProjectFilesArray(),
      importFiles: (files, localIgnored = []) =>
        handleImportedProject({ files, ignored: localIgnored }, "test-import"),
      exportZipBytes: async () => {
        const blob = window.VhalZip.zipStore(getExportProjectFilesArray());
        return Array.from(new Uint8Array(await blob.arrayBuffer()));
      },
      importZipBytes: async (byteArray) => {
        const blob = new Blob([new Uint8Array(byteArray)], { type: "application/zip" });
        const res = await window.VhalProject.readFromZipFile(blob);
        await handleImportedProject(res, "reopened.zip");
      },
    };

    if (boardSelect) {
      boardSelect.addEventListener("change", () => {
        const nextId = boardSelect.value;
        if (!nextId) return;
        if (hasActiveBoard && nextId === selectedBoardId) return;

        if (isEditorDirty) {
          const ok = window.confirm(
            "Code trong editor đã được chỉnh sửa. Đổi board sẽ nạp bài mẫu đầu tiên của board mới và ghi đè thay đổi?"
          );
          if (!ok) {
            boardSelect.value = selectedBoardId;
            return;
          }
        }

        hasActiveBoard = true;
        saveBoardId(nextId);
        applyBoardSelection(nextId, { loadFirstExample: true });
        const profile = getSelectedBoardProfile();
        setCompilerLog("info", `Đã chuyển sang board ${profile?.name || nextId}.`);
        scene3d?.fitToContent();
      });
    }

    exampleSelect.addEventListener("change", () => {
      const idx = Number(exampleSelect.value);
      if (!Number.isInteger(idx) || !examples[idx]) return;

      if (isEditorDirty) {
        const ok = window.confirm(
          "Code trong editor đã được chỉnh sửa. Bạn có chắc muốn nạp bài mẫu mới và ghi đè thay đổi?"
        );
        if (!ok) {
          exampleSelect.value = String(currentExampleIdx);
          return;
        }
      }

      hasActiveBoard = true;
      currentExampleIdx = idx;
      loadExampleIntoProject(examples[idx]);
      setCompilerLog("info", `Đã nạp mẫu ${examples[idx].name}.`);
      updateStudioChrome();
      scene3d?.fitToContent();
    });

    /* ---------- Build & Run / Stop / Demo Mode ---------- */
    function setDemoMode(enabled) {
      if (enabled) {
        isBuildingEmulator = false;
        awaitingEmulatorReady = null;
        board.setEmulatorBadge(null);
        btnDemo.classList.add("active");
        btnDemo.setAttribute("aria-pressed", "true");
        setWsIndicator("demo", "Demo Mode (Offline)");
        board.applyProfile(getSelectedBoardProfile(), { forceShowPhaseC: true });
        board.applyFeatureSupport(null);
        board.resetOutputs();
        setCompilerLog(
          "info",
          "Demo Mode: mô phỏng offline (BTN0 -> LED0, giữ BTN1 -> LED2, LED1 heartbeat, ADC0 -> OLED, ADC1 -> PWM LED0, Temp > 30°C -> Buzzer)."
        );
        demoSim.start(board.getAdcValues(), board.getTempMc());
      } else {
        btnDemo.classList.remove("active");
        btnDemo.setAttribute("aria-pressed", "false");
        demoSim.stop();
        board.resetOutputs();
        board.applyProfile(getSelectedBoardProfile(), { forceShowPhaseC: false });
        applyEngineUI(getSelectedBoardProfile());
        if (ws && ws.readyState === WebSocket.OPEN) {
          setWsIndicator("connected", "Đã nối máy chủ");
        } else if (isFileProtocol) {
          setWsIndicator("disconnected", "Chưa nối máy chủ (mở file trực tiếp)");
        } else {
          setWsIndicator("disconnected", "Đang nối lại máy chủ…");
          connectWebSocket();
        }
      }
      updateGradeButtonState();
      updateStudioChrome();
    }

    async function runNode(nodeId, { engineOverride = null, appendCompilerLog = false } = {}) {
      if (!store?.isMultiMode?.()) return runFirmware();
      const ns = store.getNodeState(nodeId);
      if (!ns) return false;
      if (store.systemCorrupt) {
        setCompilerLog("error", `system.json lỗi: ${(store.systemCorrupt.warnings || []).join("; ")}`);
        return false;
      }
      const sysErrs = store.getSystemErrors ? store.getSystemErrors() : [];
      if (sysErrs.length > 0) {
        const msg = sysErrs.join("\n");
        setCompilerLog("error", msg);
        scene3d?.showToast?.(sysErrs[0], "error");
        return false;
      }
      const prof = ns.profile;
      const engine = engineOverride || getEffectiveEngine(prof, nodeId);
      const isEmu = engine === "emulator";
      const emuName = isEmu ? getEmulatorDisplayName(prof?.emulator?.emulator) : null;

      if (isEmu) {
        const unsupported = store.getUnsupportedInstances(engine, prof, nodeId);
        if (unsupported.length > 0) {
          const names = unsupported.map((u) => `${u.inst.name} (${u.part.feature})`).join(", ");
          const ok = window.confirm(
            `Cảnh báo (${nodeId}): Linh kiện sau chưa chạy trên Firmware thật (${emuName}): ${names}.\nBạn vẫn muốn tiếp tục Build & Run?`
          );
          if (!ok) return false;
        }
      }

      const activeWiring = store.getWiringObject(nodeId);
      const curKey = JSON.stringify({ board: ns.boardId, wiring: activeWiring || {} });
      const prevKey = nodeLastRunKeys.get(nodeId) ?? null;
      nodeShouldResync.set(nodeId, prevKey !== null && prevKey !== curKey);
      nodeLastRunKeys.set(nodeId, curKey);

      const stRec = nodeFwStates.get(nodeId) || { state: "stopped", message: "", engine, emuName, inFlight: false };
      stRec.inFlight = true;
      stRec.engine = engine;
      stRec.emuName = emuName;
      nodeFwStates.set(nodeId, stRec);

      if (nodeId === store.getActiveNodeId()) {
        board.resetOutputs();
        board.setEmulatorBadge(null);
      }
      scene3d?.onHardwareState({ type: "reset", node: nodeId });
      configController?.clearLiveForNode?.(nodeId);
      const avrRunToken = beginAvrCheckForNode(nodeId, prof);
      setNodeFirmwareStatus(nodeId, "compiling", isEmu ? `Đang build firmware thật (${emuName})…` : "Đang biên dịch…");

      try {
        const payload = {
          files: getExportProjectFilesArray(),
          node: nodeId,
          board: ns.boardId,
          engine,
        };
        const res = await fetch("/api/run", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        const data = await res.json().catch(() => ({}));
        stRec.inFlight = false;
        applyAvrRunResponse(nodeId, data, prof, avrRunToken);

        if (!res.ok || !data.ok) {
          nodeShouldResync.set(nodeId, false);
          const errText =
            data.error ||
            data.detail ||
            (res.status === 409
              ? "Hiện chỉ một board chạy Firmware thật cùng lúc; board khác hãy dùng Mô phỏng nhanh"
              : `Build thất bại (HTTP ${res.status})`);
          setNodeFirmwareStatus(nodeId, "error", errText);
          if (res.status === 409) {
            scene3d?.showToast?.(errText, "error");
          }
          if (appendCompilerLog) {
            const cur = compilerLog.textContent ? `${compilerLog.textContent}\n` : "";
            setCompilerLog("error", `${cur}[${nodeId}] ${errText}`);
          } else {
            setCompilerLog("error", `[${nodeId}] ${errText}`);
          }
          return false;
        }

        const msg = typeof data.message === "string" ? data.message.trim() : "";
        const line = `[${nodeId}] ${msg || (isEmu ? `Đang chạy trên ${emuName}` : "Build thành công")}`;
        if (appendCompilerLog) {
          const cur = compilerLog.textContent ? `${compilerLog.textContent}\n` : "";
          const hasErr = compilerPanel.classList.contains("has-error");
          setCompilerLog(hasErr ? "error" : "success", `${cur}${line}`);
        } else {
          setCompilerLog(/warning:/i.test(msg) ? "warning" : "success", line);
        }
        if ((nodeFwStates.get(nodeId)?.state || "") === "compiling") {
          setNodeFirmwareStatus(nodeId, "running", isEmu ? `Đang khởi động ${emuName}…` : "Đang chạy");
        }
        return true;
      } catch (err) {
        stRec.inFlight = false;
        nodeShouldResync.set(nodeId, false);
        setNodeFirmwareStatus(nodeId, "error", `Lỗi kết nối /api/run (${nodeId}): ${err.message}`);
        return false;
      } finally {
        stRec.inFlight = false;
        updateRunButtonAvailability();
      }
    }

    async function stopNode(nodeId) {
      if (!store?.isMultiMode?.()) return stopFirmware();
      const stRec = nodeFwStates.get(nodeId);
      if (stRec) stRec.inFlight = false;
      nodeShouldResync.set(nodeId, false);
      if (isFileProtocol) {
        setNodeFirmwareStatus(nodeId, "stopped", "Stopped");
        return;
      }
      try {
        const res = await fetch("/api/stop", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ node: nodeId }),
        });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        if (nodeId === store.getActiveNodeId()) {
          board.resetOutputs({ keepWs2812: true, keepMax7219: true });
          board.setEmulatorBadge(null);
        }
        livePowerByNode.delete(nodeId);
        scheduleRenderPowerTab();
        clearAvrCheckForNode(nodeId, { keepDone: true });
        scene3d?.onHardwareState({ type: "reset", keepWs2812: true, keepMax7219: true, node: nodeId });
        workbench2d?.onHardwareState?.({ type: "reset", keepWs2812: true, keepMax7219: true, node: nodeId });
        setNodeFirmwareStatus(nodeId, "stopped", "Đã dừng");
      } catch (err) {
        setNodeFirmwareStatus(nodeId, "error", `Lỗi dừng ${nodeId}: ${err.message}`);
      }
    }

    async function runFirmware() {
      if (demoSim.active) {
        setDemoMode(false);
      }
      if (!hasActiveBoard && boardsApiSupported) {
        setCompilerLog("warning", EMPTY_BOARD_RUN_TIP);
        scene3d?.showToast?.(EMPTY_BOARD_RUN_TIP, "info");
        return;
      }
      if (isFileProtocol) {
        setFirmwareStatus(
          "error",
          "Đang mở trực tiếp qua file:// nên không có backend Python. Hãy chạy bridge/server.py tại http://localhost:8000 hoặc bật Demo Mode."
        );
        return;
      }
      if (store?.isMultiMode?.()) {
        const sysErrs = store.getSystemErrors ? store.getSystemErrors() : [];
        if (sysErrs.length > 0) {
          setCompilerLog("error", sysErrs.join("\n"));
          scene3d?.showToast?.(sysErrs[0], "error");
          return;
        }
        const nodeList = store.nodes();
        if (nodeList.length === 0) return;
        setCompilerLog("info", `Đang biên dịch và chạy ${nodeList.length} board…`);
        await Promise.all(nodeList.map((n) => runNode(n.id, { appendCompilerLog: true })));
        return;
      }

      const profile = getSelectedBoardProfile();
      const engine = getEffectiveEngine(profile);
      const isEmu = engine === "emulator";
      const emuName = isEmu ? getEmulatorDisplayName(profile?.emulator?.emulator) : null;
      const langLabel = profile?.lang === "cpp" ? "C++" : "C11";

      // Phase F1 (§16.2): warn before Run if active circuit uses parts missing in Firmware thật
      if (isEmu && store) {
        const unsupported = store.getUnsupportedInstances(engine, profile);
        if (unsupported.length > 0) {
          const names = unsupported.map((u) => `${u.inst.name} (${u.part.feature})`).join(", ");
          const ok = window.confirm(
            `Cảnh báo: Linh kiện sau chưa chạy trên Firmware thật (${emuName}): ${names}.\nBạn vẫn muốn tiếp tục Build & Run?`
          );
          if (!ok) {
            setCompilerLog("warning", `Đã hủy Run vì linh kiện chưa hỗ trợ trên ${emuName}: ${names}`);
            return;
          }
        }
      }

      // Phase F1 (§16.6, §16.7): wiring OR board change counts as wiring change -> resend current widget values on ready
      const hasPins = Boolean(profile && Array.isArray(profile.pins) && profile.pins.length > 0);
      const activeWiring = resolvedWiring || (hasPins ? store?.getWiringObject?.() : null) || profile?.wiring || null;
      const currentRunKey = JSON.stringify({ board: selectedBoardId, wiring: activeWiring || {} });
      shouldResyncSensorsOnReady = lastRunKey !== null && lastRunKey !== currentRunKey;
      lastRunKey = currentRunKey;

      board.resetOutputs();
      board.setEmulatorBadge(null);
      livePowerByNode.clear();
      configController?.clearLiveForNode?.();
      scheduleRenderPowerTab();
      const avrRunToken = beginAvrCheckForNode("main", profile);
      runRequestSeq += 1;
      isRunInFlight = true;
      isBuildingEmulator = isEmu;
      awaitingEmulatorReady = isEmu ? emuName : null;

      if (isEmu) {
        setCompilerLog(
          "info",
          `Đang build / biên dịch firmware thật… (${profile?.name || selectedBoardId} • ${emuName}, lần đầu có thể mất ~45 giây)`
        );
        setFirmwareStatus("compiling", "Đang build / biên dịch firmware thật…");
      } else {
        setCompilerLog(
          "info",
          `Đang biên dịch firmware ${langLabel}${boardsApiSupported ? ` (${profile?.name || selectedBoardId})` : ""}...`
        );
        setFirmwareStatus("compiling", "Đang biên dịch…");
      }
      startBuildTimer(isEmu);

      try {
        const lab = activeLabContext && !isUsingProjectWiringForLab() ? getSelectedLab() : null;
        const labWiring = getEffectiveLabWiring(lab, selectedBoardId);
        let payload;
        if (!boardsApiSupported) {
          payload = { code: codeEditor.value };
        } else if (labWiring && projectFiles.size <= 1 && !projectFiles.has("vhal.json")) {
          const runFiles = [
            ...getProjectFilesArray(),
            {
              path: "vhal.json",
              content: JSON.stringify({ board: selectedBoardId, wiring: labWiring }, null, 2) + "\n",
            },
          ];
          payload = { files: runFiles, board: selectedBoardId, engine };
        } else {
          const useFiles = projectApiSupported || projectFiles.size > 1;
          payload = useFiles
            ? { files: getProjectFilesArray(), board: selectedBoardId, engine }
            : { code: codeEditor.value, board: selectedBoardId, engine };
        }
        const res = await fetch("/api/run", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        const data = await res.json().catch(() => ({}));

        isRunInFlight = false;
        stopBuildTimer();
        isBuildingEmulator = false;
        applyAvrRunResponse("main", data, profile, avrRunToken);

        if (!res.ok || !data.ok) {
          shouldResyncSensorsOnReady = false;
          awaitingEmulatorReady = null;
          const errText = data.error || data.detail || `Build thất bại (HTTP ${res.status})`;
          setFirmwareStatus("error", errText);
          if (res.status === 409) {
            scene3d?.showToast?.(errText, "error");
          }
          return;
        }

        const msg = typeof data.message === "string" ? data.message.trim() : "";
        const hasWarning = /warning:/i.test(msg) || msg.includes("\n");
        if (hasWarning) {
          setCompilerLog("warning", msg);
        } else {
          setCompilerLog("success", msg || "Build thành công — không có cảnh báo.");
        }

        if (isEmu && awaitingEmulatorReady) {
          setFirmwareStatus("running", `Đang khởi động ${emuName}…`);
        } else if (currentFwState === "compiling") {
          setFirmwareStatus("running", "Đang chạy");
        }
      } catch (err) {
        isRunInFlight = false;
        shouldResyncSensorsOnReady = false;
        stopBuildTimer();
        isBuildingEmulator = false;
        awaitingEmulatorReady = null;
        setFirmwareStatus(
          "error",
          `Không kết nối được tới backend (/api/run): ${err.message}\nMẹo: Bạn có thể bấm "Demo Mode" để test giao diện offline.`
        );
      } finally {
        isRunInFlight = false;
        stopBuildTimer();
        updateRunButtonAvailability();
      }
    }

    async function stopFirmware() {
      isRunInFlight = false;
      shouldResyncSensorsOnReady = false;
      stopBuildTimer();
      isBuildingEmulator = false;
      awaitingEmulatorReady = null;
      board.setEmulatorBadge(null);

      if (demoSim.active) {
        setDemoMode(false);
        return;
      }
      if (isFileProtocol) {
        board.resetOutputs({ keepWs2812: true, keepMax7219: true });
        setFirmwareStatus("stopped", "Đã dừng");
        return;
      }

      const stopAtRunSeq = runRequestSeq;
      btnStop.disabled = true;
      try {
        const res = await fetch("/api/stop", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({}),
        });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        // If a newer Run started while /api/stop was in flight, do not clobber the new run's state or avrCheck.
        if (runRequestSeq !== stopAtRunSeq || isRunInFlight) return;
        board.resetOutputs({ keepWs2812: true, keepMax7219: true });
        livePowerByNode.clear();
        scheduleRenderPowerTab();
        clearAvrCheckForNode(null, { keepDone: true });
        if (store?.isMultiMode?.()) {
          for (const n of store.nodes()) {
            const stRec = nodeFwStates.get(n.id) || { state: "stopped", message: "", engine: "native", emuName: null, inFlight: false };
            stRec.inFlight = false;
            stRec.state = "stopped";
            nodeFwStates.set(n.id, stRec);
            nodeShouldResync.set(n.id, false);
          }
          scene3d?.onHardwareState({ type: "reset", keepWs2812: true, keepMax7219: true, all: true });
          workbench2d?.onHardwareState?.({ type: "reset", keepWs2812: true, keepMax7219: true, all: true });
          store?.clearLinkStatuses?.();
          updateMultiStatusBadge();
          updateSystemLinkStatusUI();
          statusDetail.textContent = "Đã dừng tất cả board";
        } else {
          scene3d?.onHardwareState({ type: "reset", keepWs2812: true, keepMax7219: true });
          workbench2d?.onHardwareState?.({ type: "reset", keepWs2812: true, keepMax7219: true });
          setFirmwareStatus("stopped", "Đã dừng");
        }
        configController?.render?.();
      } catch (err) {
        setFirmwareStatus("error", `Lỗi khi dừng firmware: ${err.message}`);
      } finally {
        btnStop.disabled = false;
      }
    }

    btnRun.addEventListener("click", runFirmware);
    btnStop.addEventListener("click", stopFirmware);
    btnDemo.addEventListener("click", () => setDemoMode(!demoSim.active));

    btnClearCompiler.addEventListener("click", () => {
      setCompilerLog("info", "");
    });

    /* ---------- Serial Monitor ---------- */
    btnClearSerial.addEventListener("click", clearSerial);

    function getSelectedEol() {
      const rawVal = serialEol ? serialEol.value : "\\n";
      if (rawVal === "\\r\\n") return "\r\n";
      if (rawVal === "\\n") return "\n";
      return "";
    }

    serialForm.addEventListener("submit", (e) => {
      e.preventDefault();
      const raw = serialInput.value;
      if (!raw) return;

      const eol = getSelectedEol();
      const isMulti = Boolean(store?.isMultiMode?.());
      const targetNode = isMulti
        ? serialFilterNode !== "__all__"
          ? serialFilterNode
          : store.getActiveNodeId()
        : null;
      const payload = isMulti
        ? { type: "uart_rx", text: `${raw}${eol}`, node: targetNode }
        : { type: "uart_rx", text: `${raw}${eol}` };
      const sent = sendClientEvent(payload);
      if (sent) {
        if (isMulti) {
          queueNodeSerial(targetNode, `> ${raw}\n`, false);
        } else {
          queueSerial(`> ${raw}\n`, false);
        }
        serialHistory.unshift(raw);
        if (serialHistory.length > 50) serialHistory.pop();
        serialHistoryIdx = -1;
        serialInput.value = "";
      } else {
        queueSerial("[WARN] Chưa kết nối WebSocket (hãy chạy server hoặc bật Demo Mode).\n", true);
      }
    });

    serialInput.addEventListener("keydown", (e) => {
      if (e.key === "ArrowUp") {
        if (serialHistory.length === 0) return;
        e.preventDefault();
        serialHistoryIdx = Math.min(serialHistory.length - 1, serialHistoryIdx + 1);
        serialInput.value = serialHistory[serialHistoryIdx];
      } else if (e.key === "ArrowDown") {
        if (serialHistoryIdx <= 0) {
          serialHistoryIdx = -1;
          serialInput.value = "";
          return;
        }
        e.preventDefault();
        serialHistoryIdx -= 1;
        serialInput.value = serialHistory[serialHistoryIdx];
      }
    });

    /* ---------- Phase F5 (§20.7): Part Reference Info Modal (textContent only) ---------- */
    const partInfoModalEl = document.getElementById("part-info-modal");
    const partInfoTitleEl = document.getElementById("part-info-title");
    const partInfoTypeEl = document.getElementById("part-info-type");
    const partInfoBodyEl = document.getElementById("part-info-body");
    const btnClosePartInfo = document.getElementById("btn-close-part-info");
    const partInfoFooterEl = document.getElementById("part-info-footer");
    const partInfoWiredNoteEl = document.getElementById("part-info-wired-note");
    const btnPartInfoInsertCode = document.getElementById("btn-part-info-insert-code");
    let activePartInfoSnippetContext = null;

    function closePartInfoModal() {
      if (partInfoModalEl) partInfoModalEl.hidden = true;
      activePartInfoSnippetContext = null;
    }

    function getWiredPinsForPartType(partType, preferredInstId = null) {
      if (!store) return { inst: null, wired: {} };
      const activeNid = store.isMultiMode?.() ? store.getActiveNodeId() : null;
      const list = (store.scene?.instances || []).filter((i) => {
        if (i.type !== partType) return false;
        if (activeNid && (i.node || store.getFirstNodeId?.()) !== activeNid) return false;
        return true;
      });
      let inst = null;
      if (preferredInstId) inst = list.find((i) => i.id === preferredInstId) || null;
      if (!inst && store.selectedInstanceId) inst = list.find((i) => i.id === store.selectedInstanceId) || null;
      if (!inst) inst = list.find((i) => Boolean(i.slot)) || list[0] || null;
      const wired = {};
      if (inst) {
        const partDef = store.getPartDef?.(inst.type);
        for (const p of partDef?.pins || []) {
          if (p.power || p.probe || p.ext_pin) continue;
          const v = store.getInstancePinValue?.(inst, p.role);
          if (v) wired[p.role] = String(v).trim();
        }
      }
      return { inst, wired };
    }

    function substituteWiredPinsInSnippet(snippet, wired, style) {
      if (!snippet) return "";
      const entries = Object.entries(wired || {}).filter(([, v]) => Boolean(v));
      if (entries.length === 0) return snippet;
      let out = String(snippet);
      const parseArduinoPinToken = (pin) => {
        const s = String(pin || "").trim();
        let m = s.match(/^GPIO(\d+)$/i);
        if (m) return m[1];
        m = s.match(/^GP(\d+)$/i);
        if (m) return m[1];
        m = s.match(/^D(\d+)$/i);
        if (m) return m[1];
        m = s.match(/^A(\d+)$/i);
        if (m) return `A${m[1]}`;
        return null;
      };
      const parseStm = (pin) => {
        const m = String(pin || "").match(/^P([A-K])(\d{1,2})$/i);
        return m ? { port: `GPIO${m[1].toUpperCase()}`, pinMacro: `GPIO_PIN_${m[2]}` } : null;
      };

      const roleAliases = (role) => {
        const rUp = String(role || "").toUpperCase().replace(/[^A-Z0-9]/g, "");
        if (rUp === "X") return ["VRX", "JOY_X", "X"];
        if (rUp === "Y") return ["VRY", "JOY_Y", "Y"];
        if (rUp === "SW") return ["SW", "JOY_SW"];
        return rUp ? [rUp] : [];
      };

      if (style === "arduino") {
        // Substitute common #define / const int pin declarations matching role or single primary pin
        if (entries.length === 1) {
          const tokVal = parseArduinoPinToken(entries[0][1]);
          if (tokVal !== null) {
            out = out.replace(/(#define\s+[A-Z0-9_]*PIN[A-Z0-9_]*\s+)(?:A?\d+)/g, `$1${tokVal}`);
            out = out.replace(/((?:const\s+)?int\s+[a-zA-Z0-9_]*[Pp]in[a-zA-Z0-9_]*\s*=\s*)(?:A?\d+)/g, `$1${tokVal}`);
          }
        }
        for (const [role, pin] of entries) {
          const tokVal = parseArduinoPinToken(pin);
          if (tokVal === null) continue;
          const aliases = roleAliases(role).filter((a) => a !== "PIN");
          for (const tok of aliases) {
            const reDef = new RegExp(`(#define\\s+(?:[A-Z0-9_]*_)?${tok}(?:_[A-Z0-9_]*)?\\s+)(?:A?\\d+)`, "g");
            out = out.replace(reDef, `$1${tokVal}`);
            const reInt = new RegExp(`((?:const\\s+)?int\\s+(?:[a-zA-Z0-9_]*_)?${tok}(?:_[a-zA-Z0-9_]*)?\\s*=\\s*)(?:A?\\d+)`, "gi");
            out = out.replace(reInt, `$1${tokVal}`);
          }
        }
      } else if (style === "stm32") {
        if (entries.length === 1) {
          const stm = parseStm(entries[0][1]);
          if (stm) {
            out = out.replace(/GPIO[A-K]\s*,\s*GPIO_PIN_\d+/g, `${stm.port}, ${stm.pinMacro}`);
          }
        }
        for (const [role, pin] of entries) {
          const stm = parseStm(pin);
          if (!stm) continue;
          const aliases = roleAliases(role).filter((a) => a !== "PIN");
          for (const tok of aliases) {
            const rePort = new RegExp(`(#define\\s+${tok}_GPIO_PORT\\s+)GPIO[A-K]`, "g");
            out = out.replace(rePort, `$1${stm.port}`);
            const rePin = new RegExp(`(#define\\s+${tok}_GPIO_PIN\\s+)GPIO_PIN_\\d+`, "g");
            out = out.replace(rePin, `$1${stm.pinMacro}`);
            const reCmt = new RegExp(`(\\b${tok}:\\s*)P[A-K]\\d{1,2}\\b`, "g");
            out = out.replace(reCmt, `$1${pin}`);
          }
        }
      }

      const header = `// Chân đang nối trên bàn: ${entries.map(([r, p]) => `${r.toUpperCase()} → ${p}`).join(", ")}\n`;
      return header + out;
    }

    function openPartInfoModal(partType, instId = null) {
      if (!partInfoModalEl || !partInfoBodyEl) return;
      activeBoardInfoModalBoardId = null;
      const info = window.VhalPartInfo?.[partType];
      const partDef = store?.getPartDef?.(partType) || null;
      if (!info && !partDef) return;

      if (partInfoTitleEl) partInfoTitleEl.textContent = partDef?.name || partDef?.title || partType;
      if (partInfoTypeEl) {
        const keyTxt = partDef?.key ? ` · key: ${partDef.key}` : "";
        // U0: khóa nội bộ (type/key) chỉ để trong tooltip, người mới không cần thấy
        partInfoTypeEl.textContent = "";
        partInfoTypeEl.title = `type: ${partType}${keyTxt}`;
        partInfoTypeEl.hidden = true;
      }

      const { inst: wiredInst, wired: wiredMap } = getWiredPinsForPartType(partType, instId);
      const wiredEntries = Object.entries(wiredMap);
      const activeProf = getSelectedBoardProfile();
      const activeFw = activeProf ? getBoardFrameworkKey(activeProf) : "";
      const isArduinoBoard = Boolean(activeProf && (activeFw === "arduino" || activeProf.lang === "cpp"));
      const isPicoSdkBoard = activeFw === "pico_sdk";
      const stm32Snippet = info?.stm32 ? substituteWiredPinsInSnippet(info.stm32, wiredMap, "stm32") : "";
      const arduinoSnippet = info?.arduino ? substituteWiredPinsInSnippet(info.arduino, wiredMap, "arduino") : "";

      partInfoBodyEl.textContent = "";

      const addSection = (heading, text, isCode = false) => {
        if (!text) return;
        const sec = document.createElement("div");
        sec.className = "part-info-section";
        const h = document.createElement("h4");
        h.className = "part-info-heading";
        h.textContent = heading;
        sec.appendChild(h);
        if (isCode) {
          const pre = document.createElement("pre");
          pre.className = "part-info-code";
          const code = document.createElement("code");
          code.textContent = text;
          pre.appendChild(code);
          sec.appendChild(pre);
        } else {
          const p = document.createElement("p");
          p.className = "part-info-text";
          p.textContent = text;
          sec.appendChild(p);
        }
        partInfoBodyEl.appendChild(sec);
      };

      if (info?.summary) addSection("Mô tả ngắn", info.summary);
      if (wiredEntries.length > 0) {
        addSection(
          `Đang nối trên bàn (${wiredInst?.name || partDef?.title || partType})`,
          wiredEntries.map(([r, p]) => `${r.toUpperCase()} → ${p}`).join(" · ")
        );
      }
      const pinLines = Array.isArray(info?.pins)
        ? info.pins
        : typeof info?.pins === "string" && info.pins.trim()
        ? info.pins.split("•").map((s) => s.trim()).filter(Boolean)
        : [];
      if (pinLines.length > 0) {
        const sec = document.createElement("div");
        sec.className = "part-info-section";
        const h = document.createElement("h4");
        h.className = "part-info-heading";
        h.textContent = "Sơ đồ chân";
        sec.appendChild(h);
        const ul = document.createElement("ul");
        ul.className = "part-info-pins";
        for (const pinLine of pinLines) {
          const li = document.createElement("li");
          li.textContent = String(pinLine);
          ul.appendChild(li);
        }
        sec.appendChild(ul);
        partInfoBodyEl.appendChild(sec);
      }
      if (info?.principle) addSection("Nguyên lý hoạt động", info.principle);
      if (stm32Snippet) addSection("Đoạn code mẫu — STM32 HAL (C)", stm32Snippet, true);
      if (arduinoSnippet) addSection("Đoạn code mẫu — Arduino (C++)", arduinoSnippet, true);
      if (isPicoSdkBoard) {
        addSection(
          "Lưu ý cho Pico SDK (C)",
          "Board đang dùng Pico SDK (C). Các đoạn code mẫu phía trên dùng API STM32 HAL / Arduino để tham khảo — không chèn trực tiếp vào dự án Pico SDK. Dùng API Pico SDK (hardware/gpio.h, hardware/pwm.h, hardware/adc.h, hardware/i2c.h) hoặc chuyển board sang Arduino (C++) để chèn nhanh code mẫu."
        );
      }
      if (info?.notes) addSection("Lưu ý thực tế", info.notes);

      const preferredSnippet = isPicoSdkBoard
        ? ""
        : isArduinoBoard
        ? (arduinoSnippet || stm32Snippet)
        : (stm32Snippet || arduinoSnippet);
      activePartInfoSnippetContext = preferredSnippet
        ? { partType, partTitle: partDef?.title || partDef?.name || partType, snippet: preferredSnippet, wired: wiredMap }
        : null;

      if (partInfoFooterEl) {
        partInfoFooterEl.hidden = !activePartInfoSnippetContext;
        if (partInfoWiredNoteEl) {
          partInfoWiredNoteEl.textContent =
            wiredEntries.length > 0
              ? `Đã điền sẵn chân đang nối (${wiredEntries.map(([r, p]) => `${r.toUpperCase()}=${p}`).join(", ")})`
              : "Chưa nối linh kiện trên bàn — dùng chân mẫu";
        }
      }

      partInfoModalEl.hidden = false;
      btnClosePartInfo?.focus?.();
    }

    window.VhalOpenPartInfo = openPartInfoModal;
    window.VhalClosePartInfo = closePartInfoModal;

    if (btnClosePartInfo) {
      btnClosePartInfo.addEventListener("click", closePartInfoModal);
    }
    if (partInfoModalEl) {
      partInfoModalEl.addEventListener("click", (e) => {
        if (e.target === partInfoModalEl) closePartInfoModal();
      });
    }
    window.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && partInfoModalEl && !partInfoModalEl.hidden) {
        e.preventDefault();
        closePartInfoModal();
      }
    });

    window.addEventListener("vhal-visualparts-ready", () => {
      renderBuilderViews();
    });

    /* ===================================================================== */
    /* Phase F7 (§22): Studio Single-Screen Controller                       */
    /* ===================================================================== */

    function updateRecentButtonState() {
      if (!btnOpenRecent) return;
      btnOpenRecent.disabled = !hasSavedRecentProject;
      btnOpenRecent.title = hasSavedRecentProject
        ? "Mở lại dự án đã lưu gần nhất trong trình duyệt"
        : "Chưa có dự án đã lưu";
    }

    function updateStudioChrome() {
      const hasAnyItems = Boolean(
        hasActiveBoard ||
          demoSim.active ||
          (store && ((store.scene?.instances?.length || 0) > 0 || (store.getObjects?.().length || 0) > 0))
      );
      if (emptyTableHintEl) {
        emptyTableHintEl.hidden = hasAnyItems;
      }
      const prof = getSelectedBoardProfile();
      let boardLabel = "Chưa có board";
      if (store?.isMultiMode?.()) {
        const nsList = store.nodes();
        boardLabel = `${nsList.length} board: ${nsList.map((n) => n.name || n.id).join(" · ")}`;
      } else if (hasActiveBoard && prof) {
        boardLabel = prof.name || prof.id;
        const famLower = String(prof.family || "").toLowerCase();
        if (famLower === "esp32" || famLower === "rp2") {
          const chipTitle = getShortChipTitle(prof);
          const fw = getBoardFrameworkKey(prof);
          const fwShort = fw === "pico_sdk" ? "SDK" : getFrameworkShortLabel(fw);
          boardLabel = `${chipTitle} (${fwShort})`;
        }
      }
      if (studioBoardPill) {
        studioBoardPill.textContent = boardLabel;
        studioBoardPill.classList.toggle("is-empty", !hasActiveBoard);
        if (hasActiveBoard && String(prof?.family || "").toLowerCase() === "avr") {
          studioBoardPill.title = `${boardLabel} — ${AVR_NATIVE_LIMITS_TOOLTIP}`;
        } else {
          studioBoardPill.title = hasActiveBoard ? boardLabel : "Chưa có board trên bàn";
        }
      }
      if (sbBoardInfoEl) {
        sbBoardInfoEl.textContent = boardLabel;
        sbBoardInfoEl.title =
          hasActiveBoard && String(prof?.family || "").toLowerCase() === "avr"
            ? `Board / node đang chọn: ${boardLabel} — ${AVR_NATIVE_LIMITS_TOOLTIP}`
            : `Board / node đang chọn: ${boardLabel}`;
      }
      if (toolBadgeDemo) {
        toolBadgeDemo.hidden = !demoSim.active;
      }
      updateRunButtonAvailability();
      syncBusControlsOptions();
      updateToolsIndicatorsAndStatusBar();
    }

    function closeAllStudioMenus() {
      if (openMenuDropdown) openMenuDropdown.hidden = true;
      if (btnOpenMenu) btnOpenMenu.setAttribute("aria-expanded", "false");
      if (samplesMenuDropdown) samplesMenuDropdown.hidden = true;
      if (btnSamplesMenu) btnSamplesMenu.setAttribute("aria-expanded", "false");
      if (toolsMenuDropdown) toolsMenuDropdown.hidden = true;
      if (btnToolsMenu) btnToolsMenu.setAttribute("aria-expanded", "false");
      document.querySelector(".studio-topbar")?.classList.remove("has-open-menu");
      if (stageActionsDropdown) stageActionsDropdown.hidden = true;
      if (btnStageActions) {
        btnStageActions.setAttribute("aria-expanded", "false");
        btnStageActions.closest(".studio-stage-bar")?.classList.remove("has-open-menu");
      }
      if (codeFileMoreDropdown) codeFileMoreDropdown.hidden = true;
      if (btnCodeFileMore) btnCodeFileMore.setAttribute("aria-expanded", "false");
    }

    /* ---------- Phase U1a (§30.2): Theme, Palette Collapse, Right Drawer, Tools & Status Bar ---------- */
    function applyTheme(theme, { persist = false } = {}) {
      const next = theme === "light" ? "light" : "dark";
      document.documentElement.dataset.theme = next;
      if (btnThemeToggle) {
        btnThemeToggle.setAttribute("aria-pressed", String(next === "light"));
        btnThemeToggle.title =
          next === "light"
            ? "Đang dùng nền sáng — nhấn để chuyển nền tối (Toggle Dark Theme)"
            : "Đang dùng nền tối — nhấn để chuyển nền sáng (Toggle Light Theme)";
      }
      if (persist) {
        try {
          window.localStorage.setItem(STORAGE_KEY_THEME, next);
        } catch (_e) {
          // ignore
        }
      }
      scene3d?.setTheme?.(next);
      workbench2d?.render?.();
    }

    function toggleTheme() {
      const cur = document.documentElement.dataset.theme === "light" ? "light" : "dark";
      applyTheme(cur === "light" ? "dark" : "light", { persist: true });
    }

    function setPaletteCollapsed(collapsed, { persist = false } = {}) {
      paletteCollapsed = Boolean(collapsed);
      if (studioPaletteEl) studioPaletteEl.classList.toggle("is-collapsed", paletteCollapsed);
      if (paletteCollapsedRail) paletteCollapsedRail.hidden = !paletteCollapsed;
      if (btnPaletteCollapse) btnPaletteCollapse.setAttribute("aria-expanded", String(!paletteCollapsed));
      if (btnSidebarToggle) btnSidebarToggle.setAttribute("aria-expanded", String(!paletteCollapsed));
      document.documentElement.style.setProperty("--palette-width", paletteCollapsed ? "44px" : "240px");
      if (persist) {
        try {
          window.localStorage.setItem(STORAGE_KEY_PALETTE_COLLAPSED, paletteCollapsed ? "1" : "0");
        } catch (_e) {
          // ignore
        }
      }
      requestAnimationFrame(() => scene3d?.resize?.());
    }

    function clampRightDrawerWidth(px) {
      const maxW = Math.max(320, Math.round(window.innerWidth * 0.55));
      return Math.max(300, Math.min(maxW, Math.round(Number(px) || 360)));
    }

    function setRightDrawerWidth(px, { persist = false } = {}) {
      rightDrawerWidth = clampRightDrawerWidth(px);
      document.documentElement.style.setProperty("--right-drawer-width", `${rightDrawerWidth}px`);
      if (studioRightDrawerEl && !rightDrawerMaximized) {
        studioRightDrawerEl.style.width = `${rightDrawerWidth}px`;
      }
      if (persist) {
        try {
          window.localStorage.setItem(STORAGE_KEY_RIGHT_WIDTH, String(rightDrawerWidth));
        } catch (_e) {
          // ignore
        }
      }
    }

    function setRightDrawerMaximized(maximized) {
      rightDrawerMaximized = Boolean(maximized);
      if (studioRightDrawerEl) {
        studioRightDrawerEl.classList.toggle("is-maximized", rightDrawerMaximized);
        if (!rightDrawerMaximized) {
          studioRightDrawerEl.style.width = `${clampRightDrawerWidth(rightDrawerWidth)}px`;
        }
      }
      if (btnRightDrawerMaximize) {
        btnRightDrawerMaximize.setAttribute("aria-pressed", String(rightDrawerMaximized));
        btnRightDrawerMaximize.textContent = rightDrawerMaximized ? "⤡" : "⤢";
        btnRightDrawerMaximize.title = rightDrawerMaximized
          ? "Thu nhỏ ngăn phải về kích thước cũ (Restore Panel)"
          : "Phóng to toàn vùng bàn (Maximize Panel)";
      }
      if (rightDrawerOpen && rightDrawerTab === "code") updateLineNumbers();
      syncDockLegacyState();
    }

    function syncDockLegacyState() {
      const codeOrSerialOpen = rightDrawerOpen && (rightDrawerTab === "code" || rightDrawerTab === "serial");
      dockExpanded = Boolean(toolDrawerOpen || codeOrSerialOpen);
      document.body.classList.toggle("is-right-drawer-open", Boolean(rightDrawerOpen && !rightDrawerMaximized));
      document.documentElement.style.setProperty("--right-drawer-width", `${clampRightDrawerWidth(rightDrawerWidth)}px`);
      if (studioDockEl) {
        studioDockEl.hidden = !toolDrawerOpen;
        studioDockEl.classList.toggle("is-collapsed", !dockExpanded);
      }
      if (studioDockContentEl) {
        studioDockContentEl.hidden = !toolDrawerOpen;
      }
      if (btnDockToggle) {
        btnDockToggle.setAttribute("aria-expanded", String(toolDrawerOpen));
      }
      if (btnRightDrawerToggle) {
        btnRightDrawerToggle.setAttribute("aria-expanded", String(rightDrawerOpen));
        btnRightDrawerToggle.classList.toggle("active", rightDrawerOpen);
      }
    }

    function syncRightDrawerTabs() {
      const tabPairs = [
        { key: "inspector", btn: rightTabInspector, pane: rightPaneInspector },
        { key: "code", btn: rightTabCode, pane: rightPaneCode },
        { key: "serial", btn: rightTabSerial, pane: rightPaneSerial },
      ];
      for (const item of tabPairs) {
        const isAct = rightDrawerOpen && rightDrawerTab === item.key;
        if (item.btn) {
          item.btn.classList.toggle("active", rightDrawerTab === item.key);
          item.btn.setAttribute("aria-selected", String(rightDrawerTab === item.key));
        }
        if (item.pane) {
          item.pane.hidden = !isAct;
        }
      }
      // Keep #studio-inspector.hidden accurate for legacy tests
      if (studioInspectorEl) {
        const hasSel = Boolean(
          store &&
            (store.selectedInstanceId ||
              store.selectedObjectId ||
              store.selectedLinkId ||
              (store.selectedBoard && hasActiveBoard))
        );
        const inspVisible = rightDrawerOpen && rightDrawerTab === "inspector" && hasSel;
        studioInspectorEl.hidden = !inspVisible;
        if (inspectorEmptyStateEl) {
          inspectorEmptyStateEl.hidden = !rightDrawerOpen || rightDrawerTab !== "inspector" || hasSel;
        }
      }
      syncDockLegacyState();
    }

    function openRightDrawer(tabName = null, { persist = true } = {}) {
      const valid = ["inspector", "code", "serial"];
      if (tabName && valid.includes(tabName)) {
        rightDrawerTab = tabName;
      }
      rightDrawerOpen = true;
      if (rightDrawerTab === "code" || rightDrawerTab === "serial") {
        activeDockTab = rightDrawerTab;
      }
      if (studioRightDrawerEl) {
        studioRightDrawerEl.hidden = false;
        studioRightDrawerEl.classList.remove("is-closed");
        if (!rightDrawerMaximized) {
          studioRightDrawerEl.style.width = `${clampRightDrawerWidth(rightDrawerWidth)}px`;
        }
      }
      syncRightDrawerTabs();
      if (rightDrawerTab === "code") {
        avrUnreadAlertLevel = null;
        if (store?.isMultiMode?.() && fileTreeSidebar?.hidden) {
          setFileTreeVisible(true);
        }
        updateLineNumbers();
      }
      syncRightDrawerAlertDots();
      if (persist) {
        try {
          window.localStorage.setItem(STORAGE_KEY_RIGHT_OPEN, "1");
          window.localStorage.setItem(STORAGE_KEY_RIGHT_TAB, rightDrawerTab);
        } catch (_e) {
          // ignore
        }
      }
    }

    function closeRightDrawer({ persist = true } = {}) {
      rightDrawerOpen = false;
      setRightDrawerMaximized(false);
      if (studioRightDrawerEl) {
        studioRightDrawerEl.hidden = true;
        studioRightDrawerEl.classList.add("is-closed");
      }
      syncRightDrawerTabs();
      syncRightDrawerAlertDots();
      if (persist) {
        try {
          window.localStorage.setItem(STORAGE_KEY_RIGHT_OPEN, "0");
        } catch (_e) {
          // ignore
        }
      }
    }

    function savePinnedTools() {
      try {
        window.localStorage.setItem(STORAGE_KEY_PINNED_TOOLS, JSON.stringify(pinnedTools));
      } catch (_e) {
        // ignore
      }
    }

    function renderPinnedToolsBar() {
      if (!studioPinnedBarEl) return;
      studioPinnedBarEl.textContent = "";
      if (!Array.isArray(pinnedTools) || pinnedTools.length === 0) {
        studioPinnedBarEl.hidden = true;
        return;
      }
      studioPinnedBarEl.hidden = false;
      for (const key of pinnedTools) {
        const meta = TOOL_META[key];
        if (!meta) continue;
        const chip = document.createElement("div");
        chip.className = `pinned-tool-chip${toolDrawerOpen && activeToolTab === key ? " active" : ""}`;
        chip.dataset.pinnedTool = key;
        chip.role = "button";
        chip.tabIndex = 0;
        chip.title = `${meta.label} — nhấn để mở / đóng`;
        const lbl = document.createElement("span");
        lbl.textContent = meta.short;
        const unpin = document.createElement("button");
        unpin.type = "button";
        unpin.className = "pinned-tool-unpin";
        unpin.textContent = "×";
        unpin.title = `Bỏ ghim ${meta.label}`;
        unpin.addEventListener("click", (e) => {
          e.stopPropagation();
          togglePinTool(key);
        });
        chip.addEventListener("click", () => {
          if (toolDrawerOpen && activeToolTab === key) closeToolPanel();
          else openToolPanel(key);
        });
        chip.addEventListener("keydown", (e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            chip.click();
          }
        });
        chip.append(lbl, unpin);
        studioPinnedBarEl.appendChild(chip);
      }
    }

    function updateToolPinButton() {
      if (!btnToolPin) return;
      const isPinned = Boolean(activeToolTab && pinnedTools.includes(activeToolTab));
      btnToolPin.setAttribute("aria-pressed", String(isPinned));
      btnToolPin.textContent = isPinned ? "📌 Đã ghim" : "📌 Ghim";
      btnToolPin.title = isPinned
        ? "Bỏ ghim công cụ khỏi mép dưới bàn (Unpin Tool)"
        : "Ghim công cụ này thành tab nhỏ dưới bàn (Pin Tool)";
    }

    function togglePinTool(toolName) {
      const key = toolName || activeToolTab;
      if (!key || !TOOL_META[key]) return;
      const idx = pinnedTools.indexOf(key);
      if (idx >= 0) pinnedTools.splice(idx, 1);
      else pinnedTools.push(key);
      savePinnedTools();
      updateToolPinButton();
      renderPinnedToolsBar();
    }

    function openToolPanel(toolName) {
      if (!TOOL_META[toolName]) return;
      activeToolTab = toolName;
      activeDockTab = toolName;
      toolDrawerOpen = true;
      if (toolName === "labs" && dockTabLabsBtn) {
        dockTabLabsBtn.hidden = false;
      }
      if (toolName === "board") {
        restoreInspectorLiveWidget();
      }
      if (toolDrawerTitleEl) {
        toolDrawerTitleEl.textContent = TOOL_META[toolName].label;
      }
      if (studioDockTabsEl) {
        studioDockTabsEl.querySelectorAll(".studio-dock-tab").forEach((btn) => {
          const isAct = btn.dataset.dockTab === toolName;
          btn.classList.toggle("active", isAct);
          btn.setAttribute("aria-selected", String(isAct));
        });
      }
      if (studioDockContentEl) {
        studioDockContentEl.querySelectorAll(".studio-dock-pane").forEach((pane) => {
          pane.hidden = pane.dataset.dockPane !== toolName;
        });
      }
      updateToolPinButton();
      renderPinnedToolsBar();
      syncDockLegacyState();
      if (toolName === "bus") {
        syncBusControlsOptions();
        renderBusLog();
      } else if (toolName === "power") {
        renderPowerTab();
        if (hasActiveBoard && !store?.electrical?.()) scheduleElectricalCheck({ immediate: true });
      } else if (toolName === "config") {
        configController?.render?.();
        if (hasActiveBoard) configController?.scheduleCheck?.({ immediate: true });
      } else if (toolName === "network") {
        renderNetworkTab();
      }
      requestAnimationFrame(() => scene3d?.resize?.());
    }

    function closeToolPanel() {
      toolDrawerOpen = false;
      if (studioDockTabsEl) {
        studioDockTabsEl.querySelectorAll(".studio-dock-tab").forEach((btn) => {
          btn.classList.remove("active");
          btn.setAttribute("aria-selected", "false");
        });
      }
      renderPinnedToolsBar();
      syncDockLegacyState();
      requestAnimationFrame(() => scene3d?.resize?.());
    }

    function setStageActionHint(text) {
      if (!stageActionHintEl) return;
      const msg = String(text || "").trim();
      if (!msg) {
        stageActionHintEl.hidden = true;
        stageActionHintEl.textContent = "";
      } else {
        stageActionHintEl.hidden = false;
        stageActionHintEl.textContent = msg;
      }
    }

    function setBadgeState(el, text, level = "info") {
      if (!el) return;
      if (!text) {
        el.hidden = true;
        el.textContent = "";
        el.className = "tool-item-badge";
        return;
      }
      el.hidden = false;
      el.textContent = text;
      el.className = `tool-item-badge${level === "error" ? " is-error" : level === "warn" ? " is-warn" : ""}`;
    }

    function updateToolsIndicatorsAndStatusBar() {
      const elec = store?.electrical?.() || null;
      const elecItems = Array.isArray(elec?.items) ? elec.items : [];
      const elecDanger = elecItems.filter((i) => i.level === "danger" || i.level === "error").length + (elec?.errors || []).length;
      const elecWarn = elecItems.filter((i) => i.level === "warning").length;

      const sysErrs = store?.getSystemErrors ? store.getSystemErrors() : [];
      const sysWarns = store?.getSystemWarnings ? store.getSystemWarnings() : [];
      const allLinks = store?.links ? store.links() : [];
      const busLinks = allLinks.filter((l) => ["i2c", "can", "uart"].includes(l.status?.kind || l.kind));
      const busWarns = busLinks.filter((l) =>
        ["conflict", "baud_mismatch", "bitrate_mismatch", "nack", "timeout", "no_ack", "incomplete"].includes(l.status?.state)
      ).length;
      const wiringIssueErrors = (Array.isArray(store?.issues) ? store.issues : []).filter(
        (i) => i && i.level === "error"
      ).length;
      const linkErrors = sysErrs.length + wiringIssueErrors + allLinks.filter((l) => l.status?.state === "conflict").length;
      const linkWarns = allLinks.filter((l) =>
        ["baud_mismatch", "bitrate_mismatch", "nack", "timeout", "no_ack", "incomplete", "no_gnd"].includes(l.status?.state)
      ).length;

      const sysNodes = Array.isArray(store?.systemReport?.nodes) ? store.systemReport.nodes : [];
      const usesWifiOrRadio =
        sysNodes.some((n) => Boolean(n?.wifi || n?.radio)) ||
        liveNetByNode.size > 0 ||
        liveRadioByNode.size > 0 ||
        mqttLogItems.length > 0;
      const wirelessWarns = sysWarns.filter((w) => typeof w === "string" && /(ESP-NOW|Wi-Fi|HTTPS|MAC|AP )/i.test(w)).length;
      const hasBusActivity = busLinks.length > 0 || (busLogsByBus && busLogsByBus.size > 0);

      const cfgRep = configController?.getFullReport?.() || null;
      const cfgErrors = Number(cfgRep?.summary?.error || 0);
      const cfgWarns = Number(cfgRep?.summary?.warning || 0);

      let avrErrors = 0;
      let avrWarns = 0;
      for (const rec of avrCheckByNode.values()) {
        const res = rec?.result;
        if (!res) continue;
        if (res.status === "error") avrErrors += Math.max(1, (res.diagnostics || []).filter((d) => d?.level === "error").length);
        else if (res.status === "warn") avrWarns += Math.max(1, (res.diagnostics || []).filter((d) => d?.level === "warning").length);
      }

      // Update per-tool badges inside Công cụ ▾ (hint only, NEVER auto-open!)
      if (elecDanger > 0) setBadgeState(toolBadgePower, `${elecDanger} lỗi`, "error");
      else if (elecWarn > 0) setBadgeState(toolBadgePower, `${elecWarn} cảnh báo`, "warn");
      else setBadgeState(toolBadgePower, "");

      if (cfgErrors > 0) setBadgeState(toolBadgeConfig, `${cfgErrors} lỗi`, "error");
      else if (cfgWarns > 0) setBadgeState(toolBadgeConfig, `${cfgWarns} cảnh báo`, "warn");
      else setBadgeState(toolBadgeConfig, "");

      if (wirelessWarns > 0) setBadgeState(toolBadgeNetwork, `${wirelessWarns} cảnh báo`, "warn");
      else if (usesWifiOrRadio) setBadgeState(toolBadgeNetwork, "Wi-Fi", "info");
      else setBadgeState(toolBadgeNetwork, "");

      if (busWarns > 0) setBadgeState(toolBadgeBus, `${busWarns} cảnh báo`, "warn");
      else if (hasBusActivity) setBadgeState(toolBadgeBus, "Bus", "info");
      else setBadgeState(toolBadgeBus, "");

      if (linkErrors > 0) setBadgeState(toolBadgeWiring, `${linkErrors} lỗi`, "error");
      else if (linkWarns > 0) setBadgeState(toolBadgeWiring, `${linkWarns} cảnh báo`, "warn");
      else setBadgeState(toolBadgeWiring, "");

      // Topbar Công cụ ▾ dot indicator
      const totalErrors = elecDanger + linkErrors + cfgErrors + avrErrors;
      const totalWarns = elecWarn + linkWarns + sysWarns.length + cfgWarns + avrWarns;
      const totalAlerts = totalErrors + totalWarns;
      const hints = [];
      if (elecDanger + elecWarn > 0) hints.push(`Nguồn: ${elecDanger + elecWarn} cảnh báo`);
      if (cfgErrors + cfgWarns > 0) hints.push(`Cấu hình: ${cfgErrors + cfgWarns} mục`);
      if (linkErrors + linkWarns > 0) hints.push(`Đấu dây: ${linkErrors + linkWarns} cảnh báo`);
      if (avrErrors + avrWarns > 0) hints.push(`Kiểm AVR: ${avrErrors + avrWarns} mục`);
      if (usesWifiOrRadio) hints.push("Dự án có Wi-Fi / ESP-NOW");
      if (hasBusActivity) hints.push("Dự án có giao tiếp Bus");

      if (toolsBtnDot) {
        if (totalErrors > 0) {
          toolsBtnDot.hidden = false;
          toolsBtnDot.className = "tools-btn-dot is-error";
        } else if (totalWarns > 0) {
          toolsBtnDot.hidden = false;
          toolsBtnDot.className = "tools-btn-dot is-warn";
        } else if (usesWifiOrRadio || hasBusActivity) {
          toolsBtnDot.hidden = false;
          toolsBtnDot.className = "tools-btn-dot is-info";
        } else {
          toolsBtnDot.hidden = true;
          toolsBtnDot.className = "tools-btn-dot";
        }
      }
      if (btnToolsMenu) {
        btnToolsMenu.title =
          hints.length > 0
            ? `Công cụ (Tools) — ${hints.join(" · ")}`
            : "Công cụ phân tích, nguồn, mạng, bus và kiểm tra (Tools)";
      }

      // Determine which tool to open when clicking statusbar warnings count
      if (elecDanger + elecWarn > 0) warningPrimaryTarget = "power";
      else if (avrErrors + avrWarns > 0) warningPrimaryTarget = "avr";
      else if (cfgErrors + cfgWarns > 0) warningPrimaryTarget = "config";
      else if (linkErrors + linkWarns > 0) warningPrimaryTarget = "wiring";
      else if (wirelessWarns > 0) warningPrimaryTarget = "network";
      else if (busWarns > 0) warningPrimaryTarget = "bus";
      else warningPrimaryTarget = "power";

      if (sbWarningsBtn) {
        sbWarningsBtn.classList.remove("has-warn", "has-error");
        if (totalErrors > 0) {
          sbWarningsBtn.classList.add("has-error");
          sbWarningsBtn.textContent = `⚠ ${totalAlerts} cảnh báo`;
        } else if (totalWarns > 0) {
          sbWarningsBtn.classList.add("has-warn");
          sbWarningsBtn.textContent = `⚠ ${totalAlerts} cảnh báo`;
        } else {
          sbWarningsBtn.textContent = "0 cảnh báo";
        }
        sbWarningsBtn.title =
          totalAlerts > 0
            ? `${hints.join(" · ")} — nhấn để mở công cụ`
            : "Không có cảnh báo — nhấn để xem công cụ Nguồn";
      }
    }

    function setDockExpanded(expanded) {
      const wantOpen = Boolean(expanded);
      if (!wantOpen) {
        if (toolDrawerOpen) closeToolPanel();
        if (rightDrawerOpen && (rightDrawerTab === "code" || rightDrawerTab === "serial")) {
          closeRightDrawer({ persist: false });
        }
        syncDockLegacyState();
        return;
      }
      if (activeDockTab === "code" || activeDockTab === "serial") {
        openRightDrawer(activeDockTab);
      } else if (TOOL_META[activeDockTab]) {
        openToolPanel(activeDockTab);
      } else {
        openRightDrawer("code");
      }
    }

    /* ---------- Phase G4a + G4b (§27.5 & §28.5): ESP-NOW, Wi-Fi, TCP/UDP, MQTT & Wi-Fi Config ---------- */
    async function copyTextToClipboard(text) {
      const value = String(text ?? "");
      lastCopiedMacText = value;
      try {
        if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
          await navigator.clipboard.writeText(value);
          return true;
        }
      } catch (_err) {
        // Fallback below
      }
      try {
        const ta = document.createElement("textarea");
        ta.value = value;
        ta.style.position = "fixed";
        ta.style.left = "-9999px";
        ta.style.top = "0";
        document.body.appendChild(ta);
        ta.focus();
        ta.select();
        const ok = document.execCommand("copy");
        ta.remove();
        return Boolean(ok);
      } catch (_err2) {
        return false;
      }
    }

    function formatWifiStateInfo(netNode, isRunning) {
      const st = netNode?.state || "disconnected";
      const ssid = netNode?.ssid || "";
      const ip = netNode?.ip || "";
      if (st === "connected") {
        const label = ssid
          ? `Đã vào ${ssid}${ip ? ` · ${ip}` : ""}`
          : `Đã vào Wi-Fi${ip ? ` · ${ip}` : ""}`;
        return { state: "connected", label };
      }
      if (st === "connecting") {
        return { state: "connecting", label: ssid ? `Đang vào ${ssid}…` : "Đang vào…" };
      }
      if (st === "wrong_pass") {
        return { state: "wrong_pass", label: ssid ? `Sai mật khẩu (${ssid})` : "Sai mật khẩu" };
      }
      if (st === "no_ssid") {
        return { state: "no_ssid", label: ssid ? `Không thấy AP (${ssid})` : "Không thấy AP" };
      }
      return { state: "disconnected", label: isRunning ? "Chưa vào" : "Chưa vào" };
    }

    function scheduleRenderNetworkTab() {
      if (netRenderRafId !== null) return;
      netRenderRafId = requestAnimationFrame(() => {
        netRenderRafId = null;
        renderNetworkTab();
      });
    }

    function ingestRadioStatus(msg) {
      if (!msg || typeof msg !== "object" || !Array.isArray(msg.nodes)) return;
      liveRadioByNode.clear();
      for (const item of msg.nodes) {
        if (item && item.node) {
          liveRadioByNode.set(String(item.node), { ...item });
        }
      }
      scene3d?.setRadioStatusMap?.(liveRadioByNode);
      workbench2d?.setRadioStatusMap?.(liveRadioByNode);
      syncBusControlsOptions();
      if (store?.selectedBoard && !studioInspectorEl?.hidden && !inspectorBodyEl?.contains(document.activeElement)) {
        renderStudioInspector();
      }
    }

    function ingestNetStatus(msg) {
      if (!msg || typeof msg !== "object" || !Array.isArray(msg.nodes)) return;
      liveNetByNode.clear();
      for (const item of msg.nodes) {
        if (item && item.node) {
          liveNetByNode.set(String(item.node), {
            ...item,
            socks: Array.isArray(item.socks) ? item.socks.map((s) => ({ ...s })) : [],
          });
        }
      }
      scene3d?.setNetStatusMap?.(liveNetByNode);
      workbench2d?.setNetStatusMap?.(liveNetByNode);
      scheduleRenderNetworkTab();
      if (store?.selectedBoard && !studioInspectorEl?.hidden && !inspectorBodyEl?.contains(document.activeElement)) {
        renderStudioInspector();
      }
    }

    function ingestMqttLog(msg) {
      if (!msg || typeof msg !== "object" || !Array.isArray(msg.items)) return;
      for (const it of msg.items) {
        if (it && typeof it === "object") {
          mqttLogItems.push({ ...it });
        }
      }
      if (mqttLogItems.length > MAX_MQTT_ITEMS) {
        mqttLogItems.splice(0, mqttLogItems.length - MAX_MQTT_ITEMS);
      }
      scheduleRenderNetworkTab();
    }

    function publishMqttMessage(topic, payload, retain = false) {
      const cleanTopic = String(topic ?? "").trim();
      if (!cleanTopic) return false;
      const msgObj = {
        type: "mqtt_publish",
        topic: cleanTopic,
        payload: String(payload ?? ""),
        retain: Boolean(retain),
      };
      if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify(msgObj));
        return true;
      }
      return false;
    }

    function formatMqttClock(ts) {
      const n = Number(ts);
      if (!Number.isFinite(n) || n <= 0) return "--:--:--";
      const d = new Date(n > 1e12 ? n : n * 1000);
      const hh = String(d.getHours()).padStart(2, "0");
      const mm = String(d.getMinutes()).padStart(2, "0");
      const ss = String(d.getSeconds()).padStart(2, "0");
      return `${hh}:${mm}:${ss}`;
    }

    function resetWirelessLiveState() {
      liveRadioByNode.clear();
      liveNetByNode.clear();
      mqttLogItems.length = 0;
      mqttFilterTopic = "";
      if (mqttFilterTopicInput) mqttFilterTopicInput.value = "";
      scene3d?.setRadioStatusMap?.(liveRadioByNode);
      scene3d?.setNetStatusMap?.(liveNetByNode);
      workbench2d?.setRadioStatusMap?.(liveRadioByNode);
      workbench2d?.setNetStatusMap?.(liveNetByNode);
      renderNetworkTab();
    }

    function renderNetworkTab() {
      if (!netNodesList || !netSocketsList || !mqttLogList) return;
      const isMulti = Boolean(store?.isMultiMode?.());
      const storeNodes = isMulti
        ? store.nodes()
        : hasActiveBoard
        ? [{ id: "main", name: getSelectedBoardProfile()?.name || "main" }]
        : [];
      const seen = new Set();
      const orderedNodes = [];
      for (const n of storeNodes) {
        if (!n?.id || seen.has(n.id)) continue;
        seen.add(n.id);
        orderedNodes.push({ id: n.id, name: n.name || n.id });
      }
      for (const nid of liveNetByNode.keys()) {
        if (!seen.has(nid)) {
          seen.add(nid);
          orderedNodes.push({ id: nid, name: nid });
        }
      }

      // 1. Board + Wi-Fi status + IP list
      netNodesList.textContent = "";
      let connectedCount = 0;
      let totalSocks = [];
      const connectedSsids = new Set();

      if (orderedNodes.length === 0) {
        const empty = document.createElement("div");
        empty.className = "net-empty-hint";
        empty.textContent = "Đặt board ESP32 lên bàn và bấm Run để theo dõi mạng Wi-Fi.";
        netNodesList.appendChild(empty);
      } else {
        for (const n of orderedNodes) {
          const live = liveNetByNode.get(n.id) || null;
          const sysNode = store?.getSystemNodeInfo?.(n.id) || null;
          const isRunning = isMulti ? nodeFwStates.get(n.id)?.state === "running" : currentFwState === "running";
          const stInfo = formatWifiStateInfo(live, isRunning);
          if (stInfo.state === "connected") {
            connectedCount += 1;
            if (live?.ssid) connectedSsids.add(live.ssid);
          }
          const ipText = live?.ip || sysNode?.ip || "";
          const row = document.createElement("div");
          row.className = "net-node-row";
          row.dataset.netNode = n.id;
          row.dataset.netState = stInfo.state;

          const left = document.createElement("div");
          left.className = "net-node-left";
          const nm = document.createElement("span");
          nm.className = "net-node-name";
          nm.textContent = n.id;
          left.appendChild(nm);
          if (ipText) {
            const ipEl = document.createElement("span");
            ipEl.className = "net-node-ip";
            ipEl.textContent = ipText;
            left.appendChild(ipEl);
          }

          const pill = document.createElement("span");
          pill.className = `wifi-state-pill is-${stInfo.state}`;
          pill.textContent = stInfo.label;

          row.append(left, pill);
          netNodesList.appendChild(row);

          if (Array.isArray(live?.socks)) {
            for (const s of live.socks) {
              totalSocks.push({ node: n.id, ...s });
            }
          }
        }
      }

      if (netSummaryBadge) {
        if (connectedCount > 0) {
          const ssidStr = Array.from(connectedSsids).join(", ");
          netSummaryBadge.textContent = `${connectedCount}/${orderedNodes.length} đã vào${ssidStr ? ` · ${ssidStr}` : ""}`;
        } else if (orderedNodes.length > 0) {
          netSummaryBadge.textContent = `${orderedNodes.length} board · Chưa vào mạng`;
        } else {
          netSummaryBadge.textContent = "Chưa có kết nối";
        }
      }

      // 2. TCP/UDP Sockets table
      netSocketsList.textContent = "";
      if (netSocketsCount) netSocketsCount.textContent = `${totalSocks.length} socket`;
      if (totalSocks.length === 0) {
        const empty = document.createElement("div");
        empty.className = "net-empty-hint";
        empty.textContent = "Chưa có kết nối TCP/UDP nào đang mở.";
        netSocketsList.appendChild(empty);
      } else {
        const tbl = document.createElement("table");
        tbl.className = "net-sock-table";
        const thead = document.createElement("thead");
        const htr = document.createElement("tr");
        for (const h of ["Board", "Giao thức", "Từ → Tới", "Trạng thái", "Byte"]) {
          const th = document.createElement("th");
          th.textContent = h;
          htr.appendChild(th);
        }
        thead.appendChild(htr);
        tbl.appendChild(thead);

        const tbody = document.createElement("tbody");
        for (const s of totalSocks) {
          const tr = document.createElement("tr");
          tr.dataset.sockNode = s.node || "";
          tr.dataset.sockProto = s.proto || "";
          tr.dataset.sockState = s.state || "";
          const tdNode = document.createElement("td");
          tdNode.textContent = s.node || "-";
          const tdProto = document.createElement("td");
          tdProto.textContent = String(s.proto || "").toUpperCase();
          const tdDir = document.createElement("td");
          tdDir.textContent = `${s.local || "?"} → ${s.remote || "*"}`;
          const tdSt = document.createElement("td");
          tdSt.textContent = s.state || "-";
          const tdBytes = document.createElement("td");
          tdBytes.textContent = `↑${Number(s.tx || 0)}B ↓${Number(s.rx || 0)}B`;
          tr.append(tdNode, tdProto, tdDir, tdSt, tdBytes);
          tbody.appendChild(tr);
        }
        tbl.appendChild(tbody);
        netSocketsList.appendChild(tbl);
      }

      // 3. MQTT log stream
      const q = String(mqttFilterTopic || "").trim().toLowerCase();
      const filtered = q
        ? mqttLogItems.filter((it) => String(it?.topic || "").toLowerCase().includes(q))
        : mqttLogItems;
      if (mqttCountBadge) {
        mqttCountBadge.textContent =
          filtered.length !== mqttLogItems.length
            ? `${filtered.length}/${mqttLogItems.length} tin`
            : `${mqttLogItems.length} tin`;
      }

      mqttLogList.textContent = "";
      if (filtered.length === 0) {
        if (mqttEmptyHint) {
          mqttEmptyHint.hidden = false;
          mqttEmptyHint.textContent =
            mqttLogItems.length > 0 ? "Không có tin MQTT khớp bộ lọc topic." : "Chưa có tin MQTT nào.";
          mqttLogList.appendChild(mqttEmptyHint);
        }
      } else {
        const frag = document.createDocumentFragment();
        const startIdx = Math.max(0, filtered.length - 300);
        for (let i = startIdx; i < filtered.length; i++) {
          const it = filtered[i];
          const dir = it.dir === "sub" ? "sub" : "pub";
          const row = document.createElement("div");
          row.className = `mqtt-log-row is-${dir}`;
          row.dataset.mqttTopic = it.topic || "";
          row.dataset.mqttDir = dir;

          const cTime = document.createElement("span");
          cTime.className = "mqtt-col-time";
          cTime.textContent = formatMqttClock(it.t);

          const cDir = document.createElement("span");
          const dirB = document.createElement("span");
          dirB.className = `mqtt-dir-badge is-${dir}`;
          dirB.textContent = dir.toUpperCase();
          cDir.appendChild(dirB);

          const cClient = document.createElement("span");
          cClient.className = "mqtt-col-client";
          const who = it.node && it.client && it.node !== it.client ? `${it.node}/${it.client}` : (it.client || it.node || "?");
          cClient.textContent = who;
          cClient.title = who;

          const cTopic = document.createElement("span");
          cTopic.className = "mqtt-col-topic";
          cTopic.textContent = it.topic || "";
          cTopic.title = it.topic || "";

          const cPayload = document.createElement("span");
          cPayload.className = "mqtt-col-payload";
          cPayload.textContent = dir === "sub" ? "(subscribe)" : String(it.payload ?? "");
          if (it.retain) {
            const rf = document.createElement("span");
            rf.className = "mqtt-flag-chip";
            rf.textContent = "R";
            rf.title = "Retain";
            cPayload.appendChild(rf);
          }
          if (Number(it.qos) > 0) {
            const qf = document.createElement("span");
            qf.className = "mqtt-flag-chip";
            qf.textContent = `Q${it.qos}`;
            cPayload.appendChild(qf);
          }

          row.append(cTime, cDir, cClient, cTopic, cPayload);
          frag.appendChild(row);
        }
        mqttLogList.appendChild(frag);
        mqttLogList.scrollTop = mqttLogList.scrollHeight;
      }
    }

    function renderWifiModalErrors(errors) {
      if (!wifiConfigErrorsEl) return;
      const list = Array.isArray(errors) ? errors.filter(Boolean) : [];
      if (list.length === 0) {
        wifiConfigErrorsEl.hidden = true;
        wifiConfigErrorsEl.textContent = "";
      } else {
        wifiConfigErrorsEl.hidden = false;
        wifiConfigErrorsEl.textContent = list.join("\n");
      }
    }

    function renderWifiApRows() {
      if (!wifiApTbody || !wifiDefaultNoticeEl || !wifiApTableWrap) return;
      const hasAps = wifiModalAps.length > 0;
      wifiDefaultNoticeEl.hidden = hasAps;
      wifiApTableWrap.hidden = !hasAps;
      if (btnWifiAddAp) btnWifiAddAp.disabled = wifiModalAps.length >= 4;

      wifiApTbody.textContent = "";
      wifiModalAps.forEach((ap, idx) => {
        const tr = document.createElement("tr");
        tr.dataset.apIndex = String(idx);

        const tdSsid = document.createElement("td");
        const inpSsid = document.createElement("input");
        inpSsid.type = "text";
        inpSsid.className = "wifi-ap-input";
        inpSsid.dataset.wifiField = "ssid";
        inpSsid.dataset.apIndex = String(idx);
        inpSsid.placeholder = "vd: PhongLab";
        inpSsid.value = String(ap.ssid ?? "");
        inpSsid.addEventListener("input", () => {
          wifiModalAps[idx].ssid = inpSsid.value;
        });
        tdSsid.appendChild(inpSsid);

        const tdPass = document.createElement("td");
        const inpPass = document.createElement("input");
        inpPass.type = "text";
        inpPass.className = "wifi-ap-input";
        inpPass.dataset.wifiField = "password";
        inpPass.dataset.apIndex = String(idx);
        inpPass.placeholder = "Trống hoặc 8–63 ký tự";
        inpPass.value = String(ap.password ?? "");
        inpPass.addEventListener("input", () => {
          wifiModalAps[idx].password = inpPass.value;
        });
        tdPass.appendChild(inpPass);

        const tdCh = document.createElement("td");
        const inpCh = document.createElement("input");
        inpCh.type = "number";
        inpCh.min = "1";
        inpCh.max = "13";
        inpCh.className = "wifi-ap-input wifi-ap-channel";
        inpCh.dataset.wifiField = "channel";
        inpCh.dataset.apIndex = String(idx);
        inpCh.value = String(ap.channel ?? 1);
        inpCh.addEventListener("input", () => {
          wifiModalAps[idx].channel = Number(inpCh.value);
        });
        tdCh.appendChild(inpCh);

        const tdNet = document.createElement("td");
        const chkNet = document.createElement("input");
        chkNet.type = "checkbox";
        chkNet.dataset.wifiField = "internet";
        chkNet.dataset.apIndex = String(idx);
        chkNet.checked = Boolean(ap.internet);
        chkNet.title = "Cho phép board vào AP này mở TCP/UDP ra Internet thật";
        chkNet.addEventListener("change", () => {
          wifiModalAps[idx].internet = chkNet.checked;
        });
        tdNet.appendChild(chkNet);

        const tdAct = document.createElement("td");
        const delBtn = document.createElement("button");
        delBtn.type = "button";
        delBtn.className = "btn btn-xs btn-danger btn-wifi-del-ap";
        delBtn.dataset.apIndex = String(idx);
        delBtn.textContent = "×";
        delBtn.title = "Xóa AP này";
        delBtn.addEventListener("click", () => {
          wifiModalAps.splice(idx, 1);
          renderWifiApRows();
        });
        tdAct.appendChild(delBtn);

        tr.append(tdSsid, tdPass, tdCh, tdNet, tdAct);
        wifiApTbody.appendChild(tr);
      });
    }

    function openWifiConfigModal() {
      if (!wifiConfigModal) return;
      closeAllStudioMenus();
      if (!hasActiveBoard) {
        scene3d?.showToast?.("Hãy đặt ít nhất một board lên bàn trước khi cấu hình Wi-Fi.", "info");
        return;
      }
      const cfg = store?.getWifiConfig ? store.getWifiConfig() : { aps: [], allow_host: false };
      wifiModalAps = (cfg.aps || []).map((a) => ({
        ssid: String(a.ssid ?? ""),
        password: String(a.password ?? ""),
        channel: Number.isFinite(Number(a.channel)) ? Number(a.channel) : 1,
        internet: Boolean(a.internet),
      }));
      if (chkWifiAllowHost) chkWifiAllowHost.checked = Boolean(cfg.allow_host);
      renderWifiApRows();
      const existingErrs = (store?.getSystemErrors?.() || []).filter((e) => /wifi/i.test(String(e)));
      renderWifiModalErrors(existingErrs);
      wifiConfigModal.hidden = false;
    }

    function closeWifiConfigModal() {
      if (wifiConfigModal) wifiConfigModal.hidden = true;
    }

    async function saveWifiConfigFromModal() {
      if (!store) return;
      const allowHost = Boolean(chkWifiAllowHost?.checked);
      store.setWifiConfig({ aps: wifiModalAps, allow_host: allowHost });
      // Immediately validate via /api/project/system so errors come verbatim from runtime
      let sysErrs = [];
      if (!isFileProtocol && !startInMockMode) {
        try {
          const res = await fetch("/api/project/system", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ files: getExportProjectFilesArray() }),
          });
          if (res.ok) {
            const data = await res.json().catch(() => null);
            const sysInfo = data?.system || null;
            if (sysInfo) {
              store.setSystemReport(sysInfo);
              sysErrs = Array.isArray(sysInfo.errors) ? sysInfo.errors : [];
              const sysWarns = Array.isArray(sysInfo.warnings) ? sysInfo.warnings : [];
              if (sysErrs.length > 0) {
                setCompilerLog("error", sysErrs.join("\n"), { fromSystemCheck: true });
              } else if (sysWarns.length > 0) {
                setCompilerLog("warning", sysWarns.join("\n"), { fromSystemCheck: true });
              }
            }
          }
        } catch (_err) {
          // Ignore transient error
        }
      }
      renderWifiModalErrors(sysErrs);
      if (sysErrs.length === 0) {
        closeWifiConfigModal();
        scene3d?.showToast?.("Đã lưu cấu hình mạng Wi-Fi.", "info");
      }
    }

    function openDockTab(tabName, { expand = true } = {}) {
      const normalized = tabName === "net" ? "network" : tabName;
      if (normalized === "inspector" || normalized === "properties") {
        if (expand) openRightDrawer("inspector");
        else closeRightDrawer();
        return;
      }
      if (normalized === "code" || normalized === "serial") {
        activeDockTab = normalized;
        if (expand) openRightDrawer(normalized);
        else closeRightDrawer();
        return;
      }
      const validTools = ["bus", "power", "config", "network", "wiring", "labs", "board"];
      const target = validTools.includes(normalized) ? normalized : "code";
      if (target === "code") {
        activeDockTab = "code";
        if (expand) openRightDrawer("code");
        else closeRightDrawer();
        return;
      }
      activeDockTab = target;
      if (expand) openToolPanel(target);
      else closeToolPanel();
    }

    function hasUnsavedStudioWork() {
      return Boolean(
        hasActiveBoard &&
          (isEditorDirty ||
            isCustomProject ||
            projectFiles.has("vhal.json") ||
            projectFiles.has("scene.json") ||
            (store && ((store.scene?.instances?.length || 0) > 0 || (store.getObjects?.().length || 0) > 0 || store.canUndo())))
      );
    }

    function openBoardInfoModal(boardId) {
      if (!partInfoModalEl || !partInfoBodyEl) return;
      const prof = boards.find((b) => b.id === boardId) || getSelectedBoardProfile();
      if (!prof) return;
      activeBoardInfoModalBoardId = prof.id;
      activePartInfoSnippetContext = null;
      if (partInfoFooterEl) partInfoFooterEl.hidden = true;
      if (partInfoTitleEl) partInfoTitleEl.textContent = prof.name || prof.id;
      if (partInfoTypeEl) {
        partInfoTypeEl.textContent = `board: ${prof.id} · family: ${prof.family || "generic"} · lang: ${prof.lang || "c"}`;
      }
      partInfoBodyEl.textContent = "";

      const addSec = (heading, text, extraClass = "") => {
        if (!text) return;
        const sec = document.createElement("div");
        sec.className = `part-info-section${extraClass ? ` ${extraClass}` : ""}`;
        const h = document.createElement("h4");
        h.className = "part-info-heading";
        h.textContent = heading;
        const p = document.createElement("p");
        p.className = "part-info-text";
        p.textContent = text;
        sec.append(h, p);
        partInfoBodyEl.appendChild(sec);
      };

      const pinCount = Array.isArray(prof.pins) ? prof.pins.length : 0;
      const specs = getBoardSpecsMeta(prof);
      const isAvr = String(prof.family || "").toLowerCase() === "avr";
      const specBits = [
        `MCU / Board: ${specs?.mcu || prof.name || prof.id}`,
        specs?.flash ? `Flash: ${specs.flash}` : "",
        specs?.ram ? `RAM: ${specs.ram}` : "",
        specs?.eeprom ? `EEPROM: ${specs.eeprom}` : "",
        specs?.psram ? `PSRAM: ${specs.psram}` : "",
        specs?.logic ? specs.logic : "",
        specs?.clock ? `Clock: ${specs.clock}` : "",
        specs?.adc_bits ? `ADC: ${specs.adc_bits}-bit` : "",
        `Số chân nối được: ${pinCount}`,
        `Serial: ${prof.uart || "UART"}`,
        `Ngôn ngữ: ${
          getBoardFrameworkKey(prof) === "arduino" || prof.lang === "cpp"
            ? "C++ (Arduino)"
            : getBoardFrameworkKey(prof) === "pico_sdk"
            ? "C (Pico SDK)"
            : getBoardFrameworkKey(prof) === "idf"
            ? "C (ESP-IDF)"
            : "C (HAL)"
        }`,
      ].filter(Boolean);
      addSec("Thông số board", specBits.join(" • "));
      if (isAvr) {
        const activeNid = getActiveAvrNodeId();
        const activeProf = getNodeProfileForAvr(activeNid);
        const rec = activeProf?.id === prof.id ? avrCheckByNode.get(activeNid) || null : null;
        partInfoBodyEl.appendChild(buildAvrMemoryBox(rec, prof, "board-info-avr-memory"));
        addSec(
          "Hạn chế Mô phỏng nhanh",
          "• int / unsigned int chạy ở độ rộng 32 bit trên Mô phỏng nhanh (AVR thật là 16 bit — chỉ một phần tràn số được avr-gcc cảnh báo; ví dụ int t = millis() không có cảnh báo).\n" +
            "• Chưa mô phỏng thanh ghi timer/ngắt trực tiếp (TCCR*, TIMSK*, ISR(...)), sleep, watchdog, fuse, bootloader, nút RESET, SoftwareSerial.",
          "board-info-native-limits"
        );
      }
      if (specs?.notes) {
        addSec("Ghi chú phần cứng", specs.notes);
      }
      const onboardPins = (Array.isArray(prof.pins) ? prof.pins : []).filter((p) => Boolean(p.onboard));
      if (specs?.unsimulated || onboardPins.length > 0) {
        const parts = [];
        if (specs?.unsimulated) {
          parts.push(`Linh kiện trên board không mô phỏng: ${specs.unsimulated}`);
        }
        if (onboardPins.length > 0) {
          const pinListTxt = onboardPins.map((p) => `${p.name} (${p.onboard})`).join(", ");
          parts.push(`Các chân đang nối linh kiện trên board (${onboardPins.length} chân): ${pinListTxt}.`);
        }
        addSec("Linh kiện onboard & chân lưu ý", parts.join(" "));
      }
      if (prof.emulator?.available) {
        addSec(
          "Firmware thật",
          `Hỗ trợ chạy firmware thật trên ${getEmulatorDisplayName(prof.emulator.emulator)} (tính năng: ${(prof.emulator.features || []).join(", ")}).`
        );
      } else if (prof.emulator && prof.emulator.available === false && prof.emulator.reason) {
        addSec("Firmware thật", String(prof.emulator.reason));
      } else if (String(prof.family || "").toLowerCase() === "rp2") {
        addSec("Firmware thật", "Pico chỉ hỗ trợ Mô phỏng nhanh trong M4; Firmware thật thuộc M4b");
      }
      const modalSiblings = getSiblingFrameworkBoards(prof);
      if (modalSiblings.length >= 2) {
        const cleanBoardName = String(prof.name || getShortChipTitle(prof)).replace(/\s*·\s*(Arduino|ESP-IDF|Pico SDK)$/i, "");
        const shortLabels = modalSiblings.map((sb) => getFrameworkShortLabel(getBoardFrameworkKey(sb)));
        const optLabels = modalSiblings.map((sb) => getFrameworkOptionLabel(getBoardFrameworkKey(sb), sb));
        addSec(
          `Chuyển ngôn ngữ ${shortLabels.join(" / ")}`,
          `${cleanBoardName} hỗ trợ cả ${optLabels.join(" và ")}. Chọn board trên bàn để đổi ngôn ngữ trong bảng thuộc tính bên phải hoặc menu chuột phải.`
        );
      }
      partInfoModalEl.hidden = false;
      btnClosePartInfo?.focus?.();
    }

    function closeBoardAddModal(choice = "cancel") {
      if (boardAddModal) boardAddModal.hidden = true;
      const fn = pendingBoardAddResolve;
      pendingBoardAddResolve = null;
      if (typeof fn === "function") fn(choice);
    }

    if (btnBoardChoiceAdd) btnBoardChoiceAdd.addEventListener("click", () => closeBoardAddModal("add"));
    if (btnBoardChoiceReplace) btnBoardChoiceReplace.addEventListener("click", () => closeBoardAddModal("replace"));
    if (btnBoardChoiceCancel) btnBoardChoiceCancel.addEventListener("click", () => closeBoardAddModal("cancel"));
    if (btnCloseBoardAdd) btnCloseBoardAdd.addEventListener("click", () => closeBoardAddModal("cancel"));
    if (boardAddModal) {
      boardAddModal.addEventListener("click", (e) => {
        if (e.target === boardAddModal) closeBoardAddModal("cancel");
      });
    }

    function promptBoardAddOrReplace(curBoardName, nextBoardName, currentCount) {
      if (!boardAddModal || !btnBoardChoiceAdd || !btnBoardChoiceReplace) {
        return Promise.resolve("add");
      }
      const ordMap = { 1: "hai", 2: "ba", 3: "tư" };
      const ordText = ordMap[currentCount] || String(currentCount + 1);
      if (boardAddTitle) boardAddTitle.textContent = `Đặt ${nextBoardName}`;
      if (boardAddDesc) {
        boardAddDesc.textContent = `Trên bàn hiện đã có ${curBoardName}. Bạn muốn thêm ${nextBoardName} thành board mới hay thay board đang chọn?`;
      }
      btnBoardChoiceAdd.textContent = `Thêm ${nextBoardName} làm board thứ ${ordText}`;
      btnBoardChoiceReplace.textContent = `Thay ${curBoardName} bằng ${nextBoardName}`;
      boardAddModal.hidden = false;
      btnBoardChoiceAdd.focus();
      return new Promise((resolve) => {
        pendingBoardAddResolve = resolve;
      });
    }

    function applyReplaceActiveBoard(targetBoardId, nextProf, targetNodeId = null) {
      const isMulti = Boolean(store?.isMultiMode?.());
      const activeNid = targetNodeId || (isMulti ? store.getActiveNodeId() : "main");
      const prevBoardId = isMulti ? store.getNodeState(activeNid)?.boardId : selectedBoardId;
      getNodeOutputSnap(activeNid).ws2812 = null;
      getNodeOutputSnap(activeNid).max7219 = null;
      board.resetOutputs({ keepWs2812: false, keepMax7219: false });
      scene3d?.onHardwareState?.({ type: "reset", keepWs2812: false, keepMax7219: false, node: activeNid });
      workbench2d?.onHardwareState?.({ type: "reset", keepWs2812: false, keepMax7219: false, node: activeNid });
      selectedBoardId = targetBoardId;
      saveBoardId(targetBoardId);
      if (boardSelect) boardSelect.value = targetBoardId;

      if (!isMulti && !isEditorDirty && projectFiles.size <= 3 && prevBoardId && prevBoardId !== targetBoardId) {
        const prevMain = mainFilePath;
        const nextMain = getDefaultUserFile(nextProf);
        if (prevMain && projectFiles.has(prevMain)) {
          const prevContent = projectFiles.get(prevMain) || "";
          const wasBlank = prevContent.trim() === getBlankStarterCode(prevBoardId).trim();
          if (wasBlank) {
            if (prevMain !== nextMain) {
              projectFiles.delete(prevMain);
              openTabs = openTabs.map((t) => (t === prevMain ? nextMain : t));
              if (activeFilePath === prevMain) activeFilePath = nextMain;
              mainFilePath = nextMain;
            }
            projectFiles.set(nextMain, getBlankStarterCode(targetBoardId));
            setEditorCode(projectFiles.get(activeFilePath) || "", { syncProject: false });
            renderFileTree();
            renderEditorTabs();
          }
        }
      }

      applyBoardProfileUI(nextProf, { skipWiring: true });
      populateExamples(getFilteredExamples(targetBoardId), { loadCode: false });
      if (labsApiSupported) refreshLabsForBoard(targetBoardId);

      if (store) {
        store.replaceBoardProfile(targetBoardId, nextProf, targetNodeId);
        resolvedWiring = store.getWiringObject();
      }
      applyWorkbenchMode(null, { persist: false });
      applyResolvedWiringUI([]);
      scheduleWiringCheck();
      scheduleElectricalCheck();
      configController?.scheduleCheck?.();
      if (store?.isMultiMode?.()) {
        store.selectBoardNode(targetNodeId || store.getActiveNodeId());
      } else {
        store?.selectBoard(true);
      }
      scene3d?.fitToContent();
      setCompilerLog("info", `Đã thay board thành ${nextProf.name}. Các chân không khớp đã được đánh dấu đỏ.`);
      return true;
    }

    function applyAddSecondBoard(targetBoardId, nextProf, { pos = null } = {}) {
      if (!store) return false;
      const starterFilename = getDefaultUserFile(nextProf);
      const starterCode = getBlankStarterCode(targetBoardId);
      const res = store.addBoardNode(targetBoardId, nextProf, {
        pos,
        starterCode,
        starterFilename,
      });
      if (!res.ok) {
        scene3d?.showToast?.(res.error || "Không thể thêm board.", "error");
        return false;
      }
      const newNode = res.node;
      selectedBoardId = targetBoardId;
      if (boardSelect) boardSelect.value = targetBoardId;
      nodeFwStates.set(newNode.id, { state: "stopped", message: "", engine: "native", emuName: null, inFlight: false });
      if (!nodeFwStates.has("main")) {
        nodeFwStates.set("main", { state: currentFwState || "stopped", message: "", engine: selectedEngine, emuName: null, inFlight: false });
      }
      setFileTreeVisible(true);
      renderFileTree();
      renderEditorTabs();
      syncSerialNodeDropdown();
      updateMultiStatusBadge();
      applyWorkbenchMode(null, { persist: false });
      renderBuilderViews();
      scheduleWiringCheck();
      scheduleSystemCheck();
      configController?.scheduleCheck?.();
      scene3d?.fitToContent();
      setCompilerLog("info", `Đã thêm ${nextProf.name} (${newNode.id}) vào dự án nhiều board.`);
      scene3d?.showToast?.(`Đã thêm ${nextProf.name} (${newNode.id}).`, "info");
      return true;
    }

    function placeSimulatedBoard(targetBoardId, { pos = null, surface = null, mount = null, confirmReplace = true, mode = null } = {}) {
      const nextProf = boards.find((b) => b.id === targetBoardId);
      if (!nextProf) return false;
      if (typeof dismissOnboardingTour === "function") dismissOnboardingTour(true);

      if (!hasActiveBoard) {
        hasActiveBoard = true;
        selectedBoardId = targetBoardId;
        saveBoardId(targetBoardId);
        if (boardSelect) boardSelect.value = targetBoardId;

        const starterName = getDefaultUserFile(nextProf);
        const starterCode = getBlankStarterCode(targetBoardId);
        projectFiles.clear();
        projectFiles.set(starterName, starterCode);
        openTabs = [starterName];
        activeFilePath = starterName;
        mainFilePath = starterName;
        isCustomProject = false;
        isEditorDirty = false;
        activeLabContext = false;
        projectOverridesLabWiring = false;
        localIgnoredFiles = [];
        lastAnalysisErrors = [];
        setEditorCode(starterCode, { syncProject: false });
        setFileTreeVisible(false);
        renderFileTree();
        renderEditorTabs();
        updateProjectInfoBar(null, [], []);
        updateLabWiringNotice();

        applyBoardProfileUI(nextProf, { skipWiring: true });
        populateExamples(getFilteredExamples(targetBoardId), { loadCode: false });
        if (labsApiSupported) refreshLabsForBoard(targetBoardId);

        if (store) {
          store.replaceBoardProfile(targetBoardId, nextProf);
          if (mount) {
            store.attachToMount({ kind: "board" }, mount.objId, mount.mountName);
          } else if (surface) {
            store.attachToSurface({ kind: "board" }, surface.objId, {
              at: surface.at,
              normal: surface.normal,
              spin: surface.spin || 0,
            });
          } else if (Array.isArray(pos) && pos.length >= 2) {
            store.moveBoard(pos, 0);
          }
          resolvedWiring = store.getWiringObject();
        } else {
          resolvedWiring = nextProf.wiring || null;
        }
        applyWorkbenchMode(null, { persist: false });
        renderBuilderViews();
        scheduleElectricalCheck();
        configController?.scheduleCheck?.();
        store?.selectBoard(true);
        scene3d?.fitToContent();
        setCompilerLog("info", `Đã đặt ${nextProf.name} lên bàn.`);
        return true;
      }

      const currentCount = store ? store.nodes().length : 1;
      if (mode === "add") {
        return applyAddSecondBoard(targetBoardId, nextProf, { pos });
      }
      if (
        mode === "replace" ||
        !confirmReplace ||
        (!store?.isMultiMode?.() && (selectedBoardId === "generic" || targetBoardId === "generic"))
      ) {
        return applyReplaceActiveBoard(targetBoardId, nextProf);
      }
      if (currentCount >= 4) {
        scene3d?.showToast?.("Đã đủ 4 board", "error");
        return false;
      }

      // Phase G1 (§23.6): ask Add (default) / Replace / Cancel in modal
      const curProf = getSelectedBoardProfile();
      const curName = curProf?.name || selectedBoardId || "board hiện tại";
      promptBoardAddOrReplace(curName, nextProf.name || targetBoardId, currentCount).then((choice) => {
        if (choice === "add") {
          applyAddSecondBoard(targetBoardId, nextProf, { pos });
        } else if (choice === "replace") {
          applyReplaceActiveBoard(targetBoardId, nextProf);
        }
      });
      return true;
    }

    function switchBoardFramework(nextBoardId, nodeId = null) {
      const nextProf = boards.find((b) => b.id === nextBoardId);
      if (!nextProf || getSiblingFrameworkBoards(nextProf).length < 2) return;
      const isMulti = Boolean(store?.isMultiMode?.());
      const targetNid = isMulti ? nodeId || store.getActiveNodeId() : "main";
      const curId = isMulti ? store.getNodeState(targetNid)?.boardId : selectedBoardId;
      if (!hasActiveBoard || curId === nextBoardId) return;

      selectedBoardId = nextBoardId;
      saveBoardId(nextBoardId);
      if (boardSelect) boardSelect.value = nextBoardId;

      if (!isMulti && !isEditorDirty && projectFiles.size <= 3) {
        const prevMain = mainFilePath;
        const nextMain = getDefaultUserFile(nextProf);
        if (prevMain && prevMain !== nextMain && projectFiles.has(prevMain)) {
          const prevContent = projectFiles.get(prevMain) || "";
          const wasBlank = Boolean(curId) && prevContent.trim() === getBlankStarterCode(curId).trim();
          projectFiles.delete(prevMain);
          projectFiles.set(nextMain, wasBlank ? getBlankStarterCode(nextBoardId) : prevContent);
          openTabs = openTabs.map((t) => (t === prevMain ? nextMain : t));
          if (activeFilePath === prevMain) activeFilePath = nextMain;
          mainFilePath = nextMain;
          setEditorCode(projectFiles.get(activeFilePath) || "", { syncProject: false });
          renderFileTree();
          renderEditorTabs();
        }
      }

      applyBoardProfileUI(nextProf, { skipWiring: true });
      populateExamples(getFilteredExamples(nextBoardId), { loadCode: false });
      if (labsApiSupported) refreshLabsForBoard(nextBoardId);
      if (store) {
        store.replaceBoardProfile(nextBoardId, nextProf, targetNid);
        resolvedWiring = store.getWiringObject();
      }
      applyResolvedWiringUI([]);
      scheduleWiringCheck();
      configController?.scheduleCheck?.();
      const chipTitle = getShortChipTitle(nextProf);
      const fw = getBoardFrameworkKey(nextProf);
      scene3d?.showToast?.(
        `Đã chuyển ${chipTitle} sang ${getFrameworkToastLabel(fw)}.`,
        "info"
      );
      setCompilerLog("info", `Đã chuyển ngôn ngữ ${chipTitle} sang ${getFrameworkShortLabel(fw)}.`);
    }
    const switchEsp32Language = switchBoardFramework;

    function removeActiveBoard(nodeId = null) {
      if (!hasActiveBoard) return;
      if (store?.isMultiMode?.() && store.nodes().length > 1) {
        const nid = nodeId || store.getActiveNodeId();
        const nm = getNodeDisplayName(nid);
        const ok = window.confirm(`Xóa board "${nm}" (${nid}) khỏi dự án?`);
        if (!ok) return;
        stopNode(nid);
        nodeFwStates.delete(nid);
        nodeEngines.delete(nid);
        nodeInputStates.delete(nid);
        nodeOutputSnapshots.delete(nid);
        clearAvrCheckForNode(nid);
        store.removeBoardNode(nid);
        renderBuilderViews();
        updateMultiStatusBadge();
        return;
      }
      const ok = window.confirm("Xóa board hiện tại và đưa bàn về trạng thái trống?");
      if (!ok) return;
      resetToEmptyStudio({ confirm: false });
    }

    function resetToEmptyStudio({ confirm = true } = {}) {
      if (confirm && hasUnsavedStudioWork()) {
        const ok = window.confirm("Tạo dự án mới? Các thay đổi chưa lưu trên bàn sẽ bị xóa.");
        if (!ok) return false;
      }
      if (currentFwState === "running" || demoSim.active) {
        stopFirmware();
      }
      nodeFwStates.clear();
      nodeEngines.clear();
      nodeLastRunKeys.clear();
      nodeShouldResync.clear();
      nodeInputStates.clear();
      nodeOutputSnapshots.clear();
      clearAvrCheckForNode(null);
      nodeSerialLogs.length = 0;
      serialFilterNode = "__all__";
      resetBusLogs();
      hasActiveBoard = false;
      selectedBoardId = "";
      if (boardSelect) boardSelect.value = "";
      activeLabContext = false;
      projectOverridesLabWiring = false;
      selectedLabId = null;
      isCustomProject = false;
      isEditorDirty = false;
      resolvedWiring = null;
      lastAnalysisErrors = [];
      localIgnoredFiles = [];
      if (dockTabLabsBtn) dockTabLabsBtn.hidden = true;
      if (activeDockTab === "labs") openDockTab("code", { expand: dockExpanded });

      projectFiles.clear();
      openTabs = [];
      activeFilePath = "";
      mainFilePath = "";
      setEditorCode("", { syncProject: false });
      setFileTreeVisible(false);
      renderFileTree();
      renderEditorTabs();
      updateProjectInfoBar(null, [], []);
      updateLabWiringNotice();
      restoreInspectorLiveWidget();
      if (studioInspectorEl) studioInspectorEl.hidden = true;
      closeRightDrawer({ persist: false });
      closeToolPanel();
      if (boardHintEl) boardHintEl.hidden = true;
      if (engineToggleWrap) engineToggleWrap.hidden = true;

      if (store) store.resetToEmptyTable();
      livePowerByNode.clear();
      resetWirelessLiveState();
      configController?.clearForNewProject?.();
      lastFeasibilityReport = null;
      renderPowerTab();
      updateReportButtonIndicator();
      applyWorkbenchMode(null, { persist: false });
      renderBuilderViews();
      scene3d?.fitToContent();
      workbench2d?.fitToContent?.();
      setCompilerLog("info", EMPTY_BOARD_RUN_TIP);
      return true;
    }

    async function saveCurrentProjectExplicit() {
      if (!window.VhalProject || isFileProtocol || startInMockMode) return;
      if (!hasActiveBoard) {
        scene3d?.showToast?.("Hãy đặt một board lên bàn trước khi lưu.", "info");
        return;
      }
      const files = getExportProjectFilesArray();
      await window.VhalProject.saveProjectState({
        boardId: selectedBoardId,
        files,
        openTabs: [...openTabs],
        activeFilePath,
        mainFilePath,
        isCustomProject: true,
        savedAt: Date.now(),
      });
      isEditorDirty = false;
      hasSavedRecentProject = true;
      updateRecentButtonState();
      setCompilerLog("success", `Đã lưu dự án (${files.length} file) vào trình duyệt.`);
      scene3d?.showToast?.("Đã lưu dự án.", "info");
    }

    async function openRecentProject() {
      closeAllStudioMenus();
      if (bootReadyPromise) {
        try {
          await bootReadyPromise;
        } catch (_e) {}
      }
      if (!window.VhalProject) return;
      const savedProj = await window.VhalProject.loadProjectState();
      if (!savedProj || !Array.isArray(savedProj.files) || savedProj.files.length === 0) {
        hasSavedRecentProject = false;
        updateRecentButtonState();
        scene3d?.showToast?.("Chưa có dự án đã lưu gần đây.", "info");
        return;
      }
      if (hasUnsavedStudioWork()) {
        const ok = window.confirm("Mở dự án gần đây? Các thay đổi hiện tại chưa lưu sẽ bị thay thế.");
        if (!ok) return;
      }
      const targetBoard =
        savedProj.boardId && boards.some((b) => b.id === savedProj.boardId)
          ? savedProj.boardId
          : boards.some((b) => b.id === "nucleo_f446re")
          ? "nucleo_f446re"
          : boards[0]?.id || "generic";
      hasActiveBoard = true;
      selectedBoardId = targetBoard;
      if (boardSelect && boardsApiSupported) boardSelect.value = targetBoard;
      applyBoardProfileUI(getSelectedBoardProfile(), { skipWiring: true });
      populateExamples(getFilteredExamples(targetBoard), { loadCode: false });
      if (labsApiSupported) refreshLabsForBoard(targetBoard);
      loadMultiFileProject(savedProj.files, {
        openPath: savedProj.activeFilePath,
        mainPath: savedProj.mainFilePath,
        custom: true,
      });
      if (Array.isArray(savedProj.openTabs) && savedProj.openTabs.length > 0) {
        openTabs = savedProj.openTabs.filter((t) => projectFiles.has(t));
        if (!openTabs.includes(activeFilePath)) openTabs.unshift(activeFilePath);
        renderEditorTabs();
      }
      await analyzeProject({ promptBoardSwitch: false, parseSceneFromFiles: true, resetHistory: true });
      isEditorDirty = false;
      updateStudioChrome();
      if (store?.scene?.view?.camera) {
        scene3d?.applyViewFromStore();
      } else {
        scene3d?.fitToContent({ saveView: false });
      }
      setCompilerLog("info", "Đã khôi phục dự án gần đây.");
    }

    /* ---------- Samples & Labs Menu (§22.3 & §22.4) ---------- */
    function renderSamplesMenu() {
      if (samplesExamplesList) {
        samplesExamplesList.textContent = "";
        const multiExamples = allExamples.filter((ex) => ex.multi === true);
        if (multiExamples.length > 0) {
          const groupHdr = document.createElement("div");
          groupHdr.className = "studio-samples-group-hdr";
          groupHdr.textContent = "Nhiều board (Multi-board)";
          samplesExamplesList.appendChild(groupHdr);
          for (const ex of multiExamples) {
            const btn = document.createElement("button");
            btn.type = "button";
            btn.className = "studio-menu-item";
            btn.setAttribute("role", "menuitem");
            btn.dataset.exampleName = ex.name;
            btn.dataset.exampleMulti = "true";
            btn.textContent = ex.name;
            btn.addEventListener("click", () => openSampleExample(ex));
            samplesExamplesList.appendChild(btn);
          }
        }
        const byBoard = new Map();
        for (const ex of allExamples) {
          if (ex.multi === true) continue;
          const bId = ex.board || "generic";
          if (!byBoard.has(bId)) byBoard.set(bId, []);
          byBoard.get(bId).push(ex);
        }
        const orderedBoards = boards.length > 0 ? boards.map((b) => b.id) : Array.from(byBoard.keys());
        for (const bId of orderedBoards) {
          const list = byBoard.get(bId);
          if (!list || list.length === 0) continue;
          const prof = boards.find((b) => b.id === bId);
          const groupHdr = document.createElement("div");
          groupHdr.className = "studio-samples-group-hdr";
          groupHdr.textContent = prof?.name || bId;
          samplesExamplesList.appendChild(groupHdr);

          for (const ex of list) {
            const btn = document.createElement("button");
            btn.type = "button";
            btn.className = "studio-menu-item";
            btn.setAttribute("role", "menuitem");
            btn.dataset.exampleName = ex.name;
            btn.dataset.exampleBoard = bId;
            btn.textContent = ex.name;
            btn.addEventListener("click", () => openSampleExample(ex));
            samplesExamplesList.appendChild(btn);
          }
        }
      }

      if (samplesLabsList) {
        samplesLabsList.textContent = "";
        if (!allLabs || allLabs.length === 0) {
          const empty = document.createElement("div");
          empty.className = "studio-menu-empty";
          empty.textContent = "Chưa có bài tập.";
          samplesLabsList.appendChild(empty);
        } else {
          const sorted = [...allLabs].sort(
            (a, b) => (a.order ?? 0) - (b.order ?? 0) || String(a.id).localeCompare(String(b.id))
          );
          for (const lab of sorted) {
            const btn = document.createElement("button");
            btn.type = "button";
            btn.className = "studio-menu-item studio-lab-menu-item";
            btn.setAttribute("role", "menuitem");
            btn.dataset.labId = lab.id;
            const t = document.createElement("span");
            t.className = "studio-lab-menu-title";
            t.textContent = lab.title || lab.id;
            const b = document.createElement("span");
            b.className = "studio-lab-menu-boards";
            b.textContent = Array.isArray(lab.boards) ? lab.boards.join(", ") : "";
            btn.append(t, b);
            btn.addEventListener("click", () => openSampleLab(lab));
            samplesLabsList.appendChild(btn);
          }
        }
      }
    }

    async function openSampleExample(ex) {
      closeAllStudioMenus();
      if (!ex) return;
      if (typeof dismissOnboardingTour === "function") dismissOnboardingTour(false);
      if (hasUnsavedStudioWork()) {
        const ok = window.confirm(`Mở ví dụ "${ex.name}"? Thay đổi chưa lưu trên bàn hiện tại sẽ bị thay thế.`);
        if (!ok) return;
      }
      if (ex.multi === true && Array.isArray(ex.files) && ex.files.length > 0) {
        hasActiveBoard = true;
        if (dockTabLabsBtn) dockTabLabsBtn.hidden = true;
        loadMultiFileProject(ex.files, { custom: false });
        await analyzeProject({ promptBoardSwitch: false, parseSceneFromFiles: true, resetHistory: true });
        isEditorDirty = false;
        updateStudioChrome();
        openDockTab("code", { expand: true });
        scene3d?.fitToContent();
        setCompilerLog("info", `Đã nạp ví dụ nhiều board ${ex.name}.`);
        return;
      }
      const targetBoard = ex.board && boards.some((b) => b.id === ex.board) ? ex.board : boards[0]?.id || "generic";
      hasActiveBoard = true;
      selectedBoardId = targetBoard;
      saveBoardId(targetBoard);
      if (boardSelect) boardSelect.value = targetBoard;
      applyBoardProfileUI(getSelectedBoardProfile(), { skipWiring: true });
      const filtered = getFilteredExamples(targetBoard);
      populateExamples(filtered, { loadCode: false });
      const idx = filtered.findIndex((item) => item.name === ex.name);
      if (idx >= 0) {
        currentExampleIdx = idx;
        if (exampleSelect) exampleSelect.value = String(idx);
      }
      if (labsApiSupported) refreshLabsForBoard(targetBoard);
      if (dockTabLabsBtn) dockTabLabsBtn.hidden = true;

      if (Array.isArray(ex.files) && ex.files.length > 0) {
        loadMultiFileProject(ex.files, { custom: false });
        await analyzeProject({ promptBoardSwitch: false, parseSceneFromFiles: true, resetHistory: true });
      } else {
        setSingleFileProject(ex.code || "", getDefaultUserFile());
      }
      isEditorDirty = false;
      updateStudioChrome();
      openDockTab("code", { expand: true });
      scene3d?.fitToContent();
      setCompilerLog("info", `Đã nạp mẫu ${ex.name}.`);
    }

    function openSampleLab(lab) {
      closeAllStudioMenus();
      if (!lab) return;
      if (hasUnsavedStudioWork()) {
        const ok = window.confirm(`Mở bài tập "${lab.title || lab.id}"? Thay đổi chưa lưu trên bàn hiện tại sẽ bị thay thế.`);
        if (!ok) return;
      }
      const labBoards = Array.isArray(lab.boards) ? lab.boards : [];
      const targetBoard =
        hasActiveBoard && labBoards.includes(selectedBoardId)
          ? selectedBoardId
          : labBoards.find((id) => boards.some((b) => b.id === id)) || boards[0]?.id || "generic";

      hasActiveBoard = true;
      selectedBoardId = targetBoard;
      saveBoardId(targetBoard);
      if (boardSelect) boardSelect.value = targetBoard;
      applyBoardProfileUI(getSelectedBoardProfile(), { skipWiring: true });
      populateExamples(getFilteredExamples(targetBoard), { loadCode: false });
      if (labsApiSupported) refreshLabsForBoard(targetBoard);

      if (dockTabLabsBtn) dockTabLabsBtn.hidden = false;
      selectLab(lab.id, { persist: true, userTriggered: false });
      const starter = lab.starters?.[targetBoard];
      setSingleFileProject(typeof starter === "string" ? starter : getBlankStarterCode(targetBoard), getDefaultUserFile());
      applyLabContextWiring(lab);
      isEditorDirty = false;
      updateStudioChrome();
      openDockTab("labs", { expand: true });
      scene3d?.fitToContent();
      setCompilerLog("info", `Đã mở bài tập ${lab.title || lab.id} (${targetBoard}).`);
    }

    /* ---------- Right Properties & Live Control Inspector (§22.3 & §22.4) ---------- */
    function restoreInspectorLiveWidget() {
      if (!inspectorReparented) return;
      const { el, origParent, origNextSibling, wasHidden } = inspectorReparented;
      inspectorReparented = null;
      if (el && origParent) {
        if (origNextSibling && origNextSibling.parentElement === origParent) {
          origParent.insertBefore(el, origNextSibling);
        } else {
          origParent.appendChild(el);
        }
        el.hidden = wasHidden;
      }
      if (inspectorLiveControls) inspectorLiveControls.textContent = "";
      if (inspectorLiveWrap) inspectorLiveWrap.hidden = true;
    }

    function findLiveWidgetForInstance(inst, part) {
      if (!inst) return null;
      if (inst.type === "ds18b20") {
        return document.querySelector("#ds18b20-module .ds18b20-body, #inspector-live-controls .ds18b20-body");
      }
      if (inst.type === "ws2812") {
        return document.querySelector("#ws2812-module .ws2812-body, #inspector-live-controls .ws2812-body");
      }
      if (inst.type === "max7219") {
        return document.querySelector("#max7219-module .max7219-body, #inspector-live-controls .max7219-body");
      }
      if (inst.type === "mcp3008") {
        return document.querySelector("#mcp3008-module .mcp3008-body, #inspector-live-controls .mcp3008-body");
      }
      if (!inst.slot) return null;
      const [prefix, idxStr] = String(inst.slot).split(".");
      const idx = Number(idxStr);
      if ((inst.type === "led" || inst.type === "relay") && prefix === "leds") {
        return document.querySelectorAll("#led-bank .led-slot")[idx] || null;
      }
      if ((inst.type === "button" || part?.detect) && prefix === "buttons") {
        return document.querySelectorAll("#button-bank .hw-btn-unit")[idx] || null;
      }
      if ((inst.type === "pot" || part?.analog) && prefix === "adc") {
        return document.querySelectorAll("#adc-bank .adc-channel")[idx] || null;
      }
      if (inst.type === "hx711") {
        return document.querySelector(`.hx711-channel[data-hx-ch="${idx}"]`);
      }
      if (inst.type === "dht") return document.querySelector("#dht-module .dht-body");
      if (inst.type === "hcsr04") return document.querySelector("#hcsr04-module .hcsr04-body");
      if (inst.type === "lm75") return document.querySelector("#temp-module .temp-body");
      if (inst.type === "ds3231" || inst.type === "ds1307") return document.querySelector("#ds3231-module .ds3231-body");
      if (inst.type === "servo") return document.querySelector(`.servo-unit[data-servo-id="${idx}"]`);
      if (inst.type === "rgb") return document.querySelector("#rgb-module .rgb-body");
      if (inst.type === "lcd1602" || inst.type === "lcd2004") return document.querySelector("#lcd-display");
      if (inst.type === "oled") return document.querySelector("#oled-module .oled-screen-wrap");
      if (inst.type === "seg7") return document.querySelector("#seg7-module .seg7-display");
      if (inst.type === "buzzer") return document.querySelector("#buzzer-module .buzzer-body");
      if (inst.type === "motor") return document.querySelector(`.motor-unit[data-motor-id="${idx}"]`);
      if (inst.type === "stepper") return document.querySelector(`.stepper-unit[data-stepper-id="${idx}"]`);
      if (inst.type === "sr595") return document.querySelector(`.sr595-unit[data-sr595-id="${idx}"]`);
      if (inst.type === "encoder") return document.querySelector(`.encoder-unit[data-encoder-id="${idx}"]`);
      if (inst.type === "keypad") return document.querySelector("#keypad-module .keypad-grid");
      if (inst.type === "joystick") return document.querySelector(`.joystick-unit[data-joystick-id="${idx}"]`);
      if (inst.type === "bme280") return document.querySelector("#bme280-module .bme280-body");
      if (inst.type === "bh1750") return document.querySelector("#bh1750-module .bh1750-body");
      if (inst.type === "ads1115") return document.querySelector("#ads1115-module .ads1115-body");
      if (inst.type === "ina219") return document.querySelector("#ina219-module .ina219-body");
      return null;
    }

    function attachLiveWidgetToInspector(inst, part, { preserveIfSame = false } = {}) {
      if (!inspectorLiveWrap || !inspectorLiveControls) return;
      if (toolDrawerOpen && activeToolTab === "board") {
        restoreInspectorLiveWidget();
        return;
      }
      if (preserveIfSame && inspectorReparented?.el && inspectorLiveControls.contains(inspectorReparented.el)) {
        const curWidget = findLiveWidgetForInstance(inst, part);
        if (curWidget === inspectorReparented.el) {
          inspectorLiveWrap.hidden = false;
          return;
        }
      }
      restoreInspectorLiveWidget();
      scene3d?.closePopover?.();
      const widgetEl = findLiveWidgetForInstance(inst, part);
      if (!widgetEl || !widgetEl.parentElement) return;
      const origParent = widgetEl.parentElement;
      const origNextSibling = widgetEl.nextSibling;
      const wasHidden = widgetEl.hidden;
      widgetEl.hidden = false;
      inspectorLiveControls.textContent = "";
      inspectorLiveControls.appendChild(widgetEl);
      inspectorLiveWrap.hidden = false;
      inspectorReparented = { el: widgetEl, origParent, origNextSibling, wasHidden };
    }

    let lastInspectorSelectionKey = "";
    let suppressNextInspectorAutoOpen = false;

    function renderStudioInspector({ forceOpen = false, preserveLiveWidget = false } = {}) {
      if (!studioInspectorEl || !inspectorBodyEl || !store) return;

      const selInst = store.selectedInstanceId ? store.getInstance(store.selectedInstanceId) : null;
      const selObj = !selInst && store.selectedObjectId ? store.getObject(store.selectedObjectId) : null;
      const selLink =
        !selInst && !selObj && store.selectedLinkId
          ? (store.links ? store.links() : []).find((l) => l.id === store.selectedLinkId) || null
          : null;
      const selBoard = !selInst && !selObj && !selLink && store.selectedBoard && hasActiveBoard;

      const selKey = selInst
        ? `inst:${selInst.id}`
        : selObj
        ? `obj:${selObj.id}`
        : selLink
        ? `link:${selLink.id}`
        : selBoard
        ? `board:${store.selectedBoardNodeId || store.getActiveNodeId?.() || "main"}`
        : "";
      const selectionChanged = selKey !== lastInspectorSelectionKey;
      lastInspectorSelectionKey = selKey;

      if (!selInst && !selObj && !selLink && !selBoard) {
        suppressNextInspectorAutoOpen = false;
        restoreInspectorLiveWidget();
        studioInspectorEl.hidden = true;
        if (inspectorEmptyStateEl) {
          inspectorEmptyStateEl.hidden = !rightDrawerOpen || rightDrawerTab !== "inspector";
        }
        return;
      }

      // §30.2 #3: Selecting an object on workbench opens Right Drawer on Thuộc tính tab
      // (suppressed during right-click context menu or mid-wire pin start so drawer never covers canvas targets)
      const suppressed = suppressNextInspectorAutoOpen && !forceOpen;
      suppressNextInspectorAutoOpen = false;
      if (forceOpen || (selectionChanged && !suppressed)) {
        openRightDrawer("inspector", { persist: true });
      } else {
        syncRightDrawerTabs();
      }
      inspectorBodyEl.textContent = "";
      if (inspectorInfoBtn) {
        inspectorInfoBtn.hidden = true;
        inspectorInfoBtn.onclick = null;
      }

      const makeField = (labelText, controlEl) => {
        const row = document.createElement("div");
        row.className = "inspector-field";
        const lbl = document.createElement("label");
        lbl.className = "inspector-label";
        lbl.textContent = labelText;
        row.append(lbl, controlEl);
        return row;
      };

      // 0. Inter-board Link Inspector (Phase G2 §24.5 & G3 §25.5)
      if (selLink) {
        restoreInspectorLiveWidget();
        const kindMap = {
          i2c: "Bus · I2C",
          can: "Bus · CAN",
          uart: "Tín hiệu · UART",
          gpio: "Tín hiệu · GPIO",
          signal: "Tín hiệu",
          gnd: "GND chung",
          power: "Nguồn",
        };
        const effKindKey = selLink.status?.kind || selLink.kind || "";
        const kindText = kindMap[effKindKey] || "Dây giữa các board";
        if (inspectorTitleEl) inspectorTitleEl.textContent = `Dây nối ${selLink.id}`;
        if (inspectorSubEl) inspectorSubEl.textContent = kindText;

        const makeEndBox = (label, end) => {
          const box = document.createElement("div");
          box.className = "inspector-link-box";
          const ns = store.getNodeState(end.node);
          const nLbl = document.createElement("div");
          nLbl.style.fontWeight = "600";
          nLbl.textContent = `${label}: ${ns?.name || end.node} (${end.node})`;
          const pLbl = document.createElement("div");
          pLbl.className = "inspector-link-end-pin";
          pLbl.textContent = store.formatPinFunction
            ? store.formatPinFunction(end.node, end.pin, end.part || null, effKindKey)
            : end.pin;
          box.append(nLbl, pLbl);
          return box;
        };

        inspectorBodyEl.appendChild(makeEndBox("Đầu A", selLink.a));
        inspectorBodyEl.appendChild(makeEndBox("Đầu B", selLink.b));

        const kindBadge = document.createElement("div");
        kindBadge.className = "inspector-link-box";
        kindBadge.dataset.linkKind = effKindKey || "unknown";
        kindBadge.textContent = `Loại dây: ${kindText}`;
        inspectorBodyEl.appendChild(kindBadge);

        // Runtime validation errors from /api/project/system
        if (Array.isArray(selLink.errors) && selLink.errors.length > 0) {
          const errBox = document.createElement("div");
          errBox.className = "inspector-link-box is-err";
          errBox.id = "inspector-link-error";
          errBox.textContent = `✕ Lỗi đấu dây: ${selLink.errors.join("; ")}`;
          inspectorBodyEl.appendChild(errBox);
        }

        // Runtime warnings (missing GND, missing CANH/CANL) from /api/project/system
        const linkWarns = Array.isArray(selLink.warnings) && selLink.warnings.length > 0
          ? selLink.warnings
          : selLink.warning
          ? [selLink.warning]
          : [];
        if (linkWarns.length > 0) {
          const warnBox = document.createElement("div");
          warnBox.className = "inspector-link-box is-warn";
          warnBox.id = "inspector-link-warning";
          warnBox.textContent = linkWarns.map((w) => `⚠ ${w}`).join("\n");
          inspectorBodyEl.appendChild(warnBox);
        }

        // Live runtime link_status from /ws (§24.4, §24.5, §25.4, §25.5)
        const st = selLink.status;
        if (st) {
          const stBox = document.createElement("div");
          const warnStateSet = new Set([
            "baud_mismatch",
            "bitrate_mismatch",
            "nack",
            "timeout",
            "no_ack",
            "incomplete",
            "no_gnd",
          ]);
          const stateCls =
            st.state === "ok"
              ? "is-ok"
              : st.state === "conflict"
              ? "is-err"
              : warnStateSet.has(st.state)
              ? "is-warn"
              : "";
          stBox.className = `inspector-link-box ${stateCls}`;
          stBox.id = "inspector-link-status";
          stBox.dataset.linkState = st.state || "";

          const stateLabels = {
            ok: "✓ Hoạt động (OK)",
            idle: "○ Đang chờ (idle)",
            baud_mismatch: "⚠ Lệch baud / khung",
            bitrate_mismatch: "⚠ Lệch bitrate CAN",
            nack: "⚠ NACK (không nhận phản hồi)",
            timeout: "⚠ Timeout bus I2C",
            no_ack: "⚠ Không có ACK trên bus CAN",
            incomplete: "⚠ Thiếu dây bus",
            conflict: "✕ Xung đột (conflict)",
            no_gnd: "⚠ Thiếu GND chung",
            stopped: "● Đã dừng",
          };
          const headLine = document.createElement("div");
          headLine.style.fontWeight = "700";
          headLine.textContent = `Trạng thái chạy: ${stateLabels[st.state] || st.state}`;
          stBox.appendChild(headLine);

          if (st.from?.port || st.to?.port) {
            const routeLine = document.createElement("div");
            routeLine.textContent = `Tuyến: ${st.from?.node || selLink.a.node} ${st.from?.port || st.from?.pin || ""} → ${st.to?.node || selLink.b.node} ${st.to?.port || st.to?.pin || ""}`;
            stBox.appendChild(routeLine);
          }
          if (Array.isArray(st.baud) && st.baud.length >= 2) {
            const baudLine = document.createElement("div");
            baudLine.textContent = `Baud: ${st.baud[0]} ↔ ${st.baud[1]}`;
            stBox.appendChild(baudLine);
          }
          if (typeof st.bytes === "number" && !st.bus) {
            const byteLine = document.createElement("div");
            byteLine.id = "inspector-link-bytes";
            byteLine.textContent = `Đã truyền: ${st.bytes} byte${st.dropped ? ` · Bỏ qua: ${st.dropped}` : ""}`;
            stBox.appendChild(byteLine);
          }
          // Phase G3 (§25.4 & §25.5): Bus details from link_status.bus
          if (st.bus && typeof st.bus === "object") {
            const busBox = document.createElement("div");
            busBox.id = "inspector-link-bus";
            busBox.style.marginTop = "4px";
            if (st.bus.id) {
              const idLine = document.createElement("div");
              idLine.style.fontWeight = "600";
              idLine.textContent = `Bus: ${st.bus.id}`;
              busBox.appendChild(idLine);
            }
            if (st.bus.master || Array.isArray(st.bus.slaves)) {
              const mLine = document.createElement("div");
              mLine.textContent = `Master: ${st.bus.master || "chưa rõ"}`;
              const slList = Array.isArray(st.bus.slaves) ? st.bus.slaves : [];
              const sLine = document.createElement("div");
              sLine.textContent =
                slList.length > 0
                  ? `Slave: ${slList.map((s) => `${s.node} (0x${Number(s.addr).toString(16).toUpperCase().padStart(2, "0")})`).join(", ")}`
                  : "Slave: chưa có slave";
              const xLine = document.createElement("div");
              xLine.id = "inspector-link-bytes";
              xLine.textContent = `Giao dịch: ${st.bus.xfers ?? 0}${st.bus.nacks ? ` · NACK: ${st.bus.nacks}` : ""}`;
              busBox.append(mLine, sLine, xLine);
            }
            if (Array.isArray(st.bus.nodes)) {
              const nLine = document.createElement("div");
              nLine.textContent = `Node CAN: ${st.bus.nodes
                .map((n) => `${n.node}${n.port ? ` ${n.port}` : ""} (${Math.round((Number(n.bitrate) || 0) / 1000)} kbit/s, TEC ${n.tec ?? 0})`)
                .join("; ")}`;
              const fLine = document.createElement("div");
              fLine.id = "inspector-link-bytes";
              fLine.textContent = `Khung CAN: ${st.bus.frames ?? 0}`;
              busBox.append(nLine, fLine);
            }
            if (st.bus.id) {
              const viewBusBtn = document.createElement("button");
              viewBusBtn.type = "button";
              viewBusBtn.className = "btn btn-xs";
              viewBusBtn.style.marginTop = "4px";
              viewBusBtn.textContent = `⇅ Xem ${st.bus.id} trong tab Bus`;
              viewBusBtn.addEventListener("click", () => {
                if (typeof openBusMonitorFor === "function") {
                  openBusMonitorFor(st.bus.id);
                } else {
                  openDockTab("bus", { expand: true });
                }
              });
              busBox.appendChild(viewBusBtn);
            }
            stBox.appendChild(busBox);
          }
          if (st.message) {
            const msgLine = document.createElement("div");
            msgLine.id = "inspector-link-message";
            msgLine.style.marginTop = "4px";
            msgLine.textContent = st.message;
            stBox.appendChild(msgLine);
          }
          inspectorBodyEl.appendChild(stBox);
        }

        // Color swatches for signal cables
        if (selLink.kind !== "gnd" && selLink.kind !== "power") {
          const swWrap = document.createElement("div");
          swWrap.className = "link-color-swatches";
          for (const hex of ["#38bdf8", "#22c55e", "#facc15", "#f97316", "#a855f7", "#ec4899", "#ef4444", "#cbd5e1"]) {
            const sw = document.createElement("button");
            sw.type = "button";
            sw.className = `link-color-swatch${selLink.color === hex ? " is-active" : ""}`;
            sw.style.background = hex;
            sw.title = `Đổi màu dây ${hex}`;
            sw.addEventListener("click", () => store.setBoardLinkStyle(selLink.id, { color: hex }));
            swWrap.appendChild(sw);
          }
          inspectorBodyEl.appendChild(makeField("Màu cáp", swWrap));
        }

        const acts = document.createElement("div");
        acts.className = "inspector-actions";
        if (Array.isArray(selLink.via) && selLink.via.length > 0) {
          const resetViaBtn = document.createElement("button");
          resetViaBtn.type = "button";
          resetViaBtn.className = "btn btn-xs";
          resetViaBtn.textContent = "Đặt lại điểm uốn";
          resetViaBtn.addEventListener("click", () => store.setBoardLinkStyle(selLink.id, { via: [] }));
          acts.appendChild(resetViaBtn);
        }
        const delBtn = document.createElement("button");
        delBtn.type = "button";
        delBtn.id = "btn-inspector-delete-link";
        delBtn.className = "btn btn-xs btn-danger";
        delBtn.textContent = "Xóa dây";
        delBtn.addEventListener("click", () => store.removeBoardLink(selLink.id));
        acts.appendChild(delBtn);
        inspectorBodyEl.appendChild(acts);
        return;
      }

      // 1. Board Inspector (§22.4 & Phase G1 §23.6)
      if (selBoard) {
        restoreInspectorLiveWidget();
        const isMulti = Boolean(store.isMultiMode?.());
        const nid = isMulti ? store.selectedBoardNodeId || store.getActiveNodeId() : "main";
        const ns = isMulti ? store.getNodeState(nid) : null;
        const prof = ns?.profile || getSelectedBoardProfile();
        if (!prof) {
          studioInspectorEl.hidden = true;
          return;
        }
        if (inspectorTitleEl) inspectorTitleEl.textContent = isMulti ? (ns?.name || nid) : (prof.name || prof.id);
        if (inspectorSubEl) inspectorSubEl.textContent = isMulti ? `Node ${nid} • ${prof.id}` : `Board • ${prof.id}`;
        if (inspectorInfoBtn) {
          inspectorInfoBtn.hidden = false;
          inspectorInfoBtn.onclick = () => openBoardInfoModal(prof.id);
        }

        // Editable Node Name in multi-board mode (§23.6)
        if (isMulti) {
          const nodeNameInp = document.createElement("input");
          nodeNameInp.type = "text";
          nodeNameInp.className = "wiring-name-input";
          nodeNameInp.id = "inspector-node-name";
          nodeNameInp.maxLength = 40;
          nodeNameInp.value = ns?.name || nid;
          nodeNameInp.addEventListener("change", () => store.renameNode(nid, nodeNameInp.value));
          inspectorBodyEl.appendChild(makeField("Tên node", nodeNameInp));

          // Per-node Engine selector (Mô phỏng nhanh / Firmware thật)
          if (prof.emulator?.available) {
            const engSel = document.createElement("select");
            engSel.className = "wiring-select";
            engSel.id = "inspector-node-engine";
            const curEng = getEffectiveEngine(prof, nid);
            [
              { value: "native", label: "Mô phỏng nhanh" },
              { value: "emulator", label: `Firmware thật (${getEmulatorDisplayName(prof.emulator.emulator)})` },
            ].forEach((optCfg) => {
              const o = document.createElement("option");
              o.value = optCfg.value;
              o.textContent = optCfg.label;
              if (curEng === optCfg.value) o.selected = true;
              engSel.appendChild(o);
            });
            engSel.addEventListener("change", () => setNodeEngine(nid, engSel.value));
            inspectorBodyEl.appendChild(makeField("Chế độ chạy", engSel));
          }
        }

        // Framework / Language Switcher — dynamic per (family, chip) (§37.5, §39.5)
        const siblingBoards = getSiblingFrameworkBoards(prof);
        if (siblingBoards.length >= 2) {
          const langSel = document.createElement("select");
          langSel.className = "wiring-select";
          langSel.id =
            String(prof.family || "").toLowerCase() === "esp32"
              ? "inspector-esp32-lang"
              : "inspector-board-lang";
          langSel.dataset.boardLangSelect = "true";
          siblingBoards.forEach((sb) => {
            const fw = getBoardFrameworkKey(sb);
            const o = document.createElement("option");
            o.value = sb.id;
            o.textContent = getFrameworkOptionLabel(fw, sb);
            if (prof.id === sb.id) o.selected = true;
            langSel.appendChild(o);
          });
          langSel.addEventListener("change", () => switchBoardFramework(langSel.value, nid));
          inspectorBodyEl.appendChild(makeField("Ngôn ngữ lập trình", langSel));
        }

        if (prof.family === "esp32") {

          // Phase G4a + G4b (§27.5 & §28.5): MAC (Wi-Fi STA), ESP-NOW & Wi-Fi status
          const wirelessSec = document.createElement("div");
          wirelessSec.id = "inspector-wireless-section";
          wirelessSec.className = "inspector-wireless-section";

          const rLive = liveRadioByNode.get(nid) || null;
          const nLive = liveNetByNode.get(nid) || null;
          const sysNode = store.getSystemNodeInfo ? store.getSystemNodeInfo(nid) : null;
          const macStr = resolveMacForNode(nid);
          const macCode = formatMacAsCode(macStr);
          const isNodeRunning = isMulti ? nodeFwStates.get(nid)?.state === "running" : currentFwState === "running";

          // MAC row + 2 copy buttons (code array + colon string)
          const macBox = document.createElement("div");
          macBox.className = "inspector-mac-box";
          const macLbl = document.createElement("div");
          macLbl.className = "inspector-section-title";
          macLbl.textContent = "MAC (Wi-Fi STA)";
          const macRow = document.createElement("div");
          macRow.className = "inspector-mac-row";
          const macValEl = document.createElement("span");
          macValEl.id = "inspector-mac-value";
          macValEl.className = "inspector-mac-value";
          macValEl.textContent = macStr || "Đang tính MAC…";
          if (macStr) {
            macValEl.dataset.macStr = macStr;
            macValEl.dataset.macCode = macCode;
          }
          macRow.appendChild(macValEl);

          const macActs = document.createElement("div");
          macActs.className = "inspector-mac-actions";
          const btnCopyCode = document.createElement("button");
          btnCopyCode.type = "button";
          btnCopyCode.id = "btn-copy-mac-code";
          btnCopyCode.className = "btn btn-xs";
          btnCopyCode.textContent = "Chép {0x…}";
          btnCopyCode.title = macCode ? `Chép dạng code: ${macCode}` : "Chép MAC dạng mảng C";
          btnCopyCode.disabled = !macCode;
          btnCopyCode.addEventListener("click", async () => {
            if (!macCode) return;
            await copyTextToClipboard(macCode);
            scene3d?.showToast?.(`Đã chép MAC (code): ${macCode}`, "info");
          });

          const btnCopyStr = document.createElement("button");
          btnCopyStr.type = "button";
          btnCopyStr.id = "btn-copy-mac-str";
          btnCopyStr.className = "btn btn-xs";
          btnCopyStr.textContent = "Chép chuỗi";
          btnCopyStr.title = macStr ? `Chép dạng chuỗi: ${macStr}` : "Chép MAC dạng chuỗi";
          btnCopyStr.disabled = !macStr;
          btnCopyStr.addEventListener("click", async () => {
            if (!macStr) return;
            await copyTextToClipboard(macStr);
            scene3d?.showToast?.(`Đã chép MAC: ${macStr}`, "info");
          });
          macActs.append(btnCopyCode, btnCopyStr);
          macBox.append(macLbl, macRow, macActs);
          wirelessSec.appendChild(macBox);

          // Live ESP-NOW block (when running or radio active/stats present)
          const showEspnow = Boolean(
            isNodeRunning ||
              rLive?.on ||
              (rLive && (rLive.tx > 0 || rLive.rx > 0 || rLive.fail > 0 || rLive.last_fail)) ||
              sysNode?.radio
          );
          if (showEspnow) {
            const eCard = document.createElement("div");
            eCard.id = "inspector-espnow-section";
            eCard.className = "inspector-wireless-card";
            const eHead = document.createElement("div");
            eHead.className = "inspector-wireless-head";
            const eTitle = document.createElement("span");
            eTitle.textContent = "ESP-NOW";
            const eBadge = document.createElement("span");
            eBadge.className = `wifi-state-pill ${rLive?.on ? "is-connected" : "is-disconnected"}`;
            eBadge.textContent = rLive?.on ? "Đang bật" : "Chưa bật";
            eHead.append(eTitle, eBadge);

            const eMeta = document.createElement("div");
            eMeta.className = "inspector-wireless-meta";
            eMeta.textContent = `Kênh ${rLive?.channel ?? 1} · ${rLive?.peers ?? 0} peer`;

            const eStats = document.createElement("div");
            eStats.className = "inspector-wireless-meta";
            eStats.textContent = `Gửi: ${rLive?.tx ?? 0} · Nhận: ${rLive?.rx ?? 0} · Lỗi: ${rLive?.fail ?? 0}`;
            eCard.append(eHead, eMeta, eStats);

            if (rLive?.last_fail) {
              const failEl = document.createElement("div");
              failEl.id = "inspector-espnow-last-fail";
              failEl.className = "inspector-wireless-fail";
              failEl.textContent = String(rLive.last_fail);
              eCard.appendChild(failEl);
            }
            wirelessSec.appendChild(eCard);
          }

          // Live Wi-Fi block (when running, non-disconnected net_status, or code uses Wi-Fi)
          const showWifi = Boolean(
            isNodeRunning ||
              (nLive && nLive.state && nLive.state !== "disconnected") ||
              sysNode?.wifi ||
              (nLive?.socks && nLive.socks.length > 0)
          );
          if (showWifi) {
            const wCard = document.createElement("div");
            wCard.id = "inspector-wifi-section";
            wCard.className = "inspector-wireless-card";
            const wInfo = formatWifiStateInfo(nLive, isNodeRunning);
            const wHead = document.createElement("div");
            wHead.className = "inspector-wireless-head";
            const wTitle = document.createElement("span");
            wTitle.textContent = "Wi-Fi";
            const wPill = document.createElement("span");
            wPill.id = "inspector-wifi-state";
            wPill.className = `wifi-state-pill is-${wInfo.state}`;
            wPill.textContent = wInfo.label;
            wHead.append(wTitle, wPill);

            const ipVal = nLive?.ip || sysNode?.ip || "";
            const socks = Array.isArray(nLive?.socks) ? nLive.socks : [];
            const wMeta = document.createElement("div");
            wMeta.className = "inspector-wireless-meta";
            wMeta.textContent = `IP: ${ipVal || "—"} · ${socks.length} socket`;
            wCard.append(wHead, wMeta);

            if (socks.length > 0) {
              const sList = document.createElement("div");
              sList.className = "inspector-sock-list";
              for (const s of socks) {
                const si = document.createElement("div");
                si.className = "inspector-sock-item";
                si.textContent = `${String(s.proto || "").toUpperCase()} ${s.local || "?"} → ${s.remote || "*"} (${s.state || "-"})`;
                sList.appendChild(si);
              }
              wCard.appendChild(sList);
            }
            wirelessSec.appendChild(wCard);
          }

          // Verbatim runtime/bridge warnings for this node (MAC lạ / SSID lạ / HTTPS)
          const allSysWarns = store.getSystemWarnings ? store.getSystemWarnings() : [];
          const nodeWirelessWarns = allSysWarns.filter(
            (w) =>
              typeof w === "string" &&
              /(ESP-NOW|Wi-Fi|HTTPS|MAC|AP )/i.test(w) &&
              (w.includes(nid) || !isMulti)
          );
          for (const w of nodeWirelessWarns) {
            const wEl = document.createElement("div");
            wEl.className = "inspector-wireless-warn";
            wEl.textContent = w;
            wirelessSec.appendChild(wEl);
          }

          // §30.2 #7: Tuck MAC / ESP-NOW / Wi-Fi under a collapsed-by-default "Nâng cao" group
          // (auto-opens only when project actually uses ESP-NOW or Wi-Fi so fresh ESP32 stays clean)
          const advDetails = document.createElement("details");
          advDetails.id = "inspector-advanced-details";
          advDetails.className = "inspector-advanced-group";
          const esp32NodeCount = isMulti
            ? store.nodes().filter((n) => (store.getNodeState(n.id)?.profile?.family || "") === "esp32").length
            : 1;
          const hasActiveWireless = Boolean(
            (isMulti && esp32NodeCount >= 2) ||
              sysNode?.radio ||
              rLive?.on ||
              rLive?.last_fail ||
              sysNode?.wifi ||
              (nLive && nLive.state && nLive.state !== "disconnected") ||
              nodeWirelessWarns.length > 0
          );
          if (hasActiveWireless) advDetails.open = true;
          const advSum = document.createElement("summary");
          advSum.className = "inspector-advanced-summary";
          advSum.textContent = "Nâng cao (MAC · ESP-NOW · Wi-Fi)";
          const advContent = document.createElement("div");
          advContent.className = "inspector-advanced-content";
          advContent.appendChild(wirelessSec);
          advDetails.append(advSum, advContent);
          inspectorBodyEl.appendChild(advDetails);
        }

        // Board hardware summary (Flash / RAM / EEPROM / Logic / Clock) (§36.6, §38.7)
        const bSpecs = getBoardSpecsMeta(prof);
        const isAvrBoard = String(prof.family || "").toLowerCase() === "avr";
        if (bSpecs && (bSpecs.flash || bSpecs.ram || bSpecs.clock || bSpecs.eeprom || bSpecs.logic || bSpecs.adc_bits)) {
          const specEl = document.createElement("div");
          specEl.className = "inspector-board-specs";
          specEl.dataset.boardSpecs = prof.id;
          specEl.textContent = [
            bSpecs.flash ? `Flash ${bSpecs.flash}` : "",
            bSpecs.ram,
            bSpecs.eeprom,
            bSpecs.logic,
            bSpecs.clock,
            bSpecs.adc_bits ? `ADC ${bSpecs.adc_bits}-bit` : "",
          ]
            .filter(Boolean)
            .join(" · ");
          inspectorBodyEl.appendChild(specEl);
        }
        if (prof.emulator && prof.emulator.available === false && prof.emulator.reason) {
          const reasonEl = document.createElement("div");
          reasonEl.className = "inspector-board-specs inspector-engine-reason";
          reasonEl.dataset.engineReason = "1";
          reasonEl.textContent = `Chế độ chạy: chỉ Mô phỏng nhanh — ${String(prof.emulator.reason)}`;
          reasonEl.title = String(prof.emulator.reason);
          inspectorBodyEl.appendChild(reasonEl);
        }
        if (isAvrBoard) {
          const limPill = document.createElement("div");
          limPill.className = "inspector-avr-limits-pill";
          limPill.dataset.avrLimitsTip = "1";
          limPill.textContent = `ℹ Mô phỏng nhanh · ${bSpecs?.logic || "Logic 5 V"} (Hạn chế)`;
          limPill.title = AVR_NATIVE_LIMITS_TOOLTIP;
          inspectorBodyEl.appendChild(limPill);

          const memBox = buildAvrMemoryBox(avrCheckByNode.get(nid) || null, prof, "inspector-avr-memory");
          memBox.dataset.avrNodeId = nid;
          inspectorBodyEl.appendChild(memBox);
        }

        // Multi-UART Serial selector (reads prof.uarts dynamically for STM32, Mega 2560, etc., §36.6 & §38.7)
        const uartKeys =
          Array.isArray(prof.uart_options) && prof.uart_options.length > 1
            ? prof.uart_options
            : prof.uarts &&
              typeof prof.uarts === "object" &&
              Object.keys(prof.uarts).length > 1
            ? [
                { id: "", label: `Tự động (mặc định ${prof.uart || Object.keys(prof.uarts)[0]})` },
                ...Object.keys(prof.uarts).map((u) => ({ id: u, label: u })),
              ]
            : [];
        if (uartKeys.length > 1) {
          const uSel = document.createElement("select");
          uSel.className = "wiring-select";
          uSel.dataset.inspectorSerial = "1";
          const curSerial = (ns ? ns.vhal?.wiring?.serial : store.vhal?.wiring?.serial) || "";
          for (const opt of uartKeys) {
            const o = document.createElement("option");
            o.value = opt.id !== undefined ? opt.id : opt;
            o.textContent = opt.label || opt.id || opt;
            if ((opt.id !== undefined ? opt.id : opt) === curSerial) o.selected = true;
            uSel.appendChild(o);
          }
          uSel.addEventListener("change", () => store.setSerial(uSel.value, nid));
          inspectorBodyEl.appendChild(makeField("Serial UART", uSel));
        }

        // Phase H1 (§26.6): Board Power ("Nguồn") section -> vhal.json -> power (1 Undo step)
        if (prof.power && typeof prof.power === "object") {
          const pwrSec = document.createElement("div");
          pwrSec.id = "inspector-board-power";
          pwrSec.className = "inspector-power-section";

          const pwrHdr = document.createElement("div");
          pwrHdr.className = "inspector-section-title";
          pwrHdr.textContent = "Nguồn";
          pwrSec.appendChild(pwrHdr);

          const curPower = store.getNodePower ? store.getNodePower(nid) : { source: "usb" };
          const curSrc = curPower.source || "usb";
          const validInputs = Array.isArray(prof.power.inputs) ? prof.power.inputs : [];
          const defaultPin = validInputs[0]?.pin || "VIN";

          const srcSel = document.createElement("select");
          srcSel.id = "inspector-power-source";
          srcSel.className = "wiring-select";
          [
            { value: "usb", label: "USB" },
            { value: "battery", label: "Pin" },
            { value: "adapter", label: "Adapter" },
            { value: "link", label: "Từ board khác" },
          ].forEach((optCfg) => {
            const o = document.createElement("option");
            o.value = optCfg.value;
            o.textContent = optCfg.label;
            if (curSrc === optCfg.value) o.selected = true;
            srcSel.appendChild(o);
          });
          srcSel.addEventListener("change", () => {
            const nextSrc = srcSel.value;
            if (nextSrc === "usb") {
              store.setNodePower({ source: "usb" }, nid);
            } else if (nextSrc === "battery") {
              const kind = curPower.battery?.kind || "aa4";
              const spec = H1_BATTERY_SPECS.find((b) => b.kind === kind) || H1_BATTERY_SPECS[0];
              const pin = validInputs.some((i) => i.pin === curPower.pin) ? curPower.pin : defaultPin;
              store.setNodePower(
                { source: "battery", pin, battery: { kind: spec.kind, mah: curPower.battery?.mah || spec.mah } },
                nid
              );
            } else if (nextSrc === "adapter") {
              const pin = validInputs.some((i) => i.pin === curPower.pin) ? curPower.pin : defaultPin;
              store.setNodePower({ source: "adapter", pin, v: Number(curPower.v) || 9 }, nid);
            } else if (nextSrc === "link") {
              store.setNodePower({ source: "link" }, nid);
            }
          });
          pwrSec.appendChild(makeField("Nguồn cấp", srcSel));

          if (curSrc === "battery") {
            const curKind = curPower.battery?.kind || "aa4";
            const curSpec = H1_BATTERY_SPECS.find((b) => b.kind === curKind) || H1_BATTERY_SPECS[0];
            const curMah = Number(curPower.battery?.mah) || curSpec.mah;
            const curPin = validInputs.some((i) => i.pin === curPower.pin) ? curPower.pin : defaultPin;

            const kindSel = document.createElement("select");
            kindSel.id = "inspector-power-battery-kind";
            kindSel.className = "wiring-select";
            for (const sp of H1_BATTERY_SPECS) {
              const o = document.createElement("option");
              o.value = sp.kind;
              o.textContent = `${sp.name} (${sp.vLabel})`;
              if (sp.kind === curKind) o.selected = true;
              kindSel.appendChild(o);
            }
            kindSel.addEventListener("change", () => {
              const sp = H1_BATTERY_SPECS.find((b) => b.kind === kindSel.value) || H1_BATTERY_SPECS[0];
              store.setNodePower(
                { source: "battery", pin: curPin, battery: { kind: sp.kind, mah: sp.mah } },
                nid
              );
            });
            pwrSec.appendChild(makeField("Loại pin", kindSel));

            const mahInp = document.createElement("input");
            mahInp.id = "inspector-power-battery-mah";
            mahInp.type = "number";
            mahInp.min = "10";
            mahInp.max = "100000";
            mahInp.step = "50";
            mahInp.className = "wiring-name-input";
            mahInp.value = String(curMah);
            mahInp.addEventListener("change", () => {
              const m = Math.max(10, Math.min(100000, Math.round(Number(mahInp.value) || curSpec.mah)));
              store.setNodePower(
                { source: "battery", pin: curPin, battery: { kind: curKind, mah: m } },
                nid
              );
            });
            pwrSec.appendChild(makeField("Dung lượng (mAh)", mahInp));

            if (validInputs.length > 0) {
              const pinSel = document.createElement("select");
              pinSel.id = "inspector-power-pin";
              pinSel.className = "wiring-select";
              for (const inp of validInputs) {
                const o = document.createElement("option");
                o.value = inp.pin;
                const vRange = Array.isArray(inp.v) ? `${formatNumVi(inp.v[0])}–${formatNumVi(inp.v[1])} V` : "";
                o.textContent = `${inp.pin}${vRange ? ` (${vRange} → ${inp.feeds})` : ""}`;
                if (inp.pin === curPin) o.selected = true;
                pinSel.appendChild(o);
              }
              pinSel.addEventListener("change", () => {
                store.setNodePower(
                  { source: "battery", pin: pinSel.value, battery: { kind: curKind, mah: curMah } },
                  nid
                );
              });
              pwrSec.appendChild(makeField("Chân cắm nguồn", pinSel));
            }
          } else if (curSrc === "adapter") {
            const curV = Number(curPower.v) || 9;
            const curPin = validInputs.some((i) => i.pin === curPower.pin) ? curPower.pin : defaultPin;

            const vInp = document.createElement("input");
            vInp.id = "inspector-power-adapter-v";
            vInp.type = "number";
            vInp.min = "1";
            vInp.max = "30";
            vInp.step = "0.5";
            vInp.className = "wiring-name-input";
            vInp.value = String(curV);
            vInp.addEventListener("change", () => {
              const v = Math.max(1, Math.min(30, Number(vInp.value) || 9));
              store.setNodePower({ source: "adapter", pin: curPin, v }, nid);
            });
            pwrSec.appendChild(makeField("Điện áp adapter (V)", vInp));

            if (validInputs.length > 0) {
              const pinSel = document.createElement("select");
              pinSel.id = "inspector-power-pin";
              pinSel.className = "wiring-select";
              for (const inp of validInputs) {
                const o = document.createElement("option");
                o.value = inp.pin;
                const vRange = Array.isArray(inp.v) ? `${formatNumVi(inp.v[0])}–${formatNumVi(inp.v[1])} V` : "";
                o.textContent = `${inp.pin}${vRange ? ` (${vRange} → ${inp.feeds})` : ""}`;
                if (inp.pin === curPin) o.selected = true;
                pinSel.appendChild(o);
              }
              pinSel.addEventListener("change", () => {
                store.setNodePower({ source: "adapter", pin: pinSel.value, v: curV }, nid);
              });
              pwrSec.appendChild(makeField("Chân cắm nguồn", pinSel));
            }
          } else if (curSrc === "link") {
            const note = document.createElement("div");
            note.className = "inspector-power-note";
            note.textContent = "Nhận nguồn từ board khác qua dây 5V–5V hoặc 3V3–3V3.";
            pwrSec.appendChild(note);
          }

          inspectorBodyEl.appendChild(pwrSec);

          // Board-level electrical items (source_range, rail_over, battery_life, total_pin_current, backfeed)
          const boardElecItems = store.getElectricalItemsForBoard ? store.getElectricalItemsForBoard(nid) : [];
          if (boardElecItems.length > 0) {
            const eSec = document.createElement("div");
            eSec.id = "inspector-electrical-section";
            eSec.className = "inspector-electrical-section";
            const eHdr = document.createElement("div");
            eHdr.className = "inspector-section-title";
            eHdr.textContent = "Điện";
            eSec.appendChild(eHdr);
            const lvMap = { error: "Lỗi", danger: "Nguy hiểm", warning: "Cảnh báo", info: "Thông tin" };
            for (const it of boardElecItems) {
              const card = document.createElement("div");
              card.className = `elec-item-card is-${it.level || "info"}`;
              card.dataset.elecCode = it.code || "";
              card.dataset.elecLevel = it.level || "info";
              const head = document.createElement("div");
              head.className = "elec-item-head";
              const tag = document.createElement("span");
              tag.className = `elec-level-tag is-${it.level || "info"}`;
              tag.textContent = lvMap[it.level] || it.level;
              const msg = document.createElement("span");
              msg.textContent = it.message || "";
              head.append(tag, msg);
              card.appendChild(head);
              if (it.why) {
                const w = document.createElement("div");
                w.className = "elec-item-why";
                w.textContent = `Vì sao: ${it.why}`;
                card.appendChild(w);
              }
              if (it.fix) {
                const fx = document.createElement("div");
                fx.className = "elec-item-fix";
                fx.textContent = `Cách sửa: ${it.fix}`;
                card.appendChild(fx);
              }
              eSec.appendChild(card);
            }
            inspectorBodyEl.appendChild(eSec);
          }
        }

        // Attach state
        const boardEntry = store.getBoardSceneEntry?.(nid) || store.scene.board;
        const ba = boardEntry?.attach;
        if (ba) {
          const detBtn = document.createElement("button");
          detBtn.type = "button";
          detBtn.className = "btn btn-xs";
          detBtn.textContent = `📌 Gỡ khỏi ${ba.mount ? ba.mount.replace(/^mount_/i, "") : ba.object}`;
          detBtn.addEventListener("click", () => {
            const wp = scene3d?.getWorldTablePos({ kind: "board", nodeId: nid });
            store.detachFromMount({ kind: "board", nodeId: nid }, wp);
          });
          inspectorBodyEl.appendChild(detBtn);
        }

        const acts = document.createElement("div");
        acts.className = "inspector-actions";
        const mkBtn = (txt, fn, cls = "btn btn-xs") => {
          const b = document.createElement("button");
          b.type = "button";
          b.className = cls;
          b.textContent = txt;
          b.addEventListener("click", fn);
          return b;
        };
        const nodeState = isMulti ? (nodeFwStates.get(nid)?.state || "stopped") : currentFwState;
        const runStopBtn = isMulti
          ? mkBtn(nodeState === "running" ? "■ Stop board này" : "▶ Run board này", () => (nodeState === "running" ? stopNode(nid) : runNode(nid)))
          : mkBtn(currentFwState === "running" ? "■ Stop" : "▶ Run", () => (currentFwState === "running" ? stopFirmware() : runFirmware()));
        runStopBtn.id = "btn-inspector-run-node";
        acts.append(
          mkBtn("✎ Viết code", () => openNodeCodeFolder(nid, { expand: true }), "btn btn-xs btn-primary"),
          runStopBtn,
          mkBtn("🔌 Đấu dây", () => {
            if (isMulti) store.setActiveNode(nid);
            openDockTab("wiring", { expand: true });
          }),
          mkBtn("↻ Xoay 90°", () => {
            const cur = store.getBoardSceneEntry?.(nid) || { pos: [0, 0], rot: 0 };
            store.moveBoard(cur.pos, (cur.rot || 0) + 90, nid);
          }),
          mkBtn("Xóa board", () => removeActiveBoard(nid), "btn btn-xs btn-danger")
        );
        inspectorBodyEl.appendChild(acts);
        return;
      }

      // 2. Part Instance Inspector (§22.4)
      if (selInst) {
        const part = store.getPartDef(selInst.type);
        if (inspectorTitleEl) inspectorTitleEl.textContent = selInst.name || selInst.type;
        if (inspectorSubEl) {
          inspectorSubEl.textContent = selInst.slot ? `${part?.name || selInst.type} • Đã nối đủ chân tín hiệu` : `${part?.name || selInst.type} • Chưa nối đủ chân`;
          inspectorSubEl.title = selInst.slot ? `Kênh nội bộ: ${selInst.slot}` : "";
        }
        if (inspectorInfoBtn && window.VhalPartInfo?.[selInst.type]) {
          inspectorInfoBtn.hidden = false;
          inspectorInfoBtn.onclick = () => openPartInfoModal(selInst.type, selInst.id);
        }

        // Editable name
        const nameInput = document.createElement("input");
        nameInput.type = "text";
        nameInput.className = "wiring-name-input";
        nameInput.value = selInst.name || "";
        nameInput.maxLength = 40;
        nameInput.addEventListener("change", () => store.renameInstance(selInst.id, nameInput.value));
        inspectorBodyEl.appendChild(makeField("Tên linh kiện", nameInput));

        // Part props (e.g. DHT11 / DHT22, LCD addr, pullup, etc.)
        if (part && Array.isArray(part.props) && part.props.length > 0) {
          for (const pr of part.props) {
            const curVal = store.getInstancePropValue(selInst, pr.field);
            const enumVals = Array.isArray(pr.values)
              ? pr.values
              : Array.isArray(pr.choices)
              ? pr.choices
              : Array.isArray(pr.options)
              ? pr.options
              : null;
            if (enumVals && enumVals.length > 0) {
              const sel = document.createElement("select");
              sel.className = "wiring-select";
              sel.dataset.inspectorProp = pr.field;
              const isI2cAddrEnum = part?.shape === "i2c" && (pr.field === "address" || pr.field === "addr");
              if (isI2cAddrEnum) {
                sel.dataset.i2cAddr = selInst.id;
              }
              if (selInst.type === "max7219" && pr.field === "count") {
                sel.dataset.max7219Count = selInst.id;
              }
              const fmtEnumOpt = (v) => {
                if (!isI2cAddrEnum || !Number.isFinite(Number(v))) return String(v);
                const n = Number(v);
                const hex = `0x${n.toString(16).toUpperCase().padStart(2, "0")}`;
                if (selInst.type === "bme280") {
                  return n === 118 ? `${hex} (118 · SDO thấp)` : n === 119 ? `${hex} (119 · SDO cao)` : `${hex} (${n})`;
                }
                if (selInst.type === "bh1750") {
                  return n === 35 ? `${hex} (35 · ADDR thấp)` : n === 92 ? `${hex} (92 · ADDR cao)` : `${hex} (${n})`;
                }
                if (selInst.type === "ads1115") {
                  const adsPin = { 72: "ADDR→GND", 73: "ADDR→VDD", 74: "ADDR→SDA", 75: "ADDR→SCL" }[n];
                  return adsPin ? `${hex} (${n} · ${adsPin})` : `${hex} (${n})`;
                }
                if (selInst.type === "ina219") {
                  const inaPin = { 64: "A1=0 A0=0", 65: "A1=0 A0=1", 68: "A1=1 A0=0", 69: "A1=1 A0=1" }[n];
                  return inaPin ? `${hex} (${n} · ${inaPin})` : `${hex} (${n})`;
                }
                if (selInst.type === "mcp23017" && n >= 32 && n <= 39) {
                  const a = n - 32;
                  return `${hex} (${n} · A2=${(a >> 2) & 1} A1=${(a >> 1) & 1} A0=${a & 1})`;
                }
                if (selInst.type === "pca9685" && n >= 64 && n <= 71) {
                  const a = n - 64;
                  const note = n === 64 ? "mặc định · trùng INA219" : `A2=${(a >> 2) & 1} A1=${(a >> 1) & 1} A0=${a & 1}`;
                  return `${hex} (${n} · ${note})`;
                }
                return `${hex} (${n})`;
              };
              for (const ch of enumVals) {
                const o = document.createElement("option");
                o.value = String(ch);
                o.textContent = fmtEnumOpt(ch);
                if (String(ch) === String(curVal)) o.selected = true;
                sel.appendChild(o);
              }
              sel.addEventListener("change", () => {
                const matched = enumVals.find((v) => String(v) === sel.value);
                store.setInstanceProp(selInst.id, pr.field, matched !== undefined ? matched : sel.value);
              });
              inspectorBodyEl.appendChild(makeField(pr.label || pr.field, sel));
            } else if (pr.type === "bool" && pr.nullable) {
              const sel = document.createElement("select");
              sel.className = "wiring-select";
              sel.dataset.inspectorProp = pr.field;
              for (const [valStr, text] of [
                ["", "Mặc định (theo pull của board)"],
                ["true", "Kích mức thấp (true)"],
                ["false", "Kích mức cao (false)"],
              ]) {
                const o = document.createElement("option");
                o.value = valStr;
                o.textContent = text;
                const curStr = curVal === null || curVal === undefined ? "" : String(Boolean(curVal));
                if (valStr === curStr) o.selected = true;
                sel.appendChild(o);
              }
              sel.addEventListener("change", () => {
                const nextVal = sel.value === "" ? null : sel.value === "true";
                store.setInstanceProp(selInst.id, pr.field, nextVal);
              });
              inspectorBodyEl.appendChild(makeField(pr.label || pr.field, sel));
            } else if (pr.type === "bool") {
              const chk = document.createElement("input");
              chk.type = "checkbox";
              chk.dataset.inspectorProp = pr.field;
              chk.checked = Boolean(curVal);
              chk.addEventListener("change", () => store.setInstanceProp(selInst.id, pr.field, chk.checked));
              inspectorBodyEl.appendChild(makeField(pr.label || pr.field, chk));
            } else if (pr.type === "int" || pr.type === "number") {
              const inp = document.createElement("input");
              inp.type = "number";
              inp.className = "wiring-name-input";
              inp.dataset.inspectorProp = pr.field;
              if (pr.min !== undefined) inp.min = String(pr.min);
              if (pr.max !== undefined) inp.max = String(pr.max);
              inp.step = pr.type === "int" ? "1" : "any";
              inp.value = String(curVal ?? pr.default ?? 0);
              inp.addEventListener("change", () => {
                const raw = Number(inp.value);
                if (!Number.isFinite(raw)) {
                  inp.value = String(curVal ?? pr.default ?? 0);
                  return;
                }
                let v = pr.type === "int" ? Math.round(raw) : raw;
                if (pr.min !== undefined && v < Number(pr.min)) v = Number(pr.min);
                if (pr.max !== undefined && v > Number(pr.max)) v = Number(pr.max);
                if (pr.nonzero && v === 0) v = pr.default || 1;
                inp.value = String(v);
                store.setInstanceProp(selInst.id, pr.field, v);
              });
              inspectorBodyEl.appendChild(makeField(pr.label || pr.field, inp));
            } else {
              const inp = document.createElement("input");
              inp.type = "text";
              inp.className = "wiring-name-input";
              inp.dataset.inspectorProp = pr.field;
              inp.value = curVal ?? "";
              inp.addEventListener("change", () => {
                store.setInstanceProp(selInst.id, pr.field, inp.value);
              });
              inspectorBodyEl.appendChild(makeField(pr.label || pr.field, inp));
            }
          }
          if (selInst.type === "ds18b20") {
            const sensorsCnt = Math.max(1, Math.min(4, Math.round(Number(store.getInstancePropValue(selInst, "sensors")) || 1)));
            const pullupOn = store.getInstancePropValue(selInst, "pullup") !== false;
            const hint = document.createElement("div");
            hint.className = "inspector-hint";
            hint.textContent = `${sensorsCnt}/4 cảm biến trên dây 1-Wire · ${pullupOn ? "Có điện trở kéo lên 4,7 kΩ" : "Không có pull-up ngoài (cần INPUT_PULLUP hoặc sẽ mất presence)"}.`;
            inspectorBodyEl.appendChild(hint);
          } else if (selInst.type === "ws2812") {
            const ledCnt = Math.max(1, Math.min(64, Math.round(Number(store.getInstancePropValue(selInst, "count")) || 8)));
            const peakMa = ledCnt * 60;
            const hint = document.createElement("div");
            hint.className = "inspector-hint";
            hint.textContent = `${ledCnt} LED · Dòng tối đa ${peakMa} mA trên rail 5V (60 mA/LED khi trắng sáng tối đa).`;
            inspectorBodyEl.appendChild(hint);
          } else if (selInst.type === "max7219") {
            const modCnt = Math.max(1, Math.min(4, Math.round(Number(store.getInstancePropValue(selInst, "count")) || 1)));
            const peakMa = modCnt * 330;
            const hint = document.createElement("div");
            hint.className = "inspector-hint";
            hint.textContent = `${modCnt} module FC-16 (${modCnt * 64} LED) · Dòng đỉnh ~${peakMa} mA trên 5V (ISET 10 kΩ).`;
            inspectorBodyEl.appendChild(hint);
          }
        }

        // Pins section
        const instNodeId = store.isMultiMode?.() ? selInst.node || store.getActiveNodeId() : "main";
        const instNs = store.isMultiMode?.() ? store.getNodeState(instNodeId) : null;
        const prof = instNs?.profile || store.profile;
        if (store.isMultiMode?.() && inspectorSubEl) {
          const nodeTag = selInst.node ? `Node ${selInst.node}` : "Chưa gắn board";
          inspectorSubEl.textContent = `${nodeTag} • ${selInst.slot || "Chưa nối đủ chân"}`;
        }
        const signalPins = (part?.pins || []).filter(
          (p) => !p.power && !p.probe && !p.ext_pin && !p.visual_only && !p.link && !store.isExternalBusPin?.(p)
        );
        if (signalPins.length > 0) {
          const pinHdr = document.createElement("div");
          pinHdr.className = "inspector-section-title";
          pinHdr.textContent = "Chân kết nối";
          inspectorBodyEl.appendChild(pinHdr);

          const instIssues = ((instNs ? instNs.issues : store.issues) || []).filter(
            (i) => (selInst.slot && i.slot === selInst.slot) || i.inst === selInst.id
          );
          const validPinNames = new Set((prof?.pins || []).map((p) => p.name));

          const appendSignalPinSelect = (pinDef) => {
            const curPin = store.getInstancePinValue(selInst, pinDef.role) || "";
            const extGroups = store.getEligibleExtPinsForPart
              ? store.getEligibleExtPinsForPart(part, pinDef, instNodeId)
              : [];
            const validExtSet = new Set();
            for (const grp of extGroups) {
              for (const ep of grp.pins) validExtSet.add(ep.value.toUpperCase());
            }
            const curIsExt = Boolean(curPin && store.isExtPinName?.(curPin));
            const curIsValid =
              !curPin ||
              !prof ||
              (curIsExt ? validExtSet.has(curPin.toUpperCase()) : validPinNames.has(curPin));
            const pinHasErr =
              !curIsValid ||
              instIssues.some(
                (i) =>
                  i.level === "error" &&
                  (!i.role || i.role === pinDef.role || (part?.shape === "spi" && pinDef.bus && i.code === "spi_bus_mismatch"))
              );

            const sel = document.createElement("select");
            sel.className = `wiring-select${pinHasErr ? " has-error is-error" : ""}`;
            sel.dataset.inspectorPin = pinDef.role;

            const noneOpt = document.createElement("option");
            noneOpt.value = "";
            noneOpt.textContent = prof ? "-- Chưa nối --" : "(Đặt board trước)";
            sel.appendChild(noneOpt);

            if (curPin && prof && !curIsValid) {
              const badOpt = document.createElement("option");
              badOpt.value = curPin;
              badOpt.textContent = curIsExt
                ? `⚠ ${curPin} (thiếu module mở rộng)`
                : `⚠ ${curPin} (không có trên board)`;
              badOpt.selected = true;
              sel.appendChild(badOpt);
            }

            if (prof) {
              const eligible = wiringEditor?._pinsForNeed ? wiringEditor._pinsForNeed(pinDef.need) : prof.pins || [];
              const isCanPart = part?.type === "can_xcvr" || part?.key === "can";
              const isSpiPart = part?.shape === "spi";
              const formatPinOptText = (p) => {
                if (isSpiPart && typeof store.formatPinFunction === "function") {
                  const fnTxt = store.formatPinFunction(instNodeId, p.name, null, "spi");
                  return p.onboard ? `${fnTxt} (trên board có ${p.onboard})` : fnTxt;
                }
                const base = p.label || p.name;
                const canTags = isCanPart && store.getCanPinLabels ? store.getCanPinLabels(prof, p.name, pinDef.role) : [];
                const canStr = canTags.length > 0 ? ` (${canTags.join(", ")})` : "";
                return p.onboard ? `${base}${canStr} (trên board có ${p.onboard})` : `${base}${canStr}`;
              };
              if (extGroups.length > 0) {
                const mcuGroup = document.createElement("optgroup");
                mcuGroup.label = "Chân MCU";
                for (const p of eligible) {
                  const o = document.createElement("option");
                  o.value = p.name;
                  o.textContent = formatPinOptText(p);
                  if (p.onboard) o.dataset.onboard = p.onboard;
                  if (p.name === curPin) o.selected = true;
                  mcuGroup.appendChild(o);
                }
                sel.appendChild(mcuGroup);
                for (const grp of extGroups) {
                  const og = document.createElement("optgroup");
                  og.label = grp.label;
                  og.dataset.extPrefix = grp.prefix;
                  for (const ep of grp.pins) {
                    const o = document.createElement("option");
                    o.value = ep.value;
                    o.textContent = ep.label;
                    if (ep.value.toUpperCase() === curPin.toUpperCase()) o.selected = true;
                    og.appendChild(o);
                  }
                  sel.appendChild(og);
                }
              } else {
                for (const p of eligible) {
                  const o = document.createElement("option");
                  o.value = p.name;
                  o.textContent = formatPinOptText(p);
                  if (p.onboard) o.dataset.onboard = p.onboard;
                  if (p.name === curPin) o.selected = true;
                  sel.appendChild(o);
                }
              }
            }
            sel.disabled = !prof;
            sel.addEventListener("change", () => {
              store.setInstancePin(selInst.id, pinDef.role, sel.value);
            });
            inspectorBodyEl.appendChild(makeField(pinDef.label || pinDef.role, sel));
            if (curPin && !curIsExt && prof) {
              const curPinObj = (prof.pins || []).find((x) => x.name === curPin);
              if (curPinObj?.onboard) {
                const obBadge = document.createElement("div");
                obBadge.className = "inspector-onboard-badge";
                obBadge.dataset.onboardPin = curPinObj.name;
                obBadge.dataset.onboard = curPinObj.onboard;
                obBadge.textContent = `📌 ${curPinObj.name}: trên board có ${curPinObj.onboard}`;
                inspectorBodyEl.appendChild(obBadge);
              }
            }
          };

          // STM32 I2C bus selector
          if (part?.shape === "i2c" && prof?.i2c_buses && Object.keys(prof.i2c_buses).length > 0) {
            const busSel = document.createElement("select");
            busSel.className = "wiring-select";
            const emptyOpt = document.createElement("option");
            emptyOpt.value = "";
            emptyOpt.textContent = "-- Chọn bus I2C --";
            busSel.appendChild(emptyOpt);
            const curBus = (instNs ? instNs.vhal?.wiring?.i2c?.bus : store.vhal?.wiring?.i2c?.bus) || "";
            for (const [bName, bInfo] of Object.entries(prof.i2c_buses)) {
              const o = document.createElement("option");
              o.value = bName;
              o.textContent = Array.isArray(bInfo)
                ? `${bName} (SCL=${bInfo[0]}, SDA=${bInfo[1]})`
                : `${bName} (SDA=${bInfo.sda}, SCL=${bInfo.scl})`;
              if (bName === curBus) o.selected = true;
              busSel.appendChild(o);
            }
            busSel.addEventListener("change", () => {
              if (busSel.value) store.setI2cBus(busSel.value, selInst.id, instNodeId);
            });
            inspectorBodyEl.appendChild(makeField("Bus I2C", busSel));

            // Optional non-bus MCU signal pins on I2C modules (e.g. MCP23017 INTA/INTB, §34.2)
            for (const pinDef of signalPins.filter((p) => !p.bus)) {
              appendSignalPinSelect(pinDef);
            }
          } else if (part?.shape === "spi" && prof?.spis && Object.keys(prof.spis).length > 1) {
            const spiBusSel = document.createElement("select");
            spiBusSel.className = "wiring-select";
            spiBusSel.dataset.inspectorSpiBus = selInst.id;
            const curSpi = store.getSpiPinsFromWiring(instNs ? instNs.vhal?.wiring : store.vhal?.wiring, prof);
            const curSpiBus = curSpi.bus || "";
            const emptyOpt = document.createElement("option");
            emptyOpt.value = "";
            emptyOpt.textContent = "-- Tự suy từ chân --";
            spiBusSel.appendChild(emptyOpt);
            for (const [bName, bCfg] of Object.entries(prof.spis)) {
              const o = document.createElement("option");
              o.value = bName;
              const s0 = bCfg?.sck?.[0] || "ma trận";
              const m0 = bCfg?.mosi?.[0] || "";
              o.textContent = m0 ? `${bName} (SCK=${s0}, MOSI=${m0})` : `${bName} (ma trận GPIO)`;
              if (bName === curSpiBus) o.selected = true;
              spiBusSel.appendChild(o);
            }
            spiBusSel.addEventListener("change", () => {
              if (spiBusSel.value) store.setSpiBus(spiBusSel.value, selInst.id, instNodeId);
            });
            inspectorBodyEl.appendChild(makeField("Bus SPI", spiBusSel));
            for (const pinDef of signalPins) {
              appendSignalPinSelect(pinDef);
            }
          } else {
            for (const pinDef of signalPins) {
              appendSignalPinSelect(pinDef);
            }
          }

          if (selInst.type === "servo" && store.getServoUsageCounts) {
            const su = store.getServoUsageCounts(instNodeId);
            if (su.hasPca || su.pca > 0) {
              const scEl = document.createElement("div");
              scEl.className = "inspector-hint";
              scEl.dataset.servoCounter = "1";
              scEl.textContent = `Bộ đếm servo: ${su.mcu}/2 chân MCU · ${su.pca}/16 kênh PCA9685`;
              inspectorBodyEl.appendChild(scEl);
            }
          }

          if (part?.ext_prefix) {
            const extHint = document.createElement("div");
            extHint.className = "inspector-hint";
            extHint.textContent =
              part.ext_prefix === "MCP"
                ? "16 chân mở rộng GPA0–GPB7: click chốt trên sơ đồ hoặc chọn trong nhóm MCP23017 (MCP0) của LED/nút/cảm biến số."
                : "16 kênh PWM CH0–CH15: click chốt trên sơ đồ hoặc chọn trong nhóm PCA9685 (PCA0) của Servo/LED. Nối V+ để cấp nguồn servo.";
            inspectorBodyEl.appendChild(extHint);
          }

          // Inline error alerts
          const errs = instIssues.filter((i) => i.level === "error");
          if (errs.length > 0) {
            const errBox = document.createElement("div");
            errBox.className = "inspector-errors";
            errBox.textContent = errs.map((e) => `⚠ ${e.message}`).join("\n");
            inspectorBodyEl.appendChild(errBox);
          }
        }

        // Phase H1 (§26.2): Meaningful power wire selectors (VCC / GND) in right Inspector
        const powerPins = (part?.pins || []).filter((p) => p.power);
        if (powerPins.length > 0 && prof) {
          const pwrHdr = document.createElement("div");
          pwrHdr.className = "inspector-section-title";
          pwrHdr.textContent = "Dây nguồn";
          inspectorBodyEl.appendChild(pwrHdr);
          const POWER_RAIL_HEX = { "3V3": "#ef4444", "5V": "#f97316", GND: "#1e293b" };
          for (const pp of powerPins) {
            const existing = (store.scene.wires || []).find(
              (w) => w.inst === selInst.id && w.role === pp.role && w.to
            );
            const sel = document.createElement("select");
            sel.className = "wiring-select";
            sel.dataset.inspectorPowerPin = pp.role;
            const optNone = document.createElement("option");
            optNone.value = "";
            optNone.textContent = "-- Chưa nối (giả định) --";
            sel.appendChild(optNone);
            const railsOpts =
              Array.isArray(pp.rails) && pp.rails.length > 0
                ? pp.rails
                : pp.role === "gnd"
                ? ["GND"]
                : ["3V3", "5V", "GND"];
            for (const rail of railsOpts) {
              const o = document.createElement("option");
              o.value = rail;
              o.textContent = rail;
              if (existing?.to === rail) o.selected = true;
              sel.appendChild(o);
            }
            sel.addEventListener("change", () => {
              if (!sel.value) {
                store.removePowerWire(selInst.id, pp.role);
              } else {
                store.setWire(selInst.id, pp.role, {
                  to: sel.value,
                  color: POWER_RAIL_HEX[sel.value] || "#f97316",
                });
                const pMsg =
                  pp.role === "vcc" || sel.value !== "GND"
                    ? `${selInst.name || part?.name || selInst.id} ăn ${sel.value} của ${instNodeId}`
                    : `${selInst.name || part?.name || selInst.id} nối GND của ${instNodeId}`;
                if (statusDetail) statusDetail.textContent = pMsg;
                scene3d?.showToast?.(pMsg, "info");
              }
              if (selInst.type === "mcp3008" && (pp.role === "vref" || pp.role === "vcc")) {
                const nextVref = store.getMcp3008VrefMv?.(instNodeId) || 3300;
                board.setMcp3008Vref?.(nextVref, { clampAndSend: true });
              }
            });
            inspectorBodyEl.appendChild(makeField(pp.label || pp.role.toUpperCase(), sel));
          }
        }

        // Phase H1 (§26.6): Electrical section ("Điện") listing message, why, fix (including info)
        const elecItems = store.getElectricalItemsForInstance ? store.getElectricalItemsForInstance(selInst) : [];
        const eNode = store.getElectricalNode ? store.getElectricalNode(instNodeId) : null;
        let supplyInfo = null;
        if (selInst.slot && Array.isArray(eNode?.rails)) {
          for (const rl of eNode.rails) {
            const pMatch = (rl.parts || []).find((p) => p.slot === selInst.slot);
            if (pMatch) {
              supplyInfo = { rail: rl.rail, part: pMatch };
              break;
            }
          }
        }
        if (supplyInfo || elecItems.length > 0) {
          const eSec = document.createElement("div");
          eSec.id = "inspector-electrical-section";
          eSec.className = "inspector-electrical-section";
          const eHdr = document.createElement("div");
          eHdr.className = "inspector-section-title";
          eHdr.textContent = "Điện";
          eSec.appendChild(eHdr);

          if (supplyInfo) {
            const chip = document.createElement("div");
            chip.className = "elec-supply-chip";
            const maOn = supplyInfo.part.ma?.on ?? supplyInfo.part.ma?.idle ?? 0;
            const maPeak = supplyInfo.part.ma?.peak ?? maOn;
            chip.textContent = `Đường nguồn: ${supplyInfo.rail} · ${formatNumVi(maOn)} mA${maPeak > maOn ? ` (đỉnh ${formatNumVi(maPeak)} mA)` : ""}${supplyInfo.part.assumed ? " · giả định" : ""}`;
            eSec.appendChild(chip);
          }

          const lvMap = { error: "Lỗi", danger: "Nguy hiểm", warning: "Cảnh báo", info: "Thông tin" };
          for (const it of elecItems) {
            const card = document.createElement("div");
            card.className = `elec-item-card is-${it.level || "info"}`;
            card.dataset.elecCode = it.code || "";
            card.dataset.elecLevel = it.level || "info";
            const head = document.createElement("div");
            head.className = "elec-item-head";
            const tag = document.createElement("span");
            tag.className = `elec-level-tag is-${it.level || "info"}`;
            tag.textContent = lvMap[it.level] || it.level;
            const msg = document.createElement("span");
            msg.textContent = it.message || "";
            head.append(tag, msg);
            card.appendChild(head);
            if (it.why) {
              const w = document.createElement("div");
              w.className = "elec-item-why";
              w.textContent = `Vì sao: ${it.why}`;
              card.appendChild(w);
            }
            if (it.fix) {
              const fx = document.createElement("div");
              fx.className = "elec-item-fix";
              fx.textContent = `Cách sửa: ${it.fix}`;
              card.appendChild(fx);
            }
            eSec.appendChild(card);
          }
          inspectorBodyEl.appendChild(eSec);
        }

        // Actions
        const acts = document.createElement("div");
        acts.className = "inspector-actions";
        const mkBtn = (txt, fn, cls = "btn btn-xs") => {
          const b = document.createElement("button");
          b.type = "button";
          b.className = cls;
          b.textContent = txt;
          b.addEventListener("click", fn);
          return b;
        };
        if (prof) {
          const autoInspBtn = mkBtn("⚡ Tự nối tín hiệu", () =>
            wiringEditor?._autoWireDraft?.(store.getInstance(selInst.id) || selInst, part)
          );
          autoInspBtn.dataset.inspectorAction = "autowire";
          acts.append(
            mkBtn("🔌 Nối dây", () => scene3d?.highlightInstanceWiring(selInst.id), "btn btn-xs btn-primary"),
            autoInspBtn
          );
        }
        acts.append(
          mkBtn("↻ Xoay 90°", () => store.rotateInstance(selInst.id, 90)),
          mkBtn("⧉ Nhân bản", () => store.duplicateInstance(selInst.id))
        );
        if (selInst.attach) {
          acts.append(
            mkBtn("📌 Gỡ", () => {
              const wp = scene3d?.getWorldTablePos({ kind: "inst", instId: selInst.id });
              store.detachFromMount({ kind: "inst", instId: selInst.id }, wp);
            })
          );
        }
        acts.append(mkBtn("Xóa", () => store.removeInstance(selInst.id), "btn btn-xs btn-danger"));
        inspectorBodyEl.appendChild(acts);

        // Live controls reparented from VirtualBoard (§22.4)
        attachLiveWidgetToInspector(selInst, part, { preserveIfSame: preserveLiveWidget });
        return;
      }

      // 3. Object / Material / Visual Inspector (§22.4 + F4)
      if (selObj) {
        restoreInspectorLiveWidget();
        const isVisual = selObj.prim?.type === "visual";
        if (inspectorTitleEl) inspectorTitleEl.textContent = selObj.name || selObj.id;
        if (inspectorSubEl) {
          inspectorSubEl.textContent = isVisual
            ? "Chỉ hình (chưa mô phỏng)"
            : selObj.prim
            ? `Vật liệu • ${selObj.prim.type}`
            : `Vật thể • ${selObj.model || "3D"}`;
        }

        const nameInp = document.createElement("input");
        nameInp.type = "text";
        nameInp.className = "wiring-name-input";
        nameInp.value = selObj.name || "";
        nameInp.addEventListener("change", () => store.renameObject(selObj.id, nameInp.value));
        inspectorBodyEl.appendChild(makeField("Tên vật thể", nameInp));

        if (selObj.prim && !isVisual) {
          const p = selObj.prim;
          const sz = Array.isArray(p.size) ? p.size : [100, 100];
          const numInput = (val, onCommit, min = 2, max = 1000) => {
            const inp = document.createElement("input");
            inp.type = "number";
            inp.className = "wiring-name-input";
            inp.min = String(min);
            inp.max = String(max);
            inp.value = String(val);
            inp.addEventListener("change", () => {
              const n = Number(inp.value);
              if (Number.isFinite(n) && n >= min) onCommit(n);
            });
            return inp;
          };

          if (p.type === "panel") {
            inspectorBodyEl.appendChild(
              makeField("Rộng (mm)", numInput(sz[0] || 200, (v) => store.updateObjectPrim(selObj.id, { size: [v, sz[1] || 150] })))
            );
            inspectorBodyEl.appendChild(
              makeField("Dài (mm)", numInput(sz[1] || 150, (v) => store.updateObjectPrim(selObj.id, { size: [sz[0] || 200, v] })))
            );
            inspectorBodyEl.appendChild(
              makeField("Độ dày (mm)", numInput(p.thick || 5, (v) => store.updateObjectPrim(selObj.id, { thick: v }), 1, 100))
            );
          } else if (p.type === "block" || p.type === "bar") {
            inspectorBodyEl.appendChild(
              makeField("Rộng X (mm)", numInput(sz[0] || 40, (v) => store.updateObjectPrim(selObj.id, { size: [v, sz[1] || 40, sz[2] || 40] })))
            );
            inspectorBodyEl.appendChild(
              makeField("Cao Y (mm)", numInput(sz[1] || 40, (v) => store.updateObjectPrim(selObj.id, { size: [sz[0] || 40, v, sz[2] || 40] })))
            );
            inspectorBodyEl.appendChild(
              makeField("Sâu Z (mm)", numInput(sz[2] || 40, (v) => store.updateObjectPrim(selObj.id, { size: [sz[0] || 40, sz[1] || 40, v] })))
            );
          }

          const matSel = document.createElement("select");
          matSel.className = "wiring-select";
          [
            { value: "foam", label: "Fomex trắng" },
            { value: "acrylic", label: "Mica trong" },
            { value: "wood", label: "Gỗ ép" },
            { value: "plastic", label: "Nhựa mờ" },
            { value: "metal", label: "Nhôm / kim loại" },
          ].forEach((m) => {
            const o = document.createElement("option");
            o.value = m.value;
            o.textContent = m.label;
            if ((p.material || "foam") === m.value) o.selected = true;
            matSel.appendChild(o);
          });
          matSel.addEventListener("change", () => store.updateObjectPrim(selObj.id, { material: matSel.value }));
          inspectorBodyEl.appendChild(makeField("Vật liệu", matSel));

          const colInp = document.createElement("input");
          colInp.type = "color";
          colInp.className = "inspector-color-input";
          colInp.value = p.color || "#f6f7f9";
          colInp.addEventListener("change", () => store.updateObjectPrim(selObj.id, { color: colInp.value }));
          inspectorBodyEl.appendChild(makeField("Màu sắc", colInp));

          const curTilt = Number(selObj.tilt) || 0;
          const tiltBtn = document.createElement("button");
          tiltBtn.type = "button";
          tiltBtn.className = "btn btn-xs";
          tiltBtn.textContent = curTilt === 90 ? "⬓ Đặt nằm (0°)" : "⬒ Dựng đứng (90°)";
          tiltBtn.addEventListener("click", () => store.setObjectTilt(selObj.id, curTilt === 90 ? 0 : 90));
          inspectorBodyEl.appendChild(tiltBtn);
        }

        // Attach to Servo Horn selector if any servo exists
        const servos = (store.scene?.instances || []).filter((i) => i.type === "servo");
        if (servos.length > 0 && !selObj.attach) {
          const hornSel = document.createElement("select");
          hornSel.className = "wiring-select";
          const ph = document.createElement("option");
          ph.value = "";
          ph.textContent = "-- Gắn vào trục servo --";
          hornSel.appendChild(ph);
          for (const srv of servos) {
            const o = document.createElement("option");
            o.value = srv.id;
            o.textContent = `${srv.name} (${srv.id})`;
            hornSel.appendChild(o);
          }
          hornSel.addEventListener("change", () => {
            if (hornSel.value) store.attachObjectToHorn(selObj.id, hornSel.value);
          });
          inspectorBodyEl.appendChild(makeField("Gắn trục servo", hornSel));
        }

        const acts = document.createElement("div");
        acts.className = "inspector-actions";
        const mkBtn = (txt, fn, cls = "btn btn-xs") => {
          const b = document.createElement("button");
          b.type = "button";
          b.className = cls;
          b.textContent = txt;
          b.addEventListener("click", fn);
          return b;
        };
        if (selObj.attach) {
          acts.append(
            mkBtn("📌 Gỡ", () => {
              const wp = scene3d?.getWorldTablePos({ kind: "object", objId: selObj.id });
              store.detachFromMount({ kind: "object", objId: selObj.id }, wp);
            })
          );
        }
        acts.append(
          mkBtn("↻ Xoay 90°", () => store.rotateObject(selObj.id, 90)),
          mkBtn("⧉ Nhân bản", () => store.duplicateObject(selObj.id)),
          mkBtn("Xóa", () => store.removeObject(selObj.id, (t) => scene3d?.getWorldTablePos(t)), "btn btn-xs btn-danger")
        );
        inspectorBodyEl.appendChild(acts);
      }
    }

    function handleStudioSceneAction(action, detail = {}) {
      if (action === "openCode") {
        if (detail.nodeId && store?.isMultiMode?.()) {
          openNodeCodeFolder(detail.nodeId, { expand: true });
        } else {
          openDockTab("code", { expand: true });
        }
        codeEditor?.focus?.();
      } else if (action === "openWiring") {
        if (detail.nodeId && store?.isMultiMode?.()) store.setActiveNode(detail.nodeId);
        openDockTab("wiring", { expand: true });
      } else if (action === "openConfig") {
        if (detail.nodeId) configController?.syncSelectedNode?.(detail.nodeId);
        if (detail.nodeId && store?.isMultiMode?.()) store.setActiveNode(detail.nodeId);
        openToolPanel("config");
      } else if (action === "runNode" && detail.nodeId) {
        runNode(detail.nodeId);
      } else if (action === "stopNode" && detail.nodeId) {
        stopNode(detail.nodeId);
      } else if (action === "renameNode" && detail.nodeId) {
        const curName = getNodeDisplayName(detail.nodeId);
        const nextName = window.prompt(`Đổi tên board (${detail.nodeId}):`, curName);
        if (nextName && nextName.trim()) {
          store?.renameNode(detail.nodeId, nextName.trim());
        }
      } else if (action === "toggleRun") {
        if (currentFwState === "running") stopFirmware();
        else runFirmware();
      } else if ((action === "switchBoardFramework" || action === "switchEsp32Lang") && detail.nextBoardId) {
        switchBoardFramework(detail.nextBoardId, detail.nodeId || null);
      } else if (action === "boardInfo") {
        openBoardInfoModal(detail.boardId || selectedBoardId);
      } else if (action === "removeBoard") {
        removeActiveBoard(detail.nodeId || null);
      } else if (action === "suppressNextInspectorOpen") {
        suppressNextInspectorAutoOpen = true;
      } else if (action === "openInspector") {
        suppressNextInspectorAutoOpen = false;
        renderStudioInspector({ forceOpen: true });
      } else if (action === "releaseInspectorLive") {
        restoreInspectorLiveWidget();
      } else if (action === "actionHint") {
        setStageActionHint(typeof detail === "string" ? detail : detail?.text || "");
      } else if (action === "statusMessage" && typeof detail === "string") {
        if (statusDetail) statusDetail.textContent = detail;
      }
    }

    /* ---------- Real Drag-and-Drop from Left Palette onto 3D / 2D Canvas (§22.4) ---------- */
    function commitPaletteDrop(spec, dropRes) {
      if (!spec || !store || !dropRes?.inside) return;
      const pos = Array.isArray(dropRes.pos) ? dropRes.pos : null;
      if (spec.kind === "board") {
        placeSimulatedBoard(spec.boardId, {
          pos,
          surface: dropRes.surface,
          mount: dropRes.mount,
        });
        return;
      }
      if (spec.kind === "part") {
        const created = store.addInstance(spec.partType, { pos });
        if (!created) {
          scene3d?.showToast?.("Đã đạt số lượng tối đa cho linh kiện này.", "error");
          return;
        }
        const target = { kind: "inst", instId: created.id };
        if (dropRes.mount) {
          store.attachToMount(target, dropRes.mount.objId, dropRes.mount.mountName);
        } else if (dropRes.surface) {
          store.attachToSurface(target, dropRes.surface.objId, {
            at: dropRes.surface.at,
            normal: dropRes.surface.normal,
            spin: dropRes.surface.spin || 0,
          });
        }
        return;
      }
      let addedObj = null;
      if (spec.kind === "prim") {
        addedObj = store.addPrimObject(spec.prim, { name: spec.name, pos: pos || undefined });
      } else if (spec.kind === "object") {
        addedObj = store.addObject(spec.model, { name: spec.name, pos: pos || undefined });
      } else if (spec.kind === "visual" && spec.visualDef) {
        addedObj = store.addPrimObject(
          { type: "visual", ref: spec.visualDef.ref, label: spec.visualDef.name, size: spec.visualDef.size },
          { name: spec.visualDef.name, pos: pos || undefined }
        );
      }
      if (addedObj) {
        const target = { kind: "object", objId: addedObj.id };
        if (dropRes.horn) {
          store.attachObjectToHorn(addedObj.id, dropRes.horn.instId);
        } else if (dropRes.mount) {
          store.attachToMount(target, dropRes.mount.objId, dropRes.mount.mountName);
        } else if (dropRes.surface) {
          store.attachToSurface(target, dropRes.surface.objId, {
            at: dropRes.surface.at,
            normal: dropRes.surface.normal,
            spin: dropRes.surface.spin || 0,
          });
        }
      }
    }

    function startPaletteDrag(spec, startEvent) {
      if (!spec || !startEvent) return;
      if (activePaletteDrag) activePaletteDrag.cancel();

      const showGhost = (x, y) => {
        if (!paletteDragGhostEl) return;
        const rawLabel = spec.label || spec.name || spec.partType || spec.boardId || "Linh kiện";
        paletteDragGhostEl.textContent = String(rawLabel).split("(")[0].trim() || rawLabel;
        paletteDragGhostEl.style.left = `${x + 14}px`;
        paletteDragGhostEl.style.top = `${y + 14}px`;
        paletteDragGhostEl.hidden = false;
      };

      const cleanup = () => {
        window.removeEventListener("pointermove", onMove);
        window.removeEventListener("pointerup", onUp);
        window.removeEventListener("pointercancel", onCancel);
        window.removeEventListener("keydown", onKeyDown, true);
        if (paletteDragGhostEl) paletteDragGhostEl.hidden = true;
        document.body.classList.remove("is-palette-dragging");
        setStageActionHint("");
        activePaletteDrag = null;
      };

      const onMove = (ev) => {
        showGhost(ev.clientX, ev.clientY);
        scene3d?.updateExternalDrag?.(ev.clientX, ev.clientY);
      };

      const onKeyDown = (ev) => {
        if (ev.key === "Escape") {
          ev.preventDefault();
          ev.stopPropagation();
          scene3d?.endExternalDrag?.(false);
          cleanup();
        }
      };

      const onCancel = () => {
        scene3d?.endExternalDrag?.(false);
        cleanup();
      };

      const onUp = (ev) => {
        let dropRes = scene3d?.endExternalDrag?.(true) || null;
        // Fallback for 2D workbench mode drop
        if ((!dropRes || !dropRes.inside) && workbench2dEl && !workbench2dEl.hidden) {
          const rect = workbench2dEl.getBoundingClientRect();
          if (
            ev.clientX >= rect.left &&
            ev.clientX <= rect.right &&
            ev.clientY >= rect.top &&
            ev.clientY <= rect.bottom
          ) {
            const nx = Math.round(((ev.clientX - rect.left) / Math.max(1, rect.width) - 0.5) * 320);
            const ny = Math.round(((ev.clientY - rect.top) / Math.max(1, rect.height) - 0.5) * 220);
            dropRes = { inside: true, pos: [nx, ny], surface: null, mount: null, horn: null, spec };
          }
        }
        cleanup();
        if (dropRes?.inside) {
          commitPaletteDrop(spec, dropRes);
        }
      };

      document.body.classList.add("is-palette-dragging");
      setStageActionHint("Kéo thả lên bàn để đặt · Giữ Shift bám lưới 5 mm · Esc để hủy");
      scene3d?.beginExternalDrag?.(spec);
      showGhost(startEvent.clientX, startEvent.clientY);
      scene3d?.updateExternalDrag?.(startEvent.clientX, startEvent.clientY);

      activePaletteDrag = { cancel: onCancel };
      window.addEventListener("pointermove", onMove);
      window.addEventListener("pointerup", onUp);
      window.addEventListener("pointercancel", onCancel);
      window.addEventListener("keydown", onKeyDown, true);
    }

    /* ---------- Wire Studio Topbar, Palette Search, Inspector & Dock Events ---------- */
    if (btnProjectNew) {
      btnProjectNew.addEventListener("click", () => {
        closeAllStudioMenus();
        resetToEmptyStudio({ confirm: true });
      });
    }
    if (btnProjectSave) {
      btnProjectSave.addEventListener("click", () => {
        closeAllStudioMenus();
        saveCurrentProjectExplicit();
      });
    }
    if (btnOpenRecent) {
      btnOpenRecent.addEventListener("click", () => openRecentProject());
    }
    if (btnOpenMenu && openMenuDropdown) {
      btnOpenMenu.addEventListener("click", (e) => {
        e.stopPropagation();
        const willOpen = openMenuDropdown.hidden;
        closeAllStudioMenus();
        openMenuDropdown.hidden = !willOpen;
        btnOpenMenu.setAttribute("aria-expanded", String(willOpen));
        btnOpenMenu.closest(".studio-topbar")?.classList.toggle("has-open-menu", willOpen);
      });
    }
    if (btnSamplesMenu && samplesMenuDropdown) {
      btnSamplesMenu.addEventListener("click", (e) => {
        e.stopPropagation();
        const willOpen = samplesMenuDropdown.hidden;
        closeAllStudioMenus();
        if (willOpen) renderSamplesMenu();
        samplesMenuDropdown.hidden = !willOpen;
        btnSamplesMenu.setAttribute("aria-expanded", String(willOpen));
        btnSamplesMenu.closest(".studio-topbar")?.classList.toggle("has-open-menu", willOpen);
      });
    }
    if (btnToolsMenu && toolsMenuDropdown) {
      btnToolsMenu.addEventListener("click", (e) => {
        e.stopPropagation();
        const willOpen = toolsMenuDropdown.hidden;
        closeAllStudioMenus();
        if (willOpen) updateToolsIndicatorsAndStatusBar();
        toolsMenuDropdown.hidden = !willOpen;
        btnToolsMenu.setAttribute("aria-expanded", String(willOpen));
        btnToolsMenu.closest(".studio-topbar")?.classList.toggle("has-open-menu", willOpen);
      });
    }
    if (btnStageActions && stageActionsDropdown) {
      btnStageActions.addEventListener("click", (e) => {
        e.stopPropagation();
        const willOpen = stageActionsDropdown.hidden;
        closeAllStudioMenus();
        stageActionsDropdown.hidden = !willOpen;
        btnStageActions.setAttribute("aria-expanded", String(willOpen));
        btnStageActions.closest(".studio-stage-bar")?.classList.toggle("has-open-menu", willOpen);
      });
    }
    if (btnCodeFileMore && codeFileMoreDropdown) {
      btnCodeFileMore.addEventListener("click", (e) => {
        e.stopPropagation();
        const willOpen = codeFileMoreDropdown.hidden;
        closeAllStudioMenus();
        codeFileMoreDropdown.hidden = !willOpen;
        btnCodeFileMore.setAttribute("aria-expanded", String(willOpen));
      });
    }
    if (btnOpenCode) {
      btnOpenCode.addEventListener("click", () => {
        closeAllStudioMenus();
        if (rightDrawerOpen && rightDrawerTab === "code") {
          closeRightDrawer();
        } else {
          openRightDrawer("code");
          codeEditor?.focus?.();
        }
      });
    }
    if (btnThemeToggle) {
      btnThemeToggle.addEventListener("click", () => toggleTheme());
    }
    if (btnSidebarToggle) {
      btnSidebarToggle.addEventListener("click", () => setPaletteCollapsed(!paletteCollapsed, { persist: true }));
    }
    if (btnPaletteCollapse) {
      btnPaletteCollapse.addEventListener("click", () => setPaletteCollapsed(true, { persist: true }));
    }
    if (btnPaletteExpand) {
      btnPaletteExpand.addEventListener("click", () => setPaletteCollapsed(false, { persist: true }));
    }
    if (paletteCollapsedRail) {
      paletteCollapsedRail.querySelectorAll("[data-rail-expand]").forEach((btn) => {
        btn.addEventListener("click", () => {
          setPaletteCollapsed(false, { persist: true });
          if (btn.dataset.railExpand === "search") {
            setTimeout(() => paletteSearchInput?.focus?.(), 60);
          }
        });
      });
    }
    if (btnStageFit) {
      btnStageFit.addEventListener("click", () => {
        if (workbench2d && workbench2d.active && workbench2dEl && !workbench2dEl.hidden) {
          workbench2d.fitToContent();
          workbench2d.render();
        } else {
          scene3d?.fitToContent?.();
        }
      });
    }
    if (btnRightDrawerToggle) {
      btnRightDrawerToggle.addEventListener("click", () => {
        if (rightDrawerOpen) closeRightDrawer();
        else openRightDrawer(rightDrawerTab || "inspector");
      });
    }
    if (btnRightDrawerMaximize) {
      btnRightDrawerMaximize.addEventListener("click", () => setRightDrawerMaximized(!rightDrawerMaximized));
    }
    if (btnRightDrawerClose) {
      btnRightDrawerClose.addEventListener("click", () => closeRightDrawer());
    }
    if (rightTabInspector) {
      rightTabInspector.addEventListener("click", () => openRightDrawer("inspector"));
    }
    if (rightTabCode) {
      rightTabCode.addEventListener("click", () => openRightDrawer("code"));
    }
    if (rightTabSerial) {
      rightTabSerial.addEventListener("click", () => openRightDrawer("serial"));
    }
    if (rightDrawerResizerEl && studioRightDrawerEl) {
      rightDrawerResizerEl.addEventListener("pointerdown", (e) => {
        if (rightDrawerMaximized) return;
        e.preventDefault();
        const startX = e.clientX;
        const startW = studioRightDrawerEl.getBoundingClientRect().width || rightDrawerWidth;
        studioRightDrawerEl.classList.add("is-resizing");
        const onMove = (mv) => {
          const dx = startX - mv.clientX;
          setRightDrawerWidth(startW + dx, { persist: false });
        };
        const onUp = () => {
          window.removeEventListener("pointermove", onMove);
          window.removeEventListener("pointerup", onUp);
          window.removeEventListener("pointercancel", onUp);
          studioRightDrawerEl.classList.remove("is-resizing");
          setRightDrawerWidth(rightDrawerWidth, { persist: true });
        };
        window.addEventListener("pointermove", onMove);
        window.addEventListener("pointerup", onUp);
        window.addEventListener("pointercancel", onUp);
      });
    }
    if (btnToolPin) {
      btnToolPin.addEventListener("click", () => togglePinTool(activeToolTab));
    }
    if (sbWarningsBtn) {
      sbWarningsBtn.addEventListener("click", () => {
        if (warningPrimaryTarget === "avr") {
          openRightDrawer("code");
          setCompilerLogCollapsed(false);
        } else {
          openToolPanel(warningPrimaryTarget || "power");
        }
      });
    }
    if (btnToggleCompilerLog) {
      btnToggleCompilerLog.addEventListener("click", () => setCompilerLogCollapsed(!compilerLogCollapsed));
    }
    if (codeFileSelectEl) {
      codeFileSelectEl.addEventListener("change", () => {
        const val = codeFileSelectEl.value;
        if (val && projectFiles.has(val)) openProjectFile(val);
      });
    }
    if (btnTreeAddFile && btnNewFile) {
      btnTreeAddFile.addEventListener("click", () => btnNewFile.click());
    }
    if (btnCodeSetMain) {
      btnCodeSetMain.addEventListener("click", () => {
        closeAllStudioMenus();
        if (!activeFilePath || !projectFiles.has(activeFilePath)) return;
        mainFilePath = activeFilePath;
        renderFileTree();
        schedulePersistProject();
      });
    }
    if (btnCodeRenameFile) {
      btnCodeRenameFile.addEventListener("click", () => {
        closeAllStudioMenus();
        if (!activeFilePath || !projectFiles.has(activeFilePath)) return;
        const p = activeFilePath;
        const next = window.prompt("Tên đường dẫn mới cho file:", p);
        if (!next) return;
        const clean = window.VhalProject ? window.VhalProject.normalizeRelPath(next) : next.trim();
        if (clean === p) return;
        if (window.VhalProject && !window.VhalProject.validatePath(clean)) {
          window.alert("Đường dẫn không hợp lệ.");
          return;
        }
        if (projectFiles.has(clean)) {
          window.alert("File đã tồn tại.");
          return;
        }
        const content = codeEditor.value;
        projectFiles.delete(p);
        projectFiles.set(clean, content);
        openTabs = openTabs.map((t) => (t === p ? clean : t));
        activeFilePath = clean;
        if (mainFilePath === p) mainFilePath = clean;
        isCustomProject = true;
        renderFileTree();
        renderEditorTabs();
        schedulePersistProject();
      });
    }
    if (btnCodeDeleteFile) {
      btnCodeDeleteFile.addEventListener("click", () => {
        closeAllStudioMenus();
        if (!activeFilePath || !projectFiles.has(activeFilePath)) return;
        const p = activeFilePath;
        if (projectFiles.size <= 1) {
          window.alert("Dự án cần có ít nhất 1 file.");
          return;
        }
        if (!window.confirm(`Xóa file '${p}'?`)) return;
        projectFiles.delete(p);
        openTabs = openTabs.filter((t) => t !== p);
        const remaining = Array.from(projectFiles.keys()).sort();
        if (mainFilePath === p) mainFilePath = remaining[0];
        openProjectFile(openTabs[0] || remaining[0]);
        isCustomProject = true;
        renderFileTree();
        renderEditorTabs();
        schedulePersistProject();
      });
    }
    document.addEventListener("click", (e) => {
      if (!e.target.closest?.(".studio-dropdown-wrap")) {
        closeAllStudioMenus();
      }
    });
    window.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        closeAllStudioMenus();
        setStageActionHint("");
      } else if ((e.ctrlKey || e.metaKey) && String(e.key || "").toLowerCase() === "s") {
        e.preventDefault();
        saveCurrentProjectExplicit();
      }
    });

    if (paletteSearchInput && wiringEditor) {
      paletteSearchInput.addEventListener("input", () => {
        wiringEditor.setSearchQuery(paletteSearchInput.value);
      });
    }
    if (btnInspectorClose) {
      btnInspectorClose.addEventListener("click", () => {
        restoreInspectorLiveWidget();
        store?.selectInstance(null);
        store?.selectObject(null);
        store?.selectBoard(false);
        store?.selectLink?.(null);
        lastInspectorSelectionKey = "";
        if (studioInspectorEl) studioInspectorEl.hidden = true;
        closeRightDrawer({ persist: false });
      });
    }
    if (btnDockToggle) {
      btnDockToggle.addEventListener("click", () => {
        if (toolDrawerOpen) closeToolPanel();
        else setDockExpanded(false);
      });
    }
    if (studioDockTabsEl) {
      studioDockTabsEl.querySelectorAll(".studio-dock-tab").forEach((btn) => {
        btn.addEventListener("click", () => {
          closeAllStudioMenus();
          openDockTab(btn.dataset.dockTab, { expand: true });
        });
      });
    }
    if (btnFeasibilityReport) {
      btnFeasibilityReport.addEventListener("click", () => closeAllStudioMenus());
    }
    if (btnDemo) {
      btnDemo.addEventListener("click", () => closeAllStudioMenus());
    }
    if (btnWiringClear) {
      btnWiringClear.addEventListener("click", () => closeAllStudioMenus());
    }
    if (btnWiringReset) {
      btnWiringReset.addEventListener("click", () => closeAllStudioMenus());
    }

    // Restore persisted U1a layout preferences (theme, palette collapse, right drawer width, pinned tools)
    (() => {
      applyTheme(document.documentElement.dataset.theme || "dark", { persist: false });
      try {
        if (window.localStorage.getItem(STORAGE_KEY_PALETTE_COLLAPSED) === "1") {
          setPaletteCollapsed(true, { persist: false });
        } else {
          setPaletteCollapsed(false, { persist: false });
        }
        const savedW = Number(window.localStorage.getItem(STORAGE_KEY_RIGHT_WIDTH));
        if (Number.isFinite(savedW) && savedW >= 300) {
          setRightDrawerWidth(savedW, { persist: false });
        } else {
          setRightDrawerWidth(360, { persist: false });
        }
        const rawPinned = window.localStorage.getItem(STORAGE_KEY_PINNED_TOOLS);
        if (rawPinned) {
          const arr = JSON.parse(rawPinned);
          if (Array.isArray(arr)) {
            pinnedTools = arr.filter((k) => Boolean(TOOL_META[k]));
          }
        }
      } catch (_e) {
        // ignore storage errors
      }
      renderPinnedToolsBar();
      syncDockLegacyState();
      updateBuildTimeDisplay(null);
      updateToolsIndicatorsAndStatusBar();
    })();

    // Phase H1 (§26.6): Feasibility report modal buttons & keyboard Escape
    if (btnFeasibilityReport) {
      btnFeasibilityReport.addEventListener("click", () => openFeasibilityReport());
    }
    if (btnPowerOpenReport) {
      btnPowerOpenReport.addEventListener("click", () => openFeasibilityReport());
    }
    if (btnReportExportMd) {
      btnReportExportMd.addEventListener("click", () => exportFeasibilityMarkdown());
    }
    if (btnReportPrint) {
      btnReportPrint.addEventListener("click", () => printFeasibilityReport());
    }
    if (btnReportClose) {
      btnReportClose.addEventListener("click", () => closeFeasibilityReport());
    }
    if (feasibilityModal) {
      feasibilityModal.addEventListener("click", (e) => {
        if (e.target === feasibilityModal) closeFeasibilityReport();
      });
    }
    window.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        if (feasibilityModal && !feasibilityModal.hidden) closeFeasibilityReport();
        if (wifiConfigModal && !wifiConfigModal.hidden) closeWifiConfigModal();
      }
    });

    // Phase G4a/G4b (§27.5 & §28.5): Wi-Fi Config modal & Network/MQTT tab listeners
    if (btnWifiConfig) btnWifiConfig.addEventListener("click", () => openWifiConfigModal());
    if (btnMenuWifiConfig) btnMenuWifiConfig.addEventListener("click", () => openWifiConfigModal());
    if (btnNetWifiConfig) btnNetWifiConfig.addEventListener("click", () => openWifiConfigModal());
    if (btnWifiClose) btnWifiClose.addEventListener("click", () => closeWifiConfigModal());
    if (btnWifiCancel) btnWifiCancel.addEventListener("click", () => closeWifiConfigModal());
    if (btnWifiAddAp) {
      btnWifiAddAp.addEventListener("click", () => {
        if (wifiModalAps.length >= 4) return;
        wifiModalAps.push({ ssid: "", password: "", channel: 1, internet: false });
        renderWifiApRows();
      });
    }
    if (btnWifiSave) btnWifiSave.addEventListener("click", () => saveWifiConfigFromModal());
    if (wifiConfigModal) {
      wifiConfigModal.addEventListener("click", (e) => {
        if (e.target === wifiConfigModal) closeWifiConfigModal();
      });
    }
    if (mqttFilterTopicInput) {
      mqttFilterTopicInput.addEventListener("input", () => {
        mqttFilterTopic = mqttFilterTopicInput.value || "";
        renderNetworkTab();
      });
    }
    if (btnMqttClear) {
      btnMqttClear.addEventListener("click", () => {
        mqttLogItems.length = 0;
        renderNetworkTab();
      });
    }
    if (mqttPublishForm) {
      mqttPublishForm.addEventListener("submit", (e) => {
        e.preventDefault();
        const topic = String(mqttPubTopicInput?.value || "").trim();
        const payload = String(mqttPubPayloadInput?.value ?? "");
        const retain = Boolean(mqttPubRetainChk?.checked);
        if (!topic) {
          scene3d?.showToast?.("Nhập topic MQTT trước khi gửi.", "warning");
          return;
        }
        const sent = publishMqttMessage(topic, payload, retain);
        if (!sent) {
          scene3d?.showToast?.("Chưa kết nối WebSocket tới bridge.", "error");
        }
      });
    }

    // =========================================================================
    // Phase U1b (§30.3 & §30.4): Newbie UX — Palette Tabs, Command Palette (Ctrl+K),
    // Code-to-Wiring Sync + Pin #defines, Sample Gallery, 4-Step Tour, Run Hints,
    // Smart Part Info Code Insertion
    // =========================================================================
    const STORAGE_KEY_TOUR_SEEN = "vhal_tour_seen";
    const STORAGE_KEY_CODE_SYNC = "vhal_code_sync_enabled";

    const paletteTabsEl = document.getElementById("palette-tabs");
    const btnCommandPalette = document.getElementById("btn-command-palette");
    const cmdPaletteModal = document.getElementById("command-palette-modal");
    const cmdPaletteInput = document.getElementById("cmd-palette-input");
    const cmdPaletteList = document.getElementById("cmd-palette-list");
    const cmdPaletteCount = document.getElementById("cmd-palette-count");

    const chkCodeSync = document.getElementById("chk-code-sync");
    const codeSyncPanel = document.getElementById("code-sync-panel");
    const btnInsertPinDefines = document.getElementById("btn-insert-pin-defines");
    const pinDefinesModal = document.getElementById("pin-defines-modal");
    const pinDefinesPreview = document.getElementById("pin-defines-preview");
    const pinDefinesStyleEl = document.getElementById("pin-defines-style");
    const btnPinDefinesConfirm = document.getElementById("btn-pin-defines-confirm");
    const btnPinDefinesCancel = document.getElementById("btn-pin-defines-cancel");
    const btnClosePinDefines = document.getElementById("btn-close-pin-defines");

    const btnEmptyTrySample = document.getElementById("btn-empty-try-sample");
    const btnEmptyBuildOwn = document.getElementById("btn-empty-build-own");
    const sampleGalleryModal = document.getElementById("sample-gallery-modal");
    const sampleGalleryGrid = document.getElementById("sample-gallery-grid");
    const btnCloseSampleGallery = document.getElementById("btn-close-sample-gallery");

    const btnMenuTour = document.getElementById("btn-menu-tour");
    const tourHighlightEl = document.getElementById("tour-highlight");
    const tourPopoverEl = document.getElementById("tour-popover");
    const tourStepBadgeEl = document.getElementById("tour-step-badge");
    const tourTitleEl = document.getElementById("tour-title");
    const tourBodyEl = document.getElementById("tour-body");
    const btnTourSkip = document.getElementById("btn-tour-skip");
    const btnTourPrev = document.getElementById("btn-tour-prev");
    const btnTourNext = document.getElementById("btn-tour-next");

    const runTryHintEl = document.getElementById("run-try-hint");
    const runTryHintTextEl = document.getElementById("run-try-hint-text");
    const btnCloseRunTryHint = document.getElementById("btn-close-run-try-hint");
    const serialEmptyHintEl = document.getElementById("serial-empty-hint");

    const normSearch = (s) =>
      typeof window.VhalNormalizeSearch === "function"
        ? window.VhalNormalizeSearch(s)
        : String(s || "")
            .normalize("NFD")
            .replace(/[\u0300-\u036f]/g, "")
            .replace(/[đĐ]/g, "d")
            .toLowerCase();

    // ---- Helper: Insert code into active editor WITH browser undo support ----
    const codeUndoSnapshots = [];
    function insertCodeIntoEditorWithUndo(snippet, { atTop = false } = {}) {
      if (!codeEditor || !snippet) return false;
      const clean = String(snippet).replace(/\r\n/g, "\n");
      const before = codeEditor.value;
      codeUndoSnapshots.push({ path: activeFilePath, content: before });
      if (codeUndoSnapshots.length > 30) codeUndoSnapshots.shift();

      openRightDrawer("code");
      codeEditor.focus();
      const insertPos = atTop ? 0 : codeEditor.selectionStart ?? before.length;
      const toInsert = atTop
        ? (clean.endsWith("\n") ? clean + "\n" : clean + "\n\n")
        : (insertPos > 0 && before[insertPos - 1] !== "\n" ? "\n" : "") + clean + (clean.endsWith("\n") ? "" : "\n");

      codeEditor.setSelectionRange(insertPos, insertPos);
      let appliedViaExec = false;
      try {
        appliedViaExec = document.execCommand("insertText", false, toInsert);
      } catch (_err) {
        appliedViaExec = false;
      }
      if (!appliedViaExec || codeEditor.value === before) {
        codeEditor.value = before.slice(0, insertPos) + toInsert + before.slice(insertPos);
        const nextPos = insertPos + toInsert.length;
        codeEditor.setSelectionRange(nextPos, nextPos);
      }
      isEditorDirty = true;
      updateLineNumbers();
      updateCursorMeta();
      syncActiveFileFromEditor();
      scheduleCodePinSync();
      return true;
    }

    // ---- U1b #8: Part Info "Chèn vào code" button ----
    if (btnPartInfoInsertCode) {
      btnPartInfoInsertCode.addEventListener("click", () => {
        if (!activePartInfoSnippetContext?.snippet) return;
        const ctx = activePartInfoSnippetContext;
        insertCodeIntoEditorWithUndo(ctx.snippet, { atTop: false });
        closePartInfoModal();
        if (statusDetail) statusDetail.textContent = `Đã chèn đoạn code mẫu ${ctx.partTitle} vào trình soạn thảo`;
      });
    }

    // ---- U1b #1: Palette Tabs (Hay dùng · Tất cả · Vật liệu) ----
    function setPaletteTab(tab) {
      const next = ["popular", "all", "material"].includes(tab) ? tab : "all";
      if (paletteTabsEl) {
        paletteTabsEl.querySelectorAll(".palette-tab").forEach((b) => {
          const isAct = b.dataset.paletteTab === next;
          b.classList.toggle("active", isAct);
          b.setAttribute("aria-selected", String(isAct));
        });
      }
      wiringEditor?.setActiveTab?.(next);
    }
    if (paletteTabsEl) {
      paletteTabsEl.querySelectorAll(".palette-tab").forEach((btn) => {
        btn.addEventListener("click", () => {
          if (paletteSearchInput && paletteSearchInput.value) {
            paletteSearchInput.value = "";
            wiringEditor?.setSearchQuery?.("");
          }
          setPaletteTab(btn.dataset.paletteTab);
        });
      });
    }

    // ---- U1b #3: Command Palette (Ctrl+K / Cmd+K / 🔍) ----
    let cmdPaletteItems = [];
    let cmdPaletteActiveIdx = 0;

    function buildCommandPaletteEntries() {
      const entries = [];
      const groupLabels = store?.getGroups ? store.getGroups() : {};

      // 1. Simulated Parts
      const partsList = store?.getParts ? store.getParts() : [];
      for (const p of partsList) {
        const title = p.title || p.name || p.type;
        const grp = store?.getPartGroup ? store.getPartGroup(p) : p.group || "";
        const grpName = groupLabels[grp] || p.category || "Linh kiện";
        entries.push({
          kind: "part",
          badge: "Linh kiện",
          title,
          sub: `${grpName} · Đặt lên bàn`,
          searchText: [title, p.name, p.type, p.key, grpName, ...(Array.isArray(p.tags) ? p.tags : [])].join(" "),
          run: () => {
            if (!hasActiveBoard && boards.length > 0) {
              const defB = boards.find((b) => b.id === "esp32_arduino") || boards[0];
              placeSimulatedBoard(defB.id, { pos: [0, 0] });
            }
            const added = store?.addInstance?.(p.type);
            if (!added && statusDetail) {
              statusDetail.textContent = `Không thể thêm ${title} (đã đạt tối đa ${p.max || 1})`;
            } else if (added) {
              if (workbench2d && workbench2d.active) {
                workbench2d.fitToContent();
                workbench2d.render();
              } else {
                scene3d?.fitToContent?.();
              }
            }
          },
        });
      }

      // 2. Boards (grouped keywords & family label, §36.6 & §37.5)
      for (const b of boards) {
        const famLabel = getBoardFamilyGroupLabel(b);
        const model = String(b.layout?.model || "");
        const chip = getBoardChipKey(b);
        const fw = getBoardFrameworkKey(b);
        const idName = `${b.id || ""} ${b.name || ""} ${model} ${chip}`.toLowerCase();
        const extraKeys = [];
        if (b.family === "esp32") {
          extraKeys.push("wifi", "devkit");
          if (fw === "arduino") extraKeys.push("arduino", "cpp", "ino");
          else if (fw === "idf") extraKeys.push("esp-idf", "idf", "freertos");
          if (chip === "esp32s3" || model === "esp32s3_devkitc") {
            extraKeys.push("s3", "esp32s3", "esp32-s3", "devkitc", "devkitc-1", "xtensa", "lx7", "ws2812", "rgb");
          } else if (chip === "esp32c3" || model === "esp32c3_devkitm") {
            extraKeys.push("c3", "esp32c3", "esp32-c3", "riscv", "risc-v", "devkitm", "devkitm-1", "ws2812", "rgb");
          } else {
            extraKeys.push("devkitc", "xtensa", "lx6");
          }
        } else if (String(b.family || "").toLowerCase() === "avr") {
          extraKeys.push("avr", "arduino", "5v", "16mhz", "ino", "cpp");
          if (idName.includes("uno") || model === "arduino_uno") {
            extraKeys.push("uno", "uno r3", "328p", "atmega328p");
          } else if (idName.includes("nano") || model === "arduino_nano") {
            extraKeys.push("nano", "nano v3", "328p", "atmega328p");
          } else if (idName.includes("mega") || idName.includes("2560") || model === "arduino_mega") {
            extraKeys.push("mega", "mega2560", "2560", "atmega2560");
          }
        } else if (String(b.family || "").toLowerCase() === "rp2") {
          extraKeys.push("rp2", "pico", "raspberry", "rpi", "gp25", "3.3v");
          if (fw === "arduino") extraKeys.push("arduino", "arduino-pico", "cpp", "ino");
          else if (fw === "pico_sdk") extraKeys.push("pico sdk", "pico-sdk", "sdk", "c");
          if (chip === "rp2350" || model === "pico2" || idName.includes("pico2")) {
            extraKeys.push("pico2", "pico 2", "rp2350", "rp2350a", "cortex-m33", "150mhz");
          } else {
            extraKeys.push("rp2040", "cortex-m0+", "133mhz", "125mhz");
          }
        } else if (String(b.family || "").startsWith("stm32")) {
          const famLow = String(b.family || "").toLowerCase();
          extraKeys.push("stm32", "hal");
          if (famLow === "stm32g0") extraKeys.push("g0", "stm32g0", "cortex-m0+", "64mhz", "mb1360");
          if (famLow === "stm32g4") extraKeys.push("g4", "stm32g4", "cortex-m4", "170mhz", "mb1367", "fdcan");
          if (famLow === "stm32h7") extraKeys.push("h7", "stm32h7", "cortex-m7", "480mhz", "mb1364", "fdcan", "16bit");
          if (famLow === "stm32h5") extraKeys.push("h5", "stm32h5", "cortex-m33", "250mhz", "mb1404", "fdcan");
        }
        if (b.uarts && typeof b.uarts === "object" && Object.keys(b.uarts).some((k) => /^lpuart/i.test(k))) {
          extraKeys.push("lpuart");
        }
        if (b.cans && typeof b.cans === "object" && Object.keys(b.cans).some((k) => /^fdcan/i.test(k))) {
          extraKeys.push("fdcan", "can");
        }
        if (idName.includes("nucleo")) extraKeys.push("nucleo");
        if (model === "nucleo64") extraKeys.push("nucleo", "nucleo64");
        if (model === "nucleo144") extraKeys.push("nucleo", "nucleo144", "nucleo-144", "zio");
        if (model === "stm32f4_discovery" || idName.includes("disc")) extraKeys.push("discovery", "disc1", "f407");
        if (idName.includes("f401")) extraKeys.push("f401", "stm32f401");
        if (idName.includes("f407")) extraKeys.push("f407", "stm32f407", "discovery", "disc1");
        if (idName.includes("f411")) extraKeys.push("f411", "stm32f411");
        if (idName.includes("f446")) extraKeys.push("f446", "stm32f446");
        if (idName.includes("l476")) extraKeys.push("l476", "stm32l476");
        if (idName.includes("f103") || idName.includes("bluepill")) extraKeys.push("f103", "bluepill");
        if (idName.includes("g071")) extraKeys.push("g0", "g071", "stm32g0", "stm32g071");
        if (idName.includes("g431")) extraKeys.push("g4", "g431", "stm32g4", "stm32g431");
        if (idName.includes("g474")) extraKeys.push("g4", "g474", "stm32g4", "stm32g474");
        if (idName.includes("h743")) extraKeys.push("h7", "h743", "stm32h7", "stm32h743");
        if (idName.includes("h563")) extraKeys.push("h5", "h563", "stm32h5", "stm32h563");
        entries.push({
          kind: "board",
          badge: famLabel,
          title: b.name || b.id,
          sub: `${famLabel} · ${b.id} · Đặt vi điều khiển`,
          searchText: [b.name, b.id, b.family, chip, fw, famLabel, model, "board", "vi dieu khien", "mcu", ...extraKeys].join(" "),
          run: () => placeSimulatedBoard(b.id, { pos: [0, 0] }),
        });
      }

      // 3. Core Commands
      const cmds = [
        { title: "Chạy mô phỏng (Run)", sub: "Ctrl+Enter", keys: "chay run build bien dich", run: () => runFirmware() },
        { title: "Dừng mô phỏng (Stop)", sub: "Dừng firmware đang chạy", keys: "dung stop", run: () => stopFirmware() },
        { title: "Mở Code Editor", sub: "Ngăn phải · Code", keys: "code editor viet ma nguon", run: () => openRightDrawer("code") },
        { title: "Mở Serial Monitor", sub: "Ngăn phải · Serial UART", keys: "serial uart monitor console", run: () => openRightDrawer("serial") },
        { title: "Mở Thuộc tính (Inspector)", sub: "Ngăn phải · Thuộc tính", keys: "thuoc tinh inspector", run: () => openRightDrawer("inspector") },
        { title: "Chuyển sang góc nhìn 2D", sub: "Mặt bàn 2D", keys: "2d mat ban so do", run: () => applyWorkbenchMode("2d", { persist: true }) },
        { title: "Chuyển sang góc nhìn 3D", sub: "Mặt bàn 3D WebGL", keys: "3d webgl", run: () => applyWorkbenchMode("3d", { persist: true }) },
        {
          title: "Căn vừa khung (Fit View)",
          sub: "Hiển thị toàn bộ mạch",
          keys: "vua khung fit zoom",
          run: () => {
            if (workbench2d && workbench2d.active && workbench2dEl && !workbench2dEl.hidden) {
              workbench2d.fitToContent();
              workbench2d.render();
            } else {
              scene3d?.fitToContent?.();
            }
          },
        },
        {
          title: "Đổi nền sáng / tối",
          sub: "Light / Dark theme",
          keys: "nen sang toi theme light dark",
          run: () => applyTheme((document.documentElement.dataset.theme || "dark") === "dark" ? "light" : "dark", { persist: true }),
        },
        {
          title: "Bật / tắt Nối theo code",
          sub: "Tự gợi ý nối dây từ hằng chân trong code",
          keys: "noi theo code sync pin",
          run: () => {
            if (chkCodeSync) {
              chkCodeSync.checked = !chkCodeSync.checked;
              setCodeSyncEnabled(chkCodeSync.checked);
            }
          },
        },
        {
          title: "Chèn #define chân vào code",
          sub: "Tạo #define từ dây đang nối trên bàn",
          keys: "chen define chan code pin",
          run: () => openPinDefinesModal(),
        },
        { title: "Mở công cụ Nguồn & dòng điện", sub: "Công cụ · Nguồn", keys: "nguon power dong dien", run: () => openToolPanel("power") },
        { title: "Cấu hình chân/clock", sub: "Công cụ · Cấu hình kiểu CubeMX", keys: "cau hinh pinout clock cubemx chan ngoai vi config", run: () => openToolPanel("config") },
        { title: "Mở công cụ Bus (I2C / CAN / ESP-NOW)", sub: "Công cụ · Bus", keys: "bus i2c can espnow", run: () => openToolPanel("bus") },
        { title: "Mở công cụ Mạng Wi-Fi & MQTT", sub: "Công cụ · Mạng", keys: "mang wifi mqtt network", run: () => openToolPanel("network") },
        { title: "Mở bảng Đấu dây tổng", sub: "Công cụ · Đấu dây", keys: "dau day wiring table vhal", run: () => openToolPanel("wiring") },
        { title: "Mở Bảng mạch ảo", sub: "Công cụ · Bảng mạch", keys: "bang mach virtual board", run: () => openToolPanel("board") },
        { title: "Báo cáo khả thi", sub: "Kiểm tra điện & tương thích", keys: "bao cao kha thi feasibility", run: () => openFeasibilityReport() },
        { title: "Thư viện dự án mẫu", sub: "Chọn dự án mẫu có sẵn", keys: "mau sample example du an", run: () => openSampleGalleryModal() },
        { title: "Hướng dẫn nhanh (4 bước)", sub: "Xem lại hướng dẫn làm quen", keys: "huong dan tour newbie", run: () => startOnboardingTour(true) },
      ];
      for (const c of cmds) {
        entries.push({
          kind: "cmd",
          badge: "Lệnh",
          title: c.title,
          sub: c.sub,
          searchText: `${c.title} ${c.sub} ${c.keys}`,
          run: c.run,
        });
      }

      // 4. Examples
      for (const ex of allExamples) {
        entries.push({
          kind: "example",
          badge: "Mẫu",
          title: ex.name,
          sub: ex.multi ? "Nhiều board" : `Board: ${ex.board || "generic"}`,
          searchText: `${ex.name} ${ex.board || ""} mau sample example`,
          run: () => openSampleExample(ex),
        });
      }

      return entries;
    }

    function renderCommandPaletteList() {
      if (!cmdPaletteList || !cmdPaletteInput) return;
      const qNorm = normSearch(cmdPaletteInput.value).trim();
      const tokens = qNorm ? qNorm.split(/\s+/).filter(Boolean) : [];
      const all = buildCommandPaletteEntries();
      const filtered = tokens.length === 0
        ? all.slice(0, 24)
        : all
            .filter((item) => {
              const hay = normSearch(item.searchText);
              return tokens.every((t) => hay.includes(t));
            })
            .slice(0, 30);

      cmdPaletteItems = filtered;
      if (cmdPaletteActiveIdx >= cmdPaletteItems.length) cmdPaletteActiveIdx = 0;
      if (cmdPaletteActiveIdx < 0) cmdPaletteActiveIdx = 0;

      if (cmdPaletteCount) {
        cmdPaletteCount.textContent = `${filtered.length} kết quả`;
      }

      cmdPaletteList.textContent = "";
      if (filtered.length === 0) {
        const empty = document.createElement("div");
        empty.className = "cmd-palette-empty";
        empty.textContent = `Không tìm thấy kết quả cho "${cmdPaletteInput.value.trim()}".`;
        cmdPaletteList.appendChild(empty);
        return;
      }

      filtered.forEach((item, idx) => {
        const row = document.createElement("button");
        row.type = "button";
        row.className = `cmd-palette-item${idx === cmdPaletteActiveIdx ? " is-active" : ""}`;
        row.setAttribute("role", "option");
        row.setAttribute("aria-selected", String(idx === cmdPaletteActiveIdx));
        row.dataset.cmdIdx = String(idx);
        row.dataset.cmdKind = item.kind;

        const left = document.createElement("div");
        left.className = "cmd-palette-item-main";
        const t = document.createElement("span");
        t.className = "cmd-palette-item-title";
        t.textContent = item.title;
        const s = document.createElement("span");
        s.className = "cmd-palette-item-sub";
        s.textContent = item.sub;
        left.append(t, s);

        const bdg = document.createElement("span");
        bdg.className = `cmd-palette-badge is-${item.kind}`;
        bdg.textContent = item.badge;

        row.append(left, bdg);
        row.addEventListener("mouseenter", () => {
          cmdPaletteActiveIdx = idx;
          cmdPaletteList.querySelectorAll(".cmd-palette-item").forEach((el, i) => {
            el.classList.toggle("is-active", i === idx);
            el.setAttribute("aria-selected", String(i === idx));
          });
        });
        row.addEventListener("click", () => executeCommandPaletteItem(idx));
        cmdPaletteList.appendChild(row);
      });
    }

    function executeCommandPaletteItem(idx) {
      const item = cmdPaletteItems[idx];
      if (!item) return;
      closeCommandPalette();
      try {
        item.run();
      } catch (_err) {
        // ignore
      }
    }

    function openCommandPalette() {
      if (!cmdPaletteModal || !cmdPaletteInput) return;
      closeAllStudioMenus();
      cmdPaletteModal.hidden = false;
      cmdPaletteInput.value = "";
      cmdPaletteActiveIdx = 0;
      renderCommandPaletteList();
      requestAnimationFrame(() => cmdPaletteInput.focus());
    }

    function closeCommandPalette() {
      if (cmdPaletteModal) cmdPaletteModal.hidden = true;
    }

    if (btnCommandPalette) {
      btnCommandPalette.addEventListener("click", () => openCommandPalette());
    }
    if (cmdPaletteModal) {
      cmdPaletteModal.addEventListener("click", (e) => {
        if (e.target === cmdPaletteModal) closeCommandPalette();
      });
    }
    if (cmdPaletteInput) {
      cmdPaletteInput.addEventListener("input", () => {
        cmdPaletteActiveIdx = 0;
        renderCommandPaletteList();
      });
      cmdPaletteInput.addEventListener("keydown", (e) => {
        if (e.key === "ArrowDown") {
          e.preventDefault();
          if (cmdPaletteItems.length > 0) {
            cmdPaletteActiveIdx = (cmdPaletteActiveIdx + 1) % cmdPaletteItems.length;
            renderCommandPaletteList();
            cmdPaletteList?.querySelector(".cmd-palette-item.is-active")?.scrollIntoView?.({ block: "nearest" });
          }
        } else if (e.key === "ArrowUp") {
          e.preventDefault();
          if (cmdPaletteItems.length > 0) {
            cmdPaletteActiveIdx = (cmdPaletteActiveIdx - 1 + cmdPaletteItems.length) % cmdPaletteItems.length;
            renderCommandPaletteList();
            cmdPaletteList?.querySelector(".cmd-palette-item.is-active")?.scrollIntoView?.({ block: "nearest" });
          }
        } else if (e.key === "Enter") {
          e.preventDefault();
          executeCommandPaletteItem(cmdPaletteActiveIdx);
        } else if (e.key === "Escape") {
          e.preventDefault();
          closeCommandPalette();
        }
      });
    }

    window.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && !e.altKey && String(e.key || "").toLowerCase() === "k") {
        e.preventDefault();
        if (cmdPaletteModal && !cmdPaletteModal.hidden) closeCommandPalette();
        else openCommandPalette();
      } else if (e.key === "Escape") {
        if (cmdPaletteModal && !cmdPaletteModal.hidden) closeCommandPalette();
        if (pinDefinesModal && !pinDefinesModal.hidden) closePinDefinesModal();
        if (sampleGalleryModal && !sampleGalleryModal.hidden) closeSampleGalleryModal();
      }
    });

    // ---- U1b #5: "Nối theo code" + "Chèn #define chân vào code" ----
    let codeSyncEnabled = false;
    let codeSyncTimer = null;
    let lastCodeSyncState = { suggestions: [], mismatches: [], constants: [], unresolved: [] };
    let pendingPinDefinesSnippet = "";

    function setCodeSyncEnabled(enabled, { persist = true } = {}) {
      codeSyncEnabled = Boolean(enabled);
      if (chkCodeSync) chkCodeSync.checked = codeSyncEnabled;
      if (persist) {
        try {
          window.localStorage.setItem(STORAGE_KEY_CODE_SYNC, codeSyncEnabled ? "1" : "0");
        } catch (_e) {}
      }
      if (!codeSyncEnabled) {
        if (codeSyncTimer) clearTimeout(codeSyncTimer);
        if (codeSyncPanel) codeSyncPanel.hidden = true;
        lastCodeSyncState = { suggestions: [], mismatches: [], constants: [], unresolved: [] };
      } else {
        runCodePinSync();
      }
    }

    function scheduleCodePinSync() {
      if (!codeSyncEnabled || !hasActiveBoard) return;
      if (codeSyncTimer) clearTimeout(codeSyncTimer);
      codeSyncTimer = setTimeout(() => {
        codeSyncTimer = null;
        runCodePinSync();
      }, 420);
    }

    function buildSyncFilesPayload() {
      const filesArr = store?.isMultiMode?.() ? getExportProjectFilesArray() : getProjectFilesArray();
      const map = {};
      for (const f of filesArr) {
        if (f && f.path) map[f.path] = f.content;
      }
      if (!store?.isMultiMode?.() && store) {
        if (typeof store.serializeVhalJson === "function") {
          map["vhal.json"] = store.serializeVhalJson();
        } else if (store.vhal) {
          map["vhal.json"] = JSON.stringify(store.vhal, null, 2) + "\n";
        }
        if (typeof store.serializeSceneJson === "function") {
          map["scene.json"] = store.serializeSceneJson();
        } else if (store.scene) {
          map["scene.json"] = JSON.stringify(store.scene, null, 2) + "\n";
        }
      }
      return map;
    }

    async function runCodePinSync() {
      if (!codeSyncEnabled || !hasActiveBoard || isFileProtocol || demoSim.active) return null;
      const activeNid = store?.isMultiMode?.() ? store.getActiveNodeId() : "main";
      try {
        const res = await fetch("/api/project/code_pins", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ files: buildSyncFilesPayload(), node: activeNid }),
        });
        if (!res.ok) return null;
        const data = await res.json();
        const constants = Array.isArray(data.constants) ? data.constants : [];
        const unresolved = Array.isArray(data.unresolved) ? data.unresolved : [];

        const suggestions = [];
        const mismatches = [];
        const nodeInsts = (store?.scene?.instances || []).filter((inst) =>
          !store.isMultiMode?.() || (inst.node || store.getFirstNodeId?.()) === activeNid
        );

        for (const c of constants) {
          if (!c?.guess?.type || !c.pin) continue;
          const gType = c.guess.type;
          const gRole = c.guess.role || "pin";
          const matching = nodeInsts.filter((i) => i.type === gType);
          if (matching.length === 0) continue;

          // Check if any matching instance is already wired to this exact pin -> already synced
          const alreadySame = matching.find((i) => String(store.getInstancePinValue?.(i, gRole) || "").toUpperCase() === String(c.pin).toUpperCase());
          if (alreadySame) continue;

          // Check unwired instances of this type
          const unwired = matching.filter((i) => !store.getInstancePinValue?.(i, gRole));
          if (unwired.length === 1 && matching.length === 1) {
            const inst = unwired[0];
            const pDef = store.getPartDef?.(inst.type);
            const pinDef = (pDef?.pins || []).find((p) => p.role === gRole);
            suggestions.push({
              constName: c.name,
              pin: c.pin,
              instId: inst.id,
              instName: inst.name || pDef?.title || inst.type,
              role: gRole,
              roleLabel: pinDef?.label || gRole.toUpperCase(),
              nodeId: activeNid,
            });
          } else {
            // Wired to a different pin -> NEVER auto-overwrite; report mismatch clearly
            for (const inst of matching) {
              const curPin = String(store.getInstancePinValue?.(inst, gRole) || "").trim();
              if (curPin && curPin.toUpperCase() !== String(c.pin).toUpperCase()) {
                const pDef = store.getPartDef?.(inst.type);
                const pinDef = (pDef?.pins || []).find((p) => p.role === gRole);
                mismatches.push({
                  constName: c.name,
                  codePin: c.pin,
                  wiredPin: curPin,
                  instId: inst.id,
                  instName: inst.name || pDef?.title || inst.type,
                  role: gRole,
                  roleLabel: pinDef?.label || gRole.toUpperCase(),
                  nodeId: activeNid,
                });
              }
            }
          }
        }

        lastCodeSyncState = { suggestions, mismatches, constants, unresolved };
        renderCodeSyncPanel();
        return lastCodeSyncState;
      } catch (_err) {
        return null;
      }
    }

    function applyCodeSyncItem(item) {
      if (!item || !store) return false;
      store.setInstancePin(item.instId, item.role, item.pin, item.nodeId);
      if (statusDetail) {
        statusDetail.textContent = `Đã nối ${item.instName} (${item.roleLabel}) → ${item.pin} theo code`;
      }
      runCodePinSync();
      return true;
    }

    function applyAllCodeSyncSuggestions() {
      const list = [...(lastCodeSyncState.suggestions || [])];
      if (list.length === 0) return 0;
      for (const s of list) {
        store?.setInstancePin?.(s.instId, s.role, s.pin, s.nodeId);
      }
      if (statusDetail) {
        statusDetail.textContent = `Đã áp dụng ${list.length} gợi ý nối dây từ code (Ctrl+Z để hoàn tác)`;
      }
      runCodePinSync();
      return list.length;
    }

    function renderCodeSyncPanel() {
      if (!codeSyncPanel) return;
      const { suggestions, mismatches } = lastCodeSyncState;
      if (!codeSyncEnabled || (suggestions.length === 0 && mismatches.length === 0)) {
        codeSyncPanel.hidden = true;
        codeSyncPanel.textContent = "";
        return;
      }
      codeSyncPanel.textContent = "";

      const head = document.createElement("div");
      head.className = "code-sync-head";
      const title = document.createElement("span");
      title.className = "code-sync-title";
      title.textContent = "Nối theo code";
      const headActs = document.createElement("div");
      headActs.className = "code-sync-head-acts";
      if (suggestions.length > 0) {
        const btnAll = document.createElement("button");
        btnAll.id = "btn-code-sync-apply-all";
        btnAll.type = "button";
        btnAll.className = "btn btn-xs btn-primary";
        btnAll.textContent = suggestions.length > 1 ? `Áp dụng tất cả (${suggestions.length})` : "Áp dụng";
        btnAll.addEventListener("click", () => applyAllCodeSyncSuggestions());
        headActs.appendChild(btnAll);
      }
      const btnClose = document.createElement("button");
      btnClose.type = "button";
      btnClose.className = "btn-icon-only code-sync-close";
      btnClose.textContent = "×";
      btnClose.title = "Ẩn tạm thông báo";
      btnClose.addEventListener("click", () => {
        codeSyncPanel.hidden = true;
      });
      headActs.appendChild(btnClose);
      head.append(title, headActs);
      codeSyncPanel.appendChild(head);

      const listEl = document.createElement("div");
      listEl.className = "code-sync-list";
      for (const s of suggestions) {
        const row = document.createElement("div");
        row.className = "code-sync-row is-suggestion";
        row.dataset.syncInst = s.instId;
        row.dataset.syncPin = s.pin;
        const txt = document.createElement("span");
        txt.className = "code-sync-msg";
        txt.textContent = `${s.constName} = ${s.pin} → nối ${s.roleLabel} của ${s.instName}?`;
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn btn-xs btn-primary";
        btn.dataset.codeSyncApply = `${s.instId}:${s.role}:${s.pin}`;
        btn.textContent = "Áp dụng";
        btn.addEventListener("click", () => applyCodeSyncItem(s));
        row.append(txt, btn);
        listEl.appendChild(row);
      }
      for (const m of mismatches) {
        const row = document.createElement("div");
        row.className = "code-sync-row is-mismatch";
        row.dataset.syncMismatch = `${m.instId}:${m.role}`;
        const txt = document.createElement("span");
        txt.className = "code-sync-msg";
        txt.textContent = `⚠ Code dùng ${m.codePin} (${m.constName}), dây ${m.instName} đang ở ${m.wiredPin}`;
        row.appendChild(txt);
        listEl.appendChild(row);
      }
      codeSyncPanel.appendChild(listEl);
      codeSyncPanel.hidden = false;
    }

    if (chkCodeSync) {
      try {
        const savedSync = window.localStorage.getItem(STORAGE_KEY_CODE_SYNC);
        if (savedSync === "1") {
          codeSyncEnabled = true;
          chkCodeSync.checked = true;
        }
      } catch (_e) {}
      chkCodeSync.addEventListener("change", () => setCodeSyncEnabled(chkCodeSync.checked));
    }
    if (store && typeof store.subscribe === "function") {
      store.subscribe((reason) => {
        if (codeSyncEnabled && (reason === "command" || reason === "vhal" || reason === "scene")) {
          scheduleCodePinSync();
        }
      });
    }

    // Reverse: "Chèn #define chân vào code"
    function closePinDefinesModal() {
      if (pinDefinesModal) pinDefinesModal.hidden = true;
      pendingPinDefinesSnippet = "";
    }

    async function openPinDefinesModal() {
      if (!hasActiveBoard) {
        if (statusDetail) statusDetail.textContent = "Hãy đặt một board lên bàn trước khi tạo #define chân.";
        return;
      }
      const activeNid = store?.isMultiMode?.() ? store.getActiveNodeId() : "main";
      try {
        const res = await fetch("/api/project/pin_defines", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ files: buildSyncFilesPayload(), node: activeNid }),
        });
        const data = await res.json();
        if (!res.ok || data.ok === false) {
          if (statusDetail) statusDetail.textContent = data.error || "Không tạo được #define chân.";
          return;
        }
        pendingPinDefinesSnippet = String(data.snippet || "").trim();
        if (pinDefinesStyleEl) pinDefinesStyleEl.textContent = data.style ? `style: ${data.style}` : "";
        if (pinDefinesPreview) {
          pinDefinesPreview.textContent =
            Array.isArray(data.lines) && data.lines.length > 0
              ? pendingPinDefinesSnippet
              : "// Chưa có linh kiện GPIO nào được nối dây trên bàn.";
        }
        if (btnPinDefinesConfirm) {
          btnPinDefinesConfirm.disabled = !Array.isArray(data.lines) || data.lines.length === 0;
        }
        if (pinDefinesModal) pinDefinesModal.hidden = false;
      } catch (err) {
        if (statusDetail) statusDetail.textContent = `Lỗi tạo #define chân: ${err.message}`;
      }
    }

    if (btnInsertPinDefines) btnInsertPinDefines.addEventListener("click", () => openPinDefinesModal());
    if (btnClosePinDefines) btnClosePinDefines.addEventListener("click", () => closePinDefinesModal());
    if (btnPinDefinesCancel) btnPinDefinesCancel.addEventListener("click", () => closePinDefinesModal());
    if (pinDefinesModal) {
      pinDefinesModal.addEventListener("click", (e) => {
        if (e.target === pinDefinesModal) closePinDefinesModal();
      });
    }
    if (btnPinDefinesConfirm) {
      btnPinDefinesConfirm.addEventListener("click", () => {
        if (!pendingPinDefinesSnippet) return;
        insertCodeIntoEditorWithUndo(pendingPinDefinesSnippet, { atTop: true });
        closePinDefinesModal();
        if (statusDetail) statusDetail.textContent = "Đã chèn #define chân vào đầu code (Ctrl+Z để hoàn tác)";
      });
    }

    // ---- U1b #6: Empty Table Buttons & Visual Sample Gallery ----
    const SAMPLE_CARD_PRESETS = [
      { match: /05_thu_vien_lcd_dht_servo|05_lcd_dht|dht.*lcd|lcd.*dht/i, prefer: /05_thu_vien_lcd_dht_servo/i, icon: "🌡️", title: "Trạm đo nhiệt độ & LCD", desc: "Đọc DHT22, hiển thị lên màn LCD 16×2 và xoay servo theo ngưỡng.", level: "Cơ bản" },
      { match: /07_barrier|barrier|cong/i, icon: "🚧", title: "Cổng chắn tự động", desc: "Cảm biến phát hiện xe, mở thanh chắn servo và hiển thị trạng thái.", level: "Cơ bản" },
      { match: /08_smart_home|smart_home|nha/i, icon: "🏠", title: "Nhà thông minh mini", desc: "PIR bật đèn, cảm biến môi trường và điều khiển tải qua relay.", level: "Trung bình" },
      { match: /05_espnow|espnow/i, icon: "📡", title: "Giao tiếp 2 board ESP-NOW", desc: "Gửi dữ liệu không dây trực tiếp giữa 2 board ESP32.", level: "Nhiều board" },
      { match: /06_wifi_mqtt|mqtt/i, icon: "☁️", title: "IoT Wi-Fi & MQTT", desc: "ESP32 kết nối Wi-Fi ảo, gửi cảm biến và nhận lệnh qua broker MQTT.", level: "IoT" },
      { match: /09_conveyor|conveyor|bang_tai/i, icon: "⚙️", title: "Băng tải phân loại", desc: "Động cơ DC + cảm biến vật cản + đếm sản phẩm tự động.", level: "Nâng cao" },
      { match: /10_h1_power|power/i, icon: "⚡", title: "Kiểm tra nguồn & tải", desc: "Minh họa cảnh báo dòng tiêu thụ và báo cáo khả thi phần cứng.", level: "Điện tử" },
      { match: /blink|01_/i, icon: "💡", title: "Nhấp nháy LED cơ bản", desc: "Chương trình Hello World đầu tiên cho vi điều khiển.", level: "Bắt đầu" },
    ];

    function closeSampleGalleryModal() {
      if (sampleGalleryModal) sampleGalleryModal.hidden = true;
    }

    function openSampleGalleryModal() {
      if (!sampleGalleryModal || !sampleGalleryGrid) return;
      closeAllStudioMenus();
      sampleGalleryGrid.textContent = "";

      const isRealBoardSample = (e) => {
        if (!e) return false;
        if (e.multi === true) return Array.isArray(e.files) && e.files.length > 0;
        const bId = String(e.board || "").trim().toLowerCase();
        return Boolean(bId) && bId !== "generic" && boards.some((b) => b.id === e.board);
      };
      const realExamples = allExamples.filter(isRealBoardSample);

      const picked = [];
      const seen = new Set();
      for (const preset of SAMPLE_CARD_PRESETS) {
        const candidates = realExamples.filter((e) => preset.match.test(String(e.name || "")) && !seen.has(e));
        const ex =
          (preset.prefer && candidates.find((e) => preset.prefer.test(String(e.name || "")))) ||
          candidates[0] ||
          null;
        if (ex) {
          seen.add(ex);
          picked.push({ ex, ...preset });
        }
      }
      for (const ex of realExamples) {
        if (picked.length >= 8) break;
        if (seen.has(ex)) continue;
        seen.add(ex);
        picked.push({
          ex,
          icon: ex.multi ? "🔗" : "🧩",
          title: ex.name,
          desc: ex.multi ? "Dự án mô phỏng nhiều vi điều khiển phối hợp." : "Bài mẫu có sẵn mạch đấu dây và mã nguồn.",
          level: ex.multi ? "Nhiều board" : "Mẫu sẵn",
        });
      }

      for (const card of picked) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "sample-idea-card";
        btn.dataset.sampleName = card.ex.name;

        const icon = document.createElement("div");
        icon.className = "sample-idea-icon";
        icon.textContent = card.icon;

        const body = document.createElement("div");
        body.className = "sample-idea-body";
        const t = document.createElement("div");
        t.className = "sample-idea-title";
        t.textContent = card.title;
        const d = document.createElement("div");
        d.className = "sample-idea-desc";
        d.textContent = card.desc;
        const meta = document.createElement("div");
        meta.className = "sample-idea-meta";
        const bBadge = document.createElement("span");
        bBadge.className = "sample-idea-pill";
        bBadge.textContent = card.ex.multi ? "Multi-board" : (card.ex.board || "Board");
        const lvBadge = document.createElement("span");
        lvBadge.className = "sample-idea-pill is-level";
        lvBadge.textContent = card.level;
        meta.append(bBadge, lvBadge);

        body.append(t, d, meta);
        btn.append(icon, body);
        btn.addEventListener("click", () => {
          closeSampleGalleryModal();
          dismissOnboardingTour(true);
          openSampleExample(card.ex);
        });
        sampleGalleryGrid.appendChild(btn);
      }

      sampleGalleryModal.hidden = false;
    }

    if (btnEmptyTrySample) btnEmptyTrySample.addEventListener("click", () => openSampleGalleryModal());
    if (btnCloseSampleGallery) btnCloseSampleGallery.addEventListener("click", () => closeSampleGalleryModal());
    if (sampleGalleryModal) {
      sampleGalleryModal.addEventListener("click", (e) => {
        if (e.target === sampleGalleryModal) closeSampleGalleryModal();
      });
    }
    if (btnEmptyBuildOwn) {
      btnEmptyBuildOwn.addEventListener("click", () => {
        dismissOnboardingTour(true);
        setPaletteCollapsed(false);
        setPaletteTab("popular");
        if (paletteSearchInput) paletteSearchInput.focus();
        if (partLibraryEl) partLibraryEl.scrollTop = 0;
      });
    }

    // ---- U1b #6: 4-Step Non-Blocking Guided Tour ----
    const TOUR_STEPS = [
      {
        selector: "#studio-palette",
        title: "Bảng linh kiện",
        body: "Chọn tab Hay dùng hoặc Tất cả, tìm không dấu (vd: 'nhiet do', 'den') rồi kéo hoặc click để đặt board & linh kiện.",
      },
      {
        selector: ".studio-canvas-host",
        title: "Bàn lắp mạch 2D / 3D",
        body: "Kéo sắp xếp mạch, click hai chân để nối dây (Esc để hủy). Bấm Ctrl+K bất cứ lúc nào để tìm nhanh linh kiện & lệnh.",
      },
      {
        selector: "#btn-run",
        title: "Chạy mô phỏng",
        body: "Nhấn Chạy (Ctrl+Enter) để biên dịch và chạy mạch. Màn hình Serial sẽ tự mở ở ngăn phải để xem dữ liệu in ra.",
      },
      {
        selector: "#btn-tools-menu",
        title: "Công cụ phân tích",
        body: "Mở Nguồn & dòng điện, Bus I2C/CAN, Mạng Wi-Fi/MQTT, Đấu dây hoặc Báo cáo khả thi — có thể ghim xuống đáy bàn.",
      },
    ];
    let tourStepIdx = -1;

    function positionTourStep(idx) {
      if (!tourPopoverEl || !tourHighlightEl) return;
      const step = TOUR_STEPS[idx];
      if (!step) return;
      const target = document.querySelector(step.selector);
      const vw = window.innerWidth;
      const vh = window.innerHeight;
      if (target) {
        const r = target.getBoundingClientRect();
        if (r.width > 0 && r.height > 0) {
          tourHighlightEl.hidden = false;
          tourHighlightEl.style.left = `${Math.max(2, Math.round(r.left - 3))}px`;
          tourHighlightEl.style.top = `${Math.max(2, Math.round(r.top - 3))}px`;
          tourHighlightEl.style.width = `${Math.min(vw - 4, Math.round(r.width + 6))}px`;
          tourHighlightEl.style.height = `${Math.min(vh - 4, Math.round(r.height + 6))}px`;

          // Position popover smartly without blocking stage bar, dropdown menus, or center workspace
          const popW = 290;
          const popH = 152;
          let left = Math.round(r.right + 14);
          let top = Math.round(r.top + 10);
          if (idx === 0) {
            // Beside left palette near bottom so .studio-stage-bar (2D|3D, Thao tác ⋯) & dropdowns stay 100% clear
            left = Math.round(r.right + 14);
            top = Math.max(96, Math.round(r.bottom - popH - 18));
          } else if (idx === 1) {
            // For canvas host, place cleanly at bottom-right corner
            left = Math.round(r.right - popW - 18);
            top = Math.round(r.bottom - popH - 18);
          } else if (left + popW > vw - 12) {
            left = Math.max(12, Math.round(r.left - popW - 14));
            if (left < 12 || r.top < 70) {
              left = Math.min(vw - popW - 14, Math.max(12, Math.round(r.left)));
              top = Math.round(r.bottom + 12);
            }
          }
          top = Math.max(54, Math.min(vh - popH - 36, top));
          tourPopoverEl.style.left = `${left}px`;
          tourPopoverEl.style.top = `${top}px`;
          return;
        }
      }
      tourHighlightEl.hidden = true;
      tourPopoverEl.style.left = `${Math.max(12, vw - 310)}px`;
      tourPopoverEl.style.top = "64px";
    }

    function renderTourStep() {
      if (tourStepIdx < 0 || tourStepIdx >= TOUR_STEPS.length) {
        dismissOnboardingTour(true);
        return;
      }
      const step = TOUR_STEPS[tourStepIdx];
      if (tourStepBadgeEl) tourStepBadgeEl.textContent = `${tourStepIdx + 1} / ${TOUR_STEPS.length}`;
      if (tourTitleEl) tourTitleEl.textContent = step.title;
      if (tourBodyEl) tourBodyEl.textContent = step.body;
      if (btnTourPrev) btnTourPrev.hidden = tourStepIdx === 0;
      if (btnTourNext) btnTourNext.textContent = tourStepIdx === TOUR_STEPS.length - 1 ? "Xong ✓" : "Tiếp →";
      if (tourPopoverEl) tourPopoverEl.hidden = false;
      positionTourStep(tourStepIdx);
    }

    function startOnboardingTour(force = false) {
      if (!force) {
        try {
          if (window.localStorage.getItem(STORAGE_KEY_TOUR_SEEN) === "1") return;
        } catch (_e) {}
      }
      if (force) closeAllStudioMenus();
      tourStepIdx = 0;
      renderTourStep();
    }

    function dismissOnboardingTour(markSeen = true) {
      tourStepIdx = -1;
      if (tourPopoverEl) tourPopoverEl.hidden = true;
      if (tourHighlightEl) tourHighlightEl.hidden = true;
      if (markSeen) {
        try {
          window.localStorage.setItem(STORAGE_KEY_TOUR_SEEN, "1");
        } catch (_e) {}
      }
    }

    if (btnTourSkip) btnTourSkip.addEventListener("click", () => dismissOnboardingTour(true));
    if (btnTourPrev) {
      btnTourPrev.addEventListener("click", () => {
        if (tourStepIdx > 0) {
          tourStepIdx -= 1;
          renderTourStep();
        }
      });
    }
    if (btnTourNext) {
      btnTourNext.addEventListener("click", () => {
        if (tourStepIdx < TOUR_STEPS.length - 1) {
          tourStepIdx += 1;
          renderTourStep();
        } else {
          dismissOnboardingTour(true);
        }
      });
    }
    if (btnMenuTour) {
      btnMenuTour.addEventListener("click", () => startOnboardingTour(true));
    }
    window.addEventListener("resize", () => {
      if (tourStepIdx >= 0) positionTourStep(tourStepIdx);
    });

    // ---- U1b #7: First-Run Interactive Hints & 3-Second Empty Serial Hint ----
    let serialEmptyHintTimer = null;
    let serialReceivedThisRun = false;

    const TRY_HINT_LABELS = {
      button: "bấm Nút nhấn",
      pir: "bấm PIR",
      line: "bấm cảm biến dò line",
      obstacle: "bấm cảm biến vật cản",
      reed: "bấm công tắc từ",
      pot: "kéo Biến trở",
      dht: "kéo nhiệt độ DHT",
      hcsr04: "kéo khoảng cách HC-SR04",
      lm75: "kéo nhiệt độ LM75",
      ldr: "kéo độ sáng LDR",
      soil: "kéo độ ẩm đất",
      mq2: "kéo khí gas MQ-2",
      rain: "kéo cảm biến mưa",
      hx711: "kéo cân HX711",
      encoder: "xoay Encoder",
      keypad: "bấm phím 4×4",
      limit_switch: "giữ cần gạt Công tắc hành trình",
      joystick: "kéo cần Joystick / bấm SW",
      hall_a3144: "bấm Cảm biến Hall (nam châm)",
      vibration_sw420: "giữ Cảm biến rung SW-420",
      tilt: "bấm Cảm biến nghiêng SW-520D",
      bme280: "kéo T/H/P BME280",
      bh1750: "kéo độ sáng BH1750",
      ads1115: "kéo điện áp A0–A3 ADS1115",
      ina219: "kéo áp/dòng INA219",
      ds18b20: "kéo nhiệt độ DS18B20",
      mcp3008: "kéo điện áp CH0–CH7 MCP3008",
    };

    function buildRunTryHintText() {
      const insts = store?.scene?.instances || [];
      const seenTypes = new Set();
      const hints = [];
      for (const inst of insts) {
        if (!inst.slot) continue;
        if (seenTypes.has(inst.type)) continue;
        if (TRY_HINT_LABELS[inst.type]) {
          seenTypes.add(inst.type);
          hints.push(TRY_HINT_LABELS[inst.type]);
        }
      }
      if (hints.length > 0) {
        return `Đang chạy — thử: ${hints.slice(0, 4).join(" · ")}`;
      }
      return "Đang chạy — quan sát mạch trên bàn hoặc mở Serial để xem đầu ra";
    }

    function onSerialOutputReceived() {
      serialReceivedThisRun = true;
      if (serialEmptyHintTimer) {
        clearTimeout(serialEmptyHintTimer);
        serialEmptyHintTimer = null;
      }
      if (serialEmptyHintEl) serialEmptyHintEl.hidden = true;
    }

    function onFirmwareRunStateChanged(state, prevState) {
      if (state === "running" && prevState !== "running") {
        serialReceivedThisRun = Boolean((serialOutput?.textContent || "").trim());
        if (serialEmptyHintEl) serialEmptyHintEl.hidden = true;
        if (serialEmptyHintTimer) clearTimeout(serialEmptyHintTimer);
        if (!serialReceivedThisRun && !demoSim.active) {
          serialEmptyHintTimer = setTimeout(() => {
            serialEmptyHintTimer = null;
            const stillRunning = currentFwState === "running";
            const stillEmpty = !(serialOutput?.textContent || "").trim();
            if (stillRunning && stillEmpty && serialEmptyHintEl) {
              serialEmptyHintEl.hidden = false;
            }
          }, 3000);
        }
        if (runTryHintEl && runTryHintTextEl && !demoSim.active) {
          runTryHintTextEl.textContent = buildRunTryHintText();
          runTryHintEl.hidden = false;
        }
      } else if (state === "stopped" || state === "error") {
        if (serialEmptyHintTimer) {
          clearTimeout(serialEmptyHintTimer);
          serialEmptyHintTimer = null;
        }
        if (serialEmptyHintEl) serialEmptyHintEl.hidden = true;
        if (runTryHintEl) runTryHintEl.hidden = true;
      }
    }

    if (btnCloseRunTryHint) {
      btnCloseRunTryHint.addEventListener("click", () => {
        if (runTryHintEl) runTryHintEl.hidden = true;
      });
    }

    window.__vhalCodeSync = {
      isEnabled: () => codeSyncEnabled,
      setEnabled: (v) => setCodeSyncEnabled(Boolean(v)),
      scan: () => runCodePinSync(),
      applyAll: () => applyAllCodeSyncSuggestions(),
      getLast: () => JSON.parse(JSON.stringify(lastCodeSyncState)),
      openPinDefines: () => openPinDefinesModal(),
    };

    // Studio automation & inspection helper (preserves all legacy hooks alongside it)
    let bootReadyPromise = null;
    window.__vhalStudio = {
      isEmptyTable: () => !hasActiveBoard,
      getActiveBoardId: () => (hasActiveBoard ? selectedBoardId : ""),
      openDockTab: (tab, expand = true) => openDockTab(tab, { expand }),
      setDockExpanded: (exp) => setDockExpanded(exp),
      openRightDrawer: (tab) => openRightDrawer(tab),
      closeRightDrawer: () => closeRightDrawer(),
      openToolPanel: (tool) => openToolPanel(tool),
      closeToolPanel: () => closeToolPanel(),
      getTheme: () => document.documentElement.dataset.theme || "dark",
      setTheme: (t) => applyTheme(t, { persist: true }),
      getPinnedTools: () => [...pinnedTools],
      openCommandPalette: () => openCommandPalette(),
      closeCommandPalette: () => closeCommandPalette(),
      openSampleGallery: () => openSampleGalleryModal(),
      startTour: (force = true) => startOnboardingTour(force),
      dismissTour: (markSeen = true) => dismissOnboardingTour(markSeen),
      setPaletteTab: (tab) => setPaletteTab(tab),
      placeBoard: (id, opts) => {
        dismissOnboardingTour(false);
        if (boards.length > 0) return placeSimulatedBoard(id, opts);
        return bootReadyPromise ? bootReadyPromise.then(() => placeSimulatedBoard(id, opts)) : placeSimulatedBoard(id, opts);
      },
      saveProject: () => saveCurrentProjectExplicit(),
      openRecent: () => openRecentProject(),
      runNode: (nid, opts) => runNode(nid, opts),
      stopNode: (nid) => stopNode(nid),
      setNodeEngine: (nid, eng) => setNodeEngine(nid, eng),
      getNodeStatus: (nid) => (store?.isMultiMode?.() ? nodeFwStates.get(nid)?.state || "stopped" : currentFwState),
      getSerialText: () => serialOutput?.textContent || "",
      setCode: (code) => {
        if (!codeEditor) return false;
        setEditorCode(String(code ?? ""), { syncProject: true });
        isEditorDirty = true;
        return true;
      },
      avrCheck: (nid) => getAvrCheckSnapshot(nid),
      dispatchWsMessage: (msg) => handleBoardMessage(msg),
      refreshEngineUI: () => {
        applyEngineUI();
        renderStudioInspector();
      },
    };

    window.__vhalBus = {
      items: (busId) => {
        const key = String(busId || selectedBusId || "").trim();
        if (!key) {
          const all = [];
          for (const rec of busLogsByBus.values()) all.push(...rec.items);
          return all;
        }
        return (busLogsByBus.get(key)?.items || []).slice();
      },
      buses: () => collectAvailableBusIds(),
      dropped: (busId) => {
        const key = String(busId || selectedBusId || "").trim();
        const rec = busLogsByBus.get(key);
        return rec ? rec.serverDropped + rec.localDropped : 0;
      },
      selectedBus: () => selectedBusId,
      isPaused: () => busPaused,
      clear: (busId) => clearBusLog(busId || selectedBusId),
    };

    // Phase H1 (§26.6): Acceptance hooks
    window.__vhalPower = {
      status: (node) => {
        const nid = node || (store?.isMultiMode?.() ? store.getActiveNodeId() : "main");
        const rec = livePowerByNode.get(nid);
        return rec ? JSON.parse(JSON.stringify(rec)) : null;
      },
      all: () => {
        const out = {};
        for (const [k, v] of livePowerByNode.entries()) out[k] = JSON.parse(JSON.stringify(v));
        return out;
      },
    };

    window.__vhalReport = {
      open: () => openFeasibilityReport(),
      close: () => closeFeasibilityReport(),
      data: () => (lastFeasibilityReport ? JSON.parse(JSON.stringify(lastFeasibilityReport)) : null),
      exportMarkdown: () => exportFeasibilityMarkdown(),
      print: () => printFeasibilityReport(),
      lastMarkdown: () => lastFeasibilityMarkdown,
    };

    // Phase G4a + G4b (§27.5 & §28.5): Radio & Network/MQTT acceptance hooks
    window.__vhalRadio = {
      status: (node) => {
        const nid = node || (store?.isMultiMode?.() ? store.getActiveNodeId() : "main");
        const rec = liveRadioByNode.get(nid);
        return rec ? JSON.parse(JSON.stringify(rec)) : null;
      },
      all: () => {
        const out = {};
        for (const [k, v] of liveRadioByNode.entries()) out[k] = JSON.parse(JSON.stringify(v));
        return out;
      },
      mac: (node) => resolveMacForNode(node || (store?.isMultiMode?.() ? store.getActiveNodeId() : "main")) || null,
      lastCopied: () => lastCopiedMacText,
    };

    window.__vhalNet = {
      status: (node) => {
        const nid = node || (store?.isMultiMode?.() ? store.getActiveNodeId() : "main");
        const rec = liveNetByNode.get(nid);
        return rec ? JSON.parse(JSON.stringify(rec)) : null;
      },
      all: () => {
        const out = {};
        for (const [k, v] of liveNetByNode.entries()) out[k] = JSON.parse(JSON.stringify(v));
        return out;
      },
      mqtt: () => mqttLogItems.map((it) => ({ ...it })),
      publish: (topic, payload, retain = false) => publishMqttMessage(topic, payload, retain),
      clearMqtt: () => {
        mqttLogItems.length = 0;
        renderNetworkTab();
      },
    };

    // Phase H2 (§29.5): Pin & Peripheral Configuration acceptance hooks
    window.__vhalConfig = configController
      ? configController.getHookApi()
      : {
          report: () => null,
          choices: () => null,
          select: () => false,
          pinout: () => null,
        };

    /* ---------- Boot ---------- */
    bootReadyPromise = loadBoardsAndExamples().then(() => {
      if (startInMockMode) {
        setDemoMode(true);
      } else {
        connectWebSocket();
      }
      // Show non-blocking 4-step tour on very first visit (empty table, not yet seen)
      if (!hasActiveBoard && !urlParams.get("view")) {
        setTimeout(() => {
          if (!hasActiveBoard) startOnboardingTour(false);
        }, 350);
      }
    });
  });
})();
