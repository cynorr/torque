# 独立图表模拟器

双击 start.command 或在仓库运行 `./simulator/start.command --speed 30`，打开 http://127.0.0.1:18765/ 并确认 SIM 标签。一个命令同时启动行情与网页；不需启动正式服务。

从仓库运行，复用根目录的 Python 3.12+ `.venv` 和 `requirements.txt`。首次启动可以由脚本安装缺失依赖。

模拟器默认读取最新runtime/days下的workspace（--workspace可覆盖），复制到临时目录后按Focus生成 Quote 及 Daily、5m、15m、30m 的 closed 与 open candle。共用生产调度、校验、整点 1h 聚合、指标与 UI。使用实例级交易时钟，closed 数据和名单写入临时目录，退出删除。模拟器新增证券使用模拟信息，独立于 Longbridge 和凭证。

参数：`--workspace`、`--symbols`（当前白名单子集）、`--port`、`--speed`、`--start`（ET 盘中，例如 2026-09-18T13:44:45）。30 倍时 5m 约 10 秒；休市自动跳到下一交易日。

不扩展故障注入、录制回放或真实数据回退。启动与隔离见[运行约束](../docs/shared/runtime.md#隔离运行)。

模拟器使用只读Monitor双图与共用MarketService；SIM标识常驻，模式切换禁用，不创建Schwab Runtime，不开放金融写入。
