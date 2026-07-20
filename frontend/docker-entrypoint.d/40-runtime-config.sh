#!/bin/sh
set -eu
escaped_url=$(printf '%s' "${API_BASE_URL:-}" | sed 's/[\\&|]/\\&/g')
sed "s|__API_BASE_URL__|${escaped_url}|g" /opt/carerelay/runtime-config.template.js > /usr/share/nginx/html/runtime-config.js
