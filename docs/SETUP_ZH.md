# Growth OS 与 LYC Fresh 搭建手册

## 1. 项目结构

在同一个父目录克隆两个私有仓库。GitHub 账号需要对两者都有读取权限。

```sh
git clone https://github.com/Anakin2themoon/growth-os.git growth_os_framework
git clone https://github.com/Anakin2themoon/china-agri-growth.git china_agri_growth
cd growth_os_framework
```

| 目录 | 用途 |
|---|---|
| `growth_os_framework/growth/` | 通用门户渲染、方案校验、运营预览、发布入口和存储 |
| `growth_os_framework/schemas/` 与 `tools/` | 方案协议、打包、校验和 SQLite 备份恢复 |
| `china_agri_growth/solution/` | 农业目录、市场、语言、商务联系方式和图片源文件 |
| `china_agri_growth/import.zip` | 经校验的行业导入包 |
| `china_agri_growth/release.json` | 门户发布清单，绑定导入包哈希，指定展示的目录图片、联系方式、证件和预计回复时间 |
| `china_agri_growth/public-credentials/` | 已加水印的展示用 WebP 证件图 |
| `china_agri_growth/media-review.csv` | 产品照片来源、作者、授权和核验记录 |

当前农业门户发布中文、英语、俄语、阿拉伯语和亚美尼亚语页面。46 个条目使用独立产品图片。企业介绍展示带水印的营业执照正副本及报关单位备案证明。采购入口为商务联系，提供 WhatsApp、Telegram、邮件及采购信息清单，预计在 1 个工作日内首次回复。

## 2. 安装依赖

推荐 Python 3.12。下方命令均在 `growth_os_framework` 根目录执行。

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

**macOS / Linux**

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

后文的 `python` 指当前虚拟环境中的 Python。可激活虚拟环境，或用对应平台的解释器路径替换。

## 3. 本机运行

### 农业门户审阅

```sh
python -m growth.public --review --port 3080 --release ../china_agri_growth/release.json --db .runtime/review-inbox.sqlite3
```

