# HTTP 与 WebSocket

- **Backend** `data_service/http_api.py` · `data_service/workbench.py` · `data_service/chart_window.py`
- **Frontend** `ui/src/api.ts` · `ui/src/main.ts`
- **Verify** `tests/test_scan_integration.py` · `tests/test_charts.py`

## HTTP 路由与消息入口

同源 HTTP 提供静态资源和只读图表。`GET /v1/scan?mode=...` 读取指定模式的名单快照。`GET /v1/chart` 接受 `mode`、`symbol`、`timeframe`、`limit`、`page` 或 `at`，`only=1` 只返回指定周期。页编号从最新端的 0 开始，响应窗口带原序列偏移和总根数。未指定 `limit` 时返回完整图表，用于诊断和按键预览。读接口保持原调度优先级。

| 接口 | 内容 |
| --- | --- |
| GET /health | 当前模式、Quote连接、待处理任务/错误 |
| GET /v1/scan | 当前名单、日期、偏好、模式及适用的实时报价状态 |
| POST /v1/mode | 按 `mode` 切换 `scan`、`monitor` 或 `review` |
| POST /v1/scan | 选择日期`{"date":"D"}`；补齐并打开最新可用日`{"generate":true}`；指定日重算只用 CLI |
| POST /v1/preferences | 只接受 `activeList`，额外字段拒绝。Tag 仅返回展示元数据，条件留在后端 |
| POST /v1/list | 查询、新增、删除、拖动、Keep、置顶/取消/置顶区调序；两模式共用三列表/主 section 移动 |
| GET /v1/chart?symbol=PAYS.US&timeframe=1h | 只读图表。`limit` 选择短窗，`timeframe=1d` 只读 Daily |
| GET /v1/universe、/v1/quotes、/v1/bars、/v1/readiness | Monitor诊断 |
| GET /v1/schwab | 原生账户、订单、持仓和历史派生；只读已成功快照 |
| WS /v1/stream | 唯一图表/名单更新通道 |

## 选择与版本

`index_rows` 独立于 `board`。参考行使用 `index:IXIC` 等图表键，GET 和 WS 只接受当前目录成员。传给 Longbridge 前解析真实代码。参考键不送往 Schwab、公司资料或交易接口。

当前选择及后续更新走 `/v1/stream`。`select` 携带 symbol、timeframe、request_id、mode、source 和短窗 limit，可附 `run_id` 与已缓存周期的 revisions。服务端核对 `run_id` 后立即唤醒发送。Scan 和 Monitor 约 5 Hz 推送图表预览、约 1 Hz 推送名单。Scan 日线使用 daily_revision。分时按股票发布 intraday_revisions，intraday_loading 和 intraday_error 表示后台任务状态。已有分时数据的图表只显示本股覆盖警告。分时窗口独立就绪后按版本发送。Review 按版本推送，独立读取周期完成时唤醒发送，无更新时每五秒发心跳。名单推送独立于选中 Symbol，图表更新校验模式、来源、请求和连接身份。

名单与图表使用 `history_id` 标识可复用的行情上下文，切模式后的 `run_id` 可独立变化。Monitor 使用 ChartCache 的进程内递增版本，移出 symbol 时释放序列。浏览器预热当前模式名单及其他入口。`chart-viewport.ts` 以可见时间定位换版所需的页，齐备后一次提交同版本窗口。常规视图与 F 预览共用图表的原生横向手势和历史窗口读取。Review 在已有完整指标缓存上保留当前股票正在使用的历史序列，并合并同版本的并发读取。显示规则见 [图表预读与历史窗口](chart-history.md#chart-preloading-and-historical-windows)。

## 状态与写入

名单快照带 app_mode、date、dates、preferences、mock。历史 Scan 与 `--symbols` 限定运行禁写。写入校验同源 Origin，body 上限 64 KiB。名单请求体见[名单动作](../domains/list-interactions.md#名单动作)，券商请求见[交易接口](../domains/orders.md#实现入口与接口)。

Scan 的 GET /v1/scan 与 WS list 在 board 外单列 [research](../domains/watchlist.md#research)。POST /v1/list [批量操作](../domains/list-interactions.md#bot-批量操作)对每股复用研究校验。单股从研究加入时只接受 add、list_name=focus、ticker 和 research（version、source、run_id），不指定 section。后端核对工作区版本、选中日期、来源批次、归属、屏蔽和可编辑性。名单外推荐先从本机 Daily 补齐特征，异步完成后复查版本，再统一保存和重分类。

list_state使用schwab字段传递原生账户快照，trading_enabled表达是否启用券商交易接入，Monitor看图不依赖该开关。GET /v1/schwab读取相同成功快照；schwab_quote推送Bid/Ask，保留symbol/request_id/mode/source身份校验。真实金融请求继续使用/v1/trade/orders/...，由原网关单次执行，未知结果不自动重发。
