"""PromQL 测试（对应 PDF：≥6 项；rate、错误率、p95、资源、up）。

需要 Prometheus（127.0.0.1:9090）与应用（127.0.0.1:8000）已启动，否则跳过。
"""

from __future__ import annotations

import time

import pytest
import requests

PROM = "http://127.0.0.1:9090"
APP = "http://127.0.0.1:8000"

SESSION = requests.Session()
SESSION.trust_env = False


def _query(expr: str) -> list[dict]:
    response = SESSION.get(f"{PROM}/api/v1/query", params={"query": expr}, timeout=15)
    response.raise_for_status()
    return response.json()["data"]["result"]


@pytest.fixture(scope="module", autouse=True)
def require_live_stack():
    try:
        SESSION.get(f"{PROM}/-/ready", timeout=3).raise_for_status()
    except Exception:
        pytest.skip("Prometheus 未启动")
    try:
        SESSION.get(f"{APP}/healthz", timeout=3).raise_for_status()
    except Exception:
        pytest.skip("演示应用未启动")


def _generate_traffic(count: int = 15) -> None:
    for _ in range(count):
        SESSION.get(f"{APP}/api/items", timeout=5)


def test_up_is_one():
    result = _query('up{job="demo-app"}')

    assert result
    assert result[0]["value"][1] == "1"


def test_request_rate_has_value_after_traffic():
    _generate_traffic()
    time.sleep(8)
    result = _query('sum(rate(http_requests_total{job="demo-app"}[1m]))')

    assert result
    assert float(result[0]["value"][1]) > 0


def test_error_ratio_between_zero_and_one():
    result = _query(
        'sum(rate(http_requests_total{job="demo-app",status=~"5.."}[2m])) '
        '/ clamp_min(sum(rate(http_requests_total{job="demo-app"}[2m])), 0.001)'
    )

    for series in result:
        value = float(series["value"][1])
        assert 0.0 <= value <= 1.0


def test_p95_latency_unit_is_seconds():
    _generate_traffic(5)
    time.sleep(6)
    result = _query(
        'histogram_quantile(0.95, sum by (le) '
        '(rate(http_request_duration_seconds_bucket{job="demo-app"}[5m])))'
    )

    assert result
    p95 = float(result[0]["value"][1])
    assert 0.0 <= p95 < 10.0


def test_process_memory_is_positive():
    result = _query('process_resident_memory_bytes{job="demo-app"}')

    assert result
    assert float(result[0]["value"][1]) > 0


def test_route_labels_contain_no_raw_ids():
    _generate_traffic(3)
    for _ in range(3):
        SESSION.get(f"{APP}/api/items/1", timeout=5)
    time.sleep(6)
    result = _query('sum by (route) (rate(http_requests_total{job="demo-app"}[2m]))')
    routes = {series["metric"].get("route") for series in result}

    assert "/api/items/{item_id}" in routes
    assert "/api/items/1" not in routes
