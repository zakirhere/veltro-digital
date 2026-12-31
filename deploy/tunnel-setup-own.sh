#!/usr/bin/env bash
# Give Veltro its own Cloudflare Tunnel, for when veltrorentals.com is in a DIFFERENT Cloudflare
# account than the tunnel that already runs on this VPS (Ticket Saathi's).
# Run on the VPS:
#   sudo bash ~/veltro-digital/deploy/tunnel-setup-own.sh veltrorentals.com
# It serves <domain> and www.<domain> from 127.0.0.1:8200. Safe to run again.
#
# Separate from the existing tunnel on purpose:
#   login file  /root/.cloudflared-veltro/.cloudflared/cert.pem   (the existing /root/.cloudflared is not touched)
#   config      /etc/cloudflared-veltro/config.yml
#   service     cloudflared-veltro
set -euo pipefail

DOMAIN="${1:?Usage: sudo bash deploy/tunnel-setup-own.sh <domain>}"
PORT=8200
TUNNEL=veltro
VHOME=/root/.cloudflared-veltro          # used as HOME, so cloudflared keeps its files apart
CONF_DIR=/etc/cloudflared-veltro
SHARED_CONF=/etc/cloudflared/config.yml

[ "$(id -u)" = 0 ] || { echo "Run with sudo."; exit 1; }
[[ "$DOMAIN" =~ ^[a-z0-9.-]+$ ]] || { echo "Bad domain: $DOMAIN"; exit 1; }
command -v cloudflared >/dev/null || { echo "cloudflared is not installed (Ticket Saathi's tunnel-setup.sh installs it)."; exit 1; }
cf() { HOME="$VHOME" TUNNEL_ORIGIN_CERT="$VHOME/.cloudflared/cert.pem" cloudflared "$@"; }

echo "== Log in to the Cloudflare account of $DOMAIN"
mkdir -p "$VHOME" && chmod 700 "$VHOME"
if [ ! -f "$VHOME/.cloudflared/cert.pem" ]; then
  echo "   Open the link below in your browser, log in to the account that has $DOMAIN, and pick $DOMAIN."
  cf tunnel login
fi

echo "== Create the tunnel '$TUNNEL'"
# "tunnel info" fails while a tunnel has no running connection, so check the list instead.
find_id() { cf tunnel list --output json | python3 -c "import json,sys; print(next((t['id'] for t in json.load(sys.stdin) if t['name']=='$TUNNEL'), ''))"; }
TUNNEL_ID="$(find_id)"
if [ -z "$TUNNEL_ID" ]; then
  cf tunnel create "$TUNNEL"
  TUNNEL_ID="$(find_id)"
fi
[ -n "$TUNNEL_ID" ] || { echo "Could not find the tunnel '$TUNNEL' after creating it."; exit 1; }
echo "   Tunnel ID: $TUNNEL_ID"

echo "== DNS: $DOMAIN and www.$DOMAIN -> tunnel (replaces existing records)"
# Use the tunnel ID, not the name, and retry: a brand-new tunnel is sometimes "not found" for a few seconds.
route() {
  for i in 1 2 3 4 5 6; do
    if cf tunnel route dns --overwrite-dns "$TUNNEL_ID" "$1"; then return 0; fi
    echo "   retry $i/6 in 10 seconds..."
    sleep 10
  done
  echo "   Could not add the DNS record for $1. Add it by hand in Cloudflare (DNS -> Records):"
  echo "   CNAME  $1  ->  $TUNNEL_ID.cfargotunnel.com  (Proxied). Then run this script again."
  return 1
}
route "$DOMAIN"
route "www.$DOMAIN"

echo "== Config"
mkdir -p "$CONF_DIR"
install -m 600 "$VHOME/.cloudflared/$TUNNEL_ID.json" "$CONF_DIR/$TUNNEL_ID.json"
cat > "$CONF_DIR/config.yml" <<EOF
tunnel: $TUNNEL_ID
credentials-file: $CONF_DIR/$TUNNEL_ID.json

ingress:
  - hostname: $DOMAIN
    service: http://127.0.0.1:$PORT
  - hostname: www.$DOMAIN
    service: http://127.0.0.1:$PORT
  - service: http_status:404
EOF
cloudflared tunnel ingress validate --config "$CONF_DIR/config.yml"

echo "== Service cloudflared-veltro"
cat > /etc/systemd/system/cloudflared-veltro.service <<EOF
[Unit]
Description=Cloudflare Tunnel for Veltro ($DOMAIN)
After=network-online.target
Wants=network-online.target

[Service]
Type=notify
ExecStart=$(command -v cloudflared) --no-autoupdate --config $CONF_DIR/config.yml tunnel run
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable --now cloudflared-veltro >/dev/null
systemctl restart cloudflared-veltro

echo "== Remove $DOMAIN from the other tunnel's config (if it was added there)"
if [ -f "$SHARED_CONF" ] && grep -q "hostname: .*$DOMAIN" "$SHARED_CONF"; then
  cp "$SHARED_CONF" "$SHARED_CONF.bak.$(date +%Y%m%d%H%M%S)"
  python3 - "$SHARED_CONF" "$DOMAIN" <<'PY'
import sys
path, domain = sys.argv[1], sys.argv[2]
lines = open(path).read().splitlines()
out, skip = [], False
for line in lines:
    s = line.strip()
    if s.startswith("- hostname:") and (s.endswith(" " + domain) or s.endswith("." + domain)):
        skip = True          # drop this rule and its "service:" line
        continue
    if skip and s.startswith("service:"):
        skip = False
        continue
    skip = False
    out.append(line)
open(path, "w").write("\n".join(out) + "\n")
PY
  cloudflared tunnel ingress validate --config "$SHARED_CONF"
  systemctl restart cloudflared
  echo "   removed; the other tunnel was restarted"
else
  echo "   nothing to remove"
fi

sleep 3
echo "   cloudflared-veltro: $(systemctl is-active cloudflared-veltro)   cloudflared: $(systemctl is-active cloudflared)"
echo "   Open https://$DOMAIN/ and https://www.$DOMAIN/ (DNS can take a few minutes)."
