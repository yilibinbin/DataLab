--8<-- "deploy.zh.md"

## 协作会话限制

协作会话创建按客户端 IP 限速。达到容量时会先回收没有在线参与者的空会话；仍有在线参与者的会话不会被淘汰。可通过以下环境变量调整默认值：

| 环境变量 | 默认值 | 说明 |
|---|---:|---|
| `DATALAB_COLLAB_RATE_MAX_REQUESTS` | `10` | 一个限速窗口内每个客户端 IP 允许创建的会话数 |
| `DATALAB_COLLAB_RATE_WINDOW_SECONDS` | `60` | 滑动窗口时长（秒） |
| `DATALAB_COLLAB_MAX_LIVE_SESSIONS` | `1000` | 单进程最多保留的协作会话数 |
| `DATALAB_COLLAB_ENABLE_RATE_LIMIT` | 未设置 | 测试中设为 `1`，可在 `TESTING` 模式下显式启用限速 |
