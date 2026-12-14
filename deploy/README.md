# Deployment on Proxmox VE (LXC)

The `deploy-proxmox-lxc.sh` script creates a Debian LXC container in
Proxmox VE, sets up the paperless-nextcloud-connector and installs
a systemd service.

> Deutsch: [README.de.md](README.de.md)

## Prerequisites

- Run on the **Proxmox VE host** as **root**
- Debian template available:
  ```bash
  pveam update
  pveam download local debian-12-standard
  ```
- Git repo reachable (HTTPS/SSH) or local path (e.g. NFS mount)

## Quickstart

```bash
# Clone from a git repo
sudo ./deploy-proxmox-lxc.sh \
  --ctid 150 \
  --repo-url https://github.com/e-dism/paperless_nextcloud_connector.git \
  --hostname paperless-connector \
  --ip 192.168.0.150/24 \
  --gateway 192.168.0.1 \
  --config ./config.yaml \
  --env ./.env

# Copy from a local path (e.g. NFS share)
sudo ./deploy-proxmox-lxc.sh \
  --ctid 150 \
  --repo-path /mnt/pve/shared/paperless-nextcloud-connector \
  --hostname paperless-connector \
  --ip 192.168.0.150/24 \
  --gateway 192.168.0.1 \
  --config ./config.yaml \
  --env ./.env
```

## Options

| Option | Description | Default |
|--------|-------------|---------|
| `--ctid ID` | Container ID | next free ID on the node, considering VMs and containers (from 100) |
| `--repo-url URL` | Git repo URL (clone) | `https://github.com/e-dism/paperless_nextcloud_connector.git` |
| `--repo-path PATH` | Local path (copy via tar) | — |
| `--hostname NAME` | Hostname of the container | `paperless-connector` |
| `--ip ADDR/CIDR` | Static IP or `dhcp` | `dhcp` |
| `--gateway IP` | Gateway address | `192.168.0.1` |
| `--storage NAME` | Proxmox storage for RootFS | auto-detected: active storage with `rootfs` content (`local-lvm` preferred) |
| `--cores N` | Number of CPU cores | `1` |
| `--memory MB` | RAM in megabytes | `512` |
| `--disk GB` | RootFS size in GB | `2` |
| `--config FILE` | Path to `config.yaml` | — |
| `--env FILE` | Path to `.env` | — |
| `--unprivileged 0\|1` | Unprivileged container | `1` |
| `--start` | Start the container after setup | (always started) |
| `--webapp yes\|no\|ask` | Additionally install the web app | `yes` (use `--webapp no` to disable) |
| `--admin-user NAME` | Admin username of the web app | asked interactively |
| `--admin-password P` | Admin password of the web app | asked interactively, hidden input; non-interactive: generated and written only to `.env` (chmod 600), never logged |
| `--allowed-ips LIST` | Comma-separated IPs/networks allowed to access the web app (e.g. `192.168.1.0/24,10.0.0.5`); written to `webapp.allowed_ips` in the container's `config.yaml` | empty = no restriction |
| `--webapp-tls yes\|no\|ask` | Serve the web app via TLS/HTTPS | `no` (asked interactively) |
| `--tls-cert FILE` / `--tls-key FILE` | TLS certificate/key (PEM), copied into the container (`/etc/ssl/pnc-webapp-*.pem`, key chmod 600) | required for `--webapp-tls yes` |
| `--root-password PW` | root password of the container | asked interactively (hidden); empty = console autologin |
| `--help` | Show help | — |

## What the script does

1. **Create the container** — Debian 12 LXC with `pct create`
2. **Install base packages** — Python 3, curl, git, systemd, uv
2b. **Root password or console autologin** — if a root password is entered during
    installation (`--root-password` or the interactive prompt), it is set via
    `chpasswd` and **no** autologin is configured. Empty/no password: autologin on the
    Proxmox console (systemd drop-in for `console-getty.service`, `agetty --autologin root`).
    Note: with autologin the container console is accessible without a password.
3. **Transfer the repo** — `git clone` (URL) or `tar` (local path)
4. **Copy the configuration** — `.env` and `config.yaml` into the container
5. **Python environment** — `uv sync --no-dev` (downloads Python 3.12 automatically)
6. **systemd services** — create, enable and start `paperless-connector.service` (sync/watch);
   if the web app is selected, additionally `paperless-connector-webapp.service`
   (port 8080, admin credentials from the `.env`). Both services are `enabled` and
   therefore start **automatically when the container boots** (`--onboot 1`).
## Interactive prompts

On an interactive run (TTY), the script first shows the default settings:

```
=== Standard-Einstellungen ===
Container-ID:  151 (nächste freie ID auf diesem Node)
Hostname:      paperless-connector
...
Diese Standard-Einstellungen verwenden? [J/n]:
```

