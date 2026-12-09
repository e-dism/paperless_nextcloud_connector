============
Installation
============

Voraussetzungen
===============

* Python 3.12 oder höher
* `uv <https://docs.astral.sh/uv/>`_ (empfohlen) oder pip
* Paperless-ngx Instanz mit API-Zugang
* Nextcloud Instanz mit WebDAV-Zugang (Standard in Nextcloud aktiviert)

Installation mit uv (empfohlen)
===============================

.. code-block:: bash

   # Repository klonen
   git clone <repository-url>
   cd paperless_nextcloud_connector

   # Abhängigkeiten installieren und virtuelle Umgebung erstellen
   uv sync

   # Entwicklungsumgebung aktivieren
   source .venv/bin/activate

Installation mit pip
====================

.. code-block:: bash

   pip install paperless-nextcloud-connector

Erste Schritte
==============

.. code-block:: bash

   # 1. Beispiel-Konfiguration erstellen
   paperless-nextcloud-connector init-config

   # 2. Konfiguration anpassen
   nano config.example.yaml
   # ... und in config.yaml umbenennen

   # 3. Umgebungsvariablen setzen (empfohlen für Passwörter/Tokens)
   export PAPERLESS_TOKEN="dein-paperless-api-token"
   export NEXTCLOUD_PASSWORD="dein-nextcloud-app-passwort"

   # 4. Verbindung testen
   paperless-nextcloud-connector test

   # 5. Kontinuierliche Überwachung starten
   paperless-nextcloud-connector watch

App-Passwort in Nextcloud erstellen
===================================

Für die WebDAV-Verbindung benötigst du ein **App-Passwort** (nicht dein
Login-Passwort):

1. In Nextcloud anmelden
2. Oben rechts auf dein Profilbild klicken → **Einstellungen**
3. Im linken Menü **Sicherheit** auswählen
4. Nach unten scrollen zu **App-Passwörter**
5. Einen Namen eingeben (z.B. "paperless-connector") und auf **Neues App-Passwort erstellen** klicken
6. Das angezeigte Passwort kopieren und in der Konfiguration verwenden

API-Token in Paperless-ngx erstellen
=====================================

1. In Paperless-ngx anmelden
2. Oben rechts auf dein Profilbild klicken → **Mein Profil**
3. Zum Abschnitt **API-Authentifizierungstoken** scrollen
4. Auf **Erstellen** klicken
5. Das Token kopieren und in der Konfiguration verwenden

.. note::

   **Selbstsignierte Zertifikate im lokalen Netzwerk**

   Wenn Nextcloud oder Paperless-ngx mit einem selbstsignierten Zertifikat
   betrieben werden (z.B. auf einer lokalen IP wie ``192.168.x.x``), schlägt
   die SSL-Verifizierung fehl. Setze in der ``config.yaml``:

   .. code-block:: yaml

      nextcloud:
        verify_ssl: false

   .. warning::

      ``verify_ssl: false`` deaktiviert die Zertifikatsprüfung und ist nur
      für lokale Netzwerke mit selbstsignierten Zertifikaten empfohlen.

Dokumentation lokal bauen
==========================

.. code-block:: bash

   # In das docs-Verzeichnis wechseln
   cd docs

   # HTML-Dokumentation bauen
   make html

   # Ergebnis im Browser öffnen
   xdg-open build/html/index.html
