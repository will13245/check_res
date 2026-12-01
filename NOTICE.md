# 第三方组件、来源与许可证清单

本仓库使用成熟开源项目作为监控平台组件。下列软件**不随仓库分发**，由使用者按 README
下载官方发行包，仓库只保存本人编写的配置、脚本与文档。

## 运行时组件

| 组件 | 版本（实测） | 用途 | 来源 | 许可证 |
| --- | --- | --- | --- | --- |
| Prometheus | 3.16.0（Windows amd64） | 指标抓取、时序存储、PromQL、告警规则 | https://github.com/prometheus/prometheus | Apache-2.0 |
| Grafana OSS | 13.2.1（Windows amd64） | 数据源接入与 Dashboard 可视化 | https://github.com/grafana/grafana | AGPL-3.0 |
| prometheus_client (Python) | 0.22.1 | 应用侧 Counter/Histogram/Gauge 暴露 | https://github.com/prometheus/client_python | Apache-2.0 |

> 说明：课程指导书实测版本为 Prometheus 3.14.0。本次因下载链路限制改用官方 3.16.0，
> 配置与查询语法完全兼容，README 中已如实记录实际版本。

## Python 依赖

| 包 | 版本 | 用途 | 许可证 |
| --- | --- | --- | --- |
| fastapi | 0.115.12 | 被监控 Web 应用框架 | MIT |
| uvicorn | 0.34.3 | ASGI 服务器 | BSD-3-Clause |
| prometheus-client | 0.22.1 | 指标暴露 | Apache-2.0 |
| psutil | 7.0.0 | Windows 进程 CPU/内存/handle 采集 | BSD-3-Clause |
| requests | 2.32.x | 负载与查询脚本 | Apache-2.0 |
| PyYAML | 6.0.2 | 配置测试解析 | MIT |
| httpx | 0.28.1 | FastAPI TestClient 依赖 | BSD-3-Clause |
| pytest | 8.x | 测试框架 | MIT |

直接依赖见 `requirements.txt`，完整依赖树锁定见 `requirements.lock.txt`（pip freeze 生成）。

## 本人原创内容

- `app/main.py`：指标埋点、模板路由标签、Windows 进程 collector、受控延迟/错误接口。
- `prometheus/`：抓取配置与 3 条告警规则。
- `grafana/dashboards/demo-app.json`：自主设计的 8 面板 Dashboard（非导入社区模板）。
- `grafana/provisioning/`：数据源自动 provisioning。
- `scripts/`：负载、查询校验、Dashboard 导入、一键启动/停止脚本。
- `tests/`：32 项自动化测试。
- `docs/`：实验报告、异常时间线、开发过程记录。

## 许可证合规说明

- Grafana OSS 为 AGPL-3.0：本仓库不修改、不重分发 Grafana 源码或二进制；仅通过 HTTP API
  与 provisioning 文件对接。若通过网络对外提供修改后的 Grafana 服务，需自行履行 AGPL 的
  源码提供义务。
- Prometheus 为 Apache-2.0：本仓库保留其 NOTICE/许可证要求，配置文件为本人原创。
- 未复制任何社区 Dashboard JSON；`demo-app.json` 的面板、查询、单位与阈值均由本人设计。
