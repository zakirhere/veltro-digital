#!/usr/bin/env bash
# One-time setup for automatic deploys (merge to main = deploy). Run on the VPS:
#   sudo bash ~/veltro-digital/deploy/ci-deploy-setup.sh
# Run it again after changing deploy/vps-deploy.sh, to install the new version.
#
# It creates:
#   - /root/.ssh/veltro-repo        read-only key that fetches the repo from GitHub
#   - /srv/veltro-src               a clone of the repo, used by the deploy script
#   - /usr/local/sbin/veltro-deploy the deploy script (copy of deploy/vps-deploy.sh)
#   - user "deployer-veltro"                      can log in with one key and run only that script
# and prints the values to paste into GitHub.
set -euo pipefail
umask 077

REPO="${REPO:-git@github.com:zakirhere/veltro-digital.git}"
PUBLIC_HOST="${PUBLIC_HOST:-93.127.134.223}"
PUBLIC_PORT="${PUBLIC_PORT:-10046}"
HERE="$(cd "$(dirname "$0")" && pwd)"

[ "$(id -u)" = 0 ] || { echo "Run with sudo."; exit 1; }
[ -d /opt/veltro/server/.venv ] || { echo "Run deploy/install.sh first."; exit 1; }

echo "== Packages"
apt-get install -y -qq git rsync curl >/dev/null

echo "== Repo key (read-only)"
mkdir -p /root/.ssh
if [ ! -f /root/.ssh/veltro-repo ]; then
  ssh-keygen -q -t ed25519 -N "" -C "veltro VPS read-only" -f /root/.ssh/veltro-repo
fi
grep -q "^github.com " /root/.ssh/known_hosts 2>/dev/null || ssh-keyscan -t ed25519 github.com >> /root/.ssh/known_hosts 2>/dev/null
export GIT_SSH_COMMAND="ssh -i /root/.ssh/veltro-repo -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes"

if [ ! -d /srv/veltro-src/.git ]; then
  cat <<EOF

------------------------------------------------------------------
STEP A. In GitHub: repo Settings -> Deploy keys -> Add deploy key
  Title: VPS read-only
  Key:   $(cat /root/.ssh/veltro-repo.pub)
  Leave "Allow write access" OFF. Click "Add key".
------------------------------------------------------------------
EOF
  read -r -p "Press Enter when the deploy key is added... " _
  until git ls-remote "$REPO" main >/dev/null 2>&1; do
    read -r -p "GitHub refused the key. Check STEP A, then press Enter to try again... " _
  done
  mkdir -p /srv
  git clone -q "$REPO" /srv/veltro-src
  echo "   Cloned to /srv/veltro-src"
fi

echo "== Deploy script"
install -o root -g root -m 0755 "$HERE/vps-deploy.sh" /usr/local/sbin/veltro-deploy

echo "== deployer-veltro user"
id deployer-veltro >/dev/null 2>&1 || useradd --system --create-home --home-dir /var/lib/deployer-veltro --shell /bin/sh deployer-veltro
cat > /etc/sudoers.d/veltro-deploy <<'EOF'
deployer-veltro ALL=(root) NOPASSWD: /usr/local/sbin/veltro-deploy *
EOF
chmod 440 /etc/sudoers.d/veltro-deploy
visudo -cf /etc/sudoers.d/veltro-deploy >/dev/null

NEW_KEY=0
install -d -o deployer-veltro -g deployer-veltro -m 700 /var/lib/deployer-veltro/.ssh
if [ ! -s /var/lib/deployer-veltro/.ssh/authorized_keys ]; then
  TMP="$(mktemp -d)"
  ssh-keygen -q -t ed25519 -N "" -C "github-actions deploy" -f "$TMP/key"
  # The key can only run the deploy script with the commit id that GitHub sends. No shell, no forwarding.
  echo "restrict,command=\"sudo /usr/local/sbin/veltro-deploy \\\"\$SSH_ORIGINAL_COMMAND\\\"\" $(cat "$TMP/key.pub")" \
    > /var/lib/deployer-veltro/.ssh/authorized_keys
  chown deployer-veltro:deployer-veltro /var/lib/deployer-veltro/.ssh/authorized_keys
  chmod 600 /var/lib/deployer-veltro/.ssh/authorized_keys
  NEW_KEY=1
fi

if [ "$NEW_KEY" = 1 ]; then
  cat <<EOF

------------------------------------------------------------------
STEP B. In GitHub: repo Settings -> Secrets and variables -> Actions -> New repository secret

  Name:  DEPLOY_SSH_KEY
  Value: (everything between the lines, including BEGIN and END)
$(cat "$TMP/key")

  Name:  DEPLOY_KNOWN_HOSTS
  Value:
[$PUBLIC_HOST]:$PUBLIC_PORT $(awk '{print $1" "$2}' /etc/ssh/ssh_host_ed25519_key.pub)
------------------------------------------------------------------
This private key is shown only now and is not stored on the VPS.
EOF
  rm -rf "$TMP"
else
  echo "   deployer key already set up (delete /var/lib/deployer-veltro/.ssh/authorized_keys and re-run to make a new one)."
fi

echo
echo "Done. Test it in GitHub: Actions -> Deploy -> Run workflow."
