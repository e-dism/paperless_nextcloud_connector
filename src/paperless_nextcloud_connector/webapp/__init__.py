"""
WebApp f\u00fcr Konfiguration und Administration des paperless-nextcloud-connector.

Bietet eine passwortgesch\u00fctzte Weboberfl\u00e4che zum Anlegen von Benutzern,
deren Connector-Konfigurationen (Nextcloud- und Paperless-Zugangsdaten,
Watch-Ordner und Paperless-Tags) sowie eine Einsicht in das Logging.

Nur Standardbibliothek (http.server, sqlite3, hashlib) \u2014 keine zus\u00e4tzlichen
Abh\u00e4ngigkeiten.

Module:
    - :mod:`paperless_nextcloud_connector.webapp.db` - SQLite-Persistenz
    - :mod:`paperless_nextcloud_connector.webapp.auth` - Authentifizierung & Sessions
    - :mod:`paperless_nextcloud_connector.webapp.server` - HTTP-Server & Routen
"""

from __future__ import annotations

from .db import Database
from .server import WebApp, create_server

__all__ = [
    "Database",
    "WebApp",
    "create_server",
]
