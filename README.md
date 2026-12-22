# OOTDRank

OOTDRank 给一张穿搭照片打分，并给出分项和建议。仓库里有本机 Python 后端，以及微信小程序前端。

小程序负责微信登录、选图或拍照、预览、上传、等待分析和展示结果。上传、提交分析和查询结果都需要登录。健康检查和短时图片地址不要求登录。首页可以设置自己的模型。用户配置后，分析走自己的接口；未配置时效果可能打折扣。页面不再使用「AI生成」「AI 参考分」这类宣传字样。

## 目录

```text
app/                 后端代码
  api/               HTTP 接口：登录、上传、任务、短时取图
  db/                SQLite 会话
  schemas/           请求和分析结果结构
  services/          登录、存储、图片处理、分析、额度
  config.py          从环境变量读取配置
  main.py            FastAPI 入口
miniprogram/         微信小程序
  pages/             首页、确认页、结果页、设置模型页
  utils/config.js    请求根地址
  utils/api.js       登录和接口调用
  utils/model.js     本机保存用户自己的模型配置
doc/                 设计和检查记录
tests/fixtures/      测试用样图
.env.example         配置模板，不含真实密钥
requirements.txt     Python 依赖
```

`.env`、`.venv/` 和 `data/` 不入库。运行后数据库和上传图片写在 `data/`。

## 配置 `.env`

复制模板后再填本机值。不要提交 `.env`，也不要把真实密钥写进代码、文档或小程序。

```bash
cp .env.example .env
```

`.env.example` 里需要关心的变量：

| 变量 | 作用 |
| --- | --- |
| `APP_ENV` | 运行环境，本机用 `local` |
| `DATA_DIR` | 数据和上传目录，默认 `./data` |
| `PUBLIC_BASE_URL` | 对外访问根地址。模板默认 `http://127.0.0.1:3399`。部署时自行填写 |
| `MAX_UPLOAD_BYTES` | 上传大小上限，默认 10 MiB |
| `ANALYZE_IMAGE_MAX_EDGE` | 分析图长边像素 |
| `ANALYZE_IMAGE_MAX_BYTES` | 分析图处理后大小上限 |
| `FILE_TICKET_TTL_SECONDS` | 短时图片地址有效期 |
| `DAILY_ANALYZE_LIMIT` | 每个用户每日分析次数。模板里留空，需自行填写；未设置时提交分析会被拒绝 |
| `ANALYZE_CONCURRENCY` | 进程内同时进行的模型调用数 |
| `MAX_QUEUED_TASKS` | 排队上限，默认 10。达到上限时提交返回 429，不扣每日次数 |
| `RATE_LIMIT_RETRY_WAIT_SECONDS` | 模型返回 429 后自动重试前的等待秒数 |
| `DEEPSEEK_API_KEY` | DeepSeek 密钥。模板里留空，只写在本机 `.env` 或服务器环境变量 |
| `DEEPSEEK_BASE_URL` | DeepSeek 接口地址 |
| `DEEPSEEK_MODEL` | 模型名 |
| `DEEPSEEK_TIMEOUT_SECONDS` | 模型调用超时 |
| `DEEPSEEK_MAX_TOKENS` | 模型输出长度上限 |
| `WECHAT_APP_ID` | 小程序 AppID。模板里留空，部署时自行填写 |
| `WECHAT_APP_SECRET` | 小程序密钥。模板里留空，只放后端环境，不要写进小程序 |
| `TOKEN_TTL_SECONDS` | 登录态有效期，默认 2 小时 |

没有 `DEEPSEEK_API_KEY` 时服务仍可启动。未配置自己模型的用户提交分析会明确失败；已配置自己模型的用户仍可分析。没有 `WECHAT_APP_SECRET` 时，登录接口会明确失败。

## 本机启动后端

需要 Python 3。

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

编辑 `.env`，填入 `DEEPSEEK_API_KEY`、`DAILY_ANALYZE_LIMIT`、`WECHAT_APP_ID` 和 `WECHAT_APP_SECRET`。`PUBLIC_BASE_URL` 部署时自行填写；本机可用模板里的 `http://127.0.0.1:3399`。

真机调试需要监听所有网卡：

```bash
source .venv/bin/activate
uvicorn app.main:app --host 0.0.0.0 --port 3399
```

本机健康检查：`GET http://127.0.0.1:3399/api/v1/health`，成功时返回 `{"ok": true}`。

