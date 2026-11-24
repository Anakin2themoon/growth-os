# 历史通用技术摘录（仅参考，V7 规范优先）
# V4 Mac mini M4 生产部署及多用户并发规格
本文件优先于 V3/V2/V1；为设计规格，非已运行软件或实测报告。
## 1. 部署架构
ARM64 Docker Compose，Next.js、FastAPI、PostgreSQL、PgBouncer、Redis cache 与 Redis broker 分离、Celery worker/beat、Nginx。公开门户与后台独立域名或路由；仅代理对外，数据库/Redis/管理端不公开。公开页面优先 SSG/ISR，图片版本化并使用对象存储/CDN。多 Next 实例必须共享缓存或统一失效机制，发布后清理边缘缓存；登录态、RFQ、CRM 不共享缓存。优先海外静态托管+本地后台；初期可使用 Cloudflare Tunnel，验证出站连接与俄罗斯等市场可达性，不可用时选合规海外接入节点。静态托管不保证断网期间询盘可用，若需要则建设海外持久化接收端，先落盘再确认，按 UUID 去重同步本地。
## 2. 安装及运行
Mac 执行 `uname -m`、`sysctl -n hw.memsize`、`df -h` 检查 ARM64、内存、磁盘；安装 Apple Silicon Docker Desktop 或其他受支持 Linux VM，确认 `docker version`、`docker compose version`。在实际代码仓库生成 .env（不提交）、执行 `docker compose config`、`docker compose build`、`docker compose up -d`、`docker compose ps`；具体迁移命令由 Codex 随代码提供，独立数据库直连迁移。首次管理员一次性随机密码，强制修改并启用 MFA。关闭自动睡眠、开启来电自动启动（按设备支持情况），有线网络、UPS、预留磁盘空间。Docker Desktop 登录后启动与无人值守重启不同，必须实测断电/重启，不能假定 restart policy 能启动 Docker VM。配置健康检查、外部可用性监控及告警。
## 3. 资源档位（初始建议，非实测）
16/24/32GB 分配 VM 10/16/22GB，CPU 6/8/8，API workers 2/4/4，Next 1/2/2；PG shared_buffers 512MB/1GB/2GB，max_connections 60/100/120；AI 全局并发 3/6/10；浏览器 1/2/3；爬虫 2/4/6。16GB 默认禁止本地重型模型。设置容器内存、CPU、PID 上限；总预算不得超过 VM 配额，保留至少 15% 余量。后台任务按实际负载降低并发，不把逻辑并发等同进程数。
PgBouncer transaction pooling 初始 max_client_conn=500, default_pool_size=20, reserve_pool_size=5；注意每 DB/user 池总和以及迁移/管理员保留连接，验证 ORM prepared statements 兼容。API 使用小池或 NullPool，避免叠加大量连接。
## 4. 多用户及隔离
## 5. 队列与保护
critical（询盘通知）、default、ai、seo、crawler、maintenance 独立队列；16GB 逻辑并发 2/2/3/2/1/1，实际进程按资源预算合并；critical 独立保留 worker。单 beat 或 leader lock；任务 ID、租约、超时、失败队列、指数退避及 jitter、取消/重试、日志。Redis broker 禁止 eviction，缓存单独实例；关键业务持久化 PostgreSQL。全局与每用户/租户/Provider 并发、RPM、TPM、每日费用预算原子预占/结算，429 尊重 Retry-After。API 立即返回 202 + job_id，轮询状态。队列有界，超限返回 429/503，禁止无限堆积。内存压力或 CPU 高负载持续时暂停低优先级任务；恢复采用滞回；外部模型不在 HTTP 请求中执行。
## 6. 压测与验收
使用 k6/Locust 从另一台机器测试；分别测 CDN 热缓存、冷缓存、直接源站及真实目标国家公网。10→50→100→200 虚拟用户阶梯，逐级 5–10 分钟，记录实际 RPS、p50/p95/p99、错误率、CPU、内存、磁盘、DB 池等待、队列积压、CDN hit ratio。初始验收目标而非容量承诺：100 公开浏览 VU、20 后台 VU、5 并发 RFQ 写入、同时运行后台任务；源站普通读取 p95≤500ms、RFQ p95≤1s（不含外部通知）、非预期错误率<1%，零丢单/重复业务记录，外网另行记录。另做同记录冲突、重复 RFQ、越权访问、AI 429、Worker kill、Redis/DB 重启、网络中断恢复、2 小时混合负载、备份还原测试。测试使用独立数据库和虚拟联系人，不触达真实客户；报告硬件/版本/场景/结果及瓶颈，不伪造通过。公网并发取决于上行带宽、缓存命中、访问模型；达不到目标先调优或迁移，不承诺固定人数。
## 7. 备份、安全与扩容
每天 pg_dump 加密异地备份，图片与配置独立备份；保留 7 日/4 周/3 月（按业务调整），每月还原演练；初期 RPO 24h、RTO 4h 为目标，需实测；更高要求采用 WAL/PITR。密钥不入 Git/公开目录，数据库最小权限、TLS、限流、防垃圾询盘、日志脱敏、CSP、安全更新。私有原件不进入 web root。持续 p95 超标、内存压力、DB 等待或队列积压时先迁出爬虫/AI worker，再迁 DB/公网 API 到云，保持 ARM64/AMD64 镜像兼容。单机不是高可用。
## 8. Codex 交付
