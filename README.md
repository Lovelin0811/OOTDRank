# OOTDRank 本机第一版

本机 Python 后端，外加微信小程序前端第一版。小程序负责微信登录、选图或拍照、预览、上传、等待分析和展示评分建议。上传、提交分析和查询结果都需要登录态。健康检查和短时图片地址不要求登录。

## 后端准备

需要本机 Python 3。分析接口需要环境变量 `DEEPSEEK_API_KEY`。密钥只放在本机环境或 `.env` 中，不要写进代码或文档。

```bash
cd /Users/sunlin/Documents/workspace/OOTDRank
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

编辑 `.env`：

- 填入 `DEEPSEEK_API_KEY`（没有密钥时，服务仍可启动；提交分析会明确失败）
- 填入 `DAILY_ANALYZE_LIMIT`（待确认的每日次数；未设置时提交分析会被拒绝）
- 填入 `WECHAT_APP_SECRET`（只放本机 `.env` 或服务器环境变量，不要写进小程序。未配置时登录接口会明确失败）
- `WECHAT_APP_ID` 默认为当前小程序 AppID `your-wechat-app-id`

## 启动后端

真机调试需要电脑监听所有网卡，否则手机访问不到本机回环地址。

```bash
cd /Users/sunlin/Documents/workspace/OOTDRank
source .venv/bin/activate
uvicorn app.main:app --host 0.0.0.0 --port 3399
```

部署时先用单 worker，不要加 `--workers`。分析并发靠进程内信号量控制，多进程会各自一份信号量和排队计数，上限会失效。当前也不要换成其他数据库。

排队上限由 `MAX_QUEUED_TASKS` 控制，默认 10。`queued` 任务数达到上限时，提交分析返回 429，提示“当前排队人多，稍后再试”，并且不扣每日次数。任务最终 `failed` 或 `undetermined` 时，会退回已扣的次数。

本机健康检查：`GET http://127.0.0.1:3399/api/v1/health`

当前接口健康检查：`GET https://example.invalid/ootd/api/v1/health`

真机必须和电脑连接同一 Wi-Fi。电脑换网络后局域网 IP 可能变化，需要同时改 `miniprogram/utils/config.js` 和 `.env` 里的 `PUBLIC_BASE_URL`。

## 接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/health` | 健康检查，无需登录 |
| POST | `/api/v1/auth/login` | 微信登录，JSON：`{"code":"<wx.login 凭证>"}` |
| POST | `/api/v1/uploads` | 上传一张图，字段名 `file`，需登录 |
| POST | `/api/v1/tasks` | 提交分析，JSON：`{"uploadId":"..."}`，需登录 |
| GET | `/api/v1/tasks/{taskId}` | 查询任务状态和结果，需登录 |
| GET | `/api/v1/files/{ticket}` | 短时取回分析用图 |

失败时 JSON 形如：`{"errorMessage":"..."}`。

## 打开小程序

1. 先按上面步骤启动后端，确认健康检查返回 `{"ok": true}`。
2. 打开微信开发者工具。
3. 导入项目，目录选 `/Users/sunlin/Documents/workspace/OOTDRank/miniprogram`。
4. AppID 使用当前值 `your-wechat-app-id`，已写在 `miniprogram/project.config.json` 的 `appid` 里。
5. 编译后从首页进入：拍照或从相册选图，确认预览，开始分析，查看结果。

页面：

- `pages/index/index`：拍照或相册选图，拍摄提示，后端连通提示
- `pages/confirm/confirm`：预览、重选、压缩后上传并提交分析
- `pages/result/result`：等待分析，展示总分、分项、建议，并标注「AI生成」；失败时给出提示

小程序请求地址写在 `miniprogram/utils/config.js`，当前为 `https://example.invalid/ootd`。启动时调用 `wx.login`，把 `code` 交给 `POST /api/v1/auth/login`，之后请求带 `Authorization: Bearer <token>`。选图用 `wx.chooseMedia`，上传用 `wx.uploadFile`。上传字段名是 `file`。分析走 `POST /api/v1/uploads`、`POST /api/v1/tasks`、`GET /api/v1/tasks/{taskId}`。

真机上的 `127.0.0.1` 是手机自己，不是电脑。真机调试必须把请求地址写成电脑的局域网 IP，不能写 `127.0.0.1`。

## 开发者工具里临时关闭本机地址校验

正式小程序只能请求已配置的 HTTPS 备案域名，不能把 `127.0.0.1`、`localhost` 或 IP 配成合法域名。本机和真机联调时，需要在开发者工具里临时关掉校验：

1. 打开本项目后，点窗口右上角 **详情**。
2. 打开 **本地设置**。
3. 勾选 **不校验合法域名、web-view（业务域名）、TLS 版本以及 HTTPS 证书**。
4. 重新编译。真机调试同样要勾选这一项。

项目配置里已把 `miniprogram/project.config.json` 的 `setting.urlCheck` 设为 `false`，用来默认关闭安全域名检查。若工具界面仍提示域名不在合法列表，以「详情 → 本地设置」里的勾选为准。

注意：

- 这项只用于开发阶段。真机关闭调试后仍会校验域名和 HTTPS。
- 真机必须和电脑在同一 Wi-Fi，后端监听 `0.0.0.0:3399`，请求地址使用电脑局域网 IP。
- 微信网络说明写明：开发阶段允许局域网 IP，不允许本机 IP。
- 真机预览访问开发电脑上的后端，还受当时开发者工具和手机网络规则限制。正式环境必须换成 HTTPS 备案域名。
- `wx.request` 和 `wx.uploadFile` 都要能访问同一后端地址。
- 若手机仍连不上，检查电脑防火墙是否拦截了 3399 端口的入站连接。

## 本机数据

数据库和图片写在 `data/`，不入库。运行时生成 `data/ootd.db` 和 `data/uploads/`。
