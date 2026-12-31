#!/usr/bin/env bash
# Install or update Veltro on an Ubuntu VPS. Run as a sudo user:
#   sudo bash deploy/install.sh            (from a clone of the repo)
# Safe to run again: it updates the code and restarts the service.
set -euo pipefail
umask 027

APP_DIR=/opt/veltro
DATA_DIR=/var/lib/veltro
ENV_FILE=/etc/veltro.env
SRC="$(cd "$(dirname "$0")/.." && pwd)"

echo "== System packages"
apt-get update -qq
apt-get install -y -qq python3 python3-venv rsync curl sqlite3 >/dev/null

echo "== App user and folders"
id veltro >/dev/null 2>&1 || useradd --system --home "$APP_DIR" --shell /usr/sbin/nologin veltro
mkdir -p "$APP_DIR" "$DATA_DIR/backups"
chown -R veltro:veltro "$DATA_DIR"
chmod 750 "$DATA_DIR"

echo "== Code"
rsync -a --delete --exclude .git --exclude server/.venv --exclude server/data --exclude tests --exclude server/tests "$SRC/" "$APP_DIR/"
python3 -m venv "$APP_DIR/server/.venv"
"$APP_DIR/server/.venv/bin/pip" install -q --upgrade pip
"$APP_DIR/server/.venv/bin/pip" install -q -r "$APP_DIR/server/requirements.txt"
chown -R root:veltro "$APP_DIR"
chmod -R o-rwx,g-w "$APP_DIR"

echo "== Config"
if [ ! -f "$ENV_FILE" ]; then
  (umask 077; cp "$APP_DIR/deploy/veltro.env.example" "$ENV_FILE")
  echo "   Created $ENV_FILE"
fi
# Admin users for the quote workspace: create a random password for each name that has none.
# Add more people later with:  ADMIN_USERS="Zakir Ayaz Mohsin" sudo -E bash deploy/install.sh
for NAME in ${ADMIN_USERS:-Zakir Ayaz}; do
  KEY="USER_$(echo "$NAME" | tr '[:lower:]' '[:upper:]')_PASSWORD"
  if ! grep -q "^$KEY=" "$ENV_FILE"; then
    PW="$(python3 -c 'import secrets; print(secrets.token_urlsafe(18))')"
    echo "$KEY=$PW" >> "$ENV_FILE"
    echo "   New admin login for $NAME:  $PW   (shown once; change it any time in $ENV_FILE)"
  fi
done
grep -q "^COOKIE_SECURE=" "$ENV_FILE" || echo "COOKIE_SECURE=1" >> "$ENV_FILE"
chown root:veltro "$ENV_FILE"
chmod 640 "$ENV_FILE"

echo "== Service"
cp "$APP_DIR/deploy/veltro.service" "$APP_DIR/deploy/veltro-backup.service" "$APP_DIR/deploy/veltro-backup.timer" /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now veltro.service veltro-backup.timer >/dev/null
systemctl restart veltro.service
sleep 2
curl -sf http://127.0.0.1:8200/api/health && echo "   Service is up on 127.0.0.1:8200"
