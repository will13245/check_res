"""被监控的演示 Web 应用（实验8）。

暴露指标：
- http_requests_total{method,route,status}   Counter  请求计数
- http_request_duration_seconds{method,route} Histogram 延迟分布（秒）
- http_requests_in_progress{method,route}    Gauge    并发处理中请求
- app_info{version}                          Gauge    应用版本（恒为 1）
- process_cpu_seconds / process_resident_memory_bytes  进程资源（Windows 自建 collector）

标签只使用模板路由，不使用用户 ID、原始 URL 或查询参数值，避免高基数。
"""

from __future__ import annotations

import os
import sys
import time

import psutil
from fastapi import FastAPI, HTTPException, Request, Response
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    REGISTRY,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)
from prometheus_client.core import CounterMetricFamily, GaugeMetricFamily

APP_VERSION = os.getenv("APP_VERSION", "1.0.0")

REQUESTS = Counter(
    "http_requests_total",
    "HTTP 请求总数",
    ["method", "route", "status"],
)
LATENCY = Histogram(
    "http_request_duration_seconds",
    "HTTP 请求耗时（秒）",
    ["method", "route"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 5.0),
)
IN_PROGRESS = Gauge(
    "http_requests_in_progress",
    "正在处理中的 HTTP 请求数",
    ["method"],
)
APP_INFO = Gauge("app_info", "应用信息（值为 1）", ["version"])
APP_INFO.labels(APP_VERSION).set(1)


class WindowsProcessCollector:
    """原生 Windows 下 prometheus_client 不自动提供进程指标，这里补上。

    只在本进程内测量，不代表整机 CPU/内存。
    """

    def collect(self):
        process = psutil.Process()
        cpu = process.cpu_times()
        yield CounterMetricFamily(
            "process_cpu_seconds",
            "进程累计 CPU 秒数（user+system）",
            value=cpu.user + cpu.system,
        )
        yield GaugeMetricFamily(
            "process_resident_memory_bytes",
            "进程常驻内存字节数",
            value=process.memory_info().rss,
        )
        yield GaugeMetricFamily(
            "process_open_fds" if sys.platform != "win32" else "process_open_handles",
            "进程打开的文件/句柄数",
            value=process.num_handles() if sys.platform == "win32" else process.num_fds(),
        )


if sys.platform == "win32":
    REGISTRY.register(WindowsProcessCollector())

app = FastAPI(title="Metrics Demo App", version=APP_VERSION)

ITEMS = [
    {"id": 1, "name": "A4 笔记本", "stock": 50},
    {"id": 2, "name": "无线鼠标", "stock": 30},
    {"id": 3, "name": "USB 分线器", "stock": 0},
]


@app.middleware("http")
async def metrics_middleware(request: Request, call_next):
    # /metrics 自身不计入请求指标，避免自我污染
    if request.url.path == "/metrics":
        return await call_next(request)

    start = time.perf_counter()
    route = "unmatched"
    status = "500"
    # 并发计数只用 method 标签：路由要等 call_next 之后才能确定，
    # 若此处用 route 标签会导致 inc/dec 标签不一致、Gauge 失衡。
    IN_PROGRESS.labels(request.method).inc()
    try:
        response = await call_next(request)
        route = getattr(request.scope.get("route"), "path", "unmatched")
        status = str(response.status_code)
        return response
    finally:
        IN_PROGRESS.labels(request.method).dec()
        REQUESTS.labels(request.method, route, status).inc()
        LATENCY.labels(request.method, route).observe(time.perf_counter() - start)


@app.get("/")
def index():
    return {
        "service": "metrics-demo-app",
        "version": APP_VERSION,
        "endpoints": ["/api/items", "/api/items/{item_id}", "/api/slow", "/api/error", "/healthz", "/metrics"],
    }


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.get("/api/items")
def list_items():
    return {"items": ITEMS}


@app.get("/api/items/{item_id}")
def get_item(item_id: int):
    for item in ITEMS:
        if item["id"] == item_id:
            return item
    raise HTTPException(status_code=404, detail="item not found")


@app.get("/api/slow")
def slow(delay_ms: int = 0):
    """受控延迟，用于异常实验；限制在 0-2000ms，避免误用成压测接口。"""
    if delay_ms < 0 or delay_ms > 2000:
        raise HTTPException(status_code=400, detail="delay_ms 必须在 0-2000 之间")
    if delay_ms:
        time.sleep(delay_ms / 1000)
    return {"delayed_ms": delay_ms}


@app.get("/api/error")
def error(rate: int = 100):
    """按概率返回 500，用于验证错误率指标与告警。"""
    if rate < 0 or rate > 100:
        raise HTTPException(status_code=400, detail="rate 必须在 0-100 之间")
    if rate >= 100:
        raise HTTPException(status_code=500, detail="simulated failure")
    return {"simulated": False}


@app.get("/metrics", include_in_schema=False)
def metrics():
    return Response(content=generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})
