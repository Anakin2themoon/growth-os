# Mac mini ARM64 预览部署

当前 Compose 适用于私有预览。安装支持 ARM64 的 Docker Desktop 后，在仓库根目录执行 `sh scripts/deploy-mac.sh`。在同一台 Mac 打开 http://127.0.0.1:3000。检查 `docker compose ps` 及健康端点。

当前版本使用 SQLite，Docker 镜像由 Python ARM64 基础镜像构建。容器启动与实机负载仍需 Mac mini M4 验证。生产要求另见架构和验收规格，当前构建不可作为互联网生产服务。
