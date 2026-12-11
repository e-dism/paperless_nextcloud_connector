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
paperless-nextcloud-connector test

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
# generated and printed once:
export PNC_ADMIN_USERNAME="admin"
export PNC_ADMIN_PASSWORD="my-admin-password"

```

The web app offers:
- Login with admin and user accounts (admins create users, users only create connectors for themselves)
- Creating Nextcloud and Paperless credentials per user (connectors)
- Setting the Nextcloud watch folder and the Paperless tags by each user
- Insight into the application logging with filters
- Optional IP allowlist via `webapp.allowed_ips` in `config.yaml` (e.g. `["127.0.0.1", "192.168.1.0/24"]`)
- Per-user sync history (users only see their own syncs; admins see all) incl. "start sync" per connector
- Admin tab for editing the system-wide `config.yaml` (YAML-validated, saved atomically)

Details: [WebApp documentation](docs/source/en/webapp.rst).

## Configuration

See the [configuration documentation](docs/source/en/configuration.rst) for details.

Important options in `config.yaml`:

```yaml
nextcloud:
  verify_ssl: false  # For self-signed certificates on the local network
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
