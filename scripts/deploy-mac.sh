#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
test "$(uname -m)" = arm64 || { echo "This script expects an ARM64 host." >&2; exit 1; }
docker compose up --build --detach --wait
