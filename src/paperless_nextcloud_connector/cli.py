"""
Kommandozeilenschnittstelle (CLI) für den paperless-nextcloud-connector.

Bietet Befehle zum:
- Starten der kontinuierlichen Überwachung (``watch``)
- Ausführen einer einmaligen Synchronisation (``sync``)
- Testen der Verbindungen (``test``)
- Erstellen einer Beispiel-Konfiguration (``init-config``)

Example:
    paperless-nextcloud-connector watch --config config.yaml
    paperless-nextcloud-connector sync --config config.yaml
    paperless-nextcloud-connector test --config config.yaml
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
