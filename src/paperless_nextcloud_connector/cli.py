"""
Kommandozeilenschnittstelle (CLI) für den paperless-nextcloud-connector.

Bietet Befehle zum:
- Starten der kontinuierlichen Überwachung (``watch``)
- Ausführen einer einmaligen Synchronisation (``sync``)
- Testen der Verbindungen (``test``)
- Starten der WebApp für Konfiguration & Administration (``serve``)
- Erstellen einer Beispiel-Konfiguration (``init-config``)

Example:
    paperless-nextcloud-connector watch --config config.yaml
    paperless-nextcloud-connector sync --config config.yaml
    paperless-nextcloud-connector test --config config.yaml
    paperless-nextcloud-connector serve --port 8080
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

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
        config = load_config(args.config)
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
        config = load_config(args.config)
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
        config = load_config(args.config)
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
        version='%(prog)s 0.1.0',
    )

    subparsers = parser.add_subparsers(dest='command', help='Verfügbare Befehle')

    # Gemeinsame Argumente für Befehle, die eine Konfiguration benötigen
    def add_config_arg(p: argparse.ArgumentParser) -> None:
        p.add_argument(
            '-c', '--config',
            default=None,
            help='Pfad zur Konfigurationsdatei (Standard: config.yaml im aktuellen Verzeichnis)',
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
