"""异常与恢复测试（对应 PDF：≥3 项；负载、延迟、停止与恢复）。

读取 artifacts/ 下真实实验记录；缺少记录时跳过，避免伪造结论。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / "artifacts"


def _load(name: str):
    path = ARTIFACTS / name
    if not path.exists():
        pytest.skip(f"缺少实验证据：{name}")
    return json.loads(path.read_text(encoding="utf-8"))


def _p95(payload) -> float:
    for item in payload["queries"]:
        if item["name"] == "p95 延迟" and item["values"]:
            return float(item["values"][0]["value"])
    raise AssertionError("未记录 p95")


def test_load_records_cover_three_phases():
    history = _load("load.json")
    labels = {entry["label"] for entry in history}

    assert {"baseline", "delay300", "errors"} <= labels
    errors = next(entry for entry in history if entry["label"] == "errors")
    assert errors["status_counts"].get("500") == errors["count"]


def test_delay_injection_raises_p95_but_not_p50():
    baseline = _load("queries_baseline.json")
    delay = _load("queries_delay.json")

    assert _p95(delay) > _p95(baseline) * 5
    p50 = {
        item["name"]: float(item["values"][0]["value"])
        for item in delay["queries"]
        if item["name"] == "p50 延迟" and item["values"]
    }
    assert p50["p50 延迟"] < 0.1  # 中位数基本不受少数慢请求影响


def test_stop_and_recover_are_recorded():
    down = _load("stop_down.json")
    up = _load("stop_up.json")

    assert down["up"] == ["0"]
    assert any(alert["name"] == "AppDown" and alert["state"] == "firing" for alert in down["alerts"])

    assert up["up"] == ["1"]
    assert up["alerts"] == []
