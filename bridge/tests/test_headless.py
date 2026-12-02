"""Optional real C integration, alongside the always-independent script tests."""

from fastapi.testclient import TestClient
import pytest

from bridge.compiler import ROOT, CompilationError, compile_code, find_compiler
from bridge.server import create_app
from bridge.tests.test_server import receive_until


@pytest.fixture(autouse=True)
def real_runtime():
    if not (ROOT / "c-runtime" / "src" / "vhal.c").is_file():
        pytest.skip("Real runtime is not installed")
    try:
        find_compiler()
    except CompilationError as exc:
        pytest.skip(str(exc))


FIRMWARE = r'''
#include "vhal.h"
int main(void) {
    vhal_init();
    for (;;) {
        vhal_gpio_write(0, vhal_button_read(0));
        vhal_pwm_write(1, (unsigned char)(vhal_adc_read(0) / 16));
        if (vhal_uart_available()) {
            char text[2] = {(char)vhal_uart_read(), 0};
            vhal_uart_print(text);
        }
        vhal_oled_clear();
        vhal_oled_pixel(0, 0, vhal_button_read(0));
        vhal_oled_flush();
        vhal_delay_ms(5);
    }
}
'''


def test_real_compile_error():
    with pytest.raises(CompilationError) as error:
        compile_code("int main(void) { definitely not valid C; }")
    assert error.value.stderr


def test_headless_real_firmware():
    app = create_app(warm_pool=False)
    with TestClient(app) as client, client.websocket_connect("/ws") as ws:
        assert ws.receive_json()["state"] == "stopped"
        result = client.post("/api/run", json={"code": FIRMWARE}).json()
        assert result["ok"], result
        receive_until(ws, lambda e: e["type"] == "ready")
        initial = receive_until(ws, lambda e: e["type"] == "oled")
        assert initial["layout"] == "row_major_msb"
        assert initial["data"] == "00" * 1024
        ws.send_json({"type": "btn", "id": 0, "state": 1})
        assert receive_until(ws, lambda e: e["type"] == "gpio" and e["val"] == 1)["pin"] == 0
        oled = receive_until(ws, lambda e: e["type"] == "oled")
        assert oled["w"] == 128 and oled["h"] == 64
        assert oled["data"] == "80" + "00" * 1023
        ws.send_json({"type": "adc", "ch": 0, "val": 2048})
        assert receive_until(ws, lambda e: e["type"] == "pwm" and e["duty"] == 128)["pin"] == 1
        ws.send_json({"type": "uart_rx", "text": 'A\n"\\'})
        text = ""
        while len(text) < 4:
            text += receive_until(ws, lambda e: e["type"] == "uart_tx")["text"]
        assert text == 'A\n"\\'
        process = app.state.runner.process
        assert client.post("/api/stop").json() == {"ok": True}
        assert process.returncode is not None
        assert receive_until(ws, lambda e: e.get("state") == "stopped")
