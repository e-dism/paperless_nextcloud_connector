# paperless-nextcloud-connector

A Python tool for automatically synchronising documents from **Nextcloud** to **Paperless-ngx**.

> Deutsch: [README.de.md](README.de.md) — the documentation is maintained in English and German.

## How it works

1. **Monitoring** a configurable Nextcloud folder (via WebDAV)
2. **Detecting** new files in the folder
3. **Downloading** the new files from Nextcloud
4. **Uploading** the files to Paperless-ngx (incl. OCR processing)
5. **Deleting** the files from Nextcloud after a successful upload

## Quickstart

```bash
# Set up the project
uv sync

# Create and adjust the sample configuration
paperless-nextcloud-connector init-config
cp config.example.yaml config.yaml
nano config.yaml

# Set environment variables (recommended)
export PAPERLESS_TOKEN="your-paperless-api-token"
export NEXTCLOUD_PASSWORD="your-nextcloud-app-password"

# Test the connection
paperless-nextcloud-connector connector add --name my-connector      # credentials are stored in connector.db (encrypted)
paperless-nextcloud-connector test --connector my-connector          # test connections (connector from the DB)

# Start monitoring
paperless-nextcloud-connector watch
```

## Commands

| Command | Description |
|---------|-------------|
| `watch` | Continuously monitor the Nextcloud folder |
| `sync` | Run a one-off synchronisation |
| `test` | Test the connections to Paperless and Nextcloud |
| `serve` | Start the web app with login (users, connectors, logs) |
| `init-config` | Create a sample configuration file |

## WebApp (configuration & administration)

```bash
# Start the web app (binds to 127.0.0.1:8080 by default)
paperless-nextcloud-connector serve

# On first start an admin user is created (name from PNC_ADMIN_USERNAME,
# default: "admin"). The password comes from PNC_ADMIN_PASSWORD or is
# generated and written once to connector.db.bootstrap-password (chmod 600,
# never printed to stdout/logs):
export PNC_ADMIN_USERNAME="admin"
export PNC_ADMIN_PASSWORD="my-admin-password"

# Optional: serve the web app over HTTPS (TLS is optional; alternatively put a
# reverse proxy in front). Cert/key can also be set via webapp.tls_* in config.yaml:
paperless-nextcloud-connector serve --host 0.0.0.0 --port 8443 \
    --tls-cert /etc/ssl/cert.pem --tls-key /etc/ssl/key.pem

```

The web app offers:
- Login with admin and user accounts (admins create users, users only create connectors for themselves)
- Creating Nextcloud and Paperless credentials per user (connectors)
- Setting the Nextcloud watch folder and the Paperless tags by each user
- Insight into the application logging with filters
- Optional IP allowlist via `webapp.allowed_ips` in `config.yaml` (e.g. `["127.0.0.1", "192.168.1.0/24"]`)
- Security: credentials are stored encrypted in the SQLite DB (key from `PNC_DB_KEY` or `<db>.key`, chmod 600), session tokens only as SHA-256 hashes, login rate-limiting (5 failures / 15 min -> 429), CSRF protection incl. login form, global POST body limit (1 MB), SSRF protection for target URLs (loopback/link-local always blocked, private ranges via `webapp.block_private_urls`), security headers, and optional TLS (`webapp.tls_enabled` / `--tls-cert`/`--tls-key`)
- Per-user sync history (users only see their own syncs; admins see all) incl. "start sync" per connector
- Admin tab for editing the system-wide `config.yaml` (YAML-validated, saved atomically)

Details: [WebApp documentation](docs/source/en/webapp.rst).

## Configuration

See the [configuration documentation](docs/source/en/configuration.rst) for details.

Important options in `config.yaml`:

```yaml
nextcloud:
  verify_ssl: false  # For self-signed certificates on the local network

# Auto-update (only useful in the LXC container with git repo, see deploy/):
# enabled by default, checks GitHub main daily; interval as 30m / 12h / 1d
# on_update: "restart" = restart services automatically and notify admins via popup;
#            "notify"  = only show a popup in the web app (no automatic restart)
update:
  enabled: true
  interval: "1d"
  on_update: "restart"
```

## Documentation

The documentation is bilingual (English in `docs/source/en/`, German in `docs/source/de/`):

```bash
cd docs
make html
# Open docs/build/html/index.html in a browser
```

Full documentation: [docs/](docs/)

## Development

```bash
# Install dependencies
uv sync

# Activate the development environment
source .venv/bin/activate

# Build the documentation
cd docs && make html
```

## License

MIT

## Versioning

- SemVer (`MAJOR.MINOR.PATCH`), **single source of truth**: `__version__` in `src/paperless_nextcloud_connector/__init__.py`
- `pyproject.toml` and the CLI (`--version`) derive from it; CI asserts consistency
- Releases as git tag `vX.Y.Z` on GitHub — the web app auto-update tracks the `main` branch
