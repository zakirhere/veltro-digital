# Veltro shared quotes

Run from the repository root with Node 24. No npm install required.
Set ZAKIR_PASSWORD and AYAZ_PASSWORD as separate random secrets (at least 16 characters each) in your environment or hosting secret manager. Never commit passwords or the database. Set DB_PATH to an absolute writable file on a persistent private volume outside the web root.

    node apps/admin/server.mjs

Open http://127.0.0.1:8080/admin/ locally. The public homepage remains at /. The login form is public. Quote data requires authentication. Sessions expire after eight hours or restart. Both accounts can read and append all quotes. Saving a revision creates another record. Save before navigating away.

For shared access run one persistent Node instance behind an HTTPS reverse proxy with PUBLIC_HTTPS=1 and PORT set to the internal port. Block direct public access to the underlying HTTP port. Proxy the whole origin including /login, /logout, /me and /quotes. Do not serve the repository as a static directory. Back up the SQLite volume regularly. Static-only hosting cannot run this backend.

Run python3 apps/admin/test.py with port 18291 available for an isolated temporary database test.

The demo is a costing worksheet. Edit per-shaft quantities from a reviewed BOQ. Only the identical shaft count multiplies the item list. Height, floors, width and depth are descriptive. Rates are monthly per piece. Tax applies to rent over the whole period plus one-time fees. Missing rates are excluded. Check all units before use.
