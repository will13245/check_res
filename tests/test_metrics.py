"""指标埋点测试（对应 PDF：≥6 项；Counter、Histogram、错误、/metrics 语义）。"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


def _metric_value(text: str, prefix: str) -> float:
    for line in text.splitlines():
        if line.startswith(prefix):
            return float(line.split()[-1])
    return 0.0


def test_metrics_endpoint_returns_text(client):
    response = client.get("/metrics")

    assert response.status_code == 200
    assert "text/plain" in response.headers["content-type"]
    assert "http_requests_total" in response.text


def test_counter_increases_after_request(client):
    before = _metric_value(
        client.get("/metrics").text,
        'http_requests_total{method="GET",route="/api/items",status="200"}',
    )
    client.get("/api/items")
    after = _metric_value(
        client.get("/metrics").text,
        'http_requests_total{method="GET",route="/api/items",status="200"}',
    )

    assert after == before + 1


def test_route_label_is_template_not_raw_id(client):
    client.get("/api/items/2")
    text = client.get("/metrics").text

    assert 'route="/api/items/{item_id}"' in text
    assert 'route="/api/items/2"' not in text


def test_metrics_request_is_not_counted(client):
    client.get("/metrics")
    text = client.get("/metrics").text

    assert 'route="/metrics"' not in text


def test_5xx_is_counted_with_template_route(client):
    before = _metric_value(
        client.get("/metrics").text,
        'http_requests_total{method="GET",route="/api/error",status="500"}',
    )
    client.get("/api/error")
    after = _metric_value(
        client.get("/metrics").text,
        'http_requests_total{method="GET",route="/api/error",status="500"}',
    )

    assert after == before + 1


def test_histogram_buckets_are_exposed(client):
    client.get("/api/items")
    text = client.get("/metrics").text

    assert "http_request_duration_seconds_bucket" in text
    assert 'le="0.005"' in text
    assert "http_request_duration_seconds_count" in text


def test_process_metrics_exist_on_windows(client):
    text = client.get("/metrics").text

    assert "process_cpu_seconds_total" in text
    assert "process_resident_memory_bytes" in text


def test_app_info_has_version_label(client):
    text = client.get("/metrics").text

    assert 'app_info{version="1.0.0"}' in text


def test_unmatched_path_counts_as_unmatched_route(client):
    client.get("/no-such-page")
    text = client.get("/metrics").text

    assert 'route="unmatched"' in text