真机上的 `127.0.0.1` 是手机自己。真机必须和电脑在同一 Wi-Fi，请求地址写成电脑局域网 IP，不能写 `127.0.0.1`。电脑换网络后，同时改本机 `miniprogram/utils/config.local.js` 和 `.env` 里的 `PUBLIC_BASE_URL`。局域网地址部署时自行填写，不要写进仓库。

## 部署

部署时使用单 worker，不要加 `--workers`。分析并发和排队计数在进程内维护，多进程会各算一份，上限会失效。当前使用 SQLite，不要换成其他数据库。

线上把 `PUBLIC_BASE_URL` 和小程序请求地址部署时自行填写，并在服务器环境中配置 `DEEPSEEK_API_KEY`、`WECHAT_APP_SECRET` 和 `DAILY_ANALYZE_LIMIT`。

## 接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/health` | 健康检查，无需登录 |
| POST | `/api/v1/auth/login` | 微信登录，JSON：`{"code":"<wx.login 凭证>"}` |
| POST | `/api/v1/uploads` | 上传一张图，字段名 `file`，需登录 |
| POST | `/api/v1/tasks` | 提交分析，JSON：`{"uploadId":"..."}`，需登录。若用户已配置模型，可附带 `modelApi`（接口地址、密钥、模型名）；该密钥只用于本次调用，不入库、不写日志 |
| GET | `/api/v1/tasks/{taskId}` | 查询任务状态和结果，需登录 |
| GET | `/api/v1/files/{ticket}` | 短时取回分析用图 |

失败时 JSON 形如：`{"errorMessage":"..."}`。任务最终 `failed` 或 `undetermined` 时，会退回已扣的每日次数。

## 微信登录

小程序启动时调用 `wx.login`，把 `code` 交给 `POST /api/v1/auth/login`。后端用 `WECHAT_APP_ID` 和 `WECHAT_APP_SECRET` 向微信换取用户标识，再签发自己的登录态。成功时返回 `token`、`expiresIn`、`userId`。之后的上传、提交和查询请求带 `Authorization: Bearer <token>`。

`WECHAT_APP_SECRET` 只放后端。小程序里只有 AppID，没有 AppSecret。

## 导入小程序

1. 确认后端已启动，或线上健康检查可用。仓库里的 `miniprogram/utils/config.js` 默认请求 `http://127.0.0.1:3399`。本机或部署地址写在不入库的 `miniprogram/utils/config.local.js`，可复制 `config.local.example.js` 后自行填写。
2. 打开微信开发者工具。
3. 导入项目，目录选本仓库的 `miniprogram`。
4. AppID 部署时自行填写。仓库里的 `miniprogram/project.config.json` 只保留占位；本机真实 AppID 写在不入库的 `miniprogram/project.private.config.json`。
5. 编译后从首页进入：拍照或从相册选图，确认预览，开始分析，查看结果。

首页底部可以进入「设置模型」，填写自己的接口地址、密钥和模型名。配置只存在手机本地。保存后，提交分析时小程序把这些信息带给后端，分析走用户自己的接口；后端只在这次任务的内存里使用，不写入数据库，也不写入日志。不要把用户密钥写进仓库、文档或小程序代码。

未配置自己的模型时，分析继续走服务器环境里的模型，效果可能打折扣。首页和设置页都会提示这一点。

首页、等待页和结果页不再显示「AI生成」「AI 参考分」这类宣传字样，结果页只展示参考分、分项和建议。

页面：

- `pages/index/index`：拍照或相册选图，拍摄提示，后端连通提示，底部进入设置模型
- `pages/settings/settings`：填写并保存自己的模型接口地址、密钥和模型名
- `pages/confirm/confirm`：预览、重选、压缩后上传并提交分析
- `pages/result/result`：等待分析，展示总分、分项、建议

首页和结果页可通过右上角菜单转发。结果页若已出分，转发标题会带上分数；打开后进入首页，不带上这次分析任务。

选图用 `wx.chooseMedia`，上传用 `wx.uploadFile`，字段名是 `file`。

正式小程序只能请求已配置的 HTTPS 备案域名。本机或真机联调局域网地址时，在开发者工具中打开 **详情 → 本地设置**，勾选 **不校验合法域名、web-view（业务域名）、TLS 版本以及 HTTPS 证书**。`miniprogram/project.config.json` 里已将 `setting.urlCheck` 设为 `false`。这项只用于开发阶段。
