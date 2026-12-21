# OOTDRank 上生产前代码检查

检查时间：2026-12-21 18:53–19:10（北京时间）。范围：后端 `app/`、小程序 `miniprogram/`。只读，未改业务代码，未打印密钥。目标部署：阿里云 ECS，对外地址 `https://example.invalid/ootd`。

本次对线上做了只读探测：健康检查、未登录接口、伪造短时图片地址、超大上传、TLS、以及公网 `3399` 端口。没有登录生产环境，因此看不到生产环境返回的 `imageUrl` 主机名。微信公众平台里的合法域名也无法从代码或公网接口核对。

## 结论

小程序请求根地址已写成 `https://example.invalid/ootd`，线上该前缀的健康检查、登录、上传鉴权、超限拒绝都能对上。密钥没有写进小程序。开发登录接口当前不存在。

上生产前仍有几件必须先处理的事：服务器上的 `PUBLIC_BASE_URL` 必须改成带 `/ootd` 的 HTTPS 地址；进程保持单 worker；短时图片地址仍然不校验登录；小程序正式环境失败提示仍是本机联调文案；微信后台要配好 `request` 和 `uploadFile` 合法域名，并关闭调试校验后再测。

已知三项都还在：多 worker 会让进程内信号量失效；数据库仍是 SQLite；`GET /api/v1/files/{ticket}` 不要求登录。

## 线上已核对

| 检查 | 结果 |
| --- | --- |
| `GET https://example.invalid/ootd/api/v1/health` | 200，`{"ok":true}`，经 nginx/1.20.1 |
| `GET http://example.invalid/ootd/api/v1/health` | 先 301 到 HTTPS，再 200 |
| TLS | TLS 1.3，证书域名 `example.invalid`，Let’s Encrypt，到期 2027-02-03 09:40（北京时间） |
| `GET https://example.invalid/api/v1/health`（无 `/ootd`） | 502。小程序当前走 `/ootd`，这条不影响现有前端 |
| 未登录 `POST /ootd/api/v1/uploads`、`POST /ootd/api/v1/tasks`、`GET /ootd/api/v1/tasks/{id}` | 401，`请先登录` |
| `POST /ootd/api/v1/auth/login`，无效 `code` | 401，`微信登录凭证无效，请重试`。说明生产已配置微信登录，且错误正文不含密钥 |
| `GET /ootd/api/v1/files/not-a-real-ticket`，无登录头 | 404，`图片不存在或已过期`，不是 401 |
| 向 `/ootd/api/v1/uploads` 发送 11 MiB 正文 | 413，JSON `图片超过大小上限，请重选`。说明反代后路径仍是 `/api/v1/uploads`，上传大小中间件生效 |
| `GET /ootd/docs` | 404 |
| `GET /ootd/openapi.json` | 200，接口结构可被公开读取 |
| 公网 `example.invalid:3399` | TCP 能连上，HTTP 请求被对端断开，没有返回 OOTD 接口正文 |
| 响应头 | 无 `Access-Control-Allow-Origin`，无 `Strict-Transport-Security` |

本机 `.env` 只核对了非密钥项：`APP_ENV=local`，`PUBLIC_BASE_URL=http://127.0.0.1:3399`，`DAILY_ANALYZE_LIMIT=20`。DeepSeek 密钥和微信 AppSecret 显示为已配置，内容未读取、未写入本文。

## 高

### 1. 短时图片地址的主机名取决于 `PUBLIC_BASE_URL`，代码默认值和本机配置都还是局域网 HTTP

现象：上传和查询任务都会返回 `imageUrl`，格式是 `{PUBLIC_BASE_URL}/api/v1/files/{ticket}`。`app/config.py` 的默认值、`.env.example`、以及当前本机 `.env` 都是 `http://127.0.0.1:3399`，没有 `/ootd`，也不是 HTTPS。结果页在本地预览路径为空时，会把这个地址填进 `<image src>`。正式小程序不能打开 HTTP 或 IP 图片地址。本次没有登录生产，因此不能确认 ECS 上的实际值。若 ECS 仍用这个默认值或本机 `.env`，接口主流程可能还能走通，回看图片会失败。

文件：

