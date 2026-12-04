(() => {
  "use strict";

  const LED_COUNT = 8;
  const BTN_COUNT = 8;
  const ADC_COUNT = 4;
  const ADC_MAX = 4095;
  const ADC_VREF = 3.3;
  const ADC_THROTTLE_MS = 30;
  const OLED_W = 128;
  const OLED_H = 64;
  const OLED_BYTES = (OLED_W * OLED_H) / 8; // 1024

  function analogPhysicalToAdc(phys, analogSpec) {
    if (!analogSpec) return Math.max(0, Math.min(ADC_MAX, Math.round(Number(phys) || 0)));
    const lo = Number(analogSpec.min);
    const hi = Number(analogSpec.max);
    const adcLo = Number(analogSpec.adc_at_min);
    const adcHi = Number(analogSpec.adc_at_max);
    if (!Number.isFinite(lo) || !Number.isFinite(hi) || hi === lo) return 0;
    const t = (Number(phys) - lo) / (hi - lo);
    return Math.max(0, Math.min(ADC_MAX, Math.round(adcLo + t * (adcHi - adcLo))));
  }

  function adcToAnalogPhysical(adc, analogSpec) {
    if (!analogSpec) return Math.max(0, Math.min(ADC_MAX, Math.round(Number(adc) || 0)));
    const lo = Number(analogSpec.min);
    const hi = Number(analogSpec.max);
    const adcLo = Number(analogSpec.adc_at_min);
    const adcHi = Number(analogSpec.adc_at_max);
    if (!Number.isFinite(adcLo) || !Number.isFinite(adcHi) || adcHi === adcLo) return lo;
    const t = (Number(adc) - adcLo) / (adcHi - adcLo);
    const clampedT = Math.max(0, Math.min(1, t));
    return lo + clampedT * (hi - lo);
  }

  window.VhalBoardUtils = {
    analogPhysicalToAdc,
    adcToAnalogPhysical,
  };

  // Complete 5x7 row-major font (7 rows x low 5 bits, MSB=left) for HD44780 LCD 16x2 (0x20..0x7E + 0xDF degree)
  const LCD_FONT = {
    0x20: [0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00],
    0x21: [0x04, 0x04, 0x04, 0x04, 0x04, 0x00, 0x04],
    0x22: [0x0a, 0x0a, 0x0a, 0x00, 0x00, 0x00, 0x00],
    0x23: [0x0a, 0x0a, 0x1f, 0x0a, 0x1f, 0x0a, 0x0a],
    0x24: [0x04, 0x0f, 0x14, 0x0e, 0x05, 0x1e, 0x04],
    0x25: [0x18, 0x19, 0x02, 0x04, 0x08, 0x13, 0x03],
    0x26: [0x0c, 0x12, 0x14, 0x08, 0x15, 0x12, 0x0d],
    0x27: [0x0c, 0x04, 0x08, 0x00, 0x00, 0x00, 0x00],
    0x28: [0x02, 0x04, 0x08, 0x08, 0x08, 0x04, 0x02],
    0x29: [0x08, 0x04, 0x02, 0x02, 0x02, 0x04, 0x08],
    0x2a: [0x00, 0x04, 0x15, 0x0e, 0x15, 0x04, 0x00],
    0x2b: [0x00, 0x04, 0x04, 0x1f, 0x04, 0x04, 0x00],
    0x2c: [0x00, 0x00, 0x00, 0x00, 0x0c, 0x04, 0x08],
    0x2d: [0x00, 0x00, 0x00, 0x1f, 0x00, 0x00, 0x00],
    0x2e: [0x00, 0x00, 0x00, 0x00, 0x00, 0x0c, 0x0c],
    0x2f: [0x00, 0x01, 0x02, 0x04, 0x08, 0x10, 0x00],
    0x30: [0x0e, 0x11, 0x13, 0x15, 0x19, 0x11, 0x0e],
    0x31: [0x04, 0x0c, 0x04, 0x04, 0x04, 0x04, 0x0e],
    0x32: [0x0e, 0x11, 0x01, 0x02, 0x04, 0x08, 0x1f],
    0x33: [0x1f, 0x02, 0x04, 0x02, 0x01, 0x11, 0x0e],
    0x34: [0x02, 0x06, 0x0a, 0x12, 0x1f, 0x02, 0x02],
    0x35: [0x1f, 0x10, 0x1e, 0x01, 0x01, 0x11, 0x0e],
    0x36: [0x06, 0x08, 0x10, 0x1e, 0x11, 0x11, 0x0e],
    0x37: [0x1f, 0x01, 0x02, 0x04, 0x08, 0x08, 0x08],
    0x38: [0x0e, 0x11, 0x11, 0x0e, 0x11, 0x11, 0x0e],
    0x39: [0x0e, 0x11, 0x11, 0x0f, 0x01, 0x02, 0x0c],
    0x3a: [0x00, 0x0c, 0x0c, 0x00, 0x0c, 0x0c, 0x00],
    0x3b: [0x00, 0x0c, 0x0c, 0x00, 0x0c, 0x04, 0x08],
    0x3c: [0x02, 0x04, 0x08, 0x10, 0x08, 0x04, 0x02],
    0x3d: [0x00, 0x00, 0x1f, 0x00, 0x1f, 0x00, 0x00],
    0x3e: [0x08, 0x04, 0x02, 0x01, 0x02, 0x04, 0x08],
    0x3f: [0x0e, 0x11, 0x01, 0x02, 0x04, 0x00, 0x04],
    0x40: [0x0e, 0x11, 0x01, 0x0d, 0x15, 0x15, 0x0e],
    0x41: [0x0e, 0x11, 0x11, 0x11, 0x1f, 0x11, 0x11],
    0x42: [0x1e, 0x11, 0x11, 0x1e, 0x11, 0x11, 0x1e],
    0x43: [0x0e, 0x11, 0x10, 0x10, 0x10, 0x11, 0x0e],
    0x44: [0x1c, 0x12, 0x11, 0x11, 0x11, 0x12, 0x1c],
    0x45: [0x1f, 0x10, 0x10, 0x1e, 0x10, 0x10, 0x1f],
    0x46: [0x1f, 0x10, 0x10, 0x1e, 0x10, 0x10, 0x10],
    0x47: [0x0e, 0x11, 0x10, 0x17, 0x11, 0x11, 0x0f],
    0x48: [0x11, 0x11, 0x11, 0x1f, 0x11, 0x11, 0x11],
    0x49: [0x0e, 0x04, 0x04, 0x04, 0x04, 0x04, 0x0e],
    0x4a: [0x07, 0x02, 0x02, 0x02, 0x02, 0x12, 0x0c],
    0x4b: [0x11, 0x12, 0x14, 0x18, 0x14, 0x12, 0x11],
    0x4c: [0x10, 0x10, 0x10, 0x10, 0x10, 0x10, 0x1f],
    0x4d: [0x11, 0x1b, 0x15, 0x15, 0x11, 0x11, 0x11],
    0x4e: [0x11, 0x11, 0x19, 0x15, 0x13, 0x11, 0x11],
    0x4f: [0x0e, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0e],
    0x50: [0x1e, 0x11, 0x11, 0x1e, 0x10, 0x10, 0x10],
    0x51: [0x0e, 0x11, 0x11, 0x11, 0x15, 0x12, 0x0d],
    0x52: [0x1e, 0x11, 0x11, 0x1e, 0x14, 0x12, 0x11],
    0x53: [0x0f, 0x10, 0x10, 0x0e, 0x01, 0x01, 0x1e],
    0x54: [0x1f, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04],
    0x55: [0x11, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0e],
    0x56: [0x11, 0x11, 0x11, 0x11, 0x11, 0x0a, 0x04],
    0x57: [0x11, 0x11, 0x11, 0x15, 0x15, 0x15, 0x0a],
    0x58: [0x11, 0x11, 0x0a, 0x04, 0x0a, 0x11, 0x11],
    0x59: [0x11, 0x11, 0x11, 0x0a, 0x04, 0x04, 0x04],
    0x5a: [0x1f, 0x01, 0x02, 0x04, 0x08, 0x10, 0x1f],
    0x5b: [0x0e, 0x08, 0x08, 0x08, 0x08, 0x08, 0x0e],
    0x5c: [0x00, 0x10, 0x08, 0x04, 0x02, 0x01, 0x00],
    0x5d: [0x0e, 0x02, 0x02, 0x02, 0x02, 0x02, 0x0e],
    0x5e: [0x04, 0x0a, 0x11, 0x00, 0x00, 0x00, 0x00],
    0x5f: [0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x1f],
    0x60: [0x08, 0x04, 0x02, 0x00, 0x00, 0x00, 0x00],
    0x61: [0x00, 0x00, 0x0e, 0x01, 0x0f, 0x11, 0x0f],
    0x62: [0x10, 0x10, 0x16, 0x19, 0x11, 0x11, 0x1e],
    0x63: [0x00, 0x00, 0x0e, 0x10, 0x10, 0x11, 0x0e],
    0x64: [0x01, 0x01, 0x0d, 0x13, 0x11, 0x11, 0x0f],
    0x65: [0x00, 0x00, 0x0e, 0x11, 0x1f, 0x10, 0x0e],
    0x66: [0x06, 0x09, 0x08, 0x1c, 0x08, 0x08, 0x08],
    0x67: [0x00, 0x0f, 0x11, 0x11, 0x0f, 0x01, 0x0e],
    0x68: [0x10, 0x10, 0x16, 0x19, 0x11, 0x11, 0x11],
    0x69: [0x04, 0x00, 0x0c, 0x04, 0x04, 0x04, 0x0e],
    0x6a: [0x02, 0x00, 0x06, 0x02, 0x02, 0x12, 0x0c],
    0x6b: [0x10, 0x10, 0x12, 0x14, 0x18, 0x14, 0x12],
    0x6c: [0x0c, 0x04, 0x04, 0x04, 0x04, 0x04, 0x0e],
    0x6d: [0x00, 0x00, 0x1a, 0x15, 0x15, 0x11, 0x11],
    0x6e: [0x00, 0x00, 0x16, 0x19, 0x11, 0x11, 0x11],
    0x6f: [0x00, 0x00, 0x0e, 0x11, 0x11, 0x11, 0x0e],
    0x70: [0x00, 0x00, 0x1e, 0x11, 0x1e, 0x10, 0x10],
    0x71: [0x00, 0x00, 0x0d, 0x13, 0x0f, 0x01, 0x01],
    0x72: [0x00, 0x00, 0x16, 0x19, 0x10, 0x10, 0x10],
    0x73: [0x00, 0x00, 0x0e, 0x10, 0x0e, 0x01, 0x1e],
    0x74: [0x08, 0x08, 0x1c, 0x08, 0x08, 0x09, 0x06],
    0x75: [0x00, 0x00, 0x11, 0x11, 0x11, 0x13, 0x0d],
    0x76: [0x00, 0x00, 0x11, 0x11, 0x11, 0x0a, 0x04],
    0x77: [0x00, 0x00, 0x11, 0x11, 0x15, 0x15, 0x0a],
    0x78: [0x00, 0x00, 0x11, 0x0a, 0x04, 0x0a, 0x11],
    0x79: [0x00, 0x00, 0x11, 0x11, 0x0f, 0x01, 0x0e],
    0x7a: [0x00, 0x00, 0x1f, 0x02, 0x04, 0x08, 0x1f],
    0x7b: [0x02, 0x04, 0x04, 0x08, 0x04, 0x04, 0x02],
    0x7c: [0x04, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04],
    0x7d: [0x08, 0x04, 0x04, 0x02, 0x04, 0x04, 0x08],
    0x7e: [0x00, 0x00, 0x08, 0x15, 0x02, 0x00, 0x00],
    0xdf: [0x06, 0x09, 0x09, 0x06, 0x00, 0x00, 0x00], // degree '°'
  };
  const LCD_SOLID_GLYPH = [0x1f, 0x1f, 0x1f, 0x1f, 0x1f, 0x1f, 0x1f];

  function hexNibble(code) {
    if (code >= 48 && code <= 57) return code - 48;       // '0'..'9'
    if (code >= 97 && code <= 102) return code - 87;      // 'a'..'f'
    if (code >= 65 && code <= 70) return code - 55;       // 'A'..'F'
    return -1;
  }

  class VirtualBoard {
    /**
     * @param {Object} options
     * @param {(payload: Object) => void} options.onSendEvent
     * @param {() => boolean} options.isShortcutBlocked
     */
    constructor({ onSendEvent, isShortcutBlocked }) {
      this.onSendEvent = onSendEvent;
      this.isShortcutBlocked = isShortcutBlocked || (() => false);

      this.ledSlots = [];
      this.ledRaw = new Array(LED_COUNT).fill(0);
      this.ledSeen = new Array(LED_COUNT).fill(false);
      this.ledProfileActiveLow = new Array(LED_COUNT).fill(false);
      this.ledMeta = Array.from({ length: LED_COUNT }, () => null);

      this.btnUnitEls = [];
      this.btnElements = [];
      this.btnCapElements = [];
      this.btnKeyElements = [];
      this.btnPressed = new Array(BTN_COUNT).fill(false);
      this.btnMeta = Array.from({ length: BTN_COUNT }, () => null);

      this.adcCardEls = [];
      this.adcSliders = [];
      this.adcNameEls = [];
      this.adcReadouts = [];
      this.adcKnobs = [];
      this.adcMeta = Array.from({ length: ADC_COUNT }, () => null);

      this.boardTitleEl = document.getElementById("pcb-board-title");
      this.boardSubEl = document.getElementById("pcb-board-sub");
      this.emuBadgeEl = document.getElementById("pcb-emu-badge");
      this.oledModuleEl = document.getElementById("oled-module");
      this.ledsModuleEl = document.getElementById("leds-module");
      this.buttonsModuleEl = document.getElementById("buttons-module");
      this.adcModuleEl = document.getElementById("adc-module");
      this.adcSubEl = this.adcModuleEl ? this.adcModuleEl.querySelector(".silk-sub") : null;
      this.oledStatusEl = document.getElementById("oled-status");
      this.oledI2cLabelEl = document.getElementById("oled-i2c-label");

      this.phaseCSectionEl = document.getElementById("pcb-phase-c-section");
      this.seg7ModuleEl = document.getElementById("seg7-module");
      this.seg7LabelEl = document.getElementById("seg7-label");
      this.seg7DisplayEl = document.getElementById("seg7-display");
      this.seg7DigitEls = [];
      this.seg7ColonEls = [];

      this.buzzerModuleEl = document.getElementById("buzzer-module");
      this.buzzerLabelEl = document.getElementById("buzzer-label");
      this.buzzerVisualEl = document.getElementById("buzzer-visual");
      this.buzzerFreqEl = document.getElementById("buzzer-freq");
      this.btnBuzzerAudio = document.getElementById("btn-buzzer-audio");
      this.audioEnabled = false;
      this.currentToneFreq = 0;
      this.audioCtx = null;
      this.oscillator = null;
      this.gainNode = null;

      this.tempModuleEl = document.getElementById("temp-module");
      this.tempLabelEl = document.getElementById("temp-label");
      this.tempSliderEl = document.getElementById("temp-slider");
      this.tempReadoutEl = document.getElementById("temp-readout");
      this.tempMc = 25000;
      this.tempThrottleState = { lastSentAt: 0, timerId: null, pendingVal: null };

      // Phase E1.2 peripherals
      this.phaseESectionEl = document.getElementById("pcb-phase-e-section");
      this.lcdModuleEl = document.getElementById("lcd-module");
      this.lcdLabelEl = document.getElementById("lcd-label");
      this.lcdDisplayEl = document.getElementById("lcd-display");
      this.lcdCanvas = document.getElementById("lcd-canvas");
      this.lcdCtx = this.lcdCanvas ? this.lcdCanvas.getContext("2d") : null;
      this.lcdDims = { rows: 2, cols: 16 };
      this.lcdState = { rows: [new Uint8Array(16).fill(0x20), new Uint8Array(16).fill(0x20)], cgram: new Uint8Array(64), bl: 0, on: 0, cursor: [0, 0, 0] };
      this.lcdBlinkPhase = true;
      this.lcdBlinkTimer = null;
      this.hasLcd2004Wired = false;
      this.hasDs1307Wired = false;
      this.hasDs3231Wired = false;

      this.dhtModuleEl = document.getElementById("dht-module");
      this.dhtLabelEl = document.getElementById("dht-label");
      this.dhtTempSlider = document.getElementById("dht-temp-slider");
      this.dhtHumSlider = document.getElementById("dht-hum-slider");
      this.dhtTempReadout = document.getElementById("dht-temp-readout");
      this.dhtHumReadout = document.getElementById("dht-hum-readout");
      this.dhtTempMc = 25000;
      this.dhtHumMpct = 60000;
      this.dhtThrottleState = { lastSentAt: 0, timerId: null, pending: null };

      this.servoModuleEl = document.getElementById("servo-module");
      this.servoLabelEl = document.getElementById("servo-label");
      this.servoBankEl = document.getElementById("servo-bank");
      this.servoUnits = [];

      this.hcsr04ModuleEl = document.getElementById("hcsr04-module");
      this.hcsr04LabelEl = document.getElementById("hcsr04-label");
      this.hcsr04Slider = document.getElementById("hcsr04-slider");
      this.hcsr04Readout = document.getElementById("hcsr04-readout");
      this.btnHcsr04None = document.getElementById("btn-hcsr04-none");
      this.distanceMm = 1000;
      this.distanceNone = false;
      this.distThrottleState = { lastSentAt: 0, timerId: null, pendingVal: null };

      this.rgbModuleEl = document.getElementById("rgb-module");
      this.rgbLabelEl = document.getElementById("rgb-label");
      this.rgbDotEl = document.getElementById("rgb-dot");
      this.rgbReadoutEl = document.getElementById("rgb-readout");
      this.rgbHexEl = document.getElementById("rgb-hex");

      // Phase E4: HX711 Load Cell (0..2) & DS3231 RTC
      this.hx711ModuleEl = document.getElementById("hx711-module");
      this.hx711LabelEl = document.getElementById("hx711-label");
      this.hx711BankEl = document.getElementById("hx711-bank");
      this.hx711Channels = [];
      this.hx711ValuesMg = [0, 0];
      this.hx711ThrottleState = Array.from({ length: 2 }, () => ({
        lastSentAt: 0,
        timerId: null,
        pendingVal: null,
      }));

      this.ds3231ModuleEl = document.getElementById("ds3231-module");
      this.ds3231LabelEl = document.getElementById("ds3231-label");
      this.ds3231ClockEl = document.getElementById("ds3231-clock");
      this.ds3231StateEl = document.getElementById("ds3231-state");
      this.ds3231InputEl = document.getElementById("ds3231-input");
      this.btnDs3231Set = document.getElementById("btn-ds3231-set");
      this.btnDs3231Now = document.getElementById("btn-ds3231-now");
      this.rtcBaseMs = new Date(2000, 0, 1, 0, 0, 0).getTime();
      this.rtcAnchorPerfMs = performance.now();
      this.rtcRunning = false;
      this.rtcTickTimer = null;

      // Phase F6 (§21.6): DC Motor + L298N, Stepper 28BYJ-48, 74HC595, Encoder KY-040, Keypad 4x4
      this.motorModuleEl = document.getElementById("motor-module");
      this.motorLabelEl = document.getElementById("motor-label");
      this.motorBankEl = document.getElementById("motor-bank");
      this.motorUnits = [];
      this.motorStates = Array.from({ length: 2 }, () => ({ dir: 0, duty: 0, brake: false, angleDeg: 0 }));
      this._motorAnimRaf = null;
      this._motorAnimLastMs = 0;

      this.stepperModuleEl = document.getElementById("stepper-module");
      this.stepperLabelEl = document.getElementById("stepper-label");
      this.stepperBankEl = document.getElementById("stepper-bank");
      this.stepperUnits = [];
      this.stepperStates = Array.from({ length: 2 }, () => ({ pos: 0, deg: 0 }));

      this.sr595ModuleEl = document.getElementById("sr595-module");
      this.sr595LabelEl = document.getElementById("sr595-label");
      this.sr595BankEl = document.getElementById("sr595-bank");
      this.sr595Units = [];
      this.sr595Values = [0, 0];

      this.encoderModuleEl = document.getElementById("encoder-module");
      this.encoderLabelEl = document.getElementById("encoder-label");
      this.encoderBankEl = document.getElementById("encoder-bank");
      this.encoderUnits = [];
      this.encoderStates = Array.from({ length: 2 }, () => ({ count: 0, sw: false }));

      this.keypadModuleEl = document.getElementById("keypad-module");
      this.keypadLabelEl = document.getElementById("keypad-label");
      this.keypadGridEl = document.getElementById("keypad-grid");
      this.keypadStatusEl = document.getElementById("keypad-status");
      this.keypadKeyButtons = new Map();
      this.keypadHeldKeys = new Set();
      this.keypadKbHeldKeys = new Set();
      this._keypadPointerInside = false;
      this._externalKeypadHoverFn = null;

      // Phase P1 (§31.7): Joystick 2-axis KY-023 (up to 2 slots)
      this.joystickModuleEl = document.getElementById("joystick-module");
      this.joystickLabelEl = document.getElementById("joystick-label");
      this.joystickBankEl = document.getElementById("joystick-bank");
      this.joystickUnits = [];
      this.joystickStates = Array.from({ length: 2 }, () => ({ x: 2048, y: 2048, sw: 0 }));
      this.joystickSendState = Array.from({ length: 2 }, () => ({
        x: 2048,
        y: 2048,
        sw: 0,
        lastSentAt: 0,
        timerId: null,
      }));

      // Phase P2a (§32.7): BME280 (temp/hum/press) & BH1750 (lux log scale)
      this.bme280ModuleEl = document.getElementById("bme280-module");
      this.bme280LabelEl = document.getElementById("bme280-label");
      this.bme280TempSlider = document.getElementById("bme280-temp-slider");
      this.bme280HumSlider = document.getElementById("bme280-hum-slider");
      this.bme280PressSlider = document.getElementById("bme280-press-slider");
      this.bme280TempReadout = document.getElementById("bme280-temp-readout");
      this.bme280HumReadout = document.getElementById("bme280-hum-readout");
      this.bme280PressReadout = document.getElementById("bme280-press-readout");
      this.bme280State = { temp: 25000, hum: 50000, press: 101325 };
      this.bme280SendState = { temp: 25000, hum: 50000, press: 101325, lastSentAt: 0, timerId: null };
      this._bme280ActiveDragField = null;
      this._lastBme280Addr = null;

      this.bh1750ModuleEl = document.getElementById("bh1750-module");
      this.bh1750LabelEl = document.getElementById("bh1750-label");
      this.bh1750LuxSlider = document.getElementById("bh1750-lux-slider");
      this.bh1750LuxReadout = document.getElementById("bh1750-lux-readout");
      this.bh1750PresetBtns = Array.from(document.querySelectorAll("#bh1750-module .lux-preset-btn"));
      this.bh1750Lux = 100;
      this.bh1750SendState = { lux: 100, lastSentAt: 0, timerId: null };
      this._bh1750Dragging = false;
      this._lastBh1750Addr = null;

      // Phase P2b (§33): ADS1115 (a0..a3 mV) & INA219 (bus_mv, current_ma)
      this.ads1115ModuleEl = document.getElementById("ads1115-module");
      this.ads1115LabelEl = document.getElementById("ads1115-label");
      this.ads1115Sliders = {
        a0: document.getElementById("ads1115-a0-slider"),
        a1: document.getElementById("ads1115-a1-slider"),
        a2: document.getElementById("ads1115-a2-slider"),
        a3: document.getElementById("ads1115-a3-slider"),
      };
      this.ads1115Readouts = {
        a0: document.getElementById("ads1115-a0-readout"),
        a1: document.getElementById("ads1115-a1-readout"),
        a2: document.getElementById("ads1115-a2-readout"),
        a3: document.getElementById("ads1115-a3-readout"),
      };
      this.ads1115State = { a0: 0, a1: 0, a2: 0, a3: 0 };
      this.ads1115SendState = { a0: 0, a1: 0, a2: 0, a3: 0, lastSentAt: 0, timerId: null };
      this._ads1115ActiveDragField = null;
      this._lastAds1115Addr = null;

      this.ina219ModuleEl = document.getElementById("ina219-module");
      this.ina219LabelEl = document.getElementById("ina219-label");
      this.ina219BusSlider = document.getElementById("ina219-bus-slider");
      this.ina219CurrentSlider = document.getElementById("ina219-current-slider");
      this.ina219BusReadout = document.getElementById("ina219-bus-readout");
      this.ina219CurrentReadout = document.getElementById("ina219-current-readout");
      this.ina219PowerReadout = document.getElementById("ina219-power-readout");
      this.ina219ShuntReadout = document.getElementById("ina219-shunt-readout");
      this.ina219State = { bus_mv: 5000, current_ma: 0 };
      this.ina219SendState = { bus_mv: 5000, current_ma: 0, lastSentAt: 0, timerId: null };
      this._ina219ActiveDragField = null;
      this._lastIna219Addr = null;

      // Phase P3 (§35.6): DS18B20 (1-Wire, 1..4 probes) & WS2812 (NeoPixel, 1..64 LEDs)
      this.ds18b20ModuleEl = document.getElementById("ds18b20-module");
      this.ds18b20LabelEl = document.getElementById("ds18b20-label");
      this.ds18b20RomSelect = document.getElementById("ds18b20-rom-select");
      this.ds18b20RowsEl = document.getElementById("ds18b20-rows");
      this.ds18b20Sensors = 1;
      this.ds18b20Pullup = true;
      this.ds18b20Temps = [25000];
      this.ds18b20Roms = [this._defaultDs18b20Rom(0)];
      this.ds18b20SelectedId = 0;
      this.ds18b20RowEls = [];
      this.ds18b20Sliders = [];
      this.ds18b20Readouts = [];
      this.ds18b20SendStates = Array.from({ length: 4 }, () => ({
        lastTemp: 25000,
        lastSentAt: 0,
        timerId: null,
      }));
      this._ds18b20ActiveDragId = null;
      this._lastOneWireKey = null;
      this._ds18b20FeatureSupported = true;

      this.ws2812ModuleEl = document.getElementById("ws2812-module");
      this.ws2812LabelEl = document.getElementById("ws2812-label");
      this.ws2812StatusPillEl = document.getElementById("ws2812-status-pill");
      this.ws2812UnsupportedNoteEl = document.getElementById("ws2812-unsupported-note");
      this.ws2812GridEl = document.getElementById("ws2812-grid");
      this.ws2812Count = 8;
      this.ws2812Pixels = new Array(8).fill("000000");
      this.ws2812RenderedPixels = new Array(8).fill("");
      this.ws2812PixelEls = [];
      this.ws2812LastTs = 0;
      this._ws2812LastFlushMs = 0;
      this._ws2812RafId = null;
      this._ws2812TimerId = null;
      this._ws2812Dirty = false;
      this._lastWs2812Key = null;

      // Phase P4.0 (§42.8): MAX7219 (1..4 8x8 SPI matrix) & MCP3008 (8-ch 10-bit SPI ADC)
      this.max7219ModuleEl = document.getElementById("max7219-module");
      this.max7219LabelEl = document.getElementById("max7219-label");
      this.max7219StatusPillEl = document.getElementById("max7219-status-pill");
      this.max7219UnsupportedNoteEl = document.getElementById("max7219-unsupported-note");
      this.max7219GridEl = document.getElementById("max7219-grid");
      this.max7219Count = 1;
      this.max7219Mods = [{ rows: "0000000000000000", intensity: 0 }];
      this.max7219RenderedRows = [""];
      this.max7219RenderedInt = [-1];
      this.max7219PixelEls = [];
      this.max7219LastTs = 0;
      this._max7219LastFlushMs = 0;
      this._max7219RafId = null;
      this._max7219TimerId = null;
      this._max7219Dirty = false;
      this._lastMax7219Key = null;

      this.mcp3008ModuleEl = document.getElementById("mcp3008-module");
      this.mcp3008LabelEl = document.getElementById("mcp3008-label");
      this.mcp3008VrefPillEl = document.getElementById("mcp3008-vref-pill");
      this.mcp3008RowsEl = document.getElementById("mcp3008-rows");
      this.mcp3008VrefMv = 3300;
      this.mcp3008State = { ch0: 0, ch1: 0, ch2: 0, ch3: 0, ch4: 0, ch5: 0, ch6: 0, ch7: 0 };
      this.mcp3008SendState = { ch0: 0, ch1: 0, ch2: 0, ch3: 0, ch4: 0, ch5: 0, ch6: 0, ch7: 0, lastSentAt: 0, timerId: null };
      this.mcp3008Sliders = {};
      this.mcp3008Readouts = {};
      this.mcp3008QuickBtns = [];
      this._mcp3008ActiveDragCh = null;
      this._mcp3008PointerDragCh = null;
      this._mcp3008KeyNavCh = null;
      this._mcp3008LastKeyAt = new Array(8).fill(0);
      this._mcp3008PendingAck = new Array(8).fill(null);
      this._mcp3008VisualRafId = null;
      this._mcp3008VisualDirty = false;
      this._mcp3008FeatureSupported = true;
      this._lastMcp3008Key = null;

      this.adcValues = new Array(ADC_COUNT).fill(0);
      this.adcThrottleState = Array.from({ length: ADC_COUNT }, () => ({
        lastSentAt: 0,
        timerId: null,
        pendingVal: null,
      }));

      // Phase F1 (G1): track indexed sensor widget values by instance.id so shifting slots preserves values
      this.instanceSensorState = new Map();
      this.slotInstanceIds = {
        hx711: [null, null],
        adc: new Array(ADC_COUNT).fill(null),
        buttons: new Array(BTN_COUNT).fill(null),
      };
      this.visualChangeListener = null;

      this.oledCanvas = document.getElementById("oled-canvas");
      this.oledCtx = this.oledCanvas.getContext("2d");
      this.oledImageData = this.oledCtx.createImageData(OLED_W, OLED_H);
      this.oledBytes = new Uint8Array(OLED_BYTES);
      this.oledFrameCounterEl = document.getElementById("oled-frames");
      this.oledFrames = 0;
      this.pendingOledHex = null;
      this.oledRafId = null;
      this.pwrLedEl = document.getElementById("pwr-led");

      this._initLeds();
      this._initButtons();
      this._initAdc();
      this._initSeg7();
      this._initBuzzer();
      this._initTemp();
      this._initLcd();
      this._initDht();
      this._initServos();
      this._initHcsr04();
      this._initHx711();
      this._initDs3231();
      this._initMotors();
      this._initSteppers();
      this._initSr595();
      this._initEncoders();
      this._initKeypad();
      this._initJoysticks();
      this._initBme280();
      this._initBh1750();
      this._initAds1115();
      this._initIna219();
      this._initDs18b20();
      this._initWs2812();
      this._initMax7219();
      this._initMcp3008();
      this._initKeyboardShortcuts();
      this.clearOled();
    }

    _initLeds() {
      const bank = document.getElementById("led-bank");
      bank.innerHTML = "";

      for (let i = 0; i < LED_COUNT; i++) {
        const slot = document.createElement("div");
        slot.className = "led-slot";
        slot.dataset.pin = String(i);

        const dome = document.createElement("div");
        dome.className = "led-dome";

        const pinLabel = document.createElement("span");
        pinLabel.className = "led-pin-label";
        pinLabel.textContent = `GPIO${i}`;

        const valLabel = document.createElement("span");
        valLabel.className = "led-value-label";
        valLabel.textContent = "OFF";

        slot.append(dome, pinLabel, valLabel);
        bank.appendChild(slot);
        this.ledSlots.push({ slot, dome, pinLabel, valLabel });
      }
    }

    _initButtons() {
      const bank = document.getElementById("button-bank");
      bank.innerHTML = "";

      for (let i = 0; i < BTN_COUNT; i++) {
        const unit = document.createElement("div");
        unit.className = "hw-btn-unit";

        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "tactile-btn";
        btn.dataset.btnId = String(i);
        btn.setAttribute("aria-pressed", "false");
        btn.setAttribute("aria-label", `Nút nhấn BTN ${i} (phím ${i + 1})`);

        const cap = document.createElement("span");
        cap.className = "tactile-cap";
        cap.textContent = `BTN ${i}`;

        const keyBadge = document.createElement("span");
        keyBadge.className = "tactile-key";
        keyBadge.textContent = i < 4 ? `Key ${i + 1}` : `Slot ${i}`;

        btn.append(cap, keyBadge);
        if (i >= 4) unit.hidden = true;

        const isToggleMode = () => Boolean(this.btnMeta[i]?.detect && this.btnMeta[i]?.detectMode !== "hold");

        btn.addEventListener("pointerdown", (e) => {
          if (e.button !== 0 && e.pointerType === "mouse") return;
          e.preventDefault();
          if (isToggleMode()) {
            btn._toggledOnPointerDown = true;
            this.toggleButtonState(i);
            return;
          }
          this._setButtonState(i, 1);
        });

        btn.addEventListener("click", () => {
          if (btn._toggledOnPointerDown) {
            btn._toggledOnPointerDown = false;
            return;
          }
          if (isToggleMode()) {
            this.toggleButtonState(i);
          }
        });

        const release = () => {
          if (isToggleMode()) return; // Toggle digital sensors stay latched (§20.2, §31.2)
          this._setButtonState(i, 0);
        };
        btn.addEventListener("pointerup", release);
        btn.addEventListener("pointercancel", release);
        btn.addEventListener("pointerleave", release);

        unit.appendChild(btn);
        bank.appendChild(unit);
        this.btnUnitEls.push(unit);
        this.btnElements.push(btn);
        this.btnCapElements.push(cap);
        this.btnKeyElements.push(keyBadge);
      }

      window.addEventListener("blur", () => {
        for (let i = 0; i < BTN_COUNT; i++) {
          if (this.btnMeta[i]?.detect && this.btnMeta[i]?.detectMode !== "hold") continue;
          this._setButtonState(i, 0);
        }
        for (let j = 0; j < this.joystickStates.length; j++) {
          if (this.joystickStates[j]?.sw) {
            this.setJoystickState(j, { sw: 0 }, { send: true, immediate: true });
          }
        }
      });
    }

    setExternalKeypadHoverChecker(fn) {
      this._externalKeypadHoverFn = typeof fn === "function" ? fn : null;
    }

    _isKeypadKeyboardActive() {
      const wiredVisible = Boolean(this.keypadModuleEl && !this.keypadModuleEl.hidden);
      if (!wiredVisible) return false;
      if (this._keypadPointerInside) return true;
      if (document.activeElement && this.keypadModuleEl.contains(document.activeElement)) return true;
      if (this._externalKeypadHoverFn && this._externalKeypadHoverFn()) return true;
      return false;
    }

    _normalizeKeypadKey(rawKey) {
      if (typeof rawKey !== "string" || rawKey.length !== 1) return null;
      const up = rawKey.toUpperCase();
      if ("0123456789ABCD*#".includes(up)) return up;
      return null;
    }

    _initKeyboardShortcuts() {
      window.addEventListener("keydown", (e) => {
        if (e.repeat || e.ctrlKey || e.metaKey || e.altKey) return;
        if (this.isShortcutBlocked()) return;

        // Phase F6 (§21.6): computer keyboard 0-9 A-D * # when pointing at keypad (supports multi-key)
        const kpKey = this._normalizeKeypadKey(e.key);
        if (kpKey && this._isKeypadKeyboardActive()) {
          e.preventDefault();
          this.keypadKbHeldKeys.add(kpKey);
          this.setKeypadKey(kpKey, true, { send: true });
          return;
        }

        const idx = ["1", "2", "3", "4"].indexOf(e.key);
        if (idx !== -1) {
          e.preventDefault();
          if (this.btnMeta[idx]?.detect && this.btnMeta[idx]?.detectMode !== "hold") {
            this.toggleButtonState(idx);
          } else {
            this._setButtonState(idx, 1);
          }
        }
      });

      window.addEventListener("keyup", (e) => {
        const codeChar = typeof e.code === "string" ? e.code.replace(/^(Digit|Key|Numpad)/, "") : "";
        const kpKey = this._normalizeKeypadKey(e.key) || this._normalizeKeypadKey(codeChar);
        if (kpKey && this.keypadKbHeldKeys.has(kpKey)) {
          this.keypadKbHeldKeys.delete(kpKey);
          this.setKeypadKey(kpKey, false, { send: true });
          return;
        }

        const idx = ["1", "2", "3", "4"].indexOf(e.key);
        if (idx !== -1) {
          if (this.btnMeta[idx]?.detect && this.btnMeta[idx]?.detectMode !== "hold") return;
          this._setButtonState(idx, 0);
        }
      });

      window.addEventListener("blur", () => {
        if (this.keypadKbHeldKeys.size > 0) {
          for (const k of Array.from(this.keypadKbHeldKeys)) {
            this.keypadKbHeldKeys.delete(k);
            this.setKeypadKey(k, false, { send: true });
          }
        }
      });
    }

    setVisualChangeListener(fn) {
      this.visualChangeListener = typeof fn === "function" ? fn : null;
    }

    _notifyVisual(ev) {
      if (this.visualChangeListener) this.visualChangeListener(ev);
    }

    _recordSlotInstanceValue(kind, idx, val) {
      const id = this.slotInstanceIds?.[kind]?.[idx];
      if (id) {
        this.instanceSensorState.set(id, val);
      }
    }

    setButtonState(id, state) {
      this._setButtonState(id, state);
    }

    toggleButtonState(id) {
      if (id < 0 || id >= BTN_COUNT) return;
      this._setButtonState(id, this.btnPressed[id] ? 0 : 1);
    }

    _setButtonState(id, state) {
      if (id < 0 || id >= BTN_COUNT) return;
      const pressed = state ? 1 : 0;
      const wasPressed = this.btnPressed[id];
      if (Boolean(pressed) === wasPressed) return;

      this.btnPressed[id] = Boolean(pressed);
      this._recordSlotInstanceValue("buttons", id, Boolean(pressed));
      this.btnElements[id].classList.toggle("pressed", Boolean(pressed));
      this.btnElements[id].setAttribute("aria-pressed", String(Boolean(pressed)));
      this._notifyVisual({ type: "btn", id, state: pressed });
      this.onSendEvent({ type: "btn", id, state: pressed });
    }

    _initAdc() {
      const bank = document.getElementById("adc-bank");
      bank.innerHTML = "";

      for (let ch = 0; ch < ADC_COUNT; ch++) {
        const card = document.createElement("div");
        card.className = "adc-channel";

        const topRow = document.createElement("div");
        topRow.className = "adc-row-top";

        const nameEl = document.createElement("span");
        nameEl.className = "adc-name";
        nameEl.textContent = `ADC ${ch}`;

        const readoutEl = document.createElement("span");
        readoutEl.className = "adc-readout";

        topRow.append(nameEl, readoutEl);

        const controls = document.createElement("div");
        controls.className = "adc-controls";

        const knob = document.createElement("div");
        knob.className = "pot-knob";
        knob.setAttribute("aria-hidden", "true");

        const slider = document.createElement("input");
        slider.type = "range";
        slider.className = "adc-slider";
        slider.min = "0";
        slider.max = String(ADC_MAX);
        slider.step = "1";
        slider.value = "0";
        slider.setAttribute("aria-label", `Biến trở ADC ${ch}`);

        controls.append(knob, slider);
        card.append(topRow, controls);
        if (ch >= 2) card.hidden = true;
        bank.appendChild(card);

        this.adcCardEls.push(card);
        this.adcSliders.push(slider);
        this.adcNameEls.push(nameEl);
        this.adcReadouts.push(readoutEl);
        this.adcKnobs.push(knob);

        this._updateAdcVisual(ch, 0);

        slider.addEventListener("input", () => {
          const rawSlider = Number(slider.value);
          const meta = this.adcMeta[ch];
          const val = meta?.analog ? analogPhysicalToAdc(rawSlider, meta.analog) : Math.max(0, Math.min(ADC_MAX, Math.round(rawSlider)));
          this.adcValues[ch] = val;
          this._recordSlotInstanceValue("adc", ch, val);
          this._updateAdcVisual(ch, val, meta?.analog ? rawSlider : null);
          this._notifyVisual({ type: "adc", ch, val });
          this._scheduleAdcSend(ch, val);
        });

        slider.addEventListener("change", () => {
          const rawSlider = Number(slider.value);
          const meta = this.adcMeta[ch];
          const val = meta?.analog ? analogPhysicalToAdc(rawSlider, meta.analog) : Math.max(0, Math.min(ADC_MAX, Math.round(rawSlider)));
          this.adcValues[ch] = val;
          this._recordSlotInstanceValue("adc", ch, val);
          this._updateAdcVisual(ch, val, meta?.analog ? rawSlider : null);
          this._notifyVisual({ type: "adc", ch, val });
          this._flushAdcSend(ch, val);
        });
      }
    }

    _scaleAdcDisplay(val, bits) {
      const clamped = Math.max(0, Math.min(ADC_MAX, Math.round(Number(val) || 0)));
      if (bits === 16) return ((clamped << 4) | (clamped >> 8)) & 0xffff;
      if (bits === 14) return ((clamped << 2) | (clamped >> 10)) & 0x3fff;
      if (bits === 10) return Math.max(0, Math.min(1023, Math.round((clamped * 1023) / ADC_MAX)));
      if (bits === 8) return (clamped >> 4) & 0xff;
      return clamped;
    }

    _updateAdcVisual(ch, val, physOverride = null) {
      const meta = this.adcMeta[ch];
      const bits = Number(this.adcBits) > 0 ? this.adcBits : 12;
      const dispVal = this._scaleAdcDisplay(val, bits);
      if (meta?.analog) {
        const phys = physOverride !== null && Number.isFinite(Number(physOverride))
          ? Number(physOverride)
          : adcToAnalogPhysical(val, meta.analog);
        const unit = meta.analog.unit || "";
        const physStr = Math.round(phys);
        this.adcReadouts[ch].textContent = `${physStr} ${unit} · ADC ${dispVal}`;
        this.adcReadouts[ch].dataset.adcBits = String(bits);
        this.adcReadouts[ch].dataset.adcVal = String(dispVal);
        const lo = Number(meta.analog.min);
        const hi = Number(meta.analog.max);
        const ratio = hi !== lo ? Math.max(0, Math.min(1, (phys - lo) / (hi - lo))) : 0;
        const deg = -135 + ratio * 270;
        this.adcKnobs[ch].style.setProperty("--knob-deg", `${deg.toFixed(1)}deg`);
        return;
      }
      const vref = Number(this.adcVref) > 0 ? this.adcVref : ADC_VREF;
      const voltage = ((val * vref) / ADC_MAX).toFixed(2);
      const padWidth = bits >= 14 ? 5 : 4;
      this.adcReadouts[ch].textContent = `${String(dispVal).padStart(padWidth, "0")} (${voltage}V)`;
      this.adcReadouts[ch].dataset.adcBits = String(bits);
      this.adcReadouts[ch].dataset.adcVal = String(dispVal);
      if (bits === 10) {
        this.adcReadouts[ch].dataset.adc10 = String(dispVal);
      } else {
        delete this.adcReadouts[ch].dataset.adc10;
      }
      this.adcReadouts[ch].dataset.adcVref = String(vref);
      const deg = -135 + (val / ADC_MAX) * 270;
      this.adcKnobs[ch].style.setProperty("--knob-deg", `${deg.toFixed(1)}deg`);
    }

    setAdcPhysical(ch, physVal, { send = true, immediate = true } = {}) {
      const idx = Number(ch);
      if (!Number.isInteger(idx) || idx < 0 || idx >= ADC_COUNT) return;
      const meta = this.adcMeta[idx];
      const phys = Number(physVal);
      const val = meta?.analog ? analogPhysicalToAdc(phys, meta.analog) : Math.max(0, Math.min(ADC_MAX, Math.round(phys || 0)));
      this.adcValues[idx] = val;
      this._recordSlotInstanceValue("adc", idx, val);
      if (this.adcSliders[idx]) {
        this.adcSliders[idx].value = String(meta?.analog ? phys : val);
      }
      this._updateAdcVisual(idx, val, meta?.analog ? phys : null);
      this._notifyVisual({ type: "adc", ch: idx, val });
      if (send) {
        if (immediate) this._flushAdcSend(idx, val);
        else this._scheduleAdcSend(idx, val);
      }
    }

    _scheduleAdcSend(ch, val) {
      const state = this.adcThrottleState[ch];
      const now = performance.now();
      const elapsed = now - state.lastSentAt;

      if (elapsed >= ADC_THROTTLE_MS) {
        if (state.timerId !== null) {
          clearTimeout(state.timerId);
          state.timerId = null;
        }
        state.lastSentAt = now;
        state.pendingVal = null;
        this.onSendEvent({ type: "adc", ch, val });
        return;
      }

      state.pendingVal = val;
      if (state.timerId === null) {
        const waitMs = Math.max(1, ADC_THROTTLE_MS - elapsed);
        state.timerId = setTimeout(() => {
          state.timerId = null;
          if (state.pendingVal !== null) {
            const v = state.pendingVal;
            state.pendingVal = null;
            state.lastSentAt = performance.now();
            this.onSendEvent({ type: "adc", ch, val: v });
          }
        }, waitMs);
      }
    }

    _flushAdcSend(ch, val) {
      const state = this.adcThrottleState[ch];
      if (state.timerId !== null) {
        clearTimeout(state.timerId);
        state.timerId = null;
      }
      state.pendingVal = null;
      state.lastSentAt = performance.now();
      this.onSendEvent({ type: "adc", ch, val });
    }

    getAdcValues() {
      return [...this.adcValues];
    }

    setPowerLed(on) {
      if (this.pwrLedEl) {
        this.pwrLedEl.classList.toggle("on", Boolean(on));
      }
    }

    _renderLedSlot(pin) {
      if (pin < 0 || pin >= LED_COUNT) return;
      const entry = this.ledSlots[pin];
      const meta = this.ledMeta[pin];
      const raw = this.ledRaw[pin] ? 1 : 0;
      const seen = Boolean(this.ledSeen[pin]);
      const isRelay = meta?.type === "relay" || meta?.activeLevel === 0;
      if (isRelay) {
        const closed = seen ? raw === 0 : false;
        entry.slot.classList.add("is-relay");
        entry.slot.classList.toggle("is-active", closed);
        entry.slot.dataset.relayState = closed ? "closed" : "open";
        entry.dome.style.setProperty("--brightness", closed ? "1" : "0");
        entry.valLabel.textContent = closed ? "ĐÓNG" : "MỞ";
        return;
      }
      entry.slot.classList.remove("is-relay");
      delete entry.slot.dataset.relayState;
      const activeLow = Boolean(this.ledProfileActiveLow[pin]);
      const lit = activeLow ? (seen ? raw === 0 : false) : raw === 1;
      entry.dome.style.setProperty("--brightness", lit ? "1" : "0");
      entry.valLabel.textContent = lit ? "ON" : "OFF";
      entry.slot.classList.toggle("is-active", lit);
    }

    setGpio(pin, val, { markSeen = true } = {}) {
      if (pin < 0 || pin >= LED_COUNT) return;
      this.ledRaw[pin] = val ? 1 : 0;
      if (markSeen) this.ledSeen[pin] = true;
      this._renderLedSlot(pin);
    }

    setPwm(pin, duty) {
      if (pin < 0 || pin >= LED_COUNT) return;
      const clamped = Math.max(0, Math.min(255, Number(duty) || 0));
      this.ledSeen[pin] = true;
      const meta = this.ledMeta[pin];
      const activeLow = meta?.type === "relay" || meta?.activeLevel === 0 || Boolean(this.ledProfileActiveLow[pin]);
      const effectiveDuty = activeLow ? 255 - clamped : clamped;
      const brightness = effectiveDuty / 255;
      const entry = this.ledSlots[pin];
      entry.dome.style.setProperty("--brightness", brightness.toFixed(4));
      entry.valLabel.textContent = `PWM ${clamped}`;
      entry.slot.classList.toggle("is-active", effectiveDuty > 0);
    }

    clearOled() {
      if (this.oledRafId !== null) {
        cancelAnimationFrame(this.oledRafId);
        this.oledRafId = null;
      }
      this.pendingOledHex = null;

      const px = this.oledImageData.data;
      for (let i = 0; i < px.length; i += 4) {
        px[i] = 2;
        px[i + 1] = 8;
        px[i + 2] = 13;
        px[i + 3] = 255;
      }
      this.oledCtx.putImageData(this.oledImageData, 0, 0);
      this.oledFrames = 0;
      this.oledFrameCounterEl.textContent = "Frames: 0";
    }

    /**
     * Queue OLED 128x64 framebuffer from 2048 hex chars (row_major_msb),
     * drawing only the newest frame once per requestAnimationFrame.
     * @param {string} hexData
     */
    renderOled(hexData) {
      if (typeof hexData !== "string" || hexData.length !== OLED_BYTES * 2) return;
      this.pendingOledHex = hexData;
      this.oledFrames += 1;

      if (this.oledRafId === null) {
        this.oledRafId = requestAnimationFrame(() => this._flushOledFrame());
      }
    }

    _flushOledFrame() {
      this.oledRafId = null;
      const hexData = this.pendingOledHex;
      this.pendingOledHex = null;
      if (!hexData) return;

      const bytes = this.oledBytes;
      for (let i = 0; i < OLED_BYTES; i++) {
        const hi = hexNibble(hexData.charCodeAt(i * 2));
        const lo = hexNibble(hexData.charCodeAt(i * 2 + 1));
        if (hi < 0 || lo < 0) return; // Ignore malformed hex
        bytes[i] = (hi << 4) | lo;
      }

      const px = this.oledImageData.data;
      for (let y = 0; y < OLED_H; y++) {
        for (let x = 0; x < OLED_W; x++) {
          const byteIndex = y * 16 + (x >> 3);
          const isOn = (bytes[byteIndex] >> (7 - (x & 7))) & 1;
          const offset = (y * OLED_W + x) * 4;

          if (isOn) {
            px[offset] = 68;
            px[offset + 1] = 232;
            px[offset + 2] = 255;
            px[offset + 3] = 255;
          } else {
            px[offset] = 2;
            px[offset + 1] = 8;
            px[offset + 2] = 13;
            px[offset + 3] = 255;
          }
        }
      }

      this.oledCtx.putImageData(this.oledImageData, 0, 0);
      this.oledFrameCounterEl.textContent = `Frames: ${this.oledFrames}`;
      this._notifyVisual({ type: "oled" });
    }

    /* ---------- Phase C: 4-Digit 7-Segment LED (SVG) ---------- */
    _initSeg7() {
      if (!this.seg7DisplayEl) return;
      const NS = "http://www.w3.org/2000/svg";
      const svg = document.createElementNS(NS, "svg");
      svg.setAttribute("viewBox", "0 0 218 58");
      svg.setAttribute("class", "seg7-svg");
      svg.setAttribute("aria-hidden", "true");

      // Classic beveled 7-segment polygon coordinates inside a 36x52 digit box
      const SEG_POLYS = {
        a: "7,4 29,4 26,9 10,9",
        b: "30,5 34,9 32,26 27,28 25,24 27,10",
        c: "27,30 32,32 30,49 26,53 24,48 25,34",
        d: "7,53 25,53 23,48 10,48",
        e: "5,32 10,30 9,47 5,52 2,48 3,34",
        f: "6,9 11,10 10,24 7,28 3,26 4,11",
        g: "8,28 11,25 25,25 28,28 25,31 11,31",
      };
      const SEG_NAMES = ["a", "b", "c", "d", "e", "f", "g"];
      const DIGIT_X = [4, 52, 114, 162];

      this.seg7DigitEls = [];
      this.seg7ColonEls = [];

      for (let d = 0; d < 4; d++) {
        const g = document.createElementNS(NS, "g");
        g.setAttribute("transform", `translate(${DIGIT_X[d]}, 2)`);

        const segs = {};
        for (const name of SEG_NAMES) {
          const poly = document.createElementNS(NS, "polygon");
          poly.setAttribute("points", SEG_POLYS[name]);
          poly.setAttribute("class", "seg7-seg");
          poly.dataset.digit = String(d);
          poly.dataset.seg = name;
          g.appendChild(poly);
          segs[name] = poly;
        }

        // Bit7 of digits 0, 2, 3 is decimal point (dp); bit7 of digit 1 is colon
        let dp = null;
        if (d !== 1) {
          dp = document.createElementNS(NS, "circle");
          dp.setAttribute("cx", "39");
          dp.setAttribute("cy", "50");
          dp.setAttribute("r", "3");
          dp.setAttribute("class", "seg7-seg");
          dp.dataset.digit = String(d);
          dp.dataset.seg = "dp";
          g.appendChild(dp);
        }

        svg.appendChild(g);
        this.seg7DigitEls.push({ segs, dp });
      }

      // Colon (2 dots) between digit 1 and digit 2
      for (const cy of [18, 38]) {
        const dot = document.createElementNS(NS, "circle");
        dot.setAttribute("cx", "103");
        dot.setAttribute("cy", String(cy));
        dot.setAttribute("r", "3.2");
        dot.setAttribute("class", "seg7-colon");
        dot.dataset.colon = "1";
        svg.appendChild(dot);
        this.seg7ColonEls.push(dot);
      }

      this.seg7DisplayEl.textContent = "";
      this.seg7DisplayEl.appendChild(svg);
    }

    /**
     * Update 4-digit 7-segment display from 8 hex chars + on flag (PROJECT_SPEC §11.2).
     * bit0..6 = a..g; bit7 of byte 1 = colon; bit7 of bytes 0,2,3 = decimal point.
     */
    setSeg7(hexData, on) {
      if (!this.seg7DigitEls.length) return;
      const SEG_NAMES = ["a", "b", "c", "d", "e", "f", "g"];
      const isLit = Boolean(on);

      if (!isLit || typeof hexData !== "string" || hexData.length !== 8) {
        if (!isLit) {
          for (let d = 0; d < 4; d++) {
            const entry = this.seg7DigitEls[d];
            for (const name of SEG_NAMES) entry.segs[name].classList.remove("on");
            if (entry.dp) entry.dp.classList.remove("on");
          }
          for (const dot of this.seg7ColonEls) dot.classList.remove("on");
        }
        return;
      }

      const bytes = [0, 0, 0, 0];
      for (let d = 0; d < 4; d++) {
        const hi = hexNibble(hexData.charCodeAt(d * 2));
        const lo = hexNibble(hexData.charCodeAt(d * 2 + 1));
        if (hi < 0 || lo < 0) return;
        bytes[d] = (hi << 4) | lo;
      }

      for (let d = 0; d < 4; d++) {
        const byte = bytes[d];
        const entry = this.seg7DigitEls[d];
        for (let bit = 0; bit < 7; bit++) {
          entry.segs[SEG_NAMES[bit]].classList.toggle("on", Boolean((byte >> bit) & 1));
        }
        if (d === 1) {
          const colonOn = Boolean(byte & 0x80);
          for (const dot of this.seg7ColonEls) dot.classList.toggle("on", colonOn);
        } else if (entry.dp) {
          entry.dp.classList.toggle("on", Boolean(byte & 0x80));
        }
      }
    }

    /* ---------- Phase C: Buzzer + WebAudio ---------- */
    _initBuzzer() {
      this._publishAudioState();

      if (this.btnBuzzerAudio) {
        this.btnBuzzerAudio.addEventListener("click", () => {
          this.setAudioEnabled(!this.audioEnabled);
        });
      }

      document.addEventListener("visibilitychange", () => {
        if (document.hidden) {
          this._stopOscillator();
        } else if (this.audioEnabled && this.currentToneFreq > 0) {
          this._syncOscillator(this.currentToneFreq);
        }
      });
    }

    _publishAudioState() {
      window.__vhalAudioState = {
        enabled: this.audioEnabled,
        active: Boolean(this.oscillator),
        freq: this.oscillator ? this.currentToneFreq : 0,
        oscillatorType: this.oscillator ? this.oscillator.type : null,
        hasOscillator: Boolean(this.oscillator),
      };
    }

    setAudioEnabled(enabled) {
      this.audioEnabled = Boolean(enabled);
      if (this.btnBuzzerAudio) {
        this.btnBuzzerAudio.classList.toggle("active", this.audioEnabled);
        this.btnBuzzerAudio.setAttribute("aria-pressed", String(this.audioEnabled));
        this.btnBuzzerAudio.textContent = this.audioEnabled ? "Tắt âm thanh" : "Bật âm thanh";
      }

      if (this.audioEnabled && this.currentToneFreq > 0 && !document.hidden) {
        this._syncOscillator(this.currentToneFreq);
      } else {
        this._stopOscillator();
      }
    }

    _syncOscillator(freq) {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (!AudioCtx) {
        this._publishAudioState();
        return;
      }

      try {
        if (!this.audioCtx) {
          this.audioCtx = new AudioCtx();
        }
        if (this.audioCtx.state === "suspended") {
          this.audioCtx.resume().catch(() => {});
        }
        if (!this.gainNode) {
          this.gainNode = this.audioCtx.createGain();
          this.gainNode.gain.value = 0.05;
          this.gainNode.connect(this.audioCtx.destination);
        }
        if (!this.oscillator) {
          this.oscillator = this.audioCtx.createOscillator();
          this.oscillator.type = "square";
          this.oscillator.frequency.setValueAtTime(freq, this.audioCtx.currentTime);
          this.oscillator.connect(this.gainNode);
          this.oscillator.start();
        } else {
          this.oscillator.frequency.setTargetAtTime(freq, this.audioCtx.currentTime, 0.015);
        }
      } catch (_err) {
        this._stopOscillator();
      }
      this._publishAudioState();
    }

    _stopOscillator() {
      if (this.oscillator) {
        try {
          this.oscillator.stop();
        } catch (_err) {
          // Already stopped
        }
        try {
          this.oscillator.disconnect();
        } catch (_err) {
          // Ignore disconnect errors
        }
        this.oscillator = null;
      }
      this._publishAudioState();
    }

    muteAudio() {
      this._stopOscillator();
    }

    setTone(freq) {
      const f = Math.max(0, Math.round(Number(freq) || 0));
      this.currentToneFreq = f;

      if (this.buzzerFreqEl) {
        this.buzzerFreqEl.textContent = f > 0 ? `${f} Hz` : "Im lặng";
      }
      if (this.buzzerVisualEl) {
        this.buzzerVisualEl.classList.toggle("ringing", f > 0);
      }

      if (f > 0 && this.audioEnabled && !document.hidden) {
        this._syncOscillator(f);
      } else {
        this._stopOscillator();
      }
    }

    /* ---------- Phase C: Temperature Sensor (LM75) ---------- */
    _initTemp() {
      if (!this.tempSliderEl) return;

      const updateVisual = (celsius) => {
        if (this.tempReadoutEl) {
          this.tempReadoutEl.textContent = `${celsius.toFixed(1)} °C`;
        }
      };

      updateVisual(25.0);

      this.tempSliderEl.addEventListener("input", () => {
        const celsius = Number(this.tempSliderEl.value);
        const val = Math.round(celsius * 1000);
        this.tempMc = val;
        updateVisual(celsius);
        this._scheduleTempSend(val);
      });

      this.tempSliderEl.addEventListener("change", () => {
        const celsius = Number(this.tempSliderEl.value);
        const val = Math.round(celsius * 1000);
        this.tempMc = val;
        updateVisual(celsius);
        this._flushTempSend(val);
      });
    }

    _scheduleTempSend(val) {
      const state = this.tempThrottleState;
      const now = performance.now();
      const elapsed = now - state.lastSentAt;

      if (elapsed >= ADC_THROTTLE_MS) {
        if (state.timerId !== null) {
          clearTimeout(state.timerId);
          state.timerId = null;
        }
        state.lastSentAt = now;
        state.pendingVal = null;
        this.onSendEvent({ type: "temp", val });
        return;
      }

      state.pendingVal = val;
      if (state.timerId === null) {
        const waitMs = Math.max(1, ADC_THROTTLE_MS - elapsed);
        state.timerId = setTimeout(() => {
          state.timerId = null;
          if (state.pendingVal !== null) {
            const v = state.pendingVal;
            state.pendingVal = null;
            state.lastSentAt = performance.now();
            this.onSendEvent({ type: "temp", val: v });
          }
        }, waitMs);
      }
    }

    _flushTempSend(val) {
      const state = this.tempThrottleState;
      if (state.timerId !== null) {
        clearTimeout(state.timerId);
        state.timerId = null;
      }
      state.pendingVal = null;
      state.lastSentAt = performance.now();
      this.onSendEvent({ type: "temp", val });
    }

    getTempMc() {
      return this.tempMc;
    }

    _syncAdcSubtitle() {
      if (!this.adcSubEl) return;
      const vref = Number(this.adcVref) > 0 ? this.adcVref : ADC_VREF;
      const bits = Number(this.adcBits) > 0 ? this.adcBits : 12;
      const maxVal = (1 << bits) - 1;
      this.adcSubEl.textContent = `${bits}-bit (0..${maxVal} • ${vref.toFixed(2)}V)`;
    }

    applyProfile(profile, { forceShowPhaseC = false } = {}) {
      this.adcVref = Number(profile?.logic_v) > 0 ? Number(profile.logic_v) : ADC_VREF;
      this.adcBits = Number(profile?.specs?.adc_bits) > 0 ? Number(profile.specs.adc_bits) : 12;
      this._syncAdcSubtitle();
      for (let ch = 0; ch < ADC_COUNT; ch++) {
        if (this.adcReadouts[ch]) this._updateAdcVisual(ch, this.adcValues[ch] || 0);
      }
      if (!profile) {
        if (this.boardTitleEl) this.boardTitleEl.textContent = "VHAL-DEVBOARD REV 1.0";
        if (this.boardSubEl) this.boardSubEl.textContent = "VIRTUAL PERIPHERAL SANDBOX";
        if (this.oledStatusEl) this.oledStatusEl.textContent = "128×64 • row_major_msb";
        if (this.oledI2cLabelEl) {
          this.oledI2cLabelEl.textContent = "VCC • GND • SCL • SDA";
          this.oledI2cLabelEl.title = "";
        }

        for (let i = 0; i < LED_COUNT; i++) {
          const label = `GPIO${i}`;
          this.ledProfileActiveLow[i] = false;
          this.ledSlots[i].pinLabel.textContent = label;
          this.ledSlots[i].pinLabel.title = label;
          this.ledSlots[i].slot.title = label;
          this._renderLedSlot(i);
        }
        for (let i = 0; i < BTN_COUNT; i++) {
          const label = `BTN ${i}`;
          this.btnCapElements[i].textContent = label;
          this.btnElements[i].title = label;
          this.btnElements[i].setAttribute("aria-label", `Nút nhấn ${label} (phím ${i + 1})`);
        }
        for (let ch = 0; ch < ADC_COUNT; ch++) {
          const label = `ADC ${ch}`;
          this.adcNameEls[ch].textContent = label;
          this.adcNameEls[ch].title = label;
        }

        if (this.seg7ModuleEl) this.seg7ModuleEl.hidden = !forceShowPhaseC;
        if (this.buzzerModuleEl) this.buzzerModuleEl.hidden = !forceShowPhaseC;
        if (this.tempModuleEl) this.tempModuleEl.hidden = !forceShowPhaseC;
        if (this.phaseCSectionEl) this.phaseCSectionEl.hidden = !forceShowPhaseC;
        if (forceShowPhaseC) {
          if (this.seg7LabelEl) this.seg7LabelEl.textContent = "TM1637 (Demo)";
          if (this.buzzerLabelEl) this.buzzerLabelEl.textContent = "Tone (Demo)";
          if (this.tempLabelEl) this.tempLabelEl.textContent = "LM75 @0x48 (Demo)";
        }
        return;
      }

      if (this.boardTitleEl) {
        this.boardTitleEl.textContent = profile.name || "VHAL-DEVBOARD REV 1.0";
        this.boardTitleEl.title = profile.name || "";
      }
      if (this.boardSubEl) {
        const fam = String(profile.family || "generic").toUpperCase();
        const lang = profile.lang === "cpp" ? "C++" : "C11";
        this.boardSubEl.textContent = `${fam} • ${lang} • VIRTUAL PERIPHERAL SANDBOX`;
      }
      if (this.oledStatusEl) {
        this.oledStatusEl.textContent = profile.oled
          ? `128×64 • ${profile.oled}`
          : "128×64 • row_major_msb";
      }
      if (this.oledI2cLabelEl) {
        const i2cLabel = profile.i2c?.label || "VCC • GND • SCL • SDA";
        this.oledI2cLabelEl.textContent = i2cLabel;
        this.oledI2cLabelEl.title = i2cLabel;
      }

      for (let i = 0; i < LED_COUNT; i++) {
        const meta = profile.leds?.[i];
        const label = meta?.label || `GPIO${i}`;
        this.ledProfileActiveLow[i] = Boolean(meta?.active_low);
        this.ledSlots[i].pinLabel.textContent = label;
        this.ledSlots[i].pinLabel.title = label;
        this.ledSlots[i].slot.title = meta?.active_low ? `LED${i}: ${label} (active-low)` : `LED${i}: ${label}`;
        this._setLedSlotColor(i, meta?.color || "");
        this._renderLedSlot(i);
      }

      for (let i = 0; i < BTN_COUNT; i++) {
        const meta = profile.buttons?.[i];
        const label = meta?.label || `BTN ${i}`;
        const isActiveLow = Boolean(meta?.default_active_low);
        this.btnCapElements[i].textContent = label;
        this.btnElements[i].dataset.activeLow = String(isActiveLow);
        this.btnElements[i].classList.toggle("is-board-user", /\bUSER\b|\bB1\b/i.test(label));
        this.btnElements[i].title = isActiveLow
          ? `${label} (kích mức thấp / active-low)`
          : `${label} (kích mức cao / active-high)`;
        this.btnElements[i].setAttribute("aria-label", `Nút nhấn ${label} (phím ${i + 1})`);
      }

      for (let ch = 0; ch < ADC_COUNT; ch++) {
        const label = profile.adc?.[ch]?.label || `ADC ${ch}`;
        this.adcNameEls[ch].textContent = label;
        this.adcNameEls[ch].title = label;
      }

      // Phase C peripherals: hide cleanly on old bridge profiles without seg7/buzzer/temp
      const hasSeg7 = Boolean(profile.seg7) || forceShowPhaseC;
      const hasBuzzer = Boolean(profile.buzzer) || forceShowPhaseC;
      const hasTemp = Boolean(profile.temp) || forceShowPhaseC;

      if (this.seg7ModuleEl) this.seg7ModuleEl.hidden = !hasSeg7;
      if (this.buzzerModuleEl) this.buzzerModuleEl.hidden = !hasBuzzer;
      if (this.tempModuleEl) this.tempModuleEl.hidden = !hasTemp;
      if (this.phaseCSectionEl) this.phaseCSectionEl.hidden = !(hasSeg7 || hasBuzzer || hasTemp);

      if (this.seg7LabelEl && hasSeg7) {
        const lbl = profile.seg7?.label || "TM1637";
        this.seg7LabelEl.textContent = lbl;
        this.seg7LabelEl.title = lbl;
      }
      if (this.buzzerLabelEl && hasBuzzer) {
        const lbl = profile.buzzer?.label || "Buzzer";
        this.buzzerLabelEl.textContent = lbl;
        this.buzzerLabelEl.title = lbl;
      }
      if (this.tempLabelEl && hasTemp) {
        const lbl = profile.temp?.label || "LM75 @0x48";
        this.tempLabelEl.textContent = lbl;
        this.tempLabelEl.title = lbl;
      }
    }

    setEmulatorBadge(emuLabel) {
      if (!this.emuBadgeEl) return;
      if (emuLabel) {
        this.emuBadgeEl.textContent = emuLabel;
        this.emuBadgeEl.title = `Đang chạy firmware thật trên ${emuLabel}`;
        this.emuBadgeEl.hidden = false;
      } else {
        this.emuBadgeEl.textContent = "";
        this.emuBadgeEl.title = "";
        this.emuBadgeEl.hidden = true;
      }
    }

    /**
     * Dim unsupported peripherals when running real firmware in an emulator.
     * Pass features=null in native/demo mode to restore all peripherals.
     * @param {string[] | null} features
     * @param {string} [emulatorLabel]
     */
    /* ---------- Phase E1.2 & F5: LCD 16x2 / 20x4 (HD44780) ---------- */
    _initLcd() {
      this._setLcdDims(2, 16, { redraw: false });
      this._drawLcd();
      this._notifyVisual({ type: "lcd" });
    }

    _setLcdDims(rows, cols, { redraw = true } = {}) {
      const nextRows = rows === 4 ? 4 : 2;
      const nextCols = cols === 20 ? 20 : 16;
      const changed = this.lcdDims.rows !== nextRows || this.lcdDims.cols !== nextCols;
      this.lcdDims = { rows: nextRows, cols: nextCols };
      const targetW = 1 + nextCols * 6 + 1;
      const targetH = 2 + nextRows * 9;
      if (this.lcdCanvas && (this.lcdCanvas.width !== targetW || this.lcdCanvas.height !== targetH)) {
        this.lcdCanvas.width = targetW;
        this.lcdCanvas.height = targetH;
      }
      if (this.lcdDisplayEl) {
        this.lcdDisplayEl.classList.toggle("is-lcd-2004", nextRows === 4 || nextCols === 20);
        this.lcdDisplayEl.dataset.lcdCols = String(nextCols);
        this.lcdDisplayEl.dataset.lcdRows = String(nextRows);
      }
      if (changed || !Array.isArray(this.lcdState.rows) || this.lcdState.rows.length !== nextRows) {
        const prevRows = Array.isArray(this.lcdState.rows) ? this.lcdState.rows : [];
        const newRows = [];
        for (let r = 0; r < nextRows; r++) {
          const buf = new Uint8Array(nextCols).fill(0x20);
          if (prevRows[r]) {
            buf.set(prevRows[r].subarray(0, Math.min(nextCols, prevRows[r].length)));
          }
          newRows.push(buf);
        }
        this.lcdState.rows = newRows;
      }
      if (redraw && changed) {
        this._drawLcd();
        this._notifyVisual({ type: "lcd", resized: true });
      }
    }

    _decodeHexBytes(hexStr, expectedLen) {
      const out = new Uint8Array(expectedLen).fill(0x20);
      if (typeof hexStr !== "string") return out;
      const n = Math.min(expectedLen, Math.floor(hexStr.length / 2));
      for (let i = 0; i < n; i++) {
        const hi = hexNibble(hexStr.charCodeAt(i * 2));
        const lo = hexNibble(hexStr.charCodeAt(i * 2 + 1));
        out[i] = hi >= 0 && lo >= 0 ? (hi << 4) | lo : 0x20;
      }
      return out;
    }

    _decodeLcdRowText(bytes) {
      let s = "";
      const len = bytes ? bytes.length : 16;
      for (let i = 0; i < len; i++) {
        const b = bytes[i];
        if (b >= 0x20 && b <= 0x7e) s += String.fromCharCode(b);
        else if (b === 0xdf) s += "°";
        else if (b < 8) s += String.fromCharCode(b);
        else s += "█";
      }
      return s.trimEnd();
    }

    setLcd(msg) {
      if (!msg || typeof msg !== "object") return;
      const rawRows = Array.isArray(msg.rows) ? msg.rows : [];
      const rowCount =
        rawRows.length > 2 || Number(msg.rows_count) === 4 || Number(msg.cols) === 20
          ? 4
          : rawRows.length === 2 && !this.hasLcd2004Wired
          ? 2
          : rawRows.length === 2
          ? 2
          : this.lcdDims.rows;
      const colCount =
        Number(msg.cols) === 20 ||
        rowCount === 4 ||
        rawRows.some((r) => typeof r === "string" && r.length > 32)
          ? 20
          : 16;
      const prevW = this.lcdCanvas ? this.lcdCanvas.width : 0;
      const prevH = this.lcdCanvas ? this.lcdCanvas.height : 0;
      this._setLcdDims(rowCount, colCount, { redraw: false });
      const resized = this.lcdCanvas && (this.lcdCanvas.width !== prevW || this.lcdCanvas.height !== prevH);

      const decodedRows = [];
      for (let r = 0; r < rowCount; r++) {
        decodedRows.push(this._decodeHexBytes(rawRows[r] || "", colCount));
      }
      this.lcdState.rows = decodedRows;
      if (typeof msg.cgram === "string" && msg.cgram.length >= 128) {
        this.lcdState.cgram = this._decodeHexBytes(msg.cgram, 64);
      }
      this.lcdState.bl = msg.bl ? 1 : 0;
      this.lcdState.on = msg.on ? 1 : 0;
      this.lcdState.cursor = Array.isArray(msg.cursor) && msg.cursor.length >= 3
        ? [Number(msg.cursor[0]) || 0, Number(msg.cursor[1]) || 0, Number(msg.cursor[2]) || 0]
        : [0, 0, 0];

      if (this.lcdDisplayEl) {
        this.lcdDisplayEl.classList.toggle("backlight-on", Boolean(this.lcdState.bl));
        const rowTexts = [];
        for (let r = 0; r < 4; r++) {
          if (r < rowCount) {
            const txt = this.lcdState.on ? this._decodeLcdRowText(this.lcdState.rows[r]) : "";
            this.lcdDisplayEl.dataset[`row${r}`] = txt;
            rowTexts.push(txt);
          } else {
            delete this.lcdDisplayEl.dataset[`row${r}`];
          }
        }
        this.lcdDisplayEl.setAttribute("aria-label", `LCD ${colCount}x${rowCount}: ${rowTexts.join(" | ")}`);
      }

      const needsBlink = Boolean(this.lcdState.on && (this.lcdState.cursor[2] & 2));
      if (needsBlink && this.lcdBlinkTimer === null) {
        this.lcdBlinkPhase = true;
        this.lcdBlinkTimer = setInterval(() => {
          this.lcdBlinkPhase = !this.lcdBlinkPhase;
          this._drawLcd();
        }, 500);
      } else if (!needsBlink && this.lcdBlinkTimer !== null) {
        clearInterval(this.lcdBlinkTimer);
        this.lcdBlinkTimer = null;
        this.lcdBlinkPhase = true;
      }

      this._drawLcd();
      this._notifyVisual({ type: "lcd", resized: Boolean(resized) });
    }

    _drawLcd() {
      if (!this.lcdCtx || !this.lcdCanvas) return;
      const ctx = this.lcdCtx;
      const w = this.lcdCanvas.width;
      const h = this.lcdCanvas.height;
      const bl = Boolean(this.lcdState.bl);
      const numRows = this.lcdDims.rows;
      const numCols = this.lcdDims.cols;

      // Background + dim cell grid
      ctx.fillStyle = bl ? "#7be34d" : "#112b18";
      ctx.fillRect(0, 0, w, h);

      const cellOff = bl ? "rgba(18, 58, 22, 0.12)" : "rgba(40, 95, 50, 0.14)";
      const pixelOn = bl ? "#0a2410" : "#224a2b";

      for (let row = 0; row < numRows; row++) {
        const y0 = 2 + row * 9;
        const rowBytes = this.lcdState.rows[row];
        for (let col = 0; col < numCols; col++) {
          const x0 = 1 + col * 6;
          ctx.fillStyle = cellOff;
          ctx.fillRect(x0, y0, 5, 8);

          if (!this.lcdState.on || !rowBytes) continue;

          const code = rowBytes[col];
          let glyph;
          if (code < 8) {
            glyph = this.lcdState.cgram.subarray(code * 8, code * 8 + 8);
          } else {
            glyph = LCD_FONT[code] || LCD_SOLID_GLYPH;
          }

          const [cr, cc, cm] = this.lcdState.cursor;
          const isCursorCell = cr === row && cc === col;
          const blinkBlock = isCursorCell && (cm & 2) && this.lcdBlinkPhase;
          const underline = isCursorCell && (cm & 1);

          ctx.fillStyle = pixelOn;
          if (blinkBlock) {
            ctx.fillRect(x0, y0, 5, 8);
            continue;
          }

          for (let gy = 0; gy < Math.min(7, glyph.length); gy++) {
            const bits = glyph[gy] & 0x1f;
            for (let gx = 0; gx < 5; gx++) {
              if ((bits >> (4 - gx)) & 1) {
                ctx.fillRect(x0 + gx, y0 + gy, 1, 1);
              }
            }
          }
          if (code < 8 && glyph.length >= 8) {
            const bits = glyph[7] & 0x1f;
            for (let gx = 0; gx < 5; gx++) {
              if ((bits >> (4 - gx)) & 1) ctx.fillRect(x0 + gx, y0 + 7, 1, 1);
            }
          }
          if (underline) {
            ctx.fillRect(x0, y0 + 7, 5, 1);
          }
        }
      }
    }

    /* ---------- Phase E1.2: DHT11/22 ---------- */
    _initDht() {
      if (!this.dhtTempSlider || !this.dhtHumSlider) return;

      const sendThrottled = (immediate) => {
        const temp = Math.round(Number(this.dhtTempSlider.value) * 1000);
        const hum = Math.round(Number(this.dhtHumSlider.value) * 1000);
        this.dhtTempMc = temp;
        this.dhtHumMpct = hum;
        if (this.dhtTempReadout) this.dhtTempReadout.textContent = `${(temp / 1000).toFixed(1)} °C`;
        if (this.dhtHumReadout) this.dhtHumReadout.textContent = `${Math.round(hum / 1000)} %`;

        const state = this.dhtThrottleState;
        const payload = { type: "dht", temp, hum };
        if (immediate) {
          if (state.timerId !== null) {
            clearTimeout(state.timerId);
            state.timerId = null;
          }
          state.pending = null;
          state.lastSentAt = performance.now();
          this.onSendEvent(payload);
          return;
        }
        const now = performance.now();
        const elapsed = now - state.lastSentAt;
        if (elapsed >= ADC_THROTTLE_MS) {
          if (state.timerId !== null) {
            clearTimeout(state.timerId);
            state.timerId = null;
          }
          state.pending = null;
          state.lastSentAt = now;
          this.onSendEvent(payload);
        } else {
          state.pending = payload;
          if (state.timerId === null) {
            state.timerId = setTimeout(() => {
              state.timerId = null;
              if (state.pending) {
                const p = state.pending;
                state.pending = null;
                state.lastSentAt = performance.now();
                this.onSendEvent(p);
              }
            }, Math.max(1, ADC_THROTTLE_MS - elapsed));
          }
        }
      };

      this.dhtTempSlider.addEventListener("input", () => sendThrottled(false));
      this.dhtTempSlider.addEventListener("change", () => sendThrottled(true));
      this.dhtHumSlider.addEventListener("input", () => sendThrottled(false));
      this.dhtHumSlider.addEventListener("change", () => sendThrottled(true));
    }

    /* ---------- Phase E1.2 & P2c (§34.7): Dynamic Servo SG90 (up to 18: 2 MCU + 16 PCA9685) ---------- */
    _createServoUnit(i) {
      const NS = "http://www.w3.org/2000/svg";
      const unit = document.createElement("div");
      unit.className = "servo-unit is-relaxed";
      unit.dataset.servoId = String(i);
      unit.dataset.angle = "";

      const label = document.createElement("span");
      label.className = "led-pin-label";
      label.textContent = `Servo ${i}`;

      const svg = document.createElementNS(NS, "svg");
      svg.setAttribute("viewBox", "0 0 78 48");
      svg.setAttribute("class", "servo-svg");

      const arc = document.createElementNS(NS, "path");
      arc.setAttribute("d", "M 9 38 A 30 30 0 0 1 69 38");
      arc.setAttribute("fill", "none");
      arc.setAttribute("stroke", "rgba(124,179,155,0.4)");
      arc.setAttribute("stroke-width", "2");

      const arm = document.createElementNS(NS, "line");
      arm.setAttribute("x1", "39");
      arm.setAttribute("y1", "38");
      arm.setAttribute("x2", "39");
      arm.setAttribute("y2", "11");
      arm.setAttribute("stroke", "#38bdf8");
      arm.setAttribute("stroke-width", "4");
      arm.setAttribute("stroke-linecap", "round");
      arm.setAttribute("class", "servo-arm");
      arm.setAttribute("transform", "rotate(0 39 38)");

      const hub = document.createElementNS(NS, "circle");
      hub.setAttribute("cx", "39");
      hub.setAttribute("cy", "38");
      hub.setAttribute("r", "4.5");
      hub.setAttribute("fill", "#d4a84f");

      svg.append(arc, arm, hub);

      const readout = document.createElement("span");
      readout.className = "servo-readout";
      readout.textContent = "Thả lỏng";

      unit.append(label, svg, readout);
      return { unit, label, arm, readout, lastAngle: null };
    }

    _ensureServoUnits(neededCount) {
      if (!this.servoBankEl) return;
      const target = Math.max(2, Math.min(18, Math.round(Number(neededCount) || 2)));
      while (this.servoUnits.length < target) {
        const entry = this._createServoUnit(this.servoUnits.length);
        entry.unit.hidden = true;
        this.servoBankEl.appendChild(entry.unit);
        this.servoUnits.push(entry);
      }
    }

    _initServos() {
      if (!this.servoBankEl) return;
      this.servoBankEl.textContent = "";
      this.servoUnits = [];
      this._ensureServoUnits(2);
      for (const u of this.servoUnits) u.unit.hidden = false;
    }

    setServo(id, us, { reset = false } = {}) {
      const idx = Number(id);
      if (!Number.isInteger(idx) || idx < 0 || idx >= 18) return;
      this._ensureServoUnits(idx + 1);
      const entry = this.servoUnits[idx];
      if (!entry) return;
      const pulse = Number(us) || 0;
      if (reset) {
        entry.lastAngle = null;
        entry.unit.classList.add("is-relaxed");
        entry.unit.dataset.angle = "";
        entry.arm.setAttribute("transform", "rotate(0 39 38)");
        entry.readout.textContent = "Thả lỏng";
        return;
      }
      if (pulse <= 0) {
        // Phase P2c (§34.4): us: 0 means pulse lost -> keep previous horn angle intact
        entry.unit.classList.add("is-relaxed");
        if (entry.lastAngle !== null) {
          entry.unit.dataset.angle = String(Math.round(entry.lastAngle));
          entry.readout.textContent = `${Math.round(entry.lastAngle)}° (mất xung)`;
        } else {
          entry.unit.dataset.angle = "";
          entry.readout.textContent = "Thả lỏng";
        }
        return;
      }
      const angle = Math.max(0, Math.min(180, ((pulse - 500) / 2000) * 180));
      const rot = angle - 90; // 0° = left (-90), 90° = up (0), 180° = right (+90)
      entry.lastAngle = angle;
      entry.unit.classList.remove("is-relaxed");
      entry.unit.dataset.angle = String(Math.round(angle));
      entry.arm.setAttribute("transform", `rotate(${rot.toFixed(1)} 39 38)`);
      entry.readout.textContent = `${Math.round(angle)}° (${Math.round(pulse)} µs)`;
    }

    /* ---------- Phase E1.2: HC-SR04 Ultrasonic ---------- */
    _initHcsr04() {
      if (!this.hcsr04Slider || !this.btnHcsr04None) return;

      const sendDist = (mm, immediate) => {
        this.distanceMm = mm;
        const state = this.distThrottleState;
        const payload = { type: "distance", mm };
        if (immediate) {
          if (state.timerId !== null) {
            clearTimeout(state.timerId);
            state.timerId = null;
          }
          state.pendingVal = null;
          state.lastSentAt = performance.now();
          this.onSendEvent(payload);
          return;
        }
        const now = performance.now();
        const elapsed = now - state.lastSentAt;
        if (elapsed >= ADC_THROTTLE_MS) {
          if (state.timerId !== null) {
            clearTimeout(state.timerId);
            state.timerId = null;
          }
          state.pendingVal = null;
          state.lastSentAt = now;
          this.onSendEvent(payload);
        } else {
          state.pendingVal = mm;
          if (state.timerId === null) {
            state.timerId = setTimeout(() => {
              state.timerId = null;
              if (state.pendingVal !== null) {
                const v = state.pendingVal;
                state.pendingVal = null;
                state.lastSentAt = performance.now();
                this.onSendEvent({ type: "distance", mm: v });
              }
            }, Math.max(1, ADC_THROTTLE_MS - elapsed));
          }
        }
      };

      const updateSlider = (immediate) => {
        this.distanceNone = false;
        this.btnHcsr04None.classList.remove("active");
        this.btnHcsr04None.setAttribute("aria-pressed", "false");
        const cm = Number(this.hcsr04Slider.value);
        const mm = Math.max(20, Math.min(4000, Math.round(cm * 10)));
        if (this.hcsr04Readout) this.hcsr04Readout.textContent = `${cm} cm (${mm} mm)`;
        sendDist(mm, immediate);
      };

      this.hcsr04Slider.addEventListener("input", () => updateSlider(false));
      this.hcsr04Slider.addEventListener("change", () => updateSlider(true));

      this.btnHcsr04None.addEventListener("click", () => {
        this.distanceNone = !this.distanceNone;
        this.btnHcsr04None.classList.toggle("active", this.distanceNone);
        this.btnHcsr04None.setAttribute("aria-pressed", String(this.distanceNone));
        if (this.distanceNone) {
          if (this.hcsr04Readout) this.hcsr04Readout.textContent = "Không có vật (0 mm)";
          sendDist(0, true);
        } else {
          updateSlider(true);
        }
      });
    }

    /* ---------- Phase E1.2: LED RGB ---------- */
    setRgb(r, g, b) {
      const cr = Math.max(0, Math.min(255, Math.round(Number(r) || 0)));
      const cg = Math.max(0, Math.min(255, Math.round(Number(g) || 0)));
      const cb = Math.max(0, Math.min(255, Math.round(Number(b) || 0)));
      const hex = `#${cr.toString(16).padStart(2, "0")}${cg.toString(16).padStart(2, "0")}${cb.toString(16).padStart(2, "0")}`.toUpperCase();
      const lit = cr + cg + cb > 0;

      if (this.rgbDotEl) {
        this.rgbDotEl.style.background = `rgb(${cr}, ${cg}, ${cb})`;
        this.rgbDotEl.style.boxShadow = lit
          ? `inset 0 -3px 6px rgba(0,0,0,0.45), 0 0 18px rgba(${cr}, ${cg}, ${cb}, 0.85)`
          : "inset 0 -3px 6px rgba(0,0,0,0.6)";
        this.rgbDotEl.dataset.rgb = `${cr},${cg},${cb}`;
      }
      if (this.rgbReadoutEl) this.rgbReadoutEl.textContent = `R:${cr} G:${cg} B:${cb}`;
      if (this.rgbHexEl) this.rgbHexEl.textContent = hex;
    }

    /* ---------- Phase E4: HX711 Load Cell (0..2) ---------- */
    _initHx711() {
      if (!this.hx711BankEl) return;
      this.hx711BankEl.textContent = "";
      this.hx711Channels = [];

      const sendWeight = (ch, mg, immediate) => {
        const clamped = Math.max(-5000000, Math.min(50000000, Math.round(mg)));
        this.hx711ValuesMg[ch] = clamped;
        this._recordSlotInstanceValue("hx711", ch, clamped);
        this._notifyVisual({ type: "weight", ch, mg: clamped });
        const state = this.hx711ThrottleState[ch];
        const payload = { type: "weight", ch, mg: clamped };

        if (immediate) {
          if (state.timerId !== null) {
            clearTimeout(state.timerId);
            state.timerId = null;
          }
          state.pendingVal = null;
          state.lastSentAt = performance.now();
          this.onSendEvent(payload);
          return;
        }

        const now = performance.now();
        const elapsed = now - state.lastSentAt;
        if (elapsed >= ADC_THROTTLE_MS) {
          if (state.timerId !== null) {
            clearTimeout(state.timerId);
            state.timerId = null;
          }
          state.pendingVal = null;
          state.lastSentAt = now;
          this.onSendEvent(payload);
        } else {
          state.pendingVal = clamped;
          if (state.timerId === null) {
            state.timerId = setTimeout(() => {
              state.timerId = null;
              if (state.pendingVal !== null) {
                const v = state.pendingVal;
                state.pendingVal = null;
                state.lastSentAt = performance.now();
                this.onSendEvent({ type: "weight", ch, mg: v });
              }
            }, Math.max(1, ADC_THROTTLE_MS - elapsed));
          }
        }
      };

      for (let ch = 0; ch < 2; ch++) {
        const card = document.createElement("div");
        card.className = "hx711-channel";
        card.dataset.hxCh = String(ch);
        card.hidden = true;

        const head = document.createElement("div");
        head.className = "hx711-head";

        const nameEl = document.createElement("span");
        nameEl.className = "hx711-name";
        nameEl.textContent = `Cân ${ch + 1}`;

        const pinsEl = document.createElement("span");
        pinsEl.className = "hx711-pins";
        pinsEl.textContent = "SCK — · DT —";

        head.append(nameEl, pinsEl);

        const controls = document.createElement("div");
        controls.className = "hx711-controls";

        const slider = document.createElement("input");
        slider.type = "range";
        slider.className = "adc-slider hx711-slider";
        slider.id = `hx711-slider-${ch}`;
        slider.min = "0";
        slider.max = "5000";
        slider.step = "0.1";
        slider.value = "0";
        slider.setAttribute("aria-label", `Khối lượng Cân ${ch + 1} (g)`);

        const numWrap = document.createElement("span");
        numWrap.className = "hx711-num-wrap";

        const numInput = document.createElement("input");
        numInput.type = "number";
        numInput.className = "hx711-num";
        numInput.id = `hx711-input-${ch}`;
        numInput.min = "-5000";
        numInput.max = "50000";
        numInput.step = "0.1";
        numInput.value = "0.0";
        numInput.setAttribute("aria-label", `Nhập khối lượng Cân ${ch + 1} (g)`);

        const unitEl = document.createElement("span");
        unitEl.className = "hx711-unit";
        unitEl.textContent = "g";

        numWrap.append(numInput, unitEl);
        controls.append(slider, numWrap);
        card.append(head, controls);
        this.hx711BankEl.appendChild(card);

        slider.addEventListener("input", () => {
          const g = Number(slider.value);
          if (!Number.isFinite(g)) return;
          numInput.value = g.toFixed(1);
          sendWeight(ch, Math.round(g * 1000), false);
        });
        slider.addEventListener("change", () => {
          const g = Number(slider.value);
          if (!Number.isFinite(g)) return;
          numInput.value = g.toFixed(1);
          sendWeight(ch, Math.round(g * 1000), true);
        });

        const applyFromNumber = (immediate) => {
          const raw = Number(numInput.value);
          if (!Number.isFinite(raw)) return;
          const clampedG = Math.max(-5000, Math.min(50000, raw));
          slider.value = String(Math.max(0, Math.min(5000, clampedG)));
          if (immediate) numInput.value = clampedG.toFixed(1);
          sendWeight(ch, Math.round(clampedG * 1000), immediate);
        };
        numInput.addEventListener("input", () => applyFromNumber(false));
        numInput.addEventListener("change", () => applyFromNumber(true));

        this.hx711Channels.push({ card, nameEl, pinsEl, slider, numInput });
      }
    }

    /* ---------- Phase E4: DS3231 Real-Time Clock ---------- */
    _formatLocalIso(dateObj) {
      const p2 = (n) => String(n).padStart(2, "0");
      const y = String(dateObj.getFullYear()).padStart(4, "0");
      const m = p2(dateObj.getMonth() + 1);
      const d = p2(dateObj.getDate());
      const hh = p2(dateObj.getHours());
      const mm = p2(dateObj.getMinutes());
      const ss = p2(dateObj.getSeconds());
      return `${y}-${m}-${d}T${hh}:${mm}:${ss}`;
    }

    _parseLocalIso(str) {
      if (typeof str !== "string") return null;
      const m = str.trim().match(/^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})(?::(\d{2}))?/);
      if (!m) return null;
      const y = Number(m[1]);
      const mo = Number(m[2]);
      const d = Number(m[3]);
      const hh = Number(m[4]);
      const mm = Number(m[5]);
      const ss = m[6] !== undefined ? Number(m[6]) : 0;
      const dt = new Date(y, mo - 1, d, hh, mm, ss);
      if (Number.isNaN(dt.getTime())) return null;
      return dt;
    }

    _getCurrentRtcDate() {
      const elapsed = this.rtcRunning ? Math.max(0, performance.now() - this.rtcAnchorPerfMs) : 0;
      return new Date(this.rtcBaseMs + elapsed);
    }

    _renderRtcDisplay() {
      if (!this.ds3231ClockEl) return;
      const iso = this._formatLocalIso(this._getCurrentRtcDate());
      this.ds3231ClockEl.textContent = iso.replace("T", " ");
      this.ds3231ClockEl.dataset.rtcTime = iso;
      if (this.ds3231StateEl) {
        this.ds3231StateEl.textContent = this.rtcRunning ? "Đang chạy" : "Dừng";
        this.ds3231StateEl.classList.toggle("is-running", this.rtcRunning);
      }
      this._notifyVisual({ type: "rtc", clockText: iso.replace("T", " ") });
    }

    _initDs3231() {
      if (this.ds3231InputEl && !this.ds3231InputEl.value) {
        this.ds3231InputEl.value = this._formatLocalIso(new Date());
      }
      this._renderRtcDisplay();

      const submitInputTime = () => {
        if (!this.ds3231InputEl) return;
        const dt = this._parseLocalIso(this.ds3231InputEl.value);
        if (!dt) return;
        const iso = this._formatLocalIso(dt);
        this.ds3231InputEl.value = iso;
        this.rtcBaseMs = dt.getTime();
        this.rtcAnchorPerfMs = performance.now();
        this._renderRtcDisplay();
        this.onSendEvent({ type: "rtc", time: iso });
      };

      if (this.btnDs3231Set) {
        this.btnDs3231Set.addEventListener("click", submitInputTime);
      }
      if (this.ds3231InputEl) {
        this.ds3231InputEl.addEventListener("keydown", (e) => {
          if (e.key === "Enter") {
            e.preventDefault();
            submitInputTime();
          }
        });
      }
      if (this.btnDs3231Now) {
        this.btnDs3231Now.addEventListener("click", () => {
          const now = new Date();
          const iso = this._formatLocalIso(now);
          if (this.ds3231InputEl) this.ds3231InputEl.value = iso;
          this.rtcBaseMs = now.getTime();
          this.rtcAnchorPerfMs = performance.now();
          this._renderRtcDisplay();
          this.onSendEvent({ type: "rtc", time: iso });
        });
      }
    }

    setRtc(msg) {
      if (!msg || typeof msg !== "object") return;
      const dt = this._parseLocalIso(msg.time);
      if (!dt) return;
      this.rtcBaseMs = dt.getTime();
      this.rtcAnchorPerfMs = performance.now();
      if (this.ds3231InputEl && document.activeElement !== this.ds3231InputEl) {
        this.ds3231InputEl.value = this._formatLocalIso(dt);
      }
      this._renderRtcDisplay();
    }

    /* ---------- Phase F6 (§21.6): DC Motor + L298N (0..1) ---------- */
    _initMotors() {
      if (!this.motorBankEl) return;
      this.motorBankEl.textContent = "";
      this.motorUnits = [];
      for (let i = 0; i < 2; i++) {
        const unit = document.createElement("div");
        unit.className = "motor-unit";
        unit.dataset.motorId = String(i);
        unit.dataset.dir = "0";
        unit.dataset.duty = "0";
        unit.dataset.brake = "false";
        unit.hidden = i > 0;

        const top = document.createElement("div");
        top.className = "f6-unit-top";
        const nameEl = document.createElement("span");
        nameEl.className = "f6-unit-name";
        nameEl.textContent = `Động cơ ${i + 1}`;
        const pinsEl = document.createElement("span");
        pinsEl.className = "f6-unit-pins";
        pinsEl.textContent = "IN1 / IN2 / ENA";
        top.append(nameEl, pinsEl);

        const row = document.createElement("div");
        row.className = "motor-row";

        const rotorWrap = document.createElement("div");
        rotorWrap.className = "motor-rotor-wrap";
        const rotorArm = document.createElement("div");
        rotorArm.className = "motor-rotor-arm";
        rotorWrap.appendChild(rotorArm);

        const stats = document.createElement("div");
        stats.className = "motor-stats";
        const badgeEl = document.createElement("span");
        badgeEl.className = "motor-state-badge";
        badgeEl.textContent = "Dừng";
        const speedEl = document.createElement("span");
        speedEl.className = "motor-speed-text";
        speedEl.textContent = "0.0 vòng/s · duty 0/255";
        stats.append(badgeEl, speedEl);

        row.append(rotorWrap, stats);
        unit.append(top, row);
        this.motorBankEl.appendChild(unit);
        this.motorUnits.push({ unit, nameEl, pinsEl, rotorArm, badgeEl, speedEl });
      }
    }

    _ensureMotorAnimLoop() {
      const anySpinning = this.motorStates.some((m) => m.dir !== 0 && m.duty > 0 && !m.brake);
      if (!anySpinning) {
        if (this._motorAnimRaf !== null) {
          cancelAnimationFrame(this._motorAnimRaf);
          this._motorAnimRaf = null;
        }
        return;
      }
      if (this._motorAnimRaf !== null) return;
      this._motorAnimLastMs = performance.now();
      const tick = (now) => {
        this._motorAnimRaf = null;
        const dtSec = Math.min(0.1, Math.max(0, (now - this._motorAnimLastMs) / 1000));
        this._motorAnimLastMs = now;
        let stillActive = false;
        for (let i = 0; i < this.motorStates.length; i++) {
          const st = this.motorStates[i];
          if (st.dir !== 0 && st.duty > 0 && !st.brake) {
            const revPerSec = (st.duty / 255) * 5.0;
            st.angleDeg = (st.angleDeg + st.dir * revPerSec * 360 * dtSec) % 360;
            const u = this.motorUnits[i];
            if (u?.rotorArm) {
              u.rotorArm.style.transform = `rotate(${st.angleDeg.toFixed(1)}deg)`;
            }
            stillActive = true;
          }
        }
        if (stillActive && !document.hidden) {
          this._motorAnimRaf = requestAnimationFrame(tick);
        }
      };
      this._motorAnimRaf = requestAnimationFrame(tick);
    }

    setMotor(id, dir, duty, brake = false) {
      const idx = Number(id);
      if (!Number.isInteger(idx) || idx < 0 || idx >= this.motorUnits.length) return;
      const cleanDir = Number(dir) > 0 ? 1 : Number(dir) < 0 ? -1 : 0;
      const cleanDuty = Math.max(0, Math.min(255, Math.round(Number(duty) || 0)));
      const cleanBrake = Boolean(brake);
      const st = this.motorStates[idx];
      st.dir = cleanDir;
      st.duty = cleanDuty;
      st.brake = cleanBrake;

      const u = this.motorUnits[idx];
      u.unit.dataset.dir = String(cleanDir);
      u.unit.dataset.duty = String(cleanDuty);
      u.unit.dataset.brake = String(cleanBrake);

      const effectiveRev = cleanDir !== 0 && !cleanBrake ? (cleanDuty / 255) * 5.0 : 0;
      if (cleanDir > 0 && cleanDuty > 0 && !cleanBrake) {
        u.badgeEl.textContent = "↻ Thuận (+1)";
      } else if (cleanDir < 0 && cleanDuty > 0 && !cleanBrake) {
        u.badgeEl.textContent = "↺ Nghịch (−1)";
      } else if (cleanBrake) {
        u.badgeEl.textContent = "■ Phanh";
      } else {
        u.badgeEl.textContent = "Dừng";
      }
      u.speedEl.textContent = `${effectiveRev.toFixed(1)} vòng/s · duty ${cleanDuty}/255`;
      this._ensureMotorAnimLoop();
    }

    /* ---------- Phase F6 (§21.6): Stepper 28BYJ-48 + ULN2003 (0..1) ---------- */
    _initSteppers() {
      if (!this.stepperBankEl) return;
      this.stepperBankEl.textContent = "";
      this.stepperUnits = [];
      for (let i = 0; i < 2; i++) {
        const unit = document.createElement("div");
        unit.className = "stepper-unit";
        unit.dataset.stepperId = String(i);
        unit.dataset.deg = "0";
        unit.dataset.pos = "0";
        unit.hidden = i > 0;

        const top = document.createElement("div");
        top.className = "f6-unit-top";
        const nameEl = document.createElement("span");
        nameEl.className = "f6-unit-name";
        nameEl.textContent = `Stepper ${i + 1}`;
        const pinsEl = document.createElement("span");
        pinsEl.className = "f6-unit-pins";
        pinsEl.textContent = "IN1–IN4";
        top.append(nameEl, pinsEl);

        const row = document.createElement("div");
        row.className = "stepper-row";

        const dial = document.createElement("div");
        dial.className = "stepper-dial";
        const needle = document.createElement("div");
        needle.className = "stepper-needle";
        dial.appendChild(needle);

        const info = document.createElement("div");
        info.className = "stepper-info";
        const readoutEl = document.createElement("span");
        readoutEl.className = "stepper-readout";
        readoutEl.textContent = "0.0° (0 bước)";

        const phaseWrap = document.createElement("div");
        phaseWrap.className = "stepper-phase-leds";
        const phaseEls = [];
        for (let p = 0; p < 4; p++) {
          const item = document.createElement("span");
          item.className = "stepper-phase-led";
          const dot = document.createElement("span");
          dot.className = "stepper-phase-dot";
          const lbl = document.createElement("span");
          lbl.textContent = `P${p + 1}`;
          item.append(dot, lbl);
          phaseWrap.appendChild(item);
          phaseEls.push(item);
        }

        info.append(readoutEl, phaseWrap);
        row.append(dial, info);
        unit.append(top, row);
        this.stepperBankEl.appendChild(unit);
        this.stepperUnits.push({ unit, nameEl, pinsEl, needle, readoutEl, phaseEls });
      }
    }

    setStepper(id, pos, deg) {
      const idx = Number(id);
      if (!Number.isInteger(idx) || idx < 0 || idx >= this.stepperUnits.length) return;
      const cleanPos = Math.round(Number(pos) || 0);
      const cleanDeg = Number.isFinite(Number(deg)) ? Number(deg) : (cleanPos * 360) / 4096;
      this.stepperStates[idx] = { pos: cleanPos, deg: cleanDeg };

      const u = this.stepperUnits[idx];
      u.unit.dataset.pos = String(cleanPos);
      u.unit.dataset.deg = cleanDeg.toFixed(2);
      u.needle.style.transform = `rotate(${cleanDeg.toFixed(2)}deg)`;
      u.readoutEl.textContent = `${cleanDeg.toFixed(1)}° (${cleanPos} bước)`;

      // 8-phase half-step sequence on ULN2003 (IN1..IN4)
      const HALF_SEQ = [0x1, 0x3, 0x2, 0x6, 0x4, 0xc, 0x8, 0x9];
      const phaseMask = cleanPos === 0 && cleanDeg === 0 ? 0 : HALF_SEQ[((cleanPos % 8) + 8) % 8];
      for (let p = 0; p < 4; p++) {
        u.phaseEls[p].classList.toggle("is-on", Boolean((phaseMask >> p) & 1));
      }
    }

    /* ---------- Phase F6 (§21.6): IC 74HC595 + 8 LED (0..1) ---------- */
    _initSr595() {
      if (!this.sr595BankEl) return;
      this.sr595BankEl.textContent = "";
      this.sr595Units = [];
      for (let i = 0; i < 2; i++) {
        const unit = document.createElement("div");
        unit.className = "sr595-unit";
        unit.dataset.sr595Id = String(i);
        unit.dataset.q = "0";
        unit.hidden = i > 0;

        const top = document.createElement("div");
        top.className = "f6-unit-top";
        const nameEl = document.createElement("span");
        nameEl.className = "f6-unit-name";
        nameEl.textContent = `74HC595 #${i + 1}`;
        const pinsEl = document.createElement("span");
        pinsEl.className = "f6-unit-pins";
        pinsEl.textContent = "DS / SHCP / STCP";
        top.append(nameEl, pinsEl);

        const ledsWrap = document.createElement("div");
        ledsWrap.className = "sr595-leds";
        const ledEls = [];
        for (let b = 0; b < 8; b++) {
          const item = document.createElement("div");
          item.className = "sr595-led";
          item.dataset.bit = String(b);
          const dot = document.createElement("span");
          dot.className = "sr595-led-dot";
          const lbl = document.createElement("span");
          lbl.textContent = `Q${b}`;
          item.append(dot, lbl);
          ledsWrap.appendChild(item);
          ledEls.push(item);
        }

        const readoutEl = document.createElement("span");
        readoutEl.className = "sr595-readout";
        readoutEl.textContent = "0x00 (0) · 00000000";

        unit.append(top, ledsWrap, readoutEl);
        this.sr595BankEl.appendChild(unit);
        this.sr595Units.push({ unit, nameEl, pinsEl, ledEls, readoutEl });
      }
    }

    setSr595(id, q) {
      const idx = Number(id);
      if (!Number.isInteger(idx) || idx < 0 || idx >= this.sr595Units.length) return;
      const val = (Math.round(Number(q) || 0) & 0xff) >>> 0;
      this.sr595Values[idx] = val;
      const u = this.sr595Units[idx];
      u.unit.dataset.q = String(val);
      for (let b = 0; b < 8; b++) {
        u.ledEls[b].classList.toggle("is-on", Boolean((val >> b) & 1));
      }
      const hex = val.toString(16).toUpperCase().padStart(2, "0");
      const bin = val.toString(2).padStart(8, "0");
      u.readoutEl.textContent = `0x${hex} (${val}) · ${bin}`;
    }

    /* ---------- Phase F6 (§21.6): Rotary Encoder KY-040 (0..1) ---------- */
    _initEncoders() {
      if (!this.encoderBankEl) return;
      this.encoderBankEl.textContent = "";
      this.encoderUnits = [];
      for (let i = 0; i < 2; i++) {
        const unit = document.createElement("div");
        unit.className = "encoder-unit";
        unit.dataset.encoderId = String(i);
        unit.hidden = i > 0;

        const top = document.createElement("div");
        top.className = "f6-unit-top";
        const nameEl = document.createElement("span");
        nameEl.className = "f6-unit-name";
        nameEl.textContent = `Encoder ${i + 1}`;
        const pinsEl = document.createElement("span");
        pinsEl.className = "f6-unit-pins";
        pinsEl.textContent = "CLK / DT / SW";
        top.append(nameEl, pinsEl);

        const ctrls = document.createElement("div");
        ctrls.className = "encoder-controls";

        const dial = document.createElement("div");
        dial.className = "encoder-dial";
        dial.title = "Lăn chuột để xoay từng nấc (±1)";
        const dialMark = document.createElement("div");
        dialMark.className = "encoder-dial-mark";
        dial.appendChild(dialMark);
        dial.addEventListener("wheel", (e) => {
          e.preventDefault();
          const step = e.deltaY < 0 ? 1 : -1;
          this.stepEncoder(i, step, { send: true });
        });

        const btnCcw = document.createElement("button");
        btnCcw.type = "button";
        btnCcw.className = "btn btn-xs encoder-btn";
        btnCcw.dataset.encAction = "ccw";
        btnCcw.textContent = "◀";
        btnCcw.title = "Xoay ngược chiều kim đồng hồ (−1 nấc)";
        btnCcw.addEventListener("click", () => this.stepEncoder(i, -1, { send: true }));

        const btnCw = document.createElement("button");
        btnCw.type = "button";
        btnCw.className = "btn btn-xs encoder-btn";
        btnCw.dataset.encAction = "cw";
        btnCw.textContent = "▶";
        btnCw.title = "Xoay theo chiều kim đồng hồ (+1 nấc)";
        btnCw.addEventListener("click", () => this.stepEncoder(i, 1, { send: true }));

        const btnSw = document.createElement("button");
        btnSw.type = "button";
        btnSw.className = "btn btn-xs encoder-sw-btn";
        btnSw.dataset.encAction = "sw";
        btnSw.textContent = "SW";
        btnSw.title = "Nhấn giữ nút trung tâm encoder (SW)";
        btnSw.addEventListener("pointerdown", (e) => {
          e.preventDefault();
          this.setEncoderSw(i, true, { send: true });
        });
        const relSw = () => this.setEncoderSw(i, false, { send: true });
        btnSw.addEventListener("pointerup", relSw);
        btnSw.addEventListener("pointercancel", relSw);
        btnSw.addEventListener("pointerleave", relSw);

        const readoutEl = document.createElement("span");
        readoutEl.className = "encoder-readout";
        readoutEl.textContent = "0 nấc";

        ctrls.append(dial, btnCcw, btnCw, btnSw, readoutEl);
        unit.append(top, ctrls);
        this.encoderBankEl.appendChild(unit);
        this.encoderUnits.push({ unit, nameEl, pinsEl, dial, dialMark, btnCcw, btnCw, btnSw, readoutEl });
      }
    }

    stepEncoder(id, steps, { send = true } = {}) {
      const idx = Number(id);
      const delta = Math.round(Number(steps) || 0);
      if (!Number.isInteger(idx) || idx < 0 || idx >= this.encoderUnits.length || delta === 0) return;
      const st = this.encoderStates[idx];
      st.count += delta;
      const u = this.encoderUnits[idx];
      const deg = (st.count * 18) % 360;
      u.dialMark.style.transform = `rotate(${deg}deg)`;
      u.readoutEl.textContent = `${st.count >= 0 ? "+" : ""}${st.count} nấc`;
      this._notifyVisual({ type: "encoder", id: idx, steps: delta, count: st.count, sw: st.sw ? 1 : 0 });
      if (send) {
        this.onSendEvent({ type: "encoder", id: idx, steps: delta });
      }
    }

    setEncoderSw(id, pressed, { send = true } = {}) {
      const idx = Number(id);
      if (!Number.isInteger(idx) || idx < 0 || idx >= this.encoderUnits.length) return;
      const next = Boolean(pressed);
      const st = this.encoderStates[idx];
      if (st.sw === next) return;
      st.sw = next;
      const u = this.encoderUnits[idx];
      u.btnSw.classList.toggle("is-pressed", next);
      u.btnSw.setAttribute("aria-pressed", String(next));
      this._notifyVisual({ type: "encoder", id: idx, count: st.count, sw: next ? 1 : 0 });
      if (send) {
        this.onSendEvent({ type: "encoder", id: idx, sw: next ? 1 : 0 });
      }
    }

    /* ---------- Phase F6 (§21.6): Keypad 4×4 ---------- */
    _initKeypad() {
      if (!this.keypadGridEl) return;
      this.keypadGridEl.textContent = "";
      this.keypadKeyButtons.clear();
      const KEYS = [
        "1", "2", "3", "A",
        "4", "5", "6", "B",
        "7", "8", "9", "C",
        "*", "0", "#", "D",
      ];
      if (this.keypadModuleEl) {
        this.keypadModuleEl.addEventListener("pointerenter", () => {
          this._keypadPointerInside = true;
          this.keypadModuleEl.classList.add("is-kb-active");
        });
        this.keypadModuleEl.addEventListener("pointerleave", () => {
          this._keypadPointerInside = false;
          this.keypadModuleEl.classList.remove("is-kb-active");
        });
      }
      for (const k of KEYS) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = [
          "keypad-key",
          /[A-D]/.test(k) ? "is-alpha" : "",
          k === "*" || k === "#" ? "is-sym" : "",
        ]
          .filter(Boolean)
          .join(" ");
        btn.dataset.key = k;
        btn.textContent = k;
        btn.setAttribute("aria-label", `Phím ${k}`);
        btn.setAttribute("aria-pressed", "false");

        btn.addEventListener("pointerdown", (e) => {
          e.preventDefault();
          try {
            btn.setPointerCapture(e.pointerId);
          } catch (_err) {}
          this.setKeypadKey(k, true, { send: true });
        });
        const rel = () => this.setKeypadKey(k, false, { send: true });
        btn.addEventListener("pointerup", rel);
        btn.addEventListener("pointercancel", rel);
        btn.addEventListener("lostpointercapture", rel);

        this.keypadGridEl.appendChild(btn);
        this.keypadKeyButtons.set(k, btn);
      }
    }

    setKeypadKey(key, pressed, { send = true } = {}) {
      const k = this._normalizeKeypadKey(key);
      if (!k) return;
      const next = Boolean(pressed);
      const already = this.keypadHeldKeys.has(k);
      if (already === next) return;
      if (next) this.keypadHeldKeys.add(k);
      else this.keypadHeldKeys.delete(k);

      const btn = this.keypadKeyButtons.get(k);
      if (btn) {
        btn.classList.toggle("is-pressed", next);
        btn.setAttribute("aria-pressed", String(next));
      }
      if (this.keypadStatusEl) {
        this.keypadStatusEl.textContent =
          this.keypadHeldKeys.size > 0
            ? `Đang giữ: ${Array.from(this.keypadHeldKeys).join(" + ")}`
            : "Trỏ vào để gõ phím 0-9 A-D * #";
      }
      this._notifyVisual({
        type: "keypad",
        key: k,
        state: next ? 1 : 0,
        heldKeys: Array.from(this.keypadHeldKeys),
      });
      if (send) {
        this.onSendEvent({ type: "keypad", key: k, state: next ? 1 : 0 });
      }
    }

    _initJoysticks() {
      if (!this.joystickBankEl) return;
      this.joystickBankEl.textContent = "";
      this.joystickUnits = [];

      for (let i = 0; i < 2; i++) {
        const unit = document.createElement("div");
        unit.className = "joystick-unit";
        unit.dataset.joystickId = String(i);
        unit.hidden = true;

        const head = document.createElement("div");
        head.className = "joystick-unit-head";
        const nameEl = document.createElement("span");
        nameEl.className = "joystick-unit-name";
        nameEl.textContent = `Joystick ${i}`;
        const pinsEl = document.createElement("span");
        pinsEl.className = "joystick-unit-pins";
        pinsEl.textContent = "VRx / VRy / SW";
        head.append(nameEl, pinsEl);

        const mkAxisRow = (axis, labelTxt) => {
          const row = document.createElement("label");
          row.className = "joystick-axis-row";
          const lbl = document.createElement("span");
          lbl.className = "joystick-axis-lbl";
          lbl.textContent = labelTxt;
          const slider = document.createElement("input");
          slider.type = "range";
          slider.className = "joystick-axis-slider";
          slider.min = "0";
          slider.max = String(ADC_MAX);
          slider.step = "1";
          slider.value = "2048";
          slider.dataset.joyAxis = axis;
          slider.setAttribute("aria-label", `Joystick ${i} trục ${axis.toUpperCase()}`);
          const valEl = document.createElement("span");
          valEl.className = "joystick-axis-val";
          valEl.textContent = "2048";
          row.append(lbl, slider, valEl);

          slider.addEventListener("input", () => {
            const v = Math.max(0, Math.min(ADC_MAX, Math.round(Number(slider.value) || 0)));
            this.setJoystickState(i, { [axis]: v }, { send: true, immediate: false });
          });
          slider.addEventListener("change", () => {
            const v = Math.max(0, Math.min(ADC_MAX, Math.round(Number(slider.value) || 0)));
            this.setJoystickState(i, { [axis]: v }, { send: true, immediate: true });
          });
          return { row, slider, valEl };
        };

        const xRow = mkAxisRow("x", "X");
        const yRow = mkAxisRow("y", "Y");

        const acts = document.createElement("div");
        acts.className = "joystick-actions";

        const btnCenter = document.createElement("button");
        btnCenter.type = "button";
        btnCenter.className = "btn btn-xs joystick-action-btn";
        btnCenter.dataset.joyAction = "center";
        btnCenter.textContent = "Về giữa";
        btnCenter.title = "Đưa cả hai trục X/Y về 2048";
        btnCenter.addEventListener("click", () => {
          this.setJoystickState(i, { x: 2048, y: 2048 }, { send: true, immediate: true });
        });

        const btnSw = document.createElement("button");
        btnSw.type = "button";
        btnSw.className = "btn btn-xs joystick-sw-btn";
        btnSw.dataset.joyAction = "sw";
        btnSw.textContent = "SW";
        btnSw.setAttribute("aria-pressed", "false");
        btnSw.title = "Nhấn giữ nút SW của joystick";
        let swDownByPointer = false;
        btnSw.addEventListener("pointerdown", (e) => {
          if (e.button !== 0 && e.pointerType === "mouse") return;
          e.preventDefault();
          swDownByPointer = true;
          this.setJoystickState(i, { sw: 1 }, { send: true, immediate: true, forceSw: true });
        });
        const relSw = () => {
          if (swDownByPointer || this.joystickStates[i]?.sw) {
            swDownByPointer = false;
            this.setJoystickState(i, { sw: 0 }, { send: true, immediate: true, forceSw: true });
          }
        };
        btnSw.addEventListener("pointerup", relSw);
        btnSw.addEventListener("pointercancel", relSw);
        btnSw.addEventListener("pointerleave", relSw);

        acts.append(btnCenter, btnSw);
        unit.append(head, xRow.row, yRow.row, acts);
        this.joystickBankEl.appendChild(unit);
        this.joystickUnits.push({
          unit,
          nameEl,
          pinsEl,
          xSlider: xRow.slider,
          xValEl: xRow.valEl,
          ySlider: yRow.slider,
          yValEl: yRow.valEl,
          btnCenter,
          btnSw,
        });
      }
    }

    getJoystickState(idx) {
      const i = Number(idx);
      if (!Number.isInteger(i) || i < 0 || i >= this.joystickStates.length) {
        return { x: 2048, y: 2048, sw: 0 };
      }
      return { ...this.joystickStates[i] };
    }

    _renderJoystickUnit(idx) {
      const st = this.joystickStates[idx];
      const u = this.joystickUnits[idx];
      if (!st || !u) return;
      if (u.xSlider && Number(u.xSlider.value) !== st.x) u.xSlider.value = String(st.x);
      if (u.ySlider && Number(u.ySlider.value) !== st.y) u.ySlider.value = String(st.y);
      if (u.xValEl) u.xValEl.textContent = String(st.x);
      if (u.yValEl) u.yValEl.textContent = String(st.y);
      if (u.btnSw) {
        u.btnSw.classList.toggle("is-pressed", Boolean(st.sw));
        u.btnSw.setAttribute("aria-pressed", String(Boolean(st.sw)));
      }
    }

    _flushJoystickSend(idx, { forceSw = false } = {}) {
      const st = this.joystickStates[idx];
      const tracker = this.joystickSendState[idx];
      if (!st || !tracker) return;
      if (tracker.timerId !== null) {
        clearTimeout(tracker.timerId);
        tracker.timerId = null;
      }
      const payload = { type: "joystick", id: idx };
      let changed = false;
      const xChanged = tracker.x !== st.x;
      const yChanged = tracker.y !== st.y;
      const swChanged = forceSw || tracker.sw !== st.sw;
      if (xChanged || yChanged) {
        // Merge both axes in a single message whenever dragging/changing axes (§31.7)
        if (xChanged) payload.x = st.x;
        if (yChanged) payload.y = st.y;
        changed = true;
      }
      if (swChanged) {
        payload.sw = st.sw ? 1 : 0;
        changed = true;
      }
      if (!changed) return;
      tracker.x = st.x;
      tracker.y = st.y;
      tracker.sw = st.sw;
      tracker.lastSentAt = performance.now();
      this.onSendEvent(payload);
    }

    setJoystickState(idx, partial = {}, { send = true, immediate = false, forceSw = false } = {}) {
      const i = Number(idx);
      if (!Number.isInteger(i) || i < 0 || i >= this.joystickStates.length) return;
      const st = this.joystickStates[i];
      const tracker = this.joystickSendState[i];
      const prevSw = st.sw;
      const hasX = partial.x !== undefined && partial.x !== null;
      const hasY = partial.y !== undefined && partial.y !== null;
      const hasSw = partial.sw !== undefined && partial.sw !== null;
      if (hasX) {
        st.x = Math.max(0, Math.min(ADC_MAX, Math.round(Number(partial.x))));
      }
      if (hasY) {
        st.y = Math.max(0, Math.min(ADC_MAX, Math.round(Number(partial.y))));
      }
      if (hasSw) {
        st.sw = partial.sw ? 1 : 0;
      }
      this._renderJoystickUnit(i);
      this._notifyVisual({ type: "joystick", id: i, x: st.x, y: st.y, sw: st.sw });
      if (!send) {
        if (hasX) tracker.x = st.x;
        if (hasY) tracker.y = st.y;
        if (hasSw) tracker.sw = st.sw;
        return;
      }
      const swChanged = forceSw || st.sw !== prevSw || tracker.sw !== st.sw;
      if (immediate || swChanged) {
        this._flushJoystickSend(i, { forceSw });
        return;
      }
      const now = performance.now();
      const elapsed = now - tracker.lastSentAt;
      if (elapsed >= 30) {
        this._flushJoystickSend(i);
      } else if (tracker.timerId === null) {
        tracker.timerId = setTimeout(() => {
          tracker.timerId = null;
          this._flushJoystickSend(i);
        }, Math.max(1, Math.ceil(30 - elapsed)));
      }
    }

    setJoystickInput(idx, rec) {
      const i = Number(idx);
      if (!Number.isInteger(i) || i < 0 || i >= this.joystickStates.length) return;
      const x = rec && rec.x !== undefined && rec.x !== null ? Number(rec.x) : 2048;
      const y = rec && rec.y !== undefined && rec.y !== null ? Number(rec.y) : 2048;
      // §31.6: input_state.joysticks carries only x/y (never sw); preserve local sw state!
      this.setJoystickState(i, { x, y }, { send: false });
    }

    /* ---------- Phase P2a (§32.7): BME280 & BH1750 I2C Sensors ---------- */
    _luxToSliderPos(lux) {
      const v = Math.max(0, Math.min(100000, Math.round(Number(lux) || 0)));
      if (v <= 0) return 0;
      const maxLog = Math.log10(100001);
      return Math.max(0, Math.min(10000, Math.round((Math.log10(v + 1) / maxLog) * 10000)));
    }

    _sliderPosToLux(pos) {
      const p = Math.max(0, Math.min(10000, Number(pos) || 0));
      if (p <= 0) return 0;
      const maxLog = Math.log10(100001);
      return Math.max(0, Math.min(100000, Math.round(Math.pow(10, (p / 10000) * maxLog) - 1)));
    }

    _renderBme280Display({ updateSliders = true } = {}) {
      const st = this.bme280State;
      const tC = st.temp / 1000;
      const hPct = st.hum / 1000;
      const pHpa = st.press / 100;
      if (this.bme280TempReadout) this.bme280TempReadout.textContent = `${tC.toFixed(1)} °C`;
      if (this.bme280HumReadout) this.bme280HumReadout.textContent = `${hPct.toFixed(1)} %`;
      if (this.bme280PressReadout) this.bme280PressReadout.textContent = `${pHpa.toFixed(2)} hPa`;
      if (updateSliders) {
        if (this.bme280TempSlider && this._bme280ActiveDragField !== "temp") {
          this.bme280TempSlider.value = String(tC);
        }
        if (this.bme280HumSlider && this._bme280ActiveDragField !== "hum") {
          this.bme280HumSlider.value = String(hPct);
        }
        if (this.bme280PressSlider && this._bme280ActiveDragField !== "press") {
          this.bme280PressSlider.value = String(Math.round(pHpa * 10) / 10);
        }
      }
    }

    _flushBme280Send() {
      const tr = this.bme280SendState;
      if (tr.timerId !== null) {
        clearTimeout(tr.timerId);
        tr.timerId = null;
      }
      const st = this.bme280State;
      const payload = { type: "bme280" };
      let changed = false;
      if (st.temp !== tr.temp) {
        payload.temp = st.temp;
        changed = true;
      }
      if (st.hum !== tr.hum) {
        payload.hum = st.hum;
        changed = true;
      }
      if (st.press !== tr.press) {
        payload.press = st.press;
        changed = true;
      }
      if (!changed) return;
      if ("temp" in payload) tr.temp = payload.temp;
      if ("hum" in payload) tr.hum = payload.hum;
      if ("press" in payload) tr.press = payload.press;
      tr.lastSentAt = performance.now();
      this.onSendEvent(payload);
    }

    _scheduleBme280Send({ immediate = false } = {}) {
      const tr = this.bme280SendState;
      if (immediate) {
        this._flushBme280Send();
        return;
      }
      const now = performance.now();
      const elapsed = now - tr.lastSentAt;
      if (elapsed >= 100) {
        this._flushBme280Send();
      } else if (tr.timerId === null) {
        tr.timerId = setTimeout(() => {
          tr.timerId = null;
          this._flushBme280Send();
        }, Math.max(1, Math.ceil(100 - elapsed)));
      }
    }

    _initBme280() {
      const bindField = (slider, field, toWireVal) => {
        if (!slider) return;
        slider.addEventListener("pointerdown", () => {
          this._bme280ActiveDragField = field;
        });
        const endDrag = () => {
          if (this._bme280ActiveDragField === field) this._bme280ActiveDragField = null;
        };
        slider.addEventListener("pointerup", endDrag);
        slider.addEventListener("pointercancel", endDrag);
        window.addEventListener("pointerup", endDrag);
        window.addEventListener("pointercancel", endDrag);
        window.addEventListener("blur", endDrag);
        slider.addEventListener("input", () => {
          const val = toWireVal(Number(slider.value));
          if (this.bme280State[field] === val) return;
          this.bme280State[field] = val;
          this._renderBme280Display({ updateSliders: false });
          this._notifyVisual({ type: "bme280", ...this.bme280State });
          this._scheduleBme280Send({ immediate: false });
        });
        slider.addEventListener("change", () => {
          endDrag();
          const val = toWireVal(Number(slider.value));
          this.bme280State[field] = val;
          this._renderBme280Display({ updateSliders: false });
          this._notifyVisual({ type: "bme280", ...this.bme280State });
          this._scheduleBme280Send({ immediate: true });
        });
      };

      bindField(this.bme280TempSlider, "temp", (v) => Math.max(-40000, Math.min(85000, Math.round((Number.isFinite(v) ? v : 25) * 1000))));
      bindField(this.bme280HumSlider, "hum", (v) => Math.max(0, Math.min(100000, Math.round((Number.isFinite(v) ? v : 50) * 1000))));
      bindField(this.bme280PressSlider, "press", (v) => Math.max(30000, Math.min(110000, Math.round((Number.isFinite(v) ? v : 1013.25) * 100))));
      this._renderBme280Display({ updateSliders: true });
    }

    setBme280Input(rec, { force = false } = {}) {
      if (!rec || typeof rec !== "object") return;
      const tr = this.bme280SendState;
      if (force) this._bme280ActiveDragField = null;
      let updated = false;
      if (
        rec.temp !== undefined &&
        rec.temp !== null &&
        Number.isFinite(Number(rec.temp)) &&
        (force || this._bme280ActiveDragField !== "temp")
      ) {
        const clamped = Math.max(-40000, Math.min(85000, Math.round(Number(rec.temp))));
        this.bme280State.temp = clamped;
        tr.temp = clamped;
        updated = true;
      }
      if (
        rec.hum !== undefined &&
        rec.hum !== null &&
        Number.isFinite(Number(rec.hum)) &&
        (force || this._bme280ActiveDragField !== "hum")
      ) {
        const clamped = Math.max(0, Math.min(100000, Math.round(Number(rec.hum))));
        this.bme280State.hum = clamped;
        tr.hum = clamped;
        updated = true;
      }
      if (
        rec.press !== undefined &&
        rec.press !== null &&
        Number.isFinite(Number(rec.press)) &&
        (force || this._bme280ActiveDragField !== "press")
      ) {
        const clamped = Math.max(30000, Math.min(110000, Math.round(Number(rec.press))));
        this.bme280State.press = clamped;
        tr.press = clamped;
        updated = true;
      }
      if (!updated) return;
      this._renderBme280Display({ updateSliders: true });
      this._notifyVisual({ type: "bme280", ...this.bme280State });
    }

    _renderBh1750Display({ updateSlider = true } = {}) {
      const lux = this.bh1750Lux;
      if (this.bh1750LuxReadout) this.bh1750LuxReadout.textContent = `${lux} lx`;
      if (this.bh1750LuxSlider) {
        this.bh1750LuxSlider.dataset.luxValue = String(lux);
        this.bh1750LuxSlider.setAttribute("aria-valuetext", `${lux} lux`);
        if (updateSlider && !this._bh1750Dragging) {
          this.bh1750LuxSlider.value = String(this._luxToSliderPos(lux));
        }
      }
      for (const btn of this.bh1750PresetBtns) {
        const presetVal = Number(btn.dataset.luxPreset);
        btn.classList.toggle("is-active", presetVal === lux);
      }
    }

    _flushBh1750Send() {
      const tr = this.bh1750SendState;
      if (tr.timerId !== null) {
        clearTimeout(tr.timerId);
        tr.timerId = null;
      }
      if (this.bh1750Lux === tr.lux) return;
      tr.lux = this.bh1750Lux;
      tr.lastSentAt = performance.now();
      this.onSendEvent({ type: "bh1750", lux: this.bh1750Lux });
    }

    setBh1750Lux(lux, { send = true, immediate = false, updateSlider = true } = {}) {
      const clamped = Math.max(0, Math.min(100000, Math.round(Number(lux) || 0)));
      const changed = clamped !== this.bh1750Lux;
      this.bh1750Lux = clamped;
      this._renderBh1750Display({ updateSlider });
      this._notifyVisual({ type: "bh1750", lux: clamped });
      const tr = this.bh1750SendState;
      if (!send) {
        tr.lux = clamped;
        return;
      }
      if (immediate) {
        this._flushBh1750Send();
        return;
      }
      if (!changed) return;
      const now = performance.now();
      const elapsed = now - tr.lastSentAt;
      if (elapsed >= 100) {
        this._flushBh1750Send();
      } else if (tr.timerId === null) {
        tr.timerId = setTimeout(() => {
          tr.timerId = null;
          this._flushBh1750Send();
        }, Math.max(1, Math.ceil(100 - elapsed)));
      }
    }

    _initBh1750() {
      if (this.bh1750LuxSlider) {
        this.bh1750LuxSlider.addEventListener("pointerdown", () => {
          this._bh1750Dragging = true;
        });
        const endDrag = () => {
          this._bh1750Dragging = false;
        };
        this.bh1750LuxSlider.addEventListener("pointerup", endDrag);
        this.bh1750LuxSlider.addEventListener("pointercancel", endDrag);
        window.addEventListener("pointerup", endDrag);
        window.addEventListener("pointercancel", endDrag);
        window.addEventListener("blur", endDrag);
        this.bh1750LuxSlider.addEventListener("input", () => {
          const lux = this._sliderPosToLux(this.bh1750LuxSlider.value);
          this.setBh1750Lux(lux, { send: true, immediate: false, updateSlider: false });
        });
        this.bh1750LuxSlider.addEventListener("change", () => {
          endDrag();
          const lux = this._sliderPosToLux(this.bh1750LuxSlider.value);
          this.setBh1750Lux(lux, { send: true, immediate: true, updateSlider: false });
        });
      }
      for (const btn of this.bh1750PresetBtns) {
        btn.addEventListener("click", () => {
          const preset = Number(btn.dataset.luxPreset);
          if (!Number.isFinite(preset)) return;
          this._bh1750Dragging = false;
          this.setBh1750Lux(preset, { send: true, immediate: true, updateSlider: true });
        });
      }
      this._renderBh1750Display({ updateSlider: true });
    }

    setBh1750Input(rec, { force = false } = {}) {
      if (!rec || typeof rec !== "object") return;
      if (rec.lux === undefined || rec.lux === null || !Number.isFinite(Number(rec.lux))) return;
      if (force) this._bh1750Dragging = false;
      else if (this._bh1750Dragging) return;
      this.setBh1750Lux(Number(rec.lux), { send: false, updateSlider: true });
    }

    /* ---------- Phase P2b (§33): ADS1115 & INA219 I2C Measurement Modules ---------- */
    _renderAds1115Display({ updateSliders = true } = {}) {
      const st = this.ads1115State;
      for (const ch of ["a0", "a1", "a2", "a3"]) {
        const mv = st[ch];
        const ro = this.ads1115Readouts[ch];
        if (ro) ro.textContent = `${mv} mV (${(mv / 1000).toFixed(3)} V)`;
        const sl = this.ads1115Sliders[ch];
        if (updateSliders && sl && this._ads1115ActiveDragField !== ch) {
          sl.value = String(Math.max(0, Math.min(5000, mv)));
        }
      }
    }

    _flushAds1115Send() {
      const tr = this.ads1115SendState;
      if (tr.timerId !== null) {
        clearTimeout(tr.timerId);
        tr.timerId = null;
      }
      const st = this.ads1115State;
      const payload = { type: "ads1115" };
      let changed = false;
      for (const ch of ["a0", "a1", "a2", "a3"]) {
        if (st[ch] !== tr[ch]) {
          payload[ch] = st[ch];
          changed = true;
        }
      }
      if (!changed) return;
      for (const ch of ["a0", "a1", "a2", "a3"]) {
        if (ch in payload) tr[ch] = payload[ch];
      }
      tr.lastSentAt = performance.now();
      this.onSendEvent(payload);
    }

    _scheduleAds1115Send({ immediate = false } = {}) {
      const tr = this.ads1115SendState;
      if (immediate) {
        this._flushAds1115Send();
        return;
      }
      const now = performance.now();
      const elapsed = now - tr.lastSentAt;
      if (elapsed >= 100) {
        this._flushAds1115Send();
      } else if (tr.timerId === null) {
        tr.timerId = setTimeout(() => {
          tr.timerId = null;
          this._flushAds1115Send();
        }, Math.max(1, Math.ceil(100 - elapsed)));
      }
    }

    _initAds1115() {
      for (const ch of ["a0", "a1", "a2", "a3"]) {
        const slider = this.ads1115Sliders[ch];
        if (!slider) continue;
        slider.addEventListener("pointerdown", () => {
          this._ads1115ActiveDragField = ch;
        });
        const endDrag = () => {
          if (this._ads1115ActiveDragField === ch) this._ads1115ActiveDragField = null;
        };
        slider.addEventListener("pointerup", endDrag);
        slider.addEventListener("pointercancel", endDrag);
        window.addEventListener("pointerup", endDrag);
        window.addEventListener("pointercancel", endDrag);
        window.addEventListener("blur", endDrag);
        slider.addEventListener("input", () => {
          const val = Math.max(-300, Math.min(6000, Math.round(Number(slider.value) || 0)));
          if (this.ads1115State[ch] === val) return;
          this.ads1115State[ch] = val;
          this._renderAds1115Display({ updateSliders: false });
          this._notifyVisual({ type: "ads1115", ...this.ads1115State });
          this._scheduleAds1115Send({ immediate: false });
        });
        slider.addEventListener("change", () => {
          endDrag();
          const val = Math.max(-300, Math.min(6000, Math.round(Number(slider.value) || 0)));
          this.ads1115State[ch] = val;
          this._renderAds1115Display({ updateSliders: false });
          this._notifyVisual({ type: "ads1115", ...this.ads1115State });
          this._scheduleAds1115Send({ immediate: true });
        });
      }
      this._renderAds1115Display({ updateSliders: true });
    }

    setAds1115Input(rec, { force = false } = {}) {
      if (!rec || typeof rec !== "object") return;
      const tr = this.ads1115SendState;
      if (force) this._ads1115ActiveDragField = null;
      let updated = false;
      for (const ch of ["a0", "a1", "a2", "a3"]) {
        if (
          rec[ch] !== undefined &&
          rec[ch] !== null &&
          Number.isFinite(Number(rec[ch])) &&
          (force || this._ads1115ActiveDragField !== ch)
        ) {
          const clamped = Math.max(-300, Math.min(6000, Math.round(Number(rec[ch]))));
          this.ads1115State[ch] = clamped;
          tr[ch] = clamped;
          updated = true;
        }
      }
      if (!updated) return;
      this._renderAds1115Display({ updateSliders: true });
      this._notifyVisual({ type: "ads1115", ...this.ads1115State });
    }

    _renderIna219Display({ updateSliders = true } = {}) {
      const { bus_mv, current_ma } = this.ina219State;
      const busV = bus_mv / 1000;
      const curA = current_ma / 1000;
      const powerMw = Math.round((bus_mv * Math.abs(current_ma)) / 1000);
      if (this.ina219BusReadout) this.ina219BusReadout.textContent = `${busV.toFixed(2)} V (${bus_mv} mV)`;
      if (this.ina219CurrentReadout) this.ina219CurrentReadout.textContent = `${current_ma} mA (${curA.toFixed(2)} A)`;
      if (this.ina219PowerReadout) this.ina219PowerReadout.textContent = `Công suất: ${powerMw} mW`;
      if (updateSliders) {
        if (this.ina219BusSlider && this._ina219ActiveDragField !== "bus_mv") {
          this.ina219BusSlider.value = String(bus_mv);
        }
        if (this.ina219CurrentSlider && this._ina219ActiveDragField !== "current_ma") {
          this.ina219CurrentSlider.value = String(current_ma);
        }
      }
    }

    _flushIna219Send() {
      const tr = this.ina219SendState;
      if (tr.timerId !== null) {
        clearTimeout(tr.timerId);
        tr.timerId = null;
      }
      const st = this.ina219State;
      const payload = { type: "ina219" };
      let changed = false;
      if (st.bus_mv !== tr.bus_mv) {
        payload.bus_mv = st.bus_mv;
        changed = true;
      }
      if (st.current_ma !== tr.current_ma) {
        payload.current_ma = st.current_ma;
        changed = true;
      }
      if (!changed) return;
      if ("bus_mv" in payload) tr.bus_mv = payload.bus_mv;
      if ("current_ma" in payload) tr.current_ma = payload.current_ma;
      tr.lastSentAt = performance.now();
      this.onSendEvent(payload);
    }

    _scheduleIna219Send({ immediate = false } = {}) {
      const tr = this.ina219SendState;
      if (immediate) {
        this._flushIna219Send();
        return;
      }
      const now = performance.now();
      const elapsed = now - tr.lastSentAt;
      if (elapsed >= 100) {
        this._flushIna219Send();
      } else if (tr.timerId === null) {
        tr.timerId = setTimeout(() => {
          tr.timerId = null;
          this._flushIna219Send();
        }, Math.max(1, Math.ceil(100 - elapsed)));
      }
    }

    _initIna219() {
      const bindField = (slider, field, minVal, maxVal) => {
        if (!slider) return;
        slider.addEventListener("pointerdown", () => {
          this._ina219ActiveDragField = field;
        });
        const endDrag = () => {
          if (this._ina219ActiveDragField === field) this._ina219ActiveDragField = null;
        };
        slider.addEventListener("pointerup", endDrag);
        slider.addEventListener("pointercancel", endDrag);
        window.addEventListener("pointerup", endDrag);
        window.addEventListener("pointercancel", endDrag);
        window.addEventListener("blur", endDrag);
        slider.addEventListener("input", () => {
          const val = Math.max(minVal, Math.min(maxVal, Math.round(Number(slider.value) || 0)));
          if (this.ina219State[field] === val) return;
          this.ina219State[field] = val;
          this._renderIna219Display({ updateSliders: false });
          this._notifyVisual({ type: "ina219", ...this.ina219State });
          this._scheduleIna219Send({ immediate: false });
        });
        slider.addEventListener("change", () => {
          endDrag();
          const val = Math.max(minVal, Math.min(maxVal, Math.round(Number(slider.value) || 0)));
          this.ina219State[field] = val;
          this._renderIna219Display({ updateSliders: false });
          this._notifyVisual({ type: "ina219", ...this.ina219State });
          this._scheduleIna219Send({ immediate: true });
        });
      };

      bindField(this.ina219BusSlider, "bus_mv", 0, 26000);
      bindField(this.ina219CurrentSlider, "current_ma", -3200, 3200);
      this._renderIna219Display({ updateSliders: true });
    }

    setIna219Input(rec, { force = false } = {}) {
      if (!rec || typeof rec !== "object") return;
      const tr = this.ina219SendState;
      if (force) this._ina219ActiveDragField = null;
      let updated = false;
      if (
        rec.bus_mv !== undefined &&
        rec.bus_mv !== null &&
        Number.isFinite(Number(rec.bus_mv)) &&
        (force || this._ina219ActiveDragField !== "bus_mv")
      ) {
        const clamped = Math.max(0, Math.min(26000, Math.round(Number(rec.bus_mv))));
        this.ina219State.bus_mv = clamped;
        tr.bus_mv = clamped;
        updated = true;
      }
      if (
        rec.current_ma !== undefined &&
        rec.current_ma !== null &&
        Number.isFinite(Number(rec.current_ma)) &&
        (force || this._ina219ActiveDragField !== "current_ma")
      ) {
        const clamped = Math.max(-3200, Math.min(3200, Math.round(Number(rec.current_ma))));
        this.ina219State.current_ma = clamped;
        tr.current_ma = clamped;
        updated = true;
      }
      if (!updated) return;
      this._renderIna219Display({ updateSliders: true });
      this._notifyVisual({ type: "ina219", ...this.ina219State });
    }

    /* ---------- Phase P3 (§35.6): DS18B20 (1-Wire) & WS2812 (NeoPixel) ---------- */
    _defaultDs18b20Rom(i) {
      if (typeof window.VhalDs18b20Rom === "function") {
        return window.VhalDs18b20Rom(i);
      }
      const idx = Math.max(0, Math.min(3, Math.floor(Number(i) || 0)));
      return {
        id: idx,
        rom: `28${(idx + 1).toString(16).padStart(2, "0")}000000000000`,
        label: `28-${(idx + 1).toString(16).padStart(12, "0")}`,
      };
    }

    _getDs18b20RomsList(n = this.ds18b20Sensors, resolvedRoms = null) {
      const count = Math.max(1, Math.min(4, Math.round(Number(n) || 1)));
      const out = [];
      for (let i = 0; i < count; i++) {
        const hit = Array.isArray(resolvedRoms) ? resolvedRoms.find((r) => Number(r?.id) === i) || resolvedRoms[i] : null;
        if (hit && typeof hit.label === "string" && hit.label) {
          out.push({ id: i, rom: String(hit.rom || ""), label: hit.label });
        } else {
          out.push(this._defaultDs18b20Rom(i));
        }
      }
      return out;
    }

    getDs18b20State() {
      const n = this.ds18b20Sensors;
      const temps = [];
      const tempsC = [];
      const roms = [];
      for (let i = 0; i < n; i++) {
        const mc = Number.isFinite(this.ds18b20Temps[i]) ? Math.round(this.ds18b20Temps[i]) : 25000;
        temps.push(mc);
        tempsC.push(Number((mc / 1000).toFixed(1)));
        roms.push(this.ds18b20Roms[i]?.label || this._defaultDs18b20Rom(i).label);
      }
      return {
        temps,
        tempsC,
        roms,
        sensors: n,
        selectedId: Math.max(0, Math.min(n - 1, this.ds18b20SelectedId)),
      };
    }

    _notifyDs18b20Visual() {
      this._notifyVisual({ type: "ds18b20", ...this.getDs18b20State() });
    }

    _flushDs18b20Send(id) {
      const idx = Math.max(0, Math.min(3, Math.floor(Number(id) || 0)));
      const tr = this.ds18b20SendStates[idx];
      if (!tr) return;
      if (tr.timerId !== null) {
        clearTimeout(tr.timerId);
        tr.timerId = null;
      }
      if (idx >= this.ds18b20Sensors) return;
      const mc = Math.max(-55000, Math.min(125000, Math.round(Number(this.ds18b20Temps[idx] ?? 25000))));
      if (mc === tr.lastTemp && tr.lastSentAt > 0) return;
      tr.lastTemp = mc;
      tr.lastSentAt = performance.now();
      this.onSendEvent({ type: "ds18b20", id: idx, temp: mc });
    }

    _scheduleDs18b20Send(id, { immediate = false } = {}) {
      const idx = Math.max(0, Math.min(3, Math.floor(Number(id) || 0)));
      const tr = this.ds18b20SendStates[idx];
      if (!tr || idx >= this.ds18b20Sensors) return;
      if (immediate) {
        this._flushDs18b20Send(idx);
        return;
      }
      const now = performance.now();
      const elapsed = now - tr.lastSentAt;
      if (elapsed >= 100) {
        this._flushDs18b20Send(idx);
      } else if (tr.timerId === null) {
        tr.timerId = setTimeout(() => {
          tr.timerId = null;
          this._flushDs18b20Send(idx);
        }, Math.max(1, Math.ceil(100 - elapsed)));
      }
    }

    setDs18b20SelectedId(id, { focusSlider = false } = {}) {
      const n = this.ds18b20Sensors;
      const next = Math.max(0, Math.min(n - 1, Math.floor(Number(id) || 0)));
      this.ds18b20SelectedId = next;
      if (this.ds18b20RomSelect && String(this.ds18b20RomSelect.value) !== String(next)) {
        this.ds18b20RomSelect.value = String(next);
      }
      for (let i = 0; i < this.ds18b20RowEls.length; i++) {
        this.ds18b20RowEls[i]?.classList.toggle("is-selected", i === next);
      }
      if (focusSlider && this.ds18b20Sliders[next]) {
        try {
          this.ds18b20Sliders[next].focus({ preventScroll: true });
        } catch {
          this.ds18b20Sliders[next].focus();
        }
      }
      this._notifyDs18b20Visual();
    }

    _renderDs18b20Display({ updateSliders = true } = {}) {
      const n = this.ds18b20Sensors;
      for (let i = 0; i < n; i++) {
        const mc = Number.isFinite(this.ds18b20Temps[i]) ? this.ds18b20Temps[i] : 25000;
        const deg = mc / 1000;
        const ro = this.ds18b20Readouts[i];
        if (ro) ro.textContent = `${deg.toFixed(1)} °C`;
        const sl = this.ds18b20Sliders[i];
        if (updateSliders && sl && this._ds18b20ActiveDragId !== i) {
          sl.value = deg.toFixed(1);
        }
        this.ds18b20RowEls[i]?.classList.toggle("is-selected", i === this.ds18b20SelectedId);
      }
    }

    _rebuildDs18b20Rows() {
      const n = this.ds18b20Sensors;
      if (this.ds18b20SelectedId >= n) this.ds18b20SelectedId = 0;
      if (this.ds18b20RomSelect) {
        this.ds18b20RomSelect.textContent = "";
        for (let i = 0; i < n; i++) {
          const romLbl = this.ds18b20Roms[i]?.label || this._defaultDs18b20Rom(i).label;
          const opt = document.createElement("option");
          opt.value = String(i);
          opt.dataset.rom = romLbl;
          opt.textContent = `#${i + 1} · ${romLbl}`;
          if (i === this.ds18b20SelectedId) opt.selected = true;
          this.ds18b20RomSelect.appendChild(opt);
        }
        this.ds18b20RomSelect.disabled = !this._ds18b20FeatureSupported;
      }

      this.ds18b20RowEls = [];
      this.ds18b20Sliders = [];
      this.ds18b20Readouts = [];
      if (!this.ds18b20RowsEl) return;
      this.ds18b20RowsEl.textContent = "";

      for (let i = 0; i < n; i++) {
        const romLbl = this.ds18b20Roms[i]?.label || this._defaultDs18b20Rom(i).label;
        const mc = Number.isFinite(this.ds18b20Temps[i]) ? this.ds18b20Temps[i] : 25000;
        const deg = mc / 1000;

        const row = document.createElement("div");
        row.className = `env-slider-row ds18b20-row${i === this.ds18b20SelectedId ? " is-selected" : ""}`;
        row.dataset.sensorId = String(i);
        row.dataset.rom = romLbl;
        row.addEventListener("click", () => {
          if (this.ds18b20SelectedId !== i) this.setDs18b20SelectedId(i);
        });

        const head = document.createElement("div");
        head.className = "env-slider-head";

        const lbl = document.createElement("label");
        lbl.className = "env-slider-label ds18b20-rom-label";
        lbl.htmlFor = `ds18b20-temp-slider-${i}`;
        lbl.dataset.rom = romLbl;
        lbl.textContent = `#${i + 1} · ${romLbl}`;

        const ro = document.createElement("span");
        ro.className = "env-slider-readout";
        ro.dataset.ds18b20Readout = String(i);
        ro.textContent = `${deg.toFixed(1)} °C`;
        head.append(lbl, ro);

        const sl = document.createElement("input");
        sl.id = `ds18b20-temp-slider-${i}`;
        sl.className = "env-slider";
        sl.type = "range";
        sl.min = "-55";
        sl.max = "125";
        sl.step = "0.1";
        sl.value = deg.toFixed(1);
        sl.dataset.envField = "temp";
        sl.dataset.sensorId = String(i);
        sl.disabled = !this._ds18b20FeatureSupported;
        sl.setAttribute("aria-label", `Nhiệt độ DS18B20 #${i + 1} (${romLbl})`);

        const endDrag = () => {
          if (this._ds18b20ActiveDragId === i) this._ds18b20ActiveDragId = null;
        };
        sl.addEventListener("pointerdown", () => {
          this._ds18b20ActiveDragId = i;
          if (this.ds18b20SelectedId !== i) this.setDs18b20SelectedId(i);
        });
        sl.addEventListener("focus", () => {
          if (this.ds18b20SelectedId !== i) this.setDs18b20SelectedId(i);
        });
        sl.addEventListener("pointerup", endDrag);
        sl.addEventListener("pointercancel", endDrag);
        sl.addEventListener("input", () => {
          const valMc = Math.max(-55000, Math.min(125000, Math.round((Number(sl.value) || 0) * 1000)));
          if (this.ds18b20Temps[i] === valMc) return;
          this.ds18b20Temps[i] = valMc;
          this._renderDs18b20Display({ updateSliders: false });
          this._notifyDs18b20Visual();
          this._scheduleDs18b20Send(i, { immediate: false });
        });
        sl.addEventListener("change", () => {
          endDrag();
          const valMc = Math.max(-55000, Math.min(125000, Math.round((Number(sl.value) || 0) * 1000)));
          this.ds18b20Temps[i] = valMc;
          this._renderDs18b20Display({ updateSliders: false });
          this._notifyDs18b20Visual();
          // Ensure change always flushes immediately if not yet sent at this value
          this._scheduleDs18b20Send(i, { immediate: true });
        });

        row.append(head, sl);
        this.ds18b20RowsEl.appendChild(row);
        this.ds18b20RowEls.push(row);
        this.ds18b20Sliders.push(sl);
        this.ds18b20Readouts.push(ro);
      }
    }

    _initDs18b20() {
      const clearAnyDrag = () => {
        this._ds18b20ActiveDragId = null;
      };
      window.addEventListener("pointerup", clearAnyDrag);
      window.addEventListener("pointercancel", clearAnyDrag);
      window.addEventListener("blur", clearAnyDrag);
      if (this.ds18b20RomSelect) {
        this.ds18b20RomSelect.addEventListener("change", () => {
          this.setDs18b20SelectedId(Number(this.ds18b20RomSelect.value), { focusSlider: true });
        });
      }
      this._rebuildDs18b20Rows();
    }

    setDs18b20Input(arr, { force = false } = {}) {
      if (!Array.isArray(arr)) return;
      if (force) this._ds18b20ActiveDragId = null;
      const limit = Math.min(this.ds18b20Sensors, arr.length);
      let updated = false;
      for (let i = 0; i < limit; i++) {
        const raw = arr[i];
        if (raw === undefined || raw === null || !Number.isFinite(Number(raw))) continue;
        if (!force && this._ds18b20ActiveDragId === i) continue;
        const clamped = Math.max(-55000, Math.min(125000, Math.round(Number(raw))));
        if (this.ds18b20Temps[i] !== clamped) {
          this.ds18b20Temps[i] = clamped;
          updated = true;
        }
        const tr = this.ds18b20SendStates[i];
        if (tr) {
          tr.lastTemp = clamped;
          if (tr.timerId !== null) {
            clearTimeout(tr.timerId);
            tr.timerId = null;
          }
        }
      }
      if (!updated && !force) return;
      this._renderDs18b20Display({ updateSliders: true });
      this._notifyDs18b20Visual();
    }

    _parseWs2812Pixels(pixelsInput, count = this.ws2812Count) {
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

    _rebuildWs2812Grid(count = this.ws2812Count) {
      const n = Math.max(1, Math.min(64, Math.round(Number(count) || 8)));
      this.ws2812Count = n;
      this.ws2812Pixels = this._parseWs2812Pixels(this.ws2812Pixels, n);
      this.ws2812RenderedPixels = new Array(n).fill("");
      this.ws2812PixelEls = [];
      if (!this.ws2812GridEl) return;
      this.ws2812GridEl.textContent = "";
      this.ws2812GridEl.style.setProperty("--ws-cols", String(Math.min(8, n)));
      const frag = document.createDocumentFragment();
      for (let i = 0; i < n; i++) {
        const cell = document.createElement("span");
        cell.className = "ws2812-pixel";
        cell.dataset.ledIndex = String(i);
        cell.dataset.rgb = "000000";
        cell.title = `#${i} #000000`;
        frag.appendChild(cell);
        this.ws2812PixelEls.push(cell);
      }
      this.ws2812GridEl.appendChild(frag);
      this._flushWs2812Render();
    }

    _flushWs2812Render() {
      this._ws2812Dirty = false;
      this._ws2812LastFlushMs = performance.now();
      const n = this.ws2812Count;
      let litCount = 0;
      for (let i = 0; i < n; i++) {
        const hex = this.ws2812Pixels[i] || "000000";
        const lit = hex !== "000000";
        if (lit) litCount++;
        if (this.ws2812RenderedPixels[i] === hex) continue;
        this.ws2812RenderedPixels[i] = hex;
        const el = this.ws2812PixelEls[i];
        if (!el) continue;
        el.dataset.rgb = hex;
        el.title = `#${i} #${hex.toUpperCase()}`;
        el.classList.toggle("is-lit", lit);
        if (lit) {
          el.style.backgroundColor = `#${hex}`;
          el.style.boxShadow = `0 0 6px #${hex}`;
        } else {
          el.style.backgroundColor = "#1e293b";
          el.style.boxShadow = "none";
        }
      }
      if (this.ws2812StatusPillEl) {
        this.ws2812StatusPillEl.textContent = `${litCount}/${n} sáng`;
      }
      this._notifyVisual({
        type: "ws2812",
        pixels: this.ws2812Pixels.slice(),
        count: n,
        ts: this.ws2812LastTs,
      });
    }

    _scheduleWs2812Render({ immediate = false } = {}) {
      if (immediate) {
        if (this._ws2812TimerId !== null) {
          clearTimeout(this._ws2812TimerId);
          this._ws2812TimerId = null;
        }
        if (this._ws2812RafId !== null) {
          cancelAnimationFrame(this._ws2812RafId);
          this._ws2812RafId = null;
        }
        this._flushWs2812Render();
        return;
      }
      const now = performance.now();
      const elapsed = now - this._ws2812LastFlushMs;
      if (elapsed >= 33 && this._ws2812RafId === null && this._ws2812TimerId === null) {
        this._flushWs2812Render();
        return;
      }
      this._ws2812Dirty = true;
      if (this._ws2812RafId !== null || this._ws2812TimerId !== null) return;
      const waitMs = Math.max(0, Math.ceil(33 - elapsed));
      const runRaf = () => {
        this._ws2812TimerId = null;
        this._ws2812RafId = requestAnimationFrame(() => {
          this._ws2812RafId = null;
          if (this._ws2812Dirty) this._flushWs2812Render();
        });
      };
      if (waitMs > 0) {
        this._ws2812TimerId = setTimeout(runRaf, waitMs);
      } else {
        runRaf();
      }
    }

    _initWs2812() {
      this._rebuildWs2812Grid(this.ws2812Count);
    }

    setWs2812(pixelsInput, ts = 0, { immediate = false } = {}) {
      this.ws2812Pixels = this._parseWs2812Pixels(pixelsInput, this.ws2812Count);
      if (Number.isFinite(Number(ts))) this.ws2812LastTs = Number(ts);
      this._scheduleWs2812Render({ immediate });
    }

    clearWs2812() {
      this.ws2812Pixels = new Array(this.ws2812Count).fill("000000");
      this.ws2812LastTs = 0;
      this._scheduleWs2812Render({ immediate: true });
    }

    /* ---------- Phase P4.0 (§42.8): MAX7219 (1..4 8x8 matrix) & MCP3008 (8-ch ADC) ---------- */
    _normalizeMax7219Mods(modsInput, count = this.max7219Count) {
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

    _rebuildMax7219Grid(count = this.max7219Count) {
      const n = Math.max(1, Math.min(4, Math.round(Number(count) || 1)));
      this.max7219Count = n;
      this.max7219Mods = this._normalizeMax7219Mods(this.max7219Mods, n);
      this.max7219RenderedRows = new Array(n).fill("");
      this.max7219RenderedInt = new Array(n).fill(-1);
      this.max7219PixelEls = [];
      if (!this.max7219GridEl) return;
      this.max7219GridEl.textContent = "";
      this.max7219GridEl.dataset.count = String(n);
      const frag = document.createDocumentFragment();
      for (let m = 0; m < n; m++) {
        const modWrap = document.createElement("div");
        modWrap.className = "max7219-mod";
        modWrap.dataset.mod = String(m);
        const cells = new Array(64);
        for (let r = 0; r < 8; r++) {
          for (let c = 0; c < 8; c++) {
            const cell = document.createElement("span");
            cell.className = "max7219-pixel";
            cell.dataset.mod = String(m);
            cell.dataset.row = String(r);
            cell.dataset.col = String(c);
            cell.dataset.on = "0";
            modWrap.appendChild(cell);
            cells[r * 8 + c] = cell;
          }
        }
        frag.appendChild(modWrap);
        this.max7219PixelEls.push(cells);
      }
      this.max7219GridEl.appendChild(frag);
      this._flushMax7219Render();
    }

    _flushMax7219Render() {
      this._max7219Dirty = false;
      this._max7219LastFlushMs = performance.now();
      const n = this.max7219Count;
      const mods = this._normalizeMax7219Mods(this.max7219Mods, n);
      let lit = 0;
      for (let m = 0; m < n; m++) {
        const rowsHex = mods[m].rows;
        const intensity = mods[m].intensity;
        const changed = this.max7219RenderedRows[m] !== rowsHex || this.max7219RenderedInt[m] !== intensity;
        const opacityStr = (0.22 + (0.78 * intensity) / 15).toFixed(3);
        const cells = this.max7219PixelEls[m];
        for (let r = 0; r < 8; r++) {
          const byteVal = parseInt(rowsHex.slice(r * 2, r * 2 + 2), 16) || 0;
          for (let c = 0; c < 8; c++) {
            const on = Boolean((byteVal >> (7 - c)) & 1);
            if (on) lit += 1;
            if (changed && cells) {
              const cell = cells[r * 8 + c];
              if (cell) {
                cell.dataset.on = on ? "1" : "0";
                cell.classList.toggle("is-lit", on);
                cell.style.opacity = on ? opacityStr : "";
              }
            }
          }
        }
        if (changed) {
          this.max7219RenderedRows[m] = rowsHex;
          this.max7219RenderedInt[m] = intensity;
        }
      }
      if (this.max7219StatusPillEl) {
        this.max7219StatusPillEl.textContent = `${lit}/${n * 64} LED sáng`;
      }
    }

    _scheduleMax7219Render({ immediate = false } = {}) {
      if (immediate) {
        if (this._max7219TimerId !== null) {
          clearTimeout(this._max7219TimerId);
          this._max7219TimerId = null;
        }
        if (this._max7219RafId !== null) {
          cancelAnimationFrame(this._max7219RafId);
          this._max7219RafId = null;
        }
        this._flushMax7219Render();
        return;
      }
      const now = performance.now();
      const elapsed = now - this._max7219LastFlushMs;
      if (elapsed >= 33 && this._max7219RafId === null && this._max7219TimerId === null) {
        this._flushMax7219Render();
        return;
      }
      this._max7219Dirty = true;
      if (this._max7219RafId !== null || this._max7219TimerId !== null) return;
      const waitMs = Math.max(0, Math.ceil(33 - elapsed));
      const runRaf = () => {
        this._max7219TimerId = null;
        this._max7219RafId = requestAnimationFrame(() => {
          this._max7219RafId = null;
          if (this._max7219Dirty) this._flushMax7219Render();
        });
      };
      if (waitMs > 0) this._max7219TimerId = setTimeout(runRaf, waitMs);
      else runRaf();
    }

    _initMax7219() {
      this._rebuildMax7219Grid(this.max7219Count);
    }

    setMax7219(modsInput, ts = 0, { immediate = false } = {}) {
      this.max7219Mods = this._normalizeMax7219Mods(modsInput, this.max7219Count);
      if (Number.isFinite(Number(ts))) this.max7219LastTs = Number(ts);
      this._scheduleMax7219Render({ immediate });
    }

    clearMax7219() {
      this.max7219Mods = Array.from({ length: this.max7219Count }, () => ({
        rows: "0000000000000000",
        intensity: 0,
      }));
      this.max7219LastTs = 0;
      this._scheduleMax7219Render({ immediate: true });
    }

    _isMcp3008ChannelInteracting(ch, now = performance.now()) {
      if (this._mcp3008PointerDragCh === ch || this._mcp3008KeyNavCh === ch) return true;
      const key = `ch${ch}`;
      const sl = this.mcp3008Sliders[key];
      const lastKeyAt = this._mcp3008LastKeyAt[ch] || 0;
      if (sl && document.activeElement === sl && lastKeyAt > 0 && now - lastKeyAt < 220) {
        return true;
      }
      return false;
    }

    _hasMcp3008PendingSend(ch) {
      const key = `ch${ch}`;
      const tr = this.mcp3008SendState;
      if (this.mcp3008State[key] !== tr[key]) return true;
      if (tr.timerId !== null) return true;
      const sl = this.mcp3008Sliders[key];
      if (sl) {
        const sliderVal = Math.max(0, Math.min(this.mcp3008VrefMv, Math.round(Number(sl.value) || 0)));
        if (sliderVal !== this.mcp3008State[key]) return true;
      }
      return false;
    }

    _isMcp3008ChannelControlActive(ch) {
      const now = performance.now();
      if (this._isMcp3008ChannelInteracting(ch, now)) return true;
      if (this._mcp3008ActiveDragCh === ch) return true;
      if (this._hasMcp3008PendingSend(ch)) return true;
      const ack = this._mcp3008PendingAck[ch];
      return Boolean(ack && now - ack.ts < 2500);
    }

    _scheduleMcp3008Visual({ immediate = false } = {}) {
      if (immediate) {
        if (this._mcp3008VisualRafId !== null) {
          cancelAnimationFrame(this._mcp3008VisualRafId);
          this._mcp3008VisualRafId = null;
        }
        this._mcp3008VisualDirty = false;
        this._notifyVisual({ type: "mcp3008", ...this.mcp3008State });
        return;
      }
      this._mcp3008VisualDirty = true;
      if (this._mcp3008VisualRafId !== null) return;
      this._mcp3008VisualRafId = requestAnimationFrame(() => {
        this._mcp3008VisualRafId = null;
        if (!this._mcp3008VisualDirty) return;
        this._mcp3008VisualDirty = false;
        this._notifyVisual({ type: "mcp3008", ...this.mcp3008State });
      });
    }

    _renderMcp3008Channel(ch, { updateSlider = false, forceSlider = false } = {}) {
      const vref = this.mcp3008VrefMv;
      const key = `ch${ch}`;
      const mv = Math.max(0, Math.min(vref, Math.round(Number(this.mcp3008State[key]) || 0)));
      const code = vref > 0 ? Math.max(0, Math.min(1023, Math.round((1024 * mv) / vref))) : 0;
      const ro = this.mcp3008Readouts[key];
      const nextText = `${mv} mV (mã ${code})`;
      if (ro && ro.textContent !== nextText) ro.textContent = nextText;
      const sl = this.mcp3008Sliders[key];
      if (sl) {
        if (Number(sl.max) !== vref) sl.max = String(vref);
        if (updateSlider && (forceSlider || !this._isMcp3008ChannelControlActive(ch))) {
          const sv = String(mv);
          if (sl.value !== sv) sl.value = sv;
        }
      }
    }

    _renderMcp3008Display({ updateSliders = true, forceSliders = false } = {}) {
      const vref = this.mcp3008VrefMv;
      if (this.mcp3008VrefPillEl) {
        const pillText = `VREF: ${vref} mV (${(vref / 1000).toFixed(2)} V)`;
        if (this.mcp3008VrefPillEl.textContent !== pillText) {
          this.mcp3008VrefPillEl.textContent = pillText;
        }
      }
      for (let ch = 0; ch < 8; ch++) {
        this._renderMcp3008Channel(ch, { updateSlider: updateSliders, forceSlider: forceSliders });
      }
    }

    _flushMcp3008Send() {
      const tr = this.mcp3008SendState;
      if (tr.timerId !== null) {
        clearTimeout(tr.timerId);
        tr.timerId = null;
      }
      const st = this.mcp3008State;
      const payload = { type: "mcp3008" };
      let changed = false;
      for (let ch = 0; ch < 8; ch++) {
        const key = `ch${ch}`;
        if (st[key] !== tr[key]) {
          payload[key] = st[key];
          changed = true;
        }
      }
      if (!changed) {
        return;
      }
      const now = performance.now();
      for (let ch = 0; ch < 8; ch++) {
        const key = `ch${ch}`;
        if (key in payload) {
          tr[key] = payload[key];
          this._mcp3008PendingAck[ch] = { val: payload[key], ts: now };
        }
      }
      tr.lastSentAt = now;
      const sent = this.onSendEvent(payload);
      if (sent === false) {
        for (let ch = 0; ch < 8; ch++) {
          if (`ch${ch}` in payload) {
            this._mcp3008PendingAck[ch] = null;
            if (this._mcp3008ActiveDragCh === ch && this._mcp3008PointerDragCh !== ch) {
              this._mcp3008ActiveDragCh = null;
            }
          }
        }
      }
    }

    _scheduleMcp3008Send({ immediate = false } = {}) {
      const tr = this.mcp3008SendState;
      if (immediate) {
        this._flushMcp3008Send();
        return;
      }
      const now = performance.now();
      const elapsed = now - tr.lastSentAt;
      if (elapsed >= 100) {
        this._flushMcp3008Send();
      } else if (tr.timerId === null) {
        tr.timerId = setTimeout(() => {
          tr.timerId = null;
          this._scheduleMcp3008Send({ immediate: false });
        }, Math.max(1, Math.ceil(100 - elapsed)));
      }
    }

    _initMcp3008() {
      if (!this.mcp3008RowsEl) return;
      this.mcp3008RowsEl.textContent = "";
      this.mcp3008Sliders = {};
      this.mcp3008Readouts = {};
      this.mcp3008QuickBtns = [];
      const navKeys = new Set([
        "ArrowLeft",
        "ArrowRight",
        "ArrowUp",
        "ArrowDown",
        "Home",
        "End",
        "PageUp",
        "PageDown",
      ]);
      const clearPointerDrag = () => {
        const prev = this._mcp3008PointerDragCh;
        this._mcp3008PointerDragCh = null;
        if (prev !== null && this._mcp3008ActiveDragCh === prev) {
          if (!this._hasMcp3008PendingSend(prev) && !this._mcp3008PendingAck[prev]) {
            this._mcp3008ActiveDragCh = null;
          }
        }
      };
      const clearWindowBlur = () => {
        this._mcp3008PointerDragCh = null;
        this._mcp3008KeyNavCh = null;
        this._mcp3008LastKeyAt.fill(0);
        const ch = this._mcp3008ActiveDragCh;
        if (ch !== null) {
          if (!this._hasMcp3008PendingSend(ch) && !this._mcp3008PendingAck[ch]) {
            this._mcp3008ActiveDragCh = null;
          }
        }
      };
      window.addEventListener("pointerup", clearPointerDrag);
      window.addEventListener("pointercancel", clearPointerDrag);
      window.addEventListener("blur", clearWindowBlur);

      for (let ch = 0; ch < 8; ch++) {
        const key = `ch${ch}`;
        const row = document.createElement("div");
        row.className = "env-slider-row mcp3008-ch-row";
        row.dataset.adcChRow = String(ch);

        const head = document.createElement("div");
        head.className = "env-slider-head";

        const lbl = document.createElement("label");
        lbl.className = "env-slider-label";
        lbl.htmlFor = `mcp3008-ch${ch}-slider`;
        lbl.textContent = `CH${ch}`;

        const quickWrap = document.createElement("span");
        quickWrap.className = "mcp3008-quick-btns";
        for (const [qKey, qLabel, qTitle] of [
          ["0", "0", "Đặt 0 mV (0 V)"],
          ["half", "½", "Đặt một nửa VREF (½ VREF)"],
          ["max", "Max", "Đặt bằng VREF (Max)"],
        ]) {
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "btn btn-xxs mcp3008-quick-btn";
          btn.dataset.adcQuick = qKey;
          btn.dataset.adcCh = String(ch);
          btn.textContent = qLabel;
          btn.title = qTitle;
          btn.disabled = !this._mcp3008FeatureSupported;
          btn.addEventListener("click", () => {
            const vref = this.mcp3008VrefMv;
            const nextVal =
              qKey === "0" ? 0 : qKey === "half" ? Math.round(vref / 2) : vref;
            if (this._mcp3008PointerDragCh === ch) this._mcp3008PointerDragCh = null;
            if (this._mcp3008KeyNavCh === ch) this._mcp3008KeyNavCh = null;
            if (this._mcp3008ActiveDragCh === ch) this._mcp3008ActiveDragCh = null;
            this._mcp3008LastKeyAt[ch] = 0;
            this.mcp3008State[key] = nextVal;
            if (nextVal !== this.mcp3008SendState[key]) {
              this._mcp3008PendingAck[ch] = { val: nextVal, ts: performance.now() };
            }
            this._renderMcp3008Channel(ch, { updateSlider: true, forceSlider: true });
            this._scheduleMcp3008Visual({ immediate: true });
            this._scheduleMcp3008Send({ immediate: true });
          });
          quickWrap.appendChild(btn);
          this.mcp3008QuickBtns.push(btn);
        }

        const ro = document.createElement("span");
        ro.id = `mcp3008-ch${ch}-readout`;
        ro.className = "env-slider-readout";
        ro.textContent = "0 mV (mã 0)";
        head.append(lbl, quickWrap, ro);

        const sl = document.createElement("input");
        sl.id = `mcp3008-ch${ch}-slider`;
        sl.className = "env-slider";
        sl.type = "range";
        sl.min = "0";
        sl.max = String(this.mcp3008VrefMv);
        sl.step = "10";
        sl.value = "0";
        sl.dataset.adcCh = String(ch);
        sl.disabled = !this._mcp3008FeatureSupported;
        sl.setAttribute("aria-label", `Điện áp kênh CH${ch} MCP3008 (mV)`);

        const endPointer = () => {
          if (this._mcp3008PointerDragCh === ch) this._mcp3008PointerDragCh = null;
          if (
            this._mcp3008ActiveDragCh === ch &&
            this._mcp3008KeyNavCh !== ch &&
            !this._hasMcp3008PendingSend(ch) &&
            !this._mcp3008PendingAck[ch]
          ) {
            this._mcp3008ActiveDragCh = null;
          }
        };
        sl.addEventListener("pointerdown", () => {
          this._mcp3008PointerDragCh = ch;
          this._mcp3008ActiveDragCh = ch;
          this._mcp3008KeyNavCh = null;
          this._mcp3008LastKeyAt[ch] = 0;
        });
        sl.addEventListener("pointerup", endPointer);
        sl.addEventListener("pointercancel", endPointer);
        sl.addEventListener("keydown", (e) => {
          if (!navKeys.has(e.key)) return;
          this._mcp3008KeyNavCh = ch;
          this._mcp3008ActiveDragCh = ch;
          this._mcp3008LastKeyAt[ch] = performance.now();
        });
        sl.addEventListener("keyup", (e) => {
          if (!navKeys.has(e.key)) return;
          if (this._mcp3008KeyNavCh === ch) this._mcp3008KeyNavCh = null;
          this._mcp3008LastKeyAt[ch] = performance.now();
          if (
            this._mcp3008ActiveDragCh === ch &&
            this._mcp3008PointerDragCh !== ch &&
            !this._hasMcp3008PendingSend(ch) &&
            !this._mcp3008PendingAck[ch]
          ) {
            this._mcp3008ActiveDragCh = null;
          }
        });
        sl.addEventListener("blur", () => {
          if (this._mcp3008KeyNavCh === ch) this._mcp3008KeyNavCh = null;
          this._mcp3008LastKeyAt[ch] = 0;
          if (
            this._mcp3008ActiveDragCh === ch &&
            this._mcp3008PointerDragCh !== ch &&
            !this._hasMcp3008PendingSend(ch) &&
            !this._mcp3008PendingAck[ch]
          ) {
            this._mcp3008ActiveDragCh = null;
          }
        });
        sl.addEventListener("input", () => {
          const val = Math.max(0, Math.min(this.mcp3008VrefMv, Math.round(Number(sl.value) || 0)));
          if (this.mcp3008State[key] === val) return;
          this.mcp3008State[key] = val;
          this._mcp3008ActiveDragCh = ch;
          this._mcp3008PendingAck[ch] = { val, ts: performance.now() };
          this._renderMcp3008Channel(ch, { updateSlider: false });
          this._scheduleMcp3008Visual({ immediate: false });
          this._scheduleMcp3008Send({ immediate: false });
        });
        sl.addEventListener("change", () => {
          const now = performance.now();
          const isKeyNav =
            document.activeElement === sl &&
            (this._mcp3008KeyNavCh === ch ||
              (this._mcp3008LastKeyAt[ch] > 0 && now - this._mcp3008LastKeyAt[ch] < 220));
          const val = Math.max(0, Math.min(this.mcp3008VrefMv, Math.round(Number(sl.value) || 0)));
          const changed = this.mcp3008State[key] !== val;
          if (changed) {
            this.mcp3008State[key] = val;
            this._mcp3008PendingAck[ch] = { val, ts: now };
            this._renderMcp3008Channel(ch, { updateSlider: false });
          }
          if (isKeyNav) {
            // Arrow/Home/End on <input type="range"> fires `change` on every keypress in Chromium:
            // keep throttle <= 1 msg/100ms and keep channel locked until final echo arrives.
            this._mcp3008ActiveDragCh = ch;
            this._scheduleMcp3008Visual({ immediate: false });
            this._scheduleMcp3008Send({ immediate: false });
            return;
          }
          if (this._mcp3008PointerDragCh === ch) this._mcp3008PointerDragCh = null;
          this._scheduleMcp3008Visual({ immediate: true });
          this._scheduleMcp3008Send({ immediate: true });
          if (
            this._mcp3008ActiveDragCh === ch &&
            !this._mcp3008PendingAck[ch] &&
            !this._hasMcp3008PendingSend(ch)
          ) {
            this._mcp3008ActiveDragCh = null;
          }
        });

        row.append(head, sl);
        this.mcp3008RowsEl.appendChild(row);
        this.mcp3008Sliders[key] = sl;
        this.mcp3008Readouts[key] = ro;
      }
      this._renderMcp3008Display({ updateSliders: true, forceSliders: true });
    }

    setMcp3008Vref(vrefMv, { clampAndSend = false } = {}) {
      const next = Number.isFinite(Number(vrefMv)) ? Math.max(1000, Math.min(5500, Math.round(Number(vrefMv)))) : 3300;
      const changed = next !== this.mcp3008VrefMv;
      this.mcp3008VrefMv = next;
      let clampedAny = false;
      for (let ch = 0; ch < 8; ch++) {
        const key = `ch${ch}`;
        if (this.mcp3008State[key] > next) {
          this.mcp3008State[key] = next;
          this._mcp3008PendingAck[ch] = clampAndSend ? { val: next, ts: performance.now() } : null;
          clampedAny = true;
        }
      }
      if (changed || clampedAny) {
        this._renderMcp3008Display({ updateSliders: true, forceSliders: clampedAny });
        this._scheduleMcp3008Visual({ immediate: true });
      }
      if (clampedAny && clampAndSend) {
        this._scheduleMcp3008Send({ immediate: true });
      }
    }

    setMcp3008Input(rec, { force = false, sparse = false } = {}) {
      if (!rec || typeof rec !== "object") return;
      const tr = this.mcp3008SendState;
      const now = performance.now();
      const isEmptyReset = sparse && Object.keys(rec).length === 0;
      if (force) {
        if (tr.timerId !== null) {
          clearTimeout(tr.timerId);
          tr.timerId = null;
        }
        this._mcp3008ActiveDragCh = null;
        this._mcp3008PointerDragCh = null;
        this._mcp3008KeyNavCh = null;
        this._mcp3008LastKeyAt.fill(0);
        this._mcp3008PendingAck.fill(null);
      }
      let updated = false;
      const changedChs = [];
      for (let ch = 0; ch < 8; ch++) {
        const key = `ch${ch}`;
        const sl = this.mcp3008Sliders[key];
        const currentSliderVal = sl
          ? Math.max(0, Math.min(this.mcp3008VrefMv, Math.round(Number(sl.value) || 0)))
          : this.mcp3008State[key];
        const hasVal = rec[key] !== undefined && rec[key] !== null && Number.isFinite(Number(rec[key]));
        const interacting = this._isMcp3008ChannelInteracting(ch, now);
        const hasPendingSend = this._hasMcp3008PendingSend(ch);
        const ack = this._mcp3008PendingAck[ch];
        const ackAlive = Boolean(ack && now - ack.ts < 2500);

        if (hasVal) {
          const clamped = Math.max(0, Math.min(this.mcp3008VrefMv, Math.round(Number(rec[key]))));
          if (!force) {
            // While user is still operating this channel or a throttled send is pending,
            // ignore every input_state for this channel and keep its lock intact.
            if (interacting || hasPendingSend) {
              continue;
            }
            if (ackAlive) {
              // Unlock ONLY after interaction & pending sends finish AND echo matches current slider value.
              if (clamped === currentSliderVal && clamped === this.mcp3008State[key] && clamped === ack.val) {
                this._mcp3008PendingAck[ch] = null;
                if (this._mcp3008ActiveDragCh === ch) this._mcp3008ActiveDragCh = null;
              } else {
                continue;
              }
            } else {
              this._mcp3008PendingAck[ch] = null;
              if (this._mcp3008ActiveDragCh === ch) this._mcp3008ActiveDragCh = null;
            }
          }
          if (this.mcp3008State[key] !== clamped) {
            updated = true;
            changedChs.push(ch);
          }
          this.mcp3008State[key] = clamped;
          tr[key] = clamped;
        } else if (sparse) {
          if (!force) {
            if (interacting || hasPendingSend) continue;
            if (ackAlive && !isEmptyReset) continue;
            if (isEmptyReset) {
              this._mcp3008PendingAck[ch] = null;
              if (this._mcp3008ActiveDragCh === ch) this._mcp3008ActiveDragCh = null;
              if (this._mcp3008KeyNavCh === ch) this._mcp3008KeyNavCh = null;
              this._mcp3008LastKeyAt[ch] = 0;
            } else if (!ackAlive) {
              this._mcp3008PendingAck[ch] = null;
              if (this._mcp3008ActiveDragCh === ch) this._mcp3008ActiveDragCh = null;
            }
          }
          if (this.mcp3008State[key] !== 0) {
            updated = true;
            changedChs.push(ch);
          }
          this.mcp3008State[key] = 0;
          tr[key] = 0;
        }
      }
      if (!updated && !force) return;
      if (force) {
        this._renderMcp3008Display({ updateSliders: true, forceSliders: true });
      } else {
        for (const ch of changedChs) {
          this._renderMcp3008Channel(ch, { updateSlider: true, forceSlider: true });
        }
      }
      this._scheduleMcp3008Visual({ immediate: true });
    }

    /**
     * Phase P3 (§35.6): Keep DS18B20 slider count and WS2812 LED count synced even while
     * the instance is in draft state (before pin is wired), so Inspector changes take effect immediately.
     */
    isSliderDragging() {
      const now = performance.now();
      const mcpBusy =
        this._mcp3008ActiveDragCh !== null ||
        this._mcp3008PointerDragCh !== null ||
        this._mcp3008KeyNavCh !== null ||
        this._mcp3008LastKeyAt.some((ts) => ts > 0 && now - ts < 220);
      return Boolean(
        this._ds18b20ActiveDragId !== null ||
          this._bme280ActiveDragField !== null ||
          this._bh1750Dragging ||
          this._ads1115ActiveDragField !== null ||
          this._ina219ActiveDragField !== null ||
          mcpBusy
      );
    }

    syncDraftP3({ dsSensors = null, wsCount = null, maxCount = null, mcpVrefMv = null } = {}) {
      if (dsSensors !== null && this._lastOneWireKey === null) {
        const nextN = Math.max(1, Math.min(4, Math.round(Number(dsSensors) || 1)));
        if (nextN !== this.ds18b20Sensors || this.ds18b20RowEls.length !== nextN) {
          this.ds18b20Sensors = nextN;
          this.ds18b20Roms = this._getDs18b20RomsList(nextN, null);
          this.ds18b20Temps = new Array(nextN).fill(25000);
          if (this.ds18b20SelectedId >= nextN) this.ds18b20SelectedId = 0;
          this._rebuildDs18b20Rows();
          this._notifyDs18b20Visual();
        }
      }
      if (wsCount !== null && this._lastWs2812Key === null) {
        const nextC = Math.max(1, Math.min(64, Math.round(Number(wsCount) || 8)));
        if (nextC !== this.ws2812Count || this.ws2812PixelEls.length !== nextC) {
          this.ws2812Count = nextC;
          this.ws2812Pixels = new Array(nextC).fill("000000");
          this._rebuildWs2812Grid(nextC);
        }
      }
      if (maxCount !== null && this._lastMax7219Key === null) {
        const nextM = Math.max(1, Math.min(4, Math.round(Number(maxCount) || 1)));
        if (nextM !== this.max7219Count || this.max7219PixelEls.length !== nextM) {
          this.max7219Count = nextM;
          this.max7219Mods = Array.from({ length: nextM }, () => ({ rows: "0000000000000000", intensity: 0 }));
          this._rebuildMax7219Grid(nextM);
        }
      }
      if (mcpVrefMv !== null) {
        this.setMcp3008Vref(mcpVrefMv, { clampAndSend: false });
      }
    }

    /* ---------- Sync UI inputs from bridge cached state (no WS echo) ---------- */
    setButtonInput(id, state) {
      const idx = Number(id);
      if (!Number.isInteger(idx) || idx < 0 || idx >= BTN_COUNT) return;
      const pressed = Boolean(state);
      this.btnPressed[idx] = pressed;
      this._recordSlotInstanceValue("buttons", idx, pressed);
      if (this.btnElements[idx]) {
        this.btnElements[idx].classList.toggle("pressed", pressed);
        this.btnElements[idx].setAttribute("aria-pressed", String(pressed));
      }
      this._notifyVisual({ type: "btn", id: idx, state: pressed ? 1 : 0 });
    }

    setAdcInput(ch, val) {
      const idx = Number(ch);
      if (!Number.isInteger(idx) || idx < 0 || idx >= ADC_COUNT) return;
      const clamped = Math.max(0, Math.min(ADC_MAX, Math.round(Number(val) || 0)));
      this.adcValues[idx] = clamped;
      this._recordSlotInstanceValue("adc", idx, clamped);
      const meta = this.adcMeta[idx];
      if (this.adcSliders[idx]) {
        if (meta?.analog) {
          this.adcSliders[idx].value = String(Math.round(adcToAnalogPhysical(clamped, meta.analog)));
        } else {
          this.adcSliders[idx].value = String(clamped);
        }
      }
      this._updateAdcVisual(idx, clamped);
      this._notifyVisual({ type: "adc", ch: idx, val: clamped });
    }

    setTempInput(valMc) {
      const mc = Number(valMc);
      if (!Number.isFinite(mc)) return;
      const clamped = Math.max(-55000, Math.min(125000, Math.round(mc)));
      this.tempMc = clamped;
      const c = clamped / 1000;
      if (this.tempSliderEl) this.tempSliderEl.value = String(c);
      if (this.tempReadoutEl) this.tempReadoutEl.textContent = `${c.toFixed(1)} °C`;
    }

    setDhtInput(tempMc, humMpct) {
      const t = Number(tempMc);
      const h = Number(humMpct);
      if (Number.isFinite(t)) {
        const clampedT = Math.max(-40000, Math.min(80000, Math.round(t)));
        this.dhtTempMc = clampedT;
        const c = clampedT / 1000;
        if (this.dhtTempSlider) this.dhtTempSlider.value = String(c);
        if (this.dhtTempReadout) this.dhtTempReadout.textContent = `${c.toFixed(1)} °C`;
      }
      if (Number.isFinite(h)) {
        const clampedH = Math.max(0, Math.min(100000, Math.round(h)));
        this.dhtHumMpct = clampedH;
        const pct = Math.round(clampedH / 1000);
        if (this.dhtHumSlider) this.dhtHumSlider.value = String(pct);
        if (this.dhtHumReadout) this.dhtHumReadout.textContent = `${pct} %`;
      }
    }

    setDistanceInput(mm) {
      const val = Number(mm);
      if (!Number.isFinite(val)) return;
      const clamped = Math.max(0, Math.min(4000, Math.round(val)));
      this.distanceMm = clamped;
      if (clamped === 0) {
        this.distanceNone = true;
        if (this.btnHcsr04None) {
          this.btnHcsr04None.classList.add("active");
          this.btnHcsr04None.setAttribute("aria-pressed", "true");
        }
        if (this.hcsr04Readout) this.hcsr04Readout.textContent = "Không có vật (0 mm)";
      } else {
        this.distanceNone = false;
        const cm = Math.max(2, Math.min(400, Math.round(clamped / 10)));
        if (this.btnHcsr04None) {
          this.btnHcsr04None.classList.remove("active");
          this.btnHcsr04None.setAttribute("aria-pressed", "false");
        }
        if (this.hcsr04Slider) this.hcsr04Slider.value = String(cm);
        if (this.hcsr04Readout) this.hcsr04Readout.textContent = `${cm} cm (${clamped} mm)`;
      }
    }

    setWeightInput(ch, mg, { force = false } = {}) {
      const idx = Number(ch);
      if (!Number.isInteger(idx) || idx < 0 || idx >= this.hx711Channels.length) return;
      const val = Number(mg);
      if (!Number.isFinite(val)) return;
      const clamped = Math.max(-5000000, Math.min(50000000, Math.round(val)));
      this.hx711ValuesMg[idx] = clamped;
      this._recordSlotInstanceValue("hx711", idx, clamped);
      this._notifyVisual({ type: "weight", ch: idx, mg: clamped });
      const g = clamped / 1000;
      const entry = this.hx711Channels[idx];
      if (entry.slider && (force || document.activeElement !== entry.slider)) {
        entry.slider.value = String(Math.max(0, Math.min(5000, g)));
      }
      if (entry.numInput && (force || document.activeElement !== entry.numInput)) {
        entry.numInput.value = g.toFixed(1);
      }
    }

    applyInputState(snapshot) {
      if (!snapshot || typeof snapshot !== "object") return;
      const btns = Array.isArray(snapshot.buttons) ? snapshot.buttons : Array.isArray(snapshot.btn) ? snapshot.btn : null;
      if (btns) {
        btns.forEach((v, i) => this.setButtonInput(i, v));
      }
      const adcs = Array.isArray(snapshot.adcs) ? snapshot.adcs : Array.isArray(snapshot.adc) ? snapshot.adc : null;
      if (adcs) {
        adcs.forEach((v, i) => this.setAdcInput(i, v));
      }
      const tempVal = snapshot.temp_mc !== undefined ? snapshot.temp_mc : snapshot.temp;
      if (tempVal !== undefined && tempVal !== null) {
        this.setTempInput(tempVal);
      }
      if (snapshot.dht && typeof snapshot.dht === "object") {
        this.setDhtInput(snapshot.dht.temp, snapshot.dht.hum);
      }
      const distVal = snapshot.distance;
      if (typeof distVal === "number") {
        this.setDistanceInput(distVal);
      } else if (distVal && typeof distVal === "object" && distVal.mm !== undefined) {
        this.setDistanceInput(distVal.mm);
      }
      const weights = snapshot.weights !== undefined ? snapshot.weights : snapshot.weight;
      if (Array.isArray(weights)) {
        weights.forEach((v, i) => {
          if (v !== null && v !== undefined) this.setWeightInput(i, v);
        });
      } else if (weights && typeof weights === "object") {
        for (const [k, v] of Object.entries(weights)) {
          this.setWeightInput(Number(k), v);
        }
      }
      if (typeof snapshot.rtc === "string") {
        this.setRtc({ time: snapshot.rtc });
      } else if (snapshot.rtc && typeof snapshot.rtc === "object" && typeof snapshot.rtc.time === "string") {
        this.setRtc(snapshot.rtc);
      }
      if (snapshot.joysticks && typeof snapshot.joysticks === "object") {
        for (let i = 0; i < this.joystickStates.length; i++) {
          const rec = Array.isArray(snapshot.joysticks)
            ? snapshot.joysticks[i]
            : snapshot.joysticks[String(i)];
          this.setJoystickInput(i, rec || { x: 2048, y: 2048 });
        }
      }
      if (snapshot.bme280 && typeof snapshot.bme280 === "object") {
        this.setBme280Input(snapshot.bme280);
      }
      if (snapshot.bh1750 && typeof snapshot.bh1750 === "object") {
        this.setBh1750Input(snapshot.bh1750);
      }
      if (snapshot.ads1115 && typeof snapshot.ads1115 === "object") {
        this.setAds1115Input(snapshot.ads1115);
      }
      if (snapshot.ina219 && typeof snapshot.ina219 === "object") {
        this.setIna219Input(snapshot.ina219);
      }
      if (Array.isArray(snapshot.ds18b20)) {
        this.setDs18b20Input(snapshot.ds18b20);
      }
      if (snapshot.mcp3008 && typeof snapshot.mcp3008 === "object") {
        this.setMcp3008Input(snapshot.mcp3008, { sparse: true });
      }
    }

    setRtcRunning(running) {
      const next = Boolean(running);
      if (next === this.rtcRunning) return;
      if (next) {
        this.rtcAnchorPerfMs = performance.now();
        this.rtcRunning = true;
        if (this.rtcTickTimer === null) {
          this.rtcTickTimer = setInterval(() => this._renderRtcDisplay(), 250);
        }
      } else {
        this.rtcBaseMs += Math.max(0, performance.now() - this.rtcAnchorPerfMs);
        this.rtcRunning = false;
        if (this.rtcTickTimer !== null) {
          clearInterval(this.rtcTickTimer);
          this.rtcTickTimer = null;
        }
      }
      this._renderRtcDisplay();
    }

    /* ---------- Dynamic Board Wiring (PROJECT_SPEC §13.5 & §13.10) ---------- */
    _hexToRgbTriplet(hex) {
      const s = typeof hex === "string" ? hex.trim() : "";
      const m = s.match(/^#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i);
      if (!m) return null;
      return `${parseInt(m[1], 16)}, ${parseInt(m[2], 16)}, ${parseInt(m[3], 16)}`;
    }

    _setLedSlotColor(i, colorHex) {
      const entry = this.ledSlots?.[i];
      if (!entry) return;
      const clean = typeof colorHex === "string" && /^#[0-9a-f]{6}$/i.test(colorHex.trim()) ? colorHex.trim().toLowerCase() : "";
      const rgb = clean ? this._hexToRgbTriplet(clean) : null;
      if (clean && rgb) {
        entry.slot.dataset.ledColor = clean;
        entry.dome.style.setProperty("--led-rgb", rgb);
      } else {
        delete entry.slot.dataset.ledColor;
        entry.dome.style.removeProperty("--led-rgb");
      }
    }

    _profileOnboardLeds(profile) {
      const parts = Array.isArray(profile?.layout?.parts) ? profile.layout.parts : [];
      const onboardPinSet = new Set();
      for (const bp of parts) {
        if (!bp?.pin) continue;
        const kind = String(bp.kind || "").toLowerCase();
        const role = String(bp.role || (bp.pin ? "gpio" : "")).toLowerCase();
        if (role && role !== "gpio") continue;
        const nameUpper = String(bp.name || "").toUpperCase();
        const isLed =
          kind === "led" ||
          (!kind &&
            (/^LD\d+$/.test(nameUpper) ||
              nameUpper === "LED" ||
              nameUpper.startsWith("LED_") ||
              nameUpper.startsWith("LED ") ||
              nameUpper.startsWith("PC13")));
        if (isLed) onboardPinSet.add(String(bp.pin).trim().toUpperCase());
      }
      if (onboardPinSet.size === 0) return [];
      const defLeds = Array.isArray(profile?.wiring?.leds) ? profile.wiring.leds : [];
      const ordered = [];
      for (const pin of defLeds) {
        const up = String(pin || "").trim().toUpperCase();
        if (up && onboardPinSet.has(up)) ordered.push(String(pin).trim());
      }
      if (ordered.length > 0) return ordered;
      return Array.from(onboardPinSet);
    }

    _profileOnboardWs2812(profile) {
      const parts = Array.isArray(profile?.layout?.parts) ? profile.layout.parts : [];
      for (const bp of parts) {
        if (!bp?.pin) continue;
        if (String(bp.kind || "").toLowerCase() === "ws2812") {
          return {
            pin: String(bp.pin).trim(),
            count: 1,
            name: bp.label || bp.name || "RGB",
          };
        }
      }
      return null;
    }

    _profileOnboardButtons(profile) {
      const parts = Array.isArray(profile?.layout?.parts) ? profile.layout.parts : [];
      const onboardBtnByPin = new Map();
      for (const bp of parts) {
        if (!bp?.pin) continue;
        const kind = String(bp.kind || "").toLowerCase();
        const nameUpper = String(bp.name || "").toUpperCase();
        const isBtn =
          (kind === "button" && Boolean(bp.pin)) ||
          (!kind && (nameUpper === "B1" || nameUpper === "BOOT"));
        if (isBtn) onboardBtnByPin.set(String(bp.pin).trim().toUpperCase(), bp);
      }
      if (onboardBtnByPin.size === 0) return [];
      const defBtns = Array.isArray(profile?.wiring?.buttons) ? profile.wiring.buttons : [];
      const resolveActiveLow = (bp, wiringItem, btnIdx) => {
        if (bp && bp.active_low !== undefined) return Boolean(bp.active_low);
        if (wiringItem && typeof wiringItem === "object" && wiringItem.active_low !== undefined) {
          return Boolean(wiringItem.active_low);
        }
        if (btnIdx >= 0 && profile?.buttons?.[btnIdx]?.default_active_low !== undefined) {
          return Boolean(profile.buttons[btnIdx].default_active_low);
        }
        const upPin = String(bp?.pin || "").trim().toUpperCase();
        const metaMatch = Array.isArray(profile?.buttons)
          ? profile.buttons.find((b) => String(b?.label || "").toUpperCase().startsWith(upPin))
          : null;
        if (metaMatch && metaMatch.default_active_low !== undefined) return Boolean(metaMatch.default_active_low);
        if (profile?.buttons?.[0]?.default_active_low !== undefined) {
          return Boolean(profile.buttons[0].default_active_low);
        }
        return false;
      };
      const ordered = [];
      for (let idx = 0; idx < defBtns.length; idx++) {
        const item = defBtns[idx];
        const pin = typeof item === "object" && item !== null ? item.pin : item;
        const up = String(pin || "").trim().toUpperCase();
        if (up && onboardBtnByPin.has(up)) {
          ordered.push({
            pin: String(pin).trim(),
            active_low: resolveActiveLow(onboardBtnByPin.get(up), item, idx),
          });
        }
      }
      if (ordered.length > 0) return ordered;
      return Array.from(onboardBtnByPin.values()).map((bp, idx) => ({
        pin: bp.pin,
        active_low: resolveActiveLow(bp, null, idx),
      }));
    }

    _pinLabel(profile, pinName) {
      if (!pinName) return "";
      const key = String(pinName);
      const pins = Array.isArray(profile?.pins) ? profile.pins : [];
      const hit = pins.find((p) => p.name === key);
      return hit ? hit.label || hit.name : key;
    }

    applyWiring(wiring, profile, { forceShowE1 = false } = {}) {
      this.adcVref = Number(profile?.logic_v) > 0 ? Number(profile.logic_v) : ADC_VREF;
      this.adcBits = Number(profile?.specs?.adc_bits) > 0 ? Number(profile.specs.adc_bits) : 12;
      this._syncAdcSubtitle();
      if (!wiring || typeof wiring !== "object") {
        // Restore default banks when no wiring object (old bridge / generic)
        if (this.oledModuleEl) this.oledModuleEl.hidden = false;
        if (this.ledsModuleEl) this.ledsModuleEl.hidden = false;
        if (this.buttonsModuleEl) this.buttonsModuleEl.hidden = false;
        if (this.adcModuleEl) this.adcModuleEl.hidden = false;
        for (let i = 0; i < LED_COUNT; i++) {
          this.ledSlots[i].slot.hidden = false;
          this._setLedSlotColor(i, profile?.leds?.[i]?.color || "");
        }
        for (let i = 0; i < BTN_COUNT; i++) this.btnUnitEls[i].hidden = i >= 4;
        for (let ch = 0; ch < ADC_COUNT; ch++) {
          this.adcCardEls[ch].hidden = ch >= 2;
          if (this.adcReadouts[ch]) this._updateAdcVisual(ch, this.adcValues[ch] || 0);
        }
        this.hasLcd2004Wired = false;
        this.hasDs1307Wired = false;
        this.hasDs3231Wired = false;
        this._setLcdDims(2, 16);

        if (this.lcdModuleEl) this.lcdModuleEl.hidden = false;
        if (this.dhtModuleEl) this.dhtModuleEl.hidden = false;
        if (this.servoModuleEl) this.servoModuleEl.hidden = false;
        if (this.hcsr04ModuleEl) this.hcsr04ModuleEl.hidden = false;
        if (this.rgbModuleEl) this.rgbModuleEl.hidden = false;
        if (this.hx711ModuleEl) this.hx711ModuleEl.hidden = true;
        if (this.ds3231ModuleEl) this.ds3231ModuleEl.hidden = true;
        if (this.motorModuleEl) this.motorModuleEl.hidden = true;
        if (this.stepperModuleEl) this.stepperModuleEl.hidden = true;
        if (this.sr595ModuleEl) this.sr595ModuleEl.hidden = true;
        if (this.encoderModuleEl) this.encoderModuleEl.hidden = true;
        if (this.keypadModuleEl) this.keypadModuleEl.hidden = true;
        if (this.joystickModuleEl) this.joystickModuleEl.hidden = true;
        if (this.phaseESectionEl) this.phaseESectionEl.hidden = false;
        if (this.lcdLabelEl) this.lcdLabelEl.textContent = "I2C @0x27";
        if (this.dhtLabelEl) this.dhtLabelEl.textContent = "DHT22 · vhal_dht_*";
        if (this.servoLabelEl) this.servoLabelEl.textContent = "500–2500 µs";
        if (this.hcsr04LabelEl) this.hcsr04LabelEl.textContent = "2–400 cm · vhal_distance_mm";
        if (this.rgbLabelEl) this.rgbLabelEl.textContent = "vhal_rgb_write";
        for (let i = 0; i < this.servoUnits.length; i++) {
          this.servoUnits[i].unit.hidden = i >= 2;
          this.servoUnits[i].label.textContent = `Servo ${i}`;
        }
        return;
      }

      // 1. LEDs (fall back to physical onboard LEDs when blank board has no custom wiring.leds yet)
      const rawLeds = Array.isArray(wiring.leds) ? wiring.leds : [];
      const leds = rawLeds.length > 0 ? rawLeds : this._profileOnboardLeds(profile);
      // Phase P2c (§34.7) & M1 (§36.2/36.6): profile.leds[k].active_low and profile.leds[k].color
      // only apply when slot is wired to that exact default board LED pin (never to expander or external pins).
      const activeLowBoardPins = new Set();
      const boardLedColorByPin = new Map();
      const profDefaultLeds = Array.isArray(profile?.wiring?.leds) ? profile.wiring.leds : [];
      const profLedMeta = Array.isArray(profile?.leds) ? profile.leds : [];
      for (let k = 0; k < profLedMeta.length; k++) {
        const defPin = profDefaultLeds[k] ? String(profDefaultLeds[k]).trim().toUpperCase() : "";
        if (!defPin) continue;
        if (profLedMeta[k]?.active_low) {
          activeLowBoardPins.add(defPin);
        }
        if (typeof profLedMeta[k]?.color === "string" && /^#[0-9a-f]{6}$/i.test(profLedMeta[k].color.trim())) {
          boardLedColorByPin.set(defPin, profLedMeta[k].color.trim().toLowerCase());
        }
      }
      // Fallback color from layout.parts for onboard GPIO LEDs (e.g. Arduino L on D13 = #f59e0b)
      for (const bp of Array.isArray(profile?.layout?.parts) ? profile.layout.parts : []) {
        if (!bp?.pin || String(bp.kind || "").toLowerCase() !== "led") continue;
        const role = String(bp.role || "gpio").toLowerCase();
        if (role !== "gpio") continue;
        const up = String(bp.pin).trim().toUpperCase();
        if (!boardLedColorByPin.has(up) && typeof bp.color === "string" && /^#[0-9a-f]{6}$/i.test(bp.color.trim())) {
          boardLedColorByPin.set(up, bp.color.trim().toLowerCase());
        }
      }
      if (this.ledsModuleEl) this.ledsModuleEl.hidden = leds.length === 0;
      for (let i = 0; i < LED_COUNT; i++) {
        const show = i < leds.length;
        this.ledSlots[i].slot.hidden = !show;
        if (show) {
          const pinStr = String(leds[i] || "").trim().toUpperCase();
          const isExtPin = pinStr.includes(":");
          this.ledProfileActiveLow[i] = !isExtPin && activeLowBoardPins.has(pinStr);
          const colorHex = !isExtPin ? (boardLedColorByPin.get(pinStr) || "") : "";
          this._setLedSlotColor(i, colorHex);
          const lbl = this._pinLabel(profile, leds[i]);
          this.ledSlots[i].pinLabel.textContent = lbl;
          this.ledSlots[i].pinLabel.title = lbl;
          this.ledSlots[i].slot.title = this.ledProfileActiveLow[i]
            ? `LED${i}: ${lbl} (active-low)`
            : `LED${i}: ${lbl}`;
          this._renderLedSlot(i);
        } else {
          this.ledProfileActiveLow[i] = false;
          this._setLedSlotColor(i, "");
        }
      }

      // 2. Buttons (fall back to physical onboard USER/BOOT button when blank board has no custom wiring.buttons yet)
      const rawBtns = Array.isArray(wiring.buttons) ? wiring.buttons : [];
      const btns = rawBtns.length > 0 ? rawBtns : this._profileOnboardButtons(profile);
      if (this.buttonsModuleEl) this.buttonsModuleEl.hidden = btns.length === 0;
      for (let i = 0; i < BTN_COUNT; i++) {
        const show = i < btns.length;
        this.btnUnitEls[i].hidden = !show;
        if (show) {
          const item = btns[i];
          const pin = typeof item === "object" && item !== null ? item.pin : item;
          const activeLow =
            typeof item === "object" && item !== null && item.active_low !== undefined
              ? Boolean(item.active_low)
              : Boolean(profile?.buttons?.[i]?.default_active_low);
          const lbl = this._pinLabel(profile, pin);
          this.btnCapElements[i].textContent = lbl;
          this.btnElements[i].dataset.activeLow = String(activeLow);
          this.btnElements[i].classList.toggle("is-board-user", /\bUSER\b|\bB1\b/i.test(lbl));
          this.btnElements[i].title = activeLow
            ? `${lbl} (kích mức thấp / active-low)`
            : `${lbl} (kích mức cao / active-high)`;
          this.btnElements[i].setAttribute("aria-label", `Nút nhấn ${lbl} (phím ${i + 1})`);
        } else {
          delete this.btnElements[i].dataset.activeLow;
          this.btnElements[i].classList.remove("is-board-user");
        }
      }

      // 3. ADC
      const adcs = Array.isArray(wiring.adc) ? wiring.adc : [];
      if (this.adcModuleEl) this.adcModuleEl.hidden = adcs.length === 0;
      for (let ch = 0; ch < ADC_COUNT; ch++) {
        const show = ch < adcs.length;
        this.adcCardEls[ch].hidden = !show;
        if (show) {
          const lbl = this._pinLabel(profile, adcs[ch]);
          this.adcNameEls[ch].textContent = lbl;
          this.adcNameEls[ch].title = lbl;
          this._updateAdcVisual(ch, this.adcValues[ch] || 0);
        }
      }

      // 4. I2C devices (OLED, LM75, LCD1602)
      const i2c = wiring.i2c && typeof wiring.i2c === "object" ? wiring.i2c : null;
      let i2cBusDesc = "";
      if (i2c) {
        if (i2c.bus) {
          const busPair = Array.isArray(profile?.i2c_buses?.[i2c.bus]) ? profile.i2c_buses[i2c.bus] : null;
          const scl = i2c.scl || (busPair ? busPair[0] : "");
          const sda = i2c.sda || (busPair ? busPair[1] : "");
          i2cBusDesc = `${i2c.bus}${scl && sda ? ` · ${scl} SCL / ${sda} SDA` : ""}`;
        } else {
          i2cBusDesc = `${i2c.sda || ""} SDA / ${i2c.scl || ""} SCL`;
        }
      }

      const hasOled = Boolean(i2c && i2c.oled !== false && i2c.oled != null);
      const hasLm75 = Boolean(i2c && i2c.lm75 !== false && i2c.lm75 != null);
      const hasLcd1602 = Boolean(i2c && i2c.lcd1602 !== false && i2c.lcd1602 != null);
      const hasLcd2004 = Boolean(i2c && i2c.lcd2004 !== false && i2c.lcd2004 != null);
      const hasLcd = hasLcd1602 || hasLcd2004 || forceShowE1;
      this.hasLcd2004Wired = hasLcd2004 && !hasLcd1602;
      if (hasLcd2004 && !hasLcd1602) {
        this._setLcdDims(4, 20);
      } else if (hasLcd1602) {
        this._setLcdDims(2, 16);
      }

      if (this.oledModuleEl) this.oledModuleEl.hidden = !hasOled;
      if (hasOled && this.oledI2cLabelEl && i2cBusDesc) {
        const addrHex = typeof i2c.oled === "number" ? ` @0x${i2c.oled.toString(16).toUpperCase()}` : "";
        this.oledI2cLabelEl.textContent = `${i2cBusDesc}${addrHex}`;
        this.oledI2cLabelEl.title = `${i2cBusDesc}${addrHex}`;
      }

      // 5. Phase C (seg7, buzzer, lm75)
      const hasSeg7 = Boolean(wiring.seg7 && typeof wiring.seg7 === "object");
      const hasBuzzer = Boolean(wiring.buzzer);
      if (this.seg7ModuleEl) this.seg7ModuleEl.hidden = !hasSeg7;
      if (hasSeg7 && this.seg7LabelEl) {
        const lbl = `CLK ${this._pinLabel(profile, wiring.seg7.clk)} / DIO ${this._pinLabel(profile, wiring.seg7.dio)}`;
        this.seg7LabelEl.textContent = lbl;
        this.seg7LabelEl.title = lbl;
      }
      if (this.buzzerModuleEl) this.buzzerModuleEl.hidden = !hasBuzzer;
      if (hasBuzzer && this.buzzerLabelEl) {
        const lbl = this._pinLabel(profile, wiring.buzzer);
        this.buzzerLabelEl.textContent = lbl;
        this.buzzerLabelEl.title = lbl;
      }
      if (this.tempModuleEl) this.tempModuleEl.hidden = !hasLm75;
      if (hasLm75 && this.tempLabelEl) {
        const addrHex = typeof i2c.lm75 === "number" ? `@0x${i2c.lm75.toString(16).toUpperCase()}` : "@0x48";
        const lbl = `LM75 ${addrHex} (${i2cBusDesc || "I2C"})`;
        this.tempLabelEl.textContent = lbl;
        this.tempLabelEl.title = lbl;
      }
      if (this.phaseCSectionEl) {
        this.phaseCSectionEl.hidden = !(hasSeg7 || hasBuzzer || hasLm75);
      }

      // 6. Phase E1.2 & F5 (lcd1602/lcd2004, dht, servo, hcsr04, rgb)
      if (this.lcdModuleEl) this.lcdModuleEl.hidden = !hasLcd;
      if (hasLcd && this.lcdLabelEl && i2c) {
        const lcdAddr = hasLcd2004 && !hasLcd1602 ? i2c.lcd2004 : i2c.lcd1602;
        const addrHex = typeof lcdAddr === "number" ? `@0x${lcdAddr.toString(16).toUpperCase()}` : "@0x27";
        const lbl = `${i2cBusDesc || "I2C"} ${addrHex}`;
        this.lcdLabelEl.textContent = lbl;
        this.lcdLabelEl.title = lbl;
      }

      const hasDht = Boolean(wiring.dht && typeof wiring.dht === "object") || forceShowE1;
      if (this.dhtModuleEl) this.dhtModuleEl.hidden = !hasDht;
      if (hasDht && this.dhtLabelEl && wiring.dht) {
        const lbl = `${wiring.dht.type || "DHT22"} · ${this._pinLabel(profile, wiring.dht.pin)}`;
        this.dhtLabelEl.textContent = lbl;
        this.dhtLabelEl.title = lbl;
      }

      const servos = Array.isArray(wiring.servo) ? wiring.servo : [];
      const hasServo = servos.length > 0 || forceShowE1;
      if (this.servoModuleEl) this.servoModuleEl.hidden = !hasServo;
      if (hasServo) {
        const count = servos.length > 0 ? Math.min(18, servos.length) : 1;
        this._ensureServoUnits(count);
        for (let i = 0; i < this.servoUnits.length; i++) {
          const show = i < count;
          this.servoUnits[i].unit.hidden = !show;
          if (show) {
            const lbl = servos[i] ? `S${i}: ${this._pinLabel(profile, servos[i])}` : `Servo ${i}`;
            this.servoUnits[i].label.textContent = lbl;
            this.servoUnits[i].label.title = lbl;
          }
        }
        if (this.servoLabelEl) {
          if (servos.length === 0) {
            this.servoLabelEl.textContent = "500–2500 µs";
          } else if (servos.length <= 4) {
            this.servoLabelEl.textContent = servos.map((p) => this._pinLabel(profile, p)).join(", ");
          } else {
            this.servoLabelEl.textContent = `${servos.length} kênh (${servos.slice(0, 2).map((p) => this._pinLabel(profile, p)).join(", ")}…)`;
          }
        }
      }

      const hasHcsr04 = Boolean(wiring.hcsr04 && typeof wiring.hcsr04 === "object") || forceShowE1;
      if (this.hcsr04ModuleEl) this.hcsr04ModuleEl.hidden = !hasHcsr04;
      if (hasHcsr04 && this.hcsr04LabelEl && wiring.hcsr04) {
        const lbl = `TRIG ${this._pinLabel(profile, wiring.hcsr04.trig)} / ECHO ${this._pinLabel(profile, wiring.hcsr04.echo)}`;
        this.hcsr04LabelEl.textContent = lbl;
        this.hcsr04LabelEl.title = lbl;
      }

      const hasRgb = Boolean(wiring.rgb && typeof wiring.rgb === "object") || forceShowE1;
      if (this.rgbModuleEl) this.rgbModuleEl.hidden = !hasRgb;
      if (hasRgb && this.rgbLabelEl && wiring.rgb) {
        const lbl = `R:${wiring.rgb.r} G:${wiring.rgb.g} B:${wiring.rgb.b}${wiring.rgb.common_anode ? " (CA)" : ""}`;
        this.rgbLabelEl.textContent = lbl;
        this.rgbLabelEl.title = lbl;
      }

      // 7. Phase E4 (HX711 load cells & DS3231 RTC) — only shown when explicitly wired
      const hxList = Array.isArray(wiring.hx711) ? wiring.hx711.slice(0, 2) : [];
      const hasHx711 = hxList.length > 0;
      if (this.hx711ModuleEl) this.hx711ModuleEl.hidden = !hasHx711;
      if (hasHx711) {
        for (let i = 0; i < this.hx711Channels.length; i++) {
          const show = i < hxList.length;
          const entry = this.hx711Channels[i];
          entry.card.hidden = !show;
          if (show) {
            const cfg = hxList[i] || {};
            const sck = cfg.sck || "—";
            const dt = cfg.dt || "—";
            const pinText = `SCK ${sck} · DT ${dt}`;
            entry.nameEl.textContent = `Cân ${i + 1}`;
            entry.pinsEl.textContent = pinText;
            entry.pinsEl.title = `${pinText} (scale ${cfg.scale ?? 420})`;
          }
        }
        if (this.hx711LabelEl) {
          this.hx711LabelEl.textContent = `${hxList.length} kênh · 0–5000 g`;
        }
      }

      const hasDs3231 = Boolean(i2c && i2c.ds3231 !== false && i2c.ds3231 != null);
      const hasDs1307 = Boolean(i2c && i2c.ds1307 !== false && i2c.ds1307 != null);
      const hasRtc = hasDs3231 || hasDs1307;
      this.hasDs3231Wired = hasDs3231;
      this.hasDs1307Wired = hasDs1307;
      if (this.ds3231ModuleEl) this.ds3231ModuleEl.hidden = !hasRtc;
      if (hasRtc && this.ds3231LabelEl) {
        const rtcAddr = hasDs3231 ? i2c.ds3231 : i2c.ds1307;
        const addrHex = typeof rtcAddr === "number" ? `@0x${rtcAddr.toString(16).toUpperCase()}` : "@0x68";
        const lbl = `${i2cBusDesc || "I2C"} ${addrHex}`;
        this.ds3231LabelEl.textContent = lbl;
        this.ds3231LabelEl.title = lbl;
      }

      // 8. Phase F6 (§21.6): Motors, Steppers, 74HC595, Encoders, Keypad — only shown when explicitly wired
      const motorList = Array.isArray(wiring.motors) ? wiring.motors.slice(0, 2) : [];
      const hasMotor = motorList.length > 0;
      if (this.motorModuleEl) this.motorModuleEl.hidden = !hasMotor;
      if (hasMotor) {
        for (let i = 0; i < this.motorUnits.length; i++) {
          const show = i < motorList.length;
          const u = this.motorUnits[i];
          u.unit.hidden = !show;
          if (show) {
            const cfg = motorList[i] || {};
            const pinTxt = `IN1 ${cfg.in1 || "—"} · IN2 ${cfg.in2 || "—"}${cfg.en ? ` · ENA ${cfg.en}` : " · ENA 100%"}`;
            u.nameEl.textContent = `Động cơ ${i + 1}`;
            u.pinsEl.textContent = pinTxt;
            u.pinsEl.title = pinTxt;
          }
        }
        if (this.motorLabelEl) this.motorLabelEl.textContent = `${motorList.length} kênh L298N`;
      }

      const stepperList = Array.isArray(wiring.steppers) ? wiring.steppers.slice(0, 2) : [];
      const hasStepper = stepperList.length > 0;
      if (this.stepperModuleEl) this.stepperModuleEl.hidden = !hasStepper;
      if (hasStepper) {
        for (let i = 0; i < this.stepperUnits.length; i++) {
          const show = i < stepperList.length;
          const u = this.stepperUnits[i];
          u.unit.hidden = !show;
          if (show) {
            const cfg = stepperList[i] || {};
            const pinTxt = `${cfg.in1 || "—"}/${cfg.in2 || "—"}/${cfg.in3 || "—"}/${cfg.in4 || "—"}`;
            u.nameEl.textContent = `Stepper ${i + 1}`;
            u.pinsEl.textContent = pinTxt;
            u.pinsEl.title = pinTxt;
          }
        }
        if (this.stepperLabelEl) this.stepperLabelEl.textContent = `${stepperList.length} kênh ULN2003`;
      }

      const srList = Array.isArray(wiring.sr595) ? wiring.sr595.slice(0, 2) : [];
      const hasSr595 = srList.length > 0;
      if (this.sr595ModuleEl) this.sr595ModuleEl.hidden = !hasSr595;
      if (hasSr595) {
        for (let i = 0; i < this.sr595Units.length; i++) {
          const show = i < srList.length;
          const u = this.sr595Units[i];
          u.unit.hidden = !show;
          if (show) {
            const cfg = srList[i] || {};
            const pinTxt = `DS ${cfg.ds || "—"} · SH ${cfg.shcp || "—"} · ST ${cfg.stcp || "—"}`;
            u.nameEl.textContent = `74HC595 #${i + 1}`;
            u.pinsEl.textContent = pinTxt;
            u.pinsEl.title = pinTxt;
          }
        }
        if (this.sr595LabelEl) this.sr595LabelEl.textContent = `${srList.length} IC · Q0..Q7`;
      }

      const encList = Array.isArray(wiring.encoders) ? wiring.encoders.slice(0, 2) : [];
      const hasEncoder = encList.length > 0;
      if (this.encoderModuleEl) this.encoderModuleEl.hidden = !hasEncoder;
      if (hasEncoder) {
        for (let i = 0; i < this.encoderUnits.length; i++) {
          const show = i < encList.length;
          const u = this.encoderUnits[i];
          u.unit.hidden = !show;
          if (show) {
            const cfg = encList[i] || {};
            const pinTxt = `CLK ${cfg.clk || "—"} · DT ${cfg.dt || "—"}${cfg.sw ? ` · SW ${cfg.sw}` : ""}`;
            u.nameEl.textContent = `Encoder ${i + 1}`;
            u.pinsEl.textContent = pinTxt;
            u.pinsEl.title = pinTxt;
          }
        }
        if (this.encoderLabelEl) this.encoderLabelEl.textContent = `${encList.length} kênh KY-040`;
      }

      const hasKeypad = Boolean(wiring.keypad && typeof wiring.keypad === "object");
      if (this.keypadModuleEl) this.keypadModuleEl.hidden = !hasKeypad;
      if (hasKeypad && this.keypadLabelEl) {
        const rows = Array.isArray(wiring.keypad.rows) ? wiring.keypad.rows.join(",") : "";
        const cols = Array.isArray(wiring.keypad.cols) ? wiring.keypad.cols.join(",") : "";
        const lbl = `R[${rows}] · C[${cols}]`;
        this.keypadLabelEl.textContent = lbl;
        this.keypadLabelEl.title = lbl;
      }

      const joyList = Array.isArray(wiring.joysticks) ? wiring.joysticks.slice(0, 2) : [];
      const hasJoystick = joyList.length > 0;
      if (this.joystickModuleEl) this.joystickModuleEl.hidden = !hasJoystick;
      if (hasJoystick) {
        for (let i = 0; i < this.joystickUnits.length; i++) {
          const jw = joyList[i];
          const u = this.joystickUnits[i];
          if (!u) continue;
          u.unit.hidden = !jw;
          if (jw) {
            const pX = this._pinLabel(profile, jw.x);
            const pY = this._pinLabel(profile, jw.y);
            const pSw = jw.sw ? this._pinLabel(profile, jw.sw) : "—";
            u.pinsEl.textContent = `VRx ${pX} · VRy ${pY} · SW ${pSw}`;
            u.pinsEl.title = u.pinsEl.textContent;
            this._renderJoystickUnit(i);
          }
        }
        if (this.joystickLabelEl) this.joystickLabelEl.textContent = `${joyList.length} kênh KY-023`;
      }

      // 9. Phase P2a (§32.7): BME280 & BH1750 I2C sensors
      const hasBme280 = Boolean(i2c && i2c.bme280 !== false && i2c.bme280 != null);
      if (this.bme280ModuleEl) this.bme280ModuleEl.hidden = !hasBme280;
      const bmeAddr = hasBme280 && typeof i2c.bme280 === "number" ? i2c.bme280 : null;
      if (bmeAddr !== this._lastBme280Addr) {
        this._lastBme280Addr = bmeAddr;
        this.bme280SendState.temp = 25000;
        this.bme280SendState.hum = 50000;
        this.bme280SendState.press = 101325;
      }
      if (hasBme280 && this.bme280LabelEl) {
        const addrHex = typeof i2c.bme280 === "number" ? `@0x${i2c.bme280.toString(16).toUpperCase()}` : "@0x76";
        const lbl = `${i2cBusDesc || "I2C"} ${addrHex}`;
        this.bme280LabelEl.textContent = lbl;
        this.bme280LabelEl.title = lbl;
      }

      const hasBh1750 = Boolean(i2c && i2c.bh1750 !== false && i2c.bh1750 != null);
      if (this.bh1750ModuleEl) this.bh1750ModuleEl.hidden = !hasBh1750;
      const bhAddr = hasBh1750 && typeof i2c.bh1750 === "number" ? i2c.bh1750 : null;
      if (bhAddr !== this._lastBh1750Addr) {
        this._lastBh1750Addr = bhAddr;
        this.bh1750SendState.lux = 100;
      }
      if (hasBh1750 && this.bh1750LabelEl) {
        const addrHex = typeof i2c.bh1750 === "number" ? `@0x${i2c.bh1750.toString(16).toUpperCase()}` : "@0x23";
        const lbl = `${i2cBusDesc || "I2C"} ${addrHex}`;
        this.bh1750LabelEl.textContent = lbl;
        this.bh1750LabelEl.title = lbl;
      }

      // 10. Phase P2b (§33): ADS1115 & INA219 I2C measurement modules
      const hasAds1115 = Boolean(i2c && i2c.ads1115 !== false && i2c.ads1115 != null);
      if (this.ads1115ModuleEl) this.ads1115ModuleEl.hidden = !hasAds1115;
      const adsAddr = hasAds1115 && typeof i2c.ads1115 === "number" ? i2c.ads1115 : null;
      if (adsAddr !== this._lastAds1115Addr) {
        this._lastAds1115Addr = adsAddr;
        this.ads1115SendState.a0 = 0;
        this.ads1115SendState.a1 = 0;
        this.ads1115SendState.a2 = 0;
        this.ads1115SendState.a3 = 0;
      }
      if (hasAds1115 && this.ads1115LabelEl) {
        const addrHex = typeof i2c.ads1115 === "number" ? `@0x${i2c.ads1115.toString(16).toUpperCase()}` : "@0x48";
        const lbl = `${i2cBusDesc || "I2C"} ${addrHex}`;
        this.ads1115LabelEl.textContent = lbl;
        this.ads1115LabelEl.title = lbl;
      }

      const hasIna219 = Boolean(i2c && i2c.ina219 !== false && i2c.ina219 != null);
      if (this.ina219ModuleEl) this.ina219ModuleEl.hidden = !hasIna219;
      const inaAddr = hasIna219 && typeof i2c.ina219 === "number" ? i2c.ina219 : null;
      if (inaAddr !== this._lastIna219Addr) {
        this._lastIna219Addr = inaAddr;
        this.ina219SendState.bus_mv = 5000;
        this.ina219SendState.current_ma = 0;
      }
      if (hasIna219 && this.ina219LabelEl) {
        const addrHex = typeof i2c.ina219 === "number" ? `@0x${i2c.ina219.toString(16).toUpperCase()}` : "@0x40";
        const lbl = `${i2cBusDesc || "I2C"} ${addrHex}`;
        this.ina219LabelEl.textContent = lbl;
        this.ina219LabelEl.title = lbl;
      }

      // 11. Phase P3 (§35.6): DS18B20 (1-Wire) & WS2812 (NeoPixel)
      const ow = wiring.onewire && typeof wiring.onewire === "object" ? wiring.onewire : null;
      const hasOneWire = Boolean(ow && ow.pin);
      if (this.ds18b20ModuleEl) this.ds18b20ModuleEl.hidden = !hasOneWire;
      if (hasOneWire) {
        const nextSensors = Math.max(1, Math.min(4, Math.round(Number(ow.sensors) || 1)));
        const nextPullup = ow.pullup !== false;
        const nextKey = `${profile?.id || ""}|${ow.pin}|${nextSensors}`;
        const nextRoms = this._getDs18b20RomsList(nextSensors, wiring.onewire_roms);
        const romsChanged =
          nextRoms.length !== this.ds18b20Roms.length ||
          nextRoms.some((r, idx) => r.label !== this.ds18b20Roms[idx]?.label);
        this.ds18b20Pullup = nextPullup;
        if (nextKey !== this._lastOneWireKey) {
          this._lastOneWireKey = nextKey;
          this.ds18b20Sensors = nextSensors;
          this.ds18b20Roms = nextRoms;
          this.ds18b20Temps = new Array(nextSensors).fill(25000);
          for (const tr of this.ds18b20SendStates) {
            if (tr.timerId !== null) {
              clearTimeout(tr.timerId);
              tr.timerId = null;
            }
            tr.lastTemp = 25000;
            tr.lastSentAt = 0;
          }
          if (this.ds18b20SelectedId >= nextSensors) this.ds18b20SelectedId = 0;
          this._rebuildDs18b20Rows();
          this._notifyDs18b20Visual();
        } else if ((romsChanged || this.ds18b20RowEls.length !== nextSensors) && this._ds18b20ActiveDragId === null) {
          this.ds18b20Sensors = nextSensors;
          this.ds18b20Roms = nextRoms;
          this._rebuildDs18b20Rows();
          this._notifyDs18b20Visual();
        }
        if (this.ds18b20LabelEl) {
          const pinLbl = this._pinLabel(profile, ow.pin);
          const lbl = `${nextSensors}/4 cảm biến · DQ=${pinLbl}${nextPullup ? "" : " · không pull-up"}`;
          this.ds18b20LabelEl.textContent = lbl;
          this.ds18b20LabelEl.title = lbl;
        }
      } else if (this._lastOneWireKey !== null) {
        this._lastOneWireKey = null;
        this.ds18b20Sensors = 1;
        this.ds18b20Roms = [this._defaultDs18b20Rom(0)];
        this.ds18b20Temps = [25000];
        this.ds18b20SelectedId = 0;
        for (const tr of this.ds18b20SendStates) {
          if (tr.timerId !== null) {
            clearTimeout(tr.timerId);
            tr.timerId = null;
          }
          tr.lastTemp = 25000;
          tr.lastSentAt = 0;
        }
        this._rebuildDs18b20Rows();
        this._notifyDs18b20Visual();
      }

      const onboardWs = this._profileOnboardWs2812(profile);
      const explicitWs = wiring.ws2812;
      const ws =
        explicitWs && typeof explicitWs === "object" && explicitWs.pin
          ? explicitWs
          : explicitWs !== false && onboardWs
          ? { pin: onboardWs.pin, count: 1 }
          : null;
      const hasWs2812 = Boolean(ws && ws.pin);
      if (this.ws2812ModuleEl) this.ws2812ModuleEl.hidden = !hasWs2812;
      if (hasWs2812) {
        const nextCount = Math.max(1, Math.min(64, Math.round(Number(ws.count) || 8)));
        const isOnboardRgb = Boolean(
          onboardWs &&
            String(ws.pin).trim().toUpperCase() === onboardWs.pin.toUpperCase() &&
            nextCount === 1
        );
        if (this.ws2812ModuleEl) {
          if (isOnboardRgb) this.ws2812ModuleEl.dataset.onboardRgb = "true";
          else delete this.ws2812ModuleEl.dataset.onboardRgb;
        }
        const nextWsKey = `${profile?.id || ""}|${ws.pin}|${nextCount}`;
        if (nextWsKey !== this._lastWs2812Key) {
          this._lastWs2812Key = nextWsKey;
          this.ws2812Count = nextCount;
          this.ws2812Pixels = new Array(nextCount).fill("000000");
          this.ws2812LastTs = 0;
          this._rebuildWs2812Grid(nextCount);
        } else if (this.ws2812PixelEls.length !== nextCount) {
          this._rebuildWs2812Grid(nextCount);
        }
        if (this.ws2812LabelEl) {
          const pinLbl = this._pinLabel(profile, ws.pin);
          const lbl = isOnboardRgb
            ? `1 LED RGB trên board · DIN=${pinLbl}`
            : `${nextCount} LED · DIN=${pinLbl}`;
          this.ws2812LabelEl.textContent = lbl;
          this.ws2812LabelEl.title = lbl;
        }
      } else if (this._lastWs2812Key !== null) {
        this._lastWs2812Key = null;
        if (this.ws2812ModuleEl) delete this.ws2812ModuleEl.dataset.onboardRgb;
        this.ws2812Pixels = new Array(this.ws2812Count).fill("000000");
        this.ws2812LastTs = 0;
        this._scheduleWs2812Render({ immediate: true });
      }

      // Phase P4.0 (§42.8): MAX7219 & MCP3008 on SPI bus
      const spi = wiring.spi && typeof wiring.spi === "object" ? wiring.spi : null;
      const max7219Cfg = spi && spi.max7219 && typeof spi.max7219 === "object" ? spi.max7219 : null;
      const hasMax7219 = Boolean(max7219Cfg && max7219Cfg.cs);
      if (this.max7219ModuleEl) this.max7219ModuleEl.hidden = !hasMax7219;
      if (hasMax7219) {
        const nextCount = Math.max(1, Math.min(4, Math.round(Number(max7219Cfg.count) || 1)));
        const nextMaxKey = `${profile?.id || ""}|${spi.bus || ""}|${spi.sck || ""}|${spi.mosi || ""}|${max7219Cfg.cs}|${nextCount}`;
        if (nextMaxKey !== this._lastMax7219Key) {
          this._lastMax7219Key = nextMaxKey;
          this.max7219Count = nextCount;
          this.max7219Mods = Array.from({ length: nextCount }, () => ({ rows: "0000000000000000", intensity: 0 }));
          this.max7219LastTs = 0;
          this._rebuildMax7219Grid(nextCount);
        } else if (this.max7219PixelEls.length !== nextCount) {
          this._rebuildMax7219Grid(nextCount);
        }
        if (this.max7219LabelEl) {
          const csLbl = this._pinLabel(profile, max7219Cfg.cs);
          const lbl = `${nextCount}× 8×8 · CS=${csLbl}`;
          this.max7219LabelEl.textContent = lbl;
          this.max7219LabelEl.title = lbl;
        }
      } else if (this._lastMax7219Key !== null) {
        this._lastMax7219Key = null;
        this.clearMax7219();
      }

      const mcp3008Cfg = spi && spi.mcp3008 && typeof spi.mcp3008 === "object" ? spi.mcp3008 : null;
      const hasMcp3008 = Boolean(mcp3008Cfg && mcp3008Cfg.cs);
      if (this.mcp3008ModuleEl) this.mcp3008ModuleEl.hidden = !hasMcp3008;
      if (hasMcp3008) {
        const defLogic = profile?.family === "avr" || Number(profile?.logic_v) >= 4.5 ? 5000 : 3300;
        const vrefMv =
          Number.isInteger(Number(mcp3008Cfg.vref_mv)) && Number(mcp3008Cfg.vref_mv) >= 1000 && Number(mcp3008Cfg.vref_mv) <= 5500
            ? Number(mcp3008Cfg.vref_mv)
            : defLogic;
        const nextMcpKey = `${profile?.id || ""}|${spi.bus || ""}|${spi.sck || ""}|${spi.miso || ""}|${spi.mosi || ""}|${mcp3008Cfg.cs}`;
        if (nextMcpKey !== this._lastMcp3008Key) {
          this._lastMcp3008Key = nextMcpKey;
        }
        this.setMcp3008Vref(vrefMv, { clampAndSend: true });
        if (this.mcp3008LabelEl) {
          const csLbl = this._pinLabel(profile, mcp3008Cfg.cs);
          const lbl = `SPI · CS=${csLbl} · VREF ${(vrefMv / 1000).toFixed(2)}V`;
          this.mcp3008LabelEl.textContent = lbl;
          this.mcp3008LabelEl.title = lbl;
        }
      } else if (this._lastMcp3008Key !== null) {
        this._lastMcp3008Key = null;
        this.setMcp3008Input({}, { force: true, sparse: true });
      }

      if (this.phaseESectionEl) {
        this.phaseESectionEl.hidden = !(
          hasLcd ||
          hasDht ||
          hasServo ||
          hasHcsr04 ||
          hasRgb ||
          hasHx711 ||
          hasRtc ||
          hasMotor ||
          hasStepper ||
          hasSr595 ||
          hasEncoder ||
          hasKeypad ||
          hasJoystick ||
          hasBme280 ||
          hasBh1750 ||
          hasAds1115 ||
          hasIna219 ||
          hasOneWire ||
          hasWs2812 ||
          hasMax7219 ||
          hasMcp3008
        );
      }
    }

    applyFeatureSupport(features, emulatorLabel = "emulator") {
      const modules = [
        [this.oledModuleEl, "oled"],
        [this.ledsModuleEl, "gpio_or_pwm"],
        [this.buttonsModuleEl, "btn"],
        [this.adcModuleEl, "adc"],
        [this.seg7ModuleEl, "seg7"],
        [this.buzzerModuleEl, "tone"],
        [this.tempModuleEl, "temp"],
        [this.lcdModuleEl, "lcd"],
        [this.dhtModuleEl, "dht"],
        [this.servoModuleEl, "servo"],
        [this.hcsr04ModuleEl, "hcsr04"],
        [this.rgbModuleEl, "rgb"],
        [this.hx711ModuleEl, "hx711"],
        [this.ds3231ModuleEl, "ds3231"],
        [this.motorModuleEl, "motor"],
        [this.stepperModuleEl, "stepper"],
        [this.sr595ModuleEl, "sr595"],
        [this.encoderModuleEl, "encoder"],
        [this.keypadModuleEl, "keypad"],
        [this.joystickModuleEl, "joystick"],
        [this.bme280ModuleEl, "bme280"],
        [this.bh1750ModuleEl, "bh1750"],
        [this.ads1115ModuleEl, "ads1115"],
        [this.ina219ModuleEl, "ina219"],
        [this.ds18b20ModuleEl, "ds18b20"],
        [this.ws2812ModuleEl, "ws2812"],
        [this.max7219ModuleEl, "max7219"],
        [this.mcp3008ModuleEl, "mcp3008"],
      ];

      if (!Array.isArray(features)) {
        for (const [el] of modules) {
          if (!el) continue;
          el.classList.remove("is-unsupported");
          el.removeAttribute("title");
        }
        this._ds18b20FeatureSupported = true;
        if (this.ds18b20RomSelect) this.ds18b20RomSelect.disabled = false;
        for (const sl of this.ds18b20Sliders) {
          if (sl) sl.disabled = false;
        }
        if (this.ws2812UnsupportedNoteEl) this.ws2812UnsupportedNoteEl.hidden = true;
        if (this.max7219UnsupportedNoteEl) this.max7219UnsupportedNoteEl.hidden = true;
        this._mcp3008FeatureSupported = true;
        for (const sl of Object.values(this.mcp3008Sliders)) {
          if (sl) sl.disabled = false;
        }
        for (const btn of this.mcp3008QuickBtns) {
          if (btn) btn.disabled = false;
        }
        if (this.tempSliderEl) this.tempSliderEl.disabled = false;
        if (this.dhtTempSlider) this.dhtTempSlider.disabled = false;
        if (this.dhtHumSlider) this.dhtHumSlider.disabled = false;
        if (this.hcsr04Slider) this.hcsr04Slider.disabled = false;
        if (this.btnHcsr04None) this.btnHcsr04None.disabled = false;
        for (const ch of this.hx711Channels) {
          ch.slider.disabled = false;
          ch.numInput.disabled = false;
        }
        if (this.ds3231InputEl) this.ds3231InputEl.disabled = false;
        if (this.btnDs3231Set) this.btnDs3231Set.disabled = false;
        if (this.btnDs3231Now) this.btnDs3231Now.disabled = false;
        if (this.bme280TempSlider) this.bme280TempSlider.disabled = false;
        if (this.bme280HumSlider) this.bme280HumSlider.disabled = false;
        if (this.bme280PressSlider) this.bme280PressSlider.disabled = false;
        if (this.bh1750LuxSlider) this.bh1750LuxSlider.disabled = false;
        for (const btn of this.bh1750PresetBtns) btn.disabled = false;
        for (const sl of Object.values(this.ads1115Sliders)) {
          if (sl) sl.disabled = false;
        }
        if (this.ina219BusSlider) this.ina219BusSlider.disabled = false;
        if (this.ina219CurrentSlider) this.ina219CurrentSlider.disabled = false;
        for (const slider of this.adcSliders) slider.disabled = false;
        return;
      }

      const featSet = new Set(features);
      const tip = `Chưa hỗ trợ trên ${emulatorLabel}`;

      for (const [el, key] of modules) {
        if (!el) continue;
        const supported =
          key === "gpio_or_pwm"
            ? featSet.has("gpio") || featSet.has("pwm")
            : key === "lcd"
            ? featSet.has("lcd") || featSet.has("lcd2004")
            : key === "ds3231"
            ? featSet.has("ds3231") || featSet.has("ds1307")
            : featSet.has(key);
        el.classList.toggle("is-unsupported", !supported);
        if (supported) {
          el.removeAttribute("title");
        } else {
          el.title = tip;
        }
      }

      if (this.tempSliderEl) this.tempSliderEl.disabled = !featSet.has("temp");
      const dhtOk = featSet.has("dht");
      if (this.dhtTempSlider) this.dhtTempSlider.disabled = !dhtOk;
      if (this.dhtHumSlider) this.dhtHumSlider.disabled = !dhtOk;
      const srOk = featSet.has("hcsr04");
      if (this.hcsr04Slider) this.hcsr04Slider.disabled = !srOk;
      if (this.btnHcsr04None) this.btnHcsr04None.disabled = !srOk;
      const hxOk = featSet.has("hx711");
      for (const ch of this.hx711Channels) {
        ch.slider.disabled = !hxOk;
        ch.numInput.disabled = !hxOk;
      }
      const rtcOk = featSet.has("ds3231") || featSet.has("ds1307");
      if (this.ds3231InputEl) this.ds3231InputEl.disabled = !rtcOk;
      if (this.btnDs3231Set) this.btnDs3231Set.disabled = !rtcOk;
      if (this.btnDs3231Now) this.btnDs3231Now.disabled = !rtcOk;
      const adcSupported = featSet.has("adc");
      for (const slider of this.adcSliders) {
        slider.disabled = !adcSupported;
      }
      const bmeOk = featSet.has("bme280");
      if (this.bme280TempSlider) this.bme280TempSlider.disabled = !bmeOk;
      if (this.bme280HumSlider) this.bme280HumSlider.disabled = !bmeOk;
      if (this.bme280PressSlider) this.bme280PressSlider.disabled = !bmeOk;
      const bhOk = featSet.has("bh1750");
      if (this.bh1750LuxSlider) this.bh1750LuxSlider.disabled = !bhOk;
      for (const btn of this.bh1750PresetBtns) btn.disabled = !bhOk;
      const adsOk = featSet.has("ads1115");
      for (const sl of Object.values(this.ads1115Sliders)) {
        if (sl) sl.disabled = !adsOk;
      }
      const inaOk = featSet.has("ina219");
      if (this.ina219BusSlider) this.ina219BusSlider.disabled = !inaOk;
      if (this.ina219CurrentSlider) this.ina219CurrentSlider.disabled = !inaOk;
      const dsOk = featSet.has("ds18b20");
      this._ds18b20FeatureSupported = dsOk;
      if (this.ds18b20RomSelect) this.ds18b20RomSelect.disabled = !dsOk;
      for (const sl of this.ds18b20Sliders) {
        if (sl) sl.disabled = !dsOk;
      }
      const wsOk = featSet.has("ws2812");
      if (this.ws2812UnsupportedNoteEl) {
        this.ws2812UnsupportedNoteEl.hidden = wsOk;
        this.ws2812UnsupportedNoteEl.textContent = tip;
      }
      const maxOk = featSet.has("max7219");
      if (this.max7219UnsupportedNoteEl) {
        this.max7219UnsupportedNoteEl.hidden = maxOk;
        this.max7219UnsupportedNoteEl.textContent = tip;
      }
      const mcpOk = featSet.has("mcp3008");
      this._mcp3008FeatureSupported = mcpOk;
      for (const sl of Object.values(this.mcp3008Sliders)) {
        if (sl) sl.disabled = !mcpOk;
      }
      for (const btn of this.mcp3008QuickBtns) {
        if (btn) btn.disabled = !mcpOk;
      }
    }

    resetOutputs({ keepWs2812 = false, keepMax7219 = false } = {}) {
      for (let i = 0; i < LED_COUNT; i++) {
        this.ledSeen[i] = false;
        this.setGpio(i, 0, { markSeen: false });
      }
      this.clearOled();
      this.setSeg7("00000000", 0);
      this.setTone(0);
      const emptyRows = Array.from({ length: this.lcdDims.rows }, () => "");
      this.setLcd({ rows: emptyRows, cols: this.lcdDims.cols, bl: 0, on: 0, cursor: [0, 0, 0] });
      for (let i = 0; i < this.servoUnits.length; i++) {
        this.setServo(i, 0, { reset: true });
      }
      this.setRgb(0, 0, 0);
      this.setRtcRunning(false);
      this.setMotor(0, 0, 0, false);
      this.setMotor(1, 0, 0, false);
      this.setStepper(0, 0, 0);
      this.setStepper(1, 0, 0);
      this.setSr595(0, 0);
      this.setSr595(1, 0);
      for (const k of Array.from(this.keypadHeldKeys)) {
        this.setKeypadKey(k, false, { send: false });
      }
      this.keypadKbHeldKeys.clear();
      // Phase P1 (§31.6): sw resets to 0 on Stop/Run; x/y axes remain intact
      for (let i = 0; i < this.joystickStates.length; i++) {
        if (this.joystickStates[i]?.sw) {
          this.setJoystickState(i, { sw: 0 }, { send: false });
        }
      }
      // Phase P3 (§35.3): compiling clears WS2812 to black; stopped preserves last frame
      if (!keepWs2812) {
        this.clearWs2812();
      }
      // Phase P4.0 (§42.5): compiling clears MAX7219 to black; stopped preserves last frame
      if (!keepMax7219) {
        this.clearMax7219();
      }
    }

    /**
     * Phase F1 (G1): Move indexed sensor widget values (hx711, adc, buttons) with their
     * instance IDs whenever slots shift (e.g. removing hx711.0 shifts hx711.1 -> hx711.0).
     */
    _syncIndexedInstanceValues(instances) {
      const list = Array.isArray(instances) ? instances : [];
      const bySlotId = new Map();
      for (const inst of list) {
        if (inst && inst.slot && inst.id) {
          bySlotId.set(inst.slot, inst.id);
        }
      }

      // Snapshot current channel values into their currently bound instance IDs first
      for (let i = 0; i < 2; i++) {
        const oldId = this.slotInstanceIds.hx711[i];
        if (oldId) this.instanceSensorState.set(oldId, this.hx711ValuesMg[i] || 0);
      }
      for (let i = 0; i < ADC_COUNT; i++) {
        const oldId = this.slotInstanceIds.adc[i];
        if (oldId) this.instanceSensorState.set(oldId, this.adcValues[i] || 0);
      }
      for (let i = 0; i < BTN_COUNT; i++) {
        const oldId = this.slotInstanceIds.buttons[i];
        if (oldId) this.instanceSensorState.set(oldId, Boolean(this.btnPressed[i]));
      }

      const syncKind = (kind, slotPrefix, count, getCur, applyVal, defaultVal) => {
        for (let i = 0; i < count; i++) {
          const oldId = this.slotInstanceIds[kind][i];
          const newId = bySlotId.get(`${slotPrefix}.${i}`) || null;
          this.slotInstanceIds[kind][i] = newId;
          if (newId === oldId) continue;

          if (newId) {
            if (this.instanceSensorState.has(newId)) {
              applyVal(i, this.instanceSensorState.get(newId));
            } else if (oldId !== null) {
              applyVal(i, defaultVal);
              this.instanceSensorState.set(newId, defaultVal);
            } else {
              // First bind from null (e.g. initial load / reload with bridge input_state): preserve current widget value
              this.instanceSensorState.set(newId, getCur(i));
            }
          } else {
            applyVal(i, defaultVal);
          }
        }
      };

      syncKind(
        "hx711",
        "hx711",
        2,
        (i) => this.hx711ValuesMg[i] || 0,
        (i, v) => this.setWeightInput(i, v, { force: true }),
        0
      );
      syncKind(
        "adc",
        "adc",
        ADC_COUNT,
        (i) => this.adcValues[i] || 0,
        (i, v) => this.setAdcInput(i, v),
        0
      );
      syncKind(
        "buttons",
        "buttons",
        BTN_COUNT,
        (i) => Boolean(this.btnPressed[i]),
        (i, v) => this.setButtonInput(i, v),
        false
      );
    }

    /**
     * Phase F1 (§16.7) & F5 (§20.2): display custom instance names from scene.json on virtual board
     * widgets, apply digital/analog/relay metadata from the catalog, and keep indexed sensor widget
     * values bound to their instance IDs.
     * @param {Array<{id:string, type:string, name:string, slot:string|null}>} instances
     * @param {Object|null} [store]
     */
    applyInstanceNames(instances, store = null) {
      this._syncIndexedInstanceValues(instances);
      const list = Array.isArray(instances) ? instances : [];
      const bySlot = new Map();
      const instBySlot = new Map();
      for (const inst of list) {
        if (inst && inst.slot) {
          instBySlot.set(inst.slot, inst);
          if (inst.name) bySlot.set(inst.slot, inst.name);
        }
      }

      // LEDs & Relays (leds.0..7)
      for (let i = 0; i < LED_COUNT; i++) {
        const inst = instBySlot.get(`leds.${i}`) || null;
        const part = inst && store?.getPartDef ? store.getPartDef(inst.type) : null;
        this.ledMeta[i] =
          inst && (inst.type === "relay" || part?.active_level === 0)
            ? { type: inst.type, activeLevel: part?.active_level ?? 0, name: inst.name }
            : null;
        const name = bySlot.get(`leds.${i}`);
        if (this.ledSlots[i]) {
          if (name) {
            this.ledSlots[i].slot.dataset.instName = name;
            this.ledSlots[i].slot.title = `${name} (${this.ledSlots[i].pinLabel.textContent})`;
          } else {
            delete this.ledSlots[i].slot.dataset.instName;
          }
          this._renderLedSlot(i);
        }
      }

      // Buttons & Digital Sensors (buttons.0..7)
      const P1_DETECT_ACTION_LABELS = {
        limit_switch: "Chạm",
        hall_a3144: "Nam châm",
        vibration_sw420: "Rung",
        tilt: "Nghiêng",
      };
      for (let i = 0; i < BTN_COUNT; i++) {
        const inst = instBySlot.get(`buttons.${i}`) || null;
        const part = inst && store?.getPartDef ? store.getPartDef(inst.type) : null;
        const detectLabel = part?.detect || null;
        const detectMode = detectLabel ? (part?.detect_mode === "hold" ? "hold" : "toggle") : null;
        this.btnMeta[i] = detectLabel ? { type: inst.type, detect: detectLabel, detectMode, name: inst.name } : null;
        const name = bySlot.get(`buttons.${i}`);
        if (this.btnElements[i]) {
          this.btnElements[i].classList.toggle("is-toggle-sensor", detectMode === "toggle");
          this.btnElements[i].classList.toggle("is-hold-sensor", detectMode === "hold");
          this.btnElements[i].dataset.widgetPartType = inst?.type || "button";
          if (detectMode) {
            this.btnElements[i].dataset.detectMode = detectMode;
          } else {
            delete this.btnElements[i].dataset.detectMode;
          }
          this.btnElements[i].setAttribute("aria-pressed", String(Boolean(this.btnPressed[i])));
          if (name) {
            this.btnElements[i].dataset.instName = name;
            this.btnElements[i].title = detectLabel
              ? `${name} · ${detectLabel} (${this.btnCapElements[i].textContent})`
              : `${name} · ${this.btnCapElements[i].textContent}`;
          } else {
            delete this.btnElements[i].dataset.instName;
          }
          if (this.btnKeyElements[i]) {
            const actionLbl = inst?.type && P1_DETECT_ACTION_LABELS[inst.type] ? P1_DETECT_ACTION_LABELS[inst.type] : detectLabel;
            this.btnKeyElements[i].textContent = actionLbl || (i < 4 ? `Key ${i + 1}` : `Slot ${i}`);
          }
        }
      }

      // Pots & Analog Sensors (adc.0..3)
      for (let ch = 0; ch < ADC_COUNT; ch++) {
        const inst = instBySlot.get(`adc.${ch}`) || null;
        const part = inst && store?.getPartDef ? store.getPartDef(inst.type) : null;
        const analogSpec = part?.analog || null;
        this.adcMeta[ch] = analogSpec ? { type: inst.type, analog: analogSpec, name: inst.name } : null;
        const slider = this.adcSliders[ch];
        if (slider) {
          if (analogSpec) {
            slider.min = String(analogSpec.min);
            slider.max = String(analogSpec.max);
            slider.step = "1";
            slider.dataset.widgetPartType = inst.type;
            slider.dataset.analogUnit = analogSpec.unit || "";
            slider.setAttribute("aria-label", `${inst.name || part.name} (${analogSpec.unit})`);
            const physVal = Math.round(adcToAnalogPhysical(this.adcValues[ch], analogSpec));
            slider.value = String(physVal);
          } else {
            slider.min = "0";
            slider.max = String(ADC_MAX);
            slider.step = "1";
            slider.dataset.widgetPartType = inst?.type || "pot";
            delete slider.dataset.analogUnit;
            slider.setAttribute("aria-label", `Biến trở ADC ${ch}`);
            slider.value = String(this.adcValues[ch]);
          }
        }
        const name = bySlot.get(`adc.${ch}`);
        if (name && this.adcNameEls[ch]) {
          const pinPart = this.adcNameEls[ch].title || this.adcNameEls[ch].textContent;
          this.adcNameEls[ch].textContent = `${name} (${pinPart})`;
        }
        this._updateAdcVisual(ch, this.adcValues[ch]);
      }

      for (let i = 0; i < this.servoUnits.length; i++) {
        const name = bySlot.get(`servo.${i}`);
        if (name && this.servoUnits[i]) {
          this.servoUnits[i].label.textContent = name;
        }
      }
      for (let i = 0; i < this.hx711Channels.length; i++) {
        const name = bySlot.get(`hx711.${i}`);
        if (name && this.hx711Channels[i]) {
          this.hx711Channels[i].nameEl.textContent = name;
        }
      }
      for (let i = 0; i < this.motorUnits.length; i++) {
        const name = bySlot.get(`motors.${i}`);
        if (name && this.motorUnits[i]) this.motorUnits[i].nameEl.textContent = name;
      }
      for (let i = 0; i < this.stepperUnits.length; i++) {
        const name = bySlot.get(`steppers.${i}`);
        if (name && this.stepperUnits[i]) this.stepperUnits[i].nameEl.textContent = name;
      }
      for (let i = 0; i < this.sr595Units.length; i++) {
        const name = bySlot.get(`sr595.${i}`);
        if (name && this.sr595Units[i]) this.sr595Units[i].nameEl.textContent = name;
      }
      for (let i = 0; i < this.encoderUnits.length; i++) {
        const name = bySlot.get(`encoders.${i}`);
        if (name && this.encoderUnits[i]) this.encoderUnits[i].nameEl.textContent = name;
      }
      for (let i = 0; i < this.joystickUnits.length; i++) {
        const name = bySlot.get(`joysticks.${i}`);
        if (name && this.joystickUnits[i]) this.joystickUnits[i].nameEl.textContent = name;
      }

      const setSilkTitle = (moduleEl, slotKeys, fallback) => {
        if (!moduleEl) return;
        const silk = moduleEl.querySelector(".silk-label");
        if (!silk) return;
        const keys = Array.isArray(slotKeys) ? slotKeys : [slotKeys];
        let found = null;
        for (const k of keys) {
          if (bySlot.get(k)) {
            found = bySlot.get(k);
            break;
          }
        }
        silk.textContent = found ? found : fallback;
      };
      setSilkTitle(this.oledModuleEl, "i2c.oled", "OLED1 • SSD1306 128×64 I2C");
      setSilkTitle(this.tempModuleEl, "i2c.lm75", "TEMP SENSOR");
      setSilkTitle(
        this.lcdModuleEl,
        ["i2c.lcd2004", "i2c.lcd1602"],
        this.lcdDims.rows === 4 ? "LCD 20×4 (HD44780)" : "LCD 16×2 (HD44780)"
      );
      setSilkTitle(
        this.ds3231ModuleEl,
        ["i2c.ds3231", "i2c.ds1307"],
        this.hasDs1307Wired && !this.hasDs3231Wired ? "DS1307 RTC" : "DS3231 RTC"
      );
      setSilkTitle(this.seg7ModuleEl, "seg7", "7-SEG 4-DIGIT");
      setSilkTitle(this.buzzerModuleEl, "buzzer", "BUZZER");
      setSilkTitle(this.dhtModuleEl, "dht", "DHT11 / DHT22");
      setSilkTitle(this.hcsr04ModuleEl, "hcsr04", "HC-SR04 ULTRASONIC");
      setSilkTitle(this.rgbModuleEl, "rgb", "LED RGB");
      setSilkTitle(this.keypadModuleEl, "keypad", "BÀN PHÍM 4×4");
      setSilkTitle(this.bme280ModuleEl, "i2c.bme280", "BME280");
      setSilkTitle(this.bh1750ModuleEl, "i2c.bh1750", "BH1750");
      setSilkTitle(this.ads1115ModuleEl, "i2c.ads1115", "ADS1115");
      setSilkTitle(this.ina219ModuleEl, "i2c.ina219", "INA219");
      setSilkTitle(this.ds18b20ModuleEl, "onewire", "DS18B20 (1-Wire)");
      setSilkTitle(this.ws2812ModuleEl, "ws2812", "WS2812 (NeoPixel)");
      setSilkTitle(this.max7219ModuleEl, "spi.max7219", "MAX7219 (8×8 SPI)");
      setSilkTitle(this.mcp3008ModuleEl, "spi.mcp3008", "MCP3008 (ADC 10 bit)");
    }

    /**
     * Phase F1 (§16.6): build current sensor events for active slots in `wiring`
     * so UI can re-sync sensors to bridge/firmware right after Run with changed wiring.
     */
    getCurrentSensorEvents(wiring) {
      const events = [];
      if (!wiring || typeof wiring !== "object") {
        for (let i = 0; i < BTN_COUNT; i++) {
          events.push({ type: "btn", id: i, state: this.btnPressed[i] ? 1 : 0 });
        }
        for (let ch = 0; ch < ADC_COUNT; ch++) {
          events.push({ type: "adc", ch, val: this.adcValues[ch] || 0 });
        }
        events.push({ type: "temp", val: this.tempMc });
        events.push({ type: "dht", temp: this.dhtTempMc, hum: this.dhtHumMpct });
        events.push({ type: "distance", mm: this.distanceNone ? 0 : this.distanceMm });
        return events;
      }
      const w = wiring;
      const btns = Array.isArray(w.buttons) ? w.buttons : [];
      for (let i = 0; i < Math.min(BTN_COUNT, btns.length); i++) {
        events.push({ type: "btn", id: i, state: this.btnPressed[i] ? 1 : 0 });
      }
      const adcs = Array.isArray(w.adc) ? w.adc : [];
      for (let ch = 0; ch < Math.min(ADC_COUNT, adcs.length); ch++) {
        events.push({ type: "adc", ch, val: this.adcValues[ch] || 0 });
      }
      const i2c = w.i2c && typeof w.i2c === "object" ? w.i2c : null;
      if (i2c && i2c.lm75 !== false && i2c.lm75 != null) {
        events.push({ type: "temp", val: this.tempMc });
      }
      if (w.dht && typeof w.dht === "object") {
        events.push({ type: "dht", temp: this.dhtTempMc, hum: this.dhtHumMpct });
      }
      if (w.hcsr04 && typeof w.hcsr04 === "object") {
        events.push({ type: "distance", mm: this.distanceNone ? 0 : this.distanceMm });
      }
      const hxList = Array.isArray(w.hx711) ? w.hx711 : [];
      for (let ch = 0; ch < Math.min(2, hxList.length); ch++) {
        events.push({ type: "weight", ch, mg: this.hx711ValuesMg[ch] || 0 });
      }
      if (i2c && ((i2c.ds3231 !== false && i2c.ds3231 != null) || (i2c.ds1307 !== false && i2c.ds1307 != null))) {
        events.push({ type: "rtc", time: this._formatLocalIso(this._getCurrentRtcDate()) });
      }
      if (i2c && i2c.bme280 !== false && i2c.bme280 != null) {
        events.push({
          type: "bme280",
          temp: this.bme280State.temp,
          hum: this.bme280State.hum,
          press: this.bme280State.press,
        });
      }
      if (i2c && i2c.bh1750 !== false && i2c.bh1750 != null) {
        events.push({ type: "bh1750", lux: this.bh1750Lux });
      }
      if (i2c && i2c.ads1115 !== false && i2c.ads1115 != null) {
        events.push({
          type: "ads1115",
          a0: this.ads1115State.a0,
          a1: this.ads1115State.a1,
          a2: this.ads1115State.a2,
          a3: this.ads1115State.a3,
        });
      }
      if (i2c && i2c.ina219 !== false && i2c.ina219 != null) {
        events.push({
          type: "ina219",
          bus_mv: this.ina219State.bus_mv,
          current_ma: this.ina219State.current_ma,
        });
      }
      if (w.onewire && typeof w.onewire === "object" && w.onewire.pin) {
        const n = Math.max(1, Math.min(4, Math.round(Number(w.onewire.sensors) || 1)));
        for (let i = 0; i < n; i++) {
          const mc = Number.isFinite(this.ds18b20Temps[i]) ? Math.round(this.ds18b20Temps[i]) : 25000;
          events.push({ type: "ds18b20", id: i, temp: mc });
        }
      }
      if (w.spi && typeof w.spi === "object" && w.spi.mcp3008 && typeof w.spi.mcp3008 === "object") {
        const mcpPayload = { type: "mcp3008" };
        let anyCh = false;
        for (let ch = 0; ch < 8; ch++) {
          const key = `ch${ch}`;
          const val = Math.max(0, Math.min(5500, Math.round(Number(this.mcp3008State[key]) || 0)));
          if (val > 0) {
            mcpPayload[key] = val;
            anyCh = true;
          }
        }
        if (anyCh) events.push(mcpPayload);
      }
      return events;
    }
  }

  window.VirtualBoard = VirtualBoard;
})();
