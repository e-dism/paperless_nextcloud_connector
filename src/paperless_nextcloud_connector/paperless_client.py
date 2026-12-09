"""
Paperless-ngx API Client.

Stellt eine Verbindung zur Paperless-ngx REST API her und bietet Methoden
zum Hochladen von Dokumenten, Abrufen von Dokumenten und Verwalten von Tags.

Die API-Dokumentation von Paperless-ngx findest du unter:
https://docs.paperless-ngx.com/api/
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests

logger = logging.getLogger(__name__)


class PaperlessError(Exception):
    """Fehler bei der Kommunikation mit Paperless-ngx.

    Wird bei HTTP-Fehlern, Verbindungsproblemen oder ungültigen Antworten ausgelöst.
    """

    pass


class PaperlessAuthError(PaperlessError):
    """Authentifizierungsfehler bei Paperless-ngx.

    Wird ausgelöst, wenn das API-Token ungültig oder abgelaufen ist.
    """

    pass


@dataclass
class PaperlessDocument:
    """Repräsentation eines Dokuments in Paperless-ngx.

    Attributes:
        id: Eindeutige Dokument-ID in Paperless.
        title: Titel des Dokuments.
        original_file_name: Originaler Dateiname.
        created: Erstellungsdatum des Dokuments.
        tags: Liste der Tag-IDs.
        correspondent: ID des Korrespondenten (Absender/Empfänger).
        document_type: ID des Dokumenttyps.
    """

    id: int
    title: str
    original_file_name: str
    created: str
    tags: list[int]
    correspondent: int | None = None
    document_type: int | None = None


class PaperlessClient:
    """Client für die Paperless-ngx REST API.

    Verwaltet die HTTP-Verbindung zu Paperless-ngx und kapselt alle
    API-Aufrufe in einfach zu verwendende Methoden.

    Attributes:
        base_url: Basis-URL der Paperless-ngx Instanz.
        token: API-Token für die Authentifizierung.
        timeout: HTTP-Timeout in Sekunden.
        session: Gemeinsame requests-Session für Connection-Pooling.

    Example:
        >>> client = PaperlessClient(
        ...     base_url="https://paperless.example.com",
        ...     token="mein-api-token",
        ... )
        >>> doc = client.upload_document("/pfad/zu/rechnung.pdf")
        >>> print(f"Dokument hochgeladen mit ID: {doc.id}")
    """

    def __init__(self, base_url: str, token: str, timeout: int = 30) -> None:
        """Initialisiert den Paperless-Client.

        Args:
            base_url: Basis-URL der Paperless-ngx Instanz.
            token: API-Token für die Authentifizierung.
            timeout: HTTP-Timeout in Sekunden (Standard: 30).
        """
        self.base_url = base_url.rstrip('/')
        self.token = token
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({
            'Authorization': f'Token {self.token}',
            'Accept': 'application/json',
        })

    def _request(
        self,
        method: str,
        endpoint: str,
        **kwargs: Any,
    ) -> requests.Response:
        """Führt eine HTTP-Anfrage an die Paperless-API aus.

        Diese interne Methode kapselt die Fehlerbehandlung für alle API-Aufrufe.

        Args:
            method: HTTP-Methode (GET, POST, etc.).
            endpoint: API-Endpunkt (relativ zur base_url).
            **kwargs: Zusätzliche Argumente für requests.

        Returns:
            Die HTTP-Response.

        Raises:
            PaperlessAuthError: Bei 401/403 (ungültiges Token).
            PaperlessError: Bei anderen HTTP-Fehlern oder Verbindungsproblemen.
        """
        url = f"{self.base_url}/api/{endpoint.lstrip('/')}"
        kwargs.setdefault('timeout', self.timeout)

        try:
            response = self.session.request(method, url, **kwargs)
        except requests.ConnectionError as e:
            raise PaperlessError(f"Verbindung zu Paperless fehlgeschlagen: {e}") from e
        except requests.Timeout as e:
            raise PaperlessError(f"Zeitüberschreitung bei Paperless-Anfrage: {e}") from e

        if response.status_code in (401, 403):
            raise PaperlessAuthError(
                f"Authentifizierung bei Paperless fehlgeschlagen (HTTP {response.status_code}). "
                f"Bitte API-Token prüfen."
            )

        if response.status_code >= 400:
            raise PaperlessError(
                f"Paperless-API Fehler (HTTP {response.status_code}): {response.text[:500]}"
            )

        return response

    def check_connection(self) -> bool:
        """Prüft, ob die Verbindung zu Paperless-ngx funktioniert.

        Führt einen einfachen API-Aufruf aus, um die Erreichbarkeit
        und die Gültigkeit des Tokens zu überprüfen.

        Returns:
            ``True`` wenn die Verbindung erfolgreich ist.

        Raises:
            PaperlessError: Bei Verbindungsfehlern.
            PaperlessAuthError: Bei Authentifizierungsfehlern.
        """
        logger.debug("Prüfe Verbindung zu Paperless-ngx...")
        response = self._request('GET', 'documents/', params={'page_size': 1})
        logger.info("Verbindung zu Paperless-ngx erfolgreich hergestellt.")
        return response.status_code == 200

    def upload_document(
        self,
        file_path: str | Path,
        title: str | None = None,
        tags: list[str] | None = None,
        correspondent: str | None = None,
        document_type: str | None = None,
    ) -> PaperlessDocument:
        """Lädt ein Dokument zu Paperless-ngx hoch.

        Verwendet den Document-Upload-Endpunkt von Paperless-ngx.
        Das Dokument wird asynchron verarbeitet (OCR, Tagging, etc.).

        Args:
            file_path: Pfad zur lokalen Datei, die hochgeladen werden soll.
            title: Optionaler Titel für das Dokument. Wenn nicht angegeben,
                wird der Dateiname verwendet.
            tags: Optionale Liste von Tag-Namen, die dem Dokument zugewiesen werden.
            correspondent: Optionaler Name des Korrespondenten (Absender/Empfänger).
            document_type: Optionaler Name des Dokumenttyps.

        Returns:
            Ein :class:`PaperlessDocument` mit den Details des hochgeladenen Dokuments.

        Raises:
            PaperlessError: Bei Upload-Fehlern.
            FileNotFoundError: Wenn die Datei nicht existiert.

        Example:
            >>> client = PaperlessClient("https://paperless.example.com", "token")
            >>> doc = client.upload_document(
            ...     "/tmp/rechnung.pdf",
            ...     title="Rechnung Müller GmbH",
            ...     tags=["Rechnung", "2024"],
            ... )
            >>> print(doc.id)
            42
        """
        file_path = Path(file_path)
        if not file_path.exists():
            raise FileNotFoundError(f"Datei nicht gefunden: {file_path}")

        logger.info(f"Lade Dokument hoch: {file_path.name}")

        # Tag-IDs ermitteln (Tags werden bei Bedarf erstellt)
        tag_ids = []
        if tags:
            tag_ids = [self._get_or_create_tag(tag_name) for tag_name in tags]

        # Korrespondent-ID ermitteln
        correspondent_id = None
        if correspondent:
            correspondent_id = self._get_or_create_correspondent(correspondent)

        # Dokumenttyp-ID ermitteln
        document_type_id = None
        if document_type:
            document_type_id = self._get_or_create_document_type(document_type)

        # Datei hochladen
        with open(file_path, 'rb') as f:
            files = {
                'document': (file_path.name, f, self._get_mime_type(file_path)),
            }
            # Erstellungsdatum als ISO-8601 formatieren (Paperless erwartet dieses Format)
            from datetime import datetime, timezone
            created_dt = datetime.fromtimestamp(file_path.stat().st_mtime, tz=timezone.utc)
            data = {
                'title': title or file_path.stem,
                'created': created_dt.strftime('%Y-%m-%dT%H:%M:%S%z'),
            }
            if tag_ids:
                data['tags'] = ','.join(str(t) for t in tag_ids)
            if correspondent_id:
                data['correspondent'] = str(correspondent_id)
            if document_type_id:
                data['document_type'] = str(document_type_id)

            response = self._request('POST', 'documents/post_document/', files=files, data=data)

        # Paperless gibt eine Task-UUID als plain string zurück (JSON-encoded string)
        result = response.json()
        task_id = result if isinstance(result, str) else result.get('task_id', 'N/A')
        logger.info(f"Dokument erfolgreich hochgeladen: {file_path.name} (Task-ID: {task_id})")

        return PaperlessDocument(
            id=0,  # Wird asynchron verarbeitet, ID erst nach Abschluss verfügbar
            title=data['title'],
            original_file_name=file_path.name,
            created=data['created'],
            tags=tag_ids,
            correspondent=correspondent_id,
            document_type=document_type_id,
        )

    def _get_mime_type(self, file_path: Path) -> str:
        """Ermittelt den MIME-Typ anhand der Dateiendung.

        Args:
            file_path: Pfad zur Datei.

        Returns:
            Der MIME-Typ als String.
        """
        mime_types = {
            '.pdf': 'application/pdf',
            '.png': 'image/png',
            '.jpg': 'image/jpeg',
            '.jpeg': 'image/jpeg',
            '.tiff': 'image/tiff',
            '.tif': 'image/tiff',
        }
        return mime_types.get(file_path.suffix.lower(), 'application/octet-stream')

    def _get_or_create_tag(self, name: str) -> int:
        """Ermittelt die ID eines Tags oder erstellt ihn, falls nicht vorhanden.

        Args:
            name: Name des Tags.

        Returns:
            Die ID des Tags.
        """
        # Suche nach existierendem Tag
        response = self._request('GET', 'tags/', params={'name__iexact': name})
        results = response.json().get('results', [])
        if results:
            return results[0]['id']

        # Tag erstellen
        response = self._request('POST', 'tags/', json={'name': name})
        tag_id = response.json()['id']
        logger.debug(f"Tag erstellt: '{name}' (ID: {tag_id})")
        return tag_id

    def _get_or_create_correspondent(self, name: str) -> int:
        """Ermittelt die ID eines Korrespondenten oder erstellt ihn.

        Args:
            name: Name des Korrespondenten.

        Returns:
            Die ID des Korrespondenten.
        """
        response = self._request('GET', 'correspondents/', params={'name__iexact': name})
        results = response.json().get('results', [])
        if results:
            return results[0]['id']

        response = self._request('POST', 'correspondents/', json={'name': name})
        return response.json()['id']

    def _get_or_create_document_type(self, name: str) -> int:
        """Ermittelt die ID eines Dokumenttyps oder erstellt ihn.

        Args:
            name: Name des Dokumenttyps.

        Returns:
            Die ID des Dokumenttyps.
        """
        response = self._request('GET', 'document_types/', params={'name__iexact': name})
        results = response.json().get('results', [])
        if results:
            return results[0]['id']

        response = self._request('POST', 'document_types/', json={'name': name})
        return response.json()['id']

    def get_document(self, document_id: int) -> PaperlessDocument | None:
        """Ruft ein Dokument anhand seiner ID ab.

        Args:
            document_id: Die ID des Dokuments.

        Returns:
            Ein :class:`PaperlessDocument` oder ``None`` wenn nicht gefunden.
        """
        try:
            response = self._request('GET', f'documents/{document_id}/')
            data = response.json()
            return PaperlessDocument(
                id=data['id'],
                title=data['title'],
                original_file_name=data.get('original_file_name', ''),
                created=data.get('created', ''),
                tags=data.get('tags', []),
                correspondent=data.get('correspondent'),
                document_type=data.get('document_type'),
            )
        except PaperlessError:
            return None

    def close(self) -> None:
        """Schließt die HTTP-Session und gibt Ressourcen frei."""
        self.session.close()