- `/Users/sunlin/Documents/workspace/OOTDRank/app/config.py`
- `/Users/sunlin/Documents/workspace/OOTDRank/app/services/storage.py`
- `/Users/sunlin/Documents/workspace/OOTDRank/.env.example`
- `/Users/sunlin/Documents/workspace/OOTDRank/miniprogram/pages/result/result.js`

建议：ECS 环境把 `PUBLIC_BASE_URL` 设为 `https://example.invalid/ootd`。上线后登录一次，确认返回的 `imageUrl` 以该前缀开头，并且浏览器能打开这张图。不要把本机 `.env` 原样拷到服务器。

### 2. 多 worker 时，进程内信号量、去重集合和启动清理都会失效

现象：分析并发用进程内 `asyncio.Semaphore`。`_running` 也只在当前进程内。每个 worker 启动时都会执行 `fail_interrupted_tasks()`，把库里所有 `queued`、`analyzing` 任务标成失败并退回次数。若 uvicorn 加了 `--workers`，或环境变量 `WEB_CONCURRENCY` 大于 1，会出现：并发上限按进程数放大；一个进程启动会误杀另一个进程正在跑的任务。排队上限查的是 SQLite 里的 `queued` 计数，多进程下这一项仍共享，但执行上限不共享。README 已写明部署时不要加 `--workers`，代码本身没有阻止多进程。

文件：

- `/Users/sunlin/Documents/workspace/OOTDRank/app/services/analyze.py`
- `/Users/sunlin/Documents/workspace/OOTDRank/app/main.py`
- `/Users/sunlin/Documents/workspace/OOTDRank/README.md`

建议：ECS 上只用单进程启动，例如 `uvicorn app.main:app --host 127.0.0.1 --port 3399`，并确认没有 `WEB_CONCURRENCY>1`。在改成跨进程队列之前，不要加 worker。

### 3. 短时图片地址仍然不要求登录

现象：设计写的是短时地址只给当前登录用户回看自己的照片，并且票据应绑定用户。实现里 `GET /api/v1/files/{ticket}` 不读登录头，票据表也没有用户字段。README 写明该地址不要求登录。线上用不存在的票据探测，返回 404 而不是 401，说明生产同样不校验登录。票据有效期默认 600 秒，持有完整 URL 的人在过期前可以取图。查询任务每次都会新签一张票据。小程序把登录态放在请求头里，`<image>` 加载 `imageUrl` 时带不上这个头，所以当前前端依赖“知道地址就能取图”。

文件：

- `/Users/sunlin/Documents/workspace/OOTDRank/app/api/files.py`
- `/Users/sunlin/Documents/workspace/OOTDRank/app/services/storage.py`
- `/Users/sunlin/Documents/workspace/OOTDRank/app/db/session.py`
- `/Users/sunlin/Documents/workspace/OOTDRank/README.md`
- `/Users/sunlin/Documents/workspace/OOTDRank/doc/ootd-dev-design.md`

建议：上线前至少做到：票据不可猜测、保持短时、访问日志避免长期保存完整票据、`PUBLIC_BASE_URL` 只用 HTTPS。若要符合“必须登录才能看图”，需要改取图方式，不能只给 `<image src>` 一个无需登录的 URL。

### 4. 正式环境网络失败时，小程序仍提示本机联调步骤

现象：`wx.request` 和 `wx.uploadFile` 失败时，只要错误信息含 `fail` 或 `timeout`，就提示“请确认电脑已监听 0.0.0.0:3399，手机与电脑在同一 Wi-Fi，并已关闭域名与 HTTPS 校验。”正式用户关闭调试后，若合法域名未配、证书失败或网络中断，会看到这句，而不会看到“检查网络或稍后重试”。首页健康检查失败时用的是另一句“服务暂时不可用，请稍后重试”，两处口径不一致。

文件：

- `/Users/sunlin/Documents/workspace/OOTDRank/miniprogram/utils/api.js`
- `/Users/sunlin/Documents/workspace/OOTDRank/miniprogram/pages/index/index.js`

建议：正式包改成面向用户的失败说明。合法域名、HTTPS、证书问题只留在开发文档里。

## 中

### 5. SQLite 仍是单文件、单连接，同步读写会占住事件循环

