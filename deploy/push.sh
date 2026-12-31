#!/usr/bin/env bash
# Deploy Veltro from your laptop in one command.
#
#   deploy/push.sh               test, push to GitHub, copy to the VPS, install, check
#   deploy/push.sh --no-install  same, but stop before the install (someone with the sudo password runs it)
#   deploy/push.sh --check-only  only check what the VPS is running now
#
# Needs: your SSH key on the VPS, server/.venv set up (see README), and deploy/push.env:
#   cp deploy/push.env.example deploy/push.env    then put in your own SSH key path
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

[ -f deploy/push.env ] || { echo "Missing deploy/push.env. Run: cp deploy/push.env.example deploy/push.env  and edit it."; exit 2; }
# shellcheck disable=SC1091
source deploy/push.env
: "${VPS_HOST:?set VPS_HOST in deploy/push.env}" "${VPS_PORT:?}" "${VPS_USER:?}" "${SSH_KEY:?}"
SSH_KEY="${SSH_KEY/#\~/$HOME}"
BOT_SERVICE="${BOT_SERVICE:-}"

MODE="full"
case "${1:-}" in
  "") ;;
  --no-install) MODE="no-install" ;;
  --check-only) MODE="check-only" ;;
  *) echo "Unknown option: $1"; sed -n '2,8p' "$0"; exit 2 ;;
esac

SSH=(ssh -o ConnectTimeout=15 -i "$SSH_KEY" -p "$VPS_PORT" "$VPS_USER@$VPS_HOST")
step() { printf '\n== %s\n' "$1"; }
fail() { printf '\n✗ %s\n' "$1"; exit 1; }

check_vps() {
  step "Check the VPS"
  local local_hash
  local_hash="$(shasum -a 256 apps/website/index.html | awk '{print $1}')"
  "${SSH[@]}" "LOCAL_HASH=$local_hash BOT=$BOT_SERVICE bash -s" <<'EOF'
ok=1
app=$(systemctl is-active veltro); echo "   veltro:  $app"; [ "$app" = active ] || ok=0
tun=$(systemctl is-active cloudflared);   echo "   tunnel:         $tun"; [ "$tun" = active ] || ok=0
if [ -n "$BOT" ]; then bot=$(systemctl is-active "$BOT"); echo "   trading bot:    $bot"; [ "$bot" = active ] || ok=0; fi
echo "   restarted at:   $(systemctl show veltro -p ActiveEnterTimestamp --value)"
served=$(curl -s http://127.0.0.1:8200/ | sha256sum | awk '{print $1}')
if [ "$served" = "$LOCAL_HASH" ]; then echo "   served version: matches this laptop"; else echo "   served version: DIFFERENT from this laptop (install not run yet?)"; ok=0; fi
[ $ok = 1 ]
EOF
}

if [ "$MODE" = "check-only" ]; then
  check_vps && echo $'\n✓ VPS is running this version.' || fail "Something on the VPS needs a look (see above)."
  exit 0
fi

step "Checks"
[ -z "$(git status --porcelain)" ] || fail "You have changes that are not committed. Commit them first (git add + git commit)."
branch="$(git rev-parse --abbrev-ref HEAD)"
[ "$branch" = main ] || fail "You are on branch '$branch'. Deploy only from main, after the pull request is merged."
git fetch -q origin main
[ "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" ] || [ "$(git merge-base HEAD origin/main)" = "$(git rev-parse origin/main)" ] \
  || fail "GitHub has newer commits. Run: git pull"
echo "   main, clean, commit $(git rev-parse --short HEAD): $(git log -1 --format=%s)"

step "Tests"
[ -x server/.venv/bin/pytest ] || fail "server/.venv is missing. See 'Run it on your computer' in README.md."
(cd server && .venv/bin/pytest -q 2>&1 | tail -1) | sed 's/^/   API: /'
(cd server && .venv/bin/pytest -q >/dev/null 2>&1) || fail "API tests failed. Run: cd server && .venv/bin/pytest"

step "Push to GitHub"
git push -q origin main && echo "   pushed $(git rev-parse --short HEAD)"

step "Copy to the VPS"
changed="$(rsync -az --delete --itemize-changes \
  --exclude .git --exclude server/.venv --exclude server/data --exclude '__pycache__' --exclude .pytest_cache \
  -e "ssh -o ConnectTimeout=15 -i $SSH_KEY -p $VPS_PORT" ./ "$VPS_USER@$VPS_HOST:veltro/" | grep -v '^\.d' || true)"
if [ -n "$changed" ]; then echo "$changed" | awk '{print "   changed: " $2}'; else echo "   no file changes"; fi

if [ "$MODE" = "no-install" ]; then
  cat <<EOF

✓ Code is on the VPS but NOT live yet. Ask the person with the sudo password to run:
  ssh -t -i <your key> -p $VPS_PORT $VPS_USER@$VPS_HOST 'sudo bash ~/veltro-digital/deploy/install.sh'
Then check with: deploy/push.sh --check-only
EOF
  exit 0
fi

step "Install (type the VPS sudo password when asked)"
ssh -t -o ConnectTimeout=15 -i "$SSH_KEY" -p "$VPS_PORT" "$VPS_USER@$VPS_HOST" 'sudo bash ~/veltro-digital/deploy/install.sh' \
  || fail "Install failed. Read the lines above, or look at: journalctl -u veltro -n 50"

check_vps && echo $'\n✓ Deployed. Reload https://veltrorentals.com' || fail "Deployed, but a check failed (see above)."
