"""
paperless-nextcloud-connector
=============================

Ein Python-Tool zur automatischen Synchronisation von Dokumenten
von einer Nextcloud-Instanz zu Paperless-ngx.

Funktionsweise:
    1. Überwachung eines konfigurierbaren Nextcloud-Ordners (via WebDAV)
    2. Erkennung neuer Dateien im Ordner
    3. Herunterladen der neuen Dateien aus Nextcloud
    4. Hochladen der Dateien zu Paperless-ngx (inkl. OCR-Verarbeitung)
    5. Löschen der Dateien aus Nextcloud nach erfolgreichem Upload

Schnellstart:
    .. code-block:: bash

        # Beispiel-Konfiguration erstellen
        paperless-nextcloud-connector init-config

        # Konfiguration anpassen (config.yaml)
        nano config.yaml

        # Verbindung testen
        paperless-nextcloud-connector test

        # Kontinuierliche Überwachung starten
        paperless-nextcloud-connector watch

Programmatische Nutzung:
    .. code-block:: python

        from paperless_nextcloud_connector import load_config, SyncManager

        config = load_config("config.yaml")
        sync = SyncManager(config)
        sync.connect()
        result = sync.sync_once()
        print(f"Hochgeladen: {result.uploaded} Dateien")
        sync.close()

Module:
    - :mod:`paperless_nextcloud_connector.config` - Konfiguration
    - :mod:`paperless_nextcloud_connector.paperless_client` - Paperless API
    - :mod:`paperless_nextcloud_connector.nextcloud_client` - Nextcloud WebDAV
    - :mod:`paperless_nextcloud_connector.sync` - Synchronisationslogik
    - :mod:`paperless_nextcloud_connector.cli` - Kommandozeilenschnittstelle
"""

from __future__ import annotations

import sys

__version__ = "0.1.0"
__all__ = [
    "__version__",
    "main",
    # Config
    "AppConfig",
    "ConfigError",
    "LoggingConfig",
    "NextcloudConfig",
    "PaperlessConfig",
    "SyncConfig",
    "create_example_config",
    "load_config",
    # Paperless
    "PaperlessClient",
    "PaperlessDocument",
    "PaperlessError",
    "PaperlessAuthError",
    # Nextcloud
    "NextcloudClient",
    "NextcloudError",
    "NextcloudAuthError",
    "NextcloudFile",
    # Sync
    "SyncManager",
    "SyncResult",
]

# Lazy imports to avoid circular dependencies and improve startup time
from .config import (
    AppConfig,
    ConfigError,
    LoggingConfig,
    NextcloudConfig,
    PaperlessConfig,
    SyncConfig,
    create_example_config,
    load_config,
)
from .paperless_client import (
    PaperlessAuthError,
    PaperlessClient,
    PaperlessDocument,
    PaperlessError,
)
from .nextcloud_client import (
    NextcloudAuthError,
    NextcloudClient,
    NextcloudError,
    NextcloudFile,
)
from .sync import SyncManager, SyncResult


def main() -> None:
    """Haupteinstiegspunkt für den Konsolen-Befehl.

    Delegiert an die CLI im :mod:`paperless_nextcloud_connector.cli` Modul.
    """
    from .cli import main as cli_main
    sys.exit(cli_main())
