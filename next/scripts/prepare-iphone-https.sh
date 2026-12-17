#!/bin/bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
CERT_DIR="$PROJECT_ROOT/.mindvault-next/certs"
mkdir -p "$CERT_DIR"
chmod 700 "$CERT_DIR"

LOCAL_NAME="$(scutil --get LocalHostName | tr '[:upper:]' '[:lower:]').local"
CA_KEY="$CERT_DIR/mindvault-local-ca.key"
CA_CERT="$CERT_DIR/mindvault-local-ca.pem"
CA_DER="$CERT_DIR/mindvault-local-ca.cer"
SERVER_KEY="$CERT_DIR/mindvault-server.key"
SERVER_CSR="$CERT_DIR/mindvault-server.csr"
SERVER_CERT="$CERT_DIR/mindvault-server.pem"
OPENSSL_CONFIG="$CERT_DIR/server-cert.cnf"

if [[ ! -f "$CA_KEY" || ! -f "$CA_CERT" ]]; then
  openssl req -x509 -newkey rsa:3072 -nodes -keyout "$CA_KEY" -out "$CA_CERT" \
    -days 3650 -subj "/CN=MindVault Local Device CA" \
    -addext "basicConstraints=critical,CA:TRUE" \
    -addext "keyUsage=critical,keyCertSign,cRLSign"
  chmod 600 "$CA_KEY"
fi

if [[ -n "${MINVAULT_LAN_IP:-}" ]]; then
  WIFI_IP="$MINVAULT_LAN_IP"
else
  WIFI_INTERFACE="$(route -n get default 2>/dev/null | awk '/interface:/{print $2; exit}')"
  WIFI_IP="$(ipconfig getifaddr "${WIFI_INTERFACE:-en0}" 2>/dev/null || true)"
fi
if [[ -z "$WIFI_IP" ]]; then
  echo "Could not find the Mac's active Wi-Fi IPv4 address. Connect to Wi-Fi or set MINVAULT_LAN_IP." >&2
  exit 1
fi

cat > "$OPENSSL_CONFIG" <<EOF
[req]
distinguished_name=dn
req_extensions=v3_req
prompt=no
[dn]
CN=$LOCAL_NAME
[v3_req]
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
subjectAltName=@alt_names
[alt_names]
DNS.1=$LOCAL_NAME
IP.1=$WIFI_IP
EOF

openssl req -new -newkey rsa:2048 -nodes -keyout "$SERVER_KEY" -out "$SERVER_CSR" \
  -config "$OPENSSL_CONFIG"
openssl x509 -req -in "$SERVER_CSR" -CA "$CA_CERT" -CAkey "$CA_KEY" \
  -CAcreateserial -out "$SERVER_CERT" -days 397 -sha256 \
  -extfile "$OPENSSL_CONFIG" -extensions v3_req
openssl x509 -in "$CA_CERT" -outform DER -out "$CA_DER"
chmod 600 "$SERVER_KEY"
chmod 644 "$CA_DER" "$SERVER_CERT"
rm -f "$SERVER_CSR" "$OPENSSL_CONFIG"

HOSTS="127.0.0.1,localhost,mindvault.local,$LOCAL_NAME,$WIFI_IP"
ORIGINS="https://$LOCAL_NAME:8443,https://$WIFI_IP:8443,http://127.0.0.1:5173,http://localhost:5173"
cat > "$PROJECT_ROOT/next/.env.local-network" <<EOF
export MINVAULT_ALLOWED_HOSTS=$HOSTS
export MINVAULT_TRUSTED_ORIGINS=$ORIGINS
export MINVAULT_LAN_IP=$WIFI_IP
export MINVAULT_LOCAL_NAME=$LOCAL_NAME
EOF
chmod 600 "$PROJECT_ROOT/next/.env.local-network"

echo "HTTPS certificate prepared for https://$LOCAL_NAME:8443"
echo "Local CA for one-time iPhone trust: $CA_DER"
echo "Wi-Fi address: $WIFI_IP"
