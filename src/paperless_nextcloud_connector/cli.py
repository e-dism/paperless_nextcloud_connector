"""
Kommandozeilenschnittstelle (CLI) für den paperless-nextcloud-connector.

Bietet Befehle zum:
- Starten der kontinuierlichen Überwachung (``watch``)
- Ausführen einer einmaligen Synchronisation (``sync``)
- Testen der Verbindungen (``test``)
- Starten der WebApp für Konfiguration & Administration (``serve``)
- Erstellen einer Beispiel-Konfiguration (``init-config``)
- Verwalten von Connectoren in der Datenbank (``connector add/list/remove``) —
  funktioniert auch ohne WebApp

Example:
    paperless-nextcloud-connector connector add --name mein-connector
    paperless-nextcloud-connector watch --connector mein-connector
    paperless-nextcloud-connector sync --connector mein-connector
    paperless-nextcloud-connector test --connector mein-connector
    paperless-nextcloud-connector serve --port 8080

Zugangsdaten (API-Token, Nextcloud-Benutzer/-Passwort) liegen nicht mehr in der
config.yaml, sondern pro Connector in der Datenbank (connector.db). Die config.yaml
enthält nur noch die Serveradressen (base_url) und globale Einstellungen.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from . import __version__
from .config import AppConfig, ConfigError, create_example_config, load_config
from .sync import SyncManager

logger = logging.getLogger(__name__)


def setup_logging(level: str = "INFO", log_file: str = "") -> None:
    """Konfiguriert das Logging für die Anwendung.

    Richtet sowohl Konsolen- als auch Datei-Logging ein, je nach Konfiguration.

    Args:
        level: Log-Level (DEBUG, INFO, WARNING, ERROR).
        log_file: Optionaler Pfad zur Log-Datei.
    """
    log_level = getattr(logging, level.upper(), logging.INFO)

    # Grundkonfiguration
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stdout)]

    if log_file:
        handlers.append(logging.FileHandler(log_file, encoding='utf-8'))

    logging.basicConfig(
        level=log_level,
        format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S',
        handlers=handlers,
    )

    # Reduziere Lärm von Drittanbieter-Bibliotheken
    logging.getLogger('webdav3').setLevel(logging.WARNING)
    logging.getLogger('requests').setLevel(logging.WARNING)
    logging.getLogger('urllib3').setLevel(logging.WARNING)


def cmd_watch(args: argparse.Namespace) -> int:
    """Startet die kontinuierliche Überwachung.

    Args:
        args: Die geparsten Kommandozeilen-Argumente.

    Returns:
        Exit-Code (0 = Erfolg, 1 = Fehler).
    """
    try:
        config = _load_app_config(args)
    except ConfigError as e:
        print(f"Konfigurationsfehler: {e}", file=sys.stderr)
        return 1

    setup_logging(config.logging.level, config.logging.file)
    logger.info("Starte paperless-nextcloud-connector im Watch-Modus...")

    sync = SyncManager(config)
    try:
        sync.connect()
        sync.run()
    except KeyboardInterrupt:
        logger.info("Beendet durch Benutzer.")
    except Exception as e:
        logger.error(f"Fataler Fehler: {e}")
        return 1
    finally:
        sync.close()

    return 0


def cmd_sync(args: argparse.Namespace) -> int:
    """Führt eine einmalige Synchronisation durch.

    Args:
        args: Die geparsten Kommandozeilen-Argumente.

    Returns:
        Exit-Code (0 = Erfolg, 1 = Fehler).
    """
    try:
        config = _load_app_config(args)
    except ConfigError as e:
        print(f"Konfigurationsfehler: {e}", file=sys.stderr)
        return 1

    setup_logging(config.logging.level, config.logging.file)
    logger.info("Starte einmalige Synchronisation...")

    sync = SyncManager(config)
    try:
        sync.connect()
        result = sync.sync_once()

        print("\n=== Ergebnis ===")
        print(f"Verarbeitet:  {result.processed}")
        print(f"Hochgeladen:  {result.uploaded}")
        print(f"Papierkorb:  {result.moved_to_trash}")
        print(f"Übersprungen: {result.skipped}")
        print(f"Fehlgeschlagen: {result.failed}")

        if result.errors:
            print("\n=== Fehler ===")
            for error in result.errors:
                print(f"  - {error}")

        return 0 if result.failed == 0 else 1

    except Exception as e:
        logger.error(f"Fehler: {e}")
        return 1
    finally:
        sync.close()


def cmd_test(args: argparse.Namespace) -> int:
    """Testet die Verbindungen zu Paperless und Nextcloud.

    Args:
        args: Die geparsten Kommandozeilen-Argumente.

    Returns:
        Exit-Code (0 = Erfolg, 1 = Fehler).
    """
    try:
        config = _load_app_config(args)
    except ConfigError as e:
        print(f"Konfigurationsfehler: {e}", file=sys.stderr)
        return 1

    setup_logging(config.logging.level, config.logging.file)
    print("Teste Verbindungen...\n")

    sync = SyncManager(config)
    try:
        print(f"Paperless-URL:  {config.paperless.base_url}")
        print(f"Nextcloud-URL:  {config.nextcloud.base_url}")
        print(f"Watch-Ordner:   {config.nextcloud.watch_folder}")
        print()

        sync.connect()
        print("\nAlle Verbindungen erfolgreich!")
        return 0

    except Exception as e:
        print(f"\nVerbindungstest fehlgeschlagen: {e}", file=sys.stderr)
        return 1
    finally:
        sync.close()


def _open_db(db_path: str):
    """Öffnet die Connector-Datenbank (legt Datei + Schema an, falls sie fehlt)."""
    from .webapp.db import Database
    return Database(db_path)


def _ensure_cli_user(db) -> int:
    """Ermittelt die user_id für CLI-Connectoren (legt bei Bedarf einen 'cli'-Admin an)."""
    import secrets
    from .webapp.auth import hash_password
    if not db.has_users():
        return db.create_user('cli', hash_password(secrets.token_urlsafe(24)), role='admin')
    return int(db.list_users()[0]['id'])


def _load_app_config(args: argparse.Namespace) -> AppConfig:
    """Baut die AppConfig: globale Einstellungen aus config.yaml + Credentials aus dem Connector (DB).

    Ohne ``--connector`` werden globale Zugangsdaten aus der config.yaml verwendet
    (Legacy); fehlen diese, weist die Fehlermeldung auf ``connector add`` hin.
    """
    from .config import NextcloudConfig, PaperlessConfig, SyncConfig, WebappConfig, load_webapp_config
    from .webapp.db import connector_tags

    config = load_config(args.config)
    connector_name = getattr(args, 'connector', None)
    if not connector_name:
        if not (config.paperless.token and config.nextcloud.username and config.nextcloud.password):
            raise ConfigError(
                "Die config.yaml enthält nur noch Serveradressen, keine Zugangsdaten mehr.\n"
                "Bitte lege einen Connector an:  paperless-nextcloud-connector connector add --name NAME\n"
                "und führe den Befehl mit --connector NAME aus (z.B. sync --connector NAME)."
            )
        return config

    db = _open_db(args.db)
    try:
        conn = db.get_connector_by_name(connector_name)
        if conn is None and connector_name.isdigit():
            conn = db.get_connector(int(connector_name))
    finally:
        db.close()
    if conn is None:
        raise ConfigError(
            f"Connector '{connector_name}' nicht in Datenbank '{args.db}' gefunden. "
            f"Anlegen mit: connector add --name {connector_name}"
        )

    # URL-Sperre (webapp.lock_base_urls) respektieren wie die WebApp
    p_url, n_url = conn['paperless_base_url'], conn['nextcloud_base_url']
    try:
        wc = load_webapp_config(args.config)
    except ConfigError:
        wc = WebappConfig()
    if wc.lock_base_urls:
        if wc.paperless_base_url:
            p_url = wc.paperless_base_url
        if wc.nextcloud_base_url:
            n_url = wc.nextcloud_base_url

    sync = config.sync
    return AppConfig(
        paperless=PaperlessConfig(base_url=p_url, token=conn['paperless_token'],
                                  timeout=config.paperless.timeout),
        nextcloud=NextcloudConfig(
            base_url=n_url, username=conn['nextcloud_username'], password=conn['nextcloud_password'],
            watch_folder=conn['watch_folder'], timeout=config.nextcloud.timeout,
            verify_ssl=bool(conn.get('verify_ssl', 1)),
        ),
        sync=SyncConfig(
            poll_interval=sync.poll_interval,
            move_to_trash_after_upload=sync.move_to_trash_after_upload,
            allowed_extensions=sync.allowed_extensions,
            create_tags=sync.create_tags,
            upload_tags=connector_tags(conn) or sync.upload_tags,
        ),
        logging=config.logging,
    )


def cmd_connector_add(args: argparse.Namespace) -> int:
    """Legt einen Connector in der Datenbank an (auch ohne laufende WebApp)."""
    import getpass

    p_url = args.paperless_url
    n_url = args.nextcloud_url
    cfg_path = args.config
    if cfg_path is None and Path('config.yaml').exists():
        cfg_path = 'config.yaml'
    if (not p_url or not n_url) and cfg_path is not None:
        try:
            cfg = load_config(cfg_path)
            p_url = p_url or cfg.paperless.base_url
            n_url = n_url or cfg.nextcloud.base_url
        except ConfigError:
            pass
    if not p_url or not n_url:
        print("Fehler: --paperless-url und --nextcloud-url sind erforderlich "
              "(oder als base_url in der config.yaml hinterlegt).", file=sys.stderr)
        return 1

    token = args.paperless_token or getpass.getpass("Paperless API-Token: ")
    n_user = args.nextcloud_username or input("Nextcloud Benutzername: ")
    n_pass = args.nextcloud_password or getpass.getpass("Nextcloud App-Passwort: ")
    if not token or not n_user or not n_pass:
        print("Fehler: API-Token, Benutzername und App-Passwort dürfen nicht leer sein.", file=sys.stderr)
        return 1

    tags = [t.strip() for t in (args.tags or '').split(',') if t.strip()]
    db = _open_db(args.db)
    try:
        if db.get_connector_by_name(args.name) is not None:
            print(f"Fehler: Connector '{args.name}' existiert bereits in {args.db}.", file=sys.stderr)
            return 1
        uid = _ensure_cli_user(db)
        cid = db.create_connector(
            user_id=uid, name=args.name,
            paperless_base_url=p_url.rstrip('/'), paperless_token=token,
            nextcloud_base_url=n_url.rstrip('/'), nextcloud_username=n_user,
            nextcloud_password=n_pass,
            watch_folder=args.watch_folder, paperless_tags=tags,
            verify_ssl=not args.no_verify_ssl, auto_sync=not args.no_auto_sync,
        )
    finally:
        db.close()
    print(f"Connector '{args.name}' (ID {cid}) angelegt in {args.db}.")
    print(f"  Paperless: {p_url}   Nextcloud: {n_url}   Ordner: {args.watch_folder}")
    print(f"Ausführen mit: sync --connector {args.name}   (watch --connector {args.name})")
    return 0


def cmd_connector_list(args: argparse.Namespace) -> int:
    """Listet alle Connectoren aus der Datenbank (ohne Credentials)."""
    from .webapp.db import connector_tags

    db = _open_db(args.db)
    try:
        rows = db.list_connectors()
    finally:
        db.close()
    if not rows:
        print(f"Keine Connectoren in {args.db}. Anlegen mit: connector add --name NAME")
        return 0
    print(f"Connectoren in {args.db}:\n")
    print(f"{'ID':>3}  {'Name':<20} {'Paperless-URL':<32} {'Nextcloud-URL':<32} {'Ordner':<20} Tags")
    for c in rows:
        tags = ','.join(connector_tags(c)) or '-'
        print(f"{c['id']:>3}  {c['name']:<20} {c['paperless_base_url']:<32} "
              f"{c['nextcloud_base_url']:<32} {c['watch_folder']:<20} {tags}")
    return 0


def cmd_connector_remove(args: argparse.Namespace) -> int:
    """Entfernt einen Connector aus der Datenbank."""
    db = _open_db(args.db)
    try:
        conn = db.get_connector_by_name(args.name)
        if conn is None:
            print(f"Fehler: Connector '{args.name}' nicht in {args.db} gefunden.", file=sys.stderr)
            return 1
        if not args.yes:
            answer = input(f"Connector '{args.name}' (ID {conn['id']}) wirklich löschen? [j/N] ")
            if answer.strip().lower() not in ('j', 'ja', 'y', 'yes'):
                print("Abgebrochen.")
                return 0
        db.delete_connector(conn['id'])
    finally:
        db.close()
    print(f"Connector '{args.name}' gelöscht.")
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    """Startet die WebApp zur Konfiguration und Administration.

    Legt beim ersten Start automatisch einen Admin-Benutzer an. Benutzername und
    Passwort werden aus den Umgebungsvariablen ``PNC_ADMIN_USERNAME`` (Standard:
    ``admin``) und ``PNC_ADMIN_PASSWORD`` \u00fcbernommen; das Passwort wird
    generiert und einmalig auf der Konsole ausgegeben, falls die Variable fehlt.

    Args:
        args: Die geparsten Kommandozeilen-Argumente.

    Returns:
        Exit-Code (0 = Erfolg, 1 = Fehler).
    """
    import os
    import secrets
    from pathlib import Path

    from .config import ConfigError, load_webapp_config
    from .webapp.auth import hash_password
    from .webapp.server import WebApp, create_server

    setup_logging(args.log_level, args.log_file)

    # IP-Allowlist aus der Konfigurationsdatei (webapp.allowed_ips)
    config_path = args.config
    if config_path is None and Path('config.yaml').exists():
        config_path = 'config.yaml'
    allowed_ips: list[str] = []
    if config_path is not None:
        try:
            allowed_ips = load_webapp_config(config_path).allowed_ips
        except ConfigError as e:
            print(f"Konfigurationsfehler: {e}", file=sys.stderr)
            return 1
    if allowed_ips:
        logger.info("IP-Allowlist aktiv (%s): %s", config_path, ', '.join(allowed_ips))

    app = WebApp(args.db, allowed_ips=allowed_ips, config_path=config_path or 'config.yaml')
    app.install_log_handler(args.log_level)

    # Bootstrap: ersten Admin anlegen, falls noch keine Benutzer existieren
    if not app.db.has_users():
        admin_username = os.environ.get('PNC_ADMIN_USERNAME') or 'admin'
        admin_password = os.environ.get('PNC_ADMIN_PASSWORD')
        generated = admin_password is None
        if generated:
            admin_password = secrets.token_urlsafe(16)
        app.db.create_user(admin_username, hash_password(admin_password), role='admin')
        if generated:
            # Generiertes Passwort nicht auf stdout/journal ausgeben, sondern in Datei (chmod 600)
            pw_file = Path(str(args.db) + '.bootstrap-password')
            fd = os.open(pw_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                f.write(f"{admin_username}:{admin_password}\n")
            print("=" * 60)
            print(f"Erster Start: Admin-Benutzer '{admin_username}' angelegt.")
            print(f"Das Passwort wurde einmalig in '{pw_file}' geschrieben (chmod 600).")
            print("Bitte nach dem ersten Login \u00e4ndern und die Datei anschlie\u00dfend l\u00f6schen!")
            print("Alternativ PNC_ADMIN_PASSWORD in der Umgebung setzen.")
            print("=" * 60)
        else:
            print(f"Erster Start: Admin-Benutzer '{admin_username}' angelegt "
                  f"(Passwort aus PNC_ADMIN_PASSWORD).")

    # TLS: CLI-Argumente haben Vorrang vor webapp.tls_* aus der config.yaml
    tls_cert = args.tls_cert or app.tls_cert or None
    tls_key = args.tls_key or app.tls_key or None
    if app.tls_enabled and not (tls_cert and tls_key):
        print("Fehler: webapp.tls_enabled ist aktiv, aber tls_cert/tls_key fehlen "
              "(config.yaml oder --tls-cert/--tls-key angeben).", file=sys.stderr)
        return 1
    if (tls_cert or tls_key) and not (tls_cert and tls_key):
        print("Fehler: --tls-cert und --tls-key m\u00fcssen gemeinsam angegeben werden.", file=sys.stderr)
        return 1

    server = create_server(app, host=args.host, port=args.port, tls_cert=tls_cert, tls_key=tls_key)
    scheme = 'https' if app.tls_enabled else 'http'
    # Hintergrund-Scheduler: auto_sync-Connectoren laufen automatisch im Scanintervall
    app.start_scheduler()
    logger.info(f"WebApp l\u00e4uft auf {scheme}://{args.host}:{args.port} (Strg+C zum Beenden)")
    print(f"WebApp erreichbar unter: {scheme}://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        logger.info("WebApp wird beendet.")
    finally:
        app.stop_scheduler()
        server.server_close()
        app.db.close()
    return 0


def cmd_init_config(args: argparse.Namespace) -> int:
    """Erstellt eine Beispiel-Konfigurationsdatei.

    Args:
        args: Die geparsten Kommandozeilen-Argumente.

    Returns:
        Exit-Code (0 = Erfolg, 1 = Fehler).
    """
    output_path = args.output or "config.example.yaml"
    try:
        create_example_config(output_path)
        print(f"Beispiel-Konfiguration erstellt: {output_path}")
        print("\nBitte passe die Datei an deine Umgebung an und benenne sie in 'config.yaml' um.")
        return 0
    except Exception as e:
        print(f"Fehler beim Erstellen der Konfiguration: {e}", file=sys.stderr)
        return 1


def create_parser() -> argparse.ArgumentParser:
    """Erstellt den Argument-Parser für die CLI.

    Returns:
        Der konfigurierte ArgumentParser.
    """
    parser = argparse.ArgumentParser(
        prog='paperless-nextcloud-connector',
        description='Synchronisiert Dokumente von Nextcloud zu Paperless-ngx. '
                    'Überwacht einen Nextcloud-Ordner und lädt neue Dateien automatisch '
                    'zu Paperless hoch. Nach erfolgreichem Upload werden die Dateien '
                    'aus Nextcloud gelöscht.',
    )
    parser.add_argument(
        '--version',
        action='version',
        version='%(prog)s ' + __version__,
    )

    subparsers = parser.add_subparsers(dest='command', help='Verfügbare Befehle')

    # Gemeinsame Argumente für Befehle, die eine Konfiguration benötigen
    def add_config_arg(p: argparse.ArgumentParser) -> None:
        p.add_argument(
            '-c', '--config',
            default=None,
            help='Pfad zur Konfigurationsdatei (Standard: config.yaml im aktuellen Verzeichnis)',
        )
        p.add_argument(
            '--connector',
            default=None,
            help='Name (oder ID) eines Connectors aus der Datenbank (--db). '
                 'Zugangsdaten und Ordner kommen dann aus dem Connector. '
                 'Ohne Angabe: globale Zugangsdaten aus der config.yaml (Legacy)',
        )
        p.add_argument(
            '--db',
            default='connector.db',
            help='Pfad zur Connector-Datenbank (Standard: connector.db)',
        )

    # watch Befehl
    watch_parser = subparsers.add_parser(
        'watch',
        help='Startet die kontinuierliche Überwachung des Nextcloud-Ordners',
    )
    add_config_arg(watch_parser)
    watch_parser.set_defaults(func=cmd_watch)

    # sync Befehl
    sync_parser = subparsers.add_parser(
        'sync',
        help='Führt eine einmalige Synchronisation durch',
    )
    add_config_arg(sync_parser)
    sync_parser.set_defaults(func=cmd_sync)

    # test Befehl
    test_parser = subparsers.add_parser(
        'test',
        help='Testet die Verbindungen zu Paperless und Nextcloud',
    )
    add_config_arg(test_parser)
    test_parser.set_defaults(func=cmd_test)

    # serve Befehl
    serve_parser = subparsers.add_parser(
        'serve',
        help='Startet die WebApp zur Konfiguration und Administration (Login, Benutzer, Connectoren, Logs)',
    )
    serve_parser.add_argument(
        '--host',
        default='127.0.0.1',
        help='Host/IP zum Binden (Standard: 127.0.0.1, nur lokal erreichbar)',
    )
    serve_parser.add_argument(
        '--port',
        type=int,
        default=8080,
        help='Port der WebApp (Standard: 8080)',
    )
    serve_parser.add_argument(
        '--db',
        default='connector.db',
        help='Pfad zur SQLite-Datenbank der WebApp (Standard: connector.db)',
    )
    serve_parser.add_argument(
        '--config',
        default=None,
        help='Pfad zur Konfigurationsdatei für die WebApp-Einstellungen '
             '(webapp.allowed_ips). Standard: config.yaml im aktuellen Verzeichnis, falls vorhanden',
    )
    serve_parser.add_argument(
        '--log-level',
        default='INFO',
        help='Log-Level der WebApp und des Log-Viewers (Standard: INFO)',
    )
    serve_parser.add_argument(
        '--log-file',
        default='',
        help='Optionale Log-Datei (zus\u00e4tzlich zur Konsole und zum Web-Log-Viewer)',
    )
    serve_parser.add_argument(
        '--tls-cert',
        default=None,
        help='TLS-Zertifikat (PEM) f\u00fcr HTTPS. Ohne Angabe wird webapp.tls_cert aus der '
             'config.yaml verwendet (Default: HTTP)',
    )
    serve_parser.add_argument(
        '--tls-key',
        default=None,
        help='TLS-Private-Key (PEM) f\u00fcr HTTPS. Ohne Angabe wird webapp.tls_key aus der '
             'config.yaml verwendet (Default: HTTP)',
    )
    serve_parser.set_defaults(func=cmd_serve)

    # connector Befehl (add/list/remove) — funktioniert auch ohne WebApp
    conn_parser = subparsers.add_parser(
        'connector',
        help='Connectoren in der Datenbank verwalten (auch ohne WebApp möglich)',
    )
    conn_sub = conn_parser.add_subparsers(dest='connector_cmd', required=True)

    conn_add = conn_sub.add_parser('add', help='Legt einen Connector in der Datenbank an')
    conn_add.add_argument('--db', default='connector.db',
                          help='Pfad zur Connector-Datenbank (Standard: connector.db)')
    conn_add.add_argument('-c', '--config', default=None,
                          help='config.yaml für URL-Defaults (base_url) und lock_base_urls')
    conn_add.add_argument('--name', required=True, help='Name des Connectors (eindeutig)')
    conn_add.add_argument('--paperless-url', default=None,
                          help='Paperless-Basis-URL (Default: paperless.base_url aus config.yaml)')
    conn_add.add_argument('--paperless-token', default=None,
                          help='Paperless API-Token (ohne Angabe: interaktive Abfrage)')
    conn_add.add_argument('--nextcloud-url', default=None,
                          help='Nextcloud-Basis-URL (Default: nextcloud.base_url aus config.yaml)')
    conn_add.add_argument('--nextcloud-username', default=None,
                          help='Nextcloud Benutzername (ohne Angabe: interaktive Abfrage)')
    conn_add.add_argument('--nextcloud-password', default=None,
                          help='Nextcloud App-Passwort (ohne Angabe: interaktive Abfrage, verdeckt)')
    conn_add.add_argument('--watch-folder', default='/',
                          help='Zu überwachender Ordner (relativ zum WebDAV-Root, Standard: /)')
    conn_add.add_argument('--tags', default='',
                          help='Paperless-Tags für Uploads, kommagetrennt (z.B. Nextcloud-Sync,Rechnung)')
    conn_add.add_argument('--no-verify-ssl', action='store_true',
                          help='SSL-Zertifikat nicht prüfen (nur im vertrauenswürdigen eigenen Netzwerk!)')
    conn_add.add_argument('--no-auto-sync', action='store_true',
                          help='Connector nicht automatisch synchronisieren (nur manuell)')
    conn_add.set_defaults(func=cmd_connector_add)

    conn_list = conn_sub.add_parser('list', help='Listet alle Connectoren (ohne Credentials)')
    conn_list.add_argument('--db', default='connector.db',
                           help='Pfad zur Connector-Datenbank (Standard: connector.db)')
    conn_list.set_defaults(func=cmd_connector_list)

    conn_remove = conn_sub.add_parser('remove', help='Entfernt einen Connector aus der Datenbank')
    conn_remove.add_argument('--db', default='connector.db',
                             help='Pfad zur Connector-Datenbank (Standard: connector.db)')
    conn_remove.add_argument('--name', required=True, help='Name des zu löschenden Connectors')
    conn_remove.add_argument('--yes', action='store_true', help='Nicht nachfragen')
    conn_remove.set_defaults(func=cmd_connector_remove)

    # init-config Befehl
    init_parser = subparsers.add_parser(
        'init-config',
        help='Erstellt eine Beispiel-Konfigurationsdatei',
    )
    init_parser.add_argument(
        '-o', '--output',
        default=None,
        help='Ausgabepfad (Standard: config.example.yaml)',
    )
    init_parser.set_defaults(func=cmd_init_config)

    return parser


def main(argv: list[str] | None = None) -> int:
    """Haupteinstiegspunkt für die CLI.

    Args:
        argv: Optionale Liste von Argumenten (Standard: sys.argv).

    Returns:
        Exit-Code (0 = Erfolg, nicht 0 = Fehler).
    """
    parser = create_parser()
    args = parser.parse_args(argv)

    if not args.command:
        parser.print_help()
        return 0

    return args.func(args)


if __name__ == '__main__':
    main()