现象：数据库固定为 `data/ootd.db`，进程内一把锁、一条连接，`check_same_thread=False`，已开 WAL。没有 `busy_timeout`。接口和后台分析都在事件循环里直接跑同步 SQLite 和同步读文件。单机、小流量、单 worker 可以工作；并发上传、查询和写任务时，请求会互相排队。进程重启时，未完成任务会被标失败。代码和 README 都要求先不要换数据库。本次没有登录 ECS，不能确认服务器上的数据目录是否在持久盘、是否做了备份。

文件：

- `/Users/sunlin/Documents/workspace/OOTDRank/app/db/session.py`
- `/Users/sunlin/Documents/workspace/OOTDRank/app/services/analyze.py`
- `/Users/sunlin/Documents/workspace/OOTDRank/app/api/uploads.py`
- `/Users/sunlin/Documents/workspace/OOTDRank/README.md`

建议：首发保持单 worker，确认 `DATA_DIR` 在持久磁盘，并备份 `ootd.db` 与 `uploads/`。接受重启会丢掉进行中的分析。流量上来后再换数据库和独立任务执行，不要先加 worker。

### 6. 每日次数和排队上限的检查与写入不是一步完成

现象：提交分析时先查当日已用次数，再插入任务，再给次数加一。两个请求可以同时通过“未超限”检查。排队人数也是先 `COUNT` 再插入，可能略超 `MAX_QUEUED_TASKS`。单 worker 下窗口较小，但仍存在。次数加一本身用了 SQLite 事务，超限判断没有放进同一段更新。

文件：

- `/Users/sunlin/Documents/workspace/OOTDRank/app/api/tasks.py`
- `/Users/sunlin/Documents/workspace/OOTDRank/app/services/quota.py`

建议：把“未超每日上限则加一”和“未超排队上限则入队”做成单次数据库更新，失败则拒绝。

### 7. 内容未通过时不退回当日次数

现象：任务结束为 `failed` 或 `undetermined` 时会退回次数。`rejected` 不退回。用户换图重试会再扣一次。README 只写了失败和无法判断会退回，没有写未通过。

文件：

- `/Users/sunlin/Documents/workspace/OOTDRank/app/services/analyze.py`
- `/Users/sunlin/Documents/workspace/OOTDRank/README.md`

建议：上线前明确 `rejected` 是否占用当日次数，并让实现和说明一致。

### 8. 上传没有按用户限制次数或占用空间，删除接口也还没有

现象：登录用户可以反复上传。文件按用户目录保存，没有过期清理。设计里的删除任务、删除上传没有实现。`delete_file()` 已写好，但没有接口调用。磁盘会随上传增长。ECS 系统盘满了之后，上传和写库都会失败。

文件：

- `/Users/sunlin/Documents/workspace/OOTDRank/app/api/uploads.py`
- `/Users/sunlin/Documents/workspace/OOTDRank/app/services/storage.py`
- `/Users/sunlin/Documents/workspace/OOTDRank/doc/ootd-dev-design.md`

建议：上线前至少限制单用户上传频率或保留份数，并准备磁盘告警。删除能力按隐私说明补上。

### 9. 登录接口没有频率限制

现象：`POST /api/v1/auth/login` 不校验登录态，也没有按 IP 或时间窗口限流。无效 `code` 会打到微信 `jscode2session`。微信侧有自己的频率限制，但本服务仍可被反复调用。

文件：

- `/Users/sunlin/Documents/workspace/OOTDRank/app/api/auth.py`
- `/Users/sunlin/Documents/workspace/OOTDRank/app/services/wechat.py`

建议：按来源地址限制登录尝试次数，超限返回明确错误。

### 10. 接口结构可被公开读取，应用日志几乎看不到失败原因

现象：`docs` 和 `redoc` 已关闭，但 `openapi_url` 仍是默认值。线上 `GET https://example.invalid/ootd/openapi.json` 返回 200，标题仍是 `OOTDRank local backend`。应用日志不写密钥、不写 token、不写图片内容，这一点符合设计。未处理异常只记录异常类型，不记录路径和堆栈，线上排障会比较困难。uvicorn 和 nginx 的访问日志会带上 `/api/v1/files/{ticket}`，票据在有效期内相当于取图凭证。代码里的微信请求把 AppSecret 放在查询串中，当前日志没有打印该 URL。

文件：

