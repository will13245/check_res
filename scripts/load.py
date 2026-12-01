"""受控负载脚本：只压测本机演示应用，限制并发与总请求数。

用法：
    python -m scripts.load --path /api/items --count 30 --concurrency 4
    python -m scripts.load --path "/api/slow?delay_ms=300" --count 20
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:8000"
ALLOWED_HOSTS = {"127.0.0.1", "localhost"}
MAX_TOTAL = 500  # 硬上限，防止误用成压测工具

SESSION = requests.Session()
SESSION.trust_env = False


def hit(path: str) -> int:
    try:
        response = SESSION.get(f"{BASE}{path}", timeout=10)
        return response.status_code
    except requests.RequestException:
        return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="本机受控负载")
    parser.add_argument("--path", default="/api/items")
    parser.add_argument("--count", type=int, default=30)
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--label", default="load")
    parser.add_argument("--out", default=str(ROOT / "artifacts" / "load.json"))
    args = parser.parse_args()

    if not BASE.startswith("http://127.0.0.1:8000"):
        print("[REJECTED] 只允许本机演示应用")
        return 2
    if args.count <= 0 or args.count > MAX_TOTAL:
        print(f"[REJECTED] count 必须在 1-{MAX_TOTAL}")
        return 2

    started = time.time()
    with ThreadPoolExecutor(max_workers=max(1, min(args.concurrency, 16))) as pool:
        statuses = list(pool.map(hit, [args.path] * args.count))
    elapsed = time.time() - started

    summary = {
        "label": args.label,
        "path": args.path,
        "count": args.count,
        "concurrency": args.concurrency,
        "elapsed_s": round(elapsed, 3),
        "status_counts": {str(code): statuses.count(code) for code in sorted(set(statuses))},
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(started)),
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    history = json.loads(out.read_text(encoding="utf-8")) if out.exists() else []
    history.append(summary)
    out.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
