# paperless-nextcloud-connector

Ein Python-Tool zur automatischen Synchronisation von Dokumenten von **Nextcloud** zu **Paperless-ngx**.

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
| `init-config` | Beispiel-Konfigurationsdatei erstellen |

## Konfiguration

Siehe [Konfigurationsdokumentation](docs/source/configuration.rst) für Details.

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
