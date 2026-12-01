"""配置测试（对应 PDF：≥3 项；promtool、规则、数据源）。"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
PROMETHEUS_DIR = ROOT / "prometheus"
PROMTOOL = ROOT / "tools" / "prometheus-3.16.0.windows-amd64" / "promtool.exe"


def test_prometheus_config_is_valid_with_promtool():
    if not PROMTOOL.exists():
        pytest.skip("promtool 不存在（需先解压 Prometheus）")
    result = subprocess.run(
        [str(PROMTOOL), "check", "config", str(PROMETHEUS_DIR / "prometheus.yml")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "SUCCESS" in result.stdout


def test_rules_file_passes_promtool_and_has_three_alerts():
    if not PROMTOOL.exists():
        pytest.skip("promtool 不存在")
    result = subprocess.run(
        [str(PROMTOOL), "check", "rules", str(PROMETHEUS_DIR / "rules.yml")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
    )
    assert result.returncode == 0, result.stdout + result.stderr

    data = yaml.safe_load((PROMETHEUS_DIR / "rules.yml").read_text(encoding="utf-8"))
    names = {rule["alert"] for group in data["groups"] for rule in group["rules"]}
    assert names == {"AppDown", "HighErrorRate", "HighP95Latency"}


def test_scrape_target_and_interval():
    data = yaml.safe_load((PROMETHEUS_DIR / "prometheus.yml").read_text(encoding="utf-8"))

    assert data["global"]["scrape_interval"] == "5s"
    job = data["scrape_configs"][0]
    assert job["job_name"] == "demo-app"
    assert job["static_configs"][0]["targets"] == ["127.0.0.1:8000"]


def test_datasource_points_to_local_prometheus():
    path = ROOT / "grafana" / "provisioning" / "datasources" / "prometheus.yml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))

    source = data["datasources"][0]
    assert source["type"] == "prometheus"
    assert source["url"] == "http://127.0.0.1:9090"
    assert source["isDefault"] is True


def test_dashboard_file_is_valid_json_with_uid():
    data = json.loads((ROOT / "grafana" / "dashboards" / "demo-app.json").read_text(encoding="utf-8"))

    assert data["uid"] == "demo-app-observability"
    assert data["refresh"] == "5s"
    assert "now-15m" in data["time"]["from"]
