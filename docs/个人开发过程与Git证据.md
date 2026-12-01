# 个人开发过程与 Git 证据对照表

- 仓库：https://github.com/will13245/check_res
- 分支：`main`（基线）← `feature/observability-dashboard`（全部开发）
- 提交作者：`cqwm <19153712503@163.com>`

## 1. 阶段与提交对照

| 阶段 | Commit | 说明 | 对应 Issue |
| --- | --- | --- | --- |
| 课前基线 | `f90fe64` | 初始化仓库：`.gitignore`、`LICENSE`、`NOTICE.md`、依赖锁定 | — |
| 核心功能 | `410ae4b` | 应用埋点：Counter/Histogram/Gauge、模板路由、Windows 进程 collector、受控延迟与错误接口 | #1 |
| 核心功能 | `1500211` | Prometheus 5s 抓取配置 + 3 条带 `for` 的告警规则 | #2 |
| 自主功能 | `06f093d` | 自主设计 8 面板 Dashboard + 数据源 provisioning（固定 uid） | #3 |
| 自主功能 | `d84355a` | 受控负载、PromQL 校验、Dashboard 导入、一键启动/停止脚本 | #2 #3 |
| 测试 | `ea95218` | 32 项测试（指标 9 / 配置 5 / PromQL 6 / Dashboard 9 / 异常恢复 3）+ 实测证据 | #1 #2 #3 |
| 文档 | `34daee2` | README、`metrics-design.md`、实验报告、异常时间线分析 | #1 #2 #3 |
| 文档 | `5e4df6c` 及后续 | 增加 Git 证据对照表并回填 PR #4 链接 | — |

> 非合并提交数：9 个，覆盖基线、核心功能、自主功能、测试、文档五类（`git log` 可核对）。

## 2. Issue 记录

| Issue | 主题 | 链接 |
| --- | --- | --- |
| #1 | 指标语义与高基数控制 | https://github.com/will13245/check_res/issues/1 |
| #2 | PromQL 窗口、错误率与告警阈值 | https://github.com/will13245/check_res/issues/2 |
| #3 | Dashboard 面板设计与异常时间线 | https://github.com/will13245/check_res/issues/3 |

## 3. Pull Request 与自我 Code Review

- PR #4：https://github.com/will13245/check_res/pull/4 （`feature/observability-dashboard` →
  `main`，自我 Code Review 已以评论形式留痕）
- 自审检查清单与结论见 PR 描述中的 “Self Review” 段落，摘要如下：

| 检查项 | 结论 |
| --- | --- |
| 指标类型是否与语义一致（Counter/Gauge/Histogram） | 通过：请求用 Counter，并发与内存用 Gauge，延迟用 Histogram |
| 标签是否含高基数值 | 通过：仅 method/route/status，route 为模板路径，测试固化 |
| `/metrics` 是否被自身计数 | 通过：中间件提前放行 `/metrics`，`test_metrics_request_is_not_counted` 覆盖 |
| 5xx 与异常路径是否计数 | 通过：`try/finally` 记录，`test_5xx_is_counted_with_template_route` 覆盖 |
| PromQL 单位与窗口是否明确 | 通过：8 条查询均带单位/窗口说明并落盘 `artifacts/queries_*.json` |
| 告警是否去抖 | 通过：3 条规则均带 `for: 1m`，停机实验验证 pending→firing→resolved |
| Dashboard 是否自主设计 | 通过：8 个面板均为自绘 JSON，无社区模板导入 |
| 数据源 uid 是否一致 | 通过：provisioning 固定 `uid: prometheus`，面板同 uid，回读 8 面板 |
| 密码是否硬编码 | 通过：Grafana 密码仅从环境变量读取，缺失时报错退出 |
| 异常脚本是否受限 | 通过：仅本机、总请求 ≤500、延迟 ≤2000ms |

## 4. 可复核命令与结果

```powershell
# 提交图（应看到 main 与 feature 两条分支、7+ 个非合并提交）
git log --oneline --graph --decorate --all -n 30
# 作者统计（应只显示个人身份）
git shortlog -sne HEAD
# 配置校验
.\tools\prometheus-3.16.0.windows-amd64\promtool.exe check config .\prometheus\prometheus.yml
.\tools\prometheus-3.16.0.windows-amd64\promtool.exe check rules .\prometheus\rules.yml
# 全量测试
.\.venv\Scripts\python.exe -m pytest -q
```

实测结果：

- `promtool check config` / `check rules`：`SUCCESS`
- `pytest -q`：`32 passed, 1 warning in 27.83s`（见 `artifacts/tests/pytest.log`）
- Dashboard 导入：数据源健康检查 OK、`uid=demo-app-observability`、回读 8 面板
  （见 `artifacts/grafana_check.json`）

## 5. 贡献范围声明

本仓库中本人编写的部分：`app/`、`prometheus/`、`grafana/`、`scripts/`、`tests/`、`docs/`、
`README.md`、`metrics-design.md`、`NOTICE.md`。Prometheus 与 Grafana 仅作为运行时依赖，
未修改其源码，也未把其二进制提交进仓库（见 `.gitignore`）。第三方来源与许可证见
[NOTICE.md](../NOTICE.md)。
