# 406 单机多用户上线 + 域名配置 + 后期多机扩容指南

## 一、为什么这套架构后期加机器零改代码？
- **所有状态都在 Postgres + Redis**：记忆卡、向量、`api_keys` 多用户鉴权表、错题飞轮池（`flywheel_cases / flywheel_diagnoses`）全部落在 Postgres；限流计数器与异步队列落在 Redis。
- **API 和 4 个 Worker 100% 无状态**：随时可以在新租的服务器上拉起更多 `memory-api` 或 `worker-extract` 节点。
- **客户端 DSH 插件只认固定域名**：以后从 406 迁移到云主机，只改 DNS/Tunnel 指向，所有已安装插件的用户零感知。

---

## 二、怎么配域名和免费 HTTPS？（推荐 406 用 Cloudflare Tunnel）

1. **买一个域名**（Cloudflare Registrar / 阿里云 / 腾讯云，如 `yourdomain.com`），把域名的 NS 托管到免费的 Cloudflare。
2. **在 Cloudflare Zero Trust 创建 Tunnel**（`Networks → Tunnels → Create a tunnel`）：
   - 拿到一串 `CLOUDFLARE_TUNNEL_TOKEN`，填进 `deploy/.env.prod`。
   - 添加一条 Public Hostname：`mem.yourdomain.com` → Service 选择 `HTTP` → URL 填 `memory-api:18080`。
   - **好处**：免费自动 HTTPS、免备案、不用在 406 开放公网 80/443 端口、不暴露 406 真实 IP。
3. **如果以后换到了有公网 IP 的云主机**：
   - 把 `mem.yourdomain.com` 的 A 记录指向云主机公网 IP，改用 `--profile caddy` 启动，Caddy 自动申请并续期免费 Let's Encrypt HTTPS 证书。

---

## 三、在 406 上一键启动

```bash
# 1. 确保 406 宿主机上的 GPU 向量+精排服务已在 18081 运行（监听 0.0.0.0:18081 供容器访问）
# 2. 准备生产环境变量
cp deploy/.env.prod.example deploy/.env.prod
vim deploy/.env.prod   # 填入强密码、百炼 Key、M9_OWNER_TOKEN 和 CLOUDFLARE_TUNNEL_TOKEN

# 3. 启动全栈（Postgres + Redis + API + 4 Workers + Cloudflare Tunnel）
docker compose -f deploy/docker-compose.prod.yml --env-file deploy/.env.prod --profile tunnel up -d --build

# 4. 检查健康状态
curl -s http://127.0.0.1:18080/health
```

---

## 四、给每个用户签发专属 API Key（一人一钥，严格隔离）

```bash
# 签发新用户密钥（自动分配独立 space_id，默认限流 30次/分、500次/天）
curl -X POST https://mem.yourdomain.com/api/admin/keys \
  -H "Authorization: Bearer <你的 M9_OWNER_TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"user_id":"alice","label":"Alice DSH","rpm_limit":30,"daily_limit":500}'

# 查看所有已签发密钥（不显示明文）
curl -s https://mem.yourdomain.com/api/admin/keys \
  -H "Authorization: Bearer <你的 M9_OWNER_TOKEN>"

# 吊销某个密钥
curl -X POST https://mem.yourdomain.com/api/admin/keys/<key_id>/revoke \
  -H "Authorization: Bearer <你的 M9_OWNER_TOKEN>"
```

把签发得到的 `sxj_...` 密钥和域名 `https://mem.yourdomain.com` 发给用户，填入 `dsh-plugin` 即可使用。

---

## 五、后期租更多服务器如何平滑扩容？
1. **阶段 2（百级用户）**：新租 1～2 台普通 CPU 云主机，只跑 `memory-api` + `worker-*` + `caddy`，把 `.env.prod` 里的 `DATABASE_URL`、`REDIS_URL` 指向主库，`TRACETODO_EMBED_URL` 指向 406（406 专职当 GPU 推理机）。
2. **阶段 3（千～万级用户）**：Postgres/Redis 切到独立高配机或云托管 PG（支持 pgvector）；多台 `memory-api` 挂负载均衡（也可启用仓库已有的 `apps/space_gateway.py` 按 `space_id` 分片路由）；再加 GPU 推理节点挂在 `TRACETODO_EMBED_URL` 前置 Nginx 即可。
