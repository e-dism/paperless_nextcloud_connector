# Deployment auf Proxmox VE (LXC)

> English: [README.md](README.md)

Das Script `deploy-proxmox-lxc.sh` erstellt einen Debian-LXC-Container in
Proxmox VE, richtet den paperless-nextcloud-connector ein und installiert
einen systemd-Service.

## Voraussetzungen

- Ausführung auf dem **Proxmox VE Host** als **root**
- Debian-Template vorhanden:
  ```bash
  pveam update
  pveam download local debian-12-standard
  ```
- Git-Repo erreichbar (HTTPS/SSH) oder lokaler Pfad (z.B. NFS-Mount)

## Schnellstart

```bash
# Von einem Git-Repo klonen
sudo ./deploy-proxmox-lxc.sh \
  --ctid 150 \
  --repo-url https://github.com/e-dism/paperless_nextcloud_connector.git \
  --hostname paperless-connector \
  --ip 192.168.0.150/24 \
  --gateway 192.168.0.1 \
  --config ./config.yaml \
  --env ./.env

# Von einem lokalen Pfad kopieren (z.B. NFS-Share)
sudo ./deploy-proxmox-lxc.sh \
  --ctid 150 \
  --repo-path /mnt/pve/shared/paperless-nextcloud-connector \
  --hostname paperless-connector \
  --ip 192.168.0.150/24 \
  --gateway 192.168.0.1 \
  --config ./config.yaml \
  --env ./.env
```

## Optionen

| Option | Beschreibung | Default |
|--------|-------------|---------|
| `--ctid ID` | Container-ID | nächste freie ID auf dem Node, VMs und Container werden berücksichtigt (ab 100) |
| `--repo-url URL` | Git-Repo-URL (clone) | `https://github.com/e-dism/paperless_nextcloud_connector.git` |
| `--repo-path PATH` | Lokaler Pfad (copy via tar) | — |
| `--hostname NAME` | Hostname des Containers | `paperless-connector` |
| `--ip ADDR/CIDR` | Statische IP oder `dhcp` | `dhcp` |
| `--gateway IP` | Gateway-Adresse | `192.168.0.1` |
| `--storage NAME` | Proxmox Storage für RootFS | automatisch erkannt: aktives Storage mit `rootfs`-Content (`local-lvm` bevorzugt) |
| `--cores N` | Anzahl CPU-Kerne | `1` |
| `--memory MB` | RAM in Megabyte | `512` |
| `--disk GB` | RootFS-Größe in GB | `2` |
| `--config FILE` | Pfad zur `config.yaml` | — |
| `--env FILE` | Pfad zur `.env` | — |
| `--unprivileged 0\|1` | Unprivileged Container | `1` |
| `--start` | Container nach Einrichtung starten | (immer gestartet) |
| `--webapp yes\|no\|ask` | WebApp zusätzlich installieren | `yes` (`--webapp no` deaktiviert) |
| `--admin-user NAME` | Admin-Benutzername der WebApp | interaktiv nachfragen |
| `--admin-password P` | Admin-Passwort der WebApp | interaktiv, verdeckt nachfragen; nicht-interaktiv: generiert und nur in die `.env` (chmod 600) geschrieben, nie geloggt |
| `--allowed-ips LIST` | Kommagetrennte IPs/Netzwerke mit Zugriff auf die WebApp (z. B. `192.168.1.0/24,10.0.0.5`); wird als `webapp.allowed_ips` in die `config.yaml` im Container eingetragen | leer = keine Einschränkung |
| `--webapp-tls yes\|no\|ask` | WebApp per TLS/HTTPS ausliefern | `no` (interaktiv wird nachgefragt) |
| `--tls-cert FILE` / `--tls-key FILE` | TLS-Zertifikat/Schlüssel (PEM), werden in den Container kopiert (`/etc/ssl/pnc-webapp-*.pem`, Schlüssel chmod 600) | Pflicht bei `--webapp-tls yes` |
| `--root-password PW` | root-Passwort des Containers | interaktiv, verdeckt nachfragen; leer = Autologin an der Konsole |
| `--help` | Hilfe anzeigen | — |

## Was das Script macht

1. **Container erstellen** — Debian 12 LXC mit `pct create`
2. **Basis-Pakete installieren** — Python 3, curl, git, systemd, uv
2b. **Root-Passwort oder Autologin** — wird bei der Installation ein Root-Passwort
    eingegeben (`--root-password` bzw. interaktive Abfrage), wird es per `chpasswd` gesetzt
    und **kein** Autologin eingerichtet. Leer/kein Passwort: Autologin an der Proxmox-Konsole
    (systemd-Drop-in für `console-getty.service`, `agetty --autologin root`). Achtung: Beim
    Autologin ist die Container-Konsole ohne Passwort erreichbar.