- `/Users/sunlin/Documents/workspace/OOTDRank/app/main.py`
- `/Users/sunlin/Documents/workspace/OOTDRank/app/services/wechat.py`
- `/Users/sunlin/Documents/workspace/OOTDRank/app/services/deepseek.py`

建议：生产关闭 `openapi.json`。应用日志补上请求路径、状态码和内部错误类型，继续禁止密钥、token、openid、完整图片和完整票据。访问日志对票据路径做截断或缩短保留时间。

### 11. 小程序合法域名和隐私配置无法从仓库确认

现象：正式版会校验合法域名。当前前端使用 `wx.request`、`wx.uploadFile`，请求主机是 `example.invalid`。`project.config.json` 和 `project.private.config.json` 里 `urlCheck` 为 `false`，只影响开发者工具，正式版仍会校验。`app.json` 没有相机权限说明，也没有隐私相关字段。代码会处理用户拒绝授权和隐私失败，但公众平台是否已配置 `request`、`uploadFile` 合法域名，以及用户隐私保护指引，这次看不到。结果页在缺少本地路径时会加载网络图片；该图片必须是 HTTPS。社区对 `<image>` 是否强制 downloadFile 域名说法不一，稳妥做法是把同一域名配进 downloadFile。

文件：

- `/Users/sunlin/Documents/workspace/OOTDRank/miniprogram/utils/config.js`
- `/Users/sunlin/Documents/workspace/OOTDRank/miniprogram/project.config.json`
- `/Users/sunlin/Documents/workspace/OOTDRank/miniprogram/project.private.config.json`
- `/Users/sunlin/Documents/workspace/OOTDRank/miniprogram/app.json`
- `/Users/sunlin/Documents/workspace/OOTDRank/miniprogram/pages/index/index.js`

建议：在微信公众平台把 `https://example.invalid` 配进 request、uploadFile，并视真机图片加载情况配置 downloadFile。补齐隐私保护指引，写明照片会上传到自有服务器并交给模型服务商做本次分析。用正式版或关闭调试的体验版，在 iOS 和 Android 上各走一遍登录、选图、上传、出结果。

### 12. 分析等待上限可能短于实际排队时间

现象：小程序轮询超时是 180 秒。模型单次超时 60 秒，失败可再试一次。并发默认 2，排队上限默认 10。前面任务较慢时，用户可能先看到“分析等待超时”，后台任务仍在跑。超时后点重试，若原任务仍是 `queued` 或 `analyzing`，后端会返回已有任务，不会重复扣次。

文件：

- `/Users/sunlin/Documents/workspace/OOTDRank/miniprogram/utils/config.js`
- `/Users/sunlin/Documents/workspace/OOTDRank/miniprogram/pages/result/result.js`
- `/Users/sunlin/Documents/workspace/OOTDRank/app/config.py`

建议：按实测耗时调整轮询超时，或在超时文案里说明可以稍后回来查看。当前没有历史页，用户离开结果页后不容易找回任务。

### 13. 仓库里没有 ECS 部署配置，后端若对公网监听会绕过 HTTPS 和 `/ootd`

现象：仓库没有 nginx、systemd 或进程守护配置。README 的启动命令仍是 `--host 0.0.0.0 --port 3399`。后端路由本身没有 `/ootd` 前缀，依赖 nginx 把 `/ootd` 剥掉再转发。这次探测看到公网 3399 端口 TCP 可连接，但 HTTP 没有返回业务正文，因此不能断定 3399 上跑的就是本服务。若以后把 uvicorn 直接暴露到公网，调用方可以不走 HTTPS，也不走 `/ootd`。

文件：

- `/Users/sunlin/Documents/workspace/OOTDRank/README.md`
- `/Users/sunlin/Documents/workspace/OOTDRank/app/main.py`
- `/Users/sunlin/Documents/workspace/OOTDRank/app/middleware.py`

建议：uvicorn 只监听 `127.0.0.1`。安全组只开放 80 和 443。nginx 继续把 `/ootd/` 转到本机后端，并保留足够的 `client_max_body_size` 和代理超时。上传超时要覆盖图片处理时间。

## 低

### 14. 后端没有 CORS，当前小程序主路径不受影响

现象：应用未加 CORS 中间件。线上健康检查响应没有 `Access-Control-Allow-Origin`。微信小程序的 `wx.request`、`wx.uploadFile` 不按浏览器 CORS 执行。若以后用网页直接调这些接口，浏览器会拦截。

