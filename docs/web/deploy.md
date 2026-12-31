--8<-- "deploy.zh.md"

## 协作会话限制

协作会话创建按客户端 IP 限速。达到容量时会先回收没有在线参与者的空会话；仍有在线参与者的会话不会被淘汰。可通过以下环境变量调整默认值：

| 环境变量 | 默认值 | 说明 |
|---|---:|---|
| `DATALAB_COLLAB_RATE_MAX_REQUESTS` | `10` | 一个限速窗口内每个客户端 IP 允许创建的会话数 |
| `DATALAB_COLLAB_RATE_WINDOW_SECONDS` | `60` | 滑动窗口时长（秒） |
| `DATALAB_COLLAB_MAX_LIVE_SESSIONS` | `1000` | 单进程最多保留的协作会话数 |
| `DATALAB_COLLAB_ENABLE_RATE_LIMIT` | 未设置 | 测试中设为 `1`，可在 `TESTING` 模式下显式启用限速 |

## 启用可选实时协作

协作默认关闭。设置 `DATALAB_ENABLE_COLLAB=1` 后使用 `create_app_with_socketio()` 工厂（返回 app/socketio 二元组），按[协作说明](collaboration.zh.md)创建单进程 WSGI 入口。普通 `create_app()` 不注册协作。当前注册表在进程内存中；重启丢失状态，不能直接套用普通应用的多 worker 命令。多进程需自行实现共享注册表，并配置粘性会话与消息队列。开发入口在非 debug 时仅允许回环地址，生产应使用支持 Socket.IO 的部署与代理配置。
