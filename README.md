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

## 已实现的本地预览

[启动与验证](docs/DEMO_GUIDE.md) · [中文操作手册](docs/USER_GUIDE_ZH.md) · [ARM64 预览部署](docs/MAC_DEPLOYMENT_ZH.md) · [实施状态](docs/IMPLEMENTATION_STATUS.md) · [测试记录](docs/TEST_REPORT.md)

本机预览使用 Python、服务端 HTML 和独立 SQLite，作为方案协议及用户工作流的可运行实现。原有文档中的生产技术栈与目标仍是后续验收依据。