3. **Repo übertragen** — `git clone` (URL) oder `tar` (lokaler Pfad)
4. **Konfiguration kopieren** — `.env` und `config.yaml` in den Container
5. **Python-Umgebung** — `uv sync --no-dev` (lädt Python 3.12 automatisch)
6. **systemd-Services** — `paperless-connector.service` (Sync/Watch) erstellen, aktivieren, starten;
   bei WebApp zusätzlich `paperless-connector-webapp.service` (Port 8080, Admin-Zugang aus der `.env`).
   Erreichbar über die **Container-IP** (nicht die Proxmox-Host-IP) — das Script gibt
   am Ende die echte IP und URL aus und prüft, ob der WebApp-Service aktiv ist.
   Beide Services sind `enabled` und starten daher **automatisch beim Boot des Containers** (`--onboot 1`).

## Interaktive Abfragen

Bei interaktivem Aufruf (TTY) zeigt das Skript zuerst die Standard-Einstellungen an:

```
=== Standard-Einstellungen ===
Container-ID:  151 (nächste freie ID auf diesem Node)
Hostname:      paperless-connector
...
Diese Standard-Einstellungen verwenden? [J/n]:
```

- **Enter / j** — die Defaults werden übernommen (ohne `--ctid` wird die nächste freie
  Container-ID auf dem Proxmox-Node vorgeschlagen, ermittelt über `pct list`). Ohne
  `--storage` wird nach dem Storage gefragt (mit Liste der verfügbaren Storages,
  per TAB vervollständigbar) —
  auch ohne TTY, z. B. `bash -c "$(curl ...)"` per SSH, sofern stdin Eingabe liefern
  kann; bei EOF wird das auto-erkannte Storage verwendet. Mit `--storage` wird der
  angegebene Wert ohne Nachfrage verwendet.
- **n** — jede Einstellung kann einzeln angepasst werden (Enter = vorgeschlagener Wert).
  Die Storage-Abfrage listet alle erkannten Storages mit `rootfs`-Content
  (z. B. `Storage (verfügbar: local, local-lvm) [local-lvm]:`).

Ohne TTY (z. B. One-Liner via `bash -c "$(curl ...)"`) laufen keine Prompts; die
Defaults bzw. die per Optionen übergebenen Werte werden direkt verwendet.

Wird `--webapp` nicht angegeben, fragt das Skript interaktiv:
```
Soll die WebApp zusätzlich installiert werden? [j/N]:
```
Bei `j` folgen zwei weitere Fragen:
```
Admin-Benutzername für die WebApp [admin]:
Admin-Passwort für die WebApp:        (Eingabe wird nicht angezeigt)
```
Benutzername und Passwort werden als `PNC_ADMIN_USERNAME` bzw. `PNC_ADMIN_PASSWORD`
in die `.env` des Containers eingetragen. Für nicht-interaktive Aufrufe (z. B.
One-Liner) können `--webapp yes --admin-user NAME --admin-password P` verwendet werden.

## Nach der Installation

```bash
# In den Container wechseln
pct enter 150

# Service-Status prüfen
systemctl status paperless-connector

# Logs anzeigen (live)
journalctl -u paperless-connector -f

# Service neu starten
systemctl restart paperless-connector
```

## Auf die aktuelle Version aktualisieren

Das Skript `deploy/update` wird **im Container** ausgeführt und aktualisiert
den Connector auf die aktuelle Version von GitHub (Branch `main`), erneuert
die Python-Abhängigkeiten mit `uv sync --no-dev` und startet die Services neu
(`paperless-connector.service` und, falls installiert, `paperless-connector-webapp.service`).
`config.yaml` und `.env` bleiben erhalten (sie sind git-ignoriert).

```bash
# Vom Proxmox-Host aus
pct exec 150 -- /opt/paperless-nextcloud-connector/deploy/update

# Oder im Container — der Befehl `update` ist im PATH installiert (/usr/local/bin/update)
pct exec 150 -- update
# bzw. direkt in der Container-Shell:
update
```

## Systemd-Service

Der Service läuft als `paperless-connector.service`:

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

| Problem | Lösung |
|---------|--------|
| `pct: command not found` | Script auf dem Proxmox-Host ausführen, nicht im Container |
| `Kein Debian-Template gefunden` | Das Script fragt, ob nachgeladen werden soll (`pveam update && pveam download local debian-12-standard`); bei „n“ Abbruch mit diesem Befehl als Hinweis |

Vor dem Erstellen des Containers listet das Script alle auf dem Node verfügbaren
OS-Images auf (`pveam available` + `/var/lib/vz/template/cache`) und fragt, welches
verwendet werden soll: `Welches OS-Image verwenden? [<default>]:`. Default ist das
verfügbare **Debian-Image mit der höchsten Versionsnummer**; ein eingegebenes Image,
das auf dem Node nicht existiert, wird abgelehnt. Ohne Eingabe (EOF) wird der
Default verwendet.
| `Container-ID bereits vergeben` | Die ID kann von einer VM belegt sein (gemeinsamer ID-Pool) — andere ID wählen (`--ctid 152`) |
| `git clone fehlgeschlagen` | SSH-Key hinterlegen oder HTTPS mit Credentials |
| Service startet nicht | `journalctl -u paperless-connector -n 50` prüfen |
| `.env` nicht kopiert | `--env ./.env` angeben, Datei muss existieren. Ist die WebApp aktiviert, werden `.env`/`config.yaml` bei Bedarf aus `.env.example`/`config.example.yaml` angelegt |
