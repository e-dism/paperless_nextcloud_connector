"""
Synchronisationsmodul für den paperless-nextcloud-connector.

Orchestriert den gesamten Workflow:
1. Überwachung des Nextcloud-Ordners auf neue Dateien
2. Herunterladen neuer Dateien aus Nextcloud
3. Hochladen der Dateien zu Paperless-ngx
4. Verschieben der Dateien in den Papierkorb (Trashbin) der Nextcloud nach erfolgreichem Upload

Der SyncManager koordiniert PaperlessClient und NextcloudClient
und behandelt Fehler sowie Wiederholungsversuche.
"""

from __future__ import annotations

import logging
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .config import AppConfig, SyncConfig
from .nextcloud_client import NextcloudClient, NextcloudError, NextcloudFile
from .paperless_client import PaperlessClient, PaperlessDocument, PaperlessError

logger = logging.getLogger(__name__)


@dataclass
class SyncResult:
    """Ergebnis einer Synchronisations-Iteration.

    Attributes:
        processed: Anzahl der verarbeiteten Dateien.
        uploaded: Anzahl der erfolgreich hochgeladenen Dateien.
        moved_to_trash: Anzahl der erfolgreich in den Papierkorb verschobenen Dateien (in Nextcloud).
        skipped: Anzahl der übersprungenen Dateien (z.B. falsche Endung).
        failed: Anzahl der fehlgeschlagenen Dateien.
        errors: Liste der aufgetretenen Fehlermeldungen.
    """

    processed: int = 0
    uploaded: int = 0
    moved_to_trash: int = 0
    skipped: int = 0
    failed: int = 0
    errors: list[str] = field(default_factory=list)

    def add_error(self, file_name: str, error: str) -> None:
        """Fügt einen Fehler zur Ergebnisliste hinzu.

        Args:
            file_name: Name der betroffenen Datei.
            error: Fehlerbeschreibung.
        """
        self.failed += 1
        self.errors.append(f"{file_name}: {error}")
        logger.error(f"Fehler bei '{file_name}': {error}")


