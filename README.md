# Veltro Digital

Website for Veltro Solutions (scaffolding rentals, Mumbai and Thane) and its backend.
Live at https://veltrorentals.com.

```
apps/website/   The public website: static HTML and JS, no build step.
apps/admin/     Quote workspace for partners (https://veltrorentals.com/admin/), login required.
server/         FastAPI backend. Serves apps/website and the API under /api/.
deploy/         VPS setup: systemd service, install and deploy scripts, tunnel helper.
```

## Run it on your computer

Website only:

    python3 -m http.server 8080 --bind 127.0.0.1 --directory apps/website

Website and backend:

    cd server
    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt -r requirements-dev.txt
    .venv/bin/uvicorn app.main:app --reload --port 8000

Open http://127.0.0.1:8000 and http://127.0.0.1:8000/api/health.

## Quote workspace (admin)

An internal costing tool for scaffolding rental quotes at `/admin/`. API in `server/app/admin.py`, page in `apps/admin/` (`admin.js` holds all page code).

- **Logins**: one environment variable per person, `USER_<NAME>_PASSWORD` (16+ characters), in `/etc/veltro.env` on the VPS. `install.sh` creates random passwords for Zakir and Ayaz. To add someone: `ADMIN_USERS="Zakir Ayaz Mohsin" sudo -E bash deploy/install.sh`, or add the line by hand and `sudo systemctl restart veltro`. A shared account works the same way (`USER_ADMIN_PASSWORD`).
- **Quotes** are stored in SQLite (`/var/lib/veltro/veltro.db`) with author and UTC time. Every save is a new record; nothing is edited or deleted. Nightly backup to `/var/lib/veltro/backups/` (30 days).
- **Totals**: quantity = qty per shaft x shafts; weight = quantity x kg; rent/month = quantity x rate; total = (rent/month x months + one-time fees) x (1 + tax/100). Rows without a rate count for quantity and weight only, and the total shows as partial. The server recalculates with decimal arithmetic.
- **Material catalogue**: seeded from Lotus Trading Co. quotation 26-27/16 (5 May 2026), editable in the Catalogue screen. Adding a row copies the current weight and rate, so saved quotes keep their rates.
- **Limitation**: this is a commercial estimation tool. It does not calculate or certify structural scaffolding. Check every quantity against an approved BOQ before quoting a customer.

To run it locally, set two passwords: `USER_ZAKIR_PASSWORD=dev-password-zakir-1 USER_AYAZ_PASSWORD=dev-password-ayaz-12 .venv/bin/uvicorn app.main:app --reload --port 8000`, then open http://127.0.0.1:8000/admin/.

## Add an API route

Add it in `server/app/main.py` (or a new module in `server/app/`) under `/api/`, and add a test in `server/tests/`. Pages may not use inline `<script>` blocks or files from other sites: the Content-Security-Policy blocks them.

## Tests

    cd server && .venv/bin/pytest -q

## Deploy

Merging into `main` deploys automatically (GitHub Actions → Deploy). The VPS runs the app as user `veltro` on `127.0.0.1:8200`; Cloudflare Tunnel connects `veltrorentals.com` to it. Details and first-time setup: [deploy/README.md](deploy/README.md).

## Before launch

The enquiry form creates a local draft only. Confirm the business name, coverage, product list and public contact destination, then connect and test delivery. No enquiries are stored on a server yet. Artwork is illustrative only.
