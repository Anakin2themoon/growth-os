# 历史通用技术摘录（仅参考，V7 规范优先）
# V2 增长引擎实施规格（优先于 V1 的 SEO/GEO 章节）

## 1. 目标与依赖
参考 https://github.com/joeseesun/qiaomu-seo （MIT，已读取 README 与 SKILL.md）。Codex 执行 `npx skills add joeseesun/qiaomu-seo`，检查 skill 安装位置与版本，记录上游 commit、许可证，保留版权。该项目是 Agent Skill，不是生产监控 API。参考其 scripts、schemas、references 和 data/seo-source-registry.json；先核验文件及接口，再适配，不假设可以直接调用。运行上游 README 所列 validate_skill.py、validate_knowledge.py、validate_audit.py（按实际安装路径）；生产任务使用固定版本、结构化输入输出、最小权限，不允许运行任意生成命令。

## 2. 工作流
客户问题（CRM/销售人工记录/站长数据/授权关键词数据）→脱敏去重→按语言、国家、产品、购买阶段聚类→意图评分→页面映射→事实及准入核验→内容 brief→翻译及审核→发布→技术审计→排名/AI可见性→询盘归因→月度复盘。保留真实问题和人工合成测试问题的来源区别，不上传客户个人信息到模型。
评分 = 购买意图35% + 产品匹配20% + 市场匹配15% + 订单价值15% + 交付可行性10% + 需求证据5%，每项0–100；缺失为 null 并标记待核验，不得伪造。80以上P0，65以上P1，45以上P2。准入不明或供货未确认独立阻断供货承诺，不因高分绕过。每月人工调整权重，保留版本。

## 3. 行业权威模块

## 4. 技术 SEO 与 AEO
按 qiaomu 顺序：访问→发现→抓取/渲染→可索引性→canonical/hreflang→页面意图→内链→测量。记录发现/选中/抓取/渲染/失败/未检查数量，区分观察/推断/缺证，影响与置信度独立。审计默认只读，修复生成 PR/差异/回滚，人工批准上线。检查 SSR HTML、状态码、重定向、robots、sitemap、canonical、hreflang 双向、孤立页、JSON-LD、移动端、图片、CWV。结构化数据仅标真实可见字段，禁止假 Offer 或评分；FAQ 内容可读不等于富结果资格。OAI-SearchBot 与 GPTBot 分开配置；Google AI 以基础 SEO 为准，不依赖 llms.txt 或专用 schema。站长报告可用性以实际授权账号为准。官方规则需有来源、核验日期、过期提醒。

## 5. 双监控
Google Search Console：按日期/国家/设备/查询/页面保存 clicks, impressions, ctr, average_position；平均位置不等于固定排名。Yandex Webmaster/Bing 同样保留独立口径。精确SERP使用授权供应商并记录城市、语言、设备、日期；不混合不同口径。缺API可 CSV 导入，空数据不是零。
AI：固定问题库按国家、语言、产品、阶段、意图评分、品牌/非品牌区分。优先非品牌客户问题。ChatGPT Search、Google AI、Perplexity、Copilot 各自保存实际检测方式（人工界面/搜索API/普通模型API）、模型、地区、日期、原回答、链接、提及、推荐、竞争品牌、错误。普通API不得冒充消费者界面；AI无回答和检测失败单列。每周高意图问题重复3次（预算可调），不自动规避平台限制。提及率=提及品牌的成功有效回答/有效回答；推荐率、域名引用率同理独立计算，按平台/语言/问题分层显示样本数；无样本显示 unknown。人工抽样核对实体别名、同名误判及引用真实性。

