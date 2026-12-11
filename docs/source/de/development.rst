===========
Entwicklung
===========

Projektstruktur
===============

.. code-block:: text

   paperless_nextcloud_connector/
   ├── docs/                                   # Sphinx-Dokumentation (zweisprachig: en/ + de/)
   │   ├── Makefile                            # Build-Helfer
   │   └── source/
   │       ├── conf.py                         # Sphinx-Konfiguration
   │       ├── index.rst                       # Landing-Page (Sprachauswahl)
   │       ├── en/                             # Englische Dokumentation
   │       │   ├── index.rst                   # Hauptseite
   │       │   ├── installation.rst            # Installationsanleitung
   │       │   ├── usage.rst                   # Bedienungsanleitung
   │       │   ├── webapp.rst                  # WebApp-Dokumentation
   │       │   ├── configuration.rst           # Konfigurationsreferenz
   │       │   ├── api.rst                     # API-Referenz (autodoc)
   │       │   └── development.rst             # Entwickler-Dokumentation
   │       └── de/                             # Deutsche Dokumentation (gleiche Struktur)
   ├── src/
   │   └── paperless_nextcloud_connector/
   │       ├── __init__.py                     # Hauptmodul, Exports, main()
   │       ├── cli.py                          # Kommandozeilenschnittstelle
   │       ├── config.py                       # Konfiguration (YAML, Validierung)
   │       ├── paperless_client.py             # Paperless-ngx API Client
   │       ├── nextcloud_client.py             # Nextcloud WebDAV Client
   │       └── sync.py                         # Synchronisationslogik
   ├── tests/                                  # Tests (geplant)
   ├── pyproject.toml                          # Projekt-Konfiguration
   ├── .python-version                         # Python-Version (3.12)
   ├── config.example.yaml                     # Beispiel-Konfiguration
   └── README.md

Architektur
===========

.. code-block:: text

   ┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
   │   Nextcloud     │◄────│  SyncManager    │────►│   Paperless-ngx │
   │   (WebDAV)      │     │  (sync.py)      │     │   (REST API)    │
   │                 │     │                 │     │                 │
   │ • list_files()  │     │ • sync_once()   │     │ • upload_doc()  │
   │ • download()    │     │ • run()         │     │ • check_conn()  │
   │ • move_to_trash()│     │ • _sync_file()  │     │                 │
   └─────────────────┘     └─────────────────┘     └─────────────────┘
                                    ▲
                                    │
                           ┌────────┴────────┐
                           │   CLI (cli.py)   │
                           │  watch / sync    │
                           │  test / init     │
                           └─────────────────┘

Datenfluss einer Synchronisation
===============================

.. code-block:: text

   1. Nextcloud list_files()     → Liste aller Dateien im Watch-Ordner
   2. Filter (allowed_ext)       → Nur erlaubte Dateitypen
   3. Nextcloud download_file()  → Datei in temporäre Datei laden
   4. Paperless upload_document() → Zu Paperless hochladen (OCR läuft async)
   5. Nextcloud move_to_trash()  → Original in den Papierkorb verschieben
   6. Temp-Datei löschen         → Aufräumen

Entwicklungsumgebung einrichten
==============================

.. code-block:: bash

   # Abhängigkeiten installieren (inkl. Dev-Dependencies)
   uv sync

   # Entwicklungsumgebung aktivieren
   source .venv/bin/activate

Code-Qualität
=============

.. code-block:: bash

   # Abhängigkeiten für Entwicklung installieren
   uv add --dev ruff mypy pytest pytest-cov

   # Code formatieren
   uv run ruff format

   # Linting
   uv run ruff check --fix

   # Typprüfung
   uv run mypy src/

Tests ausführen
===============

.. code-block:: bash

   # Alle Tests
   uv run pytest

   # Mit Coverage
   uv run pytest --cov=paperless_nextcloud_connector --cov-report=html

Dokumentation bauen
===================

.. code-block:: bash

   cd docs
   make html

   # Live-Reload während der Entwicklung
   make livehtml
   # oder:
   uv run sphinx-autobuild source build/html

Code-Konventionen
================

* **Docstrings**: Google-Stil (siehe :mod:`sphinx.ext.napoleon`)
* **Type Hints**: Alle öffentlichen Funktionen und Methoden (PEP 484)
* **Formatierung**: ruff (Black-kompatibel)
* **Import-Reihenfolge**: isort-kompatibel via ruff
* **Python-Version**: 3.12+ (nutzt moderne Type-Hint-Syntax wie ``str | None``)
* **Dokumentation**: zweisprachig — jede Änderung an der Doku muss sowohl in
  ``docs/source/de/`` als auch in ``docs/source/en/`` erfolgen

Beispiel für einen Docstring
============================

.. code-block:: python

   def sync_file(self, nc_file: NextcloudFile) -> bool:
       """
       Synchronisiert eine einzelne Datei von Nextcloud zu Paperless.

       Führt den vollständigen Workflow für eine Datei aus:
       1. Herunterladen aus Nextcloud (in temporäre Datei)
       2. Hochladen zu Paperless
       3. Löschen aus Nextcloud (bei Erfolg)

       Args:
           nc_file: Die zu synchronisierende Nextcloud-Datei.

       Returns:
           ``True`` wenn die Synchronisation erfolgreich war.

       Raises:
           PaperlessError: Bei Upload-Fehlern.
           NextcloudError: Bei Download-/Lösch-Fehlern.

       Example:
           >>> sync = SyncManager(config)
           >>> success = sync._sync_file(nc_file)
           >>> print(success)
           True
       """
       ...

Dokumentation aktualisieren
===========================

Die API-Dokumentation wird automatisch aus den Docstrings generiert.
Wenn du neue Module oder Funktionen hinzufügst:

1. Vergiss nicht, aussagekräftige Docstrings zu schreiben
2. Füge neue Module in ``docs/source/de/api.rst`` und ``docs/source/en/api.rst`` hinzu:

   .. code-block:: rst

      .. automodule:: paperless_nextcloud_connector.neues_modul
         :members:
         :undoc-members:
         :show-inheritance:

3. Baue die Dokumentation neu: ``cd docs && make html``
