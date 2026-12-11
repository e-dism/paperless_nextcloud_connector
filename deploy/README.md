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
| `--ctid ID` | Container ID (required) | — |
| `--repo-url URL` | Git repo URL (clone) | — |
| `--repo-path PATH` | Local path (copy via tar) | — |
| `--hostname NAME` | Hostname of the container | `paperless-connector` |
| `--ip ADDR/CIDR` | Static IP or `dhcp` | `dhcp` |
| `--gateway IP` | Gateway address | `192.168.0.1` |
| `--storage NAME` | Proxmox storage for RootFS | `local-lvm` |
| `--cores N` | Number of CPU cores | `1` |
| `--memory MB` | RAM in megabytes | `512` |
| `--disk GB` | RootFS size in GB | `8` |
| `--config FILE` | Path to `config.yaml` | — |
| `--env FILE` | Path to `.env` | — |
| `--unprivileged 0\|1` | Unprivileged container | `1` |
| `--start` | Start the container after setup | (always started) |
| `--help` | Show help | — |

## What the script does

1. **Create the container** — Debian 12 LXC with `pct create`
2. **Install base packages** — Python 3, curl, git, systemd, uv
3. **Transfer the repo** — `git clone` (URL) or `tar` (local path)
4. **Copy the configuration** — `.env` and `config.yaml` into the container
5. **Python environment** — `uv sync --no-dev` (downloads Python 3.12 automatically)
6. **systemd service** — create, enable and start `paperless-connector.service`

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
```

## Update to the latest version

The `deploy/update` script runs **inside the container** and updates the
connector to the current version from GitHub (branch `main`), refreshes the
Python dependencies with `uv sync --no-dev` and restarts the service.
`config.yaml` and `.env` are kept (they are git-ignored).

```bash
# From the Proxmox host
pct exec 150 -- /opt/paperless-nextcloud-connector/deploy/update

# Or inside the container
cd /opt/paperless-nextcloud-connector && ./deploy/update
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

## Troubleshooting

| Problem | Solution |
|---------|----------|
| `pct: command not found` | Run the script on the Proxmox host, not inside the container |
| `No Debian template found` | `pveam update && pveam download local debian-12-standard` |
| `Container ID already in use` | Choose a different ID (`--ctid 151`) |
| `git clone failed` | Set up an SSH key or use HTTPS with credentials |
| Service does not start | Check `journalctl -u paperless-connector -n 50` |
| `.env` not copied | Pass `--env ./.env`; the file must exist |