## 6. 数据模型及 API
在原模型基础新增：buyer_questions(id,locale,market_id,product_id,stage,source_type,source_ref,redacted_text,verified_at); intent_scores(question_id,weights_version,components_json,score,confidence,eligibility); clusters(id,pillar_page_id,market_id,product_id,locale); keyword_page_map(keyword_id,page_id,intent,primary_flag); content_briefs(id,cluster_id,question_ids,claims_json,status,reviewer); evidence_sources(id,url,checked_at,expires_at,type); audit_runs(id,mode,coverage_json,upstream_version,status); audit_findings(run_id,url,category,evidence_type,evidence_ref,impact,confidence,effort,fix,verification); search_metrics(provider,date,page,query,country,device,metrics_json); prompt_cases(id,question_id,brand_flag,version,active); prompt_runs(id,case_id,provider,method,model,region,locale,run_at,status,answer,citations_json,mentioned,recommended,cited,competitors_json); authority_targets(id,domain,category,relationship,evidence,status); backlinks(id,target_id,source_url,destination_url,rel,first_seen,last_seen,status); touchpoints(id,visitor_id,lead_id,channel,landing_page,referrer,utm_json,time); deals(id,lead_id,status,currency,contract_value,recognized_revenue,actual_cost,fx_rate,fx_date); experiments(id,hypothesis,treatment,comparison,window,guardrails,decision,status); job_runs(id,type,idempotency_key,status,cost,error,retry_count).
API /api/admin/growth/questions, /scores, /clusters, /briefs, /audits, /search-metrics, /prompt-cases, /prompt-runs, /authority, /backlinks, /attribution, /experiments, /jobs; CRUD 分页筛选及 RBAC；POST /audits/run、/prompt-runs/run、/imports/search、/briefs/{id}/review；异步返回 job_id，重试幂等、预算限额、审计日志。公开 RFQ 关联匿名 session/landing page，不向统计系统发送邮箱电话。私有证件与客户资料不得公开或索引。凭证加密、环境变量、日志脱敏、SSRF防护、速率限制、备份恢复。

## 7. 收入归因
RFQ提交→人工判定有效（真实企业采购、可联系、品类及目的地匹配、明确数量或采购计划）→报价→成交→确认收入→实际毛利。按企业及需求去重，重复询盘不重复算。记录 first-touch、last non-direct、辅助触点、自报来源（询问是否由AI推荐）；未知保留 unknown，AI引用不等于访问或成交。CRM关联 deal ID，按会计确认收入计量，合同额单列；多币种按记录汇率折算，退款冲减。每种归因模型独立展示，不相加。渠道成本含内容/工具/人工及外链开发实际成本。有效询盘率=有效询盘/去重询盘；有效线索成本=渠道成本/有效线索；成交率=成交线索/有效线索（同一成熟 cohort）；ROI=(归因毛利-渠道成本)/渠道成本，零分母为未知。不要将归因等同因果。

## 8. 中文后台
增长总览（实际收入、毛利、有效询盘、成本、渠道）、购买问题库、内容集群图及页面缺口、SEO技术审计及问题队列、Google/Yandex排名、AI问题与竞品矩阵、行业外链与提及、归因漏斗、实验、API/任务/预算配置。筛选国家/语言/产品/渠道/时间；原始证据可追溯、CSV导出、所有演示数据显著标注，不混入真实统计。

## 9. 自动化与验收
P0：门户+RFQ+归因事件+问题库+页面地图+发布门槛；P1：审计、站长CSV及API、内容集群、权威任务；P2：AI监控、收入归因、实验及预算优化。每日技术轻检、每周完整抽样/AI检测、每月外链与收入复盘，后台可暂停、重试、设预算。真实 API 未配置时用明确标记的 fixture 或手工导入，不伪造实时结果。
测试：配置语言 SSR 和 RTL；hreflang 双向；草稿不进入 sitemap；未核准市场阻断承诺；无来源事实阻断发布；审计只读；重复任务不重复收费；缺失值非零；失败AI样本不计有效分母；引用/推荐区分；重复RFQ去重；多币种、退款、归因分母及隐私；授权发送、权限隔离；端到端从关键词/问题到页面到 RFQ 到成交报表。部署后区分已实现、线上可观察、平台处理、业务效果四阶段，不保证排名或收入。
