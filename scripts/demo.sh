#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
exec "${PYTHON_BIN:-python3}" -m growth.server --port "${PREVIEW_PORT:-3000}" --import-package examples/generic-demo.zip examples/service-demo.zip