- **Enter / j** — the defaults are used (without `--ctid`, the next free container
  ID on the Proxmox node is suggested, determined via `pct list`). If no
  `--storage` was passed, the script asks for the storage (with the list of
  available storages, TAB-completable) — also without a TTY, e.g. `bash -c "$(curl ...)"` over SSH,
  as long as stdin can provide input; on EOF the auto-detected storage is used.
  With `--storage`, the given value is used without asking.
- **n** — each setting can be adjusted individually (Enter = suggested value).
  The storage prompt lists all detected storages with `rootfs` content
  (e.g. `Storage (verfügbar: local, local-lvm) [local-lvm]:`).

Without a TTY (e.g. one-liner via `bash -c "$(curl ...)"`), no prompts are shown;
the defaults or the values passed via options are used directly.

If `--webapp` is not given, the script asks interactively:
```
Soll die WebApp zusätzlich installiert werden? [j/N]:
```
On `j` two more questions follow:
```
Admin-Benutzername für die WebApp [admin]:
Admin-Passwort für die WebApp:        (input is not displayed)
```
Username and password are written as `PNC_ADMIN_USERNAME` / `PNC_ADMIN_PASSWORD`
into the container's `.env`. For non-interactive calls (e.g. one-liners),
`--webapp yes --admin-user NAME --admin-password P` can be used.

## After installation

```bash
# Enter the container
pct enter 150

# Check the service status
systemctl status paperless-connector

# Show logs (live)
journalctl -u paperless-connector -f

# Restart the service
systemctl restart paperless-connector

# WebApp (if installed) reachable at:
# http://<container-IP>:8080  (admin from PNC_ADMIN_USERNAME in the .env)
# The script prints the actual container IP and the webapp URL at the end —
# the web app is reachable via the CONTAINER IP, not the Proxmox host IP.
# WebApp service status / logs:
systemctl status paperless-connector-webapp
journalctl -u paperless-connector-webapp -f
```

## Update to the latest version

The `deploy/update` script runs **inside the container** and updates the
connector to the current version from GitHub (branch `main`), refreshes the
Python dependencies with `uv sync --no-dev` and restarts the services
(`paperless-connector.service` and, if installed, `paperless-connector-webapp.service`).
`config.yaml` and `.env` are kept (they are git-ignored).

```bash
# From the Proxmox host
pct exec 150 -- /opt/paperless-nextcloud-connector/deploy/update

# Or inside the container — the `update` command is installed in PATH (/usr/local/bin/update)
pct exec 150 -- update
# or directly in the container shell:
update
```

## Systemd service

The service runs as `paperless-connector.service`:

```ini
[Service]
Type=simple
WorkingDirectory=/opt/paperless-nextcloud-connector
EnvironmentFile=/opt/paperless-nextcloud-connector/.env
ExecStart=/opt/paperless-nextcloud-connector/.venv/bin/paperless-nextcloud-connector watch --config /opt/paperless-nextcloud-connector/config.yaml
Restart=always
RestartSec=10
```

If the web app is installed, `paperless-connector-webapp.service` runs additionally
(binds `0.0.0.0:8080`, admin credentials from `PNC_ADMIN_USERNAME`/`PNC_ADMIN_PASSWORD`
in the `.env`):

```ini
[Service]
Type=simple
WorkingDirectory=/opt/paperless-nextcloud-connector
EnvironmentFile=/opt/paperless-nextcloud-connector/.env
ExecStart=/opt/paperless-nextcloud-connector/.venv/bin/paperless-nextcloud-connector serve --host 0.0.0.0 --port 8080 --db /opt/paperless-nextcloud-connector/connector.db
Restart=always
RestartSec=10
```

## Troubleshooting

| Problem | Solution |
|---------|----------|
| `pct: command not found` | Run the script on the Proxmox host, not inside the container |
| `No Debian template found` | The script asks whether to download it (`pveam update && pveam download local debian-12-standard`); on decline it aborts with this command as hint |

Before creating the container, the script lists all **downloaded** OS images on the
node (`pveam list local` + `/var/lib/vz/template/cache` — images merely listed by
`pveam available` cannot be used by `pct create`) and asks which one to use:
`Welches OS-Image verwenden? [<default>]:`. Input supports **TAB completion**
(TAB extends to the common prefix, repeated TAB lists all matches), like the Ubuntu
shell. The default is the downloaded **Debian image with the highest version number
matching the node architecture** (`amd64`/`arm64` via `uname -m`). An entered image
that is not available on the node is rejected. Without input (EOF), the default
is used. If no Debian image is downloaded at all, the script offers to download one
(`pveam update && pveam download local <image>`).
| `Container ID already in use` | The ID may be used by a VM (shared ID pool) — choose a different ID (`--ctid 152`) |
| `git clone failed` | Set up an SSH key or use HTTPS with credentials |
| Service does not start | Check `journalctl -u paperless-connector -n 50` |
| `.env` not copied | Pass `--env ./.env`; the file must exist. With the web app enabled, `.env`/`config.yaml` are created from `.env.example`/`config.example.yaml` if missing |