文件：

- `/Users/sunlin/Documents/workspace/OOTDRank/app/main.py`

建议：只服务小程序时可以不加。若增加网页端，再按明确来源配置 CORS，不要用 `*` 配凭证。

### 15. 启动时的登录失败不会显示在首页

现象：`app.js` 登录失败后把原因写进 `globalData.loginError`。首页没有读取这个字段。用户仍可继续选图，真正上传时会再次登录并显示错误。

文件：

- `/Users/sunlin/Documents/workspace/OOTDRank/miniprogram/app.js`
- `/Users/sunlin/Documents/workspace/OOTDRank/miniprogram/pages/index/index.js`

建议：首页展示登录失败原因，避免用户选完图才发现登不上。

### 16. HEIC 会被明确拒绝

现象：后端识别到 HEIC 后返回“暂不支持该图片格式，请改用 JPEG 或 PNG 后重选”。`wx.chooseMedia` 在部分 iOS 情况下是否已转成 JPEG，这次没有真机证据。

文件：

- `/Users/sunlin/Documents/workspace/OOTDRank/app/services/images.py`

建议：用 iPhone 相册原图在关闭调试后实测。若仍是 HEIC，要么后端转码，要么在选图失败时给出同一句提示。

### 17. 本机 `.env` 权限偏宽，且仍是 local 配置

现象：当前这份 `.env` 权限是 `0644`，密钥已配置。这是开发机文件，不能说明 ECS 上的权限。若把同样权限的文件放到多用户服务器，其他系统用户可以读取。

文件：

- `/Users/sunlin/Documents/workspace/OOTDRank/.env`（只检查了权限和是否已配置，未读取密钥内容）

建议：服务器上的环境文件改为仅运行用户可读，例如 `0600`。生产不要使用 `APP_ENV=local` 和局域网 `PUBLIC_BASE_URL`。

### 18. HTTPS 已强制跳转，但没有 HSTS

现象：HTTP 健康检查会 301 到 HTTPS。响应里没有 `Strict-Transport-Security`。小程序本身只允许 HTTPS，这一项主要影响浏览器直接访问。

文件：线上 nginx 响应头。仓库内无对应配置文件。

建议：在确认全站 HTTPS 稳定后，由 nginx 加上 HSTS。

## 这次看过、没有发现问题的部分

- 小程序 `API_BASE` 为 `https://example.invalid/ootd`，接口路径为 `/api/v1/...`，与线上 `/ootd/api/v1/...` 一致。
- 小程序源码中没有 AppSecret、DeepSeek 密钥或 `session_key`。
- 登录成功只返回后端 `token`、`expiresIn`、`userId`。服务端保存 token 哈希，不保存明文 token。
- 上传、提交分析、查询任务都要求 `Authorization: Bearer`。线上未登录调用返回 401。
- 用户只能查自己的上传和任务，查询条件带 `user_id`。
- 上传按文件头识别格式，超限返回 413。线上 11 MiB 请求得到与后端一致的 JSON 413。
- 未配置每日上限时，提交分析会被拒绝。本机当前上限为 20；生产上限这次没有读到。
- 开发登录路由当前不存在。无效微信 `code` 不会换到登录态。
- 应用日志语句没有输出密钥、token 或图片内容。
- 结果页成功态展示「AI生成」和免责说明。

## 上线前建议核对的清单

1. ECS 上 `PUBLIC_BASE_URL=https://example.invalid/ootd`，`APP_ENV` 不要保持本机局域网配置。
2. 单 worker，监听 `127.0.0.1`，不要设置 `WEB_CONCURRENCY>1`。
3. 确认生产已配置 `DEEPSEEK_API_KEY`、`WECHAT_APP_SECRET`、`DAILY_ANALYZE_LIMIT`，且环境文件权限收紧。本文不记录这些值。
4. 登录后核对 `imageUrl` 主机和路径，并确认过期后不能再取图。
5. 微信后台配置 `example.invalid` 的 request、uploadFile 合法域名，关闭调试后真机复测。
6. 改掉小程序里的本机联调失败文案。
7. 明确短时图片地址的访问策略，以及 `rejected` 是否扣次。
8. 给数据目录做持久化和备份，并观察磁盘。
