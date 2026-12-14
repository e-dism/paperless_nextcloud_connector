"""
Nextcloud WebDAV Client.

Stellt eine Verbindung zu Nextcloud über WebDAV her und bietet Methoden
zum Auflisten, Herunterladen und Verschieben von Dateien in den Papierkorb
(Trashbin) eines überwachten Ordners.

WebDAV ist das standardisierte Protokoll für Dateioperationen in Nextcloud
und erfordert keine spezielle Nextcloud-App.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any

from webdav3.client import Client as WebDAVClient

logger = logging.getLogger(__name__)


class NextcloudError(Exception):
    """Fehler bei der Kommunikation mit Nextcloud.

    Wird bei Verbindungsproblemen, Authentifizierungsfehlern oder
    fehlgeschlagenen Dateioperationen ausgelöst.
    """

    pass


class NextcloudAuthError(NextcloudError):
    """Authentifizierungsfehler bei Nextcloud.

    Wird ausgelöst, wenn Benutzername oder App-Passwort ungültig sind.
    """

    pass


@dataclass
class NextcloudFile:
    """Repräsentation einer Datei in Nextcloud.

    Attributes:
        name: Dateiname (ohne Pfad).
        path: Vollständiger Pfad in Nextcloud (relativ zum WebDAV-Root).
        size: Dateigröße in Bytes.
        modified: Zeitpunkt der letzten Änderung (ISO-Format).
        is_directory: ``True`` wenn es sich um einen Ordner handelt.
    """

    name: str
    path: str
    size: int
    modified: str
    is_directory: bool = False


class NextcloudClient:
    """Client für Nextcloud über WebDAV.

    Verwaltet die Verbindung zu Nextcloud und kapselt alle Dateioperationen
    im überwachten Ordner.

    Attributes:
        base_url: Basis-URL der Nextcloud Instanz.
        username: Benutzername für die Anmeldung.
        watch_folder: Zu überwachender Ordner (relativ zum WebDAV-Root).
        timeout: HTTP-Timeout in Sekunden.

    Example:
        >>> client = NextcloudClient(
        ...     base_url="https://cloud.example.com",
        ...     username="mein-benutzer",
        ...     password="mein-app-passwort",
        ...     watch_folder="/Paperless-Uploads",
        ... )
        >>> files = client.list_files()
        >>> for f in files:
        ...     print(f.name)
    """

    def __init__(
        self,
        base_url: str,
        username: str,
        password: str,
        watch_folder: str,
        timeout: int = 30,
        verify_ssl: bool = True,
    ) -> None:
        """Initialisiert den Nextcloud-Client.

        Args:
            base_url: Basis-URL der Nextcloud Instanz.
            username: Benutzername für die WebDAV-Anmeldung.
            password: App-Passwort (nicht das Login-Passwort!).
            watch_folder: Zu überwachender Ordner (relativ zum WebDAV-Root).
            timeout: HTTP-Timeout in Sekunden (Standard: 30).
            verify_ssl: SSL-Zertifikat prüfen (Standard: True).
                Auf ``False`` setzen bei selbstsignierten Zertifikaten
                im lokalen Netzwerk.
        """
        self.base_url = base_url.rstrip('/')
        self.username = username
        self.password = password
        self.watch_folder = watch_folder if watch_folder.startswith('/') else '/' + watch_folder
        self.timeout = timeout

        # WebDAV-URL zusammensetzen
        webdav_url = f"{self.base_url}/remote.php/dav/files/{self.username}"

        self._client = WebDAVClient({
            'webdav_hostname': webdav_url,
            'webdav_login': username,
            'webdav_password': password,
            'timeout': timeout,
        })

        # SSL-Verifizierung deaktivieren bei selbstsignierten Zertifikaten
        if not verify_ssl:
            self._client.verify = False
            self._client.session.verify = False
            # Nur diese eine Verbindung ohne Zertifikatsprüfung;
            # urllib3-Warnungen werden NICHT mehr global unterdrückt.
            logger.warning("SSL-Zertifikatsprüfung deaktiviert (verify_ssl=False) für %s — "
                           "nur in vertrauenswürdigen Netzwerken verwenden!", base_url)

    def _normalize_path(self, path: str) -> str:
        """Normalisiert einen Pfad für WebDAV-Operationen.

        Stellt sicher, dass der Pfad mit dem watch_folder beginnt und
        korrekte Schrägstriche verwendet.

        Args:
            path: Der zu normalisierende Pfad.

        Returns:
            Der normalisierte Pfad.
        """
        # Entferne führende/doppelte Schrägstriche
        path = path.strip('/')
        if path.startswith(self.watch_folder.strip('/')):
            return '/' + path
        return f"{self.watch_folder.rstrip('/')}/{path}"

    def check_connection(self) -> bool:
        """Prüft, ob die Verbindung zu Nextcloud funktioniert.

        Versucht, den überwachten Ordner aufzulisten.

        Returns:
            ``True`` wenn die Verbindung erfolgreich ist.

        Raises:
            NextcloudError: Bei Verbindungsfehlern.
            NextcloudAuthError: Bei Authentifizierungsfehlern.
        """
        logger.debug(f"Prüfe Verbindung zu Nextcloud (Ordner: {self.watch_folder})...")
        try:
            self._client.list(self.watch_folder)
            logger.info("Verbindung zu Nextcloud erfolgreich hergestellt.")
            return True
        except Exception as e:
            if '401' in str(e) or 'Unauthorized' in str(e):
                raise NextcloudAuthError(
                    f"Authentifizierung bei Nextcloud fehlgeschlagen: {e}\n"
                    f"Bitte Benutzername und App-Passwort prüfen."
                ) from e
            raise NextcloudError(f"Verbindung zu Nextcloud fehlgeschlagen: {e}") from e

    def list_files(self) -> list[NextcloudFile]:
        """Listet alle Dateien im überwachten Ordner auf.

        Gibt nur Dateien zurück, keine Unterordner.

        Returns:
            Liste von :class:`NextcloudFile`-Objekten.

        Raises:
            NextcloudError: Bei Fehlern während des Auflistens.
        """
        try:
            # list() gibt nur Namen zurück, daher holen wir Details einzeln
            entries = self._client.list(self.watch_folder)
            files = []

            for entry in entries:
                # Überspringe den Ordner selbst (kommt mit und ohne trailing slash vor)
                normalized_entry = entry.rstrip('/')
                normalized_folder = self.watch_folder.strip('/')
                if normalized_entry == normalized_folder or normalized_entry == '':
                    continue

                full_path = f"{self.watch_folder.rstrip('/')}/{entry}"
                try:
                    info = self._client.info(full_path)
                    files.append(NextcloudFile(
                        name=entry,
                        path=full_path,
                        size=int(info.get('size', 0)),
                        modified=info.get('modified', ''),
                        is_directory=info.get('isdir', False),
                    ))
                except Exception as e:
                    logger.warning(f"Konnte Info für '{entry}' nicht abrufen: {e}")

            # Nur Dateien, keine Ordner
            return [f for f in files if not f.is_directory]

        except Exception as e:
            raise NextcloudError(f"Fehler beim Auflisten des Ordners '{self.watch_folder}': {e}") from e

    def download_file(self, remote_path: str, local_path: str | None = None) -> bytes:
        """Lädt eine Datei aus Nextcloud herunter.

        Args:
            remote_path: Pfad zur Datei in Nextcloud (relativ zum WebDAV-Root).
            local_path: Optionaler lokaler Pfad zum Speichern. Wenn nicht angegeben,
                werden die Rohdaten als Bytes zurückgegeben.

        Returns:
            Die Dateiinhalte als Bytes.

        Raises:
            NextcloudError: Bei Download-Fehlern.
        """
        path = self._normalize_path(remote_path)
        logger.debug(f"Lade Datei herunter: {path}")

        try:
            if local_path:
                self._client.download_file(path, local_path)
                logger.info(f"Datei heruntergeladen: {path} -> {local_path}")
                return b''  # Leer, da in Datei geschrieben
            else:
                # Direkt in Bytes lesen
                import io
                buffer = io.BytesIO()
                self._client.download(path, buffer)
                data = buffer.getvalue()
                logger.info(f"Datei in Speicher geladen: {path} ({len(data)} Bytes)")
                return data

        except Exception as e:
            raise NextcloudError(f"Fehler beim Herunterladen von '{path}': {e}") from e

    def move_to_trash(self, remote_path: str) -> bool:
        """Verschiebt eine Datei in den Papierkorb (Trashbin) der Nextcloud.

        Dies wird nach einem erfolgreichen Upload zu Paperless ausgeführt.
        In Nextcloud verschiebt ein WebDAV-DELETE auf eine Datei im
        Files-Bereich diese automatisch in den Papierkorb
        (``/remote.php/dav/trashbin/<benutzer>/trash/``), sofern die
        Trashbin-App aktiviert ist — die Datei bleibt dort wiederherstellbar.
        Ein direktes MOVE in die Trashbin wird vom Server abgelehnt (403).

        Args:
            remote_path: Pfad zur Datei in Nextcloud (relativ zum WebDAV-Root).

        Returns:
            ``True`` wenn die Datei erfolgreich in den Papierkorb verschoben wurde.

        Raises:
            NextcloudError: Bei Fehlern während des Verschiebens.
        """
        path = self._normalize_path(remote_path)
        logger.info(f"Verschiebe Datei in den Papierkorb: {path}")

        try:
            self._client.clean(path)
            logger.info(f"Datei erfolgreich in den Papierkorb verschoben: {path}")
            return True

        except Exception as e:
            raise NextcloudError(f"Fehler beim Verschieben in den Papierkorb von '{path}': {e}") from e

    def folder_exists(self, path: str) -> bool:
        """Pr\u00fcft, ob ein Ordner (Pfad relativ zum WebDAV-Root) in Nextcloud existiert.

        Im Gegensatz zu :meth:`file_exists` wird der Pfad direkt gepr\u00fcft
        und nicht auf ``watch_folder`` normiert \u2014 geeignet f\u00fcr die Live-Pr\u00fcfung
        eines vom Benutzer eingegebenen Ordners.

        Args:
            path: Ordnerpfad relativ zum WebDAV-Root des Benutzers (z.B. ``/Paperless-Uploads``).

        Returns:
            ``True`` wenn der Ordner existiert, ``False`` wenn nicht.

        Raises:
            NextcloudAuthError: Bei 401/Unauthorized (falsche Zugangsdaten).
            NextcloudError: Bei Verbindungsfehlern oder anderen Serverfehlern.
        """
        path = path if path.startswith('/') else '/' + path
        try:
            return bool(self._client.check(path))
        except Exception as e:
            if '401' in str(e) or 'Unauthorized' in str(e):
                raise NextcloudAuthError(
                    f"Authentifizierung bei Nextcloud fehlgeschlagen: {e}"
                ) from e
            raise NextcloudError(f"Fehler beim Pr\u00fcfen des Ordners '{path}': {e}") from e

    def create_folder(self, path: str) -> bool:
        """Legt einen Ordner in Nextcloud an (rekursiv, inkl. Elternordner).

        Args:
            path: Ordnerpfad relativ zum WebDAV-Root (z.B. ``/Paperless-Uploads/2025``).

        Returns:
            ``True`` wenn der Ordner danach existiert (angelegt oder bereits vorhanden).

        Raises:
            NextcloudAuthError: Bei 401/Unauthorized.
            NextcloudError: Bei anderen Fehlern (z.B. 403 ohne Schreibrecht).
        """
        path = path if path.startswith('/') else '/' + path
        try:
            self._client.mkdir(path, recursive=True)
            logger.info(f"Ordner in Nextcloud angelegt: {path}")
            return self.folder_exists(path)
        except Exception as e:
            if '401' in str(e) or 'Unauthorized' in str(e):
                raise NextcloudAuthError(
                    f"Authentifizierung bei Nextcloud fehlgeschlagen: {e}"
                ) from e
            raise NextcloudError(f"Fehler beim Anlegen des Ordners '{path}': {e}") from e

    def file_exists(self, remote_path: str) -> bool:
        """Prüft, ob eine Datei in Nextcloud existiert.

        Args:
            remote_path: Pfad zur Datei in Nextcloud.

        Returns:
            ``True`` wenn die Datei existiert.
        """
        path = self._normalize_path(remote_path)
        try:
            return self._client.check(path)
        except Exception:
            return False

    def close(self) -> None:
        """Schließt die HTTP-Session des WebDAV-Clients und gibt Ressourcen frei."""
        try:
            self._client.session.close()
        except Exception:
            pass

    def get_file_info(self, remote_path: str) -> dict[str, Any] | None:
        """Ruft Metadaten einer Datei ab.

        Args:
            remote_path: Pfad zur Datei in Nextcloud.

        Returns:
            Dictionary mit Dateiinformationen oder ``None`` wenn nicht gefunden.
        """
        path = self._normalize_path(remote_path)
        try:
            return self._client.info(path)
        except Exception:
            return None
