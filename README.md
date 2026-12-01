# check_res — 软件运行监控与可观测性平台（实验8）

一句话简介：给一个 FastAPI 演示应用做指标埋点，用 Prometheus 抓取与查询、用 Grafana 自主
设计 Dashboard，并通过受控负载/延迟/停机实验验证“从曲线读出现象、再给出有边界的诊断”。

- 仓库地址：https://github.com/will13245/check_res
- 课程：《开源软件与新技术》实验8 · 软件运行监控与可观测性平台
- 完成方式：个人独立完成

## 1. 目标用户、问题场景与功能清单

**目标用户**：需要判断 Web 服务“是否稳定、慢在哪、错在哪”的开发/运维人员。

**问题场景**：应用能启动不等于能稳定运行。没有指标时，只能等用户报错再翻日志；有了请求
计数、延迟分布、错误率、进程资源和 `up` 状态，才能回答“何时变慢、影响多大、哪个接口异常”。

**功能清单**：

- [x] `GET /metrics` 暴露 5 类指标：请求计数、延迟直方图、并发数、版本信息、进程 CPU/内存/句柄
- [x] Prometheus 每 5s 抓取一次，Targets 显示 `up=1`
- [x] 8 条 PromQL 覆盖 `up`/速率/错误率/p50/p95/CPU/内存
- [x] 3 条告警规则（`AppDown`、`HighErrorRate`、`HighP95Latency`），带 `for` 去抖
- [x] 自主设计 8 面板 Dashboard（单位、Legend、阈值、无数据状态齐全）
- [x] Grafana 数据源 provisioning + Dashboard JSON 导出/导入脚本
- [x] 受控异常：负载、300ms 延迟、100% 错误、停机 75s 与恢复
- [x] 32 项自动化测试（指标 9 / 配置 5 / PromQL 6 / Dashboard 9 / 异常恢复 3）
- [x] 一键启动/停止脚本（原生 Windows 路线，不依赖 Docker）

## 2. 技术栈与系统架构

| 层 | 组件 | 实测版本 |
| --- | --- | --- |
| 被监控应用 | FastAPI + uvicorn | 0.115.12 / 0.34.3 |
| 指标库 | prometheus-client | 0.22.1 |
| 进程指标 | psutil（Windows 自建 collector） | 7.0.0 |
| 采集与存储 | Prometheus（Windows amd64 ZIP） | **3.16.0** |
| 可视化 | Grafana OSS（Windows amd64 ZIP） | 13.2.1 |
| 脚本/测试 | Python、requests、PyYAML、httpx、pytest | Python 3.12 |

> 版本说明：课程指导书实测 Prometheus 3.14.0；本次下载链路受限，改用官方 3.16.0（TUNA
> 镜像），配置与 PromQL 完全兼容，故如实记录差异。

```mermaid
flowchart LR
    L[负载脚本 scripts/load.py] -->|HTTP 请求| A[演示应用 :8000]
    A -->|/metrics 文本指标| P[Prometheus :9090]
    P -->|TSDB prometheus/data| P
    P -->|规则评估 rules.yml| AL[告警: Pending/Firing/Resolved]
    G[Grafana :3000] -->|PromQL 查询| P
    G -->|8 面板 Dashboard| U[浏览器用户]
    S[scripts/query_check.py] -->|HTTP API| P
    D[scripts/load_dashboard.py] -->|导入 Dashboard / 健康检查| G
```

数据流：应用只暴露累计值，Prometheus 负责 `rate()` 与窗口聚合，Grafana 只查 Prometheus、
不直连应用。配置与 Dashboard 都可从仓库文件复现。

## 3. 环境要求与版本检查

- Windows 10/11（本次实测环境）、Python 3.11/3.12、Git 2.40+
- 端口 **8000**（应用）、**9090**（Prometheus）、**3000**（Grafana）空闲
- 无需 Docker

