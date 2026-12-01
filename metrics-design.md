# 指标设计表与高基数审查（实验8）

## 1. 设计原则

1. **先问题后指标**：每个指标都要回答一个具体的运维问题，回答不了的不埋。
2. **类型语义正确**：只增不减用 Counter，可升可降用 Gauge，延迟分布用 Histogram。
3. **标签有界**：标签取值集合必须可枚举，禁止用户 ID、原始 URL、查询参数值、订单号。
4. **单位写进名字**：秒用 `_seconds`，字节用 `_bytes`，比例在 Dashboard 里用 `percentunit`。
5. **指标名不随环境漂移**：环境差异放 `job`/`instance` 标签，不拼进指标名。

## 2. 指标定义表

| 指标名 | 类型 | 单位 | 标签 | 目标问题 | 采集方式 |
| --- | --- | --- | --- | --- | --- |
| `http_requests_total` | Counter | 次 | `method`、`route`、`status` | 流量多大？错误占比多少？各接口谁最忙？ | HTTP 中间件，请求结束后 +1 |
| `http_request_duration_seconds` | Histogram | 秒 | `method`、`route` | 慢请求有多慢？p50/p95 是否劣化？ | 中间件用 `perf_counter` 计时 |
| `http_requests_in_progress` | Gauge | 个 | `method` | 当前是否堆积？并发是否打满？ | 进入中间件 +1，finally -1 |
| `app_info` | Gauge | 无量纲（恒 1） | `version` | 当前运行的是哪个版本？ | 启动时置 1 |
| `process_cpu_seconds_total` | Counter | CPU 秒 | `job`、`instance`（由 Prometheus 附加） | 进程消耗多少 CPU？ | Windows 自建 collector（psutil） |
| `process_resident_memory_bytes` | Gauge | 字节 | 同上 | 进程常驻内存多大？是否泄漏？ | 同上 |
| `process_open_handles` | Gauge | 个 | 同上 | 句柄是否异常增长？ | 同上（Windows 专用） |

### Histogram 桶设计

```
0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 5.0
```

- 正常接口基线 p95 ≈ 7.5ms，所以 5ms/10ms/25ms 桶能分辨常态差异。
- 实验注入 300ms 延迟，0.25/0.5 桶负责覆盖该区间，保证 p95 不被插值到离谱的值。
- 上限 5s 覆盖“几乎不可用”的极端情况，`/api/slow` 硬上限 2000ms 也落在桶内。

## 3. 高基数审查

| 候选标签 | 是否采用 | 原因 |
| --- | --- | --- |
| `method` | ✅ | GET/POST 等少量枚举值 |
| `route`（模板路由 `"/api/items/{item_id}"`） | ✅ | FastAPI `request.scope["route"].path`，天然有界 |
| `status`（`"200"`/`"500"`…） | ✅ | HTTP 状态码有限 |
| 原始 URL `"/api/items/1"`、`"/api/items/2"`… | ❌ | 每个 ID 一条时间序列，基数随数据增长 |
| 查询参数 `delay_ms` 的具体值 | ❌ | 取值连续，等同无限基数 |
| 用户 ID / 会话 ID / 订单号 | ❌ | 高基数且含隐私 |
| 异常消息文本 | ❌ | 文本不可枚举，易爆炸 |

代码层面的保证见 `app/main.py`：

```python
route = getattr(request.scope.get("route"), "path", "unmatched")
REQUESTS.labels(request.method, route, status).inc()
```

`route` 永远取路由模板，未匹配路径统一记为 `unmatched`，测试
`test_route_labels_contain_no_raw_ids` 与 `test_route_label_is_template_not_raw_id`
会回归这两条约束。

### 并发 Gauge 只用 `method` 标签的原因

路由信息必须等 `call_next` 返回后才知道。如果 `inc()` 时用 `route`、`dec()` 时才能确定
真实路由，会出现标签不一致导致 Gauge 永远不归零。因此并发数只按方法分组，牺牲一点维度
换取计数正确。

## 4. 问题 → 指标 → PromQL → 面板 → 阈值 → 预期动作

| 运维问题 | 指标 | PromQL | 面板 | 阈值/单位 | 预期动作 |
| --- | --- | --- | --- | --- | --- |
| 服务活着吗？ | `up` | `up{job="demo-app"}` | 服务状态 Stat | 0=DOWN 1=UP，红/绿映射 | UP=0 先看进程与端口 |
| 流量多大？集中在哪？ | `http_requests_total` | `sum by (route) (rate(http_requests_total{job="demo-app"}[1m]))` | 请求速率 | 次/秒（reqps） | 某路由突增先查调用方 |
| 错误多不多？ | `http_requests_total{status=~"5.."}` | `sum(rate(...{status=~"5.."}[2m])) / clamp_min(sum(rate(...[2m])), 0.001)` | 错误率 | 比例 0-1，5% 橙、20% 红 | 超 20% 查异常栈与依赖 |
| 慢在哪？ | `http_request_duration_seconds_bucket` | `histogram_quantile(0.95, sum by (le) (rate(..._bucket[5m])))` | p50/p95 | 秒（s），500ms 红线 | p95 升而 p50 平 → 少量慢请求 |
| 状态码构成？ | `http_requests_total` | `sum by (status) (rate(http_requests_total[1m]))` | 状态码堆叠 | 次/秒 | 4xx 多查客户端，5xx 多查服务端 |
| CPU 吃紧吗？ | `process_cpu_seconds_total` | `rate(process_cpu_seconds_total{job="demo-app"}[1m])` | 进程 CPU | CPU 秒/秒 ≈ 核数当量 | 持续高先看是否有忙循环 |
| 内存泄漏吗？ | `process_resident_memory_bytes` | `process_resident_memory_bytes{job="demo-app"}` | 进程内存 | 字节（bytes） | 单调上升且不回落要排查 |
| 是否堆积？ | `http_requests_in_progress` | `http_requests_in_progress{job="demo-app"}` | 并发请求 | 个（short） | 持续高位说明处理不过来 |

## 5. 单位与窗口取值的理由

- **请求速率窗口 1m**：5s 抓取间隔下，1m 约 12 个样本，既能快速响应又能压掉抖动。
- **错误率窗口 2m**：错误是低频事件，窗口太短会出现除零；用 `clamp_min(..., 0.001)`
  避免分母为 0 产生 `NaN` 或 `+Inf`。
- **分位数窗口 5m**：Histogram 分位数在样本少时不稳定，5m 兼顾稳定性与时效性；延迟注入
  实验结束后，p95 会在约 5 分钟内回落到基线，这一滞后必须在分析中说明。
- **告警 `for: 1m`**：单次抓取失败不应立即告警，1m 持续可过滤短抖动。
- **CPU 单位**：`rate(process_cpu_seconds_total[1m])` 表示每秒消耗多少 CPU 秒，数值 1 ≈
  占满 1 个逻辑核；它不是整机 CPU 百分比，Dashboard 标题已注明口径。
