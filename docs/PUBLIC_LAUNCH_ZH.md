# 正式门户与 Google 询盘

先阅读 [完整搭建手册](SETUP_ZH.md)。当前农业方案使用商务联系。本文的 Google 配置、内部收件箱和真实收单验收步骤仅适用于启用在线表单的方案。

## 审阅版本

在框架仓库运行以下命令，使用单独的空询盘库。只监听本机，浏览器可查看进入发布清单的内容与素材。

```sh
python -m growth.public --review --port 3080 \
  --release ../china_agri_growth/release.json \
  --db .runtime/review-inbox.sqlite3
```

审核地址为 http://127.0.0.1:3080/ 。预览、后台和导入 API 使用其他服务端口。审阅模式会阻止搜索引擎索引，并停用 Google 登录与询盘提交。

## 仅保留商务联系的站点

发布清单含 `contact_reply_days` 时，门户使用商务联系入口，旧询盘链接重定向到联系页。两项整数分别为预计首次回复工作日的下限和上限。此模式使用清单内已配置的商务联系方式，启动无需 Google OAuth 凭据。以下 Google 联调步骤适用于启用在线询盘表单的方案。

## 搜索引擎所有权验证

正式监听器可读取 `GROWTH_GOOGLE_SITE_VERIFICATION`、`GROWTH_BING_SITE_VERIFICATION` 和 `GROWTH_YANDEX_SITE_VERIFICATION`，在默认语言首页输出对应的站长验证标签。各平台可使用相同的 `/sitemap.xml`。如需 IndexNow 文件，将 `GROWTH_INDEXNOW_KEY` 设为协议允许的 8–128 字符值，正式监听器会从 `/<值>.txt` 提供文本供引擎校验。站点地图和更新链接从已验证的站长平台或协议入口提交。审阅模式关闭这些入口。

## Windows 本机 Google 登录联调

1. 在 Google Auth Platform 创建项目及 Web OAuth 客户端。选用 External 受众，以便后续切换到面向客户的部署。将 `http://127.0.0.1:3080/auth/google/callback` 加入已授权重定向 URI，下载客户端 JSON 并保存在私有目录。[Google Web OAuth 客户端配置](https://support.google.com/cloud/answer/15549257)
2. 停止当前审阅进程后，在框架仓库运行：

```powershell
pwsh -File .\scripts\start-local-rfq.ps1 -GoogleClientJson 'C:\private\client_secret.json'
```

3. 用正常浏览器打开 http://127.0.0.1:3080/zh/rfq 。首次登录自动登记买家账号。退出后登录同一 Google 账号会复用账号，可提交新的询盘。
4. 打开 http://127.0.0.1:3081/ 收件箱，用户名为 `operator`。在第二个终端运行以下命令，将当前 Windows 用户加密保存的后台密码复制到剪贴板：

```powershell
pwsh -File .\scripts\start-local-rfq.ps1 -CopyInboxPassword
```

省略 `-GoogleClientJson` 时启动只读审阅门户及本机收件箱。联调记录写入 `.runtime/local-google-inbox.sqlite3`。正式监听器拒绝复用该数据库。客户端 JSON、后台密码、询盘库留在本机私有存储。

## 启用在线询盘的正式部署

使用单独的发布清单，移除其 `contact_reply_days` 后再配置在线表单。商务联系版本的 Cloudflare 部署步骤见完整搭建手册。

1. 将最终域名指向可管理的 HTTPS 托管环境。登录回调需固定域名。
2. 在 Google Cloud 配置品牌、外部访问受众与隐私政策链接，创建 Web OAuth 客户端。将 `https://最终域名/auth/google/callback` 加入已授权重定向 URI。正式收单前确认 OAuth 应用已转为可供目标用户使用的发布状态。[Google 配置文档](https://developers.google.com/identity/openid-connect/openid-connect)
3. 在服务进程的密钥环境中配置 `GROWTH_PUBLIC_ORIGIN`、`GOOGLE_CLIENT_ID`、`GOOGLE_CLIENT_SECRET`。需要内部收件箱时，同时配置不少于 24 字符的 `GROWTH_STAFF_PASSWORD`。
4. 用单独目录存放正式询盘 SQLite 文件。给服务用户独占写权限，备份与访问记录按企业数据策略保管。运行以下命令：

```sh
python -m pip install -r requirements-public.txt
python -m growth.public --port 3080 --staff-port 3081 \
  --release ../china_agri_growth/release.json \
  --db /path/to/private/production-inbox.sqlite3
```

5. HTTPS 反向代理只转发到 `127.0.0.1:3080`，并保留原始 Host。仅通过受控的管理连接访问 `127.0.0.1:3081`，用户名使用 `operator`。公开代理应限制请求体、连接和认证入口的请求频率。
6. 在新浏览器访问最终域名，检查五语言页面、`robots.txt` 与 `sitemap.xml`。使用已授权的 Google 测试账号完成重定向并提交一条明确标明验收用途的询盘，然后从内部收件箱核对。正式收单前按运营流程清理验收记录。

## 数据隔离

公开监听器使用与方案 ZIP 摘要绑定的独立发布清单，只发布清单列出的目录、授权参考图以及核验过哈希的证件展示图。启用在线表单时，询盘入口需要 Google 登录，邮箱来自 Google 已验证的身份声明。用户提交的公司、联系人、产品、数量、包装、目的地、贸易条款、时间和备注进入正式库。客户账户不具备运营权限。

部署配置还需确认 My Business 联系方式、最终隐私声明、站点访问限制和询盘数据保留政策。公网访问与 Google 实账号登录须在目标环境实测。
