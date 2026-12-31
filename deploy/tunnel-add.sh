#!/usr/bin/env bash
# Add a website to the Cloudflare Tunnel that already runs on the VPS (set up by Ticket Saathi).
# Keeps every existing hostname. Run on the VPS:
#   sudo bash ~/veltro-digital/deploy/tunnel-add.sh veltrorentals.com 8200
#   sudo bash ~/veltro-digital/deploy/tunnel-add.sh www.veltrorentals.com 8200
# The domain must be in the same Cloudflare account as the tunnel. The script prints the DNS record to add.
set -euo pipefail

HOST="${1:?Usage: sudo bash deploy/tunnel-add.sh <hostname> <local port>}"
PORT="${2:?Usage: sudo bash deploy/tunnel-add.sh <hostname> <local port>}"
CONF=/etc/cloudflared/config.yml

[ "$(id -u)" = 0 ] || { echo "Run with sudo."; exit 1; }
[[ "$HOST" =~ ^[a-z0-9.-]+$ ]] || { echo "Bad hostname: $HOST"; exit 1; }
[[ "$PORT" =~ ^[0-9]+$ ]] || { echo "Bad port: $PORT"; exit 1; }
[ -f "$CONF" ] || { echo "$CONF not found. Set up the tunnel first (ticket-saathi deploy/tunnel-setup.sh)."; exit 1; }

TUNNEL="$(awk '/^tunnel:/{print $2}' "$CONF")"
echo "== Tunnel $TUNNEL"

echo "== Add $HOST -> 127.0.0.1:$PORT to $CONF"
cp "$CONF" "$CONF.bak.$(date +%Y%m%d%H%M%S)"
python3 - "$CONF" "$HOST" "$PORT" <<'EOF'
import sys
path, host, port = sys.argv[1], sys.argv[2], sys.argv[3]
lines = open(path).read().splitlines()
if any(l.strip() == f"- hostname: {host}" for l in lines):
    print("   already present, not changed")
    sys.exit(0)
catch_all = next(i for i, l in enumerate(lines) if l.strip() == "- service: http_status:404")
lines[catch_all:catch_all] = [f"  - hostname: {host}", f"    service: http://127.0.0.1:{port}"]
open(path, "w").write("\n".join(lines) + "\n")
print("   added")
EOF
cloudflared tunnel ingress validate --config "$CONF"

echo "== DNS record (add it in the Cloudflare dashboard)"
# Not done with "cloudflared tunnel route dns": that uses the login made for another domain and can
# create a wrong record (for example veltrorentals.com.zenticketsaathi.com).
cat <<MSG
   Cloudflare -> the domain -> DNS -> Records -> Add record:
     Type:          CNAME
     Name:          $HOST
     Target:        $TUNNEL.cfargotunnel.com
     Proxy status:  Proxied (orange cloud)
   If a record with this name already exists (A, AAAA or CNAME), delete it first.
MSG

echo "== Restart the tunnel"
systemctl restart cloudflared
sleep 3
systemctl is-active cloudflared && echo "   Done. Open https://$HOST/ (DNS can take a few minutes)."
cloudflared tunnel ingress rule "https://$HOST" --config "$CONF" | tail -2
