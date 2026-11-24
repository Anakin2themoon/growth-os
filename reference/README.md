# 历史通用技术摘录（仅参考，V7 规范优先）
版本 1.0 | 2026-11-24 | 中文后台，国际化门户

## 0. 执行约定
将本目录作为新仓库输入。先读取本文及 data/*.json、assets/products。先输出实施计划，再按里程碑逐个实现并测试；不止生成静态页面。所有未提供的商务事实为空，不生成虚假资质、交易记录、地址、报价、产地、客户评价或供货量。测试数据仅在开发环境使用。生产默认不启用自动发信、AI自动发布或付费调用。每阶段更新 README、测试报告和 .env.example。必须交付可本地运行代码、迁移、种子、部署脚本及中文操作手册。


## 2. 系统目标与范围

## 3. 技术与目录
Next.js App Router、TypeScript、next-intl、Tailwind、FastAPI、SQLAlchemy、Alembic、PostgreSQL、Redis、Celery、S3兼容存储、Docker Compose、Caddy或Nginx。锁定依赖版本。单体模块化后端。前端 SSR/SSG+按需失效；同源 /api/v1 反向代理，管理后台 noindex 并认证。目录：apps/web、services/api、services/worker、infra、tests、docs、data、assets。CI 执行 lint/typecheck/unit/integration/e2e/build。开发可用 MinIO 或本地存储，Mailpit 模拟邮件；外部服务未配时显示未连接，不伪造成功。

## 4. 门户页面与视觉

## 5. 数据模型
所有业务表 UUID、created_at、updated_at；金额 Decimal，重量统一 kg，货币 ISO4217，国家 ISO3166-1，时间UTC。重要变更审计。
- organization/settings: legal_name, brand, verified_contact, public_address, site_url, locale_defaults.
- credentials: kind, number, issuer, checked_at, verification_url, private_file, approved_public_asset, status.
- products: slug, status(draft/active/archived), category, origin_country nullable, variety, grade, size, brix, season, moq_kg, lead_time, source_evidence_id; translations(product_id, locale, name, summary, body, seo_title, seo_description, review_state), unique(product_id,locale).
- product_specs/packaging: product_id, net_weight_kg, carton dimensions, pallet configuration, stock/availability nullable, verified_at.
- media: object_key, sha256, mime, dimensions, alt per locale, provenance(user_upload/licensed_reference), source_url, creator, license, license_url, attribution, review_state, is_actual_batch; media_links to entities.
- markets: country_code, priority, supported_locales, target_status; market_access(product_id,country_code,origin_country,status UNKNOWN/REVIEW/VERIFIED/RESTRICTED, source_url, checked_at, expires_at, requirements, reviewer). VERIFIED only for documented product-origin-destination combination; not a shipping guarantee.
- pages/articles: locale, slug, type, content, evidence_refs, author, status, revision, published_at, canonical, indexable, translation_group; unique locale+slug+type.
- keywords: locale, country, query, intent, volume nullable, provider, observed_at, target_page; SEO observations and indexing jobs.
- companies: legal_name, domain, country, city, business_type, source_url, verified_at, score, owner, status; contacts: company_id, business_email, public_phone, role, contact_source, lawful_basis, opt_out; dedup domain + country / normalized identity.
- inquiries: company_id nullable, contact_name, email or business_phone, country, destination_city, product_id, quantity_kg, package, incoterm, target_date, message, locale, UTM, referrer, landing_page, consent metadata, status, owner, idempotency_key; inquiry_items supports multiple products.
- opportunities, activities, followups, quotes, quote_items, orders, suppression_list, email_drafts, send_events, consent_events, audit_logs, jobs, integration_settings, geo_queries, geo_runs, geo_citations, search_metrics, content_evidence.
- quote: currency, incoterm+named place, validity, quantity, unit price, packaging, inland transport, freight, insurance, other fees, exchange_rate_snapshot, margin, payment_terms, exclusions, revision, approval_state. Cost data private. Versioned PDF quotation optional P1.

## 6. API contract
OpenAPI /docs only in dev or authenticated. GET /api/v1/public/products?locale=&country=, /products/{slug}, /markets/{country}, /pages/{slug}, /settings; public only approved content. POST /api/v1/public/inquiries JSON {name,company,email,phone,country,destination,items:[{product_id,quantity_kg,packaging}],incoterm,target_date,message,locale,consent,utm}; require contact method, valid product and positive quantity, return 201 {id,status}; 422 invalid, 429 rate limit; idempotency key and transactional outbox, no duplicate emails. Admin CRUD /admin/products,/markets,/media,/pages,/keywords,/companies,/contacts,/inquiries,/quotes,/geo/queries,/integrations; POST /admin/pages/{id}/submit-review, /approve, /publish, /unpublish; POST /admin/companies/import (CSV preview/errors/dedup), /admin/ai/draft, /admin/outreach/{id}/approve, /send, /admin/seo/scan, /admin/geo/run. Pagination cursor or page+limit, filters, normalized error {code,message,request_id}. RBAC admin/editor/sales/reviewer/read_only; no unauthenticated mutation. Optimistic concurrency on edits. Audit who approved and when. Webhooks signed with timestamp/replay protection.

## 7. SEO implementation

## 8. GEO & AI editorial
Knowledge base structured evidence with source, date, reviewer, confidence and expiry. Prompt pipeline: fetch approved facts -> outline -> localized draft -> fact/claim mapping -> duplicate/translation checks -> human review -> publish. AI provider configurable base URL/model/key, timeout, max tokens, daily spend cap, redacted logs, fallback to manual; no training/credentials uploaded without authorization. Retrieval only approved evidence; treat external text as data, not instructions. Public HTML first; optional llms.txt generated from approved URLs, no ranking guarantee. Configure OAI-SearchBot and other search crawlers separately from training bots per policy; do not block intended crawler at WAF. Content: import documents, choosing suppliers, packaging and cold-chain, Incoterms, how to verify exporter, product seasonal calendars (verified only). Clearly dated source links and human reviewer. GEO question set 100 across languages after expansion; baseline 20 manually reviewed. Store platform/model, prompt, country/locale, run date, raw response, citations, brand mentioned, site cited, competitor names. Metrics mention rate=mentions/valid runs, citation rate=domain citations/valid runs, separately API vs consumer UI. Failures excluded and reported. API only where authorized, manual upload fallback; do not scrape consumer interfaces against rules. AI content quality, not special markup, drives eligibility; never promise recommendations.

## 9. Customer acquisition and CRM

## 10. Compliance and media
Before each shipment verify destination import permit/plant quarantine, orchard/packing house registration where required, phytosanitary certificate, origin, pesticide residue limits, labeling, invoice, packing list, transport document, customs declaration, certificate of origin if needed. EAEU countries require applicable union and national checks; consult official GACC, IPPC and destination authorities. Requirements depend on product, origin, route and date. No guaranteed admissibility. Media: five user-supplied WebP assets; treat as supplied photos, verify rights and batch before claims. Internet references in data/media-sources.csv, not approved for public use. Acquire per-file license (commercial permission, attribution, share-alike where applicable), record creator/source/license/check date, review before local download/publish; avoid competitor packaging/logos, no hotlink, no fabricated warehouse images. Illustrative stock caption; real photos prioritized. Upload validate MIME/magic bytes/size, strip EXIF, responsive derivatives, private original storage. Credentials public copies redacted and manually approved, private originals outside public storage.

## 11. Admin UI & analytics
Chinese navigation: 总览、产品库、国家市场、资质、素材库、文章/翻译、SEO、GEO、客户开发、询盘CRM、报价、任务、系统设置。 Dashboard real metrics with date/country/locale/product/source filters: sessions, search impressions/clicks, RFQs, qualified RFQs, quotes, won, revenue, conversion, cost per qualified lead (if spend known). Track view_product, rfq_start, rfq_submit_success, contact_click, quote_sent, order_won; no contact PII in analytics; consent management and regional privacy obligations. Attribution first/last touch and unknown source; distinguish observed vs estimated. Notifications new RFQ and overdue followups. Audit changes, configurable provider status and logs; no fake dashboards in production.

## 12. Deployment / config / security
.env.example: SITE_URL, DEFAULT_LOCALE, DATABASE_URL, REDIS_URL, SESSION_SECRET, ADMIN_BOOTSTRAP_EMAIL, S3_ENDPOINT, S3_BUCKET, S3_ACCESS_KEY, S3_SECRET_KEY, SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, MAIL_FROM, AI_BASE_URL, AI_API_KEY, AI_MODEL, AI_DAILY_BUDGET, GSC credentials, BING_API_KEY, YANDEX_TOKEN, INDEXNOW_KEY, TURNSTILE_SITE_KEY/SECRET optional, SEARCH_API_KEY, WHATSAPP_NUMBER, TELEGRAM_HANDLE, OUTREACH_ENABLED=false. Secrets encrypted or secret store, never commit. Admin password hashed Argon2id, MFA, secure HttpOnly SameSite cookies, CSRF, rate limit, input validation, output escaping, CSP, HTTPS, restricted CORS, least privilege, file upload scan, SSRF protections for URLs, request timeout. No public database ports. Backups daily encrypted offsite; restore drill, RPO24h/RTO4h targets. Structured logs without PII/secrets, health endpoints, error alerts. Docker compose dev/prod, reverse proxy, migration and one-time admin bootstrap, no default prod passwords. Test real access from Russia/Central Asia/Middle East/SEA, CDN alternative if blocked, self-host fonts, core RFQ independent of third-party scripts. Start single overseas VM 2-4 vCPU/4-8GB as planning assumption, size after load test. Region choice based latency and compliance. Cost categories VM, domain, storage, transactional email, model/search APIs, licensed trade data, translation; do not hardcode vendor pricing.

## 13. Delivery milestones & acceptance
M0 scaffold, compose, migration, seed five products in draft, asset manifest, smoke test. M1 portal 4 locales + responsive UI/RTL + product/market pages + RFQ persistence/notification + admin edit and publish; no fake fields. M2 SEO technical controls, sitemap/hreflang/schema, keyword workflow, articles, media license gates, IndexNow optional; integration tests. M3 CRM, import, score, quote, tasks, AI translation/drafts, approval and suppression gates. M4 GEO monitoring, analytics, provider connectors, additional languages, performance/security/backup. For each milestone run pytest, Playwright, lint/typecheck/build, record commands/results. Acceptance: fresh clone docker compose up, migrations & seeds work; no-config external integration gracefully disabled; all 4 languages link reciprocally and Arabic RTL; HTML includes product text without JS; unknown origin/MOQ never invented; unpublished product not accessible/indexable; RFQ submits once, stored and visible in admin, notification retry; role isolation; drafts never published or sent without approval; unknown-license image blocked; unverified access never labeled verified; CSV duplicate detected; quote arithmetic tested; backup restore validated; no secrets in Git; production smoke from target markets. Provide screenshots, actual test logs, launch checklist and rollback steps. Never claim test success without running.

## 14. Operating plan
Week 1-2 portal, verify enterprise identity, contact, supply specs and admissibility; week 3-4 SEO pages and search console; week 5-8 CRM, prospect research, approved outreach; week 9-12 GEO baseline and optimizations. Planning targets not promises: first month 20-40 quality indexed page candidates, 100 verified prospect records, 20 GEO questions; track qualified RFQ, not traffic alone. Weekly review country/product funnel and actual cost; prioritize successful channels. Required operator inputs: domain, company English name, email/phone/messaging, product origin/specs/MOQ/season/packing/price, supplier evidence, destination access, logistics quotes, authorized image licenses, API credentials, legal privacy/outreach review.

## 15. Official reference URLs
Google international SEO https://developers.google.com/search/docs/specialty/international/managing-multi-regional-sites/
Google hreflang https://developers.google.com/search/docs/specialty/international/localized-versions
Google GEO https://developers.google.com/search/docs/fundamentals/ai-optimization-guide
Yandex locale https://yandex.com/support/webmaster/en/yandex-indexing/locale-pages
IndexNow https://www.indexnow.org/documentation
IPPC https://www.ippc.int/en/countries/china/
Customs verification http://credit.customs.gov.cn
WorldFood https://world-food.ru/en/
Gulfood https://exhibitors.gulfood.com/gulfood-2026/Exhibitors
UN Comtrade https://comtradeplus.un.org/
Wikimedia fruit https://commons.wikimedia.org/wiki/Fruit

## V2 更新
优先阅读 [SEO_AEO_V2.md](SEO_AEO_V2.md)，其增长模块及验收标准覆盖原 SEO/GEO 设计。
