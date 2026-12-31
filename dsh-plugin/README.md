# `dsh-plugin-suixinji-memory`（随心记 DSH 薄插件）

把随心记多用户长期记忆引擎（99% 偏好主题整理 + 98.7% 四象限任务 + 三档动态召回与个人短目录 + 写入双向别名）接入 **DeepSeek Harness (DSH / Cordis)**。

## 为什么是「薄插件」？
- 客户端零数据库依赖，只填 **固定域名（`endpoint`）** 和 **一人一钥（`apiKey`）**；
- 服务端根据 `apiKey` 自动锁定该用户专属 `space_id`，物理杜绝多用户串库；
- 后期服务端从 406 扩容到多台云主机，用户端 DSH 插件 **一行配置不用改**。

## 3 步接入

### 1. 管理员签发用户专属 API Key
```bash
curl -X POST https://mem.your-domain.com/api/admin/keys \
  -H "Authorization: Bearer <你的 M9_OWNER_TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"user_id":"alice","label":"Alice 的 DSH","rpm_limit":30,"daily_limit":500}'
```
返回结果里的 `api_key`（`sxj_...` 开头）只在签发时显示一次，交给用户即可。

### 2. 编译插件
```bash
cd dsh-plugin
npm install
npm run build
```

### 3. 挂载到 DSH
参考 `cordis.patch.example.yml` 填入 `endpoint` 与 `apiKey`，或通过 DSH CLI 安装：
```bash
dsh plugin --profile web add ./dsh-plugin
```

## 已注册的 4 个工具
- `suixinji_remember`：异步写入个人偏好、事实或待办（202 立刻返回，不卡对话）
- `suixinji_recall`：带原文引用的高精问答（自动走三档动态召回 + 低分个人短目录）
- `suixinji_tasks`：按 Q1/Q2/Q3/Q4 四象限与状态查个人任务清单
- `suixinji_profile`：查本人或指定人物的长期画像与动态主题偏好
