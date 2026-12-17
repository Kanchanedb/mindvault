#!/bin/bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
set -a
source "$PROJECT_ROOT/next/.env.local-network"
set +a
CERT_DIR="$PROJECT_ROOT/.mindvault-next/certs"
if [[ ! -f "$CERT_DIR/mindvault-server.pem" || ! -f "$CERT_DIR/mindvault-server.key" ]]; then
  echo "Run bash next/scripts/prepare-iphone-https.sh first." >&2
  exit 1
fi
if [[ ! -f "$PROJECT_ROOT/.mindvault-next/auth/owner.json" ]]; then
  echo "Set the owner password first: cd next/api && .venv/bin/python -m app.auth_cli set-password" >&2
  exit 1
fi

cd "$PROJECT_ROOT/next/api"
exec .venv/bin/uvicorn app.main:app --host "$MINVAULT_LAN_IP" --port 8443 \
  --ssl-certfile "$CERT_DIR/mindvault-server.pem" --ssl-keyfile "$CERT_DIR/mindvault-server.key"
