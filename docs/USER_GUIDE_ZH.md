# Growth OS 中文操作手册

1. 在后台导入内层方案 ZIP。先看文件摘要、条目计数与素材计数，再提交。相同版本相同摘要重复导入返回原站点。
2. 通过「目录与产区」添加候选 JSON。字段名称、类型和可见性由方案定义。名称可提交多语言字典，候选始终以草稿保存。
3. 在「SEO 关键词」「AEO 采购问题」查看种子。搜索量空值代表无观察。在「GEO 监测」手工录入样本，回查「信源分析」。采购问题使用方案内的 ID。
4. 在「内容工作台」「行动中心」「实验」「行业外链」登记记录。在「询盘 CRM」查找测试询盘标识，在「收入归因」登记模拟成交并继承询盘来源。
5. 用 `python -m tools.build_package SOURCE OUTPUT.zip` 构建行业方案。编辑源目录的版本与数据时，照片引用中的 SHA-256 需对应实际文件。导入器自动验证入口、哈希、字段和位图。
6. 用 `python -m tools.database backup .runtime/preview.sqlite3 backup.sqlite3` 备份，用 `python -m tools.database restore backup.sqlite3 restored.sqlite3` 恢复到新文件。用 `--db restored.sqlite3` 启动单独的预览进程核对恢复。

门户外部商务链接需要访问者主动点击。所有预览提交在本地存储。不要使用真实客户联系方式。
