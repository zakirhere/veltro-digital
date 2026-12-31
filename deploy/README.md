# Veltro on the VPS

Same pattern as Ticket Saathi, on the same VPS (`93.127.134.223`, SSH port `10046`).

| What | Where |
|---|---|
| App service | `veltro` on `127.0.0.1:8200`, user `veltro` |
| Code | `/opt/veltro` |
| Data | `/var/lib/veltro` |
| Settings | `/etc/veltro.env` |
| Automatic deploy | user `deployer-veltro` → `/usr/local/sbin/veltro-deploy <commit>` |
| Public access | own Cloudflare Tunnel `veltro`, service `cloudflared-veltro`, config `/etc/cloudflared-veltro/` |

The VPS also runs Ticket Saathi (port 8100) and a trading bot. Do not change them.

## First-time setup (once, with sudo)

1. Copy the repo to the VPS: `rsync` it to `~/veltro-digital` (or `deploy/push.sh --no-install`).
2. Install the app: `sudo bash ~/veltro-digital/deploy/install.sh`
3. Connect the domain. `veltrorentals.com` is in a different Cloudflare account than Ticket Saathi's tunnel,
   so Veltro has its own tunnel and service (`cloudflared-veltro`):
   `sudo bash ~/veltro-digital/deploy/tunnel-setup-own.sh veltrorentals.com`
   It prints a Cloudflare login link: log in to Veltro's account and pick `veltrorentals.com`.
   (`deploy/tunnel-add.sh` is only for a domain in the same account as an existing tunnel.)
4. Automatic deploys: `sudo bash ~/veltro-digital/deploy/ci-deploy-setup.sh`, then add the deploy key and the two GitHub secrets it prints.

## Every day

- Merge a pull request → it deploys. Check Actions → Deploy.
- Changes to `deploy/` need `deploy/push.sh` (asks for the sudo password).
- Logs: `journalctl -u veltro -n 50`. Restart: `sudo systemctl restart veltro`.
