# 云服务器部署

本仓库只部署 FastAPI 台风数据服务，不包含前端资源。

## Docker Compose（推荐）

```bash
git clone https://github.com/tiranasi/Typhoon_api.git
cd Typhoon_api
cp .env.example .env
docker compose up -d --build
docker compose ps
```

验证服务：

```bash
curl http://127.0.0.1:8000/api/health
```

- API 文档：`http://服务器IP:8000/docs`
- OpenAPI：`http://服务器IP:8000/openapi.json`
- 台风数据：`http://服务器IP:8000/api/typhoons`

缓存保存在 Docker 命名卷 `typhoon-cache`。更新服务：

```bash
git pull
docker compose up -d --build
```

## 直接运行

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --proxy-headers
```

正式环境建议使用 systemd 守护，并由 Nginx 或 Caddy 提供 HTTPS、限流和访问日志。当前刷新任务随 FastAPI 进程运行，因此只应使用一个 Uvicorn worker；多个 worker 会重复请求上游数据源。

`/api/refresh` 只接受环回客户端。反向代理场景必须将 `FORWARDED_ALLOW_IPS` 设置为实际代理地址或网段，不能设置为 `*`，否则外部请求可能伪造来源 IP 绕过限流或本机限制。
