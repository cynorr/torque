# 交易回执、声音与连接状态

- **Backend** `data_service/schwab.py` · `data_service/schwab_backend.py` · `data_service/http_api.py`
- **Frontend** `ui/src/trade-feedback.ts`
- **Verify** `tests/test_schwab.py` · `tests/test_schwab_backend.py` · `ui/tests/trade.test.mjs`
- **Shared** [transport](../shared/transport.md) · [ui-primitives](../shared/ui-primitives.md)

## Trade Feedback

### 订单回执与状态确认

Torque 发起的新单、改单和撤单收到成功回执后立即弹出提示。回执只表示券商已受理请求。随后按回执中的订单 ID 跟踪现有 Orders 刷新，最多等待 15 秒，得到首次确认后结束。整单成交提醒独立于这个时间窗口。

| 操作 | 收到写入回执 | 券商确认 |
| --- | --- | --- |
| 新单 | Accepted | Working 或 Waiting |
| 改单 | Change accepted | 新订单进入有效状态后显示 Replaced |
| 撤单 | Canceling | 仅在券商返回 CANCELED 时显示 Canceled |

券商明确拒单或订单过期时显示 Rejected 或 Expired。订单从列表消失不能证明撤单成功。若确认先于写入回执到达，迟到的回执不会覆盖已确认的状态。

提示浮层覆盖右上角名单时钟区域，不改变布局、不抢焦点、不拦截点击。每张卡片显示股票、方向、股数、Stop 价或 Market 和状态。同一订单原位更新，最多同时显示两张。每次状态变化后 5 秒自动消失，补齐价格不延长显示时间。

### 失败与人工核对

- 请求失败显示 Failed。交易区 [Warning](../shared/ui-primitives.md#warning) 保留具体原因。已知离线时显示 Not sent · offline。金额、估算亏损、止损比例、价格和持仓数量校验提示使用后端返回的原因，金额和比例警告显示实际配置的上限。
- 写入结果未知显示 Unknown。交易区保留 Order result unknown，提供只读 Refresh orders 和人工核对后的清除操作。浮层消失不解除核对要求。
- 调整保护后减仓会提示核对剩余保护和成交。中途撤单后的失败或未知单独显示已请求撤销的订单 ID。

### 成交提醒与音效

账户整单成交时显示 Filled，后端按订单去重并播放一次双音。若成交推送先到，先展示已知字段，股票缺失时显示订单号。实际成交均价从该单成交明细补齐，触发价和预估价不充当成交价。部分成交只进入 Fills。切换视图不停止在线提醒，重连不补播弹窗和声音。

### 当天成交日志 Fills

Monitor 的 Holdings 标题旁显示 Fills，有成交时标出订单数。独立浮窗默认关闭，点空白、关闭按钮或按 Esc 收起。

从当前 Orders 读取正股和 ETF 的实际成交明细，按每笔成交的纽约自然日过滤，包含部分成交后撤单的记录。母子订单按订单 ID 去重，按最后成交时间倒序排列。每单汇总当天数量、金额和数量加权均价，多笔可展开。日志独立于持仓 FIFO、Sold Today 和通知记录，断线后随快照重建，无需保存通知历史。

### Schwab 连接状态

Schwab 连接状态只在 Holdings 账户净值旁显示一次，统一覆盖账户、订单和当天成交。Fills 浮窗不单独显示状态。Live 状态点与 EMA10 共用[主蓝](../shared/ui-primitives.md#color-palette)。悬停可查看最近消息及账户、订单的更新时间。音效播放失败时单独标明 Sound unavailable。

| 状态 | 含义 |
| --- | --- |
| Live | 本机连接正常、授权有效、账户活动已订阅、最近 40 秒有 Schwab 消息、REST 正常。账户和订单均在本次订阅后更新，且距今不超过 15 秒 |
| Syncing | 正在初始化或等待本次订阅后的账户和订单快照 |
| Delayed | 快照或消息过期、活动流中断或读取降级 |
| Offline | 本机断连、需要重新授权或首次读取失败 |

Live 只反映以上可观测状态，无法保证每个券商事件零延迟或无遗漏。其他行情源独立判断。断线时保留最后快照并标明连接状态，恢复后按新结果更新。

## 事件传递

[Trade Feedback](#trade-feedback) 沿用 Runtime 的账户活动和 Orders 刷新。Runtime 统一发布 `order_filled` 并异步发声，SchwabService 跟踪已受理动作的订单 ID，`http_api.py` 沿现有 WebSocket 发送瞬态 `trade_notice`。`trade.ts` 保留本次请求上下文，`trade-feedback.ts` 按订单合并回执与确认，从快照计算当天 Fills 和连接状态。无新存储或轮询。
