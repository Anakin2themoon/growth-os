# Growth OS V7 通用框架开发包
本包为开发规格、方案协议、校验器及独立虚构示例，不是已经运行的完整 SaaS。先搭建通用内核，再导入行业方案。禁止把行业名称、企业联系方式、产品字段或业务规则硬编码进内核。
## 开发入口
1. 读 AGENTS.md、docs/ARCHITECTURE.md、docs/IMPORT_CONTRACT.md、docs/ACCEPTANCE.md；历史通用摘录和 research 仅作为实现参考，冲突以 V7 为准。
2. 先开发本地交互 Demo：用 examples/generic-demo.zip 与 examples/service-demo.zip 验证同一代码产生两种站点。无真实外发、付费和公网发布。启动后给实际访问地址和截图，再继续完成生产功能。
3. 实现行业导入向导、通用组件渲染器、数据模型及多租户隔离；然后实现 SEO/AEO/GEO、CRM、自动化、并发和 Mac mini M4 部署。
4. 外部行业包只将内部的 import.zip 上传；不要上传包含资质或历史档案的外层交付包。
## 当前可运行的小工具
`python -m pip install -r requirements.txt`（建议虚拟环境）
`python tools/validate_package.py examples/generic-demo.zip`
校验器仅做离线结构、哈希、路径及基础数据契约验证；生产导入器、数据库、门户和监控仍由 Codex 实现。

## 安装与运行

从 [中文搭建手册](docs/SETUP_ZH.md) 开始。手册包括双仓库克隆、行业包维护、本机审阅、Cloudflare Tunnel、测试和备份恢复。

[通用预览](docs/DEMO_GUIDE.md) · [中文操作手册](docs/USER_GUIDE_ZH.md) · [发布与 Google 询盘](docs/PUBLIC_LAUNCH_ZH.md) · [ARM64 预览部署](docs/MAC_DEPLOYMENT_ZH.md) · [实施状态](docs/IMPLEMENTATION_STATUS.md)

门户使用 Python 服务端 HTML 和独立 SQLite。原始 V7 规范保留为架构及生产验收依据。