class SyncManager:
    """Verwaltet die Synchronisation zwischen Nextcloud und Paperless.

    Der SyncManager ist die zentrale Komponente, die den gesamten
    Arbeitsablauf steuert. Er kann entweder einmalig (``sync_once``)
    oder kontinuierlich (``run``) ausgeführt werden.

    Attributes:
        config: Die Anwendungskonfiguration.
        paperless: Client für die Paperless-ngx API.
        nextcloud: Client für die Nextcloud WebDAV API.

    Example:
        >>> config = load_config("config.yaml")
        >>> sync = SyncManager(config)
        >>> sync.connect()  # Verbindung zu beiden Systemen prüfen
        >>> result = sync.sync_once()  # Einmalige Synchronisation
        >>> print(f"Hochgeladen: {result.uploaded}")
        >>> sync.close()
    """

    def __init__(self, config: AppConfig) -> None:
        """Initialisiert den SyncManager.

        Args:
            config: Die vollständig validierte Anwendungskonfiguration.
        """
        self.config = config
        self.paperless = PaperlessClient(
            base_url=config.paperless.base_url,
            token=config.paperless.token,
            timeout=config.paperless.timeout,
        )
        self.nextcloud = NextcloudClient(
            base_url=config.nextcloud.base_url,
            username=config.nextcloud.username,
            password=config.nextcloud.password,
            watch_folder=config.nextcloud.watch_folder,
            timeout=config.nextcloud.timeout,
            verify_ssl=config.nextcloud.verify_ssl,
        )
        self._running = False

    def connect(self) -> None:
        """Stellt Verbindungen zu beiden Systemen her und prüft sie.

        Raises:
            PaperlessError: Bei Paperless-Verbindungsfehlern.
            NextcloudError: Bei Nextcloud-Verbindungsfehlern.
        """
        logger.info("=== Verbindungstest ===")
        self.paperless.check_connection()
        self.nextcloud.check_connection()
        logger.info("=== Beide Verbindungen erfolgreich ===")

    def close(self) -> None:
        """Beendet alle Verbindungen und gibt Ressourcen frei."""
        self.paperless.close()
        self.nextcloud.close()
        logger.debug("SyncManager geschlossen.")

    def _is_allowed_file(self, file_name: str) -> bool:
        """Prüft, ob eine Datei aufgrund ihrer Endung verarbeitet werden soll.

        Args:
            file_name: Name der Datei.

        Returns:
            ``True`` wenn die Datei verarbeitet werden soll.
        """
        allowed = self.config.sync.allowed_extensions
        if not allowed:
            return True
        return any(file_name.lower().endswith(ext.lower()) for ext in allowed)

    def _sync_file(self, nc_file: NextcloudFile) -> bool:
        """Synchronisiert eine einzelne Datei von Nextcloud zu Paperless.

        Führt den vollständigen Workflow für eine Datei aus:
        1. Herunterladen aus Nextcloud (in temporäre Datei)
        2. Hochladen zu Paperless
        3. Verschieben in den Papierkorb der Nextcloud (bei Erfolg)

        Args:
            nc_file: Die zu synchronisierende Nextcloud-Datei.

        Returns:
            ``True`` wenn die Synchronisation erfolgreich war.
        """
        logger.info(f"--- Verarbeite Datei: {nc_file.name} ({nc_file.size} Bytes) ---")

        # Schritt 1: Datei aus Nextcloud herunterladen
        with tempfile.NamedTemporaryFile(
            suffix=Path(nc_file.name).suffix,
            delete=False,
        ) as tmp:
            tmp_path = Path(tmp.name)

        try:
            logger.debug(f"Lade '{nc_file.name}' von Nextcloud herunter...")
            self.nextcloud.download_file(nc_file.path, str(tmp_path))

            # Schritt 2: Zu Paperless hochladen
            logger.debug(f"Lade '{nc_file.name}' zu Paperless hoch...")
            paperless_doc = self.paperless.upload_document(
                file_path=tmp_path,
                title=Path(nc_file.name).stem,
                tags=self.config.sync.upload_tags or ["Nextcloud-Sync"],
            )
            logger.info(
                f"Erfolgreich zu Paperless hochgeladen: "
                f"'{nc_file.name}' -> Dokument-ID {paperless_doc.id}"
            )

            # Schritt 3: In den Papierkorb der Nextcloud verschieben (bei Erfolg)
            if self.config.sync.move_to_trash_after_upload:
                logger.debug(f"Verschiebe '{nc_file.name}' in den Papierkorb...")
                self.nextcloud.move_to_trash(nc_file.path)
                logger.info(f"'{nc_file.name}' erfolgreich in den Papierkorb verschoben.")

            return True

        except PaperlessError as e:
            logger.error(f"Paperless-Fehler bei '{nc_file.name}': {e}")
            raise
        except NextcloudError as e:
            logger.error(f"Nextcloud-Fehler bei '{nc_file.name}': {e}")
            raise
        except Exception as e:
            logger.error(f"Unerwarteter Fehler bei '{nc_file.name}': {e}")
            raise
        finally:
            # Temporäre Datei immer löschen
            if tmp_path.exists():
                tmp_path.unlink()
                logger.debug(f"Temporäre Datei gelöscht: {tmp_path}")

    def sync_once(self) -> SyncResult:
        """Führt eine einmalige Synchronisation durch.

        Listet alle Dateien im überwachten Nextcloud-Ordner auf und
        verarbeitet jede Datei einzeln. Die Verarbeitung ist fehlertolerant:
        Fehler bei einer Datei brechen die Verarbeitung anderer Dateien nicht ab.

        Returns:
            Ein :class:`SyncResult` mit Statistiken zur Synchronisation.

        Raises:
            NextcloudError: Bei Fehlern beim Auflisten des Ordners.
        """
        result = SyncResult()
        logger.info("=== Starte einmalige Synchronisation ===")

        # Alle Dateien im überwachten Ordner auflisten
        try:
            files = self.nextcloud.list_files()
        except NextcloudError as e:
            logger.error(f"Konnte Dateien nicht auflisten: {e}")
            result.add_error("<list>", str(e))
            return result

        logger.info(f"Gefundene Dateien im Ordner '{self.config.nextcloud.watch_folder}': {len(files)}")

        for nc_file in files:
            result.processed += 1

            # Prüfe Dateierweiterung
            if not self._is_allowed_file(nc_file.name):
                logger.info(f"Überspringe '{nc_file.name}': Dateityp nicht erlaubt.")
                result.skipped += 1
                continue

            # Synchronisiere die Datei
            try:
                success = self._sync_file(nc_file)
                if success:
                    result.uploaded += 1
                    if self.config.sync.move_to_trash_after_upload:
                        result.moved_to_trash += 1
            except (PaperlessError, NextcloudError) as e:
                result.add_error(nc_file.name, str(e))
            except Exception as e:
                result.add_error(nc_file.name, f"Unerwarteter Fehler: {e}")

        logger.info(
            f"=== Synchronisation abgeschlossen: "
            f"{result.uploaded} hochgeladen, {result.moved_to_trash} in den Papierkorb verschoben, "
            f"{result.skipped} übersprungen, {result.failed} fehlgeschlagen ==="
        )

        return result

    def run(self, stop_event: Any = None) -> None:
        """Startet die kontinuierliche Überwachung und Synchronisation.

        Führt in regelmäßigen Abständen (konfiguriert über ``poll_interval``)
        eine Synchronisation durch. Läuft unbegrenzt, bis ``stop()`` aufgerufen
        oder ein Stop-Event ausgelöst wird.

        Args:
            stop_event: Optionales Event zum Beenden (z.B. ``threading.Event``).
        """
        self._running = True
        poll_interval = self.config.sync.poll_interval

        logger.info(
            f"=== Starte kontinuierliche Überwachung ===\n"
            f"Ordner: {self.config.nextcloud.watch_folder}\n"
            f"Intervall: {poll_interval} Sekunden\n"
            f"Drücke Strg+C zum Beenden."
        )

        try:
            while self._running:
                if stop_event and stop_event.is_set():
                    logger.info("Stop-Event empfangen, beende Überwachung.")
                    break

                try:
                    self.sync_once()
                except Exception as e:
                    logger.error(f"Fehler während der Synchronisation: {e}")

                # Warte bis zum nächsten Intervall
                logger.debug(f"Warte {poll_interval} Sekunden bis zur nächsten Prüfung...")
                for _ in range(poll_interval):
                    if stop_event and stop_event.is_set():
                        break
                    if not self._running:
                        break
                    time.sleep(1)

        except KeyboardInterrupt:
            logger.info("Unterbrechung durch Benutzer (Strg+C).")
        finally:
            self._running = False
            logger.info("Überwachung beendet.")

    def stop(self) -> None:
        """Stoppt die kontinuierliche Überwachung.

        Signalisiert der ``run()``-Methode, nach der aktuellen Iteration
        zu stoppen.
        """
        logger.info("Stoppe Überwachung...")
        self._running = False
