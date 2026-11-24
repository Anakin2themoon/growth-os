# 行业方案包协议 1.0
## 包结构
ZIP 根目录必须有 manifest.json，声明 format_version=1.0、package_id、version、min_core_version、entrypoints、files（路径→SHA256）。entrypoints 固定指向 site.json、catalog.json、markets.json、questions.json、facts.json、pages.json、keywords.csv、media-sources.csv；可含 assets/。site.json 包含品牌、语言、主题、导航、字段、联系方式、询盘字段、评分权重、发布门槛、品牌别名及功能开关。目录、问题、事实、页面各记录使用稳定 slug/id；页面通过 component registry 渲染，不执行模板代码。schema 与示例为规范；生产实现补充逐字段 schema、引用完整性、配额、类型/单位校验。导入的数据只是草稿种子，不能自动成为真实交易记录。默认禁止付款、外发、自动发布、真实 API 请求。
## 导入向导
上传→隔离区→验证 ZIP 安全/版本/哈希/Schema→预览字段及资产、冲突/缺失/权利报告→管理员选择创建站点或更新站点→明确确认→事务导入→生成草稿站点及运营配置→本地预览→审核→单独授权发布。可在站点间切换；导入不重启、不重建镜像。导入只接受内层 import.zip，外层交付档案含私有文件，禁止直接上传。
API：POST /admin/solution-imports multipart（202），GET /{id} 状态及报告，POST /{id}/validate、/preview、/commit（target_site_id可空，mode=create/update，expected_revision，idempotency_key），POST /{id}/rollback，GET /admin/sites/{id}/revisions。后台显示差异、进度、失败原因、回滚入口、站点切换及导出。请求中的租户标识不可信。校验和提交必须绑定同一不可变包 hash 与管理员权限。
## 安全
禁止 ZIP 路径穿越、绝对路径、反斜杠、符号链接、重复/大小写冲突、嵌套压缩包及可执行文件；只允许 JSON/CSV 和认可的图片类型，限制总解压100MB/文件20MB/2000条/压缩比200，实际流式校验并限制像素、重新编码图片；不获取包内外链、不执行脚本/SQL/HTML，不将私有文档加入站点资产。服务端扫描恶意文件、拒绝未知字段/组件与危险 URL。SHA256只证明完整性，不证明来源可信；管理员审批来源。包中无密钥，连接配置独立。
## 版本与回滚
相同包版本+hash 对同站点重复提交幂等；相同版本不同hash拒绝。新站点可使用相同方案；同一站点更新采用稳定键三方合并（上一导入基线/当前编辑/新包），本地改动与新包冲突默认保留本地并人工处理；不覆盖CRM、订单、真实统计、账号、密钥和手工审核。删除种子仅归档建议，不级联删历史。站点修订乐观锁+事务/导入锁；文件先暂存后原子引用，失败不留下半站点；回滚仅恢复方案管理的配置与内容版本，不回滚业务交易。记录操作人、时间、变更、包hash、来源及报告。升级协议通过兼容矩阵与显式迁移，旧核心拒绝过新方案。
## 开发边界
随包提供的离线 validator 是参考实现，不是完整安全沙箱或生产导入服务。Codex 必须实现上述服务端流程并加入端到端测试。方案包不能自行增加新组件、执行任意表达式或数据库迁移；行业能力超出注册表时由框架升级扩展点后再导入新版方案。
