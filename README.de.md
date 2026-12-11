# paperless-nextcloud-connector

Ein Python-Tool zur automatischen Synchronisation von Dokumenten von **Nextcloud** zu **Paperless-ngx**.

> English: [README.md](README.md) — die Dokumentation wird auf Englisch und Deutsch gepflegt.

## Funktionsweise

1. **Überwachung** eines konfigurierbaren Nextcloud-Ordners (via WebDAV)
2. **Erkennung** neuer Dateien im Ordner
3. **Herunterladen** der neuen Dateien aus Nextcloud
4. **Hochladen** der Dateien zu Paperless-ngx (inkl. OCR-Verarbeitung)
5. **Löschen** der Dateien aus Nextcloud nach erfolgreichem Upload

## Schnellstart

```bash
# Projekt einrichten
uv sync

# Beispiel-Konfiguration erstellen und anpassen
paperless-nextcloud-connector init-config
cp config.example.yaml config.yaml
nano config.yaml

# Umgebungsvariablen setzen (empfohlen)
export PAPERLESS_TOKEN="dein-paperless-api-token"
export NEXTCLOUD_PASSWORD="dein-nextcloud-app-passwort"

# Verbindung testen
paperless-nextcloud-connector test

# Überwachung starten
paperless-nextcloud-connector watch
```

## Befehle

| Befehl | Beschreibung |
|--------|-------------|
| `watch` | Kontinuierliche Überwachung des Nextcloud-Ordners |
| `sync` | Einmalige Synchronisation durchführen |
| `test` | Verbindungen zu Paperless und Nextcloud testen |
| `serve` | WebApp mit Login starten (Benutzer, Connectoren, Logs) |
| `init-config` | Beispiel-Konfigurationsdatei erstellen |

## WebApp (Konfiguration & Administration)

```bash
# WebApp starten (bindet standardmäßig nur an 127.0.0.1:8080)
paperless-nextcloud-connector serve

# Beim ersten Start wird ein Admin-Benutzer angelegt (Name aus PNC_ADMIN_USERNAME,
# Standard: "admin"). Passwort kommt aus PNC_ADMIN_PASSWORD oder wird generiert
# und einmalig ausgegeben:
export PNC_ADMIN_USERNAME="admin"
export PNC_ADMIN_PASSWORD="mein-admin-passwort"
```

Die WebApp bietet:
- Login mit Admin- und Benutzerkonten (Admins legen Benutzer an, Benutzer nur Connectoren für sich selbst)
- Anlegen der Nextcloud- und Paperless-Zugangsdaten pro Benutzer (Connectoren)
- Festlegen des Nextcloud-Watch-Ordners und der Paperless-Tags durch den jeweiligen Benutzer
- Einsicht in das Anwendungs-Logging mit Filter
- Live-Prüfung des Nextcloud-Watch-Ordners direkt bei der Eingabe
- Sync-Verlauf pro Benutzer (Benutzer sehen nur ihre eigenen Syncs; Admins alle) inkl. „Sync starten“ pro Connector
- Admin-Tab zum systemweiten Bearbeiten der `config.yaml` (YAML-validiert, atomar gespeichert)
- Optionale IP-Allowlist über `webapp.allowed_ips` in der `config.yaml` (z. B. `["127.0.0.1", "192.168.1.0/24"]`), live ohne Neustart änderbar

Details siehe [WebApp-Dokumentation](docs/source/de/webapp.rst).

## Konfiguration

Siehe [Konfigurationsdokumentation](docs/source/de/configuration.rst) für Details.

Wichtige Optionen in `config.yaml`:

```yaml
nextcloud:
  verify_ssl: false  # Bei selbstsignierten Zertifikaten im lokalen Netzwerk
```

## Dokumentation

```bash
cd docs
make html
# Öffne docs/build/html/index.html im Browser
```

Die Dokumentation ist zweisprachig (Englisch in `docs/source/en/`, Deutsch in `docs/source/de/`).

Vollständige Dokumentation: [docs/](docs/)

## Entwicklung

```bash
# Abhängigkeiten installieren
uv sync

# Entwicklungsumgebung aktivieren
source .venv/bin/activate

# Dokumentation bauen
cd docs && make html
```

## Lizenz

MIT
