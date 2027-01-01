#!/usr/bin/env bash
# Automatic deploy, run on the VPS by GitHub Actions after a merge to main.
#
# Installed by ci-deploy-setup.sh as /usr/local/sbin/veltro-deploy (owned by root).
# The "deployer-veltro" SSH key can run only this script, with one argument: the commit to deploy.
# This copy in the repo is NOT what runs; re-run ci-deploy-setup.sh to install a changed version.
#
# What it does:
#   1. Fetch main from GitHub (read-only deploy key) and check out the given commit,
#      which must already be on main.
#   2. Copy apps/ and server/ to /opt/veltro. deploy/ is NOT copied:
#      changes to deploy/ need `deploy/push.sh` (full install) by a person.
#   3. Install Python packages (prebuilt wheels only) if requirements.txt changed.
#   4. Restart the service and check health. On failure, put the previous version back.
set -euo pipefail
umask 027

SHA="${1:-}"
SRC=/srv/veltro-src
APP=/opt/veltro
PREV=/opt/veltro.prev
STATE=/var/lib/veltro-deploy
export GIT_SSH_COMMAND="ssh -i /root/.ssh/veltro-repo -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes"

[[ "$SHA" =~ ^[0-9a-f]{40}$ ]] || { echo "Usage: veltro-deploy <40-character commit id>"; exit 2; }

exec 9>/run/veltro-deploy.lock
flock -w 600 9 || { echo "Another deploy is still running after 10 minutes."; exit 3; }

echo "== Fetch $SHA"
cd "$SRC"
git fetch -q origin main
git merge-base --is-ancestor "$SHA" origin/main || { echo "Commit $SHA is not on main. Refusing."; exit 4; }
git -c advice.detachedHead=false checkout -q --force "$SHA"
git clean -qfdx

echo "== Keep the current version for rollback"
rsync -a --delete "$APP/" "$PREV/"

copy_app() {  # $1 = source folder
  # Fixed permissions (not the clone's): root owns the code, the veltro group may read it.
  local opts=(-a --delete --chmod=D750,F640)
  rsync "${opts[@]}" "$1/apps/" "$APP/apps/"
  rsync "${opts[@]}" --exclude .venv --exclude tests --exclude data --exclude __pycache__ "$1/server/" "$APP/server/"
  chown -R root:veltro "$APP/apps" "$APP/server"
  chmod -R o-rwx,g-w "$APP/apps" "$APP/server"
}

echo "== Copy app files"
copy_app "$SRC"

mkdir -p "$STATE"
REQ_HASH="$(sha256sum "$APP/server/requirements.txt" | awk '{print $1}')"
if [ "$REQ_HASH" != "$(cat "$STATE/requirements.sha256" 2>/dev/null || true)" ]; then
  echo "== Python packages changed: install"
  "$APP/server/.venv/bin/pip" install -q --only-binary=:all: -r "$APP/server/requirements.txt"
  # pip runs as root under umask 027. New packages must be readable by the service.
  chown -R root:veltro "$APP/server/.venv"
  chmod -R g+rX,g-w,o-rwx "$APP/server/.venv"
  echo "$REQ_HASH" > "$STATE/requirements.sha256"
fi

echo "== Restart"
systemctl restart veltro
healthy=0
for _ in $(seq 1 20); do
  if curl -sf http://127.0.0.1:8200/api/health >/dev/null; then healthy=1; break; fi
  sleep 1
done

if [ "$healthy" != 1 ]; then
  echo "== Health check FAILED. Putting the previous version back."
  journalctl -u veltro -n 20 --no-pager || true
  copy_app "$PREV"
  systemctl restart veltro
  sleep 3
  curl -sf http://127.0.0.1:8200/api/health >/dev/null && echo "   Previous version is running again." \
    || echo "   Previous version did not start either. Look at: journalctl -u veltro"
  exit 1
fi

echo "$SHA" > "$STATE/deployed-commit"
echo "== Deployed $SHA ($(git log -1 --format=%s "$SHA"))"