```powershell
# 检查 Python 版本（应输出 3.12.x）
python --version
# 检查端口占用（无输出表示空闲；有输出先执行 stop_stack.ps1）
Get-NetTCPConnection -LocalPort 8000,9090,3000 -State Listen -ErrorAction SilentlyContinue
# 检查 Git
git --version
```

## 4. 安装与初始化

```powershell
# 1) 创建虚拟环境（隔离依赖，避免污染全局 Python）
python -m venv .venv
# 2) 安装锁定依赖（版本见 requirements.txt）
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

```powershell
# 3) 下载并解压 Prometheus 3.16.0（Windows amd64）到 tools\prometheus-3.16.0.windows-amd64
#    官方地址：https://github.com/prometheus/prometheus/releases
# 4) 下载并解压 Grafana OSS 13.2.1（Windows amd64）到 tools\grafana-13.2.1
#    官方地址：https://grafana.com/grafana/download?platform=windows
# 5) 校验 Prometheus 配置与规则（SUCCESS 才算通过）
.\tools\prometheus-3.16.0.windows-amd64\promtool.exe check config .\prometheus\prometheus.yml
.\tools\prometheus-3.16.0.windows-amd64\promtool.exe check rules .\prometheus\rules.yml
```

`tools/`、`prometheus/data/`、`grafana/data/` 已在 `.gitignore` 中排除，不进仓库。

## 5. 运行与停止

### 5.1 一键启动（推荐）

```powershell
# 注入 Grafana 管理员密码：只放环境变量，不写进任何文件
$env:GRAFANA_ADMIN_PASSWORD = "你的实验密码"
# 启动应用(8000) + Prometheus(9090) + Grafana(3000)，PID 写入 .run\*.pid
.\scripts\start_stack.ps1
```

脚本会依次启动三个进程、等待 10 秒并打印健康检查结果。Prometheus 的工作目录被设为
`prometheus/`，这样 `rules.yml` 的相对路径才能正确解析。

### 5.2 导入 Dashboard（首次或重置后）

```powershell
# 密码同样从环境变量读取，避免出现在命令历史
$env:GRAFANA_PASSWORD = "你的实验密码"
# 等待 Grafana 就绪 -> 数据源健康检查 -> 导入 demo-app.json -> 回读面板数
.\.venv\Scripts\python.exe -m scripts.load_dashboard
```

预期输出：数据源健康检查 `OK`、Dashboard `uid=demo-app-observability`、回读面板数 `8`，
并生成 `artifacts/grafana_check.json`。

浏览器访问：

- 应用指标原文：http://127.0.0.1:8000/metrics
- Prometheus Targets：http://127.0.0.1:9090/targets （`demo-app` 应为 UP）
- Grafana Dashboard：http://127.0.0.1:3000/d/demo-app-observability （账号 admin）

### 5.3 停止

```powershell
# 按 .run\*.pid 停止三个进程，并兜底清理 3000 端口与 Grafana 插件子进程
.\scripts\stop_stack.ps1
```

## 6. 最小演示数据与完整 Demo 流程

最小演示数据：`app/main.py` 内置 3 条商品数据，`GET /api/items`、`GET /api/items/1` 即可
产生真实流量；无需外部数据库。

```powershell
# 基线：60 次、并发 6 的请求，然后采集一次 PromQL 快照
.\.venv\Scripts\python.exe -m scripts.load --path /api/items --count 60 --concurrency 6 --label baseline
.\.venv\Scripts\python.exe -m scripts.query_check --out artifacts\queries_baseline.json

# 详情接口：20 次、并发 4，制造路由 /api/items/{item_id} 的样本
.\.venv\Scripts\python.exe -m scripts.load --path /api/items/1 --count 20 --concurrency 4 --label detail

# 延迟异常：20 次 delay_ms=300 的请求，再采集快照（p95 应明显抬升）
.\.venv\Scripts\python.exe -m scripts.load --path "/api/slow?delay_ms=300" --count 20 --concurrency 4 --label delay300
.\.venv\Scripts\python.exe -m scripts.query_check --out artifacts\queries_delay.json

