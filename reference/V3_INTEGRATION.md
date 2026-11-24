# 历史通用技术摘录（仅参考，V7 规范优先）
# V3｜生产级 SEO/AEO/GEO 集成规格
2026-11-24；本文件优先于 V2，V2 优先于 V1。继承全部业务范围、语言、资质和产品真实性约束。本文是实现规格，非已开发系统。

## 架构
Next.js + FastAPI + PostgreSQL + Redis/Celery + S3；公开站与管理权限分离。自有数据库是产品、证据、询盘、收入及任务状态的唯一权威。外部开源工具独立容器或开发环境运行，统一 provider adapter，不直接跨库写入。任务总线：scheduler→job→provider→raw artifact→normalizer→数据库→review→dashboard。任何工具不得自动改线上 robots、canonical 或发信。

## 适配层契约
Provider 接口：capabilities(), healthcheck(), estimate_cost(request), execute(request), normalize(response)。输入包含 provider、project_id、market、locale、device、surface、target、date、request_id、budget。返回 status(success/partial/failed/not_configured)、observed_at、source_method、raw_ref、schema_version、units、cost、warnings。保留响应哈希、采样范围、供应商与版本；无数据=null；失败不计有效样本。按 project/provider/request hash 设置唯一幂等键，429 遵守 Retry-After，指数退避，预算预留及实际结算，死信队列，敏感字段脱敏。外部 URL 审计禁止访问私网和云元数据，限制重定向、响应大小、域名与并发。

## 模块落地
1. SEO 技术：原生 metadata、canonical、双向 hreflang、sitemap、robots、SSR、真实 JSON-LD；草稿禁止索引。qiaomu 用于开发审计；Lighthouse CI 按语言及模板运行；SEOnaut/SiteOne 选一做全站爬取，导入问题而非复制 UI。审计发现→证据→影响/置信度→PR→测试→审核上线→复测。
2. 关键词/排名：优先 GSC、Yandex 官方数据与 CSV；OpenSEO 或 SerpBear 提供付费精确 SERP 适配，保留国家/语言/设备/查询/日期/数据源。两种位置口径独立图表；无授权不采集。
3. Buyer intent：沿用 V2 六项权重；任一缺项记录 unknown，展示覆盖率，不用零填充。业务准入与实际交付独立硬门槛。真实客户问题脱敏后聚类，合成问题单列；每集群一主商业页，其他为规格、价格、物流、付款、检疫及信任内容。页面发布审批检查来源、翻译、授权图片、市场准入及 CTA。
4. AEO/GEO：借鉴 GeoLook 任务状态与 Tracker 的多平台检测结构。高意图非品牌问题按周重复3次，预算不足时优先 P0；每次记录实际搜索面、检测方式、地区、模型、原文、引用域名、品牌别名、推荐判定及人工复核。普通模型 API 与真实消费者搜索面不混算。无成功样本指标为 null。不得把可抓取性、llms.txt 或评分当作推荐保证。
5. Authority：仅真实行业协会、展会、合作商、媒体及可引用采购指南；记录外链及品牌提及的证据、相关性、存活和归因。人工审核触达，退订及来源授权；禁止购买垃圾外链或伪造案例。
6. CRM 与收益：RFQ→去重→有效线索→报价→成交→确认收入→实际毛利。first-touch/last non-direct/自报来源独立，未知归因单列；退款冲减，多币种按日期汇率转换；成本含 API/人工/运营，毛利ROI=(归因毛利-成本)/成本。归因不是因果。跨项目数据按权限隔离。

## 具体新增表
provider_configs(id,project_id,provider,secret_ref,enabled,monthly_budget,capabilities_json); provider_runs(id,config_id,request_hash,status,requested_at,observed_at,method,region,raw_ref,estimated_cost,actual_cost,error_code); artifacts(id,sha256,object_key,mime,retention_until); growth_tasks(id,project_id,source_type,source_id,owner,status,priority,evidence_id,verification_id); prompt_versions(id,case_id,text,locale,brand_flag,version); citation_observations(run_id,url,domain,brand_match,review_state); cost_ledger(id,provider_run_id,currency,amount,fx_date,category). 添加项目级 RBAC、唯一约束和索引。已有 V2 表优先扩展，避免重复。

## API 与后台
/admin/growth/providers GET/POST，/{id}/test POST；/jobs/run POST 返回202+job_id；/jobs/{id} GET、/cancel POST；/audits/import POST；/prompts/{id}/runs GET；/costs GET；/growth/tasks/{id}/review POST。所有写入审计，凭证只写不可读。中文后台：项目总览、客户问题、商业意图、内容地图、审计证据、搜索趋势、AI问题/平台矩阵、行业外链、CRM收入归因、任务和费用。演示与真实模式分离；默认关闭付费调用和外发。

## 交付路线与验收
上线验收区分：代码通过测试、已部署可观察、平台已处理、业务结果已观察。每个阶段提交迁移、测试报告、.env.example、中文操作说明及回滚步骤。固定开源依赖版本和许可证，生产网络按最小权限设置。客户仅获取合同约定功能及自己的数据，内部通用方法与凭证不公开。
