"""把自主 Dashboard 导入 Grafana 并校验数据源与面板。

用法（密码通过环境变量注入，避免写入代码或命令历史）：
    $env:GRAFANA_PASSWORD = "你的实验密码"
    python -m scripts.load_dashboard
输出：artifacts/grafana_check.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
GRAFANA = "http://127.0.0.1:3000"

SESSION = requests.Session()
SESSION.trust_env = False


def main() -> int:
    parser = argparse.ArgumentParser(description="导入并校验 Grafana Dashboard")
    parser.add_argument("--user", default=os.getenv("GRAFANA_USER", "admin"))
    parser.add_argument("--password", default=os.getenv("GRAFANA_PASSWORD", ""))
    args = parser.parse_args()

    if not args.password:
        print("[FAIL] 未提供 Grafana 密码：请设置环境变量 GRAFANA_PASSWORD 或传入 --password")
        return 2

    deadline = time.time() + 120
    while time.time() < deadline:
        try:
            SESSION.get(f"{GRAFANA}/api/health", timeout=3).raise_for_status()
            break
        except Exception:
            time.sleep(2)
    else:
        print("[FAIL] Grafana 未就绪")
        return 2

    auth = (args.user, args.password)
    dashboard = json.loads(
        (ROOT / "grafana" / "dashboards" / "demo-app.json").read_text(encoding="utf-8")
    )

    datasources = SESSION.get(f"{GRAFANA}/api/datasources", auth=auth, timeout=10).json()
    prom = next((item for item in datasources if item["type"] == "prometheus"), None)
    if prom is None:
        print("[FAIL] 未找到 Prometheus 数据源")
        return 3
    print(f"[OK] 数据源：{prom['name']} -> {prom['url']}")

    health = SESSION.get(f"{GRAFANA}/api/datasources/uid/{prom['uid']}/health", auth=auth, timeout=15)
    print(f"[{'OK' if health.status_code == 200 else 'WARN'}] 数据源健康检查：{health.text[:120]}")

    payload = {"dashboard": dashboard, "overwrite": True, "message": "lab8 provisioning"}
    response = SESSION.post(f"{GRAFANA}/api/dashboards/db", json=payload, auth=auth, timeout=20)
    if response.status_code != 200:
        print(f"[FAIL] 导入失败：{response.status_code} {response.text[:200]}")
        return 4
    imported = response.json()
    print(f"[OK] Dashboard 已导入：uid={imported['uid']} version={imported['version']}")

    fetched = SESSION.get(
        f"{GRAFANA}/api/dashboards/uid/{dashboard['uid']}", auth=auth, timeout=10
    ).json()
    panels = fetched["dashboard"]["panels"]
    print(f"[OK] 回读面板数：{len(panels)}")

    result = {
        "checked_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "datasource": {"name": prom["name"], "url": prom["url"], "uid": prom["uid"]},
        "datasource_health_status": health.status_code,
        "dashboard_uid": imported["uid"],
        "dashboard_version": imported["version"],
        "panel_count": len(panels),
        "panel_titles": [panel["title"] for panel in panels],
    }
    out = ROOT / "artifacts" / "grafana_check.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"已保存：{out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
