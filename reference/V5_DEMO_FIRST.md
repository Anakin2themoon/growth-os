# 历史通用技术摘录（仅参考，V7 规范优先）
# V5.0 Demo First — 一次性开发总规范
2026-11-24 | 内部保密 | 在 V4 基础上增量，不删除任何历史需求。
## 0. 执行顺序与边界
读取本文件、AGENTS.md、V4_MAC_DEPLOYMENT.md、V3_INTEGRATION.md、SEO_AEO_V2.md、README.md、data/。冲突按 V5→V4→V3→V2→V1；V5 仅调整交付顺序及预览隔离，不降低历史业务要求。先检查本地已有代码，避免覆盖用户修改。创建任务清单 docs/IMPLEMENTATION_STATUS.md，每项标记未开始/实现/测试通过/受阻；不等待逐阶段确认，完成 demo 后继续实施真实业务；只有外部付费、公开发布、对外发送、真实凭证配置等外部动作需要用户授权。没有密钥时继续完成本地实现和明确标注的模拟适配器，不伪造上线或测试。
## 1. P0 预览版优先
后台中文页面：运营总览、产品/图片/市场/内容、SEO（关键词/页面映射/审计/排名）、AEO（问题/意图/集群）、GEO（平台/样本/引用/竞争品牌）、行业外链、客户开发、CRM（询盘/报价/订单）、Agent任务、系统监控、权限/设置/预算。每页至少有真实交互（搜索、筛选、详情、表单、状态切换），禁止仅展示无操作卡片。Demo 的新增/编辑/RFQ 可在浏览器 localStorage 中持久化，重置示例数据；明显标注“演示数据/仅本机”，不使用真实客户隐私。不能将 localStorage 方案用于真实业务。图表注明样本来源；CPU/内存模拟数据不得冒充实测。Demo 和生产使用不同环境、存储命名空间与数据源；demo 禁止公网暴露，robots noindex 仅为补充而非访问控制。
## 2. 首个可演示闭环
## 3. P1–P5 真实实施
P1：按 V1/V4 实现真实 FastAPI、Postgres/Alembic、产品及市场审核、RFQ 幂等、认证与RBAC、CRM持久化、邮件 outbox，前端通过统一 service interface 从 fixture 切换到真实 API，不在组件混写数据源。后台生产空库显示空状态；演示 seed 仅测试库。
P2：按 V2/V3 实现技术审计、SEO/关键词/真实客户问题/内容集群、AEO/GEO 监测与证据、行业外链、官方数据导入、授权 API 适配；qiaomu-seo 及其他开源组件先核验版本许可证与供应链再接入，不复制未知代码；无凭证状态 not_configured，不能冒充真实监测。
P3：按 V1–V3 完成目标买家开发、去重评分、人工审批、翻译、报价、订单、收入归因、费用预算；客户数据最小权限，严禁未授权营销及生成虚假商业承诺。
P4：按 V4 实现 ARM64 Compose、16/24/32GB资源档位、PgBouncer、独立 Redis broker/cache、Celery 队列、关键任务保留资源、幂等与乐观锁、后台降载、部署/备份/恢复、海外接入配置。Mac 实际硬件未知，先检测；公开门户 CDN、后台私有访问、目标国家访问测试。未完成公网配置不阻断本机开发。不要开放数据库端口。
P5：lint/typecheck/unit/integration/Playwright、k6 独立压测、并发冲突/跨租户越权/重试/备份恢复/断网测试，记录真实结果与环境。参考 V4 100 公共浏览 VU+20 后台 VU+5 并发 RFQ 的初始目标；无 Mac 环境标记待实机验证，不虚构性能。交付完整代码、锁文件、迁移、测试、Docker、中文使用手册、部署手册及未完成事项。
## 4. 验收矩阵
- Production：真实 RFQ 落库、幂等、角色/对象授权、数据隔离、未审内容不可公开、图片权限、独立任务、错误状态。
- SEO：可抓取 HTML、canonical、双向 hreflang、sitemap、robots、真实结构化数据；demo/admin 不公开索引。
- AEO/GEO：问题来源、评分证据、平台与检测方式独立、失败分母、费用限额、原文引用。
- Ops：真实压测报告、备份还原、资源预算、日志脱敏、密钥不入库/代码、外部监控。
## 5. 交付文件
`docs/IMPLEMENTATION_STATUS.md`, `docs/DEMO_GUIDE.md`, `docs/USER_GUIDE_ZH.md`, `docs/MAC_DEPLOYMENT_ZH.md`, `docs/TEST_REPORT.md`, `.env.example`, `compose.yaml`, `scripts/demo.sh`, `scripts/deploy-mac.sh`, `scripts/backup.sh`, `scripts/restore.sh`, `scripts/health-check.sh`, `tests/`。提供 demo 和 production 启动命令、真实已实现/未配置/未验证状态、登录初始化说明；不提交真实凭证。所有客户公开材料仍仅在 customer_PUBLIC，内部研究和资质原件不得进入构建上下文。
