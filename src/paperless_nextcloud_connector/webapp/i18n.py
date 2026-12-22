"""Internationalisierung (i18n) der WebApp.

Zwei Sprachen: Deutsch (de) und Englisch (en). Standard ist Englisch.
Die Sprache wird pro Request über einen Thread-Local gesetzt (siehe
``set_lang``) und pro Benutzer persistent in der Datenbank gespeichert
(``users.lang``); zusätzlich gibt es ein Cookie für die Login-Seite.
"""

import threading

LOCALES = {'en': 'English', 'de': 'Deutsch'}
DEFAULT_LOCALE = 'en'
COOKIE_NAME = 'pnc_lang'

_local = threading.local()


def normalize(lang: str | None) -> str:
    """Normalisiert eine Sprachangabe auf eine unterstützte Locale."""
    if lang in LOCALES:
        return lang
    return DEFAULT_LOCALE


def set_lang(lang: str | None) -> None:
    """Setzt die Sprache für den aktuellen Request-Thread."""
    _local.lang = normalize(lang)


def get_lang() -> str:
    """Liefert die Sprache des aktuellen Request-Threads (Default: Englisch)."""
    return getattr(_local, 'lang', DEFAULT_LOCALE)


STRINGS: dict[str, dict[str, str]] = {
    # --- Allgemein / Chrome ---
    'ui.logout': {'en': 'Logout', 'de': 'Abmelden'},
    'ui.save': {'en': 'Save', 'de': 'Speichern'},
    'ui.cancel': {'en': 'Cancel', 'de': 'Abbrechen'},
    'ui.filter': {'en': 'Filter', 'de': 'Filtern'},
    'ui.reset': {'en': 'Reset', 'de': 'Zurücksetzen'},
    'ui.edit': {'en': 'Edit', 'de': 'Bearbeiten'},
    'ui.delete': {'en': 'Delete', 'de': 'Löschen'},
    'ui.close': {'en': 'Close', 'de': 'Schließen'},
    'ui.dismiss': {'en': 'Dismiss', 'de': 'Ausblenden'},
    'update.notice.title': {'en': 'Update installed', 'de': 'Update installiert'},
    'update.notice.body_restart': {'en': 'Version {version} was installed at {time}. The services were restarted automatically.', 'de': 'Version {version} wurde um {time} installiert. Die Services wurden automatisch neu gestartet.'},
    'update.notice.body_notify': {'en': 'Version {version} was installed at {time}. The services were NOT restarted automatically — please restart them manually (e.g. systemctl restart paperless-connector.service paperless-connector-webapp.service) or reboot the container.', 'de': 'Version {version} wurde um {time} installiert. Die Services wurden NICHT automatisch neu gestartet — bitte manuell neu starten (z. B. systemctl restart paperless-connector.service paperless-connector-webapp.service) oder den Container neu booten.'},
    'ui.username': {'en': 'Username', 'de': 'Benutzername'},
    'ui.password': {'en': 'Password', 'de': 'Passwort'},
    'ui.error': {'en': 'Error', 'de': 'Fehler'},
    'ui.language': {'en': 'Language', 'de': 'Sprache'},
    'nav.dashboard': {'en': 'Dashboard', 'de': 'Dashboard'},
    'nav.new_connector': {'en': 'New connector', 'de': 'Connector anlegen'},
    'nav.syncs': {'en': 'Sync history', 'de': 'Sync-Verlauf'},
    'nav.config': {'en': 'Configuration', 'de': 'Konfiguration'},
    'nav.logs': {'en': 'Logs', 'de': 'Logs'},
    'nav.users': {'en': 'Users', 'de': 'Benutzer'},
    'role.admin': {'en': 'Admin', 'de': 'Admin'},
    'role.user': {'en': 'User', 'de': 'Benutzer'},
    # --- Login ---
    'login.title': {'en': 'Sign in', 'de': 'Anmelden'},
    'login.submit': {'en': 'Sign in', 'de': 'Anmelden'},
    'login.error': {'en': 'Wrong username or password.', 'de': 'Benutzername oder Passwort falsch.'},
    'login.too_many': {'en': 'Too many failed login attempts. Please wait a few minutes and try again.', 'de': 'Zu viele fehlgeschlagene Anmeldeversuche. Bitte einige Minuten warten und erneut versuchen.'},
    # --- Dashboard ---
    'dash.title': {'en': 'Connectors', 'de': 'Connectoren'},
    'dash.empty': {'en': 'No connectors yet. ', 'de': 'Noch keine Connectoren vorhanden. '},
    'dash.empty_link': {'en': 'Create one now', 'de': 'Jetzt einen anlegen'},
    'dash.last_ok': {'en': 'Last success', 'de': 'Letzter Erfolg'},
    'dash.next_run': {'en': 'Next run', 'de': 'Nächste Ausführung'},
    'dash.running': {'en': 'running now', 'de': 'läuft gerade'},
    'dash.manual': {'en': 'manual ("Start sync")', 'de': 'manuell („Sync starten“)'},
    'dash.never': {'en': 'never', 'de': 'noch nie'},
    'dash.soon': {'en': 'immediately (every {poll}s)', 'de': 'sofort (alle {poll}s)'},
    'dash.next_at': {'en': 'approx. {time} (every {poll}s)', 'de': 'ca. {time} Uhr (alle {poll}s)'},
    'dash.overdue': {'en': 'overdue (every {poll}s)', 'de': 'überfällig (alle {poll}s)'},
    'dash.sync_start': {'en': 'Start sync', 'de': 'Sync starten'},
    # --- Spalten / Filter ---
    'col.name': {'en': 'Name', 'de': 'Name'},
    'col.owner': {'en': 'Owner', 'de': 'Besitzer'},
    'col.folder': {'en': 'Nextcloud folder', 'de': 'Nextcloud-Ordner'},
    'col.tags': {'en': 'Paperless tags', 'de': 'Paperless-Tags'},
    'col.actions': {'en': 'Actions', 'de': 'Aktionen'},
    'col.started': {'en': 'Started', 'de': 'Gestartet'},
    'col.trigger': {'en': 'Trigger', 'de': 'Auslöser'},
    'col.status': {'en': 'Status', 'de': 'Status'},
    'col.processed': {'en': 'Proc.', 'de': 'Verarb.'},
    'col.uploaded': {'en': 'Uploaded', 'de': 'Hochgel.'},
    'col.trash': {'en': 'Trash', 'de': 'Papierkorb'},
    'col.skipped': {'en': 'Skipped', 'de': 'Überspr.'},
    'col.failed': {'en': 'Failed', 'de': 'Fehlgeschl.'},
    'col.errors': {'en': 'Errors', 'de': 'Fehler'},
    'col.role': {'en': 'Role', 'de': 'Rolle'},
    'col.created': {'en': 'Created', 'de': 'Erstellt'},
    'col.user': {'en': 'User', 'de': 'Benutzer'},
    'filter.all': {'en': 'All', 'de': 'Alle'},
    'filter.all_users': {'en': 'All users', 'de': 'Alle Benutzer'},
    'filter.all_connectors': {'en': 'All connectors', 'de': 'Alle Connectoren'},
    'filter.user': {'en': 'User', 'de': 'Benutzer'},
    'filter.connector': {'en': 'Connector', 'de': 'Connector'},
    'filter.trigger': {'en': 'Trigger', 'de': 'Auslöser'},
    'filter.status': {'en': 'Status', 'de': 'Status'},
    'trig.auto': {'en': 'automatic', 'de': 'automatisch'},
    'trig.webapp': {'en': 'manual (web app)', 'de': 'manuell (WebApp)'},
    'trig.cli': {'en': 'CLI', 'de': 'CLI'},
    'st.running': {'en': 'running', 'de': 'läuft'},
    'st.success': {'en': 'successful', 'de': 'erfolgreich'},
    'st.failed': {'en': 'failed', 'de': 'fehlgeschlagen'},
    # --- Sync-Verlauf ---
    'syncs.title': {'en': 'Sync history', 'de': 'Sync-Verlauf'},
    'syncs.all_users': {'en': 'All synchronizations of all users.', 'de': 'Alle Synchronisationen aller Benutzer.'},
    'syncs.own': {'en': 'Only your own synchronizations.', 'de': 'Nur deine eigenen Synchronisationen.'},
    'syncs.newest_first': {'en': 'Newest first.', 'de': 'Neueste zuerst.'},
    'syncs.empty': {'en': 'No synchronizations yet. Start one via "Start sync" on the dashboard.', 'de': 'Noch keine Synchronisationen. Starte eine über „Sync starten“ auf dem Dashboard.'},
    'syncs.errors_count': {'en': '{n} errors', 'de': '{n} Fehler'},
    # --- Connector-Formular ---
    'conn.edit_title': {'en': 'Edit connector', 'de': 'Connector bearbeiten'},
    'conn.base_url': {'en': 'Base URL', 'de': 'Basis-URL'},
    'conn.api_token': {'en': 'API token', 'de': 'API-Token'},
    'conn.app_password': {'en': 'App password', 'de': 'App-Passwort'},
    'conn.hint_token': {'en': 'How do I create an API token?', 'de': 'Wie erstelle ich einen API-Token?'},
    'conn.hint_pass': {'en': 'How do I create an app password?', 'de': 'Wie erstelle ich ein App-Passwort?'},
    'conn.tags_label': {'en': 'Paperless tags (comma-separated)', 'de': 'Paperless-Tags (kommagetrennt)'},
    'conn.tags_ph': {'en': 'e.g. Nextcloud-Sync, Invoice', 'de': 'z.B. Nextcloud-Sync, Rechnung'},
    'conn.folder_label': {'en': 'Watched folder (relative to the WebDAV root)', 'de': 'Zu überwachender Ordner (relativ zum WebDAV-Root)'},
    'conn.verify_ssl': {'en': 'Verify SSL certificate (disable for self-signed certificates on the local network)', 'de': 'SSL-Zertifikat prüfen (deaktivieren bei selbstsigniertem Zertifikat im lokalen Netzwerk)'},
    'conn.verify_warn': {'en': '⚠ Warning: without certificate verification the connection to the Nextcloud server is NOT protected against man-in-the-middle attacks (the app password could be intercepted). Only disable in your trusted local network!', 'de': '⚠ Achtung: Ohne Zertifikatsprüfung ist die Verbindung zum Nextcloud-Server nicht gegen Man-in-the-Middle-Angriffe geschützt (App-Passwort könnte abgegriffen werden). Nur im vertrauenswürdigen eigenen Netzwerk deaktivieren!'},
    'conn.sync_section': {'en': 'Synchronization', 'de': 'Synchronisation'},
    'conn.auto_sync': {'en': 'Synchronize automatically (scan interval from config.yaml, default: on)', 'de': 'Automatisch synchronisieren (Scanintervall aus config.yaml, Standard: an)'},
    'conn.auto_sync_hint': {'en': 'Disabled = connector only runs manually via "Start sync" on the dashboard.', 'de': 'Deaktiviert = Connector läuft nur manuell über „Sync starten“ auf dem Dashboard.'},
    'conn.keep_pw': {'en': 'Empty password fields are kept unchanged when saving.', 'de': 'Leere Passwortfelder werden beim Speichern beibehalten.'},
    'conn.locked_note': {'en': 'Set system-wide — not editable.', 'de': 'Systemweit vorgegeben — nicht änderbar.'},
    'conn.test_btn': {'en': 'Test connection', 'de': 'Verbindung testen'},
    # --- Modal: API-Token ---
    'modal.token.title': {'en': 'Create an API token in Paperless-ngx', 'de': 'API-Token in Paperless-ngx erstellen'},
    'modal.token.s1': {'en': 'Sign in to Paperless-ngx.', 'de': 'In Paperless-ngx anmelden.'},
    'modal.token.s2': {'en': 'Click your <strong>profile/user name</strong> at the top right.', 'de': 'Oben rechts auf den <strong>Profil-/Benutzernamen</strong> klicken.'},
    'modal.token.s3': {'en': 'Open <strong>"API authentication tokens"</strong> (or "Auth Tokens").', 'de': '<strong>„API-Authentifizierungstoken“</strong> (bzw. „Auth Tokens“) öffnen.'},
    'modal.token.s4': {'en': '<strong>Generate</strong> a token and <strong>copy</strong> it to the clipboard.', 'de': 'Token <strong>generieren</strong> und in die Zwischenablage <strong>kopieren</strong>.'},
    'modal.token.s5': {'en': 'Paste it into the <strong>"API token"</strong> field here.', 'de': 'Hier ins Feld <strong>„API-Token“</strong> einfügen.'},
    'modal.token.note': {'en': 'The token is a long secret — it is only used for the connection to Paperless-ngx.', 'de': 'Der Token ist ein langes Secret — er wird nur für die Verbindung zu Paperless-ngx verwendet.'},
    # --- Modal: App-Passwort ---
    'modal.nc.title': {'en': 'Create an app password in Nextcloud', 'de': 'App-Passwort in Nextcloud erstellen'},
    'modal.nc.s1': {'en': 'Sign in to Nextcloud.', 'de': 'In Nextcloud anmelden.'},
    'modal.nc.s2': {'en': 'Click your <strong>profile picture</strong> at the top right → <strong>"Settings"</strong>.', 'de': 'Oben rechts auf das <strong>Profilbild</strong> klicken → <strong>„Einstellungen“</strong>.'},
    'modal.nc.s3': {'en': 'Open <strong>"Security"</strong> in the menu.', 'de': 'Im Menü <strong>„Sicherheit“</strong> öffnen.'},
    'modal.nc.s4': {'en': 'Section <strong>"App passwords"</strong> → create a new app password, e.g. <code>paperless-connector</code>.', 'de': 'Bereich <strong>„App-Passwörter“</strong> → neues App-Passwort erzeugen, z. B. <code>paperless-connector</code>.'},
    'modal.nc.s5': {'en': '<strong>Copy</strong> the displayed password and paste it into the <strong>"App password"</strong> field here.', 'de': 'Das angezeigte Passwort <strong>kopieren</strong> und hier ins Feld <strong>„App-Passwort“</strong> einfügen.'},
    'modal.nc.note': {'en': 'Important: the app password is <strong>not</strong> your normal Nextcloud login password.', 'de': 'Wichtig: Das App-Passwort ist <strong>nicht</strong> Ihr normales Nextcloud-Login-Passwort.'},
    # --- Benutzer ---
    'users.title': {'en': 'Users', 'de': 'Benutzer'},
    'users.new_btn': {'en': 'Create new user', 'de': 'Neuen Benutzer anlegen'},
    'users.new_title': {'en': 'Create user', 'de': 'Benutzer anlegen'},
    'users.edit_title': {'en': 'Edit user', 'de': 'Benutzer bearbeiten'},
    'users.new_password': {'en': 'New password (empty = unchanged)', 'de': 'Neues Passwort (leer = unverändert)'},
    'users.self': {'en': '(yourself)', 'de': '(du selbst)'},
    'users.role_label': {'en': 'Role', 'de': 'Rolle'},
    # --- Konfiguration ---
    'config.intro': {'en': 'System-wide configuration for ', 'de': 'Systemweite Konfiguration für '},
    'config.intro_suffix': {'en': ' and the web app. ', 'de': ' und die WebApp. '},
    'config.file': {'en': 'File:', 'de': 'Datei:'},
    'config.not_exists': {'en': '(does not exist yet, will be created on save)', 'de': '(existiert noch nicht, wird beim Speichern angelegt)'},
    'config.raw_yaml': {'en': 'Show raw YAML (read-only)', 'de': 'Rohes YAML anzeigen (nur lesen)'},
    'config.security_title': {'en': 'System-wide & security', 'de': 'Systemweit & Sicherheit'},
    'cfgsec.paperless': {'en': 'Paperless-ngx', 'de': 'Paperless-ngx'},
    'cfgsec.nextcloud': {'en': 'Nextcloud', 'de': 'Nextcloud'},
    'cfgsec.sync': {'en': 'Synchronization', 'de': 'Synchronisation'},
    'cfgsec.logging': {'en': 'Logging', 'de': 'Logging'},
    'cfgsec.webapp': {'en': 'WebApp (serve command only)', 'de': 'WebApp (nur Befehl serve)'},
    'cfgsec.update': {'en': 'Auto-update (GitHub main)', 'de': 'Auto-Update (GitHub main)'},
    'cfg.update.enabled': {'en': 'Automatically check for and install new versions from GitHub main', 'de': 'Automatisch auf neue Version von GitHub main prüfen und aktualisieren'},
    'cfg.update.interval': {'en': 'Check interval (e.g. 30m = minutes, 12h = hours, 1d = days)', 'de': 'Prüfintervall (z.B. 30m = Minuten, 12h = Stunden, 1d = Tage)'},
    'cfg.paperless.base_url': {'en': 'Base URL', 'de': 'Basis-URL'},
    'cfg.paperless.timeout': {'en': 'HTTP timeout (seconds)', 'de': 'HTTP-Timeout (Sekunden)'},
    'cfg.nextcloud.base_url': {'en': 'Base URL', 'de': 'Basis-URL'},
    'cfg.nextcloud.watch_folder': {'en': 'Watch folder (relative to the WebDAV root)', 'de': 'Watch-Ordner (relativ zum WebDAV-Root)'},
    'cfg.nextcloud.timeout': {'en': 'HTTP timeout (seconds)', 'de': 'HTTP-Timeout (Sekunden)'},
    'cfg.nextcloud.verify_ssl': {'en': 'Verify SSL certificate (false for self-signed)', 'de': 'SSL-Zertifikat prüfen (false bei selbstsigniert)'},
    'cfg.sync.poll_interval': {'en': 'Poll interval (seconds)', 'de': 'Poll-Intervall (Sekunden)'},
    'cfg.sync.move_to_trash_after_upload': {'en': 'Move to trash after upload', 'de': 'Nach Upload in Papierkorb verschieben'},
    'cfg.sync.allowed_extensions': {'en': 'Allowed file extensions (comma-separated)', 'de': 'Erlaubte Dateiendungen (kommagetrennt)'},
    'cfg.sync.create_tags': {'en': 'Create tags in Paperless automatically', 'de': 'Tags in Paperless automatisch anlegen'},
    'cfg.sync.upload_tags': {'en': 'Paperless tags for uploads (comma-separated)', 'de': 'Paperless-Tags für Uploads (kommagetrennt)'},
    'cfg.logging.level': {'en': 'Log level', 'de': 'Log-Level'},
    'cfg.logging.file': {'en': 'Log file (empty = console only)', 'de': 'Log-Datei (leer = nur Konsole)'},
    'cfg.webapp.allowed_ips': {'en': 'Allowed IPs/networks (comma-separated, empty = no restriction)', 'de': 'Erlaubte IPs/Netzwerke (kommagetrennt, leer = keine Einschränkung)'},
    'cfg.webapp.lock_base_urls': {'en': 'Lock base URLs system-wide (paperless.base_url / nextcloud.base_url read-only in the connector form)', 'de': 'Basis-URLs systemweit festlegen (paperless.base_url / nextcloud.base_url im Connector-Formular schreibgeschützt)'},
    'cfg.webapp.tls_enabled': {'en': 'Enable TLS/HTTPS for the web app (recommended for network access)', 'de': 'TLS/HTTPS für die WebApp aktivieren (empfohlen bei Zugriff über das Netzwerk)'},
    'cfg.webapp.tls_cert': {'en': 'TLS certificate (PEM, path on the server)', 'de': 'TLS-Zertifikat (PEM, Pfad auf dem Server)'},
    'cfg.webapp.tls_key': {'en': 'TLS private key (PEM, path on the server)', 'de': 'TLS-Private-Key (PEM, Pfad auf dem Server)'},
    'cfg.webapp.block_private_urls': {'en': 'Reject private/loopback target URLs in connector tests (SSRF protection; disable if Paperless/Nextcloud are reachable in the LAN)', 'de': 'Private/Loopback-Ziel-URLs bei Connector-Tests ablehnen (SSRF-Schutz; deaktivieren, wenn Paperless/Nextcloud im LAN erreichbar sind)'},
    # --- Logs ---
    'logs.title': {'en': 'Logs', 'de': 'Logs'},
    'logs.search': {'en': 'Search', 'de': 'Suche'},
    'logs.entries_prefix': {'en': 'The last ', 'de': 'Die letzten '},
    'logs.entries_suffix': {'en': ' log entries (newest first).', 'de': ' Log-Einträge (neueste zuerst).'},
    'logs.empty': {'en': 'No log entries.', 'de': 'Keine Log-Einträge vorhanden.'},
    # --- Fehler / Notices ---
    'err.csrf': {'en': 'Invalid CSRF token.', 'de': 'Ungültiges CSRF-Token.'},
    'err.forbidden': {'en': 'Access denied', 'de': 'Zugriff verweigert'},
    'err.forbidden_body': {'en': 'Your IP address is not allowed to access this web app.', 'de': 'Deine IP-Adresse ist nicht für den Zugriff auf diese WebApp freigeschaltet.'},
    'err.not_found': {'en': 'Not found', 'de': 'Nicht gefunden'},
    'err.404': {'en': '404 - page not found', 'de': '404 - Seite nicht gefunden'},
    'err.500': {'en': 'Internal error', 'de': 'Interner Fehler'},
    'err.500_body': {'en': 'An unexpected error occurred. Details can be found in the server log.', 'de': 'Ein unerwarteter Fehler ist aufgetreten. Details siehe Server-Log.'},
    'err.413': {'en': 'Request too large', 'de': 'Anfrage zu groß'},
    'err.413_body': {'en': 'The request body exceeds the maximum allowed size (1 MB).', 'de': 'Der Anfrage-Body überschreitet die maximal zulässige Größe (1 MB).'},
    'err.url_blocked': {'en': 'This URL is not allowed (internal/loopback addresses are blocked).', 'de': 'Diese URL ist nicht erlaubt (interne/Loopback-Adressen sind blockiert).'},
    'err.conn_forbidden': {'en': 'Connector not found or no permission.', 'de': 'Connector nicht gefunden oder keine Berechtigung.'},
    'err.user_not_found': {'en': 'User not found.', 'de': 'Benutzer nicht gefunden.'},
    'err.user_pw_required': {'en': 'Username and password are required.', 'de': 'Benutzername und Passwort sind Pflichtfelder.'},
    'err.cannot_delete_self': {'en': 'You cannot delete yourself.', 'de': 'Du kannst dich nicht selbst löschen.'},
    'err.last_admin': {'en': 'The last admin cannot be deleted.', 'de': 'Der letzte Admin kann nicht gelöscht werden.'},
    'err.required': {'en': 'Required field missing: {field}', 'de': 'Pflichtfeld fehlt: {field}'},
    'err.required_token': {'en': 'Required field missing: paperless_token', 'de': 'Pflichtfeld fehlt: paperless_token'},
    'err.required_pass': {'en': 'Required field missing: nextcloud_password', 'de': 'Pflichtfeld fehlt: nextcloud_password'},
    'err.url_scheme': {'en': '{field} must start with http:// or https://', 'de': '{field} muss mit http:// oder https:// beginnen'},
    'err.required_prefix': {'en': 'Required field missing: ', 'de': 'Pflichtfeld fehlt: '},
    'err.url_scheme_suffix': {'en': ' must start with http:// or https://', 'de': ' muss mit http:// oder https:// beginnen'},
    'err.pl_missing': {'en': 'Base URL and API token are missing.', 'de': 'Basis-URL und API-Token fehlen.'},
    'err.nc_missing': {'en': 'Base URL, username and app password are missing.', 'de': 'Basis-URL, Benutzername und App-Passwort fehlen.'},
    'err.nc_fill': {'en': 'Please fill in Nextcloud URL, username, app password and folder.', 'de': 'Bitte Nextcloud-URL, Benutzername, App-Passwort und Ordner ausfüllen.'},
    'err.nc_not_checked': {'en': 'Not checked (Nextcloud credentials missing).', 'de': 'Nicht geprüft (Nextcloud-Zugangsdaten fehlen).'},
    'err.nc_auth_prefix': {'en': 'Nextcloud login failed: ', 'de': 'Anmeldung bei Nextcloud fehlgeschlagen: '},
    'err.nc_auth_bad': {'en': 'Login failed — username or app password is wrong.', 'de': 'Anmeldung fehlgeschlagen — Benutzername oder App-Passwort ist falsch.'},
    'err.pl_auth': {'en': 'Authentication failed — API token is invalid or expired.', 'de': 'Authentifizierung fehlgeschlagen — API-Token ist ungültig oder abgelaufen.'},
    'err.pl_ok_prefix': {'en': 'Connection to ', 'de': 'Verbindung zu '},
    'err.pl_ok_suffix': {'en': ' successful (token valid).', 'de': ' erfolgreich (Token gültig).'},
    'err.nc_ok': {'en': 'successful (login OK).', 'de': 'erfolgreich (Anmeldung OK).'},
    'err.folder_create_suffix': {'en': 'and could not be created: ', 'de': 'und konnte nicht angelegt werden: '},
    'err.not_number_suffix': {'en': ' is not a valid number.', 'de': ' ist keine gültige Zahl.'},
    'err.file_too_big': {'en': 'File too large (max. 1 MB).', 'de': 'Datei zu groß (max. 1 MB).'},
    'err.invalid_yaml': {'en': 'Invalid YAML: ', 'de': 'Ungültiges YAML: '},
    'err.existing_invalid_yaml': {'en': 'Existing file is invalid YAML: ', 'de': 'Bestehende Datei ist ungültiges YAML: '},
    'err.not_dict': {'en': 'The configuration must be a YAML dictionary.', 'de': 'Die Konfiguration muss ein YAML-Dictionary sein.'},
    'err.write_failed': {'en': 'Write failed: ', 'de': 'Schreiben fehlgeschlagen: '},
    'folder.prefix': {'en': "Folder '", 'de': "Ordner '"},
    'folder.exists_suffix': {'en': "' exists.", 'de': "' existiert."},
    'folder.not_found_suffix': {'en': "' does not exist in Nextcloud.", 'de': "' existiert nicht in Nextcloud."},
    'folder.unverified_suffix': {'en': "' could not be verified.", 'de': "' konnte nicht verifiziert werden."},
    'folder.create_failed': {'en': 'Folder could not be created. ', 'de': 'Ordner konnte nicht angelegt werden. '},
    'folder.created_suffix': {'en': "' was created in Nextcloud.", 'de': "' wurde in Nextcloud angelegt."},
    'err.admin_only': {'en': 'Only admins may access this area.', 'de': 'Nur Admins dürfen auf diesen Bereich zugreifen.'},
    'notice.conn_created': {'en': 'Connector created successfully.', 'de': 'Connector erfolgreich angelegt.'},
    'notice.conn_saved': {'en': 'Connector saved successfully.', 'de': 'Connector erfolgreich gespeichert.'},
    'notice.conn_deleted': {'en': 'Connector deleted.', 'de': 'Connector gelöscht.'},
    'notice.sync_running': {'en': 'A synchronization is already running for this connector.', 'de': 'Für diesen Connector läuft bereits eine Synchronisation.'},
    'notice.sync_started': {'en': 'Synchronization started (see sync history).', 'de': 'Synchronisation gestartet (siehe Sync-Verlauf).'},
    'notice.config_saved': {'en': 'Configuration saved.', 'de': 'Konfiguration gespeichert.'},
    'notice.user_prefix': {'en': "User '", 'de': "Benutzer '"},
    'notice.created_post': {'en': "' created.", 'de': "' angelegt."},
    'notice.saved_post': {'en': "' saved.", 'de': "' gespeichert."},
    'notice.deleted_post': {'en': "' deleted.", 'de': "' gelöscht."},
    # --- Verbindungsfehler-Klassifizierung ---
    'cls.target': {'en': 'Target: {url}', 'de': 'Ziel: {url}'},
    'cls.host': {'en': 'Host: {host}', 'de': 'Host: {host}'},
    'cls.ssl': {'en': 'SSL/TLS error{prefix}: the server certificate could not be verified ({msg}). POSSIBLE MAN-IN-THE-MIDDLE ATTACK: someone could redirect the connection and intercept credentials. Only disable if the certificate is known (e.g. self-signed on the local network) — uncheck "verify SSL certificate" on the connector (verify_ssl=false).', 'de': 'SSL/TLS-Fehler{prefix}: Das Server-Zertifikat konnte nicht verifiziert werden ({msg}). MÖGLICHER MAN-IN-THE-MIDDLE-ANGRIFF: Jemand könnte die Verbindung umleiten und Zugangsdaten abgreifen. Nur deaktivieren, wenn das Zertifikat bekannt ist (z. B. selbstsigniert im eigenen Netzwerk) — dafür am Connector „SSL-Zertifikat prüfen“ abwählen (verify_ssl=false).'},
    'cls.dns': {'en': 'DNS error{prefix}: hostname{hostpart} cannot be resolved ({msg}). Check in the container: {hint}', 'de': 'DNS-Fehler{prefix}: Hostname{hostpart} ist nicht auflösbar ({msg}). Im Container prüfen: {hint}'},
    'cls.refused': {'en': 'Connection refused{prefix}: server rejects the connection — check port and service status ({msg})', 'de': 'Verbindung verweigert{prefix}: Server lehnt die Verbindung ab — Port und Service-Status prüfen ({msg})'},
    'cls.timeout': {'en': 'Timeout{prefix}: server does not respond in time — check reachability, route and firewall ({msg})', 'de': 'Zeitüberschreitung{prefix}: Server antwortet nicht rechtzeitig — Erreichbarkeit, Route und Firewall prüfen ({msg})'},
    'cls.unreachable': {'en': 'Not reachable{prefix}: {msg}', 'de': 'Nicht erreichbar{prefix}: {msg}'},
    # --- JavaScript (Connector-Formular) ---
    'js.folder_missing': {'en': '✗ Folder does not exist in Nextcloud', 'de': '✗ Ordner existiert nicht in Nextcloud'},
    'js.create_path': {'en': 'Create path now', 'de': 'Pfad jetzt anlegen'},
    'js.check_failed': {'en': 'Check not possible: ', 'de': 'Prüfung nicht möglich: '},
    'js.testing': {'en': 'Testing connections ...', 'de': 'Teste Verbindungen ...'},
    'js.test_failed': {'en': 'Connection test failed (server unreachable).', 'de': 'Verbindungstest fehlgeschlagen (Server nicht erreichbar).'},
    'js.watch_folder': {'en': 'Watch folder', 'de': 'Watch-Ordner'},
    # --- Update-Check ---
    'upd.check_btn': {'en': 'Check for updates', 'de': 'Auf Updates prüfen'},
    'upd.checking': {'en': 'Checking GitHub for a newer version ...', 'de': 'Prüfe GitHub auf neuere Version ...'},
    'upd.up_to_date': {'en': 'Already up to date (commit {commit}).', 'de': 'Bereits aktuell (Commit {commit}).'},
    'upd.new_version': {'en': 'New version available on GitHub: {local} → {remote}. The auto-update will pick it up (or run deploy/update manually).', 'de': 'Neue Version auf GitHub verfügbar: {local} → {remote}. Das Auto-Update übernimmt sie (oder manuell deploy/update ausführen).'},
    'upd.no_repo': {'en': 'No git repository found — update check not possible (not running from a git checkout?).', 'de': 'Kein Git-Repository gefunden — Update-Prüfung nicht möglich (kein Git-Checkout?).'},
    'upd.error': {'en': 'Update check failed: {msg}', 'de': 'Update-Prüfung fehlgeschlagen: {msg}'},
    'upd.install_btn': {'en': 'Install update', 'de': 'Update installieren'},
    'upd.installing': {'en': 'Update {remote} is being installed — the services will restart. Please reload the page in a moment.', 'de': 'Update {remote} wird installiert — die Services werden neu gestartet. Bitte Seite gleich neu laden.'},
}


def tr(key: str, **kwargs) -> str:
    """Übersetzt ``key`` in die Sprache des aktuellen Requests.

    Fällt auf Englisch und danach auf den Key selbst zurück.
    ``kwargs`` werden per ``str.format`` in die Übersetzung eingesetzt.
    """
    lang = get_lang()
    entry = STRINGS.get(key)
    if entry is None:
        text = key
    else:
        text = entry.get(lang) or entry.get(DEFAULT_LOCALE) or key
    if kwargs:
        try:
            text = text.format(**kwargs)
        except (KeyError, IndexError, ValueError):
            pass
    return text


def translate(lang: str, key: str, **kwargs) -> str:
    """Übersetzt ``key`` in eine explizite Sprache (z. B. für Tests)."""
    entry = STRINGS.get(key)
    if entry is None:
        text = key
    else:
        text = entry.get(normalize(lang)) or entry.get(DEFAULT_LOCALE) or key
    if kwargs:
        try:
            text = text.format(**kwargs)
        except (KeyError, IndexError, ValueError):
            pass
    return text
