# 历史通用技术摘录（仅参考，V7 规范优先）
# V6 AI Search Growth OS — 内部开发规格
2026-11-24；继承 V1–V5；先 Demo 再真实实现。本文为新增要求，不是已经实现的软件。
## 1. 商业产品参考与边界
AthenaHQ：指挥中心、引用来源分析、内容缺口、行动建议；Semrush：搜索/AI联合监测、竞争差距、主题与信源机会。Geowise、MaxAEO、Generforce、SheepGeo、AIBase：根据用户提供介绍参考信源穿透、多模型、购买旅程、诊断和基线；其具体套餐、API、数据覆盖未独立核验，不写入承诺。不得复制专有代码、商标或私有数据。
## 2. 开源集成优先级
OpenSEO (MIT) 参考 SEO 数据适配，DataForSEO 等数据另付费；Limelit Open (Apache-2.0) Go/SQLite/MCP，先试运行独立监测服务，核验 ARM64、导出与认证能力；OpenGEO Platform 参考监测到内容 Studio 的闭环，许可证及实现完整度待核验；GEO/AEO Tracker (MIT) 参考提及/引用解析与审计，实时检测依赖 Bright Data 等；qiaomu-seo 用于开发审计。Chinese-Geo、geo-monitoring、GoodieAI、Elmo、omni_geo、AI Visibility Tracker 仅候选，未核验许可证及运行结果前不得引入生产代码。每个上游记录 commit SHA、许可证、SBOM、依赖漏洞、适配测试、数据服务条款。不要部署重复平台；主库 PostgreSQL，独立工具仅使用受限适配器读写，禁止直接跨应用共享 SQLite。
## 3. 九个新增运营页面
1. AI 指挥中心：按国家/语言/产品/引擎/购买阶段筛选，展示样本数、成功率、品牌提及、推荐、引用和趋势。
2. Prompt Lab：客户问题库、真实询盘脱敏导入、人工审核、版本、实验分组、商业意图分数、非品牌优先。
3. 引擎管理：官方联网 API、授权 SERP 数据供应商、人工证据导入；普通模型与消费者界面分别显示。未接入显示未配置；无授权不自动采集。禁止绕验证码、风控和登录限制。
4. 信源穿透：回答→引用 URL→规范化域名→来源类别→品牌/竞品→关联商业主题；区分原始引用、跳转、推断关联；保存原始证据与时间戳。来源图只表示观察关系，不宣称因果。
5. 竞争差距：同问题同引擎同地区比较；记录竞品出现而自身未出现的机会及共同引用来源。
6. 内容 Studio：企业事实库、产品证据、引用来源、采购内容 brief、多语言草稿、审核、发布、回滚及 URL 版本。缺少行业准入或供应事实时禁止商业承诺。禁止垃圾外链及批量低价值内容。
7. Action Center：问题发现→建议→分派→审核→执行→重新采样→验证；优先级按商业意图、缺口、证据置信度、可行性、成本/工作量计算；合规门槛硬阻断。
8. 实验中心：同一 prompt 版本、引擎、区域、采样模式及对照窗口；记录变化与混杂因素，允许结论不充分。
9. 收入归因：匿名会话到 RFQ、报价、订单；first/last touch 分开呈现，AI自报来源、referrer、UTM 分开，未知不强行归因；订单金额/毛利按真实财务记录，汇率及退款可追溯。
## 4. 监测指标
## 5. 采样与费用
## 6. 数据库增量
所有业务表 tenant_id，复合外键约束租户；prompt_versions、engine_configs（只存 secret_ref）、sampling_runs、answers、brand_aliases、brand_mentions、citations、source_domains、source_opportunities、content_briefs、content_versions、actions、experiments、attribution_events、cost_ledger。原始回答及截图私有对象存储；带来源、时间、哈希；脱敏、保留期限、删除策略。任务 unique(tenant_id,run_id,prompt_version_id,engine_id,repeat_index) 防重复，记录解析版本；保留原始不可变证据及重解析记录。跨租户访问测试。
## 7. API 与适配契约
POST /api/v1/geo/runs (202, job_id); GET /geo/runs/{id}; GET /geo/metrics; GET /geo/sources; GET /geo/opportunities; POST /geo/actions; POST /geo/actions/{id}/approve; POST /geo/import; GET /geo/budget。权限与租户从服务端会话获取，不能信任客户端 tenant_id。Adapter.capabilities()、estimate_cost(request)、submit(request)、poll(handle)、normalize(raw)、health()；标准结果包括 mode, engine, prompt_version, locale, region, answer_text, citations[], mentions[], raw_evidence_ref, cost, status, error_code。每家供应商实现契约测试与录制脱敏 fixtures；未配置可人工导入或明确 Demo 数据。禁止任意 URL 抓取导致 SSRF（校验解析 IP/重定向、限制网络和大小）。
## 8. Mac mini M4 与 Demo
继承 V4 资源档位、PgBouncer、缓存、Celery、限流、备份及 k6。监测后台任务不得阻塞 RFQ；先使用一个轻量适配器，16GB 默认不同时运行多个监测应用。Demo 首页及上述9个页面可操作、模拟 3 引擎/30 prompts、信源图、行动审核、内容发布模拟、复测和归因；持久化在独立 demo 数据库，显著标识，禁付费/真实发送/公网发布。使用真实产品照片与已提供联系方式，不公开资质原件。继续开发真实系统，不等待逐阶段确认，外部收费及发布等需授权。
## 9. 验收
三种模式明确区分；失败样本不计入有效分母；同一来源 URL 规范化去重；竞品缺口可追溯原始回答；行动审核及复测闭环；同名品牌人工复核；预算并发预占无超支（已知费用上限内）；断电/重启任务幂等恢复；双租户越权测试；100前台/20后台为压测目标非实测；所有缺失数据为 unknown；生产服务无 demo 假数据；输出实际截图、测试日志、部署文档、版本锁和未完成项。
## 10. 参考来源
https://www.semrush.com/kb/1503-prompt-tracking
https://www.semrush.com/kb/1596-visibility-overview-report
https://www.semrush.com/kb/1598-competitor-research-report
https://answers.athenahq.ai/athenahq-source-analysis-citation-tracking
https://github.com/every-app/open-seo
https://github.com/cangqiaoGEO/opengeo-platform
https://github.com/limelit-co/open
https://github.com/danishashko/geo-aeo-tracker
https://github.com/Open-Source-SEO-Tools/ai-visibility-tracker
https://github.com/mrlubos/elmo-fork
https://github.com/qingqingpi/Chinese-Geo
https://github.com/lhaovo/geo-monitoring
https://github.com/lorin-code/ai-geo-monitoring
https://github.com/moajez/omni_geo
