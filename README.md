# Typhoon API

基于 FastAPI 的西北太平洋台风数据服务。服务定时读取中央气象台台风网公开数据，转换为统一 JSON API，并在上游暂时不可用时使用本地缓存。

本仓库仅包含后端能力，不包含地图网页或其他前端资源。

## API

- `GET /`：服务入口信息。
- `GET /api/health`：服务状态、缓存状态和最近错误。
- `GET /api/typhoons`：台风列表、活动台风详情及缓存更新时间；每个 IP 每分钟最多 60 次。
- `GET /api/typhoons/{id}`：按中央气象台台风 ID 获取详情；每个 IP 每分钟最多 20 次。
- `POST /api/refresh`：立即刷新上游数据，仅允许服务器环回地址调用。
- `GET /docs`：Swagger API 文档。
- `GET /openapi.json`：OpenAPI 定义。

服务启用了开放 CORS，允许浏览器和其他外部客户端跨域调用。生产环境仍应在反向代理层配置访问频率限制。

## 本地运行

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

环境变量参见 `.env.example`：

- `REFRESH_INTERVAL_SECONDS`：自动刷新间隔，默认 `1800` 秒。
- `NMC_BASE_URL`：兼容的上游服务地址。
- `FORWARDED_ALLOW_IPS`：允许提供代理客户端 IP 的可信代理地址，默认仅 `127.0.0.1`，公网服务不可设置为 `*`。

## Docker 部署

```bash
cp .env.example .env
docker compose up -d --build
```

启动后访问 `http://服务器IP:8000/docs`。完整云服务器部署方式见 `DEPLOY.md`。

## 数据与使用说明

默认数据源为中央气象台台风网公开接口，不使用付费或需注册 API。使用者应自行确认数据源条款、请求频率和业务场景；本服务不应作为防灾决策的唯一依据。

限流计数保存在当前进程内。项目应保持一个 Uvicorn worker；如需多实例部署，应改用 Redis 等共享限流存储。
