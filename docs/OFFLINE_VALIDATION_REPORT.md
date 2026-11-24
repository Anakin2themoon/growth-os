# 离线校验记录

- PASS: {'package_id': 'fresh-produce-b2b', 'version': '1.0.0', 'files': 14, 'items': 5, 'status': 'valid_offline'}
- PASS: {'package_id': 'generic-demo', 'version': '1.0.0', 'files': 9, 'items': 1, 'status': 'valid_offline'}
- PASS: {'package_id': 'service-demo', 'version': '1.0.0', 'files': 9, 'items': 1, 'status': 'valid_offline'}
- PASS: rejected traversal: unsafe path: ../bad.json
- PASS: rejected hash: hash mismatch: site.json
- PASS: rejected unknown-component: 'arbitrary-script' is not one of ['hero', 'catalog_grid', 'market_grid', 'faq', 'facts', 'content_list', 'cta', 'contact', 'rfq']

仅测试随包校验器，未运行完整平台、数据库、浏览器或 Mac 压测。
