from bridge.projects import slot_limit
import copy

import pytest

from bridge.grade import ScenarioError, describe, validate_scenario


def scenario(step):
    return {"version": 1, "tests": [{"name": "Kiểm tra", "steps": [step]}]}


@pytest.mark.parametrize("step,match", [
    ({"wait": 1, "unknown": 2}, "khóa lạ"),
    ({"wait": 1, "press": 0}, "1 hành động"),
    ({"hold": {"uart": "x"}, "for": 1}, "không dùng"),
    ({"hold": {"all": [{"any": [{"uart_re": "x"}]}]}, "for": 1}, "không dùng"),
    ({"btn": slot_limit("buttons"), "state": 1}, f"0..{slot_limit('buttons') - 1}"),
    ({"adc": slot_limit("adc"), "val": 0}, f"0..{slot_limit('adc') - 1}"),
    ({"adc": 0, "val": 4096}, "0..4095"),
    ({"expect": {"gpio": 8, "is": 0}}, "0..7"),
    ({"expect": {"oled": [128, 0], "is": 0}}, "0..127"),
    ({"expect": {"uart_re": "["}}, "regex sai"),
    ({"expect": {"pwm": 0, "min": 0}}, "pwm cần"),
    ({"period": {"gpio": 0}, "ms": 10, "tol": 0, "cycles": 0, "within": 20}, "cycles"),
])
def test_invalid_steps_report_test_and_step(step, match):
    with pytest.raises(ScenarioError, match=match) as error:
        validate_scenario(scenario(step))
    assert "test 1" in str(error.value) and "bước 1" in str(error.value)


@pytest.mark.parametrize("version", [0, 2, "1", True, None])
def test_invalid_version(version):
    data = scenario({"wait": 1})
    data["version"] = version
    with pytest.raises(ScenarioError, match="version"):
        validate_scenario(data)


@pytest.mark.parametrize("initial", [{"adc": []}, {"adc": {"oops": 0}}, {"btn": {str(slot_limit("buttons")): 1}}])
def test_invalid_initial_is_scenario_error(initial):
    data = scenario({"wait": 1})
    data["tests"][0]["initial"] = initial
    with pytest.raises(ScenarioError, match="test 1"):
        validate_scenario(data)


def test_descriptions_generated_in_vietnamese():
    assert describe({"wait": 10}) == "Chờ 10 ms"
    assert describe({"btn": 0, "state": 1}) == "Nhấn BTN0"
    assert describe({"adc": 1, "val": 2048}) == "Đặt ADC1 = 2048"
    assert describe({"wait": 10, "desc": "Mô tả của giảng viên"}) == "Mô tả của giảng viên"
