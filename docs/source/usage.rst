=========
Verwendung
=========

Übersicht der Befehle
=====================

.. code-block:: text

   paperless-nextcloud-connector <befehl> [optionen]

   Befehle:
     watch         Kontinuierliche Überwachung starten
     sync          Einmalige Synchronisation durchführen
     test          Verbindungen testen
     init-config   Beispiel-Konfiguration erstellen

Kontinuierliche Überwachung (watch)
===================================

Der Hauptmodus: überwacht den konfigurierten Nextcloud-Ordner und
synchronisiert neue Dateien automatisch.

.. code-block:: bash

   # Standard: verwendet config.yaml im aktuellen Verzeichnis
   paperless-nextcloud-connector watch

   # Mit alternativer Konfiguration
   paperless-nextcloud-connector watch --config /pfad/zu/config.yaml

   # Beenden mit Strg+C

Einmalige Synchronisation (sync)
=================================

Führt eine einzelne Synchronisation durch und beendet sich danach.
Nützlich für Cron-Jobs oder manuelle Tests.

.. code-block:: bash

   paperless-nextcloud-connector sync
   paperless-nextcloud-connector sync --config meine-config.yaml

Verbindung testen (test)
========================

Prüft, ob beide Verbindungen (Paperless und Nextcloud) funktionieren.

.. code-block:: bash

   paperless-nextcloud-connector test

Konfiguration erstellen (init-config)
=====================================

Erstellt eine kommentierte Beispiel-Konfiguration.

.. code-block:: bash

   paperless-nextcloud-connector init-config
   paperless-nextcloud-connector init-config --output meine-config.yaml

Programmatische Nutzung
=======================

.. code-block:: python

   from paperless_nextcloud_connector import load_config, SyncManager

   # Konfiguration laden
   config = load_config("config.yaml")

   # SyncManager erstellen
   sync = SyncManager(config)

   # Verbindungen testen
   sync.connect()

   # Einmalige Synchronisation
   result = sync.sync_once()
   print(f"Verarbeitet: {result.processed}")
   print(f"Hochgeladen: {result.uploaded}")
   print(f"Papierkorb: {result.moved_to_trash}")
   print(f"Fehlgeschlagen: {result.failed}")

   # Aufräumen
   sync.close()

Kontinuierliche Überwachung (programmatisch)
=============================================

.. code-block:: python

   import threading
   from paperless_nextcloud_connector import load_config, SyncManager

   config = load_config("config.yaml")
   sync = SyncManager(config)
   sync.connect()

   # Stop-Event für sauberes Beenden
   stop_event = threading.Event()

   try:
       sync.run(stop_event=stop_event)
   except KeyboardInterrupt:
       stop_event.set()
       sync.stop()

   sync.close()

Als systemd-Service betreiben
=============================

Beispieldatei ``/etc/systemd/system/paperless-connector.service``:

.. code-block:: ini

   [Unit]
   Description=Paperless-Nextcloud Connector
   After=network.target

   [Service]
   Type=simple
   User=dein-benutzer
   WorkingDirectory=/pfad/zu/paperless_nextcloud_connector
   Environment="PAPERLESS_TOKEN=dein-token"
   Environment="NEXTCLOUD_PASSWORD=dein-passwort"
   ExecStart=/pfad/zu/paperless_nextcloud_connector/.venv/bin/paperless-nextcloud-connector watch
   Restart=always
   RestartSec=10

   [Install]
   WantedBy=multi-user.target

Aktivieren:

.. code-block:: bash

   sudo systemctl daemon-reload
   sudo systemctl enable paperless-connector
   sudo systemctl start paperless-connector
   sudo systemctl status paperless-connector
   # Logs anzeigen:
   sudo journalctl -u paperless-connector -f