访问 [门户首页](http://127.0.0.1:3080/zh/home)、[产品目录](http://127.0.0.1:3080/zh/catalog)、[企业介绍](http://127.0.0.1:3080/zh/about) 或 [商务联系](http://127.0.0.1:3080/zh/contact)。审阅模式只在本机监听，搜索引擎索引关闭。若端口已被旧进程占用，先在其终端按 Ctrl+C，再启动新版。

### 通用方案与运营后台

另开一个终端，继续在框架根目录运行：

```sh
python -m growth.server --port 3001 --db .runtime/preview.sqlite3 --import-package examples/generic-demo.zip examples/service-demo.zip ../china_agri_growth/import.zip
```

打开 [运营预览](http://127.0.0.1:3001/admin) 并切换站点。也可以在「方案导入」上传行业 ZIP。盘点候选目录、关键词、采购问题和 GEO 数据时使用该预览库，测试表单使用虚构联系方式。该监听器仅供本机研发，外部客户访问门户发布监听器。

## 4. 更新行业内容与发布清单

1. 在 `solution/` 修改产品、市场、主题或联系资料。替换图片时，更新 `catalog.json` 中的文件路径及 SHA-256，并维护 `media-review.csv`。新包修改 `manifest.json` 的版本号。
2. 从框架根目录构建并校验新包：

```sh
python -m tools.build_package ../china_agri_growth/solution ../china_agri_growth/import-next.zip
python tools/validate_package.py ../china_agri_growth/import-next.zip
```

3. 将 `import-next.zip` 纳入发布。可在 `release.json` 把 `package` 指向新文件名，或在完成校验后用其替换 `import.zip`。将 `sha256` 更新为最终 ZIP 的 SHA-256（Windows 用 `Get-FileHash -Algorithm SHA256`，macOS 用 `shasum -a 256`）。把新包中的 `manifest.json` 与 `solution/manifest.json` 同步，保证两个入口对应同一版本。
4. `catalog_media` 将公开产品 ID 映射到包中的授权 WebP。更新图片时使其与目录记录一致。该方案启用 `unique_catalog_media`，同一图片路径、来源或内容重复时会拒绝加载。调整工作日回复时间时编辑 `contact_reply_days`，当前为 `[1, 1]`。
5. 更新企业证件时，只把完成水印审核的 WebP 放入 `public-credentials/`。在 `company_documents` 配置 basename、SHA-256 和五语标题。原始 PDF 及未加水印素材留在企业私有存储。
6. 重启 3080 审阅服务，核对产品卡、详情、公司证件和商务链接。验证后，将变更过的包、发布清单和用到的图片作为同一次农业发布提交。

公开门户可在 `release.json` 的 `brand_names` 中设置各语言的品牌简称，未配置的语言沿用行业包品牌名。首页和企业介绍可从 `seo-pages.json` 读取各自的简介。农业方案修改品牌或简介后运行 `python prepare_google_content.py`，同步生成搜索内容和发布清单哈希，再重启审阅服务。

`prepare_public_catalog.py` 用于本地已有下载源文件时批量处理目录照片。常规站点启动直接读取已生成的 ZIP 和 WebP。

## 5. 正式域名与 Cloudflare Tunnel

Apple Silicon 可使用 `compose.public.yaml` 启动正式门户和 Cloudflare 连接器。它们共享容器网络，Cloudflare 源站为 `http://127.0.0.1:3080`。设置 `GROWTH_PUBLIC_ORIGIN`、`GROWTH_RELEASE_DIR` 和 `GROWTH_TUNNEL_TOKEN_FILE` 后执行 `docker compose -f compose.public.yaml up -d --build --wait`。现有 `compose.yaml` 用于本机后台和导入预览。

准备已接入 Cloudflare 的域名、具有该域名管理权限的账号及一台安装 `cloudflared` 的主机。示例使用 `portal.example.com`，部署时替换为实际域名。

先在正式主机创建新的私有数据目录。当前「商务联系」方案可以直接使用基础依赖启动：

```sh
export GROWTH_PUBLIC_ORIGIN=https://portal.example.com
python -m growth.public --port 3080 --release ../china_agri_growth/release.json --db /absolute/private/path/production-inbox.sqlite3
```

Windows PowerShell 在运行前使用 `$env:GROWTH_PUBLIC_ORIGIN = 'https://portal.example.com'`。使用服务管理器部署时，将环境写入该服务的私密配置。进程要求公网请求的 Host 与配置域名一致。连接前可用 `curl -H 'Host: portal.example.com' http://127.0.0.1:3080/healthz` 核对应用进程。

在 Cloudflare 建立持久 Tunnel，将已发布应用的 hostname 配为 `portal.example.com`，类型选 HTTP，源站地址填写 `127.0.0.1:3080`。保留公网 Host。只把这个端口映射到公网。仓库、原始证件、3001 运营预览、3081 内部收件箱和 SQLite 库由运营人员另外保管和访问。Tunnel 令牌由主机密钥存储提供。[Cloudflare Tunnel 设置](https://developers.cloudflare.com/tunnel/get-started/)

对外验收时从主机以外的网络检查 HTTPS、五语言、目录和证件、商务联系方式、`robots.txt`、`sitemap.xml`。确认旧询盘链接能跳转至商务联系。正式域名与 Tunnel 尚需在目标环境配置及实测。

## 6. 可选的 Google 登录和内部收件箱

当前行业发布清单选择商务联系渠道，Google OAuth 只适用于以后重新启用在线表单的独立发布配置。启用步骤、Windows 联调和内部收件箱见 [发布与询盘配置](PUBLIC_LAUNCH_ZH.md)。固定公网域名后，在 Google Cloud 登记 `https://portal.example.com/auth/google/callback`。Google 客户端 JSON、后台密码和正式询盘库由本机或生产主机私有存储管理。

## 7. 校验、备份和回滚

```sh
python -m unittest discover -s tests -v
python tools/validate_package.py ../china_agri_growth/import.zip
python -m tools.database backup /absolute/private/path/production-inbox.sqlite3 /absolute/private/path/inbox-backup.sqlite3
python -m tools.database restore /absolute/private/path/inbox-backup.sqlite3 /absolute/private/path/inbox-restored.sqlite3
```

备份和恢复目标为新文件。恢复后用独立监听器检查数据和权限。回滚应用或内容时使用上一对经过验证的框架提交和行业提交，先核对包与证件哈希，再重启服务。正式数据库和应用版本分别管理，避免在内容回滚时覆盖新收到的数据。

ARM64 Docker Compose 当前用于本机框架预览，另见 [Mac 部署文档](MAC_DEPLOYMENT_ZH.md)。测试结果与生产功能进度见 [实测报告](TEST_REPORT.md) 和 [实施状态](IMPLEMENTATION_STATUS.md)。