# 错误异常：12 次 100% 返回 500 的请求，再采集快照（5xx 比例应上升）
.\.venv\Scripts\python.exe -m scripts.load --path /api/error --count 12 --concurrency 3 --label errors
.\.venv\Scripts\python.exe -m scripts.query_check --out artifacts\queries_error.json
```

停机与恢复（手工，观察告警状态）：

1. 停掉应用进程（或执行 `Stop-Process` 结束 8000 端口进程），记录停机时刻。
2. 约 1 分钟后，Prometheus 的 `AppDown` 从 `pending` 变为 `firing`，`up=0`。
3. 重新启动应用，抓取恢复 `up=1`，告警回到 resolved。

完整演示流程与实测数据见 [docs/异常时间线与分析.md](docs/异常时间线与分析.md)。

## 7. 测试方法与结果

```powershell
# 运行全部 32 项测试（需应用、Prometheus、Grafana 已启动；未启动的用例会自动 skip）
.\.venv\Scripts\python.exe -m pytest -q
```

最近一次结果（`artifacts/tests/pytest.log`）：

```
32 passed, 1 warning in 27.83s
```

| 测试文件 | 数量 | 覆盖点 |
| --- | --- | --- |
| `tests/test_metrics.py` | 9 | Counter 递增、模板路由、`/metrics` 不计数、5xx、Histogram 桶、进程指标 |
| `tests/test_config.py` | 5 | promtool config/rules、抓取目标、数据源、Dashboard JSON |
| `tests/test_promql.py` | 6 | `up`、速率、错误率区间、p95 单位、内存、路由无原始 ID |
| `tests/test_dashboard.py` | 9 | ≥5 面板、数据源 uid、UP 映射、分位数与单位、阈值、Legend |
| `tests/test_experiment.py` | 3 | 负载三阶段、延迟抬 p95 不抬 p50、停机/恢复告警 |

证据文件：

- `artifacts/queries_baseline.json` / `queries_delay.json` / `queries_error.json`
- `artifacts/stop_down.json` / `stop_up.json`
- `artifacts/load.json`、`artifacts/grafana_check.json`
- `artifacts/tests/pytest.log`

已知问题：

- Windows 原生环境没有 `ProcessCollector`，进程指标由 `psutil` 自建 collector 提供，口径
  是“当前应用进程”，不是整机 CPU/内存。
- 延迟注入结束后，5m 窗口的 p95 需要约 5 分钟才回落到基线，属正常滞后。
- Grafana 13 首次启动会自动升级内置数据源插件；若插件 exe 被占用会报 `Access is denied`。
  本项目启动脚本设置 `GF_PLUGINS_PREINSTALL_DISABLED=true` 规避该问题。

## 8. 二次开发内容（与上游基线差异）

上游 Prometheus / Grafana / client_python 只提供采集、存储、图表和指标库能力，**不包含**
本项目的业务埋点与面板。本人实现的范围：

1. **应用埋点**：`app/main.py` 的中间件（`try/finally` 记录 5xx）、模板路由标签、
   Windows 进程 collector、受控延迟 `/api/slow` 与错误 `/api/error` 接口。
2. **采集与告警**：`prometheus/prometheus.yml`（5s 抓取）、`prometheus/rules.yml`（3 条告警
   与阈值理由）。
3. **可视化**：`grafana/dashboards/demo-app.json` 全部 8 个面板均为自主设计，未导入社区模板。
4. **自动化**：数据源 provisioning、Dashboard 导入校验脚本、负载脚本、一键启动/停止脚本。
5. **测试与文档**：5 个测试文件共 32 项；`metrics-design.md`、实验报告与异常分析。

## 9. 个人开发记录与贡献证据

- 开发过程与 Commit/Issue/PR 对照表：[docs/个人开发过程与Git证据.md](docs/个人开发过程与Git证据.md)
- 验收命令：

```powershell
# 查看分支与提交图（应能看到 feature 分支与 ≥5 个非合并提交）
git log --oneline --graph --decorate --all -n 30
# 查看提交作者统计
git shortlog -sne HEAD
```

## 10. 上游项目、第三方来源与许可证

| 项目 | 版本 | 许可证 | 链接 |
| --- | --- | --- | --- |
| Prometheus | 3.16.0 | Apache-2.0 | https://github.com/prometheus/prometheus |
| Grafana OSS | 13.2.1 | AGPL-3.0 | https://github.com/grafana/grafana |
| prometheus/client_python | 0.22.1 | Apache-2.0 | https://github.com/prometheus/client_python |

完整清单见 [NOTICE.md](NOTICE.md)。本仓库自有代码采用 [MIT](LICENSE)。

## 11. 安全注意事项与敏感配置

- **密码不落盘**：Grafana 管理员密码通过 `GRAFANA_ADMIN_PASSWORD` 环境变量注入；导入脚本
  从 `GRAFANA_PASSWORD` 读取，未提供时直接报错退出。
- **不提交运行时数据**：`tools/`、`prometheus/data/`、`grafana/data/`、`.run/`、`.venv/`
  均在 `.gitignore` 中排除。
- **压测边界**：`scripts/load.py` 总请求数硬上限 500、`/api/slow` 延迟范围 0-2000ms，仅对
  本机自有服务生效。
- **网络代理**：脚本内 `trust_env = False`，避免系统代理劫持 `127.0.0.1` 回环请求。

## 12. 功能截图

本仓库以可复现的 JSON/日志证据为主（见第 7 节）。如需截图，可按以下顺序采集：

1. Prometheus `/targets` 页面 `demo-app` 为 UP；
2. 浏览器打开 `http://127.0.0.1:8000/metrics` 展示原始指标；
3. Grafana Dashboard 全貌（8 面板）；
4. 执行延迟脚本时 p95 曲线抬升；
5. 停机期间 `up=0` 与 `AppDown` firing。

