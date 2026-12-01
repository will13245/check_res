"""通过 Prometheus HTTP API 执行关键 PromQL，并记录单位/窗口说明。

用法：
    python -m scripts.query_check
    python -m scripts.query_check --out artifacts/queries_baseline.json
输出：控制台表格 + 指定 JSON（默认 artifacts/queries.json）
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
PROM = "http://127.0.0.1:9090"

SESSION = requests.Session()
SESSION.trust_env = False

QUERIES = [
    {
        "name": "服务状态 up",
        "promql": 'up{job="demo-app"}',
        "unit": "无量纲（1=UP，0=DOWN）",
        "window": "即时值",
        "question": "应用现在是否可被抓取？",
    },
    {
        "name": "总请求速率",
        "promql": 'sum(rate(http_requests_total{job="demo-app"}[1m]))',
        "unit": "次/秒",
        "window": "1m",
        "question": "整体流量多大？",
    },
    {
        "name": "分路由请求速率",
        "promql": 'sum by (route) (rate(http_requests_total{job="demo-app"}[1m]))',
        "unit": "次/秒",
        "window": "1m",
        "question": "流量集中在哪个接口？",
    },
    {
        "name": "5xx 错误率",
        "promql": 'sum(rate(http_requests_total{job="demo-app",status=~"5.."}[2m])) / clamp_min(sum(rate(http_requests_total{job="demo-app"}[2m])), 0.001)',
        "unit": "比例（0-1）",
        "window": "2m",
        "question": "错误占比是否超标？",
    },
    {
        "name": "p95 延迟",
        "promql": 'histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket{job="demo-app"}[5m])))',
        "unit": "秒",
        "window": "5m",
        "question": "慢请求有多慢？",
    },
    {
        "name": "p50 延迟",
        "promql": 'histogram_quantile(0.50, sum by (le) (rate(http_request_duration_seconds_bucket{job="demo-app"}[5m])))',
        "unit": "秒",
        "window": "5m",
        "question": "典型请求耗时多少？",
    },
    {
        "name": "进程 CPU",
        "promql": 'rate(process_cpu_seconds_total{job="demo-app"}[1m])',
        "unit": "CPU 秒/秒（≈核数当量）",
        "window": "1m",
        "question": "进程消耗了多少 CPU？",
    },
    {
        "name": "进程内存",
        "promql": 'process_resident_memory_bytes{job="demo-app"}',
        "unit": "字节",
        "window": "即时值",
        "question": "进程常驻内存多大？",
    },
]


def query(promql: str) -> list[dict]:
    response = SESSION.get(f"{PROM}/api/v1/query", params={"query": promql}, timeout=15)
    response.raise_for_status()
    payload = response.json()
    if payload.get("status") != "success":
        raise RuntimeError(payload)
    return payload["data"]["result"]


def main() -> int:
    parser = argparse.ArgumentParser(description="批量执行关键 PromQL 并记录单位/窗口")
    parser.add_argument("--out", default=str(ROOT / "artifacts" / "queries.json"))
    args = parser.parse_args()

    output = []
    for item in QUERIES:
        try:
            result = query(item["promql"])
            values = [
                {
                    "labels": series.get("metric", {}),
                    "value": series["value"][1],
                }
                for series in result
            ]
            item = {**item, "ok": True, "series_count": len(result), "values": values[:5]}
        except Exception as exc:  # noqa: BLE001 - 记录失败原因而不是中断
            item = {**item, "ok": False, "error": str(exc), "values": []}
        output.append(item)
        preview = item["values"][:3]
        print(f"[{'OK' if item['ok'] else 'FAIL'}] {item['name']}：{preview}")

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps({"generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "queries": output}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    failures = [item for item in output if not item["ok"]]
    print(f"完成：{len(output) - len(failures)}/{len(output)} 条查询有结果；已保存 {out}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
