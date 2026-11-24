#!/bin/sh
set -eu
curl --fail --silent --show-error "http://127.0.0.1:${PREVIEW_PORT:-3000}/healthz"
