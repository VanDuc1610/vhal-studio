(() => {
  "use strict";

  const MAX_HISTORY = 150; // >= 100 steps per PROJECT_SPEC §16.7

  function deepClone(obj) {
    if (obj === null || obj === undefined) return obj;
    return JSON.parse(JSON.stringify(obj));
  }

  function normPin(val) {
    if (val === null || val === undefined) return "";
    return String(val).trim();
  }

  function genShortId(existingSet, prefix = "p") {
    if (prefix === "o") {
      for (let i = 1; i <= 999; i++) {
        const cand = `o${i}`;
        if (!existingSet || !existingSet.has(cand)) return cand;
      }
    }
    const chars = "abcdefghijklmnopqrstuvwxyz0123456789";
    for (let attempt = 0; attempt < 200; attempt++) {
      let id = prefix;
      for (let i = 0; i < 4; i++) {
        id += chars[Math.floor(Math.random() * chars.length)];
      }
      if (!existingSet || !existingSet.has(id)) return id;
    }
    return `${prefix}${Date.now().toString(36).slice(-6)}`;
  }

  const FALLBACK_CATEGORIES = {
    input: "Nút, núm, bàn phím",
    sensor: "Cảm biến",
    display: "Đèn và màn hình",
    actuator: "Động cơ, còi, relay",
    module: "Module khác",
  };

  const FALLBACK_GROUPS = {
    board: "Board",
    sense: "Cảm nhận",
    input: "Nhập liệu",
    display: "Hiển thị",
    actuator: "Điều khiển",
    comm: "Giao tiếp & thời gian",
    material: "Vật liệu",
    visual: "Chỉ hình",
  };

  const FALLBACK_POPULAR_BOARDS = ["esp32_arduino", "nucleo_f446re"];

  const FALLBACK_CAT_TO_GROUP = {
    sensor: "sense",
    input: "input",
    display: "display",
    actuator: "actuator",
    module: "comm",
  };

  const FALLBACK_PART_CATEGORY = {
    led: "display",
    button: "input",
    pot: "input",
    servo: "actuator",
    hx711: "sensor",
    buzzer: "actuator",
    seg7: "display",
    dht: "sensor",
    hcsr04: "sensor",
    rgb: "display",
    oled: "display",
    lm75: "sensor",
    lcd1602: "display",
    ds3231: "module",
    pir: "sensor",
    line: "sensor",
    obstacle: "sensor",
    reed: "sensor",
    ldr: "sensor",
    soil: "sensor",
    mq2: "sensor",
    rain: "sensor",
    relay: "actuator",
    lcd2004: "display",
    ds1307: "module",
    motor: "actuator",
    stepper: "actuator",
    sr595: "display",
    encoder: "input",
    keypad: "input",
    can_xcvr: "module",
    limit_switch: "input",
    joystick: "input",
    hall_a3144: "sensor",
    vibration_sw420: "sensor",
    tilt: "sensor",
    bme280: "sensor",
    bh1750: "sensor",
    ads1115: "sensor",
    ina219: "sensor",
    mcp23017: "module",
    pca9685: "module",
    ds18b20: "sensor",
    ws2812: "display",
    max7219: "display",
    mcp3008: "sensor",
  };

  /**
   * Fallback catalog matching PROJECT_SPEC §16.2, §20.2, §21.2, §22.2, §31.2, §32.2, §33.2, §34.3, §35.6 & §42.3 ONLY when GET /api/parts is 404 (old bridge).
   * Once GET /api/parts succeeds, the store uses the server catalog exclusively.
   */
  const FALLBACK_PARTS_CATALOG = {
    version: 9,
    categories: { ...FALLBACK_CATEGORIES },
    parts: [
      {
        type: "led",
        name: "LED",
        key: "leds",
        shape: "list",
        max: 8,
        feature: "gpio",
        ext: ["MCP", "PCA"],
        pins: [
          { role: "pin", label: "Anode (+)", field: ".", need: "out" },
          { role: "gnd", label: "Cathode (−)", power: true },
        ],
        props: [],
      },
      {
        type: "button",
        name: "Nút nhấn",
        key: "buttons",
        shape: "list",
        max: 8,
        feature: "btn",
        ext: ["MCP"],
        pins: [
          { role: "pin", label: "Chân nút", field: "pin", need: "in" },
          { role: "gnd", label: "GND", power: true },
        ],
        props: [{ field: "active_low", label: "Kích mức thấp (trống = theo pull của board)", type: "bool", default: null, nullable: true }],
      },
      {
        type: "pot",
        name: "Biến trở (ADC)",
        key: "adc",
        shape: "list",
        max: 4,
        feature: "adc",
        pins: [
          { role: "pin", label: "Con chạy", field: ".", need: "adc" },
          { role: "vcc", label: "VCC", power: true },
          { role: "gnd", label: "GND", power: true },
        ],
        props: [],
      },
      {
        type: "servo",
        name: "Servo SG90",
        key: "servo",
        shape: "list",
        max: 18,
        feature: "servo",
        ext: ["PCA"],
        pins: [
          { role: "pin", label: "Tín hiệu", field: ".", need: "pwm" },
          { role: "vcc", label: "VCC (5V)", power: true },
          { role: "gnd", label: "GND", power: true },
        ],
        props: [],
      },
      {
        type: "hx711",
        name: "Cân HX711",
        key: "hx711",
        shape: "list",
        max: 2,
        feature: "hx711",
        pins: [
          { role: "sck", label: "SCK", field: "sck", need: "out" },
          { role: "dt", label: "DT", field: "dt", need: "in" },
          { role: "vcc", label: "VCC", power: true },
          { role: "gnd", label: "GND", power: true },
        ],
        props: [
          { field: "scale", label: "Hệ số (đếm/g)", type: "number", default: 420, min: -1000000, max: 1000000, nonzero: true },
          { field: "offset", label: "Offset (đếm khi trống)", type: "int", default: 0, min: -8388608, max: 8388607 },
          { field: "rate", label: "Tốc độ (mẫu/s)", type: "enum", values: [10, 80], default: 10 },
        ],
      },
      {
        type: "buzzer",
        name: "Còi buzzer",
        key: "buzzer",
        shape: "single",
        max: 1,
        feature: "tone",
        pins: [
          { role: "pin", label: "+", field: ".", need: "pwm" },
          { role: "gnd", label: "GND", power: true },
        ],
        props: [],
      },
      {
        type: "seg7",
        name: "LED 7 đoạn TM1637",
        key: "seg7",
        shape: "single",
        max: 1,
        feature: "seg7",
        pins: [
          { role: "clk", label: "CLK", field: "clk", need: "out" },
          { role: "dio", label: "DIO", field: "dio", need: "out" },
          { role: "vcc", label: "VCC", power: true },
          { role: "gnd", label: "GND", power: true },
        ],
        props: [],
      },
      {
        type: "dht",
        name: "Cảm biến DHT11/DHT22",
        key: "dht",
        shape: "single",
        max: 1,
        feature: "dht",
        pins: [
          { role: "pin", label: "DATA", field: "pin", need: "out" },
          { role: "vcc", label: "VCC", power: true },
          { role: "gnd", label: "GND", power: true },
        ],
        props: [{ field: "type", label: "Loại", type: "enum", values: ["DHT11", "DHT22"], default: "DHT22" }],
      },
      {
        type: "hcsr04",
        name: "Cảm biến siêu âm HC-SR04",
        key: "hcsr04",
        shape: "single",
        max: 1,
        feature: "hcsr04",
        pins: [
          { role: "trig", label: "TRIG", field: "trig", need: "out" },
          { role: "echo", label: "ECHO", field: "echo", need: "in" },
          { role: "vcc", label: "VCC (5V)", power: true },
          { role: "gnd", label: "GND", power: true },
        ],
        props: [],
      },
      {
        type: "rgb",
        name: "LED RGB",
        key: "rgb",
        shape: "single",
        max: 1,
        feature: "rgb",
        pins: [
          { role: "r", label: "R", field: "r", need: "pwm" },
          { role: "g", label: "G", field: "g", need: "pwm" },
          { role: "b", label: "B", field: "b", need: "pwm" },
          { role: "com", label: "Chân chung", power: true },
        ],
        props: [{ field: "common_anode", label: "Anode chung", type: "bool", default: false }],
      },
      {
        type: "oled",
        name: "Màn OLED SSD1306",
        key: "i2c",
        shape: "i2c",
        max: 1,
        feature: "oled",
        pins: [
          { role: "sda", label: "SDA", field: "sda", need: "out", bus: true },
          { role: "scl", label: "SCL", field: "scl", need: "out", bus: true },
          { role: "vcc", label: "VCC", power: true },
          { role: "gnd", label: "GND", power: true },
        ],
        props: [{ field: "address", label: "Địa chỉ I2C", type: "i2c_addr", default: 60, min: 3, max: 119 }],
      },
      {
        type: "lm75",
        name: "Cảm biến nhiệt LM75",
        key: "i2c",
        shape: "i2c",
        max: 1,
        feature: "temp",
        pins: [
          { role: "sda", label: "SDA", field: "sda", need: "out", bus: true },
          { role: "scl", label: "SCL", field: "scl", need: "out", bus: true },
          { role: "vcc", label: "VCC", power: true },
          { role: "gnd", label: "GND", power: true },
        ],
        props: [{ field: "address", label: "Địa chỉ I2C", type: "i2c_addr", default: 72, min: 3, max: 119 }],
      },
      {
        type: "lcd1602",
        name: "LCD 1602 I2C",
        key: "i2c",
        shape: "i2c",
        max: 1,
        feature: "lcd",
        pins: [
          { role: "sda", label: "SDA", field: "sda", need: "out", bus: true },
          { role: "scl", label: "SCL", field: "scl", need: "out", bus: true },
          { role: "vcc", label: "VCC", power: true },
          { role: "gnd", label: "GND", power: true },
        ],
        props: [{ field: "address", label: "Địa chỉ I2C", type: "i2c_addr", default: 39, min: 3, max: 119 }],
      },
      {
        type: "ds3231",
        name: "Đồng hồ DS3231",
        key: "i2c",
        shape: "i2c",
        max: 1,
        feature: "ds3231",
        pins: [
          { role: "sda", label: "SDA", field: "sda", need: "out", bus: true },
          { role: "scl", label: "SCL", field: "scl", need: "out", bus: true },
          { role: "vcc", label: "VCC", power: true },
          { role: "gnd", label: "GND", power: true },
        ],
        props: [{ field: "address", label: "Địa chỉ I2C", type: "i2c_addr", default: 104, min: 3, max: 119 }],
      },
      // ---- F5 Batch 1 (§20.2) ----
      {
        type: "pir",
        name: "Cảm biến chuyển động PIR HC-SR501",
        key: "buttons",
        shape: "list",
        max: 8,
        feature: "btn",
        detect: "Có chuyển động",
        ext: ["MCP"],
        pins: [
          { role: "pin", label: "OUT", field: "pin", need: "in" },
          { role: "vcc", label: "VCC (5V)", power: true },
          { role: "gnd", label: "GND", power: true },
        ],
        props: [{ field: "active_low", label: "Kích mức thấp", type: "bool", default: false }],
      },
      {
        type: "line",
        name: "Cảm biến dò line TCRT5000",
        key: "buttons",
        shape: "list",
        max: 8,
        feature: "btn",
        detect: "Thấy vạch đen",
        ext: ["MCP"],
        pins: [
          { role: "pin", label: "DO", field: "pin", need: "in" },
          { role: "vcc", label: "VCC", power: true },
          { role: "gnd", label: "GND", power: true },
        ],
        props: [{ field: "active_low", label: "Kích mức thấp", type: "bool", default: true }],
      },
      {
        type: "obstacle",
        name: "Cảm biến vật cản hồng ngoại",
        key: "buttons",
        shape: "list",
        max: 8,
        feature: "btn",
        detect: "Có vật cản",
        ext: ["MCP"],
        pins: [
          { role: "pin", label: "OUT", field: "pin", need: "in" },
          { role: "vcc", label: "VCC", power: true },
          { role: "gnd", label: "GND", power: true },
        ],
        props: [{ field: "active_low", label: "Kích mức thấp", type: "bool", default: true }],
      },
      {
        type: "reed",
        name: "Công tắc từ (reed)",
        key: "buttons",
        shape: "list",
        max: 8,
        feature: "btn",
        detect: "Có nam châm",
        ext: ["MCP"],
        pins: [
          { role: "pin", label: "Chân", field: "pin", need: "in" },
          { role: "gnd", label: "GND", power: true },
        ],
        props: [{ field: "active_low", label: "Kích mức thấp", type: "bool", default: true }],
      },
      {
        type: "ldr",
        name: "Cảm biến ánh sáng (quang trở)",
        key: "adc",
        shape: "list",
        max: 4,
        feature: "adc",
        analog: { label: "Độ sáng", unit: "lux", min: 0, max: 1000, adc_at_min: 4000, adc_at_max: 300 },
        pins: [
          { role: "pin", label: "AO", field: ".", need: "adc" },
          { role: "vcc", label: "VCC", power: true },
          { role: "gnd", label: "GND", power: true },
        ],
        props: [],
      },
      {
        type: "soil",
        name: "Cảm biến độ ẩm đất",
        key: "adc",
        shape: "list",
        max: 4,
        feature: "adc",
        analog: { label: "Độ ẩm đất", unit: "%", min: 0, max: 100, adc_at_min: 4095, adc_at_max: 1500 },
        pins: [
          { role: "pin", label: "AO", field: ".", need: "adc" },
          { role: "vcc", label: "VCC", power: true },
          { role: "gnd", label: "GND", power: true },
        ],
        props: [],
      },
      {
        type: "mq2",
        name: "Cảm biến khí gas MQ-2",
        key: "adc",
        shape: "list",
        max: 4,
        feature: "adc",
        analog: { label: "Nồng độ gas", unit: "ppm", min: 200, max: 10000, adc_at_min: 400, adc_at_max: 3800 },
        pins: [
          { role: "pin", label: "AO", field: ".", need: "adc" },
          { role: "vcc", label: "VCC (5V)", power: true },
          { role: "gnd", label: "GND", power: true },
        ],
        props: [],
      },
      {
        type: "rain",
        name: "Cảm biến mưa",
        key: "adc",
        shape: "list",
        max: 4,
        feature: "adc",
        analog: { label: "Mức ướt", unit: "%", min: 0, max: 100, adc_at_min: 4095, adc_at_max: 1000 },
        pins: [
          { role: "pin", label: "AO", field: ".", need: "adc" },
          { role: "vcc", label: "VCC", power: true },
          { role: "gnd", label: "GND", power: true },
        ],
        props: [],
      },
      {
        type: "relay",
        name: "Module relay 1 kênh",
        key: "leds",
        shape: "list",
        max: 8,
        feature: "gpio",
        active_level: 0,
        ext: ["MCP"],
        pins: [
          { role: "pin", label: "IN", field: ".", need: "out" },
          { role: "vcc", label: "VCC (5V)", power: true },
          { role: "gnd", label: "GND", power: true },
        ],
        props: [],
      },
      {
        type: "lcd2004",
        name: "LCD 2004 I2C",
        key: "i2c",
        shape: "i2c",
        max: 1,
        feature: "lcd2004",
        pins: [
          { role: "sda", label: "SDA", field: "sda", need: "out", bus: true },
          { role: "scl", label: "SCL", field: "scl", need: "out", bus: true },
          { role: "vcc", label: "VCC", power: true },
          { role: "gnd", label: "GND", power: true },
        ],
        props: [{ field: "address", label: "Địa chỉ I2C", type: "i2c_addr", default: 39, min: 3, max: 119 }],
      },
      {
        type: "ds1307",
        name: "Đồng hồ DS1307",
        key: "i2c",
        shape: "i2c",
        max: 1,
        feature: "ds1307",
        pins: [
          { role: "sda", label: "SDA", field: "sda", need: "out", bus: true },
          { role: "scl", label: "SCL", field: "scl", need: "out", bus: true },
          { role: "vcc", label: "VCC", power: true },
          { role: "gnd", label: "GND", power: true },
        ],
        props: [{ field: "address", label: "Địa chỉ I2C", type: "i2c_addr", default: 104, min: 104, max: 104 }],
      },
      // ---- F6 Batch 2 (§21.2) ----
      {
        type: "motor",
        name: "Động cơ DC + L298N (1 kênh)",
        key: "motors",
        shape: "list",
        max: 2,
        feature: "motor",
        pins: [
          { role: "in1", label: "IN1", field: "in1", need: "out" },
          { role: "in2", label: "IN2", field: "in2", need: "out" },
          { role: "en", label: "ENA (PWM)", field: "en", need: "pwm", optional: true },
          { role: "vcc", label: "VCC (5V)", power: true },
          { role: "gnd", label: "GND", power: true },
        ],
        props: [],
      },
      {
        type: "stepper",
        name: "Động cơ bước 28BYJ-48 + ULN2003",
        key: "steppers",
        shape: "list",
        max: 2,
        feature: "stepper",
        pins: [
          { role: "in1", label: "IN1", field: "in1", need: "out" },
          { role: "in2", label: "IN2", field: "in2", need: "out" },
          { role: "in3", label: "IN3", field: "in3", need: "out" },
          { role: "in4", label: "IN4", field: "in4", need: "out" },
          { role: "vcc", label: "VCC (5V)", power: true },
          { role: "gnd", label: "GND", power: true },
        ],
        props: [],
      },
      {
        type: "sr595",
        name: "IC 74HC595 + 8 LED",
        key: "sr595",
        shape: "list",
        max: 2,
        feature: "sr595",
        pins: [
          { role: "ds", label: "DS", field: "ds", need: "out" },
          { role: "shcp", label: "SHCP", field: "shcp", need: "out" },
          { role: "stcp", label: "STCP", field: "stcp", need: "out" },
          { role: "vcc", label: "VCC", power: true },
          { role: "gnd", label: "GND", power: true },
        ],
        props: [],
      },
      {
        type: "encoder",
        name: "Encoder xoay KY-040",
        key: "encoders",
        shape: "list",
        max: 2,
        feature: "encoder",
        pins: [
          { role: "clk", label: "CLK", field: "clk", need: "in" },
          { role: "dt", label: "DT", field: "dt", need: "in" },
          { role: "sw", label: "SW (Nút)", field: "sw", need: "in", optional: true },
          { role: "vcc", label: "VCC", power: true },
          { role: "gnd", label: "GND", power: true },
        ],
        props: [],
      },
      {
        type: "keypad",
        name: "Bàn phím 4×4",
        key: "keypad",
        shape: "single",
        max: 1,
        feature: "keypad",
        pins: [
          { role: "r1", label: "R1", field: "rows.0", need: "out" },
          { role: "r2", label: "R2", field: "rows.1", need: "out" },
          { role: "r3", label: "R3", field: "rows.2", need: "out" },
          { role: "r4", label: "R4", field: "rows.3", need: "out" },
          { role: "c1", label: "C1", field: "cols.0", need: "in" },
          { role: "c2", label: "C2", field: "cols.1", need: "in" },
          { role: "c3", label: "C3", field: "cols.2", need: "in" },
          { role: "c4", label: "C4", field: "cols.3", need: "in" },
        ],
        props: [],
      },
      // ---- G3 (§25.3): CAN Transceiver ----
      {
        type: "can_xcvr",
        name: "Transceiver CAN (SN65HVD230 / TJA1050)",
        category: "module",
        key: "can",
        shape: "list",
        max: 2,
        feature: "can",
        pins: [
          { role: "txd", label: "TXD", field: "tx", need: "out" },
          { role: "rxd", label: "RXD", field: "rx", need: "in" },
          { role: "vcc", label: "VCC", power: true },
          { role: "gnd", label: "GND", power: true },
          { role: "canh", label: "CANH", link: true },
          { role: "canl", label: "CANL", link: true },
        ],
        props: [
          {
            field: "chip",
            label: "IC Transceiver",
            type: "enum",
            values: ["sn65hvd230", "tja1050"],
            default: "sn65hvd230",
          },
        ],
      },
      // ---- Phase P1 (§31.2): 5 GPIO/ADC Parts ----
      {
        type: "limit_switch",
        title: "Công tắc hành trình",
        name: "Công tắc hành trình",
        category: "input",
        popular: false,
        key: "buttons",
        shape: "list",
        max: 8,
        feature: "btn",
        detect: "Đang bị chạm",
        detect_mode: "hold",
        ext: ["MCP"],
        tags: ["công tắc hành trình", "cong tac hanh trinh", "hanh trinh", "can gat", "limit switch", "endstop", "microswitch"],
        pins: [
          { role: "pin", label: "C", field: "pin", need: "in" },
          { role: "gnd", label: "GND", power: true },
        ],
        props: [{ field: "active_low", label: "Kích mức thấp", type: "bool", default: true }],
        elec: { vcc: null, ma: { idle: 0, typ: 0, on: 0, peak: 0 }, pullup: true },
      },
      {
        type: "hall_a3144",
        title: "Cảm biến Hall — A3144",
        name: "Cảm biến Hall — A3144",
        category: "sensor",
        popular: false,
        key: "buttons",
        shape: "list",
        max: 8,
        feature: "btn",
        detect: "Có nam châm",
        detect_mode: "toggle",
        ext: ["MCP"],
        tags: ["cảm biến hall", "cam bien hall", "hall", "a3144", "ky003", "ky-003", "nam châm", "nam cham", "từ trường", "tu truong"],
        pins: [
          { role: "pin", label: "OUT", field: "pin", need: "in" },
          { role: "vcc", label: "VCC", power: true },
          { role: "gnd", label: "GND", power: true },
        ],
        props: [{ field: "active_low", label: "Kích mức thấp", type: "bool", default: true }],
        elec: { vcc: [3.3, 5.5], ma: { idle: 4, typ: 4, on: 4, peak: 4 } },
      },
      {
        type: "vibration_sw420",
        title: "Cảm biến rung — SW-420",
        name: "Cảm biến rung — SW-420",
        category: "sensor",
        popular: false,
        key: "buttons",
        shape: "list",
        max: 8,
        feature: "btn",
        detect: "Đang rung",
        detect_mode: "hold",
        ext: ["MCP"],
        tags: ["cảm biến rung", "cam bien rung", "rung", "sw420", "sw-420", "vibration", "chan dong"],
        pins: [
          { role: "pin", label: "DO", field: "pin", need: "in" },
          { role: "vcc", label: "VCC", power: true },
          { role: "gnd", label: "GND", power: true },
        ],
        props: [{ field: "active_low", label: "Kích mức thấp", type: "bool", default: false }],
        elec: { vcc: [3.3, 5.5], ma: { idle: 5, typ: 5, on: 5, peak: 5 } },
      },
      {
        type: "tilt",
        title: "Cảm biến nghiêng — SW-520D",
        name: "Cảm biến nghiêng — SW-520D",
        category: "sensor",
        popular: false,
        key: "buttons",
        shape: "list",
        max: 8,
        feature: "btn",
        detect: "Đang nghiêng",
        detect_mode: "toggle",
        ext: ["MCP"],
        tags: ["cảm biến nghiêng", "cam bien nghieng", "nghiêng", "nghieng", "sw520", "sw-520", "sw520d", "sw-520d", "tilt", "cong tac nghieng"],
        pins: [
          { role: "pin", label: "Chân", field: "pin", need: "in" },
          { role: "gnd", label: "GND", power: true },
        ],
        props: [{ field: "active_low", label: "Kích mức thấp", type: "bool", default: false }],
        elec: { vcc: null, ma: { idle: 0, typ: 0, on: 0, peak: 0 }, pullup: true },
      },
      {
        type: "joystick",
        title: "Joystick 2 trục — KY-023",
        name: "Joystick 2 trục — KY-023",
        category: "input",
        popular: false,
        key: "joysticks",
        shape: "list",
        max: 2,
        feature: "joystick",
        tags: ["joystick", "ky023", "ky-023", "can dieu khien", "cần điều khiển", "2 truc", "vrx", "vry", "analog"],
        pins: [
          { role: "x", label: "VRx", field: "x", need: "adc" },
          { role: "y", label: "VRy", field: "y", need: "adc" },
          { role: "sw", label: "SW", field: "sw", need: "in", optional: true },
          { role: "vcc", label: "VCC", power: true },
          { role: "gnd", label: "GND", power: true },
        ],
        props: [],
        elec: { vcc: [3.3, 5.5], ma: { idle: 1, typ: 1, on: 1, peak: 1 } },
      },
      // ---- Phase P2a (§32.2): BME280 & BH1750 I2C Sensors ----
      {
        type: "bme280",
        title: "Cảm biến nhiệt độ, độ ẩm, áp suất — BME280",
        name: "Cảm biến BME280 (nhiệt độ, độ ẩm, áp suất)",
        category: "sensor",
        group: "sense",
        popular: false,
        key: "i2c",
        shape: "i2c",
        max: 1,
        feature: "bme280",
        tags: [
          "nhiet do", "nhiệt độ", "do am", "độ ẩm", "ap suat", "áp suất",
          "thoi tiet", "thời tiết", "bme280", "gy-bme280",
          "temperature", "humidity", "pressure", "i2c",
        ],
        pins: [
          { role: "sda", label: "SDA", field: "sda", need: "out", bus: true },
          { role: "scl", label: "SCL", field: "scl", need: "out", bus: true },
          { role: "vcc", label: "VCC", power: true },
          { role: "gnd", label: "GND", power: true },
        ],
        props: [
          { field: "address", label: "Địa chỉ I2C (chân SDO)", type: "enum", values: [118, 119], default: 118 },
        ],
        elec: {
          vcc: [3.3, 5.5],
          ma: { idle: 1, on: 1, peak: 1 },
          on: "always",
          out: { sda: "3v3", scl: "3v3" },
          pullup: [],
          vih: {},
          pin_ma: {},
          note: "module GY-BME280 có ổn áp 3,3 V và điện trở kéo lên I2C về 3,3 V",
        },
      },
      {
        type: "bh1750",
        title: "Cảm biến ánh sáng I2C — BH1750",
        name: "Cảm biến ánh sáng BH1750",
        category: "sensor",
        group: "sense",
        popular: false,
        key: "i2c",
        shape: "i2c",
        max: 1,
        feature: "bh1750",
        tags: [
          "anh sang", "ánh sáng", "do sang", "độ sáng",
          "lux", "bh1750", "gy-302", "light", "i2c",
        ],
        pins: [
          { role: "sda", label: "SDA", field: "sda", need: "out", bus: true },
          { role: "scl", label: "SCL", field: "scl", need: "out", bus: true },
          { role: "vcc", label: "VCC", power: true },
          { role: "gnd", label: "GND", power: true },
        ],
        props: [
          { field: "address", label: "Địa chỉ I2C (chân ADDR)", type: "enum", values: [35, 92], default: 35 },
        ],
        elec: {
          vcc: [3.0, 5.5],
          ma: { idle: 0.2, on: 0.2, peak: 0.2 },
          on: "always",
          out: {},
          pullup: ["sda", "scl"],
          vih: {},
          pin_ma: {},
          note: "module GY-302: điện trở kéo lên I2C nối VCC của module",
        },
      },
      // ---- Phase P2b (§33.2): ADS1115 & INA219 I2C Measurement Modules ----
      {
        type: "ads1115",
        title: "Bộ chuyển đổi ADC 16 bit — ADS1115",
        name: "ADC 16 bit ADS1115",
        category: "sensor",
        group: "sense",
        popular: false,
        key: "i2c",
        shape: "i2c",
        max: 1,
        feature: "ads1115",
        tags: [
          "adc", "adc 16 bit", "chuyen doi", "chuyển đổi",
          "do dien ap", "đo điện áp", "ads1115", "ads1x15", "analog", "i2c",
        ],
        pins: [
          { role: "sda", label: "SDA", field: "sda", need: "out", bus: true },
          { role: "scl", label: "SCL", field: "scl", need: "out", bus: true },
          { role: "vcc", label: "VCC", power: true },
          { role: "gnd", label: "GND", power: true },
          { role: "a0", label: "A0", probe: true },
          { role: "a1", label: "A1", probe: true },
          { role: "a2", label: "A2", probe: true },
          { role: "a3", label: "A3", probe: true },
        ],
        props: [
          { field: "address", label: "Địa chỉ I2C (chân ADDR)", type: "enum", values: [72, 73, 74, 75], default: 72 },
        ],
        elec: {
          vcc: [2.0, 5.5],
          ma: { idle: 0.2, on: 0.2, peak: 0.3 },
          on: "always",
          out: {},
          pullup: ["sda", "scl"],
          vih: {},
          pin_ma: {},
          note: "module ADS1115: điện trở kéo lên I2C nối VCC của module",
        },
      },
      {
        type: "ina219",
        title: "Cảm biến dòng/áp I2C — INA219",
        name: "Cảm biến dòng/áp INA219",
        category: "sensor",
        group: "sense",
        popular: false,
        key: "i2c",
        shape: "i2c",
        max: 1,
        feature: "ina219",
        shunt_mohm: 100,
        tags: [
          "dong dien", "dòng điện", "dien ap", "điện áp",
          "cong suat", "công suất", "ampe", "current", "power", "ina219", "i2c",
        ],
        pins: [
          { role: "sda", label: "SDA", field: "sda", need: "out", bus: true },
          { role: "scl", label: "SCL", field: "scl", need: "out", bus: true },
          { role: "vcc", label: "VCC", power: true },
          { role: "gnd", label: "GND", power: true },
          { role: "vin+", label: "VIN+", probe: true },
          { role: "vin-", label: "VIN−", probe: true },
        ],
        props: [
          { field: "address", label: "Địa chỉ I2C (chân A0/A1)", type: "enum", values: [64, 65, 68, 69], default: 64 },
        ],
        elec: {
          vcc: [3.0, 5.5],
          ma: { idle: 1, on: 1, peak: 1 },
          on: "always",
          out: {},
          pullup: ["sda", "scl"],
          vih: {},
          pin_ma: {},
          note: "module INA219: điện trở kéo lên I2C nối VCC; shunt 0,1 Ω (R100)",
        },
      },
      // ---- Phase P2c (§34.3): MCP23017 & PCA9685 I2C Expanders ----
      {
        type: "mcp23017",
        title: "Mở rộng 16 GPIO — MCP23017",
        name: "Mở rộng 16 GPIO MCP23017",
        category: "module",
        group: "comm",
        popular: false,
        key: "i2c",
        shape: "i2c",
        max: 1,
        feature: "mcp23017",
        ext_prefix: "MCP",
        tags: [
          "mo rong chan", "mở rộng chân", "gpio", "16 gpio", "expander", "io expander",
          "mcp23017", "gpa", "gpb", "inta", "intb", "i2c",
        ],
        pins: [
          { role: "sda", label: "SDA", field: "sda", need: "out", bus: true },
          { role: "scl", label: "SCL", field: "scl", need: "out", bus: true },
          { role: "vcc", label: "VCC", power: true },
          { role: "gnd", label: "GND", power: true },
          { role: "inta", label: "INTA (tùy chọn)", field: "inta", need: "in", optional: true },
          { role: "intb", label: "INTB (tùy chọn)", field: "intb", need: "in", optional: true },
          ...Array.from({ length: 8 }, (_, k) => ({
            role: `gpa${k}`,
            label: `GPA${k}`,
            ext_pin: true,
            ext_name: `GPA${k}`,
            ext_caps: ["in", "out"],
          })),
          ...Array.from({ length: 8 }, (_, k) => ({
            role: `gpb${k}`,
            label: `GPB${k}`,
            ext_pin: true,
            ext_name: `GPB${k}`,
            ext_caps: ["in", "out"],
          })),
        ],
        props: [
          { field: "address", label: "Địa chỉ I2C (chân A0–A2)", type: "enum", values: [32, 33, 34, 35, 36, 37, 38, 39], default: 32 },
        ],
        elec: {
          vcc: [1.8, 5.5],
          ma: { idle: 1, on: 1, peak: 125 },
          on: "always",
          out: {},
          pullup: ["sda", "scl"],
          vih: {},
          pin_ma: {},
          note: "module MCP23017: 25 mA/chân, tổng tối đa 125 mA; địa chỉ 0x20–0x27",
        },
      },
      {
        type: "pca9685",
        title: "Mở rộng 16 kênh PWM — PCA9685",
        name: "Mở rộng 16 kênh PWM PCA9685",
        category: "module",
        group: "comm",
        popular: false,
        key: "i2c",
        shape: "i2c",
        max: 1,
        feature: "pca9685",
        ext_prefix: "PCA",
        tags: [
          "mo rong pwm", "mở rộng pwm", "16 kenh pwm", "16 kênh pwm", "servo driver",
          "pca9685", "pwm", "servo", "i2c",
        ],
        pins: [
          { role: "sda", label: "SDA", field: "sda", need: "out", bus: true },
          { role: "scl", label: "SCL", field: "scl", need: "out", bus: true },
          { role: "vcc", label: "VCC", power: true },
          { role: "gnd", label: "GND", power: true },
          { role: "vplus", label: "V+ (nguồn servo)", power: true },
          ...Array.from({ length: 16 }, (_, k) => ({
            role: `ch${k}`,
            label: `CH${k}`,
            ext_pin: true,
            ext_name: String(k),
            ext_caps: ["pwm"],
          })),
        ],
        props: [
          { field: "address", label: "Địa chỉ I2C (chân A0–A5)", type: "enum", values: [64, 65, 66, 67, 68, 69, 70, 71], default: 64 },
        ],
        elec: {
          vcc: [2.3, 5.5],
          ma: { idle: 6, on: 10, peak: 10 },
          on: "always",
          out: {},
          pullup: ["sda", "scl"],
          vih: {},
          pin_ma: {},
          note: "module PCA9685: 16 kênh PWM 12 bit; nguồn servo cấp riêng qua cầu đấu V+; 0x40 trùng INA219",
        },
      },
      // ---- Phase P3 (§35.1 & §35.6): DS18B20 (1-Wire) & WS2812 (NeoPixel) ----
      {
        type: "ds18b20",
        title: "Cảm biến nhiệt độ 1-Wire — DS18B20 (tối đa 4 trên một dây)",
        name: "Cảm biến nhiệt DS18B20 (1-Wire)",
        category: "sensor",
        group: "sense",
        popular: false,
        key: "onewire",
        shape: "single",
        max: 1,
        feature: "ds18b20",
        tags: [
          "nhiet do", "nhiệt độ", "1-wire", "onewire", "dallas",
          "dau do", "đầu dò", "temperature", "probe", "ds18b20",
        ],
        pins: [
          { role: "pin", label: "DQ", field: "pin", need: "out" },
          { role: "vcc", label: "VCC", power: true },
          { role: "gnd", label: "GND", power: true },
        ],
        props: [
          { field: "sensors", label: "Số cảm biến trên dây", type: "int", min: 1, max: 4, default: 1 },
          { field: "pullup", label: "Có điện trở kéo lên 4,7 kΩ (module)", type: "bool", default: true },
        ],
        elec: {
          vcc: [3.0, 5.5],
          ma: { idle: 0.001, on: 1.5, peak: 1.5 },
          on: "always",
          out: {},
          pullup: ["pin"],
          vih: {},
          pin_ma: {},
          note: "DS18B20: 1,5 mA khi chuyển đổi (mỗi cảm biến); module có điện trở kéo lên 4,7 kΩ về VCC",
        },
      },
      {
        type: "ws2812",
        title: "Dải LED RGB nối tiếp — WS2812 / NeoPixel",
        name: "Dải LED RGB WS2812 (NeoPixel)",
        category: "display",
        group: "display",
        popular: false,
        key: "ws2812",
        shape: "single",
        max: 1,
        feature: "ws2812",
        tags: [
          "led day", "led dây", "dai led", "dải led", "neopixel",
          "rgb", "ws2812", "led strip", "pixel",
        ],
        pins: [
          { role: "pin", label: "DIN", field: "pin", need: "out" },
          { role: "vcc", label: "VCC (5V)", power: true },
          { role: "gnd", label: "GND", power: true },
        ],
        props: [
          { field: "count", label: "Số LED", type: "int", min: 1, max: 64, default: 8 },
        ],
        elec: {
          vcc: [3.5, 5.3],
          ma: { idle: 1, on: 20, peak: 60 },
          on: "always",
          out: {},
          pullup: [],
          vih: { pin: 0.7 },
          pin_ma: {},
          note: "WS2812B: tới 60 mA/LED khi trắng sáng tối đa; DIN cần mức cao ≥ 0,7 × VDD",
        },
      },
      // ---- Phase P4.0 (§42.3): Nền SPI — MAX7219 (ma trận LED) & MCP3008 (ADC 10 bit) ----
      {
        type: "max7219",
        title: "Ma trận LED 8×8 — MAX7219 (FC-16, nối chuỗi 1–4 module)",
        name: "Ma trận LED 8×8 — MAX7219",
        category: "display",
        group: "display",
        popular: false,
        key: "spi",
        shape: "spi",
        max: 1,
        feature: "max7219",
        tags: [
          "ma tran led", "ma trận led", "led matrix", "8x8", "max7219",
          "fc-16", "spi", "hien thi", "hiển thị", "display",
        ],
        pins: [
          { role: "vcc", label: "VCC (5V)", power: true },
          { role: "gnd", label: "GND", power: true },
          { role: "din", label: "DIN", field: "mosi", need: "out", bus: true },
          { role: "cs", label: "CS", field: "cs", need: "out" },
          { role: "clk", label: "CLK", field: "sck", need: "out", bus: true },
          { role: "dout", label: "DOUT", visual_only: true },
        ],
        props: [
          { field: "count", label: "Số module nối chuỗi", type: "enum", values: [1, 2, 3, 4], default: 1 },
        ],
        elec: {
          vcc: [4.0, 5.5],
          ma: { idle: 8, on: 100, peak: 330 },
          on: "always",
          out: {},
          pullup: [],
          vih: { din: 0.7, clk: 0.7, cs: 0.7 },
          pin_ma: {},
          note: "MAX7219 (ISET 10 kΩ): tới ~330 mA/module khi sáng hết, độ sáng tối đa; DIN/CLK/CS cần mức cao ≥ 0,7 × VCC (3,5 V ở 5 V)",
        },
      },
      {
        type: "mcp3008",
        title: "Bộ chuyển đổi ADC 10 bit SPI — MCP3008",
        name: "Bộ chuyển đổi ADC 10 bit SPI — MCP3008",
        category: "sensor",
        group: "sense",
        popular: false,
        key: "spi",
        shape: "spi",
        max: 1,
        feature: "mcp3008",
        tags: [
          "adc", "adc 10 bit", "chuyen doi", "chuyển đổi", "do dien ap",
          "đo điện áp", "mcp3008", "analog", "spi",
        ],
        pins: [
          { role: "vcc", label: "VDD", power: true },
          { role: "vref", label: "VREF", power: true, rails: ["3V3", "5V"] },
          { role: "gnd", label: "GND", power: true },
          { role: "clk", label: "CLK", field: "sck", need: "out", bus: true },
          { role: "dout", label: "DOUT", field: "miso", need: "in", bus: true },
          { role: "din", label: "DIN", field: "mosi", need: "out", bus: true },
          { role: "cs", label: "CS", field: "cs", need: "out" },
          { role: "ch0", label: "CH0", probe: true },
          { role: "ch1", label: "CH1", probe: true },
          { role: "ch2", label: "CH2", probe: true },
          { role: "ch3", label: "CH3", probe: true },
          { role: "ch4", label: "CH4", probe: true },
          { role: "ch5", label: "CH5", probe: true },
          { role: "ch6", label: "CH6", probe: true },
          { role: "ch7", label: "CH7", probe: true },
        ],
        props: [],
        elec: {
          vcc: [2.7, 5.5],
          ma: { idle: 0.5, on: 0.5, peak: 0.5 },
          on: "always",
          out: { dout: "vcc" },
          pullup: [],
          vih: {},
          pin_ma: {},
          note: "MCP3008: DOUT ra mức VDD; VREF ≤ VDD; tần số SCK tối đa 3,6 MHz @5 V, 1,35 MHz @2,7 V",
        },
      },
    ],
  };

  function createEmptyScene() {
    return {
      schema_version: 1,
      board: { pos: [0, 0], rot: 0 },
      objects: [],
      instances: [],
      wires: [],
      view: {},
    };
  }

  function autoPositionForIndex(idx) {
    // Arrange around center board (0,0) with clearance for both 2D schematic cards (86x54, board 96x164) and 3D bench
    const ringSlots = [
      [-115, -62], [115, -62],
      [-115, 0], [115, 0],
      [-115, 62], [115, 62],
      [0, -124], [0, 124],
      [-218, -62], [218, -62],
      [-218, 0], [218, 0],
      [-218, 62], [218, 62],
      [-115, -124], [115, -124],
      [-115, 124], [115, 124],
      [0, -186], [0, 186],
    ];
    if (idx < ringSlots.length) return [...ringSlots[idx]];
    const extra = idx - ringSlots.length;
    const col = extra % 5;
    const row = Math.floor(extra / 5);
    return [-218 + col * 108, 186 + row * 64];
  }

  function isValidAnimMap(map) {
    if (!Array.isArray(map) || map.length < 2) return false;
    let prevUs = -Infinity;
    for (const pt of map) {
      if (!Array.isArray(pt) || pt.length < 2) return false;
      const us = Number(pt[0]);
      const deg = Number(pt[1]);
      if (!Number.isFinite(us) || !Number.isFinite(deg)) return false;
      if (us <= prevUs) return false;
      prevUs = us;
    }
    return true;
  }

  function cleanPosArray(pos, allow3 = true) {
    const px = Math.round(Number(pos?.[0]) || 0);
    const py = Math.round(Number(pos?.[1]) || 0);
    const hasZ = allow3 && Array.isArray(pos) && pos.length >= 3 && Number.isFinite(Number(pos[2]));
    return hasZ ? [px, py, Math.round(Number(pos[2]))] : [px, py];
  }

  function cleanRotDeg(rot) {
    return ((Math.round(Number(rot) || 0) % 360) + 360) % 360;
  }

  const MAX_OBJECTS = 200; // §19.2
  const MAX_ATTACH_DEPTH = 8; // §19.3
  const VALID_PRIM_TYPES = new Set(["panel", "block", "bar", "visual"]);
  const VALID_PRIM_MATERIALS = new Set(["foam", "mdf", "acrylic", "plastic"]);
  const HEX_COLOR_RE = /^#[0-9a-fA-F]{6}$/;
  const VISUAL_REF_RE = /^[a-z0-9_]{1,40}$/;

  function round3(n) {
    return Math.round(Number(n) * 1000) / 1000;
  }

  function normalizeVec3(v) {
    const x = Number(v?.[0]) || 0;
    const y = Number(v?.[1]) || 0;
    const z = Number(v?.[2]) || 0;
    const len = Math.hypot(x, y, z);
    if (len < 1e-6) return [0, 1, 0];
    return [round3(x / len), round3(y / len), round3(z / len)];
  }

  function validatePrimObject(prim) {
    if (!prim || typeof prim !== "object") return "prim phải là object";
    if (!VALID_PRIM_TYPES.has(prim.type)) return `prim.type không hợp lệ (${prim.type})`;
    if (prim.type === "visual") {
      if (typeof prim.ref !== "string" || !VISUAL_REF_RE.test(prim.ref)) {
        return `visual.ref không hợp lệ (${prim.ref})`;
      }
      if (prim.size !== undefined) {
        if (!Array.isArray(prim.size) || prim.size.length !== 3) return "visual.size phải gồm 3 số";
        for (const s of prim.size) {
          const n = Number(s);
          if (!Number.isFinite(n) || n < 1 || n > 1000) return "visual.size phải nằm trong [1, 1000] mm";
        }
      }
      if (prim.label !== undefined && (typeof prim.label !== "string" || prim.label.length > 40)) {
        return "visual.label tối đa 40 ký tự";
      }
      return null;
    }
    if (prim.type === "panel" || prim.type === "bar") {
      if (!Array.isArray(prim.size) || prim.size.length !== 2) return `${prim.type}.size phải gồm 2 số`;
      for (const s of prim.size) {
        const n = Number(s);
        if (!Number.isFinite(n) || n < 5 || n > 1000) return `${prim.type}.size phải trong [5, 1000] mm`;
      }
      const th = Number(prim.thick);
      if (!Number.isFinite(th) || th < 1 || th > 20) return `${prim.type}.thick phải trong [1, 20] mm`;
    } else if (prim.type === "block") {
      if (!Array.isArray(prim.size) || prim.size.length !== 3) return "block.size phải gồm 3 số";
      for (const s of prim.size) {
        const n = Number(s);
        if (!Number.isFinite(n) || n < 2 || n > 1000) return "block.size phải trong [2, 1000] mm";
      }
    }
    if (prim.material !== undefined && !VALID_PRIM_MATERIALS.has(prim.material)) {
      return `prim.material không hợp lệ (${prim.material})`;
    }
    if (prim.color !== undefined && (typeof prim.color !== "string" || !HEX_COLOR_RE.test(prim.color))) {
      return `prim.color phải có dạng #rrggbb (${prim.color})`;
    }
    return null;
  }

  function cleanPrimObject(prim) {
    if (!prim || typeof prim !== "object") return null;
    if (prim.type === "visual") {
      const out = { type: "visual", ref: String(prim.ref).toLowerCase().slice(0, 40) };
      if (Array.isArray(prim.size) && prim.size.length >= 3) {
        out.size = prim.size.slice(0, 3).map((v) => Math.max(1, Math.min(1000, Math.round(Number(v) * 10) / 10)));
      }
      if (typeof prim.label === "string" && prim.label.trim()) {
        out.label = prim.label.trim().slice(0, 40);
      }
      return out;
    }
    const mat = VALID_PRIM_MATERIALS.has(prim.material) ? prim.material : "foam";
    const defaultCol = mat === "acrylic" ? "#d8f3ff" : mat === "mdf" ? "#c49a6c" : mat === "plastic" ? "#3b82f6" : "#ffffff";
    const col = typeof prim.color === "string" && HEX_COLOR_RE.test(prim.color) ? prim.color.toLowerCase() : defaultCol;
    if (prim.type === "block") {
      return {
        type: "block",
        size: [
          Math.max(2, Math.min(1000, Math.round(Number(prim.size?.[0]) || 50))),
          Math.max(2, Math.min(1000, Math.round(Number(prim.size?.[1]) || 50))),
          Math.max(2, Math.min(1000, Math.round(Number(prim.size?.[2]) || 50))),
        ],
        color: col,
        material: mat,
      };
    }
    const isBar = prim.type === "bar";
    return {
      type: isBar ? "bar" : "panel",
      size: [
        Math.max(5, Math.min(1000, Math.round(Number(prim.size?.[0]) || (isBar ? 150 : 200)))),
        Math.max(5, Math.min(1000, Math.round(Number(prim.size?.[1]) || (isBar ? 15 : 150)))),
      ],
      thick: Math.max(1, Math.min(20, Math.round((Number(prim.thick) || (isBar ? 3 : 5)) * 10) / 10)),
      color: col,
      material: mat,
    };
  }

  function isSurfaceAttach(att) {
    return Boolean(att && typeof att === "object" && att.object && Array.isArray(att.at));
  }

  function isHornAttach(att) {
    return Boolean(att && typeof att === "object" && att.inst && att.mount === "horn");
  }

  function isMountAttach(att) {
    return Boolean(att && typeof att === "object" && att.object && typeof att.mount === "string" && !Array.isArray(att.at));
  }

  function serializeAttachObj(att, allowV3) {
    if (!att || typeof att !== "object") return null;
    if (allowV3 && isHornAttach(att)) {
      return { inst: String(att.inst), mount: "horn" };
    }
    if (allowV3 && isSurfaceAttach(att)) {
      return {
        object: String(att.object),
        at: [round3(att.at[0]), round3(att.at[1]), round3(att.at[2])],
        normal: normalizeVec3(att.normal),
        spin: cleanRotDeg(att.spin),
      };
    }
    if (isMountAttach(att)) {
      return { object: String(att.object), mount: String(att.mount) };
    }
    return null;
  }

  function parseSlot(slot) {
    if (typeof slot !== "string" || !slot) return null;
    if (slot.startsWith("i2c.")) {
      return { shape: "i2c", key: "i2c", type: slot.slice(4), index: null };
    }
    if (slot.startsWith("spi.")) {
      return { shape: "spi", key: "spi", type: slot.slice(4), index: null };
    }
    const dot = slot.indexOf(".");
    if (dot >= 0) {
      const idx = Number(slot.slice(dot + 1));
      if (Number.isInteger(idx) && idx >= 0) {
        return { shape: "list", key: slot.slice(0, dot), type: slot.slice(0, dot), index: idx };
      }
    }
    return { shape: "single", key: slot, type: slot, index: null };
  }

  function isExternalBusPin(pinDef) {
    if (!pinDef || typeof pinDef !== "object") return false;
    if (pinDef.bus_pin || pinDef.external === true || pinDef.link === true) return true;
    const r = String(pinDef.role || "").toLowerCase();
    return r === "canh" || r === "canl";
  }

  function isProbePin(pinDef) {
    return Boolean(pinDef && typeof pinDef === "object" && pinDef.probe === true);
  }

  function isExtPin(pinDef) {
    return Boolean(pinDef && typeof pinDef === "object" && pinDef.ext_pin === true);
  }

  function isVisualOnlyPin(pinDef) {
    return Boolean(pinDef && typeof pinDef === "object" && pinDef.visual_only === true);
  }

  const SPI_DEVICE_TYPES = ["max7219", "mcp3008"];
  const SPI_DEV_ROLES = {
    max7219: { clk: "sck", din: "mosi" },
    mcp3008: { clk: "sck", dout: "miso", din: "mosi" },
  };
  function spiBusRoleForDevPin(devType, pinRole) {
    return SPI_DEV_ROLES[devType]?.[pinRole] || pinRole;
  }

  /**
   * Parse an expander pin endpoint such as "MCP0:GPA3" or "PCA0:5" (PROJECT_SPEC §34.2).
   * Returns null if not an expander endpoint.
   */
  function parseExtPinName(pinName) {
    const raw = normPin(pinName).toUpperCase();
    if (!raw || !raw.includes(":")) return null;
    const m = /^(MCP|PCA)(\d+):(?:GP|CH)?([AB]?)(\d{1,2})$/.exec(raw);
    if (!m) return null;
    const prefix = m[1];
    const index = Number(m[2]);
    const port = m[3];
    const num = Number(m[4]);
    if (prefix === "MCP") {
      if ((port !== "A" && port !== "B") || num < 0 || num > 7) return null;
      const extName = `GP${port}${num}`;
      return {
        prefix,
        index,
        port,
        bit: num,
        extName,
        role: `gp${port.toLowerCase()}${num}`,
        canonical: `${prefix}${index}:${extName}`,
      };
    }
    if (prefix === "PCA") {
      if (port !== "" || num < 0 || num > 15) return null;
      return {
        prefix,
        index,
        port: "",
        bit: num,
        extName: String(num),
        role: `ch${num}`,
        canonical: `${prefix}${index}:${num}`,
      };
    }
    return null;
  }

  /**
   * Normalize incoming wiring (e.g. resolvedWiring from check_wiring where i2c.mcp_int is split out)
   * back into canonical vhal.json form (i2c.mcp23017 = int | { addr, inta?, intb? }).
   */
  function normalizeIncomingWiring(wiring) {
    if (!wiring || typeof wiring !== "object") return wiring;
    const i2c = wiring.i2c;
    if (i2c && typeof i2c === "object") {
      if (i2c.mcp_int && typeof i2c.mcp_int === "object") {
        const inta = normPin(i2c.mcp_int.inta);
        const intb = normPin(i2c.mcp_int.intb);
        if (i2c.mcp23017 !== false && i2c.mcp23017 != null) {
          const curAddr = typeof i2c.mcp23017 === "object" ? i2c.mcp23017.addr : i2c.mcp23017;
          const mergedInta = inta || (typeof i2c.mcp23017 === "object" ? normPin(i2c.mcp23017.inta) : "");
          const mergedIntb = intb || (typeof i2c.mcp23017 === "object" ? normPin(i2c.mcp23017.intb) : "");
          if (mergedInta || mergedIntb) {
            const obj = { addr: curAddr };
            if (mergedInta) obj.inta = mergedInta;
            if (mergedIntb) obj.intb = mergedIntb;
            i2c.mcp23017 = obj;
          } else {
            i2c.mcp23017 = curAddr;
          }
        }
        delete i2c.mcp_int;
      }
    }
    if ("onewire_roms" in wiring) {
      delete wiring.onewire_roms;
    }
    if (wiring.spi === null || wiring.spi === false) {
      delete wiring.spi;
    } else if (wiring.spi && typeof wiring.spi === "object") {
      const sp = wiring.spi;
      for (const k of ["bus", "sck", "miso", "mosi", "max7219", "mcp3008"]) {
        if (sp[k] === null || sp[k] === false) delete sp[k];
      }
      if (!sp.max7219 && !sp.mcp3008) {
        delete wiring.spi;
      }
    }
    return wiring;
  }

  /**
   * Deterministic DS18B20 64-bit ROM matching PROJECT_SPEC §35.2:
   * byte 0 = 0x28, bytes 1..6 = (id + 1) little-endian, byte 7 = CRC8 Maxim (0x8C reflected).
   */
  function ds18b20RomForIndex(i) {
    const idx = Math.max(0, Math.min(3, Math.floor(Number(i) || 0)));
    const bytes = [0x28, (idx + 1) & 0xff, 0, 0, 0, 0, 0];
    let crc = 0;
    for (const byte of bytes) {
      let b = byte;
      for (let bit = 0; bit < 8; bit++) {
        const mix = (crc ^ b) & 1;
        crc >>= 1;
        if (mix) crc ^= 0x8c;
        b >>= 1;
      }
    }
    bytes.push(crc & 0xff);
    return {
      id: idx,
      rom: bytes.map((b) => b.toString(16).padStart(2, "0")).join(""),
      label: `28-${(idx + 1).toString(16).padStart(12, "0")}`,
    };
  }

  function isPlainPinPart(part) {
    const sigPins = (part.pins || []).filter((p) => !p.power && !isExternalBusPin(p) && !isProbePin(p) && !isExtPin(p) && !isVisualOnlyPin(p));
    return sigPins.length === 1 && sigPins[0].field === ".";
  }

  function getSignalPins(part) {
    return (part?.pins || []).filter((p) => !p.power && !isExternalBusPin(p) && !isProbePin(p) && !isExtPin(p) && !isVisualOnlyPin(p));
  }

  // Phase F6 (§21.2), Phase P1 (§31.2), Phase P3 (§35.1) & P4.0 (§42.1): omit empty new keys so legacy vhal.json stays byte-for-byte identical;
  // Phase G3 (§25.2): UI writes "can": [] when no transceiver is attached (like leds/buttons/adc/servo)
  const F6_OMIT_WHEN_EMPTY_KEYS = new Set(["motors", "steppers", "sr595", "encoders", "keypad", "joysticks", "onewire", "ws2812", "spi"]);

  function isOptionalSignalPin(part, pinDef) {
    if (!pinDef) return false;
    if (pinDef.optional === true || pinDef.required === false) return true;
    if (part?.type === "motor" && pinDef.role === "en") return true;
    if (part?.type === "encoder" && pinDef.role === "sw") return true;
    if (part?.type === "joystick" && pinDef.role === "sw") return true;
    return false;
  }

  function getArrayFieldSpec(pinDef, part) {
    const f = typeof pinDef?.field === "string" ? pinDef.field : "";
    const m = /^([a-zA-Z0-9_]+)(?:\.|\[)(\d+)\]?$/.exec(f);
    if (m) return { arrKey: m[1], index: Number(m[2]) };
    if (part?.type === "keypad" && typeof pinDef?.role === "string") {
      const km = /^([rc])([1-4])$/i.exec(pinDef.role);
      if (km) {
        return {
          arrKey: km[1].toLowerCase() === "r" ? "rows" : "cols",
          index: Number(km[2]) - 1,
        };
      }
    }
    return null;
  }

  function readEntryPinField(entry, pinDef, part) {
    if (entry === undefined || entry === null || entry === false || !pinDef) return "";
    if (pinDef.field === ".") return normPin(entry);
    if (typeof entry === "string") {
      return pinDef.role === "pin" ? normPin(entry) : "";
    }
    const arrSpec = getArrayFieldSpec(pinDef, part);
    if (arrSpec) {
      const arr = entry[arrSpec.arrKey];
      return Array.isArray(arr) ? normPin(arr[arrSpec.index]) : "";
    }
    return normPin(entry[pinDef.field]);
  }

  function writeEntryPinField(entry, pinDef, pinVal, part) {
    if (!entry || typeof entry !== "object" || !pinDef) return;
    const clean = normPin(pinVal);
    const arrSpec = getArrayFieldSpec(pinDef, part);
    if (arrSpec) {
      if (!Array.isArray(entry[arrSpec.arrKey])) entry[arrSpec.arrKey] = [];
      while (entry[arrSpec.arrKey].length <= arrSpec.index) {
        entry[arrSpec.arrKey].push("");
      }
      entry[arrSpec.arrKey][arrSpec.index] = clean;
      return;
    }
    if (!clean && isOptionalSignalPin(part, pinDef)) {
      delete entry[pinDef.field];
      return;
    }
    entry[pinDef.field] = clean;
  }

  function getDefaultProps(part) {
    const out = {};
    for (const pr of part?.props || []) {
      out[pr.field] = pr.default;
    }
    return out;
  }

  class ProjectStore {
    /**
     * Single source of truth for { files, vhal, scene } + Undo/Redo command stack.
     */
    constructor({ onChange, onFilesChanged } = {}) {
      this.onChange = typeof onChange === "function" ? onChange : () => {};
      this.onFilesChanged = typeof onFilesChanged === "function" ? onFilesChanged : () => {};

      this.catalog = deepClone(FALLBACK_PARTS_CATALOG);
      this.catalogFromServer = false;
      this.partByType = new Map();
      this._rebuildPartIndex();

      this.boardId = "generic";
      this.profile = null;
      this.boardsCatalog = [];
      this.files = new Map(); // reference or mirror of project files
      this.vhal = { board: "generic", wiring: {} };
      this.scene = createEmptyScene();
      this.connections = [];
      this.issues = [];
      this.selectedInstanceId = null;
      this.selectedObjectId = null;
      this.selectedBoard = false;
      this.selectedBoardNodeId = null;
      this.selectedLinkId = null;

      // Phase G1 (§23) & G2 (§24): multi-board system.json state (null in 1-board mode for byte-identical F7 compat)
      this.system = null; // null | { schema_version: 1, nodes: [{ id, name, dir }], links: [] }
      this.systemCorrupt = null; // { warnings: string[], rawText: string } | null
      this.systemOverwriteConfirmed = false;
      this.systemReport = null; // Latest /api/project/system response { ok, links, errors, warnings }
      this.electricalReport = null; // Latest H1 electrical report { nodes, items, errors, estimate_note }
      this.linkStatusById = new Map(); // linkId -> live WS link_status entry (§24.4)
      this.nodeStates = new Map(); // nodeId -> { id, name, dir, boardId, profile, vhal, connections, issues }
      this.activeNodeId = "main";
      this.lastError = null;

      // Phase F3 (§18.2): manifest object catalog & runtime loaded model metadata (mounts, pivots)
      this.objectModels = {}; // modelKey -> { key, name, file, size, preview, source, license }
      this.objectModelMeta = {}; // modelKey -> { mounts: [{name,pos,rot,extras}], pivots: [{name,minDeg,maxDeg,extras}], size, failed }

      // Corrupt scene.json guard (§16.4): do NOT overwrite scene.json until user confirms
      this.sceneCorrupt = null; // { warnings: string[], rawText: string } | null
      this.sceneOverwriteConfirmed = false;

      // Undo / Redo command stack (separate from code editor history)
      this.undoStack = [];
      this.redoStack = [];
    }

    setBoardsCatalog(list) {
      this.boardsCatalog = Array.isArray(list) ? list : [];
    }

    getBoardProfile(boardId) {
      if (!boardId) return null;
      return this.boardsCatalog.find((b) => b.id === boardId) || (this.profile?.id === boardId ? this.profile : null);
    }

    isMultiMode() {
      return Boolean(this.system && Array.isArray(this.system.nodes) && this.system.nodes.length > 0);
    }

    getFirstNodeId() {
      if (this.isMultiMode()) return this.system.nodes[0]?.id || "main";
      return "main";
    }

    getActiveNodeId() {
      if (!this.isMultiMode()) return "main";
      if (this.activeNodeId && this.nodeStates.has(this.activeNodeId)) return this.activeNodeId;
      return this.getFirstNodeId();
    }

    nodes() {
      if (this.isMultiMode()) {
        return this.system.nodes.map((n) => {
          const ns = this.nodeStates.get(n.id);
          return {
            id: n.id,
            name: n.name || ns?.name || n.id,
            board: ns?.boardId || ns?.profile?.id || "",
            dir: n.dir || "",
          };
        });
      }
      if (this.profile && this.boardId) {
        return [
          {
            id: "main",
            name: this.profile.name || "main",
            board: this.profile.id || this.boardId,
            dir: "",
          },
        ];
      }
      return [];
    }

    getNodeState(nodeId = null) {
      if (this.isMultiMode()) {
        const nid = nodeId || this.getActiveNodeId();
        return this.nodeStates.get(nid) || this.nodeStates.get(this.getFirstNodeId()) || null;
      }
      return {
        id: "main",
        name: this.profile?.name || "main",
        dir: "",
        boardId: this.boardId,
        profile: this.profile,
        vhal: this.vhal,
        connections: this.connections,
        issues: this.issues,
      };
    }

    getNodeProfile(nodeId = null) {
      return this.getNodeState(nodeId)?.profile || null;
    }

    getNodeFilePath(nodeId, relPath) {
      const ns = this.getNodeState(nodeId);
      const dir = ns?.dir ? String(ns.dir).replace(/^\/+|\/+$/g, "") : "";
      return dir ? `${dir}/${relPath}` : relPath;
    }

    getBoardSceneEntry(nodeId = null) {
      if (this.isMultiMode()) {
        if (!Array.isArray(this.scene.boards)) this.scene.boards = [];
        const nid = nodeId || this.getActiveNodeId();
        let entry = this.scene.boards.find((b) => b.node === nid);
        if (!entry && this.nodeStates.has(nid)) {
          entry = { node: nid, pos: [0, 0], rot: 0 };
          this.scene.boards.push(entry);
        }
        return entry || this.scene.boards[0] || this.scene.board;
      }
      if (!this.scene.board) this.scene.board = { pos: [0, 0], rot: 0 };
      return this.scene.board;
    }

    _syncActiveNodeMirror() {
      if (!this.isMultiMode()) return;
      const nid = this.getActiveNodeId();
      this.activeNodeId = nid;
      const ns = this.nodeStates.get(nid);
      if (ns) {
        this.boardId = ns.boardId;
        this.profile = ns.profile;
        this.vhal = ns.vhal;
        this.connections = ns.connections;
        this.issues = ns.issues;
      }
      const bEntry = this.getBoardSceneEntry(nid);
      if (bEntry) {
        this.scene.board = bEntry;
      }
    }

    setActiveNode(nodeId) {
      if (!this.isMultiMode() || !nodeId || !this.nodeStates.has(nodeId)) return false;
      if (this.activeNodeId === nodeId) return true;
      this.activeNodeId = nodeId;
      this._syncActiveNodeMirror();
      this._notify("selection");
      return true;
    }

    _resolveInstanceNodeId(inst, fallbackNodeId = null) {
      if (!this.isMultiMode()) return "main";
      if (inst?.node && this.nodeStates.has(inst.node)) return inst.node;
      if (fallbackNodeId && this.nodeStates.has(fallbackNodeId)) return fallbackNodeId;
      return this.getActiveNodeId();
    }

    _isInstanceLockedToNode(inst) {
      if (!inst || !this.isMultiMode()) return false;
      if (!inst.node) return false;
      if (inst.slot !== null && inst.slot !== undefined) return true;
      if (inst.draft && typeof inst.draft === "object" && Object.values(inst.draft).some((v) => Boolean(normPin(v)))) {
        return true;
      }
      return false;
    }

    _checkCrossBoard(inst, targetNodeId) {
      if (!this.isMultiMode() || !targetNodeId || !inst) return null;
      if (this._isInstanceLockedToNode(inst) && inst.node !== targetNodeId) {
        return "Một linh kiện chỉ nối với một board. Nối giữa hai board sẽ có ở G2.";
      }
      return null;
    }

    _makeEmptyWiringForProfile(profile) {
      const emptyWiring = {};
      for (const part of this.getParts()) {
        if (part.shape === "list") emptyWiring[part.key] = [];
        else if (part.shape === "single") emptyWiring[part.key] = false;
      }
      emptyWiring.i2c = false;
      return {
        board: profile?.id || "",
        wiring: emptyWiring,
      };
    }

    _generateNodeId(boardId, profile) {
      const fam = String(profile?.family || "").toLowerCase();
      const model = String(profile?.layout?.model || "").toLowerCase();
      let prefix = "node";
      if (fam === "esp32" || String(boardId).startsWith("esp32")) prefix = "esp32";
      else if (fam === "rp2" || String(boardId).startsWith("pico")) {
        const chip = String(profile?.chip || "").toLowerCase();
        prefix = chip === "rp2350" || model === "pico2" || String(boardId).startsWith("pico2") ? "pico2" : "pico";
      } else if (fam === "avr") {
        if (model === "arduino_uno" || String(boardId).startsWith("uno")) prefix = "uno";
        else if (model === "arduino_nano" || String(boardId).startsWith("nano")) prefix = "nano";
        else if (model === "arduino_mega" || String(boardId).startsWith("mega")) prefix = "mega";
        else prefix = "avr";
      } else if (fam.startsWith("stm32") || String(boardId).startsWith("nucleo") || String(boardId).startsWith("bluepill")) {
        prefix = "stm32";
      }
      const existingIds = new Set((this.system?.nodes || []).map((n) => n.id));
      const existingDirs = new Set((this.system?.nodes || []).map((n) => n.dir).filter(Boolean));
      for (let i = 1; i <= 99; i++) {
        const cand = `${prefix}_${i}`;
        if (!existingIds.has(cand) && !existingDirs.has(cand)) return cand;
      }
      return `node_${Date.now().toString(36).slice(-4)}`;
    }

    _rebuildPartIndex() {
      this.partByType.clear();
      if (!this.catalog.categories || typeof this.catalog.categories !== "object") {
        this.catalog.categories = { ...FALLBACK_CATEGORIES };
      }
      const list = Array.isArray(this.catalog?.parts) ? this.catalog.parts : [];
      for (const p of list) {
        if (p && typeof p.type === "string") {
          if (!p.category && FALLBACK_PART_CATEGORY[p.type]) {
            p.category = FALLBACK_PART_CATEGORY[p.type];
          }
          this.partByType.set(p.type, p);
        }
      }
    }

    getCategories() {
      return this.catalog?.categories && typeof this.catalog.categories === "object"
        ? this.catalog.categories
        : FALLBACK_CATEGORIES;
    }

    getGroups() {
      return this.catalog?.groups && typeof this.catalog.groups === "object"
        ? this.catalog.groups
        : FALLBACK_GROUPS;
    }

    getPopularBoards() {
      return Array.isArray(this.catalog?.popular_boards) && this.catalog.popular_boards.length > 0
        ? this.catalog.popular_boards
        : FALLBACK_POPULAR_BOARDS;
    }

    getPartGroup(part) {
      if (!part) return "comm";
      if (part.group) return part.group;
      return FALLBACK_CAT_TO_GROUP[part.category] || "comm";
    }

    setCatalog(catalogObj, { fromServer = true } = {}) {
      if (!catalogObj || !Array.isArray(catalogObj.parts)) return;
      this.catalog = deepClone(catalogObj);
      // While runtime /api/parts is < v4, keep fallback can_xcvr available in Module khac so G3 UI can place & wire it.
      if (!this.catalog.parts.some((p) => p && p.type === "can_xcvr")) {
        const fbCan = FALLBACK_PARTS_CATALOG.parts.find((p) => p.type === "can_xcvr");
        if (fbCan) this.catalog.parts.push(deepClone(fbCan));
      }
      this.catalogFromServer = Boolean(fromServer);
      this._rebuildPartIndex();
      this._notify("catalog");
    }

    getParts() {
      return Array.isArray(this.catalog?.parts) ? this.catalog.parts : [];
    }

    getPartDef(type) {
      if (!type) return null;
      const direct = this.partByType.get(type);
      if (direct) return direct;
      return this.getParts().find((p) => p.key === type) || null;
    }

    getPartDetectMode(partOrType) {
      const part = typeof partOrType === "string" ? this.getPartDef(partOrType) : partOrType;
      if (!part || !part.detect) return null;
      return part.detect_mode === "hold" ? "hold" : "toggle";
    }

    getPartDefForSlot(slot) {
      const parsed = parseSlot(slot);
      if (!parsed) return null;
      if (parsed.shape === "i2c" || parsed.shape === "spi") {
        return this.getPartDef(parsed.type) || null;
      }
      // Match by type or key
      const byType = this.getPartDef(parsed.type);
      if (byType) return byType;
      return this.getParts().find((p) => p.key === parsed.key) || null;
    }

    countInstancesOfType(type, nodeId = null) {
      if (!this.isMultiMode()) {
        return this.scene.instances.filter((i) => i.type === type).length;
      }
      const nid = nodeId || this.getActiveNodeId();
      return this.scene.instances.filter((i) => i.type === type && (i.node === nid || (!i.node && nid === this.getActiveNodeId()))).length;
    }

    /**
     * Phase F5 (§20.2) & G1 (§23.6): Count instances sharing the same catalog `key` for `list` parts
     * (per node in multi-board mode!).
     */
    countInstancesForPart(partOrType, nodeId = null) {
      const part = typeof partOrType === "string" ? this.getPartDef(partOrType) : partOrType;
      if (!part) return 0;
      const multi = this.isMultiMode();
      const nid = multi ? nodeId || this.getActiveNodeId() : null;
      const matchesNode = (inst) => {
        if (!multi) return true;
        if (inst.node) return inst.node === nid;
        return nid === this.getActiveNodeId();
      };
      if (part.shape === "list") {
        let total = 0;
        for (const inst of this.scene.instances) {
          if (!matchesNode(inst)) continue;
          const def = this.getPartDef(inst.type);
          if (def && def.shape === "list" && def.key === part.key) total += 1;
        }
        return total;
      }
      let total = 0;
      for (const inst of this.scene.instances) {
        if (inst.type === part.type && matchesNode(inst)) total += 1;
      }
      return total;
    }

    countWiredForPartOnNode(partOrType, nodeId) {
      const part = typeof partOrType === "string" ? this.getPartDef(partOrType) : partOrType;
      if (!part) return 0;
      const multi = this.isMultiMode();
      let total = 0;
      for (const inst of this.scene.instances) {
        if (inst.slot === null || inst.slot === undefined) continue;
        if (multi && (inst.node || this.getFirstNodeId()) !== nodeId) continue;
        const def = this.getPartDef(inst.type);
        if (part.shape === "list") {
          if (def && def.shape === "list" && def.key === part.key) total += 1;
        } else if (inst.type === part.type) {
          total += 1;
        }
      }
      return total;
    }

    canUndo() {
      return this.undoStack.length > 0;
    }

    canRedo() {
      return this.redoStack.length > 0;
    }

    clearHistory() {
      this.undoStack.length = 0;
      this.redoStack.length = 0;
    }

    selectInstance(instId) {
      this.selectedInstanceId = instId || null;
      if (instId) {
        this.selectedObjectId = null;
        this.selectedBoard = false;
        this.selectedBoardNodeId = null;
        this.selectedLinkId = null;
        if (this.isMultiMode()) {
          const inst = this.getInstance(instId);
          if (inst?.node && this.nodeStates.has(inst.node)) {
            this.activeNodeId = inst.node;
            this._syncActiveNodeMirror();
          }
        }
      }
      this._notify("selection");
    }

    selectObject(objId) {
      this.selectedObjectId = objId || null;
      if (objId) {
        this.selectedInstanceId = null;
        this.selectedBoard = false;
        this.selectedBoardNodeId = null;
        this.selectedLinkId = null;
      }
      this._notify("selection");
    }

    selectBoard(selected = true, nodeId = null) {
      this.selectedBoard = Boolean(selected);
      if (this.selectedBoard) {
        this.selectedInstanceId = null;
        this.selectedObjectId = null;
        this.selectedLinkId = null;
        if (this.isMultiMode()) {
          const nid = nodeId && this.nodeStates.has(nodeId) ? nodeId : this.getActiveNodeId();
          this.selectedBoardNodeId = nid;
          this.activeNodeId = nid;
          this._syncActiveNodeMirror();
        } else {
          this.selectedBoardNodeId = "main";
        }
      } else {
        this.selectedBoardNodeId = null;
      }
      this._notify("selection");
    }

    selectBoardNode(nodeId) {
      return this.selectBoard(true, nodeId);
    }

    selectLink(linkId) {
      this.selectedLinkId = linkId || null;
      if (this.selectedLinkId) {
        this.selectedInstanceId = null;
        this.selectedObjectId = null;
        this.selectedBoard = false;
        this.selectedBoardNodeId = null;
      }
      this._notify("selection");
    }

    /* ---------- Phase G2/G3 (§24, §25): Inter-Board & Bus Links (system.json -> links & scene.json -> links) ---------- */

    isExternalBusPin(pinDef) {
      return isExternalBusPin(pinDef);
    }

    getCanPinLabels(prof, pinName, role) {
      const cans = prof?.cans;
      if (!cans || typeof cans !== "object" || !pinName) return [];
      const r = String(role || "").toLowerCase();
      const dir = r === "txd" || r === "tx" ? "tx" : r === "rxd" || r === "rx" ? "rx" : "";
      if (!dir) return [];
      const up = String(pinName).trim().toUpperCase();
      const out = [];
      for (const [busName, cfg] of Object.entries(cans)) {
        if (!cfg || typeof cfg !== "object") continue;
        const arr = Array.isArray(cfg[dir]) ? cfg[dir] : typeof cfg[dir] === "string" ? [cfg[dir]] : [];
        if (arr.some((x) => String(x || "").trim().toUpperCase() === up)) {
          out.push(`${busName}_${dir.toUpperCase()}`);
        }
      }
      return out;
    }

    /**
     * Check whether (txd, rxd) form a valid same-controller CAN pair in prof.cans.
     * Returns the matching controller name (e.g. "FDCAN1", "CAN1", "TWAI") or null.
     */
    findCanControllerForPair(txd, rxd, prof = this.profile) {
      const cans = prof?.cans && typeof prof.cans === "object" ? prof.cans : null;
      const t = normPin(txd);
      const r = normPin(rxd);
      if (!cans || !t || !r || t === r) return null;
      for (const [bName, cfg] of Object.entries(cans)) {
        const txList = (Array.isArray(cfg?.tx) ? cfg.tx : typeof cfg?.tx === "string" ? [cfg.tx] : [])
          .map(normPin)
          .filter(Boolean);
        const rxList = (Array.isArray(cfg?.rx) ? cfg.rx : typeof cfg?.rx === "string" ? [cfg.rx] : [])
          .map(normPin)
          .filter(Boolean);
        if (txList.includes(t) && rxList.includes(r)) return bName;
      }
      return null;
    }

    /**
     * Return true if inst's current (txd, rxd) form a valid same-controller CAN pair
     * on its board profile (or if the board has no `cans` table).
     */
    isValidCanPinPair(inst, targetNodeId = null) {
      if (!inst) return false;
      const multi = this.isMultiMode();
      const nid = multi ? (inst.node || targetNodeId || this.getActiveNodeId()) : null;
      const prof = (nid && this.getNodeState(nid)?.profile) || this.profile;
      const cans = prof?.cans && typeof prof.cans === "object" ? prof.cans : null;
      if (!cans || Object.keys(cans).length === 0) return true;
      const t = this.getInstancePinValue(inst, "txd");
      const r = this.getInstancePinValue(inst, "rxd");
      return Boolean(this.findCanControllerForPair(t, r, prof));
    }

    /**
     * Pick a valid same-controller CAN { txd, rxd, controller } pair from profile.cans.
     * Never mixes TX of controller X with a non-CAN pin or RX of controller Y.
     * If inst already has mismatched pins (e.g. curTxd in FDCAN1, curRxd not in FDCAN1 RX),
     * treats them as unwired and picks a fresh same-controller pair.
     */
    pickCanPinPair(inst = null, targetNodeId = null) {
      const multi = this.isMultiMode();
      const nid = multi ? (inst?.node || targetNodeId || this.getActiveNodeId()) : "main";
      const ns = multi ? this.getNodeState(nid) : null;
      const prof = ns ? ns.profile : this.profile;
      const cans = prof?.cans && typeof prof.cans === "object" ? prof.cans : null;
      if (!cans || Object.keys(cans).length === 0) return null;

      const entries = Object.entries(cans)
        .map(([bName, cfg]) => ({
          name: bName,
          tx: (Array.isArray(cfg?.tx) ? cfg.tx : typeof cfg?.tx === "string" ? [cfg.tx] : []).map(normPin).filter(Boolean),
          rx: (Array.isArray(cfg?.rx) ? cfg.rx : typeof cfg?.rx === "string" ? [cfg.rx] : []).map(normPin).filter(Boolean),
        }))
        .filter((e) => e.tx.length > 0 && e.rx.length > 0);
      if (entries.length === 0) return null;

      const selfId = inst?.id || null;
      const used = new Set();
      const conns = ns ? ns.connections || [] : this.connections || [];
      for (const c of conns) {
        if (c?.pin && c.instId !== selfId) used.add(normPin(c.pin));
      }
      const otherCanPins = new Set();
      const usedControllers = new Set();
      for (const other of this.scene.instances || []) {
        if (other.id === selfId) continue;
        if (multi && (other.node || this.getFirstNodeId()) !== nid) continue;
        if (other.slot === null && other.draft) {
          for (const p of Object.values(other.draft)) {
            if (p) used.add(normPin(p));
          }
        }
        const oPart = this.getPartDef(other.type);
        if (other.type === "can_xcvr" || oPart?.key === "can") {
          const oTx = normPin(this.getInstancePinValue(other, "txd"));
          const oRx = normPin(this.getInstancePinValue(other, "rxd"));
          if (oTx) {
            otherCanPins.add(oTx);
            used.add(oTx);
          }
          if (oRx) {
            otherCanPins.add(oRx);
            used.add(oRx);
          }
          for (const e of entries) {
            if ((oTx && e.tx.includes(oTx)) || (oRx && e.rx.includes(oRx))) {
              usedControllers.add(e.name);
            }
          }
        }
      }

      const rawTxd = inst ? normPin(this.getInstancePinValue(inst, "txd")) : "";
      const rawRxd = inst ? normPin(this.getInstancePinValue(inst, "rxd")) : "";

      let effTxd = "";
      let effRxd = "";
      if (rawTxd && rawRxd) {
        const matchedCtrl = this.findCanControllerForPair(rawTxd, rawRxd, prof);
        if (matchedCtrl && (!usedControllers.has(matchedCtrl) || usedControllers.size >= entries.length)) {
          return { txd: rawTxd, rxd: rawRxd, controller: matchedCtrl };
        }
        // Mismatched pair (e.g. curTxd in controller X, curRxd not in X.rx) -> treat as unwired
      } else if (rawTxd && !rawRxd) {
        if (entries.some((e) => e.tx.includes(rawTxd))) effTxd = rawTxd;
      } else if (!rawTxd && rawRxd) {
        if (entries.some((e) => e.rx.includes(rawRxd))) effRxd = rawRxd;
      }

      const buildPairsForEntry = (entry, pinFilterTxd, pinFilterRxd) => {
        const pairs = [];
        const seen = new Set();
        const pushPair = (t, r) => {
          if (!t || !r || t === r) return;
          if (pinFilterTxd && t !== pinFilterTxd) return;
          if (pinFilterRxd && r !== pinFilterRxd) return;
          const key = `${t}|${r}`;
          if (seen.has(key)) return;
          seen.add(key);
          pairs.push({ txd: t, rxd: r, controller: entry.name });
        };
        // Prefer index-aligned pairs first (e.g. tx[0]/rx[0] = PA12/PA11)
        const pairLen = Math.min(entry.tx.length, entry.rx.length);
        for (let i = 0; i < pairLen; i++) {
          pushPair(entry.tx[i], entry.rx[i]);
        }
        for (const t of entry.tx) {
          for (const r of entry.rx) {
            pushPair(t, r);
          }
        }
        return pairs;
      };

      const pickFromEntries = (pinFilterTxd, pinFilterRxd) => {
        const allCandidates = [];
        entries.forEach((entry, ctrlIdx) => {
          const ctrlUsed = usedControllers.has(entry.name) ? 1 : 0;
          const pairs = buildPairsForEntry(entry, pinFilterTxd, pinFilterRxd);
          pairs.forEach((pair, pairIdx) => {
            const canPinColl = (otherCanPins.has(pair.txd) ? 1 : 0) + (otherCanPins.has(pair.rxd) ? 1 : 0);
            const usedColl = (used.has(pair.txd) ? 1 : 0) + (used.has(pair.rxd) ? 1 : 0);
            allCandidates.push({
              ...pair,
              ctrlUsed,
              canPinColl,
              usedColl,
              ctrlIdx,
              pairIdx,
            });
          });
        });
        if (allCandidates.length === 0) return null;
        allCandidates.sort(
          (a, b) =>
            a.ctrlUsed - b.ctrlUsed ||
            a.canPinColl - b.canPinColl ||
            a.usedColl - b.usedColl ||
            a.ctrlIdx - b.ctrlIdx ||
            a.pairIdx - b.pairIdx
        );
        const best = allCandidates[0];
        return { txd: best.txd, rxd: best.rxd, controller: best.controller };
      };

      if (effTxd || effRxd) {
        const completed = pickFromEntries(effTxd, effRxd);
        if (completed) return completed;
      }
      return pickFromEntries("", "");
    }

    isProbePin(pinDef) {
      return isProbePin(pinDef);
    }

    isExtPin(pinDef) {
      return isExtPin(pinDef);
    }

    parseExtPinName(pinName) {
      return parseExtPinName(pinName);
    }

    isExtPinName(pinName) {
      return Boolean(parseExtPinName(pinName));
    }

    /**
     * Phase P2c (§34.3): Return canonical endpoint string ("MCP0:GPA0" / "PCA0:0")
     * for an expander instance + ext_pin definition.
     */
    getExtPinEndpoint(inst, pinDef) {
      if (!inst || !pinDef || !isExtPin(pinDef)) return "";
      const part = this.getPartDef(inst.type);
      const prefix = String(part?.ext_prefix || "").toUpperCase();
      if (!prefix) return "";
      const extName = String(pinDef.ext_name ?? pinDef.label ?? pinDef.role ?? "").toUpperCase();
      if (!extName) return "";
      return `${prefix}0:${extName}`;
    }

    /**
     * Phase P2c (§34.1/34.7): Return expander instances placed on the given node.
     */
    getActiveExpanders(nodeId = null) {
      const multi = this.isMultiMode();
      const nid = multi ? (nodeId || this.getActiveNodeId()) : null;
      const out = [];
      for (const inst of this.scene.instances || []) {
        const part = this.getPartDef(inst.type);
        if (!part || !part.ext_prefix) continue;
        if (multi) {
          const instNode = inst.node || null;
          if (instNode && instNode !== nid) continue;
          if (!instNode && nid !== this.getActiveNodeId()) continue;
        }
        out.push({
          prefix: String(part.ext_prefix).toUpperCase(),
          inst,
          part,
          wired: inst.slot !== null && inst.slot !== undefined,
        });
      }
      return out;
    }

    hasExpander(prefix, nodeId = null) {
      const target = String(prefix || "").toUpperCase();
      return this.getActiveExpanders(nodeId).some((e) => e.prefix === target);
    }

    /**
     * Phase P2c (§34.2/34.7): Dynamic max limit for servo (2 MCU without PCA9685, 18 with PCA9685).
     */
    getEffectivePartMax(partOrType, nodeId = null) {
      const part = typeof partOrType === "string" ? this.getPartDef(partOrType) : partOrType;
      if (!part) return 1;
      if (part.key === "servo" || part.type === "servo") {
        if (this.hasExpander("PCA", nodeId)) {
          return Math.max(18, Number(part.max ?? 18));
        }
        // Keep existing wired PCA servos accessible even if PCA was temporarily deleted before Undo
        const curCount = this.countInstancesForPart(part, nodeId);
        return Math.max(2, curCount > 2 ? Math.min(18, curCount) : 2);
      }
      return Number(part.max ?? 1);
    }

    /**
     * Phase P2c (§34.2/34.7): Split servo usage between MCU pins (max 2) and PCA9685 channels (max 16).
     */
    getServoUsageCounts(nodeId = null) {
      const multi = this.isMultiMode();
      const nid = multi ? (nodeId || this.getActiveNodeId()) : null;
      let total = 0;
      let mcu = 0;
      let pca = 0;
      for (const inst of this.scene.instances || []) {
        if (inst.type !== "servo") continue;
        if (multi) {
          const inid = inst.node || this.getActiveNodeId();
          if (inid !== nid) continue;
        }
        total += 1;
        const pinVal = this.getInstancePinValue(inst, "pin");
        const parsed = parseExtPinName(pinVal);
        if (parsed?.prefix === "PCA") pca += 1;
        else if (pinVal) mcu += 1;
      }
      const hasPca = this.hasExpander("PCA", nid);
      return {
        total,
        mcu,
        pca,
        hasPca,
        maxMcu: 2,
        maxPca: 16,
        maxTotal: hasPca ? 18 : 2,
      };
    }

    /**
     * Phase P2c (§34.3/34.7): Return optgroup descriptors of expander pins eligible for `partOrType`.
     * Strict catalog filter: only parts declaring `part.ext` containing `exp.prefix`.
     */
    getEligibleExtPinsForPart(partOrType, pinDef = null, nodeId = null) {
      const part = typeof partOrType === "string" ? this.getPartDef(partOrType) : partOrType;
      if (!part || !Array.isArray(part.ext) || part.ext.length === 0) return [];
      // Only main signal pin can connect to expander (never power/probe/bus/optional INT)
      if (pinDef && (pinDef.power || isProbePin(pinDef) || isExternalBusPin(pinDef) || isExtPin(pinDef) || pinDef.bus)) {
        return [];
      }
      const allowed = new Set(part.ext.map((x) => String(x).toUpperCase()));
      const expanders = this.getActiveExpanders(nodeId);
      const groups = [];
      for (const exp of expanders) {
        if (!allowed.has(exp.prefix)) continue;
        const groupLabel =
          exp.prefix === "MCP"
            ? "MCP23017 (MCP0)"
            : exp.prefix === "PCA"
            ? "PCA9685 (PCA0)"
            : `${exp.part.name} (${exp.prefix}0)`;
        const pins = [];
        for (const ep of exp.part.pins || []) {
          if (!isExtPin(ep)) continue;
          const endpoint = this.getExtPinEndpoint(exp.inst, ep);
          if (!endpoint) continue;
          const label = exp.prefix === "PCA" ? `${endpoint} (${ep.label || "CH" + ep.ext_name})` : endpoint;
          pins.push({
            value: endpoint,
            label,
            role: ep.role,
            extName: ep.ext_name,
            extCaps: Array.isArray(ep.ext_caps) ? ep.ext_caps : [],
            pinDef: ep,
          });
        }
        if (pins.length > 0) {
          groups.push({
            prefix: exp.prefix,
            label: groupLabel,
            inst: exp.inst,
            part: exp.part,
            pins,
          });
        }
      }
      return groups;
    }

    /**
     * Resolve an expander endpoint (e.g. "MCP0:GPB0" or "PCA0:5") to its module instance & pinDef on nodeId.
     */
    findExpanderForExtPin(pinName, nodeId = null) {
      const parsed = parseExtPinName(pinName);
      if (!parsed || parsed.index !== 0) return null;
      const expanders = this.getActiveExpanders(nodeId);
      const match = expanders.find((e) => e.prefix === parsed.prefix);
      if (!match) return null;
      const pinDef = (match.part.pins || []).find(
        (p) => isExtPin(p) && (p.role === parsed.role || String(p.ext_name || "").toUpperCase() === parsed.extName)
      );
      if (!pinDef) return null;
      return {
        inst: match.inst,
        part: match.part,
        pinDef,
        role: pinDef.role,
        canonical: parsed.canonical,
        prefix: parsed.prefix,
      };
    }

    formatPinFunction(nodeId, pinName, partSlot = null, preferredKind = null) {
      const pin = String(pinName || "").trim();
      if (!pin) return "";
      const up = pin.toUpperCase();
      if (partSlot) {
        const inst = this.getInstanceBySlot ? this.getInstanceBySlot(partSlot, nodeId) : null;
        const partLbl = inst?.name ? `${inst.name} (${partSlot})` : String(partSlot);
        return `${partLbl} · ${up}`;
      }
      if (up === "GND") return "GND · Đất chung";
      if (up === "AGND") return "AGND · Đất tương tự (ADC)";
      if (up === "3V3") return "3V3 · Nguồn 3.3V";
      if (up === "5V") return "5V · Nguồn 5V";
      if (up === "VBUS") return "VBUS · Nguồn 5V từ USB";
      if (up === "VSYS") return "VSYS · Nguồn hệ thống (1.8–5.5V)";
      if (up === "3V3_EN") return "3V3_EN · Bật/tắt bộ ổn áp 3.3V";
      if (up === "ADC_VREF") return "ADC_VREF · Điện áp tham chiếu ADC";
      if (up === "RUN") return "RUN · Khởi động lại (tích cực thấp)";
      if (up === "VIN") return "VIN · Nguồn vào";
      if (up === "IOREF") return "IOREF · Điện áp tham chiếu I/O";
      if (up === "AREF") return "AREF · Điện áp tham chiếu ADC";
      if (up === "RESET") return "RESET · Khởi động lại";

      const prof = this.getNodeProfile(nodeId);
      const ns = this.isMultiMode() ? this.getNodeState(nodeId) : null;
      const uart0 = prof?.uarts && !Array.isArray(prof.uarts) ? prof.uarts.UART0 : null;
      const uart0Tx = Array.isArray(uart0?.tx) ? String(uart0.tx[0] || "").toUpperCase() : typeof uart0?.tx === "string" ? uart0.tx.toUpperCase() : "";
      const uart0Rx = Array.isArray(uart0?.rx) ? String(uart0.rx[0] || "").toUpperCase() : typeof uart0?.rx === "string" ? uart0.rx.toUpperCase() : "";
      const lookupUp =
        prof?.family === "esp32"
          ? up === "TX0"
            ? uart0Tx || "GPIO1"
            : up === "RX0"
            ? uart0Rx || "GPIO3"
            : up
          : up;
      const checkPinList = (val, targetUp) => {
        if (typeof val === "string") return val.toUpperCase() === targetUp;
        if (Array.isArray(val)) return val.some((p) => String(p || "").toUpperCase() === targetUp);
        return false;
      };

      const i2cRoles = [];
      const uartRoles = [];
      const canRoles = [];
      const spiRoles = [];
      const csRoles = [];

      // 0. Active SPI CS role from wiring.spi (42.8: PB6 · CS · max7219)
      const wSpi = ns ? ns.vhal?.wiring?.spi : this.vhal?.wiring?.spi;
      if (wSpi && typeof wSpi === "object") {
        for (const devType of SPI_DEVICE_TYPES) {
          const csPin = normPin(wSpi[devType]?.cs);
          if (csPin && csPin.toUpperCase() === lookupUp) {
            csRoles.push(`CS · ${devType}`);
          }
        }
      }

      // 0b. SPI roles from GET /api/boards -> spis (42.2 & 42.8)
      const spis = prof?.spis;
      if (spis && typeof spis === "object") {
        for (const [busName, cfg] of Object.entries(spis)) {
          if (!cfg || typeof cfg !== "object") continue;
          if (checkPinList(cfg.sck, lookupUp)) spiRoles.push(`${busName} SCK`);
          if (checkPinList(cfg.mosi, lookupUp)) spiRoles.push(`${busName} MOSI`);
          if (checkPinList(cfg.miso, lookupUp)) spiRoles.push(`${busName} MISO`);
        }
      }

      // 1. I2C roles from GET /api/boards -> i2cs (§25.3 & §25.5), or wiring.i2c / i2c_buses fallback
      const i2cs = prof?.i2cs;
      if (i2cs && typeof i2cs === "object") {
        for (const [busName, cfg] of Object.entries(i2cs)) {
          if (!cfg || typeof cfg !== "object") continue;
          if (checkPinList(cfg.sda, lookupUp)) i2cRoles.push(`${busName} SDA`);
          if (checkPinList(cfg.scl, lookupUp)) i2cRoles.push(`${busName} SCL`);
        }
      }
      if (i2cRoles.length === 0) {
        const wI2c = (ns ? ns.vhal?.wiring?.i2c : this.vhal?.wiring?.i2c) || prof?.wiring?.i2c;
        if (wI2c && typeof wI2c === "object") {
          const defaultBusKey =
            (prof?.i2c_buses && Object.keys(prof.i2c_buses)[0]) ||
            (prof?.i2cs && Object.keys(prof.i2cs)[0]) ||
            (prof?.family === "esp32" || prof?.family === "rp2" ? "I2C0" : "I2C1");
          const busLbl = wI2c.bus || defaultBusKey;
          if (wI2c.sda && String(wI2c.sda).toUpperCase() === lookupUp) i2cRoles.push(`${busLbl} SDA`);
          if (wI2c.scl && String(wI2c.scl).toUpperCase() === lookupUp) i2cRoles.push(`${busLbl} SCL`);
        }
        if (i2cRoles.length === 0 && prof?.i2c_buses && typeof prof.i2c_buses === "object") {
          for (const [busName, pair] of Object.entries(prof.i2c_buses)) {
            if (Array.isArray(pair) && pair.length >= 2) {
              const cleanBus = busName.replace(/_ALT$/i, "");
              if (String(pair[1] || "").toUpperCase() === lookupUp && !i2cRoles.includes(`${cleanBus} SDA`)) {
                i2cRoles.push(`${cleanBus} SDA`);
              }
              if (String(pair[0] || "").toUpperCase() === lookupUp && !i2cRoles.includes(`${cleanBus} SCL`)) {
                i2cRoles.push(`${cleanBus} SCL`);
              }
            }
          }
        }
      }

      // 2. UART roles from GET /api/boards -> uarts (§24.3 & §24.5)
      const uarts = prof?.uarts;
      if (Array.isArray(uarts)) {
        for (const u of uarts) {
          if (!u || typeof u !== "object") continue;
          const uName = u.port || u.name || u.id || "";
          if (!uName) continue;
          if (checkPinList(u.tx, lookupUp)) uartRoles.push(`${uName} TX`);
          if (checkPinList(u.rx, lookupUp)) uartRoles.push(`${uName} RX`);
        }
      } else if (uarts && typeof uarts === "object") {
        for (const [uName, cfg] of Object.entries(uarts)) {
          if (!cfg || typeof cfg !== "object") continue;
          if (checkPinList(cfg.tx, lookupUp)) uartRoles.push(`${uName} TX`);
          if (checkPinList(cfg.rx, lookupUp)) uartRoles.push(`${uName} RX`);
        }
      }

      // 3. CAN roles from GET /api/boards -> cans (§25.3)
      const cans = prof?.cans;
      if (cans && typeof cans === "object") {
        for (const [busName, cfg] of Object.entries(cans)) {
          if (!cfg || typeof cfg !== "object") continue;
          if (checkPinList(cfg.tx, lookupUp)) canRoles.push(`${busName} TX`);
          if (checkPinList(cfg.rx, lookupUp)) canRoles.push(`${busName} RX`);
        }
      }

      const orderedRoles =
        preferredKind === "spi"
          ? (csRoles.length > 0 ? csRoles : spiRoles.length > 0 ? spiRoles : [...uartRoles, ...i2cRoles, ...canRoles])
          : preferredKind === "i2c"
          ? [...i2cRoles, ...uartRoles, ...spiRoles, ...canRoles, ...csRoles]
          : preferredKind === "can"
          ? [...canRoles, ...i2cRoles, ...uartRoles, ...spiRoles, ...csRoles]
          : [...csRoles, ...uartRoles, ...i2cRoles, ...spiRoles, ...canRoles];
      if (orderedRoles.length > 0) {
        return `${pin} · ${orderedRoles.join(" / ")}`;
      }
      const pinMeta = Array.isArray(prof?.pins)
        ? prof.pins.find((p) => String(p?.name || "").toUpperCase() === up)
        : null;
      if (pinMeta?.label && pinMeta.label !== pin) {
        return pinMeta.label.toUpperCase().startsWith(up) ? pinMeta.label : `${pin} · ${pinMeta.label}`;
      }
      if (Array.isArray(pinMeta?.caps) && pinMeta.caps.includes("adc") && !pinMeta.caps.includes("gpio")) {
        return `${pin} · Chỉ ADC`;
      }
      return `${pin} · GPIO`;
    }

    getLink(linkId) {
      if (!this.isMultiMode() || !Array.isArray(this.system?.links)) return null;
      return this.system.links.find((l) => l && l.id === linkId) || null;
    }

    getLinkStyle(linkId) {
      if (!Array.isArray(this.scene?.links)) return null;
      return this.scene.links.find((l) => l && l.id === linkId) || null;
    }

    getLinkStatus(linkId) {
      return this.linkStatusById.get(linkId) || null;
    }

    getSystemErrors() {
      return Array.isArray(this.systemReport?.errors) ? this.systemReport.errors : [];
    }

    getSystemWarnings() {
      return Array.isArray(this.systemReport?.warnings) ? this.systemReport.warnings : [];
    }

    getLinkErrors(linkId) {
      const out = [];
      const repLinks = Array.isArray(this.systemReport?.links) ? this.systemReport.links : [];
      const rep = repLinks.find((r) => r && r.id === linkId);
      if (rep?.error) out.push(String(rep.error));
      if (Array.isArray(rep?.errors)) {
        for (const e of rep.errors) if (e && !out.includes(String(e))) out.push(String(e));
      }
      const lk = this.getLink(linkId);
      const sysErrs = this.getSystemErrors();
      for (const e of sysErrs) {
        const s = String(e || "");
        if (!s || out.includes(s)) continue;
        // Runtime G2 errors always start with "dây '<id>'": match strictly by id so errors never leak to valid sibling links.
        const idMatch = s.match(/^\s*dây\s+'([^']+)'/i);
        if (idMatch) {
          if (idMatch[1] === linkId) out.push(s);
          continue;
        }
        const mentionsId = new RegExp(`'${String(linkId).replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}'`).test(s);
        const mentionsBoth = lk && lk.a?.pin && lk.b?.pin && s.includes(lk.a.pin) && s.includes(lk.b.pin);
        if (mentionsId || mentionsBoth) out.push(s);
      }
      return out;
    }

    hasMissingGndWarning(nodeA, nodeB) {
      const warns = this.getSystemWarnings();
      for (const w of warns) {
        const s = String(w || "");
        if (!/gnd/i.test(s)) continue;
        if (s.includes(nodeA) && s.includes(nodeB)) return s;
      }
      return null;
    }

    getLinkWarnings(lk) {
      if (!lk || !lk.a?.node || !lk.b?.node) return [];
      const warns = this.getSystemWarnings();
      const out = [];
      const nodeA = lk.a.node;
      const nodeB = lk.b.node;
      const isCan = Boolean(lk.kind === "can" || lk.a?.part || lk.b?.part);
      for (const w of warns) {
        const s = String(w || "");
        if (!s || out.includes(s)) continue;
        if (!s.includes(nodeA) || !s.includes(nodeB)) continue;
        if (/gnd/i.test(s)) {
          out.push(s);
        } else if (isCan && /canh|canl|bus can/i.test(s)) {
          out.push(s);
        }
      }
      return out;
    }

    links() {
      if (!this.isMultiMode() || !Array.isArray(this.system?.links)) return [];
      const repById = new Map();
      if (Array.isArray(this.systemReport?.links)) {
        for (const r of this.systemReport.links) {
          if (r && r.id) repById.set(r.id, r);
        }
      }
      const styleById = new Map();
      if (Array.isArray(this.scene?.links)) {
        for (const st of this.scene.links) {
          if (st && st.id) styleById.set(st.id, st);
        }
      }
      return this.system.links.map((lk) => {
        const rep = repById.get(lk.id) || null;
        const st = styleById.get(lk.id) || null;
        const live = this.linkStatusById.get(lk.id) || null;
        const errs = this.getLinkErrors(lk.id);
        const effKind = rep?.kind || live?.kind || null;
        const warns = this.getLinkWarnings({ ...lk, kind: effKind });
        const endA = { node: lk.a?.node || "", pin: lk.a?.pin || "" };
        if (lk.a?.part) endA.part = String(lk.a.part);
        const endB = { node: lk.b?.node || "", pin: lk.b?.pin || "" };
        if (lk.b?.part) endB.part = String(lk.b.part);
        return {
          id: lk.id,
          a: endA,
          b: endB,
          kind: effKind,
          errors: errs,
          error: errs[0] || null,
          warnings: warns,
          warning: warns[0] || null,
          color: st?.color || null,
          via: Array.isArray(st?.via) ? deepClone(st.via) : [],
          status: live ? deepClone(live) : null,
        };
      });
    }

    setSystemReport(sysInfo) {
      this.systemReport = sysInfo && typeof sysInfo === "object" ? deepClone(sysInfo) : null;
      if (sysInfo && typeof sysInfo === "object" && sysInfo.electrical) {
        this._storeElectricalNormalized(sysInfo.electrical);
      }
      this._notify("system-report");
    }

    _storeElectricalNormalized(raw) {
      if (!raw || typeof raw !== "object") {
        this.electricalReport = null;
        return;
      }
      if (Array.isArray(raw.nodes)) {
        this.electricalReport = deepClone(raw);
        return;
      }
      if (raw.node && Array.isArray(raw.rails)) {
        const nd = deepClone(raw);
        this.electricalReport = {
          nodes: [nd],
          items: Array.isArray(nd.items) ? deepClone(nd.items) : [],
          errors: [],
          estimate_note: raw.estimate_note || "",
        };
        return;
      }
      this.electricalReport = deepClone(raw);
    }

    setElectricalReport(raw) {
      this._storeElectricalNormalized(raw);
      this._notify("electrical");
    }

    electrical() {
      return this.electricalReport ? deepClone(this.electricalReport) : null;
    }

    getElectricalNode(nodeId = null) {
      const nodes = this.electricalReport?.nodes;
      if (!Array.isArray(nodes) || nodes.length === 0) return null;
      const targetId = nodeId || (this.isMultiMode() ? this.getActiveNodeId() : "main");
      return nodes.find((n) => n.node === targetId) || null;
    }

    getElectricalItemsForInstance(inst) {
      if (!inst || !inst.slot) return [];
      const items = this.electricalReport?.items;
      if (!Array.isArray(items) || items.length === 0) return [];
      const nid = this.isMultiMode() ? inst.node || this.getFirstNodeId() : "main";
      return items.filter((it) => it && it.slot === inst.slot && (!it.node || it.node === nid));
    }

    getElectricalItemsForPin(nodeId, pinName) {
      if (!pinName) return [];
      const items = this.electricalReport?.items;
      if (!Array.isArray(items) || items.length === 0) return [];
      const nid = nodeId || (this.isMultiMode() ? this.getFirstNodeId() : "main");
      const up = String(pinName).toUpperCase();
      return items.filter(
        (it) => it && (!it.node || it.node === nid) && it.pin && String(it.pin).toUpperCase() === up
      );
    }

    getElectricalItemsForBoard(nodeId = null) {
      const items = this.electricalReport?.items;
      if (!Array.isArray(items) || items.length === 0) return [];
      const nid = nodeId || (this.isMultiMode() ? this.getActiveNodeId() : "main");
      return items.filter((it) => it && it.node === nid && !it.slot);
    }

    getNodePower(nodeId = null) {
      const ns = this.isMultiMode() ? this.getNodeState(nodeId) : null;
      const pw = ns ? ns.vhal?.power : this.vhal?.power;
      if (pw && typeof pw === "object" && pw.source && pw.source !== "usb") {
        return deepClone(pw);
      }
      return { source: "usb" };
    }

    setNodePower(powerConfig, nodeId = null) {
      const nid = this.isMultiMode() ? nodeId || this.getActiveNodeId() : "main";
      let normalized = null;
      const src = powerConfig && typeof powerConfig === "object" ? String(powerConfig.source || "usb") : "usb";
      if (src === "battery") {
        const kind = String(powerConfig.battery?.kind || "aa4");
        const bat = { kind };
        const mah = Number(powerConfig.battery?.mah);
        if (Number.isFinite(mah) && mah >= 10 && mah <= 100000) {
          bat.mah = Math.round(mah);
        }
        normalized = {
          source: "battery",
          pin: String(powerConfig.pin || "VIN"),
          battery: bat,
        };
      } else if (src === "adapter") {
        const vNum = Number(powerConfig.v);
        normalized = {
          source: "adapter",
          pin: String(powerConfig.pin || "VIN"),
          v: Number.isFinite(vNum) && vNum >= 1 && vNum <= 30 ? vNum : 9,
        };
      } else if (src === "link") {
        normalized = { source: "link" };
      }

      return this._commitCommand(
        `Đổi nguồn ${nid} → ${normalized ? normalized.source : "usb"}`,
        () => {
          const vhalTarget = this.isMultiMode() ? this.getNodeState(nid)?.vhal : this.vhal;
          if (!vhalTarget) return false;
          if (normalized) {
            vhalTarget.power = deepClone(normalized);
          } else {
            delete vhalTarget.power;
          }
          if (this.isMultiMode()) this._syncActiveNodeMirror();
        },
        { affectsVhal: true, affectsScene: false, targetNodeId: nid }
      );
    }

    /* ---------- Phase G4a/G4b (§27.5, §28.5): Radio MAC, IP & Wi-Fi Config ---------- */
    getSystemNodeInfo(nodeId = null) {
      const nid = nodeId || (this.isMultiMode() ? this.getActiveNodeId() : "main");
      const nodes = this.systemReport?.nodes;
      if (Array.isArray(nodes)) {
        const hit = nodes.find((n) => n && n.id === nid);
        if (hit) return deepClone(hit);
      }
      return null;
    }

    getNodeMac(nodeId = null) {
      const nid = nodeId || (this.isMultiMode() ? this.getActiveNodeId() : "main");
      const sn = this.getSystemNodeInfo(nid);
      if (sn?.mac) return String(sn.mac).toUpperCase();
      const rNodes = this.systemReport?.radio?.nodes;
      if (Array.isArray(rNodes)) {
        const hit = rNodes.find((r) => r && r.node === nid);
        if (hit?.mac) return String(hit.mac).toUpperCase();
      }
      return null;
    }

    getNodeIp(nodeId = null) {
      const nid = nodeId || (this.isMultiMode() ? this.getActiveNodeId() : "main");
      const sn = this.getSystemNodeInfo(nid);
      return sn?.ip ? String(sn.ip) : null;
    }

    getWifiConfig() {
      const raw = this.isMultiMode()
        ? (this.system && "wifi" in this.system ? this.system.wifi : null)
        : (this.vhal && "wifi" in this.vhal ? this.vhal.wifi : null);
      const src = raw && typeof raw === "object"
        ? raw
        : (this.systemReport?.wifi && typeof this.systemReport.wifi === "object" ? this.systemReport.wifi : null);
      const aps = Array.isArray(src?.aps)
        ? src.aps.map((ap) => ({
            ssid: String(ap?.ssid ?? ""),
            password: String(ap?.password ?? ""),
            channel: ap?.channel !== undefined && ap?.channel !== "" ? Number(ap.channel) : 1,
            internet: Boolean(ap?.internet),
          }))
        : [];
      return {
        default: aps.length === 0,
        aps,
        allow_host: Boolean(src?.allow_host),
      };
    }

    setWifiConfig(wifiConfig) {
      const rawAps = Array.isArray(wifiConfig?.aps) ? wifiConfig.aps : [];
      const cleanAps = rawAps.map((ap) => {
        const chRaw = ap?.channel;
        const chNum = typeof chRaw === "number" ? chRaw : Number(chRaw);
        return {
          ssid: String(ap?.ssid ?? ""),
          password: String(ap?.password ?? ""),
          channel: Number.isFinite(chNum) ? Math.trunc(chNum) : 1,
          internet: Boolean(ap?.internet),
        };
      });
      const allowHost = Boolean(wifiConfig?.allow_host);
      const nextWifi =
        cleanAps.length > 0 || allowHost
          ? {
              aps: cleanAps,
              ...(allowHost ? { allow_host: true } : {}),
            }
          : null;

      const isMulti = this.isMultiMode();
      return this._commitCommand(
        "Cấu hình mạng Wi-Fi",
        () => {
          if (isMulti) {
            if (!this.system) return false;
            if (nextWifi) {
              this.system.wifi = deepClone(nextWifi);
            } else {
              delete this.system.wifi;
            }
          } else {
            if (!this.vhal) return false;
            if (nextWifi) {
              this.vhal.wifi = deepClone(nextWifi);
            } else {
              delete this.vhal.wifi;
            }
          }
        },
        { affectsVhal: !isMulti, affectsScene: false, affectsSystem: isMulti }
      );
    }

    setLinkStatuses(list) {
      this.linkStatusById.clear();
      if (Array.isArray(list)) {
        for (const item of list) {
          if (item && item.id) {
            this.linkStatusById.set(String(item.id), deepClone(item));
          }
        }
      }
      this._notify("link-status");
    }

    clearLinkStatuses() {
      if (this.linkStatusById.size === 0) return;
      this.linkStatusById.clear();
      this._notify("link-status");
    }

    _generateLinkId() {
      const used = new Set((this.system?.links || []).map((l) => l.id));
      for (let i = 1; i <= 999; i++) {
        const cand = `w${i}`;
        if (!used.has(cand)) return cand;
      }
      return `w_${Date.now().toString(36).slice(-4)}`;
    }

    _normalizeLinkEnd(endOrNode, pinMaybe = null) {
      if (endOrNode && typeof endOrNode === "object") {
        const node = String(endOrNode.node || "").trim();
        const pin = String(endOrNode.pin || "").trim();
        const part = endOrNode.part ? String(endOrNode.part).trim() : "";
        return { node, pin, ...(part ? { part } : {}) };
      }
      return {
        node: String(endOrNode || "").trim(),
        pin: String(pinMaybe || "").trim(),
      };
    }

    _linkEndKey(end) {
      return `${end?.node || ""}:${end?.part || ""}:${String(end?.pin || "").toUpperCase()}`;
    }

    addBoardLink(aOrNodeA, bOrPinA, nodeBOrOpts = null, pinBMaybe = null, optsMaybe = {}) {
      this.lastError = null;
      if (!this.isMultiMode()) {
        this.lastError = "Cần ít nhất 2 board để nối dây giữa các board.";
        return { ok: false, error: this.lastError };
      }
      let endA;
      let endB;
      let opts;
      if (aOrNodeA && typeof aOrNodeA === "object" && bOrPinA && typeof bOrPinA === "object") {
        endA = this._normalizeLinkEnd(aOrNodeA);
        endB = this._normalizeLinkEnd(bOrPinA);
        opts = (nodeBOrOpts && typeof nodeBOrOpts === "object" ? nodeBOrOpts : {}) || {};
      } else {
        endA = this._normalizeLinkEnd(aOrNodeA, bOrPinA);
        endB = this._normalizeLinkEnd(nodeBOrOpts, pinBMaybe);
        opts = (optsMaybe && typeof optsMaybe === "object" ? optsMaybe : {}) || {};
      }
      const { color = null, via = null } = opts;

      if (!endA.node || !endB.node || !endA.pin || !endB.pin) {
        this.lastError = "Thiếu thông tin đầu dây.";
        return { ok: false, error: this.lastError };
      }
      if (endA.node === endB.node) {
        this.lastError = "Hai đầu dây phải nằm trên hai board khác nhau.";
        return { ok: false, error: this.lastError };
      }
      if (!this.nodeStates.has(endA.node) || !this.nodeStates.has(endB.node)) {
        this.lastError = "Board không tồn tại trong hệ thống.";
        return { ok: false, error: this.lastError };
      }
      if (!Array.isArray(this.system.links)) this.system.links = [];
      if (this.system.links.length >= 32) {
        this.lastError = "Đã đạt giới hạn tối đa 32 dây giữa các board.";
        return { ok: false, error: this.lastError };
      }

      const keyA = this._linkEndKey(endA);
      const keyB = this._linkEndKey(endB);
      const dup = this.system.links.find((l) => {
        const lkA = this._linkEndKey(l.a);
        const lkB = this._linkEndKey(l.b);
        return (lkA === keyA && lkB === keyB) || (lkA === keyB && lkB === keyA);
      });
      if (dup) {
        const lblA = `${endA.node}${endA.part ? `.${endA.part}` : ""}.${endA.pin}`;
        const lblB = `${endB.node}${endB.part ? `.${endB.part}` : ""}.${endB.pin}`;
        this.lastError = `Đã có dây ${dup.id} nối giữa ${lblA} và ${lblB}.`;
        return { ok: false, error: this.lastError };
      }

      const lblA = `${endA.node}${endA.part ? `.${endA.part}` : ""}.${endA.pin}`;
      const lblB = `${endB.node}${endB.part ? `.${endB.part}` : ""}.${endB.pin}`;
      let created = null;
      const ok = this._commitCommand(
        `Nối dây ${lblA} ↔ ${lblB}`,
        () => {
          const id = this._generateLinkId();
          const entry = {
            id,
            a: endA,
            b: endB,
          };
          this.system.links.push(entry);
          if (!Array.isArray(this.scene.links)) this.scene.links = [];
          const styleEntry = { id };
          if (color) styleEntry.color = String(color);
          if (Array.isArray(via) && via.length > 0) {
            styleEntry.via = via.map((p) => [Math.round(Number(p[0]) || 0), Math.round(Number(p[1]) || 0)]);
          }
          if (styleEntry.color || styleEntry.via) {
            this.scene.links.push(styleEntry);
          }
          created = deepClone(entry);
        },
        { affectsVhal: false, affectsScene: true, affectsSystem: true }
      );
      return ok && created ? { ok: true, link: created, error: null } : { ok: false, error: this.lastError || "Không thể tạo dây." };
    }

    removeBoardLink(linkId) {
      if (!this.isMultiMode() || !Array.isArray(this.system?.links)) return false;
      const idx = this.system.links.findIndex((l) => l && l.id === linkId);
      if (idx < 0) return false;
      const target = this.system.links[idx];
      return this._commitCommand(
        `Xóa dây ${target.id} (${target.a?.node}.${target.a?.pin} ↔ ${target.b?.node}.${target.b?.pin})`,
        () => {
          this.system.links = this.system.links.filter((l) => l && l.id !== linkId);
          if (Array.isArray(this.scene.links)) {
            this.scene.links = this.scene.links.filter((s) => s && s.id !== linkId);
          }
          this.linkStatusById.delete(linkId);
          if (this.selectedLinkId === linkId) {
            this.selectedLinkId = null;
          }
        },
        { affectsVhal: false, affectsScene: true, affectsSystem: true }
      );
    }

    setBoardLinkStyle(linkId, { color, via } = {}) {
      if (!this.isMultiMode() || !this.getLink(linkId)) return false;
      return this._commitCommand(
        `Chỉnh hiển thị dây ${linkId}`,
        () => {
          if (!Array.isArray(this.scene.links)) this.scene.links = [];
          let entry = this.scene.links.find((s) => s && s.id === linkId);
          if (!entry) {
            entry = { id: linkId };
            this.scene.links.push(entry);
          }
          if (color !== undefined) {
            if (color) entry.color = String(color);
            else delete entry.color;
          }
          if (via !== undefined) {
            if (Array.isArray(via) && via.length > 0) {
              entry.via = via.map((p) => [Math.round(Number(p[0]) || 0), Math.round(Number(p[1]) || 0)]);
            } else {
              delete entry.via;
            }
          }
          if (!entry.color && !entry.via) {
            this.scene.links = this.scene.links.filter((s) => s && s.id !== linkId);
          }
        },
        { affectsVhal: false, affectsScene: true, affectsSystem: false }
      );
    }

    setObjectModels(modelsMap) {
      if (!modelsMap || typeof modelsMap !== "object") return;
      this.objectModels = deepClone(modelsMap);
      this._notify("object-catalog");
    }

    getObjectModels() {
      return Object.values(this.objectModels || {});
    }

    setObjectModelMeta(modelKey, meta) {
      if (!modelKey) return;
      this.objectModelMeta[modelKey] = deepClone(meta || {});
      this._notify("object-meta");
    }

    getObjectModelMeta(modelKey) {
      return this.objectModelMeta?.[modelKey] || null;
    }

    getObjects() {
      if (!Array.isArray(this.scene.objects)) this.scene.objects = [];
      return this.scene.objects;
    }

    getObject(objId) {
      return this.getObjects().find((o) => o.id === objId) || null;
    }

    _allUsedIds() {
      const set = new Set();
      for (const i of this.scene.instances || []) if (i?.id) set.add(i.id);
      for (const o of this.getObjects()) if (o?.id) set.add(o.id);
      return set;
    }

    hasSceneV3Features() {
      for (const o of this.getObjects()) {
        if (o?.prim) return true;
        if (Number(o?.tilt) && Number(o.tilt) !== 0) return true;
        if (o?.attach) return true;
      }
      if (isSurfaceAttach(this.scene.board?.attach) || isHornAttach(this.scene.board?.attach)) return true;
      for (const i of this.scene.instances || []) {
        if (isSurfaceAttach(i?.attach) || isHornAttach(i?.attach)) return true;
      }
      return false;
    }

    hasSceneV2Features() {
      if (this.getObjects().length > 0) return true;
      if (this.scene.board?.attach) return true;
      return (this.scene.instances || []).some((i) => Boolean(i?.attach));
    }

    getRequiredSchemaVersion() {
      if (this.isMultiMode()) return 4;
      if (this.hasSceneV3Features()) return 3;
      if (this.hasSceneV2Features()) return 2;
      return 1;
    }

    getObjectFootprintSize(obj) {
      if (!obj) return [100, 100, 100];
      if (obj.prim) {
        const p = obj.prim;
        if (p.type === "panel" || p.type === "bar") {
          return [Number(p.size?.[0]) || 150, Number(p.thick) || 5, Number(p.size?.[1]) || 150];
        }
        if (p.type === "block") {
          return [Number(p.size?.[0]) || 50, Number(p.size?.[1]) || 50, Number(p.size?.[2]) || 50];
        }
        if (p.type === "visual") {
          if (Array.isArray(p.size) && p.size.length >= 3) return p.size.map(Number);
          const def = window.VhalVisualParts?.getVisualPartDef?.(p.ref);
          return def ? [...def.size] : [30, 10, 20];
        }
      }
      const meta = this.getObjectModelMeta(obj.model);
      const spec = this.objectModels?.[obj.model];
      const sz = meta?.size || spec?.size || [100, 100, 100];
      return [Number(sz[0]) || 100, Number(sz[1]) || 100, Number(sz[2]) || 100];
    }

    /**
     * Find a non-overlapping table position [x, y] (mm) beside existing board/objects/instances (§19.5 & U1b #9.1).
     * Uses the envelope of BOTH 3D table footprint and 2D schematic card/board bounding box so nothing overlaps in 2D or 3D.
     */
    findFreeTablePos(w = 100, d = 100) {
      const boxes = [];
      const boardBoxForProfile = (prof, bx, by) => {
        const bSz = prof?.layout?.size || [70, 82.5];
        const pinCount = Array.isArray(prof?.pins) ? prof.pins.length : 16;
        const bh2d = Math.max(96, Math.max(8, Math.ceil(pinCount / 2)) * 7.2 + 26) + 28; // include top title clearance
        const bw = Math.max(Number(bSz[0]) || 70, 98);
        const bd = Math.max(Number(bSz[1]) || 82.5, bh2d);
        return { x: bx, y: by, hw: bw / 2, hd: bd / 2 };
      };
      // Board footprint(s) on table (if unattached)
      if (this.isMultiMode() && Array.isArray(this.scene.boards)) {
        for (const bEntry of this.scene.boards) {
          if (bEntry?.attach) continue;
          const ns = this.nodeStates.get(bEntry.node);
          const bx = Number(bEntry?.pos?.[0]) || 0;
          const by = Number(bEntry?.pos?.[1]) || 0;
          boxes.push(boardBoxForProfile(ns?.profile, bx, by));
        }
      } else if (!this.scene.board?.attach && this.profile) {
        const bx = Number(this.scene.board?.pos?.[0]) || 0;
        const by = Number(this.scene.board?.pos?.[1]) || 0;
        boxes.push(boardBoxForProfile(this.profile, bx, by));
      }
      for (const o of this.getObjects()) {
        if (o.attach) continue;
        const [ow, oh, od] = this.getObjectFootprintSize(o);
        const tiltMod = Math.abs((Number(o.tilt) || 0) % 180);
        const effD = tiltMod === 90 ? oh : od;
        const rotMod = Math.abs((Number(o.rot) || 0) % 180);
        const fx = rotMod === 90 ? effD : ow;
        const fz = rotMod === 90 ? ow : effD;
        boxes.push({ x: Number(o.pos?.[0]) || 0, y: Number(o.pos?.[1]) || 0, hw: fx / 2, hd: fz / 2 });
      }
      for (const inst of this.scene.instances || []) {
        if (inst.attach) continue;
        const pDef = this.getPartDef ? this.getPartDef(inst.type) : null;
        const pinLen = Array.isArray(pDef?.pins) ? pDef.pins.length : 3;
        const ih2d = Math.max(46, 24 + Math.max(1, pinLen) * 9);
        boxes.push({ x: Number(inst.pos?.[0]) || 0, y: Number(inst.pos?.[1]) || 0, hw: 44, hd: ih2d / 2 });
      }
      const hw = Math.max(44, Number(w) / 2);
      const hd = Math.max(26, Number(d) / 2);
      const gap = 18;
      const overlaps = (cx, cy) =>
        boxes.some((b) => Math.abs(cx - b.x) < hw + b.hw + gap && Math.abs(cy - b.y) < hd + b.hd + gap);

      if (boxes.length === 0) return [0, 0];
      // Try neatly placed spots: right of board first (rows top-to-bottom), then left of board, then expanding rings
      const boardRef = boxes[0];
      const rightX = Math.round(boardRef.x + boardRef.hw + gap + hw);
      const leftX = Math.round(boardRef.x - boardRef.hw - gap - hw);
      const stepY = Math.round(hd * 2 + gap);
      const candidates = [
        [rightX, 0],
        [rightX, -stepY],
        [rightX, stepY],
        [leftX, 0],
        [leftX, -stepY],
        [leftX, stepY],
        [rightX, -stepY * 2],
        [rightX, stepY * 2],
        [leftX, -stepY * 2],
        [leftX, stepY * 2],
      ];
      let maxRight = 0;
      for (const b of boxes) maxRight = Math.max(maxRight, b.x + b.hw);
      candidates.push(
        [Math.round(maxRight + gap + hw), 0],
        [Math.round(maxRight + gap + hw), stepY],
        [Math.round(maxRight + gap + hw), -stepY]
      );
      const stepX = Math.round(hw * 2 + gap);
      for (let ring = 1; ring <= 8; ring++) {
        const sx = ring * stepX;
        const sy = ring * stepY;
        candidates.push([sx, 0], [-sx, 0], [0, sy], [0, -sy], [sx, sy], [-sx, sy], [sx, -sy], [-sx, -sy]);
      }
      for (const [cx, cy] of candidates) {
        if (!overlaps(cx, cy)) return [Math.round(cx), Math.round(cy)];
      }
      return [Math.round(maxRight + gap + hw), 0];
    }

    getInstance(instId) {
      return this.scene.instances.find((i) => i.id === instId) || null;
    }

    getInstanceBySlot(slot, nodeId = null) {
      if (!slot) return null;
      if (this.isMultiMode()) {
        const nid = nodeId || this.getActiveNodeId();
        return this.scene.instances.find((i) => i.slot === slot && (i.node || this.getFirstNodeId()) === nid) || null;
      }
      return this.scene.instances.find((i) => i.slot === slot) || null;
    }

    /**
     * Find STM32 I2C bus name matching a (sda, scl) pin pair from profile.i2c_buses.
     * Note: boards.json stores i2c_buses[bus] = [scl, sda].
     */
    findI2cBusForPins(sda, scl, profile = this.profile) {
      const buses = profile?.i2c_buses;
      if (!buses || typeof buses !== "object") return null;
      const nSda = normPin(sda);
      const nScl = normPin(scl);
      for (const [busName, pair] of Object.entries(buses)) {
        if (Array.isArray(pair) && pair.length >= 2) {
          if (normPin(pair[0]) === nScl && normPin(pair[1]) === nSda) {
            return busName;
          }
        }
      }
      return null;
    }

    getI2cPinsFromWiring(wiring = this.vhal.wiring, profile = this.profile) {
      const i2c = wiring?.i2c;
      if (!i2c || typeof i2c !== "object") return { sda: "", scl: "", bus: "" };
      if (i2c.bus && profile?.i2c_buses?.[i2c.bus]) {
        const pair = profile.i2c_buses[i2c.bus];
        return { scl: normPin(pair[0]), sda: normPin(pair[1]), bus: i2c.bus };
      }
      return { sda: normPin(i2c.sda), scl: normPin(i2c.scl), bus: i2c.bus || "" };
    }

    /**
     * Find SPI bus name matching given (sck, mosi, miso) pins from profile.spis (§42.2).
     */
    findSpiBusForPins({ sck = "", mosi = "", miso = "" } = {}, profile = this.profile) {
      const spis = profile?.spis;
      if (!spis || typeof spis !== "object") return null;
      const checks = [];
      if (normPin(sck)) checks.push(["sck", normPin(sck).toUpperCase()]);
      if (normPin(mosi)) checks.push(["mosi", normPin(mosi).toUpperCase()]);
      if (normPin(miso)) checks.push(["miso", normPin(miso).toUpperCase()]);
      if (checks.length === 0) return null;
      for (const [busName, cfg] of Object.entries(spis)) {
        if (!cfg || typeof cfg !== "object") continue;
        const ok = checks.every(([r, pUp]) => {
          const list = Array.isArray(cfg[r]) ? cfg[r] : [];
          return list.some((x) => normPin(x).toUpperCase() === pUp);
        });
        if (ok) return busName;
      }
      return null;
    }

    getSpiPinsFromWiring(wiring = this.vhal.wiring, profile = this.profile) {
      const spi = wiring?.spi;
      if (!spi || typeof spi !== "object") return { sck: "", mosi: "", miso: "", bus: "" };
      const sck = normPin(spi.sck);
      const mosi = normPin(spi.mosi);
      const miso = normPin(spi.miso);
      const bus = (typeof spi.bus === "string" && spi.bus.trim()) || this.findSpiBusForPins({ sck, mosi, miso }, profile) || "";
      return { sck, mosi, miso, bus };
    }

    /**
     * Compute mcp3008.vref_mv from scene power wires (vref rail -> vcc rail -> board logic voltage).
     */
    computeMcp3008VrefMv(instId = null, nodeId = null) {
      const nid = this.isMultiMode() ? (nodeId || this.getActiveNodeId()) : "main";
      const prof = this.isMultiMode() ? this.getNodeProfile(nid) : this.profile;
      let inst = instId ? this.getInstance(instId) : null;
      if (!inst) {
        inst = (this.scene?.instances || []).find((i) => {
          if (i.type !== "mcp3008") return false;
          if (!this.isMultiMode()) return true;
          return (i.node || this.getFirstNodeId()) === nid;
        }) || null;
      }
      const railMv = (rail) => {
        const up = String(rail || "").toUpperCase();
        if (up === "5V" || up === "VBUS") return 5000;
        if (up === "3V3") return 3300;
        return null;
      };
      if (inst && Array.isArray(this.scene?.wires)) {
        const vrefWire = this.scene.wires.find((w) => w.inst === inst.id && w.role === "vref" && w.to);
        const vr = vrefWire ? railMv(vrefWire.to) : null;
        if (vr !== null) return vr;
        const vccWire = this.scene.wires.find((w) => w.inst === inst.id && w.role === "vcc" && w.to);
        const vc = vccWire ? railMv(vccWire.to) : null;
        if (vc !== null) return vc;
      }
      if (prof?.family === "avr" || Number(prof?.logic_v) >= 4.5) return 5000;
      return 3300;
    }

    /**
     * Active MCP3008 Vref (mV) for UI sliders & clamping (wires -> explicit vref_mv -> board logic).
     */
    getMcp3008VrefMv(nodeId = null) {
      const nid = this.isMultiMode() ? (nodeId || this.getActiveNodeId()) : "main";
      const inst = (this.scene?.instances || []).find((i) => {
        if (i.type !== "mcp3008") return false;
        if (!this.isMultiMode()) return true;
        return (i.node || this.getFirstNodeId()) === nid;
      }) || null;
      if (inst && Array.isArray(this.scene?.wires)) {
        const railMv = (rail) => {
          const up = String(rail || "").toUpperCase();
          if (up === "5V" || up === "VBUS") return 5000;
          if (up === "3V3") return 3300;
          return null;
        };
        const vrefWire = this.scene.wires.find((w) => w.inst === inst.id && w.role === "vref" && w.to);
        const vrW = vrefWire ? railMv(vrefWire.to) : null;
        if (vrW !== null) return vrW;
        const vccWire = this.scene.wires.find((w) => w.inst === inst.id && w.role === "vcc" && w.to);
        const vcW = vccWire ? railMv(vccWire.to) : null;
        if (vcW !== null) return vcW;
      }
      const ns = this.isMultiMode() ? this.getNodeState(nid) : null;
      const w = (ns ? ns.vhal?.wiring : this.vhal?.wiring) || {};
      const vr = Number(w.spi?.mcp3008?.vref_mv);
      if (Number.isInteger(vr) && vr >= 1000 && vr <= 5500) return vr;
      return this.computeMcp3008VrefMv(inst?.id || null, nid);
    }

    _syncMcp3008VrefInWiring(instId, nodeId = null) {
      const nid = this.isMultiMode() ? (nodeId || this.getActiveNodeId()) : "main";
      const ns = this.isMultiMode() ? this.getNodeState(nid) : null;
      const w = ns ? ns.vhal?.wiring : this.vhal?.wiring;
      if (w?.spi?.mcp3008 && typeof w.spi.mcp3008 === "object") {
        w.spi.mcp3008.vref_mv = this.computeMcp3008VrefMv(instId, nid);
        return true;
      }
      return false;
    }

    /**
     * Read current pin value for an instance and pin role.
     */
    getInstancePinValue(inst, role) {
      if (!inst) return "";
      const part = this.getPartDef(inst.type);
      if (!part) return "";
      if (inst.slot === null || inst.slot === undefined) {
        return normPin(inst.draft?.[role]);
      }
      const ns = this.isMultiMode() ? this.getNodeState(inst.node || this.getFirstNodeId()) : null;
      const w = (ns ? ns.vhal?.wiring : this.vhal?.wiring) || {};
      const prof = ns ? ns.profile : this.profile;
      const parsed = parseSlot(inst.slot);
      if (!parsed) return "";

      if (part.shape === "i2c") {
        const pins = this.getI2cPinsFromWiring(w, prof);
        if (role === "sda") return pins.sda;
        if (role === "scl") return pins.scl;
        const devVal = w.i2c?.[part.type];
        if (devVal && typeof devVal === "object") {
          return normPin(devVal[role]);
        }
        if (part.type === "mcp23017" && w.i2c?.mcp_int && typeof w.i2c.mcp_int === "object") {
          return normPin(w.i2c.mcp_int[role]);
        }
        return "";
      }

      if (part.shape === "spi") {
        const spi = w.spi && typeof w.spi === "object" ? w.spi : null;
        if (!spi) return "";
        if (role === "cs") {
          const devVal = spi[part.type];
          return devVal && typeof devVal === "object" ? normPin(devVal.cs) : "";
        }
        const busRole = spiBusRoleForDevPin(part.type, role);
        if (busRole === "sck" || busRole === "mosi" || busRole === "miso") {
          return normPin(spi[busRole]);
        }
        return "";
      }

      const pinDef = getSignalPins(part).find((p) => p.role === role);
      if (!pinDef) return "";

      let entry;
      if (part.shape === "list") {
        const arr = w[part.key];
        entry = Array.isArray(arr) ? arr[parsed.index] : undefined;
      } else {
        entry = w[part.key];
      }
      if (entry === undefined || entry === null || entry === false) return "";
      return readEntryPinField(entry, pinDef, part);
    }

    /**
     * Read current property value for an instance and prop field.
     */
    getInstancePropValue(inst, field) {
      if (!inst) return undefined;
      const part = this.getPartDef(inst.type);
      const propDef = (part?.props || []).find((p) => p.field === field);
      if (inst.slot === null || inst.slot === undefined) {
        if (inst._draftProps && inst._draftProps[field] !== undefined) {
          return inst._draftProps[field];
        }
        return propDef?.default;
      }
      const ns = this.isMultiMode() ? this.getNodeState(inst.node || this.getFirstNodeId()) : null;
      const w = (ns ? ns.vhal?.wiring : this.vhal?.wiring) || {};
      const parsed = parseSlot(inst.slot);
      if (!parsed) return propDef?.default;

      if (part.shape === "i2c") {
        const val = w.i2c?.[part.type];
        if (val && typeof val === "object") {
          return val.addr !== undefined && val.addr !== null ? val.addr : propDef?.default;
        }
        return val !== undefined && val !== false && val !== null ? val : propDef?.default;
      }

      if (part.shape === "spi") {
        const val = w.spi?.[part.type];
        if (val && typeof val === "object" && val[field] !== undefined) {
          return val[field];
        }
        return propDef?.default;
      }

      let entry;
      if (part.shape === "list") {
        entry = Array.isArray(w[part.key]) ? w[part.key][parsed.index] : undefined;
      } else {
        entry = w[part.key];
      }
      if (entry && typeof entry === "object" && entry[field] !== undefined) {
        return entry[field];
      }
      return propDef?.default;
    }

    /**
     * Build clean wiring object matching vhal.json & POST /api/wiring/check.
     * Explicit empty arrays [] and false values ensure disabled parts do NOT inherit board defaults.
     */
    getWiringObject(nodeId = null) {
      const ns = this.isMultiMode() ? this.getNodeState(nodeId) : null;
      const w = (ns ? ns.vhal?.wiring : this.vhal?.wiring) || {};
      const prof = ns ? ns.profile : this.profile;
      const outWiring = {};
      const hasFixedI2c = Boolean(prof?.i2c_buses && Object.keys(prof.i2c_buses).length > 0);

      const seenKeys = new Set();
      for (const part of this.getParts()) {
        if (part.shape === "i2c" || part.shape === "spi") continue;
        if (seenKeys.has(part.key)) continue;
        seenKeys.add(part.key);
        const val = w[part.key];
        const omitWhenEmpty = F6_OMIT_WHEN_EMPTY_KEYS.has(part.key);
        if (part.shape === "list") {
          const arr = Array.isArray(val) ? deepClone(val) : [];
          if (!omitWhenEmpty || arr.length > 0) {
            outWiring[part.key] = arr;
          }
        } else if (part.shape === "single") {
          let active = val && val !== false ? deepClone(val) : false;
          if (part.key === "ws2812" && val === undefined) {
            const onboardWs = this.getOnboardWs2812Spec(prof);
            if (onboardWs && onboardWs.pin) {
              active = { pin: onboardWs.pin, count: 1 };
            }
          }
          if (!omitWhenEmpty || active !== false) {
            outWiring[part.key] = active;
          }
        }
      }

      // I2C block (omit newly added F5 I2C keys when untouched so legacy vhal.json stays byte-for-byte identical)
      const i2cParts = this.getParts().filter((p) => p.shape === "i2c");
      const legacyI2cTypes = new Set(["oled", "lm75", "lcd1602", "ds3231"]);
      const rawI2c = w.i2c && typeof w.i2c === "object" ? w.i2c : null;
      const hasAnyI2cDev = rawI2c && i2cParts.some((p) => rawI2c[p.type] !== false && rawI2c[p.type] != null);
      if (hasAnyI2cDev) {
        const serI2c = {};
        if (!hasFixedI2c) {
          serI2c.sda = normPin(rawI2c.sda || prof?.wiring?.i2c?.sda);
          serI2c.scl = normPin(rawI2c.scl || prof?.wiring?.i2c?.scl);
        } else {
          const inferredBus =
            rawI2c.sda && rawI2c.scl ? this.findI2cBusForPins(rawI2c.sda, rawI2c.scl, prof) : null;
          const fallbackBus = Object.keys(prof.i2c_buses)[0] || "I2C1";
          serI2c.bus = inferredBus || rawI2c.bus || prof?.wiring?.i2c?.bus || fallbackBus;
        }
        for (const p of i2cParts) {
          const v = rawI2c[p.type];
          if (v !== false && v !== null && v !== undefined) {
            if (typeof v === "object") {
              const outObj = { addr: v.addr };
              let hasExtra = false;
              for (const sp of getSignalPins(p)) {
                if (sp.bus) continue;
                const pv = normPin(v[sp.role]);
                if (pv) {
                  outObj[sp.role] = pv;
                  hasExtra = true;
                }
              }
              serI2c[p.type] = hasExtra ? outObj : outObj.addr;
            } else {
              serI2c[p.type] = v;
            }
          } else if (legacyI2cTypes.has(p.type) || Object.prototype.hasOwnProperty.call(rawI2c, p.type)) {
            serI2c[p.type] = false;
          }
        }
        outWiring.i2c = serI2c;
      } else {
        outWiring.i2c = false;
      }

      // SPI block (P4.0 §42.1 & §42.3): omit completely when no SPI device is attached (v8 byte-for-byte identity)
      const rawSpi = w.spi && typeof w.spi === "object" ? w.spi : null;
      const hasMax = Boolean(rawSpi && rawSpi.max7219 && typeof rawSpi.max7219 === "object");
      const hasMcp = Boolean(rawSpi && rawSpi.mcp3008 && typeof rawSpi.mcp3008 === "object");
      if (rawSpi && (hasMax || hasMcp)) {
        const serSpi = {};
        const sck = normPin(rawSpi.sck);
        const miso = normPin(rawSpi.miso);
        const mosi = normPin(rawSpi.mosi);
        const rawBus = typeof rawSpi.bus === "string" ? rawSpi.bus.trim() : "";
        if (rawBus) {
          const matchedBus = this.findSpiBusForPins({ sck, mosi, miso }, prof);
          if (prof?.family === "esp32") {
            const firstBus = Object.keys(prof?.spis || {})[0] || "";
            if (rawBus !== matchedBus && (matchedBus !== null || rawBus !== firstBus)) {
              serSpi.bus = rawBus;
            }
          } else if (matchedBus && rawBus !== matchedBus) {
            serSpi.bus = rawBus;
          } else if (!matchedBus && prof?.spis?.[rawBus]) {
            serSpi.bus = rawBus;
          }
        }
        if (sck) serSpi.sck = sck;
        if (miso) serSpi.miso = miso;
        if (mosi) serSpi.mosi = mosi;
        if (hasMax) {
          const cnt = Number(rawSpi.max7219.count);
          serSpi.max7219 = {
            cs: normPin(rawSpi.max7219.cs),
            count: Number.isInteger(cnt) && cnt >= 1 && cnt <= 4 ? cnt : 1,
          };
        }
        if (hasMcp) {
          const vr = Number(rawSpi.mcp3008.vref_mv);
          serSpi.mcp3008 = {
            cs: normPin(rawSpi.mcp3008.cs),
            vref_mv:
              Number.isInteger(vr) && vr >= 1000 && vr <= 5500
                ? vr
                : this.computeMcp3008VrefMv(null, nodeId),
          };
        }
        outWiring.spi = serSpi;
      }

      if (typeof w.serial === "string" && w.serial.trim() !== "") {
        outWiring.serial = w.serial.trim();
      }
      return outWiring;
    }

    /**
     * Serialize vhal.json cleanly (strict schema compatible with project.py).
     */
    serializeVhalJson(nodeId = null) {
      const ns = this.isMultiMode() ? this.getNodeState(nodeId) : null;
      const vhalObj = ns ? ns.vhal : this.vhal;
      const doc = {
        board: (ns ? ns.profile?.id || ns.boardId : this.profile?.id || this.boardId),
        wiring: this.getWiringObject(nodeId),
      };
      if (vhalObj?.power && typeof vhalObj.power === "object" && vhalObj.power.source && vhalObj.power.source !== "usb") {
        doc.power = deepClone(vhalObj.power);
      }
      if (!this.isMultiMode() && vhalObj?.wifi && typeof vhalObj.wifi === "object") {
        doc.wifi = deepClone(vhalObj.wifi);
      }
      return JSON.stringify(doc, null, 2) + "\n";
    }

    serializeSystemJson() {
      if (!this.isMultiMode()) return null;
      const doc = {
        schema_version: 1,
        nodes: this.system.nodes.map((n) => {
          const entry = { id: String(n.id) };
          const nm = String(n.name || "").trim().slice(0, 40);
          if (nm) entry.name = nm;
          entry.dir = String(n.dir || "");
          return entry;
        }),
        links: Array.isArray(this.system.links)
          ? this.system.links
              .filter((l) => l && l.id && l.a?.node && l.a?.pin && l.b?.node && l.b?.pin)
              .map((l) => ({
                id: String(l.id),
                a: {
                  node: String(l.a.node),
                  ...(l.a.part ? { part: String(l.a.part) } : {}),
                  pin: String(l.a.pin),
                },
                b: {
                  node: String(l.b.node),
                  ...(l.b.part ? { part: String(l.b.part) } : {}),
                  pin: String(l.b.pin),
                },
              }))
          : [],
      };
      if (this.system?.wifi && typeof this.system.wifi === "object") {
        doc.wifi = deepClone(this.system.wifi);
      }
      return JSON.stringify(doc, null, 2) + "\n";
    }

    /**
     * Serialize scene.json per PROJECT_SPEC §16.4 (schema 1), §18.3 (schema 2), §19.4 (schema 3),
     * and §23.4 (schema 4 — ONLY when system.json is present).
     * Single-board projects emit byte-for-byte identical schema 1/2/3 output.
     */
    serializeSceneJson() {
      const schemaVer = this.getRequiredSchemaVersion();
      const useV2 = schemaVer >= 2;
      const useV3 = schemaVer >= 3;
      const useV4 = schemaVer >= 4;

      const cleanInstances = this.scene.instances.map((inst) => {
        const hasDraft = inst.slot === null && inst.draft && typeof inst.draft === "object" && Object.keys(inst.draft).length > 0;
        const obj = {
          id: inst.id,
          type: inst.type,
          name: String(inst.name || inst.type).slice(0, 40),
          ...(useV4 && (inst.node || inst.slot != null || hasDraft)
            ? { node: String(inst.node || this.getFirstNodeId()) }
            : {}),
          slot: inst.slot ?? null,
          pos: cleanPosArray(inst.pos, true),
          rot: cleanRotDeg(inst.rot),
        };
        if (hasDraft) {
          obj.draft = deepClone(inst.draft);
        }
        if (useV2 && inst.attach) {
          const sa = serializeAttachObj(inst.attach, useV3);
          if (sa) obj.attach = sa;
        }
        return obj;
      });

      const boardObj = {
        pos: cleanPosArray(this.scene.board?.pos, useV2),
        rot: cleanRotDeg(this.scene.board?.rot),
      };
      if (useV2 && this.scene.board?.attach) {
        const sa = serializeAttachObj(this.scene.board.attach, useV3);
        if (sa) boardObj.attach = sa;
      }

      if (!useV2) {
        const doc = {
          schema_version: 1,
          board: boardObj,
          instances: cleanInstances,
          wires: deepClone(Array.isArray(this.scene.wires) ? this.scene.wires : []),
          view: deepClone(this.scene.view && typeof this.scene.view === "object" ? this.scene.view : {}),
        };
        return JSON.stringify(doc, null, 2) + "\n";
      }

      const cleanObjects = this.getObjects().map((o) => {
        const item = { id: String(o.id) };
        if (o.prim) {
          item.prim = cleanPrimObject(o.prim);
        } else {
          item.model = String(o.model);
        }
        item.name = String(o.name || o.model || o.prim?.label || o.prim?.ref || o.prim?.type || "Object").slice(0, 40);
        item.pos = cleanPosArray(o.pos, true);
        item.rot = cleanRotDeg(o.rot);
        if (useV3 && Number(o.tilt) && Number(o.tilt) !== 0) {
          item.tilt = cleanRotDeg(o.tilt);
        }
        if (useV3 && o.attach) {
          const sa = serializeAttachObj(o.attach, true);
          if (sa) item.attach = sa;
        }
        if (o.anim && typeof o.anim === "object" && Object.keys(o.anim).length > 0) {
          const cleanAnim = {};
          for (const [piv, cfg] of Object.entries(o.anim)) {
            if (!String(piv).startsWith("pivot_")) continue;
            const flw = cfg?.follow;
            if (!flw || !flw.inst || !isValidAnimMap(flw.map)) continue;
            cleanAnim[piv] = {
              follow: {
                inst: String(flw.inst),
                map: flw.map.map((pt) => [Number(pt[0]), Number(pt[1])]),
              },
            };
          }
          if (Object.keys(cleanAnim).length > 0) item.anim = cleanAnim;
        }
        return item;
      });

      if (useV4) {
        const cleanBoards = this.system.nodes.map((n, idx) => {
          const b = (Array.isArray(this.scene.boards) ? this.scene.boards.find((x) => x.node === n.id) : null) || {
            node: n.id,
            pos: [idx * 160, 0],
            rot: 0,
          };
          const outB = {
            node: n.id,
            pos: cleanPosArray(b.pos, true),
            rot: cleanRotDeg(b.rot),
          };
          if (b.attach) {
            const sa = serializeAttachObj(b.attach, true);
            if (sa) outB.attach = sa;
          }
          return outB;
        });
        const validLinkIds = new Set((this.system?.links || []).map((l) => l.id));
        const cleanSceneLinks = Array.isArray(this.scene.links)
          ? this.scene.links
              .filter((s) => s && s.id && validLinkIds.has(s.id) && (s.color || (Array.isArray(s.via) && s.via.length > 0)))
              .map((s) => {
                const out = { id: String(s.id) };
                if (s.color) out.color = String(s.color);
                if (Array.isArray(s.via) && s.via.length > 0) {
                  out.via = s.via.map((pt) => [Math.round(Number(pt[0]) || 0), Math.round(Number(pt[1]) || 0)]);
                }
                return out;
              })
          : [];
        const doc = {
          schema_version: 4,
          boards: cleanBoards,
          objects: cleanObjects,
          instances: cleanInstances,
          wires: deepClone(Array.isArray(this.scene.wires) ? this.scene.wires : []),
          ...(cleanSceneLinks.length > 0 ? { links: cleanSceneLinks } : {}),
          view: deepClone(this.scene.view && typeof this.scene.view === "object" ? this.scene.view : {}),
        };
        return JSON.stringify(doc, null, 2) + "\n";
      }

      const doc = {
        schema_version: schemaVer,
        board: boardObj,
        objects: cleanObjects,
        instances: cleanInstances,
        wires: deepClone(Array.isArray(this.scene.wires) ? this.scene.wires : []),
        view: deepClone(this.scene.view && typeof this.scene.view === "object" ? this.scene.view : {}),
      };
      return JSON.stringify(doc, null, 2) + "\n";
    }

    /**
     * Phase M2 (§37.2): Return onboard WS2812 RGB LED spec from profile.layout.parts (e.g. GPIO48 on S3, GPIO8 on C3).
     */
    getOnboardWs2812Spec(profile = this.profile) {
      const parts = Array.isArray(profile?.layout?.parts) ? profile.layout.parts : [];
      const bp = parts.find((p) => String(p?.kind || "").toLowerCase() === "ws2812" && p?.pin);
      if (!bp) return null;
      return {
        name: bp.name || "RGB",
        label: bp.label || bp.name || "RGB",
        pin: normPin(bp.pin),
      };
    }

    /**
     * Phase M2 (§37.2): True when wiring.ws2812 is solely the board's built-in 1-LED RGB on the onboard pin
     * (so UI should NOT auto-spawn a floating external strip instance on the workbench).
     */
    isOnboardWs2812Wiring(wiring, profile = this.profile) {
      const spec = this.getOnboardWs2812Spec(profile);
      if (!spec || !spec.pin) return false;
      const ws = wiring && typeof wiring === "object" ? wiring.ws2812 : null;
      if (!ws || typeof ws !== "object" || !ws.pin) return false;
      const pinUp = normPin(ws.pin).toUpperCase();
      const cnt = Math.max(1, Math.round(Number(ws.count) || 1));
      return pinUp === spec.pin.toUpperCase() && cnt === 1;
    }

    /**
     * Build a list of active slots from connections (preferred, from runtime) or resolvedWiring fallback.
     */
    _extractActiveSlots(resolvedWiring, connections) {
      const slotOrder = [];
      const seen = new Set();

      if (Array.isArray(connections) && connections.length > 0) {
        for (const c of connections) {
          if (c && typeof c.slot === "string" && !seen.has(c.slot)) {
            seen.add(c.slot);
            slotOrder.push(c.slot);
          }
        }
        return slotOrder;
      }

      if (!resolvedWiring || typeof resolvedWiring !== "object") return slotOrder;
      for (const part of this.getParts()) {
        if (part.shape === "list") {
          const arr = resolvedWiring[part.key];
          if (Array.isArray(arr)) {
            for (let i = 0; i < arr.length; i++) {
              const s = `${part.key}.${i}`;
              if (!seen.has(s)) {
                seen.add(s);
                slotOrder.push(s);
              }
            }
          }
        } else if (part.shape === "single") {
          const val = resolvedWiring[part.key];
          if (val !== false && val !== null && val !== undefined) {
            if (!seen.has(part.key)) {
              seen.add(part.key);
              slotOrder.push(part.key);
            }
          }
        } else if (part.shape === "i2c") {
          const i2c = resolvedWiring.i2c;
          if (i2c && typeof i2c === "object" && i2c[part.type] !== false && i2c[part.type] != null) {
            const s = `i2c.${part.type}`;
            if (!seen.has(s)) {
              seen.add(s);
              slotOrder.push(s);
            }
          }
        } else if (part.shape === "spi") {
          const spi = resolvedWiring.spi;
          if (spi && typeof spi === "object" && spi[part.type] && typeof spi[part.type] === "object") {
            const s = `spi.${part.type}`;
            if (!seen.has(s)) {
              seen.add(s);
              slotOrder.push(s);
            }
          }
        }
      }
      return slotOrder;
    }

    /**
     * Build fallback connections from resolvedWiring ONLY when bridge does not yet return connections.
     */
    _deriveConnectionsFallback(resolvedWiring, profile = this.profile) {
      const out = [];
      if (!resolvedWiring || typeof resolvedWiring !== "object") return out;
      const i2cPins = this.getI2cPinsFromWiring(resolvedWiring, profile);

      const seenListKeys = new Set();
      for (const part of this.getParts()) {
        const sigPins = getSignalPins(part);
        if (part.shape === "list") {
          if (seenListKeys.has(part.key)) continue;
          seenListKeys.add(part.key);
          const arr = resolvedWiring[part.key];
          if (!Array.isArray(arr)) continue;
          arr.forEach((entry, i) => {
            const slot = `${part.key}.${i}`;
            for (const p of sigPins) {
              const pin = readEntryPinField(entry, p, part);
              if (pin) out.push({ slot, role: p.role, pin });
            }
          });
        } else if (part.shape === "single") {
          const entry = resolvedWiring[part.key];
          if (!entry || entry === false) continue;
          for (const p of sigPins) {
            const pin = readEntryPinField(entry, p, part);
            if (pin) out.push({ slot: part.key, role: p.role, pin });
          }
        } else if (part.shape === "i2c") {
          const i2c = resolvedWiring.i2c;
          if (!i2c || typeof i2c !== "object") continue;
          if (i2c[part.type] === false || i2c[part.type] == null) continue;
          const slot = `i2c.${part.type}`;
          if (i2cPins.sda) out.push({ slot, role: "sda", pin: i2cPins.sda });
          if (i2cPins.scl) out.push({ slot, role: "scl", pin: i2cPins.scl });
          const devVal = i2c[part.type];
          for (const sp of sigPins) {
            if (sp.bus) continue;
            const pin =
              devVal && typeof devVal === "object"
                ? normPin(devVal[sp.role])
                : part.type === "mcp23017" && i2c.mcp_int && typeof i2c.mcp_int === "object"
                ? normPin(i2c.mcp_int[sp.role])
                : "";
            if (pin) out.push({ slot, role: sp.role, pin });
          }
        } else if (part.shape === "spi") {
          const spi = resolvedWiring.spi;
          if (!spi || typeof spi !== "object") continue;
          const devVal = spi[part.type];
          if (!devVal || typeof devVal !== "object") continue;
          const slot = `spi.${part.type}`;
          const spiPins = this.getSpiPinsFromWiring(resolvedWiring, profile);
          for (const sp of sigPins) {
            if (sp.role === "cs") {
              const csPin = normPin(devVal.cs);
              if (csPin) out.push({ slot, role: "cs", pin: csPin });
            } else {
              const busRole = spiBusRoleForDevPin(part.type, sp.role);
              const pin = normPin(spiPins[busRole]);
              if (pin) out.push({ slot, role: sp.role, pin });
            }
          }
        }
      }
      return out;
    }

    /**
     * Reconcile store state with external project load / analyze / manual vhal.json edit (§16.4).
     */
    syncFromExternal({
      boardId,
      profile,
      files,
      resolvedWiring = null,
      connections = null,
      issues = null,
      sceneReport = null,
      electrical = null,
      powerConfig = null,
      resetHistory = false,
      parseSceneFromFiles = false,
    }) {
      // Single-board mode: clear multi-board state so 1-board saves remain byte-for-byte identical to F7
      this.system = null;
      this.systemCorrupt = null;
      this.systemOverwriteConfirmed = false;
      this.systemReport = null;
      if (electrical) {
        this._storeElectricalNormalized(electrical);
      } else if (resetHistory) {
        this.electricalReport = null;
      }
      this.linkStatusById.clear();
      this.nodeStates.clear();
      this.activeNodeId = "main";
      this.selectedBoardNodeId = null;
      this.selectedLinkId = null;

      if (boardId) this.boardId = boardId;
      if (profile !== undefined) this.profile = profile;
      if (files instanceof Map) this.files = files;

      const isGeneric = !this.profile || !Array.isArray(this.profile.pins) || this.profile.pins.length === 0;
      const effectiveWiring = resolvedWiring || this.profile?.wiring || {};
      let effPower = powerConfig && typeof powerConfig === "object" ? deepClone(powerConfig) : null;
      let effWifi = null;
      if (this.files.has("vhal.json")) {
        try {
          const parsedVhal = JSON.parse(this.files.get("vhal.json") || "{}");
          if (!effPower && parsedVhal?.power && typeof parsedVhal.power === "object" && parsedVhal.power.source && parsedVhal.power.source !== "usb") {
            effPower = deepClone(parsedVhal.power);
          }
          if (parsedVhal?.wifi && typeof parsedVhal.wifi === "object") {
            effWifi = deepClone(parsedVhal.wifi);
          }
        } catch (_e) {}
      }
      this.vhal = {
        board: this.profile?.id || this.boardId,
        wiring: normalizeIncomingWiring(deepClone(effectiveWiring || {})),
        ...(effPower ? { power: effPower } : {}),
        ...(effWifi ? { wifi: effWifi } : {}),
      };
      this.connections =
        Array.isArray(connections) && connections.length > 0
          ? deepClone(connections)
          : isGeneric
          ? []
          : this._deriveConnectionsFallback(this.vhal.wiring);
      this.issues = Array.isArray(issues) ? deepClone(issues) : [];

      if (isGeneric) {
        if (!this.profile && !resetHistory) {
          // Empty-table Studio mode: keep placed materials/visual objects/drafts
          this._notify("sync");
          return;
        }
        this.scene = createEmptyScene();
        this.sceneCorrupt = null;
        if (resetHistory) this.clearHistory();
        this._notify("sync");
        return;
      }

      if (parseSceneFromFiles) {
        this.sceneCorrupt = null;
        this.sceneOverwriteConfirmed = false;
        const rawScene = this.files.get("scene.json");
        if (typeof rawScene === "string" && rawScene.trim() !== "") {
          let parsed = null;
          let localErr = null;
          try {
            parsed = JSON.parse(rawScene);
            const sv = Number(parsed?.schema_version);
            if (!parsed || typeof parsed !== "object") {
              localErr = "scene.json không phải object JSON hợp lệ";
            } else if (sv !== 1 && sv !== 2 && sv !== 3) {
              localErr =
                sv > 3
                  ? "scene.json được tạo bằng phiên bản mới hơn"
                  : `schema_version không hợp lệ (${parsed.schema_version})`;
            } else if (!Array.isArray(parsed.instances)) {
              localErr = "scene.json thiếu mảng instances";
            } else if (parsed.objects !== undefined && !Array.isArray(parsed.objects)) {
              localErr = "scene.json: objects phải là mảng";
            } else if (sv >= 2) {
              const idSet = new Set();
              const objIds = new Set();
              const objById = new Map();
              const instById = new Map();
              for (const inst of parsed.instances) {
                if (!inst || typeof inst !== "object" || !inst.id) {
                  localErr = "scene.json: instance thiếu id";
                  break;
                }
                if (idSet.has(inst.id)) {
                  localErr = `scene.json: trùng id '${inst.id}'`;
                  break;
                }
                idSet.add(inst.id);
                instById.set(inst.id, inst);
              }
              if (!localErr && (parsed.objects || []).length > MAX_OBJECTS) {
                localErr = `scene.json: quá ${MAX_OBJECTS} vật thể`;
              }
              if (!localErr) {
                for (const obj of parsed.objects || []) {
                  if (!obj || typeof obj !== "object" || !obj.id) {
                    localErr = "scene.json: object thiếu id";
                    break;
                  }
                  const hasModel = typeof obj.model === "string" && obj.model.trim() !== "";
                  const hasPrim = Boolean(obj.prim && typeof obj.prim === "object");
                  if (sv === 2 && !hasModel) {
                    localErr = "scene.json: object thiếu model";
                    break;
                  }
                  if (sv >= 3) {
                    if (hasModel === hasPrim) {
                      localErr = `scene.json: object '${obj.id}' phải có đúng một trong hai: model hoặc prim`;
                      break;
                    }
                    if (hasPrim) {
                      const pErr = validatePrimObject(obj.prim);
                      if (pErr) {
                        localErr = `scene.json (${obj.id}): ${pErr}`;
                        break;
                      }
                    }
                    if (obj.tilt !== undefined && !Number.isFinite(Number(obj.tilt))) {
                      localErr = `scene.json (${obj.id}): tilt phải là số`;
                      break;
                    }
                  }
                  if (idSet.has(obj.id)) {
                    localErr = `scene.json: trùng id '${obj.id}' giữa objects và instances`;
                    break;
                  }
                  idSet.add(obj.id);
                  objIds.add(obj.id);
                  objById.set(obj.id, obj);
                }
              }
              if (!localErr) {
                const usedMounts = new Set();
                const checkAttach = (att, label, itemKind) => {
                  if (!att) return null;
                  if (typeof att !== "object") return `scene.json: attach của ${label} không hợp lệ`;
                  if (att.mount !== undefined && att.at !== undefined) {
                    return `scene.json: ${label} không được có cả mount lẫn at`;
                  }
                  if (att.mount === "horn") {
                    if (sv < 3) return `scene.json: attach horn yêu cầu schema_version 3`;
                    if (itemKind !== "object") return `scene.json: chỉ vật thể mới được gắn vào horn`;
                    const sInst = att.inst ? instById.get(att.inst) : null;
                    if (!sInst || sInst.type !== "servo") {
                      return `scene.json: attach horn của ${label} trỏ tới servo không hợp lệ (${att.inst})`;
                    }
                    return null;
                  }
                  if (att.at !== undefined) {
                    if (sv < 3) return `scene.json: attach bề mặt yêu cầu schema_version 3`;
                    if (!att.object || !objIds.has(att.object)) {
                      return `scene.json: ${label} gắn bề mặt vào object không tồn tại`;
                    }
                    if (!Array.isArray(att.at) || att.at.length !== 3 || !att.at.every((v) => Number.isFinite(Number(v)))) {
                      return `scene.json: ${label} có at không phải 3 số`;
                    }
                    if (!Array.isArray(att.normal) || att.normal.length !== 3 || !att.normal.every((v) => Number.isFinite(Number(v)))) {
                      return `scene.json: ${label} có normal không phải 3 số`;
                    }
                    const nLen = Math.hypot(Number(att.normal[0]), Number(att.normal[1]), Number(att.normal[2]));
                    if (Math.abs(nLen - 1) > 0.01) {
                      return `scene.json: ${label} có normal độ dài ${nLen.toFixed(3)} không bằng 1 ± 0.01`;
                    }
                    if (att.spin !== undefined && !Number.isFinite(Number(att.spin))) {
                      return `scene.json: ${label} có spin không phải số`;
                    }
                    return null;
                  }
                  if (!att.object || !objIds.has(att.object)) {
                    return `scene.json: ${label} gắn vào object không tồn tại`;
                  }
                  if (typeof att.mount !== "string" || !att.mount.startsWith("mount_")) {
                    return `scene.json: ${label} có mount không hợp lệ (${att.mount})`;
                  }
                  const mk = `${att.object}:${att.mount.toLowerCase()}`;
                  if (usedMounts.has(mk)) {
                    return `scene.json: trùng điểm gắn ${att.object}.${att.mount}`;
                  }
                  usedMounts.add(mk);
                  return null;
                };
                localErr = checkAttach(parsed.board?.attach, "board", "board");
                if (!localErr) {
                  for (const inst of parsed.instances) {
                    localErr = checkAttach(inst.attach, `instance ${inst.id}`, "inst");
                    if (localErr) break;
                  }
                }
                if (!localErr && sv >= 3) {
                  for (const obj of parsed.objects || []) {
                    localErr = checkAttach(obj.attach, `object ${obj.id}`, "object");
                    if (localErr) break;
                  }
                }
              }
              // Check cycle & max depth 8 (§19.3 & §19.4)
              if (!localErr && sv >= 3) {
                const parentOf = (key) => {
                  if (key === "board") {
                    const a = parsed.board?.attach;
                    return a?.object ? `obj:${a.object}` : null;
                  }
                  if (key.startsWith("inst:")) {
                    const a = instById.get(key.slice(5))?.attach;
                    return a?.object ? `obj:${a.object}` : null;
                  }
                  if (key.startsWith("obj:")) {
                    const a = objById.get(key.slice(4))?.attach;
                    if (!a) return null;
                    if (a.inst && a.mount === "horn") return `inst:${a.inst}`;
                    if (a.object) return `obj:${a.object}`;
                  }
                  return null;
                };
                const allKeys = [
                  "board",
                  ...parsed.instances.map((i) => `inst:${i.id}`),
                  ...(parsed.objects || []).map((o) => `obj:${o.id}`),
                ];
                for (const startKey of allKeys) {
                  const seen = new Set([startKey]);
                  let cur = parentOf(startKey);
                  let depth = 0;
                  while (cur) {
                    if (seen.has(cur)) {
                      localErr = `scene.json: phát hiện vòng gắn tại '${startKey}'`;
                      break;
                    }
                    seen.add(cur);
                    depth += 1;
                    if (depth > MAX_ATTACH_DEPTH) {
                      localErr = `scene.json: độ sâu gắn vượt quá ${MAX_ATTACH_DEPTH} tầng`;
                      break;
                    }
                    cur = parentOf(cur);
                  }
                  if (localErr) break;
                }
              }
              if (!localErr) {
                for (const obj of parsed.objects || []) {
                  if (obj.anim === undefined) continue;
                  if (!obj.anim || typeof obj.anim !== "object") {
                    localErr = `scene.json: anim của ${obj.id} không hợp lệ`;
                    break;
                  }
                  for (const [piv, cfg] of Object.entries(obj.anim)) {
                    if (!piv.startsWith("pivot_")) {
                      localErr = `scene.json: khóa anim '${piv}' không bắt đầu bằng pivot_`;
                      break;
                    }
                    const flw = cfg?.follow;
                    const sInst = flw?.inst ? instById.get(flw.inst) : null;
                    if (!sInst || sInst.type !== "servo") {
                      localErr = `scene.json: anim '${piv}' trỏ tới servo không hợp lệ (${flw?.inst})`;
                      break;
                    }
                    if (!isValidAnimMap(flw?.map)) {
                      localErr = `scene.json: map của anim '${piv}' phải có ít nhất 2 điểm tăng dần theo µs`;
                      break;
                    }
                  }
                  if (localErr) break;
                }
              }
            }
          } catch (e) {
            localErr = `scene.json lỗi cú pháp JSON: ${e.message}`;
          }

          // While runtime check_scene v2/v3 lands in parallel, ignore old-runtime "phiên bản mới hơn" rejection for valid v2/v3
          const isOldRuntimeNewVerWarning =
            (parsed?.schema_version === 2 || parsed?.schema_version === 3) &&
            !localErr &&
            sceneReport?.ok === false &&
            Array.isArray(sceneReport.warnings) &&
            sceneReport.warnings.length > 0 &&
            sceneReport.warnings.every((w) => /phiên bản mới hơn|schema_version/i.test(String(w)));
          const serverBad = sceneReport && sceneReport.ok === false && !isOldRuntimeNewVerWarning;
          if (localErr || serverBad) {
            const warns = [];
            if (localErr) warns.push(localErr);
            if (Array.isArray(sceneReport?.warnings)) {
              for (const w of sceneReport.warnings) {
                if (!warns.includes(w)) warns.push(w);
              }
            }
            if (warns.length === 0) warns.push("scene.json không hợp lệ");
            this.sceneCorrupt = { warnings: warns, rawText: rawScene };
            this.scene = createEmptyScene();
          } else {
            const sv = parsed.schema_version === 3 ? 3 : parsed.schema_version === 2 ? 2 : 1;
            const boardEntry =
              parsed.board && typeof parsed.board === "object"
                ? {
                    pos: Array.isArray(parsed.board.pos)
                      ? cleanPosArray(parsed.board.pos, sv >= 2)
                      : [0, 0],
                    rot: Number(parsed.board.rot) || 0,
                    ...(parsed.board.attach && serializeAttachObj(parsed.board.attach, sv >= 3)
                      ? { attach: serializeAttachObj(parsed.board.attach, sv >= 3) }
                      : {}),
                  }
                : { pos: [0, 0], rot: 0 };

            this.scene = {
              schema_version: sv,
              board: boardEntry,
              objects: Array.isArray(parsed.objects)
                ? parsed.objects.map((o, idx) => {
                    const outObj = {
                      id: String(o.id || genShortId(null, "o")),
                      ...(o.prim ? { prim: cleanPrimObject(o.prim) } : { model: String(o.model || "") }),
                      name: String(o.name || o.model || o.prim?.label || o.prim?.ref || `Vật thể ${idx + 1}`).slice(0, 40),
                      pos: Array.isArray(o.pos) ? cleanPosArray(o.pos, true) : [0, 0],
                      rot: Number(o.rot) || 0,
                    };
                    if (sv >= 3 && Number(o.tilt)) outObj.tilt = cleanRotDeg(o.tilt);
                    if (sv >= 3 && o.attach) {
                      const sa = serializeAttachObj(o.attach, true);
                      if (sa) outObj.attach = sa;
                    }
                    if (o.anim && typeof o.anim === "object" && Object.keys(o.anim).length > 0) {
                      outObj.anim = deepClone(o.anim);
                    }
                    return outObj;
                  })
                : [],
              instances: parsed.instances.map((inst, idx) => ({
                id: String(inst.id || genShortId(null)),
                type: String(inst.type || ""),
                name: String(inst.name || inst.type || `Part ${idx + 1}`).slice(0, 40),
                slot: inst.slot ?? null,
                ...(inst.slot == null && inst.draft && typeof inst.draft === "object" ? { draft: deepClone(inst.draft) } : {}),
                pos: Array.isArray(inst.pos)
                  ? inst.pos.length >= 3 && Number.isFinite(Number(inst.pos[2]))
                    ? [Number(inst.pos[0]) || 0, Number(inst.pos[1]) || 0, Number(inst.pos[2])]
                    : [Number(inst.pos[0]) || 0, Number(inst.pos[1]) || 0]
                  : autoPositionForIndex(idx),
                rot: Number(inst.rot) || 0,
                ...(inst.attach && serializeAttachObj(inst.attach, sv >= 3)
                  ? { attach: serializeAttachObj(inst.attach, sv >= 3) }
                  : {}),
              })),
              wires: Array.isArray(parsed.wires) ? deepClone(parsed.wires) : [],
              links: Array.isArray(parsed.links)
                ? parsed.links
                    .filter((s) => s && s.id)
                    .map((s) => {
                      const out = { id: String(s.id) };
                      if (s.color) out.color = String(s.color);
                      if (Array.isArray(s.via) && s.via.length > 0) {
                        out.via = s.via.map((pt) => [Math.round(Number(pt[0]) || 0), Math.round(Number(pt[1]) || 0)]);
                      }
                      return out;
                    })
                : [],
              view: parsed.view && typeof parsed.view === "object" ? deepClone(parsed.view) : {},
            };
          }
        } else {
          this.scene = createEmptyScene();
        }
      } else if (sceneReport && sceneReport.ok === false && this.files.has("scene.json") && !this.sceneOverwriteConfirmed) {
        const isOldRuntimeNewVerWarning =
          (this.hasSceneV2Features() || this.hasSceneV3Features()) &&
          Array.isArray(sceneReport.warnings) &&
          sceneReport.warnings.length > 0 &&
          sceneReport.warnings.every((w) => /phiên bản mới hơn|schema_version/i.test(String(w)));
        if (!isOldRuntimeNewVerWarning) {
          this.sceneCorrupt = {
            warnings: Array.isArray(sceneReport.warnings) && sceneReport.warnings.length > 0
              ? [...sceneReport.warnings]
              : ["scene.json không hợp lệ"],
            rawText: this.files.get("scene.json") || "",
          };
        }
      }

      // Reconcile scene.instances with active slots per §16.4
      const activeSlots = this._extractActiveSlots(this.vhal.wiring, this.connections);
      const activeSlotSet = new Set(activeSlots);
      const usedIds = this._allUsedIds();
      const slotToInst = new Map();

      // 1. Demote instances whose slot disappeared to slot: null (keep on workbench as "chưa nối")
      for (const inst of this.scene.instances) {
        if (inst.slot !== null && inst.slot !== undefined) {
          if (!activeSlotSet.has(inst.slot) || slotToInst.has(inst.slot)) {
            inst.slot = null;
            if (!inst.draft) inst.draft = {};
          } else {
            slotToInst.set(inst.slot, inst);
          }
        }
      }

      // 2. Auto-create instances for any active slot without an instance
      for (const slot of activeSlots) {
        if (slotToInst.has(slot)) continue;
        if (slot === "ws2812" && this.isOnboardWs2812Wiring(this.vhal.wiring, this.profile)) continue;
        const part = this.getPartDefForSlot(slot);
        if (!part) continue;
        const id = genShortId(usedIds);
        usedIds.add(id);
        const parsed = parseSlot(slot);
        const defaultName =
          part.shape === "list" && parsed?.index !== null
            ? `${part.name} ${parsed.index + 1}`
            : part.name;
        const inst = {
          id,
          type: part.type,
          name: defaultName.slice(0, 40),
          slot,
          pos: autoPositionForIndex(this.scene.instances.length),
          rot: 0,
        };
        this.scene.instances.push(inst);
        slotToInst.set(slot, inst);
      }

      if (resetHistory) this.clearHistory();
      this._notify("sync");
    }

    /**
     * Phase G1 (§23.2–23.4): Reconcile multi-board project (`system.json` + per-node analyses + schema 4 `scene.json`).
     */
    syncFromSystemExternal({
      systemInfo,
      nodesData = {},
      files,
      boardsCatalog = null,
      sceneReport = null,
      resetHistory = false,
      parseSceneFromFiles = false,
    }) {
      if (Array.isArray(boardsCatalog) && boardsCatalog.length > 0) {
        this.boardsCatalog = boardsCatalog;
      }
      if (files instanceof Map) this.files = files;

      const rawSystem = this.files.get("system.json");
      this.systemCorrupt = null;
      this.systemOverwriteConfirmed = false;
      this.systemReport = systemInfo && typeof systemInfo === "object" ? deepClone(systemInfo) : null;
      if (systemInfo && typeof systemInfo === "object" && systemInfo.electrical) {
        this._storeElectricalNormalized(systemInfo.electrical);
      } else if (resetHistory) {
        this.electricalReport = null;
      }

      // Build canonical system.nodes & links from systemInfo (or parsed rawSystem fallback)
      let rawNodes = Array.isArray(systemInfo?.nodes) ? systemInfo.nodes : [];
      let rawLinks = Array.isArray(systemInfo?.links) ? deepClone(systemInfo.links) : [];
      let parsedRawSystem = null;
      if (typeof rawSystem === "string" && rawSystem.trim()) {
        try {
          parsedRawSystem = JSON.parse(rawSystem);
        } catch (_e) {
          parsedRawSystem = null;
        }
      }
      if (rawNodes.length === 0 && Array.isArray(parsedRawSystem?.nodes)) {
        rawNodes = parsedRawSystem.nodes;
      }
      if (rawLinks.length === 0 && Array.isArray(parsedRawSystem?.links)) {
        rawLinks = deepClone(parsedRawSystem.links);
      }

      // Only mark systemCorrupt when system.json itself fails structural parsing (no valid nodes);
      // normal G2 link errors (e.g. GND->5V) stay in systemReport.errors so user can edit/delete links!
      if (systemInfo && systemInfo.ok === false && (rawNodes.length === 0 || (typeof rawSystem === "string" && !parsedRawSystem))) {
        this.systemCorrupt = {
          warnings: Array.isArray(systemInfo.errors) && systemInfo.errors.length > 0
            ? [...systemInfo.errors]
            : ["system.json không hợp lệ"],
          rawText: typeof rawSystem === "string" ? rawSystem : "",
        };
      }
      if (rawNodes.length === 0) {
        // Fallback: no valid system nodes -> keep empty
        this._notify("sync");
        return;
      }

      const cleanLinks = rawLinks
        .filter((l) => l && l.id && l.a?.node && l.a?.pin && l.b?.node && l.b?.pin)
        .map((l) => ({
          id: String(l.id),
          a: {
            node: String(l.a.node),
            ...(l.a.part ? { part: String(l.a.part) } : {}),
            pin: String(l.a.pin),
          },
          b: {
            node: String(l.b.node),
            ...(l.b.part ? { part: String(l.b.part) } : {}),
            pin: String(l.b.pin),
          },
        }));

      this.system = {
        schema_version: 1,
        nodes: rawNodes.map((n) => ({
          id: String(n.id),
          name: String(n.name || n.id).slice(0, 40),
          dir: String(n.dir || ""),
        })),
        links: cleanLinks,
        ...(parsedRawSystem && typeof parsedRawSystem.wifi === "object" && parsedRawSystem.wifi !== null
          ? { wifi: deepClone(parsedRawSystem.wifi) }
          : {}),
      };

      const validNodeIds = new Set(this.system.nodes.map((n) => n.id));
      this.nodeStates.clear();

      for (const n of this.system.nodes) {
        const nd = nodesData?.[n.id] || {};
        const analysis = nd.analysis || null;
        const plan = nd.plan || null;
        const vhalPath = n.dir ? `${n.dir}/vhal.json` : "vhal.json";
        let vhalFileDoc = null;
        if (this.files.has(vhalPath)) {
          try {
            vhalFileDoc = JSON.parse(this.files.get(vhalPath) || "{}");
          } catch (_e) {}
        }
        const sysNodeInfo = Array.isArray(systemInfo?.nodes)
          ? systemInfo.nodes.find((sn) => sn.id === n.id)
          : null;
        const bId =
          analysis?.board ||
          sysNodeInfo?.board ||
          vhalFileDoc?.board ||
          this.boardsCatalog[0]?.id ||
          "generic";
        const prof = this.getBoardProfile(bId);
        let effWiring = null;
        if (plan?.wiring && typeof plan.wiring === "object") {
          effWiring = plan.wiring;
        } else if (vhalFileDoc && typeof vhalFileDoc.wiring === "object" && vhalFileDoc.wiring !== null) {
          effWiring = vhalFileDoc.wiring;
        } else if (analysis?.config?.wiring && typeof analysis.config.wiring === "object") {
          effWiring = analysis.config.wiring;
        } else {
          effWiring = prof?.wiring || {};
        }
        const rawNodePower =
          (vhalFileDoc?.power && typeof vhalFileDoc.power === "object" ? vhalFileDoc.power : null) ||
          (analysis?.config?.power && typeof analysis.config.power === "object" ? analysis.config.power : null);
        const vhalObj = {
          board: prof?.id || bId,
          wiring: normalizeIncomingWiring(deepClone(effWiring || {})),
          ...(rawNodePower && rawNodePower.source && rawNodePower.source !== "usb" ? { power: deepClone(rawNodePower) } : {}),
        };
        const isGeneric = !prof || !Array.isArray(prof.pins) || prof.pins.length === 0;
        const rawConns = analysis?.connections || plan?.connections || null;
        const conns =
          Array.isArray(rawConns) && rawConns.length > 0
            ? deepClone(rawConns)
            : isGeneric
            ? []
            : this._deriveConnectionsFallback(vhalObj.wiring, prof);
        const issues = Array.isArray(analysis?.issues) ? deepClone(analysis.issues) : [];
        this.nodeStates.set(n.id, {
          id: n.id,
          name: n.name || n.id,
          dir: n.dir || "",
          boardId: prof?.id || bId,
          profile: prof,
          vhal: vhalObj,
          connections: conns,
          issues,
        });
      }

      if (!this.activeNodeId || !validNodeIds.has(this.activeNodeId)) {
        this.activeNodeId = this.system.nodes[0].id;
      }

      // Parse schema 4 scene.json when requested
      if (parseSceneFromFiles) {
        this.sceneCorrupt = null;
        this.sceneOverwriteConfirmed = false;
        const rawScene = this.files.get("scene.json");
        if (typeof rawScene === "string" && rawScene.trim() !== "") {
          let parsed = null;
          let localErr = null;
          try {
            parsed = JSON.parse(rawScene);
            const sv = Number(parsed?.schema_version);
            if (!parsed || typeof parsed !== "object") {
              localErr = "scene.json không phải object JSON hợp lệ";
            } else if (sv !== 4 && sv !== 1 && sv !== 2 && sv !== 3) {
              localErr = sv > 4 ? "scene.json được tạo bằng phiên bản mới hơn" : `schema_version không hợp lệ (${parsed.schema_version})`;
            } else if (!Array.isArray(parsed.instances)) {
              localErr = "scene.json thiếu mảng instances";
            } else if (sv === 4) {
              if (parsed.board !== undefined) {
                localErr = "scene.json v4 không được có cả board lẫn boards";
              } else if (!Array.isArray(parsed.boards)) {
                localErr = "scene.json v4 thiếu mảng boards";
              } else {
                const seenB = new Set();
                for (const b of parsed.boards) {
                  if (!b || typeof b !== "object" || !b.node || !validNodeIds.has(b.node)) {
                    localErr = `scene.json v4: board node '${b?.node}' không tồn tại trong system.json`;
                    break;
                  }
                  if (seenB.has(b.node)) {
                    localErr = `scene.json v4: trùng node '${b.node}' trong boards`;
                    break;
                  }
                  seenB.add(b.node);
                }
              }
              if (!localErr) {
                const seenSlotPerNode = new Set();
                for (const inst of parsed.instances) {
                  if (inst.node && !validNodeIds.has(inst.node)) {
                    localErr = `scene.json v4: instance '${inst.id}' trỏ tới node '${inst.node}' không tồn tại`;
                    break;
                  }
                  if (inst.slot != null) {
                    const nid = inst.node || this.system.nodes[0].id;
                    const sk = `${nid}:${inst.slot}`;
                    if (seenSlotPerNode.has(sk)) {
                      localErr = `scene.json v4: trùng slot '${inst.slot}' trên node '${nid}'`;
                      break;
                    }
                    seenSlotPerNode.add(sk);
                  }
                }
              }
            }
          } catch (e) {
            localErr = `scene.json lỗi cú pháp JSON: ${e.message}`;
          }

          const serverBad = sceneReport && sceneReport.ok === false;
          if (localErr || serverBad) {
            const warns = [];
            if (localErr) warns.push(localErr);
            if (Array.isArray(sceneReport?.warnings)) {
              for (const w of sceneReport.warnings) if (!warns.includes(w)) warns.push(w);
            }
            if (warns.length === 0) warns.push("scene.json không hợp lệ");
            this.sceneCorrupt = { warnings: warns, rawText: rawScene };
            this.scene = createEmptyScene();
            this.scene.schema_version = 4;
            this.scene.boards = this.system.nodes.map((n, idx) => ({
              node: n.id,
              pos: [idx === 0 ? -90 : idx * 180 - 90, 0],
              rot: 0,
            }));
          } else {
            const sv = Number(parsed.schema_version) || 4;
            let boardsArr;
            if (sv === 4 && Array.isArray(parsed.boards)) {
              boardsArr = this.system.nodes.map((n, idx) => {
                const found = parsed.boards.find((b) => b.node === n.id);
                if (found) {
                  return {
                    node: n.id,
                    pos: Array.isArray(found.pos) ? cleanPosArray(found.pos, true) : [idx * 160, 0],
                    rot: Number(found.rot) || 0,
                    ...(found.attach && serializeAttachObj(found.attach, true)
                      ? { attach: serializeAttachObj(found.attach, true) }
                      : {}),
                  };
                }
                return { node: n.id, pos: [idx * 160, 0], rot: 0 };
              });
            } else {
              const firstPos = Array.isArray(parsed.board?.pos) ? cleanPosArray(parsed.board.pos, true) : [-90, 0];
              boardsArr = this.system.nodes.map((n, idx) => ({
                node: n.id,
                pos: idx === 0 ? firstPos : [firstPos[0] + idx * 180, firstPos[1] || 0],
                rot: idx === 0 ? Number(parsed.board?.rot) || 0 : 0,
              }));
            }

            this.scene = {
              schema_version: 4,
              board: boardsArr[0] || { pos: [0, 0], rot: 0 },
              boards: boardsArr,
              objects: Array.isArray(parsed.objects)
                ? parsed.objects.map((o, idx) => {
                    const outObj = {
                      id: String(o.id || genShortId(null, "o")),
                      ...(o.prim ? { prim: cleanPrimObject(o.prim) } : { model: String(o.model || "") }),
                      name: String(o.name || o.model || o.prim?.label || o.prim?.ref || `Vật thể ${idx + 1}`).slice(0, 40),
                      pos: Array.isArray(o.pos) ? cleanPosArray(o.pos, true) : [0, 0],
                      rot: Number(o.rot) || 0,
                    };
                    if (Number(o.tilt)) outObj.tilt = cleanRotDeg(o.tilt);
                    if (o.attach) {
                      const sa = serializeAttachObj(o.attach, true);
                      if (sa) outObj.attach = sa;
                    }
                    if (o.anim && typeof o.anim === "object" && Object.keys(o.anim).length > 0) {
                      outObj.anim = deepClone(o.anim);
                    }
                    return outObj;
                  })
                : [],
              instances: parsed.instances.map((inst, idx) => ({
                id: String(inst.id || genShortId(null)),
                type: String(inst.type || ""),
                name: String(inst.name || inst.type || `Part ${idx + 1}`).slice(0, 40),
                ...(inst.node ? { node: String(inst.node) } : {}),
                slot: inst.slot ?? null,
                ...(inst.slot == null && inst.draft && typeof inst.draft === "object" ? { draft: deepClone(inst.draft) } : {}),
                pos: Array.isArray(inst.pos)
                  ? inst.pos.length >= 3 && Number.isFinite(Number(inst.pos[2]))
                    ? [Number(inst.pos[0]) || 0, Number(inst.pos[1]) || 0, Number(inst.pos[2])]
                    : [Number(inst.pos[0]) || 0, Number(inst.pos[1]) || 0]
                  : autoPositionForIndex(idx),
                rot: Number(inst.rot) || 0,
                ...(inst.attach && serializeAttachObj(inst.attach, true)
                  ? { attach: serializeAttachObj(inst.attach, true) }
                  : {}),
              })),
              wires: Array.isArray(parsed.wires) ? deepClone(parsed.wires) : [],
              links: Array.isArray(parsed.links)
                ? parsed.links
                    .filter((s) => s && s.id)
                    .map((s) => {
                      const out = { id: String(s.id) };
                      if (s.color) out.color = String(s.color);
                      if (Array.isArray(s.via) && s.via.length > 0) {
                        out.via = s.via.map((pt) => [Math.round(Number(pt[0]) || 0), Math.round(Number(pt[1]) || 0)]);
                      }
                      return out;
                    })
                : [],
              view: parsed.view && typeof parsed.view === "object" ? deepClone(parsed.view) : {},
            };
          }
        } else {
          this.scene = createEmptyScene();
          this.scene.schema_version = 4;
          this.scene.boards = this.system.nodes.map((n, idx) => ({
            node: n.id,
            pos: [idx === 0 ? -90 : idx * 180 - 90, 0],
            rot: 0,
          }));
        }
      }

      // Ensure every node has a board entry in scene.boards
      if (!Array.isArray(this.scene.boards)) this.scene.boards = [];
      this.scene.boards = this.scene.boards.filter((b) => validNodeIds.has(b.node));
      for (let idx = 0; idx < this.system.nodes.length; idx++) {
        const n = this.system.nodes[idx];
        if (!this.scene.boards.some((b) => b.node === n.id)) {
          this.scene.boards.push({ node: n.id, pos: [idx * 180 - 90, 0], rot: 0 });
        }
      }

      // Reconcile slots PER NODE (§23.4)
      const usedIds = this._allUsedIds();
      const activeByNode = new Map();
      for (const n of this.system.nodes) {
        const ns = this.nodeStates.get(n.id);
        const slots = this._extractActiveSlots(ns?.vhal?.wiring, ns?.connections);
        activeByNode.set(n.id, new Set(slots));
      }

      const slotKeyToInst = new Map();
      for (const inst of this.scene.instances) {
        if (inst.slot !== null && inst.slot !== undefined) {
          const nid = inst.node && validNodeIds.has(inst.node) ? inst.node : this.system.nodes[0].id;
          inst.node = nid;
          const activeSet = activeByNode.get(nid);
          const sk = `${nid}:${inst.slot}`;
          if (!activeSet || !activeSet.has(inst.slot) || slotKeyToInst.has(sk)) {
            inst.slot = null;
            if (!inst.draft) inst.draft = {};
          } else {
            slotKeyToInst.set(sk, inst);
          }
        }
      }

      for (const n of this.system.nodes) {
        const ns = this.nodeStates.get(n.id);
        const bEntry = this.scene.boards.find((b) => b.node === n.id);
        const bx = Number(bEntry?.pos?.[0]) || 0;
        const by = Number(bEntry?.pos?.[1]) || 0;
        const activeSlots = this._extractActiveSlots(ns?.vhal?.wiring, ns?.connections);
        let nodePartIdx = 0;
        for (const slot of activeSlots) {
          const sk = `${n.id}:${slot}`;
          if (slotKeyToInst.has(sk)) continue;
          if (slot === "ws2812" && this.isOnboardWs2812Wiring(ns?.vhal?.wiring, ns?.profile)) continue;
          const part = this.getPartDefForSlot(slot);
          if (!part) continue;
          const id = genShortId(usedIds);
          usedIds.add(id);
          const parsedSlot = parseSlot(slot);
          const defaultName =
            part.shape === "list" && parsedSlot?.index !== null
              ? `${part.name} ${parsedSlot.index + 1}`
              : part.name;
          const relPos = autoPositionForIndex(nodePartIdx++);
          const inst = {
            id,
            type: part.type,
            name: defaultName.slice(0, 40),
            node: n.id,
            slot,
            pos: [Math.round(bx + relPos[0] * 0.7), Math.round(by + relPos[1] * 0.8)],
            rot: 0,
          };
          this.scene.instances.push(inst);
          slotKeyToInst.set(sk, inst);
        }
      }

      this._syncActiveNodeMirror();
      if (resetHistory) this.clearHistory();
      this._notify("sync");
    }

    /**
     * Phase F7 (§22.4): Replace active simulated board while keeping all placed parts, objects,
     * and wires. Pins present on the new board stay valid; pins missing on the new board are
     * immediately flagged as errors (red) until the user rewires them.
     */
    replaceBoardProfile(nextBoardId, nextProfile, nodeId = null) {
      if (!nextBoardId || !nextProfile) return false;
      const validPins = new Set(
        Array.isArray(nextProfile.pins) ? nextProfile.pins.map((p) => normPin(p.name)) : []
      );
      const targetNid = this.isMultiMode() ? nodeId || this.getActiveNodeId() : "main";
      return this._commitCommand(
        `Đổi board → ${nextProfile.name || nextBoardId}`,
        () => {
          if (this.isMultiMode()) {
            const ns = this.nodeStates.get(targetNid);
            if (!ns) return false;
            const prevProf = ns.profile;
            const hasWsInst = this.scene.instances.some(
              (i) => i.type === "ws2812" && (i.node || this.getFirstNodeId()) === targetNid
            );
            if (!hasWsInst && this.isOnboardWs2812Wiring(ns.vhal?.wiring, prevProf)) {
              delete ns.vhal.wiring.ws2812;
            }
            ns.boardId = nextBoardId;
            ns.profile = nextProfile;
            ns.vhal.board = nextProfile.id || nextBoardId;
            if (!ns.vhal.wiring || typeof ns.vhal.wiring !== "object") ns.vhal.wiring = {};
            if (!hasWsInst && ns.vhal.wiring.ws2812 === undefined) {
              const nextOnboardWs = this.getOnboardWs2812Spec(nextProfile);
              if (nextOnboardWs && nextOnboardWs.pin) {
                ns.vhal.wiring.ws2812 = { pin: nextOnboardWs.pin, count: 1 };
              }
            }
            const conns = this._deriveConnectionsFallback(ns.vhal.wiring, nextProfile);
            ns.connections = conns;
            const issues = [];
            for (const c of conns) {
              if (c.pin && !parseExtPinName(c.pin) && validPins.size > 0 && !validPins.has(normPin(c.pin))) {
                issues.push({
                  level: "error",
                  slot: c.slot,
                  role: c.role,
                  pin: c.pin,
                  message: `Chân ${c.pin} không tồn tại trên board ${nextProfile.name || nextBoardId}`,
                });
              }
            }
            ns.issues = issues;
            this._syncActiveNodeMirror();
          } else {
            const prevProf = this.profile;
            const hasWsInst = this.scene.instances.some((i) => i.type === "ws2812");
            if (!hasWsInst && this.isOnboardWs2812Wiring(this.vhal?.wiring, prevProf)) {
              delete this.vhal.wiring.ws2812;
            }
            this.boardId = nextBoardId;
            this.profile = nextProfile;
            this.vhal.board = nextProfile.id || nextBoardId;
            if (!this.vhal.wiring || typeof this.vhal.wiring !== "object") {
              this.vhal.wiring = {};
            }
            if (!hasWsInst && this.vhal.wiring.ws2812 === undefined) {
              const nextOnboardWs = this.getOnboardWs2812Spec(nextProfile);
              if (nextOnboardWs && nextOnboardWs.pin) {
                this.vhal.wiring.ws2812 = { pin: nextOnboardWs.pin, count: 1 };
              }
            }
            const conns = this._deriveConnectionsFallback(this.vhal.wiring, nextProfile);
            this.connections = conns;
            const issues = [];
            for (const c of conns) {
              if (c.pin && !parseExtPinName(c.pin) && validPins.size > 0 && !validPins.has(normPin(c.pin))) {
                issues.push({
                  level: "error",
                  slot: c.slot,
                  role: c.role,
                  pin: c.pin,
                  message: `Chân ${c.pin} không tồn tại trên board ${nextProfile.name || nextBoardId}`,
                });
              }
            }
            this.issues = issues;
          }
        },
        { affectsVhal: true, affectsScene: true, targetNodeId: targetNid }
      );
    }

    /**
     * Phase G1 (§23.6): Add a 2nd–4th simulated board as a new node in ONE atomic Undo command.
     * Transitions 1-board -> 2-board (creating system.json, ${dir}/vhal.json, ${dir}/${starterFilename},
     * and schema 4 scene.json) atomically so Undo returns cleanly to 1-board with zero leftover files.
     */
    addBoardNode(boardId, profile, { pos = null, starterCode = "", starterFilename = "main.c", nodeName = null } = {}) {
      if (!boardId || !profile) return { ok: false, error: "Board không hợp lệ." };
      if (this.nodes().length >= 4) {
        return { ok: false, error: "Đã đủ 4 board" };
      }
      if (!this.isMultiMode() && !this.profile) {
        return { ok: false, error: "Chưa có board đầu tiên trên bàn." };
      }

      let createdNode = null;
      const ok = this._commitCommand(
        `Thêm board ${profile.name || boardId}`,
        () => {
          const wasSingle = !this.isMultiMode();
          if (wasSingle) {
            const firstProf = this.profile;
            const firstBoardId = firstProf?.id || this.boardId;
            const firstName = (firstProf?.name || "Board chính").slice(0, 40);
            const firstVhal = deepClone(this.vhal);
            const carriedWifi = firstVhal?.wifi && typeof firstVhal.wifi === "object" ? deepClone(firstVhal.wifi) : null;
            if (carriedWifi) delete firstVhal.wifi;
            this.system = {
              schema_version: 1,
              nodes: [{ id: "main", name: firstName, dir: "" }],
              links: [],
              ...(carriedWifi ? { wifi: carriedWifi } : {}),
            };
            this.nodeStates.clear();
            this.nodeStates.set("main", {
              id: "main",
              name: firstName,
              dir: "",
              boardId: firstBoardId,
              profile: firstProf,
              vhal: firstVhal,
              connections: deepClone(this.connections),
              issues: deepClone(this.issues),
            });
            const oldBoard = this.scene.board || { pos: [0, 0], rot: 0 };
            this.scene.boards = [
              {
                node: "main",
                pos: cleanPosArray(oldBoard.pos, true),
                rot: cleanRotDeg(oldBoard.rot),
                ...(oldBoard.attach ? { attach: deepClone(oldBoard.attach) } : {}),
              },
            ];
            for (const inst of this.scene.instances || []) {
              if (!inst.node && (inst.slot != null || (inst.draft && Object.keys(inst.draft).length > 0))) {
                inst.node = "main";
              }
            }
            // Ensure root vhal.json exists so main node explicitly declares its board
            if (!this.files.has("vhal.json")) {
              this.files.set("vhal.json", this.serializeVhalJson("main"));
            }
          }

          const newId = this._generateNodeId(boardId, profile);
          const newDir = newId;
          const newName = String(nodeName || profile.name || newId).trim().slice(0, 40);
          this.system.nodes.push({ id: newId, name: newName, dir: newDir });

          const newVhal = this._makeEmptyWiringForProfile(profile);
          this.nodeStates.set(newId, {
            id: newId,
            name: newName,
            dir: newDir,
            boardId: profile.id || boardId,
            profile,
            vhal: newVhal,
            connections: [],
            issues: [],
          });

          const bSz = profile.layout?.size || [70, 82.5];
          const bw = Number(bSz[0]) || 70;
          const bd = Number(bSz[1]) || 82.5;
          let placedPos = null;
          if (Array.isArray(pos) && pos.length >= 2) {
            const cand = cleanPosArray(pos, false);
            const hw = bw / 2;
            const hd = bd / 2;
            const gap = 10;
            const hitsExistingBoard = (this.scene.boards || []).some((bEntry) => {
              const ns = this.nodeStates.get(bEntry.node);
              const eSz = ns?.profile?.layout?.size || [70, 82.5];
              const ex = Number(bEntry?.pos?.[0]) || 0;
              const ey = Number(bEntry?.pos?.[1]) || 0;
              const ehw = (Number(eSz[0]) || 70) / 2;
              const ehd = (Number(eSz[1]) || 82.5) / 2;
              return Math.abs(cand[0] - ex) < hw + ehw + gap && Math.abs(cand[1] - ey) < hd + ehd + gap;
            });
            if (!hitsExistingBoard) placedPos = cand;
          }
          if (!placedPos) {
            placedPos = this.findFreeTablePos(bw, bd);
          }
          this.scene.boards.push({
            node: newId,
            pos: placedPos,
            rot: 0,
          });
          this.scene.schema_version = 4;

          // Write starter code & vhal.json for new node directory
          const cleanStarterFile = String(starterFilename || "main.c").replace(/^\/+/, "");
          this.files.set(`${newDir}/${cleanStarterFile}`, String(starterCode || ""));
          this.files.set(`${newDir}/vhal.json`, this.serializeVhalJson(newId));

          this.activeNodeId = newId;
          this.selectedBoard = true;
          this.selectedBoardNodeId = newId;
          this.selectedInstanceId = null;
          this.selectedObjectId = null;
          this._syncActiveNodeMirror();

          createdNode = {
            id: newId,
            name: newName,
            dir: newDir,
            board: profile.id || boardId,
            starterPath: `${newDir}/${cleanStarterFile}`,
          };
        },
        { affectsVhal: true, affectsScene: true, affectsSystem: true }
      );
      return ok && createdNode ? { ok: true, node: createdNode, error: null } : { ok: false, error: "Không thể thêm board." };
    }

    /**
     * Phase G1 (§23.6): Remove a node in multi-board mode.
     * Removing down to 1 board KEEPS system.json with 1 node (never moves files).
     */
    removeBoardNode(nodeId) {
      if (!this.isMultiMode() || !nodeId || !this.nodeStates.has(nodeId)) return false;
      if (this.system.nodes.length <= 1) return false;
      const targetNode = this.system.nodes.find((n) => n.id === nodeId);
      if (!targetNode) return false;

      return this._commitCommand(
        `Xóa board ${targetNode.name || nodeId}`,
        () => {
          const dir = targetNode.dir || "";
          this.system.nodes = this.system.nodes.filter((n) => n.id !== nodeId);
          this.nodeStates.delete(nodeId);
          if (Array.isArray(this.scene.boards)) {
            this.scene.boards = this.scene.boards.filter((b) => b.node !== nodeId);
          }
          // Remove instances belonging to the deleted node & their wires
          const removedInstIds = new Set();
          this.scene.instances = this.scene.instances.filter((inst) => {
            if (inst.node === nodeId) {
              removedInstIds.add(inst.id);
              return false;
            }
            return true;
          });
          if (removedInstIds.size > 0) {
            this.scene.wires = this.scene.wires.filter((w) => !removedInstIds.has(w.inst));
            if (this.selectedInstanceId && removedInstIds.has(this.selectedInstanceId)) {
              this.selectedInstanceId = null;
            }
          }
          // Prune any inter-board links touching the removed node (§24.2)
          if (Array.isArray(this.system.links)) {
            const removedLinkIds = new Set();
            this.system.links = this.system.links.filter((l) => {
              if (l?.a?.node === nodeId || l?.b?.node === nodeId) {
                removedLinkIds.add(l.id);
                return false;
              }
              return true;
            });
            if (removedLinkIds.size > 0 && Array.isArray(this.scene.links)) {
              this.scene.links = this.scene.links.filter((s) => !removedLinkIds.has(s.id));
            }
            if (this.selectedLinkId && removedLinkIds.has(this.selectedLinkId)) {
              this.selectedLinkId = null;
            }
          }
          // Delete files inside that node's dir (only if dir is non-empty)
          if (dir) {
            const prefix = `${dir}/`;
            for (const p of Array.from(this.files.keys())) {
              if (p.startsWith(prefix)) this.files.delete(p);
            }
          }
          if (this.activeNodeId === nodeId) {
            this.activeNodeId = this.system.nodes[0]?.id || "main";
          }
          if (this.selectedBoardNodeId === nodeId) {
            this.selectedBoard = false;
            this.selectedBoardNodeId = null;
          }
          this._syncActiveNodeMirror();
        },
        { affectsVhal: true, affectsScene: true, affectsSystem: true }
      );
    }

    renameNode(nodeId, newName) {
      const clean = String(newName || "").trim().slice(0, 40);
      if (!clean || !this.isMultiMode()) return false;
      const node = this.system.nodes.find((n) => n.id === nodeId);
      if (!node || node.name === clean) return false;
      return this._commitCommand(
        `Đổi tên board ${node.name || node.id} → ${clean}`,
        () => {
          const cur = this.system.nodes.find((n) => n.id === nodeId);
          if (!cur) return false;
          cur.name = clean;
          const ns = this.nodeStates.get(nodeId);
          if (ns) ns.name = clean;
        },
        { affectsVhal: false, affectsScene: false, affectsSystem: true }
      );
    }

    /**
     * Phase F7 (§22.4): Clear everything back to an empty Studio table (no board, no parts).
     */
    resetToEmptyTable() {
      this.boardId = "";
      this.profile = null;
      this.system = null;
      this.systemCorrupt = null;
      this.systemOverwriteConfirmed = false;
      this.systemReport = null;
      this.electricalReport = null;
      this.linkStatusById.clear();
      this.nodeStates.clear();
      this.activeNodeId = "main";
      this.selectedBoardNodeId = null;
      this.selectedLinkId = null;
      this.vhal = { board: "", wiring: {} };
      this.scene = createEmptyScene();
      this.connections = [];
      this.issues = [];
      this.selectedInstanceId = null;
      this.selectedObjectId = null;
      this.selectedBoard = false;
      this.sceneCorrupt = null;
      this.clearHistory();
      this._notify("sync");
    }

    confirmOverwriteCorruptScene() {
      this.sceneCorrupt = null;
      this.sceneOverwriteConfirmed = true;
      this._writeFiles({ writeVhal: false, writeScene: true });
      this._notify("scene-confirmed");
    }

    confirmOverwriteCorruptSystem() {
      this.systemCorrupt = null;
      this.systemOverwriteConfirmed = true;
      this._writeFiles({ writeVhal: false, writeScene: false, writeSystem: true });
      this._notify("system-confirmed");
    }

    /* ---------- Command Pattern (Undo / Redo) ---------- */
    _snapshot(includeFiles = false) {
      const snap = {
        boardId: this.boardId,
        vhal: deepClone(this.vhal),
        scene: deepClone(this.scene),
        selectedInstanceId: this.selectedInstanceId,
        selectedObjectId: this.selectedObjectId,
        selectedBoard: this.selectedBoard,
        selectedBoardNodeId: this.selectedBoardNodeId,
        selectedLinkId: this.selectedLinkId,
        system: deepClone(this.system),
        activeNodeId: this.activeNodeId,
        nodeStates: this.isMultiMode()
          ? Array.from(this.nodeStates.entries()).map(([id, ns]) => ({
              id,
              name: ns.name,
              dir: ns.dir,
              boardId: ns.boardId,
              vhal: deepClone(ns.vhal),
              connections: deepClone(ns.connections),
              issues: deepClone(ns.issues),
            }))
          : null,
      };
      if (includeFiles) {
        snap.filesEntries = Array.from(this.files.entries());
      }
      return snap;
    }

    _restoreSnapshot(snap) {
      const curView = this.scene?.view && typeof this.scene.view === "object" ? deepClone(this.scene.view) : {};
      this.system = deepClone(snap.system);
      this.activeNodeId = snap.activeNodeId || "main";
      this.nodeStates.clear();
      if (this.system && Array.isArray(snap.nodeStates)) {
        for (const item of snap.nodeStates) {
          const prof = this.getBoardProfile(item.boardId);
          this.nodeStates.set(item.id, {
            id: item.id,
            name: item.name,
            dir: item.dir,
            boardId: item.boardId,
            profile: prof,
            vhal: deepClone(item.vhal),
            connections: this._deriveConnectionsFallback(item.vhal?.wiring, prof),
            issues: deepClone(item.issues || []),
          });
        }
      }
      if (Array.isArray(snap.filesEntries)) {
        this.files.clear();
        for (const [k, v] of snap.filesEntries) {
          this.files.set(k, v);
        }
      }
      this.boardId = snap.boardId || this.boardId;
      if (!this.isMultiMode() && this.boardId) {
        const p = this.getBoardProfile(this.boardId);
        if (p) this.profile = p;
      }
      this.vhal = deepClone(snap.vhal);
      this.scene = deepClone(snap.scene);
      this.scene.view = curView;
      if (!Array.isArray(this.scene.objects)) this.scene.objects = [];
      this.selectedInstanceId = snap.selectedInstanceId;
      this.selectedObjectId = snap.selectedObjectId || null;
      this.selectedBoard = Boolean(snap.selectedBoard);
      this.selectedBoardNodeId = snap.selectedBoardNodeId || null;
      this.selectedLinkId = snap.selectedLinkId || null;
      if (this.isMultiMode()) {
        this._syncActiveNodeMirror();
      } else {
        this.connections = this._deriveConnectionsFallback(this.vhal.wiring, this.profile);
      }
    }

    _commitCommand(label, mutator, { affectsVhal = true, affectsScene = true, affectsSystem = false, affectsFiles = false, targetNodeId = null } = {}) {
      const includeFiles = Boolean(affectsSystem || affectsFiles);
      const before = this._snapshot(includeFiles);
      const result = mutator();
      if (result === false) return false;

      if (this.isMultiMode()) {
        for (const ns of this.nodeStates.values()) {
          ns.connections = this._deriveConnectionsFallback(ns.vhal?.wiring, ns.profile);
        }
        this._syncActiveNodeMirror();
      } else {
        this.connections = this._deriveConnectionsFallback(this.vhal.wiring, this.profile);
      }

      this._writeFiles({ writeVhal: affectsVhal, writeScene: affectsScene, writeSystem: affectsSystem, targetNodeId });
      const after = this._snapshot(includeFiles);

      let changedPaths = [];
      if (affectsFiles) {
        const beforeMap = new Map(before.filesEntries || []);
        const afterMap = new Map(after.filesEntries || []);
        const allKeys = new Set([...beforeMap.keys(), ...afterMap.keys()]);
        for (const k of allKeys) {
          if (beforeMap.get(k) !== afterMap.get(k)) changedPaths.push(k);
        }
        if (changedPaths.length > 0) {
          this.onFilesChanged(changedPaths, { affectsVhal, affectsScene, affectsSystem, affectsFiles: true, targetNodeId });
        }
      }

      this.undoStack.push({ label, before, after, affectsVhal, affectsScene, affectsSystem, affectsFiles, changedPaths, targetNodeId });
      if (this.undoStack.length > MAX_HISTORY) {
        this.undoStack.shift();
      }
      this.redoStack.length = 0;

      this._notify("command", { label, affectsVhal, affectsScene, affectsSystem, affectsFiles, changedPaths, targetNodeId });
      return result === undefined ? true : result;
    }

    commitFileChanges(label, mutator, { targetNodeId = null } = {}) {
      if (typeof mutator !== "function") return false;
      return this._commitCommand(label || "Cập nhật tệp dự án", () => mutator(this.files), {
        affectsVhal: false,
        affectsScene: false,
        affectsSystem: false,
        affectsFiles: true,
        targetNodeId,
      });
    }

    undo() {
      if (this.undoStack.length === 0) return false;
      const cmd = this.undoStack.pop();
      this.redoStack.push(cmd);
      this._restoreSnapshot(cmd.before);
      this._writeFiles({
        writeVhal: cmd.affectsVhal,
        writeScene: cmd.affectsScene,
        writeSystem: cmd.affectsSystem,
        targetNodeId: cmd.targetNodeId,
      });
      if (cmd.affectsFiles && Array.isArray(cmd.changedPaths) && cmd.changedPaths.length > 0) {
        this.onFilesChanged(cmd.changedPaths, {
          affectsVhal: cmd.affectsVhal,
          affectsScene: cmd.affectsScene,
          affectsSystem: cmd.affectsSystem,
          affectsFiles: true,
          targetNodeId: cmd.targetNodeId,
        });
      }
      this._notify("undo", { label: cmd.label, affectsVhal: cmd.affectsVhal, affectsScene: cmd.affectsScene, affectsSystem: cmd.affectsSystem, affectsFiles: cmd.affectsFiles });
      return true;
    }

    redo() {
      if (this.redoStack.length === 0) return false;
      const cmd = this.redoStack.pop();
      this.undoStack.push(cmd);
      this._restoreSnapshot(cmd.after);
      this._writeFiles({
        writeVhal: cmd.affectsVhal,
        writeScene: cmd.affectsScene,
        writeSystem: cmd.affectsSystem,
        targetNodeId: cmd.targetNodeId,
      });
      if (cmd.affectsFiles && Array.isArray(cmd.changedPaths) && cmd.changedPaths.length > 0) {
        this.onFilesChanged(cmd.changedPaths, {
          affectsVhal: cmd.affectsVhal,
          affectsScene: cmd.affectsScene,
          affectsSystem: cmd.affectsSystem,
          affectsFiles: true,
          targetNodeId: cmd.targetNodeId,
        });
      }
      this._notify("redo", { label: cmd.label, affectsVhal: cmd.affectsVhal, affectsScene: cmd.affectsScene, affectsSystem: cmd.affectsSystem, affectsFiles: cmd.affectsFiles });
      return true;
    }

    _writeFiles({ writeVhal = true, writeScene = true, writeSystem = false, targetNodeId = null, viewOnly = false } = {}) {
      const changed = [];
      if (this.isMultiMode()) {
        if (writeSystem && (!this.systemCorrupt || this.systemOverwriteConfirmed)) {
          const sysText = this.serializeSystemJson();
          if (sysText) {
            this.files.set("system.json", sysText);
            changed.push("system.json");
          }
        }
        if (writeVhal) {
          const nodeIds = targetNodeId && this.nodeStates.has(targetNodeId)
            ? [targetNodeId]
            : Array.from(this.nodeStates.keys());
          for (const nid of nodeIds) {
            const ns = this.nodeStates.get(nid);
            if (!ns?.profile || !Array.isArray(ns.profile.pins) || ns.profile.pins.length === 0) continue;
            const vhalPath = this.getNodeFilePath(nid, "vhal.json");
            this.files.set(vhalPath, this.serializeVhalJson(nid));
            changed.push(vhalPath);
          }
        }
        if (writeScene) {
          if (!this.sceneCorrupt || this.sceneOverwriteConfirmed) {
            this.files.set("scene.json", this.serializeSceneJson());
            changed.push("scene.json");
          }
        }
      } else {
        if (writeSystem && this.files.has("system.json")) {
          this.files.delete("system.json");
          changed.push("system.json");
        }
        if (writeVhal && this.profile && Array.isArray(this.profile.pins) && this.profile.pins.length > 0) {
          const vhalText = this.serializeVhalJson();
          this.files.set("vhal.json", vhalText);
          changed.push("vhal.json");
        }
        if (writeScene && this.profile && Array.isArray(this.profile.pins) && this.profile.pins.length > 0) {
          // Never overwrite corrupt scene.json until user agrees (§16.4)
          if (!this.sceneCorrupt || this.sceneOverwriteConfirmed) {
            const sceneText = this.serializeSceneJson();
            this.files.set("scene.json", sceneText);
            changed.push("scene.json");
          }
        }
      }
      if (changed.length > 0) {
        this.onFilesChanged(changed, { affectsVhal: writeVhal, affectsScene: writeScene, affectsSystem: writeSystem, targetNodeId, viewOnly });
      }
    }

    /* ---------- Concrete Builder Commands ---------- */
    addInstance(type, { name = null, pos = null, rot = 0, pins = null, props = null, node = null } = {}) {
      const part = this.getPartDef(type);
      if (!part) return null;
      const targetNid = this.isMultiMode() ? (node || this.getActiveNodeId()) : null;
      const maxCount = this.getEffectivePartMax(part, targetNid);
      if (this.countInstancesForPart(part, targetNid) >= maxCount) return null;

      let created = null;
      const ok = this._commitCommand(
        `Thêm ${part.name}`,
        () => {
          const usedIds = this._allUsedIds();
          const id = genShortId(usedIds, "p");
          const count = this.countInstancesOfType(type, targetNid);
          const instName = (name || (maxCount > 1 ? `${part.name} ${count + 1}` : part.name)).slice(0, 40);
          const isExpander = Boolean(part.ext_prefix || (part.pins || []).some((p) => isExtPin(p)));
          const instW = isExpander ? 132 : 88;
          const instH = isExpander ? 120 : Math.max(48, 24 + Math.max(1, (part.pins || []).length) * 9);
          const autoPos =
            typeof this.findFreeTablePos === "function"
              ? this.findFreeTablePos(instW, instH)
              : autoPositionForIndex(this.scene.instances.length);
          const inst = {
            id,
            type: part.type,
            name: instName,
            ...(this.isMultiMode() && (node || (pins && Object.keys(pins).length > 0)) ? { node: targetNid } : {}),
            slot: null,
            draft: {},
            _draftProps: { ...getDefaultProps(part), ...(props || {}) },
            pos: Array.isArray(pos) ? [Math.round(pos[0]), Math.round(pos[1])] : autoPos,
            rot: ((Math.round(rot) % 360) + 360) % 360,
          };

          // In 1-board mode, I2C parts auto-inherit active bus pins; in multi-mode, let first click decide the node
          if (part.shape === "i2c" && !this.isMultiMode() && this.profile) {
            const busPins = this.getI2cPinsFromWiring(this.vhal.wiring, this.profile);
            if (busPins.sda && busPins.scl) {
              inst.draft.sda = busPins.sda;
              inst.draft.scl = busPins.scl;
            }
          }

          // In 1-board mode, SPI parts auto-inherit active SPI bus pins (SCK/MOSI/MISO) if already wired
          if (part.shape === "spi" && !this.isMultiMode() && this.profile) {
            const spiPins = this.getSpiPinsFromWiring(this.vhal.wiring, this.profile);
            if (spiPins.sck) inst.draft.clk = spiPins.sck;
            if (spiPins.mosi) inst.draft.din = spiPins.mosi;
            if (part.type === "mcp3008" && spiPins.miso) inst.draft.dout = spiPins.miso;
          }

          // CAN transceiver auto-assigns a valid same-controller TX/RX pair from profile.cans
          // (in 1-board mode, or in multi-board mode when an explicit target node is provided)
          const hasExplicitPins = Boolean(pins && typeof pins === "object" && Object.values(pins).some((v) => normPin(v)));
          if (
            (part.type === "can_xcvr" || part.key === "can") &&
            !hasExplicitPins &&
            (!this.isMultiMode() || Boolean(node))
          ) {
            const canPair = this.pickCanPinPair(null, targetNid);
            if (canPair && canPair.txd && canPair.rxd) {
              inst.draft.txd = canPair.txd;
              inst.draft.rxd = canPair.rxd;
            }
          }

          if (pins && typeof pins === "object") {
            for (const [role, p] of Object.entries(pins)) {
              if (normPin(p)) inst.draft[role] = normPin(p);
            }
          }

          this.scene.instances.push(inst);
          this.selectedInstanceId = id;
          this.selectedObjectId = null;
          this.selectedBoard = false;
          this.selectedBoardNodeId = null;
          if (this.profile || this.isMultiMode()) this._tryPromoteDraft(inst, inst.node || targetNid);
          created = inst;
        },
        { affectsVhal: true, affectsScene: true, targetNodeId: targetNid }
      );
      return ok ? created : null;
    }

    duplicateInstance(instId) {
      const src = this.getInstance(instId);
      if (!src) return null;
      const part = this.getPartDef(src.type);
      if (!part) return null;
      const targetNid = this._resolveInstanceNodeId(src);
      if (this.countInstancesForPart(part, targetNid) >= this.getEffectivePartMax(part, targetNid)) return null;

      const props = {};
      for (const pr of part.props || []) {
        props[pr.field] = this.getInstancePropValue(src, pr.field);
      }
      return this.addInstance(src.type, {
        name: `${src.name} (bản sao)`.slice(0, 40),
        pos: [(src.pos?.[0] || 0) + 30, (src.pos?.[1] || 0) + 30],
        rot: src.rot || 0,
        props,
      });
    }

    renameInstance(instId, newName) {
      const clean = String(newName || "").trim().slice(0, 40);
      if (!clean) return false;
      const target = this.getInstance(instId);
      if (!target || target.name === clean) return false;
      return this._commitCommand(
        `Đổi tên ${target.name} → ${clean}`,
        () => {
          const inst = this.getInstance(instId);
          if (!inst) return false;
          inst.name = clean;
        },
        { affectsVhal: false, affectsScene: true }
      );
    }

    moveInstance(instId, pos, rot = undefined) {
      const target = this.getInstance(instId);
      if (!target) return false;
      const nx = Math.round(Number(pos?.[0]) || 0);
      const ny = Math.round(Number(pos?.[1]) || 0);
      const hasOrigZ = Array.isArray(target.pos) && target.pos.length >= 3 && Number.isFinite(Number(target.pos[2]));
      const nextPos = hasOrigZ ? [nx, ny, Math.round(Number(target.pos[2]))] : [nx, ny];
      const nrot = rot !== undefined ? ((Math.round(Number(rot) || 0) % 360) + 360) % 360 : target.rot;
      if (target.pos?.[0] === nx && target.pos?.[1] === ny && target.rot === nrot) return false;
      return this._commitCommand(
        `Di chuyển ${target.name}`,
        () => {
          const inst = this.getInstance(instId);
          if (!inst) return false;
          inst.pos = nextPos;
          inst.rot = nrot;
        },
        { affectsVhal: false, affectsScene: true }
      );
    }

    /**
     * Phase F2 (§17.3): update scene.view (mode, camera, zoom2d) WITHOUT creating an Undo step.
     */
    setView(patch, { writeSceneIfExists = true } = {}) {
      if (!patch || typeof patch !== "object") return;
      if (!this.scene.view || typeof this.scene.view !== "object") {
        this.scene.view = {};
      }
      this.scene.view = { ...this.scene.view, ...deepClone(patch) };
      if (writeSceneIfExists && this.files.has("scene.json")) {
        this._writeFiles({ writeVhal: false, writeScene: true, viewOnly: true });
      }
      this._notify("view");
    }

    rotateInstance(instId, deltaDeg = 90) {
      const target = this.getInstance(instId);
      if (!target) return false;
      return this.moveInstance(instId, target.pos, (target.rot || 0) + deltaDeg);
    }

    /**
     * Remove an instance (and its wires). If it held a `list` slot, shifts all subsequent
     * instances of the same key down by 1 in the SAME command while preserving their IDs & names (§16.4).
     */
    removeInstance(instId) {
      const target = this.getInstance(instId);
      if (!target) return false;
      const hadSlot = target.slot !== null && target.slot !== undefined;
      const targetNid = this._resolveInstanceNodeId(target);
      const removedSlot = target.slot || null;
      const parsedRemoved = removedSlot ? parseSlot(removedSlot) : null;
      const willAffectLinks = Boolean(
        this.isMultiMode() &&
          removedSlot &&
          Array.isArray(this.system?.links) &&
          this.system.links.some((l) => {
            for (const end of [l?.a, l?.b]) {
              if (!end?.part || end.node !== targetNid) continue;
              if (end.part === removedSlot) return true;
              if (parsedRemoved?.shape === "list") {
                const ep = parseSlot(end.part);
                if (ep && ep.shape === "list" && ep.key === parsedRemoved.key && ep.index > parsedRemoved.index) return true;
              }
            }
            return false;
          })
      );

      return this._commitCommand(
        `Xóa ${target.name}`,
        () => {
          const idx = this.scene.instances.findIndex((i) => i.id === instId);
          if (idx < 0) return false;
          const [removed] = this.scene.instances.splice(idx, 1);

          // Clean wires belonging to this instance
          this.scene.wires = this.scene.wires.filter((w) => w.inst !== instId);
          // Clean any object anim or horn attach referencing this deleted servo instance (§18.3, §19.3)
          for (const obj of this.getObjects()) {
            if (obj.attach?.inst === instId && obj.attach?.mount === "horn") {
              delete obj.attach;
              obj.pos = cleanPosArray(removed.pos, false);
            }
            if (!obj.anim || typeof obj.anim !== "object") continue;
            for (const [piv, cfg] of Object.entries(obj.anim)) {
              if (cfg?.follow?.inst === instId) {
                delete obj.anim[piv];
              }
            }
            if (Object.keys(obj.anim).length === 0) delete obj.anim;
          }
          if (this.selectedInstanceId === instId) {
            this.selectedInstanceId = null;
          }

          if (removed.slot) {
            const slotNid = removed.node || targetNid;
            const rParsed = parseSlot(removed.slot);
            if (this.isMultiMode() && Array.isArray(this.system?.links)) {
              const droppedIds = new Set();
              this.system.links = this.system.links.filter((l) => {
                const hitsA = l?.a?.part === removed.slot && l.a.node === slotNid;
                const hitsB = l?.b?.part === removed.slot && l.b.node === slotNid;
                if (hitsA || hitsB) {
                  droppedIds.add(l.id);
                  return false;
                }
                return true;
              });
              if (rParsed?.shape === "list") {
                for (const l of this.system.links) {
                  for (const end of [l?.a, l?.b]) {
                    if (!end?.part || end.node !== slotNid) continue;
                    const ep = parseSlot(end.part);
                    if (ep && ep.shape === "list" && ep.key === rParsed.key && ep.index > rParsed.index) {
                      end.part = `${rParsed.key}.${ep.index - 1}`;
                    }
                  }
                }
              }
              if (droppedIds.size > 0) {
                if (Array.isArray(this.scene.links)) {
                  this.scene.links = this.scene.links.filter((s) => !droppedIds.has(s.id));
                }
                for (const did of droppedIds) this.linkStatusById.delete(did);
                if (this.selectedLinkId && droppedIds.has(this.selectedLinkId)) {
                  this.selectedLinkId = null;
                }
              }
            }
            this._removeSlotFromVhal(removed.slot, slotNid);
          }
        },
        { affectsVhal: hadSlot, affectsScene: true, affectsSystem: willAffectLinks, targetNodeId: targetNid }
      );
    }

    _removeSlotFromVhal(slot, nodeId = null) {
      const parsed = parseSlot(slot);
      if (!parsed) return;
      const multi = this.isMultiMode();
      const nid = multi ? nodeId || this.getActiveNodeId() : null;
      const ns = multi ? this.getNodeState(nid) : null;
      const w = ns ? ns.vhal.wiring : this.vhal.wiring;

      if (parsed.shape === "list") {
        const arr = w[parsed.key];
        if (Array.isArray(arr) && parsed.index < arr.length) {
          arr.splice(parsed.index, 1);
          // Shift trailing instances of the same key (and same node in multi-mode!) down by 1
          for (const other of this.scene.instances) {
            if (multi && (other.node || this.getFirstNodeId()) !== nid) continue;
            const op = parseSlot(other.slot);
            if (op && op.shape === "list" && op.key === parsed.key && op.index > parsed.index) {
              other.slot = `${parsed.key}.${op.index - 1}`;
            }
          }
        }
      } else if (parsed.shape === "single") {
        const prof = ns ? ns.profile : this.profile;
        const onboardWs = parsed.key === "ws2812" ? this.getOnboardWs2812Spec(prof) : null;
        if (onboardWs && onboardWs.pin) {
          w.ws2812 = { pin: onboardWs.pin, count: 1 };
        } else if (F6_OMIT_WHEN_EMPTY_KEYS.has(parsed.key)) {
          delete w[parsed.key];
        } else {
          w[parsed.key] = false;
        }
      } else if (parsed.shape === "i2c") {
        if (w.i2c && typeof w.i2c === "object") {
          w.i2c[parsed.type] = false;
          const anyLeft = this.getParts()
            .filter((p) => p.shape === "i2c")
            .some((p) => w.i2c[p.type] !== false && w.i2c[p.type] != null);
          if (!anyLeft) {
            w.i2c = false;
          }
        }
      } else if (parsed.shape === "spi") {
        if (w.spi && typeof w.spi === "object") {
          delete w.spi[parsed.type];
          const anyLeft = SPI_DEVICE_TYPES.some((t) => w.spi[t] && typeof w.spi[t] === "object");
          if (!anyLeft) {
            delete w.spi;
          } else if (parsed.type === "mcp3008" && !w.spi.mcp3008) {
            delete w.spi.miso;
          }
        }
      }
    }

    /**
     * Promote a draft instance (slot: null) into target node's vhal.wiring when all required signal pins are set.
     */
    _tryPromoteDraft(inst, targetNodeId = null) {
      if (inst.slot !== null && inst.slot !== undefined) return false;
      const part = this.getPartDef(inst.type);
      if (!part) return false;
      const sigPins = getSignalPins(part);
      const draft = inst.draft || {};
      const requiredPins = sigPins.filter((p) => !isOptionalSignalPin(part, p));
      const allFilled = requiredPins.every((p) => Boolean(normPin(draft[p.role])));
      if (!allFilled) return false;

      const multi = this.isMultiMode();
      const nid = multi ? (inst.node || targetNodeId || this.getActiveNodeId()) : "main";
      const ns = multi ? this.getNodeState(nid) : null;
      const w = ns ? ns.vhal.wiring : this.vhal.wiring;
      const prof = ns ? ns.profile : this.profile;
      if (!prof) return false;

      // Enforce per-node max before promoting into vhal
      const maxCount = this.getEffectivePartMax(part, nid);
      if (this.countWiredForPartOnNode(part, nid) >= maxCount) {
        this.lastError = `Board ${ns?.name || nid} đã đạt tối đa ${maxCount} ${part.name}.`;
        return false;
      }

      if (multi) inst.node = nid;
      const props = { ...getDefaultProps(part), ...(inst._draftProps || {}) };

      if (part.shape === "list") {
        if (!Array.isArray(w[part.key])) w[part.key] = [];
        const newIdx = w[part.key].length;
        if (isPlainPinPart(part)) {
          w[part.key].push(normPin(draft[sigPins[0].role]));
        } else {
          const obj = { ...props };
          for (const p of sigPins) {
            const pv = normPin(draft[p.role]);
            if (!pv && isOptionalSignalPin(part, p)) continue;
            writeEntryPinField(obj, p, pv, part);
          }
          w[part.key].push(obj);
        }
        inst.slot = `${part.key}.${newIdx}`;
      } else if (part.shape === "single") {
        if (isPlainPinPart(part)) {
          w[part.key] = normPin(draft[sigPins[0].role]);
        } else {
          const obj = { ...props };
          for (const p of sigPins) {
            const pv = normPin(draft[p.role]);
            if (!pv && isOptionalSignalPin(part, p)) continue;
            writeEntryPinField(obj, p, pv, part);
          }
          w[part.key] = obj;
        }
        inst.slot = part.key;
      } else if (part.shape === "i2c") {
        const hasFixedI2c = Boolean(prof?.i2c_buses && Object.keys(prof.i2c_buses).length > 0);
        if (!w.i2c || typeof w.i2c !== "object") {
          w.i2c = {};
        }
        const sda = normPin(draft.sda);
        const scl = normPin(draft.scl);
        if (!hasFixedI2c) {
          w.i2c.sda = sda;
          w.i2c.scl = scl;
        } else {
          const bus = this.findI2cBusForPins(sda, scl, prof);
          if (bus) {
            w.i2c.bus = bus;
            delete w.i2c.sda;
            delete w.i2c.scl;
          } else {
            w.i2c.sda = sda;
            w.i2c.scl = scl;
          }
        }
        const addrDef = (part.props || []).find(
          (p) => p.type === "i2c_addr" || p.field === "address" || p.field === "addr"
        );
        const addrField = addrDef?.field || "address";
        const addrVal =
          props[addrField] !== undefined
            ? props[addrField]
            : props.addr !== undefined
            ? props.addr
            : addrDef?.default ?? 0x27;
        const extraPins = {};
        let hasExtraPins = false;
        for (const sp of sigPins) {
          if (sp.bus) continue;
          const pv = normPin(draft[sp.role]);
          if (pv) {
            extraPins[sp.role] = pv;
            hasExtraPins = true;
          }
        }
        w.i2c[part.type] = hasExtraPins ? { addr: addrVal, ...extraPins } : addrVal;
        inst.slot = `i2c.${part.type}`;
      } else if (part.shape === "spi") {
        if (!w.spi || typeof w.spi !== "object") {
          w.spi = {};
        }
        const sck = normPin(draft.clk);
        const mosi = normPin(draft.din);
        const miso = normPin(draft.dout);
        if (sck) w.spi.sck = sck;
        if (mosi) w.spi.mosi = mosi;
        if (miso) w.spi.miso = miso;
        if (part.type === "max7219") {
          const cnt = Number(props.count);
          w.spi.max7219 = {
            cs: normPin(draft.cs),
            count: Number.isInteger(cnt) && cnt >= 1 && cnt <= 4 ? cnt : 1,
          };
        } else if (part.type === "mcp3008") {
          w.spi.mcp3008 = {
            cs: normPin(draft.cs),
            vref_mv: this.computeMcp3008VrefMv(inst.id, nid),
          };
        }
        inst.slot = `spi.${part.type}`;
      }

      delete inst.draft;
      delete inst._draftProps;
      return true;
    }

    /**
     * Set multiple pins on a draft or wired instance in one atomic Undo step (e.g., auto-wire button).
     */
    setInstancePinsBatch(instId, pinsMap, targetNodeId = null) {
      const target = this.getInstance(instId);
      if (!target || !pinsMap || typeof pinsMap !== "object") return false;
      this.lastError = null;
      const crossErr = this._checkCrossBoard(target, targetNodeId);
      if (crossErr) {
        this.lastError = crossErr;
        return false;
      }
      const nid = this._resolveInstanceNodeId(target, targetNodeId);
      return this._commitCommand(
        `Nối chân ${target.name}`,
        () => {
          const inst = this.getInstance(instId);
          if (!inst) return false;
          if (this.isMultiMode() && !inst.node) inst.node = nid;
          if (inst.slot === null || inst.slot === undefined) {
            if (!inst.draft) inst.draft = {};
            for (const [role, pin] of Object.entries(pinsMap)) {
              const clean = normPin(pin);
              if (clean) inst.draft[role] = clean;
            }
            this._tryPromoteDraft(inst, nid);
            return;
          }
          // Already wired instance: update vhal.wiring directly in one atomic command
          const part = this.getPartDef(inst.type);
          const parsed = parseSlot(inst.slot);
          if (!part || !parsed) return false;
          const ns = this.isMultiMode() ? this.getNodeState(nid) : null;
          const w = ns ? ns.vhal.wiring : this.vhal.wiring;
          const prof = ns ? ns.profile : this.profile;
          const sigPins = getSignalPins(part);
          if (part.shape === "i2c") {
            if (!w.i2c || typeof w.i2c !== "object") w.i2c = {};
            const hasFixedI2c = Boolean(prof?.i2c_buses && Object.keys(prof.i2c_buses).length > 0);
            const curPins = this.getI2cPinsFromWiring(w, prof);
            const nextSda = normPin(pinsMap.sda) || curPins.sda;
            const nextScl = normPin(pinsMap.scl) || curPins.scl;
            if (!hasFixedI2c) {
              if (nextSda) w.i2c.sda = nextSda;
              if (nextScl) w.i2c.scl = nextScl;
            } else {
              const matchedBus = this.findI2cBusForPins(nextSda, nextScl, prof);
              if (matchedBus) {
                w.i2c.bus = matchedBus;
                delete w.i2c.sda;
                delete w.i2c.scl;
              } else {
                if (nextSda) w.i2c.sda = nextSda;
                if (nextScl) w.i2c.scl = nextScl;
              }
            }
            return;
          }
          if (part.shape === "spi") {
            if (!w.spi || typeof w.spi !== "object") w.spi = {};
            for (const [role, pin] of Object.entries(pinsMap)) {
              const clean = normPin(pin);
              if (!clean) continue;
              if (role === "cs") {
                if (!w.spi[part.type] || typeof w.spi[part.type] !== "object") {
                  w.spi[part.type] =
                    part.type === "max7219"
                      ? { cs: clean, count: 1 }
                      : { cs: clean, vref_mv: this.computeMcp3008VrefMv(inst.id, nid) };
                } else {
                  w.spi[part.type].cs = clean;
                }
              } else {
                const busRole = spiBusRoleForDevPin(part.type, role);
                if (busRole === "sck" || busRole === "mosi" || busRole === "miso") {
                  w.spi[busRole] = clean;
                }
              }
            }
            if (prof?.family !== "esp32") {
              delete w.spi.bus;
            }
            return;
          }
          for (const [role, pin] of Object.entries(pinsMap)) {
            const clean = normPin(pin);
            if (!clean) continue;
            const pinDef = sigPins.find((p) => p.role === role);
            if (!pinDef) continue;
            if (part.shape === "list") {
              const arr = w[part.key];
              if (!Array.isArray(arr) || parsed.index >= arr.length) continue;
              if (pinDef.field === ".") {
                arr[parsed.index] = clean;
              } else if (typeof arr[parsed.index] === "string") {
                const nextObj = { ...getDefaultProps(part) };
                writeEntryPinField(nextObj, pinDef, clean, part);
                arr[parsed.index] = nextObj;
              } else {
                writeEntryPinField(arr[parsed.index], pinDef, clean, part);
              }
            } else if (part.shape === "single") {
              if (pinDef.field === ".") {
                w[part.key] = clean;
              } else {
                if (!w[part.key] || typeof w[part.key] !== "object") {
                  w[part.key] = getDefaultProps(part);
                }
                writeEntryPinField(w[part.key], pinDef, clean, part);
              }
            }
          }
        },
        { affectsVhal: true, affectsScene: true, targetNodeId: nid }
      );
    }

    /**
     * Set or clear a pin on an instance (handles draft -> wired promotion, shared I2C bus & G1 cross-board check).
     */
    setInstancePin(instId, role, pinValue, targetNodeId = null) {
      const target = this.getInstance(instId);
      if (!target) return false;
      const part = this.getPartDef(target.type);
      if (!part) return false;
      const cleanPin = normPin(pinValue);
      this.lastError = null;

      if (cleanPin && targetNodeId) {
        const crossErr = this._checkCrossBoard(target, targetNodeId);
        if (crossErr) {
          this.lastError = crossErr;
          return false;
        }
      }

      const nid = this._resolveInstanceNodeId(target, targetNodeId);

      return this._commitCommand(
        `Đổi chân ${target.name} (${role})`,
        () => {
          const inst = this.getInstance(instId);
          if (!inst) return false;
          const ns = this.isMultiMode() ? this.getNodeState(nid) : null;
          const w = ns ? ns.vhal.wiring : this.vhal.wiring;
          const prof = ns ? ns.profile : this.profile;

          if (inst.slot === null || inst.slot === undefined) {
            if (!inst.draft) inst.draft = {};
            if (cleanPin) {
              if (this.isMultiMode() && !inst.node) inst.node = nid;
              inst.draft[role] = cleanPin;
            } else {
              delete inst.draft[role];
              if (this.isMultiMode() && Object.keys(inst.draft).length === 0) {
                delete inst.node;
              }
            }
            this._tryPromoteDraft(inst, nid);
            return;
          }

          const pinDef = getSignalPins(part).find((p) => p.role === role);

          // Already wired instance
          if (!cleanPin) {
            // Clearing an optional pin (e.g. motor.en, encoder.sw, mcp23017.inta/intb) keeps instance wired without that field (§21.2, §34.2)
            if (pinDef && isOptionalSignalPin(part, pinDef)) {
              const parsedOpt = parseSlot(inst.slot);
              if (parsedOpt) {
                if (part.shape === "i2c" && w.i2c && typeof w.i2c === "object") {
                  const devVal = w.i2c[part.type];
                  if (devVal && typeof devVal === "object") {
                    delete devVal[role];
                    const hasRemaining = getSignalPins(part).some((sp) => !sp.bus && normPin(devVal[sp.role]));
                    if (!hasRemaining) {
                      w.i2c[part.type] = devVal.addr;
                    }
                  }
                  return;
                }
                if (part.shape === "list" && Array.isArray(w[part.key]) && w[part.key][parsedOpt.index] && typeof w[part.key][parsedOpt.index] === "object") {
                  writeEntryPinField(w[part.key][parsedOpt.index], pinDef, "", part);
                  return;
                }
                if (part.shape === "single" && w[part.key] && typeof w[part.key] === "object") {
                  writeEntryPinField(w[part.key], pinDef, "", part);
                  return;
                }
              }
            }
            // Unwiring a required pin demotes instance back to draft (slot: null)
            const savedDraft = {};
            for (const sp of getSignalPins(part)) {
              if (sp.role !== role) {
                const cur = this.getInstancePinValue(inst, sp.role);
                if (cur) savedDraft[sp.role] = cur;
              }
            }
            const savedProps = {};
            for (const pr of part.props || []) {
              savedProps[pr.field] = this.getInstancePropValue(inst, pr.field);
            }
            const oldSlot = inst.slot;
            const oldNode = inst.node || nid;
            inst.slot = null;
            inst.draft = savedDraft;
            inst._draftProps = savedProps;
            if (this.isMultiMode() && Object.keys(savedDraft).length === 0) {
              delete inst.node;
            }
            this._removeSlotFromVhal(oldSlot, oldNode);
            return;
          }

          const parsed = parseSlot(inst.slot);
          if (!parsed) return false;

          if (part.shape === "i2c") {
            if (!w.i2c || typeof w.i2c !== "object") w.i2c = {};
            if (role !== "sda" && role !== "scl") {
              // Optional non-bus MCU signal pin on I2C device (e.g. MCP23017 INTA/INTB, §34.2)
              const curDev = w.i2c[part.type];
              const addrDef = (part.props || []).find((p) => p.type === "i2c_addr" || p.field === "address" || p.field === "addr");
              const curAddr =
                curDev && typeof curDev === "object"
                  ? curDev.addr
                  : typeof curDev === "number"
                  ? curDev
                  : addrDef?.default ?? 0x20;
              const nextObj = curDev && typeof curDev === "object" ? { ...curDev, addr: curAddr } : { addr: curAddr };
              nextObj[role] = cleanPin;
              w.i2c[part.type] = nextObj;
              return;
            }
            const hasFixedI2c = Boolean(prof?.i2c_buses && Object.keys(prof.i2c_buses).length > 0);
            const curPins = this.getI2cPinsFromWiring(w, prof);
            const nextSda = role === "sda" ? cleanPin : curPins.sda;
            const nextScl = role === "scl" ? cleanPin : curPins.scl;
            if (!hasFixedI2c) {
              w.i2c.sda = nextSda;
              w.i2c.scl = nextScl;
            } else {
              const matchedBus = this.findI2cBusForPins(nextSda, nextScl, prof);
              if (matchedBus) {
                w.i2c.bus = matchedBus;
                delete w.i2c.sda;
                delete w.i2c.scl;
              } else {
                w.i2c.sda = nextSda;
                w.i2c.scl = nextScl;
              }
            }
            return;
          }

          if (part.shape === "spi") {
            if (!w.spi || typeof w.spi !== "object") w.spi = {};
            if (role === "cs") {
              if (!w.spi[part.type] || typeof w.spi[part.type] !== "object") {
                w.spi[part.type] =
                  part.type === "max7219"
                    ? { cs: cleanPin, count: 1 }
                    : { cs: cleanPin, vref_mv: this.computeMcp3008VrefMv(inst.id, nid) };
              } else {
                w.spi[part.type].cs = cleanPin;
              }
              return;
            }
            const busRole = spiBusRoleForDevPin(part.type, role);
            if (busRole === "sck" || busRole === "mosi" || busRole === "miso") {
              w.spi[busRole] = cleanPin;
              if (prof?.family !== "esp32") {
                delete w.spi.bus;
              }
            }
            return;
          }

          if (!pinDef) return false;

          if (part.shape === "list") {
            const arr = w[part.key];
            if (!Array.isArray(arr) || parsed.index >= arr.length) return false;
            if (pinDef.field === ".") {
              arr[parsed.index] = cleanPin;
            } else if (typeof arr[parsed.index] === "string") {
              const nextObj = { ...getDefaultProps(part) };
              writeEntryPinField(nextObj, pinDef, cleanPin, part);
              arr[parsed.index] = nextObj;
            } else {
              writeEntryPinField(arr[parsed.index], pinDef, cleanPin, part);
            }
          } else if (part.shape === "single") {
            if (pinDef.field === ".") {
              w[part.key] = cleanPin;
            } else {
              if (!w[part.key] || typeof w[part.key] !== "object") {
                w[part.key] = getDefaultProps(part);
              }
              writeEntryPinField(w[part.key], pinDef, cleanPin, part);
            }
          }
        },
        { affectsVhal: true, affectsScene: true, targetNodeId: nid }
      );
    }

    /**
     * Set STM32 I2C bus directly (updates shared bus for all I2C devices on node & promotes draft I2C parts).
     */
    setI2cBus(busName, promoteInstId = null, targetNodeId = null) {
      const promoteTarget = promoteInstId ? this.getInstance(promoteInstId) : null;
      const nid = promoteTarget
        ? this._resolveInstanceNodeId(promoteTarget, targetNodeId)
        : targetNodeId || this.getActiveNodeId();
      const ns = this.isMultiMode() ? this.getNodeState(nid) : null;
      const prof = ns ? ns.profile : this.profile;
      const pair = prof?.i2c_buses?.[busName];
      if (!Array.isArray(pair) || pair.length < 2) return false;
      const [scl, sda] = pair;

      return this._commitCommand(
        `Đổi bus I2C → ${busName}`,
        () => {
          const w = ns ? ns.vhal.wiring : this.vhal.wiring;
          if (!w.i2c || typeof w.i2c !== "object") w.i2c = {};
          w.i2c.bus = busName;
          delete w.i2c.sda;
          delete w.i2c.scl;

          if (promoteInstId) {
            const inst = this.getInstance(promoteInstId);
            if (inst && inst.slot === null) {
              if (this.isMultiMode() && !inst.node) inst.node = nid;
              inst.draft = { ...(inst.draft || {}), sda: normPin(sda), scl: normPin(scl) };
              this._tryPromoteDraft(inst, nid);
            }
          }
        },
        { affectsVhal: true, affectsScene: true, targetNodeId: nid }
      );
    }

    /**
     * Set SPI bus (fills default SCK/MOSI/MISO from profile.spis; on ESP32 records explicit bus when chosen).
     */
    setSpiBus(busName, promoteInstId = null, targetNodeId = null) {
      const promoteTarget = promoteInstId ? this.getInstance(promoteInstId) : null;
      const nid = promoteTarget
        ? this._resolveInstanceNodeId(promoteTarget, targetNodeId)
        : targetNodeId || this.getActiveNodeId();
      const ns = this.isMultiMode() ? this.getNodeState(nid) : null;
      const prof = ns ? ns.profile : this.profile;
      const cfg = prof?.spis?.[busName];
      if (!cfg || typeof cfg !== "object") return false;
      const defSck = Array.isArray(cfg.sck) && cfg.sck.length > 0 ? normPin(cfg.sck[0]) : "";
      const defMosi = Array.isArray(cfg.mosi) && cfg.mosi.length > 0 ? normPin(cfg.mosi[0]) : "";
      const defMiso = Array.isArray(cfg.miso) && cfg.miso.length > 0 ? normPin(cfg.miso[0]) : "";

      return this._commitCommand(
        `Đổi bus SPI → ${busName}`,
        () => {
          const w = ns ? ns.vhal.wiring : this.vhal.wiring;
          if (!w.spi || typeof w.spi !== "object") w.spi = {};
          if (prof?.family === "esp32") {
            w.spi.bus = busName;
            if (defSck) w.spi.sck = defSck;
            if (defMosi) w.spi.mosi = defMosi;
            if (defMiso && (w.spi.mcp3008 || promoteTarget?.type === "mcp3008")) {
              w.spi.miso = defMiso;
            }
          } else {
            delete w.spi.bus;
            if (defSck) w.spi.sck = defSck;
            if (defMosi) w.spi.mosi = defMosi;
            if (defMiso && (w.spi.mcp3008 || promoteTarget?.type === "mcp3008")) {
              w.spi.miso = defMiso;
            }
          }
          if (promoteInstId) {
            const inst = this.getInstance(promoteInstId);
            if (inst && inst.slot === null) {
              if (this.isMultiMode() && !inst.node) inst.node = nid;
              const nextDraft = { ...(inst.draft || {}) };
              if (defSck) nextDraft.clk = defSck;
              if (defMosi) nextDraft.din = defMosi;
              if (inst.type === "mcp3008" && defMiso) nextDraft.dout = defMiso;
              inst.draft = nextDraft;
              this._tryPromoteDraft(inst, nid);
            }
          }
        },
        { affectsVhal: true, affectsScene: true, targetNodeId: nid }
      );
    }

    /**
     * Set a property on an instance.
     */
    setInstanceProp(instId, field, value) {
      const target = this.getInstance(instId);
      if (!target) return false;
      const part = this.getPartDef(target.type);
      if (!part) return false;
      const nid = this._resolveInstanceNodeId(target);

      return this._commitCommand(
        `Đổi ${field} của ${target.name}`,
        () => {
          const inst = this.getInstance(instId);
          if (!inst) return false;

          if (inst.slot === null || inst.slot === undefined) {
            if (!inst._draftProps) inst._draftProps = getDefaultProps(part);
            inst._draftProps[field] = value;
            return;
          }

          const ns = this.isMultiMode() ? this.getNodeState(nid) : null;
          const w = ns ? ns.vhal.wiring : this.vhal.wiring;
          const parsed = parseSlot(inst.slot);
          if (!parsed) return false;

          if (part.shape === "i2c") {
            const propDef = (part.props || []).find((p) => p.field === field);
            if (field === "address" || field === "addr" || propDef?.type === "i2c_addr") {
              if (!w.i2c || typeof w.i2c !== "object") w.i2c = {};
              const curDev = w.i2c[part.type];
              if (curDev && typeof curDev === "object") {
                w.i2c[part.type] = { ...curDev, addr: value };
              } else {
                w.i2c[part.type] = value;
              }
            }
            return;
          }

          if (part.shape === "spi") {
            if (!w.spi || typeof w.spi !== "object") w.spi = {};
            if (!w.spi[part.type] || typeof w.spi[part.type] !== "object") {
              w.spi[part.type] = {};
            }
            w.spi[part.type][field] = value;
            return;
          }

          if (part.shape === "list") {
            const arr = w[part.key];
            if (!Array.isArray(arr) || parsed.index >= arr.length) return false;
            if (typeof arr[parsed.index] === "string") {
              const sigPin = getSignalPins(part)[0];
              arr[parsed.index] = {
                ...getDefaultProps(part),
                ...(sigPin && sigPin.field !== "." ? { [sigPin.field]: arr[parsed.index] } : {}),
                [field]: value,
              };
            } else if (arr[parsed.index] && typeof arr[parsed.index] === "object") {
              arr[parsed.index][field] = value;
            }
          } else if (part.shape === "single") {
            if (!w[part.key] || typeof w[part.key] !== "object") return false;
            w[part.key][field] = value;
          }
        },
        { affectsVhal: target.slot !== null, affectsScene: false, targetNodeId: nid }
      );
    }

    setSerial(uartName, targetNodeId = null) {
      const clean = String(uartName || "").trim();
      const nid = this.isMultiMode() ? targetNodeId || this.getActiveNodeId() : "main";
      const ns = this.isMultiMode() ? this.getNodeState(nid) : null;
      const curW = ns ? ns.vhal.wiring : this.vhal.wiring;
      if ((curW.serial || "") === clean) return false;
      return this._commitCommand(
        `Đổi Serial UART → ${clean || "Tự động"}`,
        () => {
          const w = ns ? ns.vhal.wiring : this.vhal.wiring;
          if (clean) w.serial = clean;
          else delete w.serial;
        },
        { affectsVhal: true, affectsScene: false, targetNodeId: nid }
      );
    }

    /**
     * Add or update a wire style / bend point or a decorative power wire (§16.5).
     */
    setWire(instId, role, { color = undefined, via = undefined, to = undefined } = {}) {
      const target = this.getInstance(instId);
      if (!target) return false;
      const nid = this._resolveInstanceNodeId(target);
      const affectsMcpVref =
        target.type === "mcp3008" &&
        (role === "vref" || role === "vcc") &&
        to !== undefined &&
        target.slot !== null &&
        target.slot !== undefined;
      return this._commitCommand(
        `Sửa dây ${target.name}.${role}`,
        () => {
          let entry = this.scene.wires.find((w) => w.inst === instId && w.role === role);
          if (!entry) {
            entry = { inst: instId, role };
            this.scene.wires.push(entry);
          }
          if (color !== undefined) entry.color = color;
          if (via !== undefined) entry.via = deepClone(via);
          if (to !== undefined) {
            if (to) entry.to = to;
            else delete entry.to;
          }
          if (affectsMcpVref) {
            this._syncMcp3008VrefInWiring(instId, nid);
          }
        },
        { affectsVhal: affectsMcpVref, affectsScene: true, targetNodeId: nid }
      );
    }

    /**
     * Phase F2 (§17.5): find STM32 I2C bus matching a single pin and its role ("scl" or "sda").
     * boards.json stores i2c_buses[bus] = [scl, sda].
     */
    findI2cBusForPinRole(role, pinName, profile = this.profile) {
      const buses = profile?.i2c_buses;
      if (!buses || typeof buses !== "object") return null;
      const clean = normPin(pinName);
      if (!clean) return null;
      const idx = role === "scl" ? 0 : role === "sda" ? 1 : -1;
      if (idx < 0) return null;
      for (const [busName, pair] of Object.entries(buses)) {
        if (Array.isArray(pair) && pair.length >= 2 && normPin(pair[idx]) === clean) {
          return busName;
        }
      }
      return null;
    }

    /**
     * Phase F2 (§17.5): connect an I2C instance pin ("sda" or "scl") to a board pin by clicking.
     * - STM32: selects bus matching (role, pinName); rejects invalid pins with an error message.
     *   If the other pin role was explicitly set to a different bus, rejects mismatch.
     * - ESP32: writes sda/scl directly via setInstancePin.
     */
    connectI2cPin(instId, role, pinName, targetNodeId = null) {
      const inst = this.getInstance(instId);
      if (!inst) return { ok: false, error: "Không tìm thấy linh kiện." };
      const crossErr = this._checkCrossBoard(inst, targetNodeId);
      if (crossErr) return { ok: false, error: crossErr };

      const part = this.getPartDef(inst.type);
      if (!part || part.shape !== "i2c" || (role !== "sda" && role !== "scl")) {
        const ok = this.setInstancePin(instId, role, pinName, targetNodeId);
        return { ok: Boolean(ok), error: ok ? null : this.lastError || "Không thể nối chân." };
      }

      const clean = normPin(pinName);
      if (!clean) {
        return this.disconnectWire(instId, role);
      }

      const nid = this._resolveInstanceNodeId(inst, targetNodeId);
      const prof = this.isMultiMode() ? this.getNodeProfile(nid) : this.profile;
      const buses = prof?.i2c_buses;
      if (!buses || typeof buses !== "object" || Object.keys(buses).length === 0) {
        // ESP32 (no fixed i2c_buses): write sda/scl directly
        const ok = this.setInstancePin(instId, role, clean, nid);
        return { ok: Boolean(ok), error: ok ? null : this.lastError || "Không thể nối chân I2C." };
      }

      const matchedBus = this.findI2cBusForPinRole(role, clean, prof);
      if (!matchedBus) {
        return {
          ok: false,
          error: `Chân ${clean} không thuộc bus I2C nào ở vai trò ${role.toUpperCase()}.`,
        };
      }

      // If instance is draft and already has the OTHER role pinned to a different bus, check match (§17.5)
      const otherRole = role === "sda" ? "scl" : "sda";
      if (inst.slot === null && inst.draft?.[otherRole]) {
        const otherBus = this.findI2cBusForPinRole(otherRole, inst.draft[otherRole], prof);
        if (otherBus && otherBus !== matchedBus) {
          const pair = buses[otherBus];
          const expectedPin = role === "scl" ? pair[0] : pair[1];
          return {
            ok: false,
            error: `Chân ${clean} thuộc ${matchedBus}, không khớp ${otherBus} đã chọn (${role.toUpperCase()} cần ${expectedPin}).`,
          };
        }
      }

      const ok = this.setI2cBus(matchedBus, instId, nid);
      return { ok: Boolean(ok), bus: matchedBus, error: ok ? null : this.lastError || null };
    }

    /**
     * Phase F2 (§17.5): disconnect either a decorative power wire or a signal wire in ONE Undo step.
     */
    disconnectWire(instId, role) {
      const target = this.getInstance(instId);
      if (!target) return { ok: false, error: "Không tìm thấy linh kiện." };
      const part = this.getPartDef(target.type);
      if (!part) return { ok: false, error: "Không tìm thấy định nghĩa linh kiện." };
      const nid = this._resolveInstanceNodeId(target);

      const isPowerWire = this.scene.wires.some((w) => w.inst === instId && w.role === role && w.to);
      if (isPowerWire) {
        const ok = this.removePowerWire(instId, role);
        return { ok: Boolean(ok), error: null };
      }

      const hadPin = Boolean(this.getInstancePinValue(target, role));
      if (!hadPin) return { ok: false, error: "Chân này chưa nối dây." };

      const ok = this._commitCommand(
        `Tháo dây ${target.name} (${role})`,
        () => {
          const inst = this.getInstance(instId);
          if (!inst) return false;
          const ns = this.isMultiMode() ? this.getNodeState(nid) : null;
          const w = ns ? ns.vhal.wiring : this.vhal.wiring;

          // Clean visual wire style entry for this (inst, role)
          this.scene.wires = this.scene.wires.filter((wr) => !(wr.inst === instId && wr.role === role));

          if (inst.slot === null || inst.slot === undefined) {
            if (inst.draft) delete inst.draft[role];
            if (this.isMultiMode() && (!inst.draft || Object.keys(inst.draft).length === 0)) {
              delete inst.node;
            }
            return;
          }

          const pinDef = getSignalPins(part).find((p) => p.role === role);
          if (pinDef && isOptionalSignalPin(part, pinDef)) {
            const parsedOpt = parseSlot(inst.slot);
            if (parsedOpt) {
              if (part.shape === "i2c" && w.i2c && typeof w.i2c === "object") {
                const devVal = w.i2c[part.type];
                if (devVal && typeof devVal === "object") {
                  delete devVal[role];
                  const hasRemaining = getSignalPins(part).some((sp) => !sp.bus && normPin(devVal[sp.role]));
                  if (!hasRemaining) {
                    w.i2c[part.type] = devVal.addr;
                  }
                }
                return;
              }
              if (part.shape === "list" && Array.isArray(w[part.key]) && w[part.key][parsedOpt.index] && typeof w[part.key][parsedOpt.index] === "object") {
                writeEntryPinField(w[part.key][parsedOpt.index], pinDef, "", part);
                return;
              }
              if (part.shape === "single" && w[part.key] && typeof w[part.key] === "object") {
                writeEntryPinField(w[part.key], pinDef, "", part);
                return;
              }
            }
          }

          const savedDraft = {};
          for (const sp of getSignalPins(part)) {
            if (sp.role !== role) {
              const cur = this.getInstancePinValue(inst, sp.role);
              if (cur) savedDraft[sp.role] = cur;
            }
          }
          const savedProps = {};
          for (const pr of part.props || []) {
            savedProps[pr.field] = this.getInstancePropValue(inst, pr.field);
          }
          const oldSlot = inst.slot;
          const oldNode = inst.node || nid;
          inst.slot = null;
          inst.draft = savedDraft;
          inst._draftProps = savedProps;
          if (this.isMultiMode() && Object.keys(savedDraft).length === 0) {
            delete inst.node;
          }
          this._removeSlotFromVhal(oldSlot, oldNode);
        },
        { affectsVhal: true, affectsScene: true, targetNodeId: nid }
      );
      return { ok: Boolean(ok), error: null };
    }

    removePowerWire(instId, role) {
      const exists = this.scene.wires.some((w) => w.inst === instId && w.role === role && w.to);
      if (!exists) return false;
      const target = this.getInstance(instId);
      const nid = target ? this._resolveInstanceNodeId(target) : this.getActiveNodeId();
      const affectsMcpVref =
        Boolean(target && target.type === "mcp3008" && (role === "vref" || role === "vcc") && target.slot != null);
      return this._commitCommand(
        `Gỡ dây nguồn ${role}`,
        () => {
          this.scene.wires = this.scene.wires.filter((w) => !(w.inst === instId && w.role === role && w.to));
          if (affectsMcpVref) {
            this._syncMcp3008VrefInWiring(instId, nid);
          }
        },
        { affectsVhal: affectsMcpVref, affectsScene: true, targetNodeId: nid }
      );
    }

    /* ---------- Phase F3 & F4 (§18 & §19): Objects, Primitives, Surface/Horn Mounts ---------- */

    _targetKey(target) {
      if (target === "board") return this.isMultiMode() ? `board:${this.getActiveNodeId()}` : "board";
      if (target?.kind === "board") {
        if (this.isMultiMode()) return `board:${target.nodeId || this.getActiveNodeId()}`;
        return "board";
      }
      if (target?.kind === "object") return `obj:${target.objId || target.id}`;
      const id = typeof target === "string" ? target : target?.instId || target?.id;
      return id ? `inst:${id}` : null;
    }

    _getItemByKey(key) {
      if (!key) return null;
      if (key === "board") return this.getBoardSceneEntry();
      if (key.startsWith("board:")) return this.getBoardSceneEntry(key.slice(6));
      if (key.startsWith("obj:")) return this.getObject(key.slice(4));
      if (key.startsWith("inst:")) return this.getInstance(key.slice(5));
      return null;
    }

    _getParentKeyOf(key) {
      const item = this._getItemByKey(key);
      const att = item?.attach;
      if (!att) return null;
      if (att.inst && att.mount === "horn") return `inst:${att.inst}`;
      if (att.object) return `obj:${att.object}`;
      return null;
    }

    _getSubtreeDepth(key, visited = new Set()) {
      if (!key || visited.has(key)) return 0;
      visited.add(key);
      let maxChild = 0;
      const allKeys = [
        "board",
        ...(this.scene.instances || []).map((i) => `inst:${i.id}`),
        ...this.getObjects().map((o) => `obj:${o.id}`),
      ];
      for (const k of allKeys) {
        if (this._getParentKeyOf(k) === key) {
          maxChild = Math.max(maxChild, 1 + this._getSubtreeDepth(k, visited));
        }
      }
      return maxChild;
    }

    /**
     * Validate that attaching `childKey` under `parentKey` creates no cycle and stays <= MAX_ATTACH_DEPTH (8) (§19.3).
     */
    canAttachHierarchy(childKey, parentKey) {
      if (!childKey || !parentKey) return { ok: false, error: "Đối tượng gắn không hợp lệ." };
      if (childKey === parentKey) return { ok: false, error: "Không thể tự gắn vào chính mình." };
      const seen = new Set([childKey]);
      let cur = parentKey;
      let ancestorDepth = 1;
      while (cur) {
        if (seen.has(cur)) {
          return { ok: false, error: "Không thể gắn thành vòng lặp (A gắn B, B gắn A)." };
        }
        seen.add(cur);
        cur = this._getParentKeyOf(cur);
        if (cur) ancestorDepth += 1;
      }
      const subDepth = this._getSubtreeDepth(childKey);
      if (ancestorDepth + subDepth > MAX_ATTACH_DEPTH) {
        return { ok: false, error: `Vượt quá độ sâu gắn tối đa ${MAX_ATTACH_DEPTH} tầng.` };
      }
      return { ok: true, error: null };
    }

    addObject(modelKey, { name = null, pos = null, rot = 0, anim = null } = {}) {
      const cleanModel = String(modelKey || "").trim();
      if (!cleanModel) return null;
      if (this.getObjects().length >= MAX_OBJECTS) return null;
      const spec = this.objectModels?.[cleanModel] || null;
      const sz = spec?.size || [120, 120, 120];
      let created = null;
      const ok = this._commitCommand(
        `Thêm vật thể ${name || spec?.name || cleanModel}`,
        () => {
          const usedIds = this._allUsedIds();
          const id = genShortId(usedIds, "o");
          const count = this.getObjects().filter((o) => o.model === cleanModel).length;
          const baseName = name || spec?.name || cleanModel;
          const objName = (count > 0 && !name ? `${baseName} ${count + 1}` : baseName).slice(0, 40);
          const placedPos = Array.isArray(pos) ? cleanPosArray(pos, true) : this.findFreeTablePos(sz[0], sz[2]);
          const obj = {
            id,
            model: cleanModel,
            name: objName,
            pos: placedPos,
            rot: cleanRotDeg(rot),
          };
          if (anim && typeof anim === "object" && Object.keys(anim).length > 0) {
            obj.anim = deepClone(anim);
          }
          this.getObjects().push(obj);
          this.selectedObjectId = id;
          this.selectedInstanceId = null;
          this.selectedBoard = false;
          created = obj;
        },
        { affectsVhal: false, affectsScene: true }
      );
      return ok ? created : null;
    }

    /**
     * Phase F4 (§19.2 & §19.2b): Add a procedural primitive (panel, block, bar) or visual-only part.
     * Places beside existing items on table if `pos` is omitted.
     */
    addPrimObject(primSpec, { name = null, pos = null, rot = 0, tilt = 0 } = {}) {
      if (this.getObjects().length >= MAX_OBJECTS) return null;
      const cleanPrim = cleanPrimObject(primSpec);
      if (!cleanPrim) return null;
      const err = validatePrimObject(cleanPrim);
      if (err) return null;

      let defaultName = "Vật liệu";
      if (cleanPrim.type === "panel") defaultName = cleanPrim.material === "acrylic" ? "Tấm mica" : "Tấm fomex";
      else if (cleanPrim.type === "bar") defaultName = "Thanh";
      else if (cleanPrim.type === "block") defaultName = "Khối";
      else if (cleanPrim.type === "visual") {
        const def = window.VhalVisualParts?.getVisualPartDef?.(cleanPrim.ref);
        defaultName = cleanPrim.label || def?.name || cleanPrim.ref;
      }

      const fp = this.getObjectFootprintSize({ prim: cleanPrim });
      const effD = Math.abs((Number(tilt) || 0) % 180) === 90 ? fp[1] : fp[2];

      let created = null;
      const ok = this._commitCommand(
        `Thêm ${name || defaultName}`,
        () => {
          const usedIds = this._allUsedIds();
          const id = genShortId(usedIds, "o");
          const count = this.getObjects().filter((o) => o.prim?.type === cleanPrim.type && o.prim?.ref === cleanPrim.ref).length;
          const baseName = name || defaultName;
          const objName = (count > 0 && !name ? `${baseName} ${count + 1}` : baseName).slice(0, 40);
          const placedPos = Array.isArray(pos) ? cleanPosArray(pos, true) : this.findFreeTablePos(fp[0], effD);
          const obj = {
            id,
            prim: cleanPrim,
            name: objName,
            pos: placedPos,
            rot: cleanRotDeg(rot),
          };
          if (Number(tilt)) obj.tilt = cleanRotDeg(tilt);
          this.getObjects().push(obj);
          this.selectedObjectId = id;
          this.selectedInstanceId = null;
          this.selectedBoard = false;
          created = obj;
        },
        { affectsVhal: false, affectsScene: true }
      );
      return ok ? created : null;
    }

    updateObjectPrim(objId, patch) {
      const target = this.getObject(objId);
      if (!target || !target.prim || !patch || typeof patch !== "object") return { ok: false, error: "Vật thể không có prim." };
      const merged = cleanPrimObject({ ...deepClone(target.prim), ...deepClone(patch), type: target.prim.type });
      const err = validatePrimObject(merged);
      if (err) return { ok: false, error: err };
      const ok = this._commitCommand(
        `Sửa thuộc tính ${target.name}`,
        () => {
          const obj = this.getObject(objId);
          if (!obj || !obj.prim) return false;
          obj.prim = merged;
        },
        { affectsVhal: false, affectsScene: true }
      );
      return { ok: Boolean(ok), error: null };
    }

    setObjectTilt(objId, tiltDeg) {
      const target = this.getObject(objId);
      if (!target) return false;
      const cleanTilt = cleanRotDeg(tiltDeg);
      if (cleanRotDeg(target.tilt) === cleanTilt) return false;
      return this._commitCommand(
        cleanTilt === 90 ? `Dựng đứng ${target.name}` : cleanTilt === 0 ? `Đặt nằm ${target.name}` : `Nghiêng ${target.name} ${cleanTilt}°`,
        () => {
          const obj = this.getObject(objId);
          if (!obj) return false;
          if (cleanTilt === 0) delete obj.tilt;
          else obj.tilt = cleanTilt;
        },
        { affectsVhal: false, affectsScene: true }
      );
    }

    duplicateObject(objId) {
      const src = this.getObject(objId);
      if (!src) return null;
      if (src.prim) {
        return this.addPrimObject(deepClone(src.prim), {
          name: `${src.name} (bản sao)`.slice(0, 40),
          rot: src.rot || 0,
          tilt: src.tilt || 0,
        });
      }
      return this.addObject(src.model, {
        name: `${src.name} (bản sao)`.slice(0, 40),
        rot: src.rot || 0,
      });
    }

    renameObject(objId, newName) {
      const clean = String(newName || "").trim().slice(0, 40);
      if (!clean) return false;
      const target = this.getObject(objId);
      if (!target || target.name === clean) return false;
      return this._commitCommand(
        `Đổi tên ${target.name} → ${clean}`,
        () => {
          const obj = this.getObject(objId);
          if (!obj) return false;
          obj.name = clean;
        },
        { affectsVhal: false, affectsScene: true }
      );
    }

    moveObject(objId, pos, rot = undefined) {
      const target = this.getObject(objId);
      if (!target) return false;
      const nextPos = cleanPosArray(pos, true);
      const nrot = rot !== undefined ? cleanRotDeg(rot) : cleanRotDeg(target.rot);
      if (
        target.pos?.[0] === nextPos[0] &&
        target.pos?.[1] === nextPos[1] &&
        (target.pos?.[2] ?? undefined) === (nextPos[2] ?? undefined) &&
        cleanRotDeg(target.rot) === nrot
      ) {
        return false;
      }
      return this._commitCommand(
        `Di chuyển ${target.name}`,
        () => {
          const obj = this.getObject(objId);
          if (!obj) return false;
          obj.pos = nextPos;
          obj.rot = nrot;
        },
        { affectsVhal: false, affectsScene: true }
      );
    }

    rotateObject(objId, deltaDeg = 90) {
      const target = this.getObject(objId);
      if (!target) return false;
      return this.moveObject(objId, target.pos, (target.rot || 0) + deltaDeg);
    }

    moveBoard(pos, rot = undefined, nodeId = null) {
      const cur = this.getBoardSceneEntry(nodeId);
      if (!cur) return false;
      const nextPos = cleanPosArray(pos, Boolean(cur.attach));
      const nrot = rot !== undefined ? cleanRotDeg(rot) : cleanRotDeg(cur.rot);
      if (cur.pos?.[0] === nextPos[0] && cur.pos?.[1] === nextPos[1] && cleanRotDeg(cur.rot) === nrot) {
        return false;
      }
      return this._commitCommand(
        "Di chuyển board",
        () => {
          const b = this.getBoardSceneEntry(nodeId);
          if (!b) return false;
          b.pos = nextPos;
          b.rot = nrot;
        },
        { affectsVhal: false, affectsScene: true }
      );
    }

    /**
     * Compute fallback 2D world position [x, y] recursively up multi-level attach chains
     * (handles mount_*, surface {at, normal, spin}, and servo horn!).
     */
    computeFallbackWorldPos(target, attach, _depth = 0) {
      if (!attach || _depth > MAX_ATTACH_DEPTH + 1) return [0, 0];
      if (isHornAttach(attach)) {
        const srv = this.getInstance(attach.inst);
        if (!srv) return [0, 0];
        if (srv.attach) return this.computeFallbackWorldPos({ kind: "inst", instId: srv.id }, srv.attach, _depth + 1);
        return [Math.round(Number(srv.pos?.[0]) || 0), Math.round(Number(srv.pos?.[1]) || 0)];
      }
      const obj = attach.object ? this.getObject(attach.object) : null;
      if (!obj) return [0, 0];
      const [ox, oy] = obj.attach
        ? this.computeFallbackWorldPos({ kind: "object", objId: obj.id }, obj.attach, _depth + 1)
        : [Number(obj.pos?.[0]) || 0, Number(obj.pos?.[1]) || 0];

      let lx = 0;
      let lz = 0;
      if (isSurfaceAttach(attach)) {
        lx = Number(attach.at?.[0]) || 0;
        lz = Number(attach.at?.[2]) || 0;
      } else if (attach.mount) {
        const meta = this.getObjectModelMeta(obj.model);
        const mount = (meta?.mounts || []).find(
          (m) => String(m.name || "").toLowerCase() === String(attach.mount || "").toLowerCase()
        );
        lx = Number(mount?.pos?.[0]) || 0;
        lz = Number(mount?.pos?.[2]) || 0;
      }
      const rad = (cleanRotDeg(obj.rot) * Math.PI) / 180;
      const cos = Math.cos(rad);
      const sin = Math.sin(rad);
      const wx = ox + lx * cos - lz * sin;
      const wy = oy + lx * sin + lz * cos;
      return [Math.round(wx), Math.round(wy)];
    }

    getMountOccupant(objId, mountName, excludeTarget = null) {
      if (!objId || !mountName) return null;
      const want = String(mountName).toLowerCase();
      const exKey = this._targetKey(excludeTarget);

      const ba = this.scene.board?.attach;
      if (exKey !== "board" && isMountAttach(ba) && ba.object === objId && String(ba.mount || "").toLowerCase() === want) {
        return { kind: "board", name: this.profile?.name || this.profile?.id || "Board" };
      }
      for (const inst of this.scene.instances || []) {
        if (exKey === `inst:${inst.id}`) continue;
        const ia = inst.attach;
        if (isMountAttach(ia) && ia.object === objId && String(ia.mount || "").toLowerCase() === want) {
          return { kind: "inst", instId: inst.id, inst, name: inst.name };
        }
      }
      for (const o of this.getObjects()) {
        if (exKey === `obj:${o.id}`) continue;
        const oa = o.attach;
        if (isMountAttach(oa) && oa.object === objId && String(oa.mount || "").toLowerCase() === want) {
          return { kind: "object", objId: o.id, obj: o, name: o.name };
        }
      }
      return null;
    }

    attachToMount(target, objId, mountName, { localPos = [0, 0, 0], localRot = 0 } = {}) {
      const obj = this.getObject(objId);
      if (!obj) return { ok: false, error: "Không tìm thấy vật thể đích." };
      const cleanMount = String(mountName || "").trim();
      if (!cleanMount.startsWith("mount_")) {
        return { ok: false, error: `Tên điểm gắn phải bắt đầu bằng mount_ (${cleanMount}).` };
      }
      const tKey = this._targetKey(target);
      const item = this._getItemByKey(tKey);
      if (!item) return { ok: false, error: "Không tìm thấy thiết bị cần gắn." };

      const hCheck = this.canAttachHierarchy(tKey, `obj:${objId}`);
      if (!hCheck.ok) return hCheck;

      const occupant = this.getMountOccupant(objId, cleanMount, target);
      if (occupant) {
        return {
          ok: false,
          error: `Điểm gắn ${cleanMount.replace(/^mount_/i, "")} đã có ${occupant.name}. Mỗi điểm gắn chỉ nhận 1 thiết bị.`,
        };
      }

      const labelName = tKey === "board" ? "Board" : item.name || tKey;
      const ok = this._commitCommand(
        `Gắn ${labelName} vào ${obj.name}.${cleanMount}`,
        () => {
          const cur = this._getItemByKey(tKey);
          if (!cur) return false;
          cur.attach = { object: objId, mount: cleanMount };
          cur.pos = cleanPosArray(localPos, true);
          cur.rot = cleanRotDeg(localRot);
        },
        { affectsVhal: false, affectsScene: true }
      );
      return { ok: Boolean(ok), error: ok ? null : "Không thể gắn." };
    }

    /**
     * Phase F4 (§19.3): Free-form surface attachment {object, at, normal, spin}.
     * Supports board, instance, and object targets (with cycle & depth <= 8 check).
     */
    attachToSurface(target, objId, { at, normal, spin = 0, localPos = [0, 0, 0], localRot = 0 } = {}) {
      const obj = this.getObject(objId);
      if (!obj) return { ok: false, error: "Không tìm thấy vật thể đích." };
      const tKey = this._targetKey(target);
      const item = this._getItemByKey(tKey);
      if (!item) return { ok: false, error: "Không tìm thấy đối tượng cần gắn." };

      const hCheck = this.canAttachHierarchy(tKey, `obj:${objId}`);
      if (!hCheck.ok) return hCheck;

      const cleanAt = [round3(at?.[0] || 0), round3(at?.[1] || 0), round3(at?.[2] || 0)];
      const cleanNormal = normalizeVec3(normal || [0, 1, 0]);
      const cleanSpin = cleanRotDeg(spin);
      const labelName = tKey === "board" ? "Board" : item.name || tKey;

      const ok = this._commitCommand(
        `Gắn ${labelName} lên mặt ${obj.name}`,
        () => {
          const cur = this._getItemByKey(tKey);
          if (!cur) return false;
          cur.attach = { object: objId, at: cleanAt, normal: cleanNormal, spin: cleanSpin };
          cur.pos = cleanPosArray(localPos, true);
          cur.rot = cleanRotDeg(localRot);
        },
        { affectsVhal: false, affectsScene: true }
      );
      return { ok: Boolean(ok), error: ok ? null : "Không thể gắn lên bề mặt." };
    }

    /**
     * Phase F4 (§19.5): Slide an already surface-attached item on the same surface (updates `at` & optional `spin`).
     */
    slideOnSurface(target, nextAt, nextSpin = undefined) {
      const tKey = this._targetKey(target);
      const item = this._getItemByKey(tKey);
      if (!item || !isSurfaceAttach(item.attach)) return { ok: false, error: "Đối tượng chưa gắn trên bề mặt." };
      const cleanAt = [round3(nextAt?.[0] || 0), round3(nextAt?.[1] || 0), round3(nextAt?.[2] || 0)];
      const cleanSpin = nextSpin !== undefined ? cleanRotDeg(nextSpin) : cleanRotDeg(item.attach.spin);
      if (
        item.attach.at[0] === cleanAt[0] &&
        item.attach.at[1] === cleanAt[1] &&
        item.attach.at[2] === cleanAt[2] &&
        cleanRotDeg(item.attach.spin) === cleanSpin
      ) {
        return { ok: false, error: null };
      }
      const labelName = tKey === "board" ? "Board" : item.name || tKey;
      const ok = this._commitCommand(
        `Trượt ${labelName} trên bề mặt`,
        () => {
          const cur = this._getItemByKey(tKey);
          if (!cur || !isSurfaceAttach(cur.attach)) return false;
          cur.attach.at = cleanAt;
          cur.attach.spin = cleanSpin;
        },
        { affectsVhal: false, affectsScene: true }
      );
      return { ok: Boolean(ok), error: null };
    }

    /**
     * Phase F4 (§19.3): Attach an object to a servo horn ({inst: servoId, mount: "horn"}).
     */
    attachObjectToHorn(objId, servoInstId, { localPos = [0, 0, 0], localRot = 0 } = {}) {
      const obj = this.getObject(objId);
      if (!obj) return { ok: false, error: "Không tìm thấy vật thể cần gắn." };
      const srv = this.getInstance(servoInstId);
      if (!srv || srv.type !== "servo") return { ok: false, error: "Chỉ gắn được vào trục (horn) của linh kiện servo." };

      const hCheck = this.canAttachHierarchy(`obj:${objId}`, `inst:${servoInstId}`);
      if (!hCheck.ok) return hCheck;

      const ok = this._commitCommand(
        `Gắn ${obj.name} vào trục ${srv.name}`,
        () => {
          const cur = this.getObject(objId);
          if (!cur) return false;
          cur.attach = { inst: servoInstId, mount: "horn" };
          cur.pos = cleanPosArray(localPos, true);
          cur.rot = cleanRotDeg(localRot);
        },
        { affectsVhal: false, affectsScene: true }
      );
      return { ok: Boolean(ok), error: ok ? null : "Không thể gắn vào trục servo." };
    }

    detachFromMount(target, worldPos = null, worldRot = undefined) {
      const tKey = this._targetKey(target);
      const curObj = this._getItemByKey(tKey);
      if (!curObj || !curObj.attach) return { ok: false, error: "Thiết bị chưa được gắn." };

      const resolvedPos = Array.isArray(worldPos)
        ? [Math.round(Number(worldPos[0]) || 0), Math.round(Number(worldPos[1]) || 0)]
        : this.computeFallbackWorldPos(target, curObj.attach);
      const parentObj = curObj.attach.object ? this.getObject(curObj.attach.object) : null;
      const resolvedRot =
        worldRot !== undefined ? cleanRotDeg(worldRot) : cleanRotDeg((curObj.rot || 0) + (parentObj?.rot || 0));

      const labelName = tKey === "board" ? "Board" : curObj.name || tKey;
      const ok = this._commitCommand(
        `Gỡ ${labelName}`,
        () => {
          const item = this._getItemByKey(tKey);
          if (!item || !item.attach) return false;
          delete item.attach;
          item.pos = resolvedPos;
          item.rot = resolvedRot;
        },
        { affectsVhal: false, affectsScene: true }
      );
      return { ok: Boolean(ok), pos: resolvedPos, error: null };
    }

    /**
     * Remove an object in ONE Undo step: detaches every attached board, instance, AND child object
     * preserving their current world positions; NEVER deletes any electrical instance or child object (§18.4, §19.3).
     */
    removeObject(objId, worldPosResolver = null) {
      const target = this.getObject(objId);
      if (!target) return false;

      // Resolve world positions BEFORE mutation
      const boardWorldPos =
        this.scene.board?.attach?.object === objId
          ? (typeof worldPosResolver === "function" ? worldPosResolver({ kind: "board" }) : null) ||
            this.computeFallbackWorldPos({ kind: "board" }, this.scene.board.attach)
          : null;

      const instWorldPositions = new Map();
      for (const inst of this.scene.instances || []) {
        if (inst.attach?.object === objId) {
          const wp =
            (typeof worldPosResolver === "function" ? worldPosResolver({ kind: "inst", instId: inst.id }) : null) ||
            this.computeFallbackWorldPos({ kind: "inst", instId: inst.id }, inst.attach);
          instWorldPositions.set(inst.id, wp);
        }
      }

      const childObjWorldPositions = new Map();
      for (const childObj of this.getObjects()) {
        if (childObj.id !== objId && childObj.attach?.object === objId) {
          const wp =
            (typeof worldPosResolver === "function" ? worldPosResolver({ kind: "object", objId: childObj.id }) : null) ||
            this.computeFallbackWorldPos({ kind: "object", objId: childObj.id }, childObj.attach);
          childObjWorldPositions.set(childObj.id, wp);
        }
      }

      return this._commitCommand(
        `Xóa vật thể ${target.name}`,
        () => {
          const idx = this.getObjects().findIndex((o) => o.id === objId);
          if (idx < 0) return false;
          const [removed] = this.getObjects().splice(idx, 1);

          if (this.scene.board?.attach?.object === objId) {
            delete this.scene.board.attach;
            this.scene.board.pos = cleanPosArray(boardWorldPos, false);
            this.scene.board.rot = cleanRotDeg((this.scene.board.rot || 0) + (removed.rot || 0));
          }

          for (const inst of this.scene.instances || []) {
            if (inst.attach?.object === objId) {
              delete inst.attach;
              const wp = instWorldPositions.get(inst.id) || cleanPosArray(removed.pos, false);
              inst.pos = cleanPosArray(wp, false);
              inst.rot = cleanRotDeg((inst.rot || 0) + (removed.rot || 0));
            }
          }

          for (const childObj of this.getObjects()) {
            if (childObj.attach?.object === objId) {
              delete childObj.attach;
              const wp = childObjWorldPositions.get(childObj.id) || cleanPosArray(removed.pos, false);
              childObj.pos = cleanPosArray(wp, false);
              childObj.rot = cleanRotDeg((childObj.rot || 0) + (removed.rot || 0));
            }
          }

          if (this.selectedObjectId === objId) {
            this.selectedObjectId = null;
          }
        },
        { affectsVhal: false, affectsScene: true }
      );
    }

    /**
     * Configure or clear pivot animation following a servo instance (§18.3, §18.4, §18.5).
     */
    setObjectAnim(objId, pivotName, followConfig) {
      const target = this.getObject(objId);
      if (!target) return { ok: false, error: "Không tìm thấy vật thể." };
      const cleanPivot = String(pivotName || "").trim();
      if (!cleanPivot.startsWith("pivot_")) {
        return { ok: false, error: `Tên bản lề phải bắt đầu bằng pivot_ (${cleanPivot}).` };
      }

      if (followConfig === null || followConfig === undefined) {
        const ok = this._commitCommand(
          `Bỏ liên kết ${cleanPivot}`,
          () => {
            const obj = this.getObject(objId);
            if (!obj || !obj.anim) return false;
            delete obj.anim[cleanPivot];
            if (Object.keys(obj.anim).length === 0) delete obj.anim;
          },
          { affectsVhal: false, affectsScene: true }
        );
        return { ok: Boolean(ok), error: null };
      }

      const inst = this.getInstance(followConfig.inst);
      if (!inst || inst.type !== "servo") {
        return { ok: false, error: "Bản lề chỉ theo được linh kiện kiểu servo." };
      }
      if (!isValidAnimMap(followConfig.map)) {
        return { ok: false, error: "Bảng ánh xạ map cần ít nhất 2 điểm [µs, độ] tăng dần theo µs." };
      }

      const cleanMap = followConfig.map.map((pt) => [Number(pt[0]), Number(pt[1])]);
      const ok = this._commitCommand(
        `Gắn chuyển động ${cleanPivot} theo ${inst.name}`,
        () => {
          const obj = this.getObject(objId);
          if (!obj) return false;
          if (!obj.anim || typeof obj.anim !== "object") obj.anim = {};
          obj.anim[cleanPivot] = {
            follow: {
              inst: inst.id,
              map: cleanMap,
            },
          };
        },
        { affectsVhal: false, affectsScene: true }
      );
      return { ok: Boolean(ok), error: ok ? null : "Không thể lưu anim." };
    }

    resetToBoardDefault() {
      if (!this.profile || !this.profile.wiring) return false;
      return this._commitCommand(
        "Khôi phục đấu dây mặc định board",
        () => {
          this.vhal = {
            board: this.profile.id,
            wiring: deepClone(this.profile.wiring),
          };
          this.scene = createEmptyScene();
          const activeSlots = this._extractActiveSlots(this.vhal.wiring, null);
          const usedIds = new Set();
          for (const slot of activeSlots) {
            if (slot === "ws2812" && this.isOnboardWs2812Wiring(this.vhal.wiring, this.profile)) continue;
            const part = this.getPartDefForSlot(slot);
            if (!part) continue;
            const id = genShortId(usedIds);
            usedIds.add(id);
            const parsed = parseSlot(slot);
            const defaultName =
              part.shape === "list" && parsed?.index !== null
                ? `${part.name} ${parsed.index + 1}`
                : part.name;
            this.scene.instances.push({
              id,
              type: part.type,
              name: defaultName.slice(0, 40),
              slot,
              pos: autoPositionForIndex(this.scene.instances.length),
              rot: 0,
            });
          }
          this.selectedInstanceId = null;
        },
        { affectsVhal: true, affectsScene: true }
      );
    }

    clearToEmptyCircuit() {
      if (!this.profile) return false;
      return this._commitCommand(
        "Xóa sạch linh kiện (mạch trống)",
        () => {
          const emptyWiring = {};
          for (const part of this.getParts()) {
            if (part.shape === "list") emptyWiring[part.key] = [];
            else if (part.shape === "single") emptyWiring[part.key] = false;
          }
          emptyWiring.i2c = false;
          this.vhal = {
            board: this.profile.id,
            wiring: emptyWiring,
          };
          this.scene = createEmptyScene();
          this.selectedInstanceId = null;
        },
        { affectsVhal: true, affectsScene: true }
      );
    }

    setIssuesAndConnections(issues, connections, nodeId = null) {
      if (this.isMultiMode()) {
        const ns = this.getNodeState(nodeId);
        if (ns) {
          ns.issues = Array.isArray(issues) ? deepClone(issues) : [];
          if (Array.isArray(connections)) {
            ns.connections = deepClone(connections);
          }
          this._syncActiveNodeMirror();
        }
      } else {
        this.issues = Array.isArray(issues) ? deepClone(issues) : [];
        if (Array.isArray(connections)) {
          this.connections = deepClone(connections);
        }
      }
      this._notify("check");
    }

    /**
     * Find instances whose part.feature is unsupported by the currently active emulator engine.
     */
    getUnsupportedInstances(engine, profile = this.profile, nodeId = null) {
      if (engine !== "emulator" || !profile?.emulator?.available) return [];
      const feats = new Set(Array.isArray(profile.emulator.features) ? profile.emulator.features : []);
      const unsupported = [];
      const multi = this.isMultiMode();
      const nid = multi ? nodeId || this.getActiveNodeId() : null;
      for (const inst of this.scene.instances) {
        if (multi && (inst.node || this.getFirstNodeId()) !== nid) continue;
        const part = this.getPartDef(inst.type);
        if (part?.feature && !feats.has(part.feature)) {
          unsupported.push({ inst, part });
        }
      }
      return unsupported;
    }

    _notify(reason, detail = null) {
      this.onChange({ reason, detail, store: this });
    }
  }

  window.ProjectStore = ProjectStore;
  window.VhalPartsFallback = FALLBACK_PARTS_CATALOG;
  window.VhalDs18b20Rom = ds18b20RomForIndex;
})();