> 涉及账号、密钥或个人数据的画面须脱敏后再放入报告。

## 13. 课堂前后两个阶段的启动检查点

**课前基线**

- [x] 选择有修改与压测权限的自有 FastAPI 应用
- [x] 在 `metrics-design.md` 固定指标名/类型/单位/标签并完成高基数审查
- [x] 准备本地负载脚本并限制总请求数

**课中检查点（前半段）**

- [x] `/metrics` 可访问，五类指标齐全
- [x] `promtool check config/rules` 通过
- [x] Prometheus Targets 为 UP，`up{job="demo-app"}=1`
- [x] 8 条 PromQL 均有数据（见 `artifacts/queries_baseline.json`）

**课中检查点（后半段）**

- [x] Grafana 数据源健康检查 OK，Dashboard 8 个面板
- [x] 负载/延迟/错误/停机实验引起预期曲线变化
- [x] 告警 `AppDown` 经历 pending → firing → resolved

## 14. 端口、数据源、指标语义、窗口与清理速查

- 端口：应用 8000、Prometheus 9090、Grafana 3000
- 数据源 URL：`http://127.0.0.1:9090`，uid 固定为 `prometheus`（provisioning 指定）
- 指标语义：Counter 只增；Gauge 可升可降；Histogram 提供 `_bucket/_count/_sum` 与分位数
- PromQL 窗口：速率 1m、错误率 2m、分位数 5m、告警 `for: 1m`
- Dashboard 导入：`python -m scripts.load_dashboard`（overwrite=true，可重复执行）
- 异常脚本限制：总请求 ≤500、延迟 ≤2000ms、仅本机
- 清理：`.\\scripts\\stop_stack.ps1`；如需彻底重置，删除 `prometheus/data/` 与
  `grafana/data/grafana.db` 后重新启动并导入 Dashboard
