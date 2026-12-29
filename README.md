# Torque

个人美股工作台。Scan 筛选股票，Review 按周复盘，两者共用 Massive 日线和 [Alpaca 日内数据](docs/domains/alpaca.md)。Monitor 结合 Longbridge 与 Schwab 看盘交易。只读分析先查[本地数据与快照](docs/domains/data-access.md)，开发按 [AGENTS.md](AGENTS.md) 定位。

Scan 和 Monitor 的 [Index](docs/domains/watchlist.md#index) 共用市场参考。按住 [Q](docs/shared/chart-engine.md#hold-q) 临时查看 IXIC 日线。[人工 Scan 分层](docs/domains/filters.md#维护规则) 由后端维护。

Scan 的 [Research](docs/domains/watchlist.md#research) 显示已发布的下一交易日计划。见 [研究命令](docs/domains/research.md) 和 [选股与入场任务入口](planning/INDEX.md)。

## 启动

在仓库根目录使用 Python 3.12+。首次创建虚拟环境并安装依赖，已有环境直接使用最后一行。

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m data_service serve
```

默认 [Monitor](http://127.0.0.1:8888/)，可加 `--mode scan` 或 `--mode review`。同一 runtime 只运行一个实例。前台用 Ctrl+C 停止，关闭网页后后台继续运行。

- [配置与凭证](docs/shared/runtime.md#配置与凭证) · [Schwab 授权](docs/domains/holdings.md#重新授权)
- [macOS 自启动与重启](docs/shared/runtime.md#macos-登录自启动) · [离线模拟器](simulator/README.md)
- [Massive 维护与重算](docs/shared/runtime.md#massive-操作) · [接口与选择](docs/shared/transport.md)
