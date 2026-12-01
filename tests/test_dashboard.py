"""Dashboard 测试（对应 PDF：≥6 项；面板、单位、Legend、阈值、无数据）。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DASHBOARD = json.loads((ROOT / "grafana" / "dashboards" / "demo-app.json").read_text(encoding="utf-8"))
PANELS = DASHBOARD["panels"]


def _panel(title_keyword: str) -> dict:
    for panel in PANELS:
        if title_keyword in panel["title"]:
            return panel
    raise AssertionError(f"找不到面板：{title_keyword}")


def test_dashboard_has_at_least_five_panels():
    assert len(PANELS) >= 5


def test_every_panel_has_datasource_uid():
    for panel in PANELS:
        assert panel["datasource"]["uid"] == "prometheus"


def test_up_panel_is_stat_with_value_mapping():
    panel = _panel("服务状态")

    assert panel["type"] == "stat"
    assert panel["targets"][0]["expr"].startswith("up{")
    mappings = panel["fieldConfig"]["defaults"]["mappings"][0]["options"]
    assert mappings["0"]["text"] == "DOWN"
    assert mappings["1"]["text"] == "UP"


def test_latency_panel_uses_histogram_quantile_and_seconds():
    panel = _panel("延迟分位数")
    exprs = [target["expr"] for target in panel["targets"]]

    assert any("histogram_quantile" in expr for expr in exprs)
    assert any("_bucket" in expr for expr in exprs)
    assert panel["fieldConfig"]["defaults"]["unit"] == "s"
    legends = {target["legendFormat"] for target in panel["targets"]}
    assert legends == {"p50", "p95"}


def test_memory_panel_unit_is_bytes():
    panel = _panel("常驻内存")

    assert panel["fieldConfig"]["defaults"]["unit"] == "bytes"
    assert "process_resident_memory_bytes" in panel["targets"][0]["expr"]


def test_error_panel_has_percent_unit_and_thresholds():
    panel = _panel("错误率")
    defaults = panel["fieldConfig"]["defaults"]

    assert defaults["unit"] == "percentunit"
    steps = defaults["thresholds"]["steps"]
    assert len(steps) >= 3
    assert {step["color"] for step in steps} >= {"green", "red"}


def test_every_query_panel_defines_legend_format():
    for panel in PANELS:
        for target in panel.get("targets", []):
            assert "legendFormat" in target, panel["title"]


def test_all_panels_have_unit_configured():
    for panel in PANELS:
        unit = panel["fieldConfig"]["defaults"].get("unit")
        assert unit, f"{panel['title']} 缺少单位"


def test_dashboard_declares_refresh_and_time_range():
    assert DASHBOARD["refresh"] == "5s"
    assert DASHBOARD["time"]["from"] == "now-15m"
