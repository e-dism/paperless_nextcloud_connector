"""
Konfigurationsmodul für den paperless-nextcloud-connector.

Lädt und validiert die YAML-Konfiguration für Paperless-ngx und Nextcloud.
Unterstützt Umgebungsvariablen für sensible Daten wie API-Tokens und Passwörter.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


class ConfigError(Exception):
    """Fehler bei der Konfiguration.

    Wird ausgelöst, wenn die Konfiguration ungültig oder unvollständig ist.
    """

    pass


@dataclass
class PaperlessConfig:
    """Konfiguration für die Paperless-ngx Verbindung.

    Attributes:
        base_url: Basis-URL der Paperless-ngx Instanz (z.B. ``https://paperless.example.com``).
        token: API-Token für die Authentifizierung bei Paperless-ngx. Leer = kein globales Token
            (Zugangsdaten liegen dann pro Connector in der Datenbank, siehe CLI ``connector add``).
        timeout: HTTP-Timeout in Sekunden (Standard: 30).
    """

    base_url: str
    token: str = ""
    timeout: int = 30


@dataclass
class NextcloudConfig:
    """Konfiguration für die Nextcloud Verbindung.

    Attributes:
        base_url: Basis-URL der Nextcloud Instanz (z.B. ``https://cloud.example.com``).
        username: Benutzername für die WebDAV-Anmeldung. Leer = keine globalen Zugangsdaten
            (dann pro Connector in der Datenbank, siehe CLI ``connector add``).
        password: App-Passwort (zu erstellen unter Nextcloud → Einstellungen → Sicherheit).
            Leer = kein globales Passwort (dann pro Connector in der Datenbank).
        watch_folder: Zu überwachender Ordner in Nextcloud (relativ zum WebDAV-Root).
        timeout: HTTP-Timeout in Sekunden (Standard: 30).
        verify_ssl: SSL-Zertifikat prüfen (Standard: True). Bei selbstsignierten
            Zertifikaten im lokalen Netzwerk auf ``False`` setzen.
    """

    base_url: str
    username: str = ""
    password: str = ""
    watch_folder: str = "/"
    timeout: int = 30
    verify_ssl: bool = True


@dataclass
class SyncConfig:
    """Konfiguration für die Synchronisation.

    Attributes:
        poll_interval: Intervall in Sekunden zwischen Ordner-Prüfungen (Standard: 10).
        move_to_trash_after_upload: Datei nach erfolgreichem Upload in den Papierkorb (Trashbin) der Nextcloud verschieben (Standard: True).
        allowed_extensions: Liste der erlaubten Dateierweiterungen (z.B. ``['.pdf', '.png']``).
        create_tags: Automatisch Tags in Paperless erstellen (Standard: True).
        upload_tags: Tag-Namen, die jedem hochgeladenen Dokument zugewiesen werden
            (Standard: ``['Nextcloud-Sync']``). Leer = keine Tags.
    """

    poll_interval: int = 10
    move_to_trash_after_upload: bool = True
    allowed_extensions: list[str] = field(default_factory=lambda: ['.pdf', '.png', '.jpg', '.jpeg', '.tiff'])
    create_tags: bool = True
    upload_tags: list[str] = field(default_factory=lambda: ['Nextcloud-Sync'])


@dataclass
class LoggingConfig:
    """Konfiguration für das Logging.

    Attributes:
        level: Log-Level (``DEBUG``, ``INFO``, ``WARNING``, ``ERROR``).
        file: Pfad zur Log-Datei (leer = nur Konsolenausgabe).
    """

    level: str = "INFO"
    file: str = ""


UPDATE_ACTIONS = ('restart', 'notify')
UPDATE_ACTION_DEFAULT = 'restart'


@dataclass
class UpdateConfig:
    """Konfiguration f\u00fcr das automatische Update (GitHub main, LXC-Container).

    Attributes:
        enabled: Auto-Update aktiv (Standard: True = t\u00e4gliche Pr\u00fcfung).
        interval: Pr\u00fcfintervall als String mit Einheit: ``30m`` (Minuten),
            ``12h`` (Stunden) oder ``1d`` (Tage). Standard: ``1d``.
        on_update: Verhalten nach einem Update: ``restart`` (Services automatisch
            neu starten und Admins per Popup informieren) oder ``notify`` (nur
            Popup in der WebApp, kein automatischer Restart). Standard: ``restart``.
    """

    enabled: bool = True
    interval: str = "1d"
    on_update: str = UPDATE_ACTION_DEFAULT

    def __post_init__(self) -> None:
        if self.on_update not in UPDATE_ACTIONS:
            self.on_update = UPDATE_ACTION_DEFAULT

    @property
    def interval_seconds(self) -> int:
        """Intervall in Sekunden (ung\u00fclltige Angaben fallen auf 1 Tag zur\u00fcck)."""
        return parse_update_interval(self.interval)


def parse_update_interval(value: str) -> int:
    """Parst ein Intervall wie ``30m``, ``12h`` oder ``1d`` in Sekunden.

    Args:
        value: Intervall-String mit Einheit (m = Minuten, h = Stunden, d = Tage).

    Returns:
        Intervall in Sekunden; bei ung\u00fclltiger Angabe 86400 (1 Tag).
    """
    import re
    m = re.match(r'^\s*(\d+)\s*([mhd])\s*$', str(value or '').lower())
    if not m:
        return 86400
    amount = int(m.group(1))
    unit = m.group(2)
    if unit == 'm':
        return amount * 60
    if unit == 'h':
        return amount * 3600
    return amount * 86400


@dataclass
class WebappConfig:
    """Konfiguration f\u00fcr die WebApp (Befehl ``serve``).

    Attributes:
        allowed_ips: Optionale Allowlist von IP-Adressen/Netzwerken (CIDR),
            die auf die WebApp zugreifen d\u00fcrfen. Leer = keine Einschr\u00e4nkung.
            Beispiel: ``['127.0.0.1', '192.168.1.0/24']``.
        lock_base_urls: Wenn ``True``, sind die Basis-URLs von Paperless und
            Nextcloud systemweit vorgegeben (``paperless.base_url`` /
            ``nextcloud.base_url``) und im Connector-Formular schreibgesch\u00fctzt.
        paperless_base_url: Systemweite Paperless-Basis-URL (nur relevant bei lock_base_urls).
        nextcloud_base_url: Systemweite Nextcloud-Basis-URL (nur relevant bei lock_base_urls).
        tls_enabled: WebApp \u00fcber HTTPS ausliefern (Zertifikat/Schl\u00fcssel siehe tls_cert/tls_key).
        tls_cert: Pfad zum TLS-Zertifikat (PEM) f\u00fcr die WebApp.
        tls_key: Pfad zum TLS-Private-Key (PEM) f\u00fcr die WebApp.
        block_private_urls: Wenn ``True``, werden Ziel-URLs in privaten/loopback-Netzwerken
            bei Connector-Tests und Live-Pr\u00fcfungen abgelehnt (SSRF-Schutz).
    """

    allowed_ips: list[str] = field(default_factory=list)
    lock_base_urls: bool = False
    paperless_base_url: str = ""
    nextcloud_base_url: str = ""
    nextcloud_verify_ssl: bool = True
    sync_poll_interval: int = 10
    tls_enabled: bool = False
    tls_cert: str = ""
    tls_key: str = ""
    block_private_urls: bool = False
    update_enabled: bool = True
    update_interval: str = "1d"
    update_on_update: str = "restart"


@dataclass
class AppConfig:
    """Gesamtkonfiguration der Anwendung.

    Attributes:
        paperless: Paperless-Verbindungskonfiguration.
        nextcloud: Nextcloud-Verbindungskonfiguration.
        sync: Synchronisations-Einstellungen.
        logging: Logging-Einstellungen.
    """

    paperless: PaperlessConfig
    nextcloud: NextcloudConfig
    sync: SyncConfig = field(default_factory=SyncConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)
    update: UpdateConfig = field(default_factory=UpdateConfig)


def _expand_env_vars(value: str) -> str:
    """Ersetzt Umgebungsvariablen in einem String.

    Unterstützt nur die Syntax ``${VAR_NAME}`` (mit geschweiften Klammern).
    Nacktes ``$VAR`` wird nicht interpretiert, damit Werte, die zufällig
    mit ``$`` beginnen (z.B. Tokens), nicht fälschlich als Variable erkannt werden.

    Args:
        value: Der String, in dem Umgebungsvariablen ersetzt werden sollen.

    Returns:
        Der String mit ersetzten Umgebungsvariablen.

    Raises:
        ConfigError: Wenn eine referenzierte Umgebungsvariable nicht gesetzt ist.
    """
    if not isinstance(value, str):
        return value

    # Nur ${VAR} mit Klammern — nicht nacktes $VAR
    import re
    result = value
    for match in re.finditer(r'\$\{(\w+)\}', value):
        var_name = match.group(1)
        env_value = os.environ.get(var_name)
        if env_value is None:
            raise ConfigError(
                f"Umgebungsvariable '{var_name}' ist nicht gesetzt, "
                f"aber in der Konfiguration referenziert."
            )
        result = result.replace(match.group(0), env_value)

    return result


def _validate_paperless_config(data: dict[str, Any]) -> PaperlessConfig:
    """Validiert und erstellt die Paperless-Konfiguration.

    Args:
        data: Rohe Konfigurationsdaten aus der YAML-Datei.

    Returns:
        Validierte PaperlessConfig.

    Raises:
        ConfigError: Bei fehlenden oder ungültigen Werten.
    """
    if 'base_url' not in data:
        raise ConfigError("Paperless-Konfiguration fehlt Pflichtfeld: 'base_url'")

    return PaperlessConfig(
        base_url=_expand_env_vars(data['base_url'].rstrip('/')),
        token=_expand_env_vars(str(data.get('token', ''))),
        timeout=int(data.get('timeout', 30)),
    )


def _validate_nextcloud_config(data: dict[str, Any]) -> NextcloudConfig:
    """Validiert und erstellt die Nextcloud-Konfiguration.

    Args:
        data: Rohe Konfigurationsdaten aus der YAML-Datei.

    Returns:
        Validierte NextcloudConfig.

    Raises:
        ConfigError: Bei fehlenden oder ungültigen Werten.
    """
    if 'base_url' not in data:
        raise ConfigError("Nextcloud-Konfiguration fehlt Pflichtfeld: 'base_url'")

    # Stelle sicher, dass watch_folder mit / beginnt
    watch_folder = str(data.get('watch_folder', '/'))
    if not watch_folder.startswith('/'):
        watch_folder = '/' + watch_folder

    return NextcloudConfig(
        base_url=_expand_env_vars(data['base_url'].rstrip('/')),
        username=_expand_env_vars(str(data.get('username', ''))),
        password=_expand_env_vars(str(data.get('password', ''))),
        watch_folder=watch_folder,
        timeout=int(data.get('timeout', 30)),
        verify_ssl=bool(data.get('verify_ssl', True)),
    )


def _validate_sync_config(data: dict[str, Any]) -> SyncConfig:
    """Validiert und erstellt die Sync-Konfiguration.

    Args:
        data: Rohe Konfigurationsdaten aus der YAML-Datei.

    Returns:
        Validierte SyncConfig.
    """
    return SyncConfig(
        poll_interval=int(data.get('poll_interval', 10)),
        move_to_trash_after_upload=bool(data.get('move_to_trash_after_upload', True)),
        allowed_extensions=list(data.get('allowed_extensions', ['.pdf', '.png', '.jpg', '.jpeg', '.tiff'])),
        create_tags=bool(data.get('create_tags', True)),
        upload_tags=[str(t) for t in data.get('upload_tags', ['Nextcloud-Sync'])],
    )


def _validate_logging_config(data: dict[str, Any]) -> LoggingConfig:
    """Validiert und erstellt die Logging-Konfiguration.

    Args:
        data: Rohe Konfigurationsdaten aus der YAML-Datei.

    Returns:
        Validierte LoggingConfig.
    """
    valid_levels = ['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL']
    level = str(data.get('level', 'INFO')).upper()
    if level not in valid_levels:
        raise ConfigError(f"Ungültiges Log-Level: '{level}'. Erlaubt: {', '.join(valid_levels)}")

    return LoggingConfig(
        level=level,
        file=str(data.get('file', '')),
    )


def load_config(path: str | Path | None = None) -> AppConfig:
    """Lädt die Konfiguration aus einer YAML-Datei.

    Sucht standardmäßig nach ``config.yaml`` im aktuellen Verzeichnis.
    Umgebungsvariablen in der Konfiguration werden automatisch aufgelöst.

    Args:
        path: Pfad zur Konfigurationsdatei. Wenn ``None``, wird nach
            ``config.yaml`` im aktuellen Verzeichnis gesucht.

    Returns:
        Vollständig validierte AppConfig.

    Raises:
        ConfigError: Bei fehlender Datei, ungültigem YAML oder fehlenden Pflichtfeldern.

    Example:
        >>> config = load_config("config.yaml")
        >>> print(config.paperless.base_url)
        https://paperless.example.com
    """
    if path is None:
        path = Path("config.yaml")
    else:
        path = Path(path)

    if not path.exists():
        raise ConfigError(
            f"Konfigurationsdatei nicht gefunden: {path}\n"
            f"Bitte erstelle eine config.yaml oder gib einen Pfad mit --config an."
        )

    try:
        with open(path, 'r', encoding='utf-8') as f:
            raw_config = yaml.safe_load(f)
    except yaml.YAMLError as e:
        raise ConfigError(f"Fehler beim Parsen der YAML-Datei: {e}") from e

    if not isinstance(raw_config, dict):
        raise ConfigError("Konfigurationsdatei muss ein YAML-Dictionary enthalten.")

    # Validiere Pflichtsektionen
    for section in ['paperless', 'nextcloud']:
        if section not in raw_config:
            raise ConfigError(f"Konfiguration fehlt Abschnitt: '{section}'")

    update_sec = raw_config.get('update')
    update_cfg = UpdateConfig()
    if isinstance(update_sec, dict):
        update_cfg = UpdateConfig(
            enabled=bool(update_sec.get('enabled', True)),
            interval=str(update_sec.get('interval', '1d') or '1d'),
            on_update=str(update_sec.get('on_update', UPDATE_ACTION_DEFAULT)),
        )

    return AppConfig(
        paperless=_validate_paperless_config(raw_config['paperless']),
        nextcloud=_validate_nextcloud_config(raw_config['nextcloud']),
        sync=_validate_sync_config(raw_config.get('sync', {})),
        logging=_validate_logging_config(raw_config.get('logging', {})),
        update=update_cfg,
    )


def load_webapp_config(path: str | Path | None = None) -> WebappConfig:
    """L\u00e4dt nur den ``webapp``-Abschnitt der Konfiguration (tolerant).

    Im Gegensatz zu :func:`load_config` sind die Abschnitte ``paperless``
    und ``nextcloud`` hier nicht erforderlich, damit die WebApp auch
    eigenst\u00e4ndig (ohne Sync-Konfiguration) laufen kann.

    Args:
        path: Pfad zur Konfigurationsdatei. Wenn ``None``, wird nach
            ``config.yaml`` im aktuellen Verzeichnis gesucht.

    Returns:
        Die WebappConfig (leer, wenn kein ``webapp``-Abschnitt existiert).

    Raises:
        ConfigError: Bei fehlender Datei oder ung\u00fcltigem YAML.
    """
    if path is None:
        path = Path("config.yaml")
    else:
        path = Path(path)

    if not path.exists():
        raise ConfigError(f"Konfigurationsdatei nicht gefunden: {path}")

    try:
        with open(path, 'r', encoding='utf-8') as f:
            raw_config = yaml.safe_load(f)
    except yaml.YAMLError as e:
        raise ConfigError(f"Fehler beim Parsen der YAML-Datei: {e}") from e

    if raw_config is None:
        return WebappConfig()
    if not isinstance(raw_config, dict):
        raise ConfigError("Konfigurationsdatei muss ein YAML-Dictionary enthalten.")

    data = raw_config.get('webapp') or {}
    if not isinstance(data, dict):
        raise ConfigError("Der Abschnitt 'webapp' muss ein YAML-Dictionary sein.")

    allowed_ips = data.get('allowed_ips', [])
    if not isinstance(allowed_ips, list):
        raise ConfigError("'webapp.allowed_ips' muss eine Liste von IP-Adressen/Netzwerken sein.")

    def _base_url(section: str) -> str:
        sec = raw_config.get(section)
        if isinstance(sec, dict) and isinstance(sec.get('base_url'), str):
            return sec['base_url'].rstrip('/')
        return ''

    nc = raw_config.get('nextcloud')
    nc_verify_ssl = bool(nc.get('verify_ssl', True)) if isinstance(nc, dict) else True

    sync_sec = raw_config.get('sync')
    try:
        sync_poll = int(sync_sec.get('poll_interval', 10)) if isinstance(sync_sec, dict) else 10
    except (ValueError, TypeError):
        sync_poll = 10

    update_sec = raw_config.get('update')
    update_enabled = True
    update_interval = '1d'
    update_on_update = UPDATE_ACTION_DEFAULT
    if isinstance(update_sec, dict):
        update_enabled = bool(update_sec.get('enabled', True))
        update_interval = str(update_sec.get('interval', '1d') or '1d')
        on_update = str(update_sec.get('on_update', UPDATE_ACTION_DEFAULT))
        update_on_update = on_update if on_update in UPDATE_ACTIONS else UPDATE_ACTION_DEFAULT

    return WebappConfig(
        allowed_ips=[str(ip) for ip in allowed_ips],
        lock_base_urls=bool(data.get('lock_base_urls', False)),
        paperless_base_url=_base_url('paperless'),
        nextcloud_base_url=_base_url('nextcloud'),
        nextcloud_verify_ssl=nc_verify_ssl,
        sync_poll_interval=sync_poll,
        tls_enabled=bool(data.get('tls_enabled', False)),
        tls_cert=str(data.get('tls_cert', '') or ''),
        tls_key=str(data.get('tls_key', '') or ''),
        block_private_urls=bool(data.get('block_private_urls', False)),
        update_enabled=update_enabled,
        update_interval=update_interval,
        update_on_update=update_on_update,
    )


def create_example_config(path: str | Path = "config.example.yaml") -> None:
    """Erstellt eine Beispiel-Konfigurationsdatei.

    Args:
        path: Pfad, an dem die Beispieldatei erstellt werden soll.
    """
    example = """\
# paperless-nextcloud-connector Konfiguration
# ==========================================

# Paperless-ngx Verbindung
# NUR die Serveradresse — Zugangsdaten (API-Token) liegen pro Connector in der
# Datenbank (connector.db), nicht in dieser Datei!
# Connector anlegen:  paperless-nextcloud-connector connector add --name NAME
# oder komfortabel in der WebApp (serve).
paperless:
  # Basis-URL deiner Paperless-ngx Instanz
  base_url: "https://paperless.example.com"
  # HTTP-Timeout in Sekunden
  timeout: 30

# Nextcloud Verbindung
# NUR die Serveradresse — Benutzername und App-Passwort liegen pro Connector in
# der Datenbank (connector.db), nicht in dieser Datei!
nextcloud:
  # Basis-URL deiner Nextcloud Instanz
  base_url: "https://cloud.example.com"
  # Ordner, der überwacht werden soll (relativ zum WebDAV-Root, Default des Connectors)
  watch_folder: "/Paperless-Uploads"
  # HTTP-Timeout in Sekunden
  timeout: 30
  # SSL-Zertifikat prüfen (bei selbstsignierten Zertifikaten im lokalen Netzwerk: false)
  verify_ssl: true

# Synchronisations-Einstellungen
sync:
  # Intervall in Sekunden zwischen Ordner-Prüfungen
  poll_interval: 10
  # Datei nach erfolgreichem Upload in den Papierkorb (Trashbin) der Nextcloud verschieben
  move_to_trash_after_upload: true
  # Erlaubte Dateierweiterungen (alles andere wird ignoriert)
  allowed_extensions:
    - ".pdf"
    - ".png"
    - ".jpg"
    - ".jpeg"
    - ".tiff"
  # Tags in Paperless automatisch anlegen
  create_tags: true

# Logging
logging:
  # Log-Level: DEBUG, INFO, WARNING, ERROR
  level: "INFO"
  # Log-Datei (leer = nur Konsole)
  file: ""

# WebApp (Befehl 'serve') - optional
webapp:
  # Erlaubte IP-Adressen/Netzwerke (CIDR) für den Zugriff auf die WebApp.
  # Leer lassen = keine IP-Einschr\u00e4nkung (Zugriff nur \u00fcber den gebundenen Host).
  # Beispiele: ["127.0.0.1", "192.168.1.0/24", "::1"]
  allowed_ips: []
"""
    Path(path).write_text(example, encoding='utf-8')
