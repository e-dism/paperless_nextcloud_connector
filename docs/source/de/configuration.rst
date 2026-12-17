==============
Konfiguration
==============

Der Connector verwendet eine YAML-Konfigurationsdatei.

Konfigurationsdatei erstellen
==============================

.. code-block:: bash

   paperless-nextcloud-connector init-config
   mv config.example.yaml config.yaml

Vollständiges Beispiel
======================

.. code-block:: yaml

   # Paperless-ngx Verbindung — NUR die Serveradresse. Zugangsdaten (API-Token)
   # liegen pro Connector in der Datenbank (connector.db), nicht hier!
   # Connector anlegen: paperless-nextcloud-connector connector add --name NAME
   paperless:
     base_url: "https://paperless.example.com"
     # HTTP-Timeout in Sekunden
     timeout: 30

   # Nextcloud Verbindung — NUR die Serveradresse. Benutzername/App-Passwort
   # liegen pro Connector in der Datenbank (connector.db), nicht hier!
   nextcloud:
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
     # Erlaubte IPs/Netzwerke (CIDR) für den Zugriff auf die WebApp (leer = keine Einschränkung)
     allowed_ips: []

Konfigurationsreferenz
======================

paperless
---------

.. list-table::
   :header-rows: 1
   :widths: 20 15 65

   * - Feld
     - Typ
     - Beschreibung
   * - ``base_url``
     - string (Pflicht)
     - Basis-URL der Paperless-ngx Instanz
   * - ``token``
     - string (veraltet)
     - entfällt — API-Token liegt pro Connector in der Datenbank (``connector add`` / WebApp)
   * - ``timeout``
     - integer
     - HTTP-Timeout in Sekunden (Standard: 30)

nextcloud
---------

.. list-table::
   :header-rows: 1
   :widths: 20 15 65

   * - Feld
     - Typ
     - Beschreibung
   * - ``base_url``
     - string (Pflicht)
     - Basis-URL der Nextcloud Instanz
   * - ``username`` / ``password``
     - string (veraltet)
     - entfallen — Nextcloud-Benutzername und App-Passwort liegen pro Connector in der
       Datenbank (``connector add`` / WebApp), nicht mehr in der config.yaml
   * - ``watch_folder``
     - string (optional)
     - Default-Ordner (relativ zum WebDAV-Root); pro Connector in der Datenbank änderbar
   * - ``timeout``
     - integer
     - HTTP-Timeout in Sekunden (Standard: 30)
   * - ``verify_ssl``
     - boolean
     - SSL-Zertifikat prüfen (Standard: true). Bei selbstsignierten Zertifikaten im lokalen Netzwerk auf ``false`` setzen.

sync
----

.. list-table::
   :header-rows: 1
   :widths: 25 15 60

   * - Feld
     - Typ
     - Beschreibung
   * - ``poll_interval``
     - integer
     - Sekunden zwischen Ordner-Prüfungen (Standard: 10)
   * - ``move_to_trash_after_upload``
     - boolean
     - Datei nach erfolgreichem Upload in den Papierkorb (Trashbin) der Nextcloud verschieben (Standard: true)
   * - ``allowed_extensions``
     - list[string]
     - Erlaubte Dateierweiterungen (Standard: [.pdf, .png, .jpg, .jpeg, .tiff])
   * - ``create_tags``
     - boolean
     - Tags in Paperless automatisch anlegen (Standard: true)

logging
-------

.. list-table::
   :header-rows: 1
   :widths: 15 15 70

   * - Feld
     - Typ
     - Beschreibung
   * - ``level``
     - string
     - Log-Level: DEBUG, INFO, WARNING, ERROR (Standard: INFO)
   * - ``file``
     - string
     - Pfad zur Log-Datei (leer = nur Konsole)

webapp (optional)
-----------------

Einstellungen für die WebApp (Befehl ``serve``). Dieser Abschnitt ist optional
und wird nur von ``serve`` ausgewertet — ``watch``/``sync``/``test`` ignorieren ihn.

.. list-table::
   :header-rows: 1
   :widths: 20 15 65

   * - Feld
     - Typ
     - Beschreibung
   * - ``allowed_ips``
     - list[string]
     - Erlaubte IP-Adressen/Netzwerke (CIDR) für den Zugriff auf die WebApp.
       Leer = keine IP-Einschränkung. Beispiele: ``["127.0.0.1", "192.168.1.0/24", "::1"]``
   * - ``lock_base_urls``
     - boolean
     - Basis-URLs systemweit festlegen (Standard: false). Im Connector-Formular
       werden paperless.base_url / nextcloud.base_url dann schreibgeschützt angezeigt.

Umgebungsvariablen
==================

Zugangsdaten in der Datenbank
==============================

API-Token, Nextcloud-Benutzername und App-Passwort werden **nicht mehr** in der
config.yaml gepflegt, sondern pro Connector in der SQLite-Datenbank
(``connector.db``, Credentials verschlüsselt at rest). Die config.yaml enthält
nur noch Serveradressen (``base_url``) und globale Einstellungen (sync, logging,
webapp).

Connector anlegen — per CLI (funktioniert auch ohne WebApp)::

   paperless-nextcloud-connector connector add --name mein-connector \
       --paperless-token "$PAPERLESS_TOKEN" --nextcloud-username dein-benutzername \
       --nextcloud-password "$NEXTCLOUD_PASSWORD" --watch-folder /Paperless-Uploads

oder komfortabel in der WebApp (``serve``). Ausführen dann mit
``sync --connector mein-connector`` bzw. ``watch --connector mein-connector``.

.. note::

   Die Syntax ``${VARIABLE}`` wird in der config.yaml weiterhin für ``base_url``
   unterstützt. Wenn eine Variable nicht gesetzt ist, wird ein Fehler ausgegeben.
