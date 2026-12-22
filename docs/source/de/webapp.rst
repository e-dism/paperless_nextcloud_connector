=======
WebApp
=======

Für die einfache Konfiguration und Administration gibt es eine WebApp mit Login.
Sie läuft lokal (Standard: ``127.0.0.1:8080``) und benötigt keine zusätzlichen
Abhängigkeiten (nur Python-Standardbibliothek).

Starten
=======

.. code-block:: bash

   paperless-nextcloud-connector serve
   paperless-nextcloud-connector serve --host 0.0.0.0 --port 8080 --db /pfad/zu/connector.db

Beim **ersten Start** wird automatisch ein Admin-Benutzer angelegt. Name und
Passwort werden aus den Umgebungsvariablen ``PNC_ADMIN_USERNAME`` (Standard:
``admin``) und ``PNC_ADMIN_PASSWORD`` übernommen; das Passwort wird generiert
und einmalig auf der Konsole ausgegeben, falls die Variable fehlt:

.. code-block:: bash

   export PNC_ADMIN_USERNAME="admin"
   export PNC_ADMIN_PASSWORD="mein-admin-passwort"
   paperless-nextcloud-connector serve

Funktionen
===========

- **Login/Logout** mit passwortgeschütztem Session-Cookie (PBKDF2-Hashing, CSRF-Schutz)
- **Benutzerverwaltung** (nur Admins): Benutzer anlegen, Rolle festlegen
  (``admin`` oder ``user``), Passwort zurücksetzen, Benutzer löschen
- **Connectoren**: Zugangsdaten für Nextcloud und Paperless-ngx je Benutzer
  - *Admins* können Connectoren für beliebige Benutzer anlegen und bearbeiten
  - *Benutzer* können Connectoren nur für sich selbst anlegen und bearbeiten
- **Eigene Einstellungen**: Jeder Benutzer legt seinen Nextcloud-Watch-Ordner
  und die Paperless-Tags selbst fest
- **Hinweis-Popups**: „?“ neben API-Token und App-Passwort öffnet ein Popup mit Schritt-für-Schritt-Anleitung
  zum Erstellen des Tokens (Paperless-ngx) bzw. App-Passworts (Nextcloud)
- **SSL-Prüfung pro Connector** (Checkbox „SSL-Zertifikat prüfen“): deaktivierbar bei selbstsignierten Zertifikaten; Fehlermeldungen unterscheiden jetzt SSL-/DNS-/Port-/Erreichbarkeits-Probleme
- **Verbindung testen**: Button im Connector-Formular prüft Paperless, Nextcloud und den Watch-Ordner
  mit den eingegebenen Daten und nennt bei Fehlern die konkrete Ursache (Auth, Erreichbarkeit, fehlender Ordner)
- **Live-Ordnerprüfung**: Beim Eingeben des Nextcloud-Watch-Ordners wird direkt
  per WebDAV geprüft, ob der Ordner existiert (grün = existiert, rot = existiert
  nicht, gelb = Prüfung nicht möglich). Fehlt der Ordner, bietet die Live-Prüfung
  einen Button „Pfad jetzt anlegen" (legt ihn per MKCOL rekursiv in Nextcloud an);
  beim Speichern wird ein fehlender Ordner automatisch angelegt statt abgelehnt
- **Log-Einsicht**: Ringpuffer der Anwendungslogs mit Filter nach Level und
  Suchtext
- **Sync-Verlauf** (Tab „Sync-Verlauf“): Jeder Benutzer sieht ausschließlich
  seine eigenen Synchronisationsläufe (serverseitig erzwungen); Admins sehen
  alle Läufe inkl. Benutzer-Filter. Pro Connector kann eine einmalige
  Synchronisation über „Sync starten“ ausgelöst werden; jeder Lauf wird mit
  Status, Statistiken und Fehlern protokolliert. Die Liste ist serverseitig
  filterbar nach Connector, Auslöser (automatisch/manuell) und Status
- **Sprache (DE/EN)**: rechts oben in der Kopfzeile neben „Abmelden“ kann per Dropdown
  zwischen Deutsch und Englisch gewechselt werden. Standard ist **Englisch**. Die Wahl
  wird pro Benutzer persistent gespeichert (auch nach dem Logout für den nächsten Login);
  zusätzlich wird ein Cookie gesetzt, damit die Login-Seite die zuletzt gewählte Sprache verwendet
- **Automatischer Sync**: Connectoren synchronisieren standardmäßig automatisch im
  konfigurierten Scanintervall (`sync.poll_interval` in der `config.yaml`); pro
  Connector über die Checkbox „Automatisch synchronisieren“ abschaltbar (dann nur
  manuell über „Sync starten“). Der Auslöser („automatisch“ / „manuell (WebApp)“)
  ist im Sync-Verlauf sichtbar
- **Konfiguration** (Tab „Konfiguration“, nur Admins): systemweite `config.yaml`
  als **strukturiertes Formular** bearbeiten — jede Variable als eigenes Eingabefeld
  mit Bezeichnung/Beschreibung ( gruppiert nach paperless / nextcloud / sync /
  logging / webapp; Checkboxen für Booleans, Zahlenfelder, Listen als kommagetrennt).
  Unbekannte Schlüssel der Datei bleiben erhalten; das Roh-YAML ist aufklappbar
  einsehbar. Speichern: atomar, YAML-validiert, ungültige Zahlen werden abgelehnt.
  Nicht-Admins erhalten 403

Rollen und Berechtigungen
==========================

.. list-table::
   :header-rows: 1

   * - Aktion
     - Admin
     - Benutzer
   * - Benutzer anlegen/bearbeiten/löschen
     - ja
     - nein
   * - Connector für andere anlegen
     - ja
     - nein
   * - Connector für sich selbst anlegen
     - ja
     - ja
   * - Connector bearbeiten/löschen (eigene)
     - ja
     - ja
   * - Connector bearbeiten/löschen (fremde)
     - ja
     - nein
   * - Nextcloud-Ordner & Paperless-Tags festlegen
     - ja (eigene)
     - ja (eigene)
   * - Logs einsehen
     - ja
     - ja
   * - Eigenen Sync-Verlauf einsehen
     - ja
     - ja (nur eigene)
   * - Alle Sync-Verläufe einsehen
     - ja
     - nein
   * - config.yaml systemweit bearbeiten
     - ja
     - nein

IP-Zugriffsbeschränkung
=======================

Über den optionalen Abschnitt ``webapp`` in der Konfigurationsdatei lässt sich
einschränken, welche IP-Adressen auf die WebApp zugreifen dürfen
(``serve`` liest automatisch ``config.yaml`` im aktuellen Verzeichnis, oder
mit ``--config /pfad/zu/config.yaml``):

.. code-block:: yaml

   webapp:
     # Erlaubte IPs/Netzwerke (CIDR). Leer = keine Einschränkung.
     allowed_ips:
       - "127.0.0.1"
       - "192.168.1.0/24"
       - "::1"

Nicht freigeschaltete Clients erhalten ``403 - Zugriff verweigert``, bevor
irgendeine andere Verarbeitung stattfindet. Ohne ``allowed_ips`` gibt es
keine IP-Einschränkung (der Zugriff ist dann über den gebundenen Host
``--host`` steuerbar).

Systemweite Basis-URLs (URL-Sperre)
====================================

Admins können in der `config.yaml` (Tab **Konfiguration**, Sektion *WebApp*) die
Checkbox **„Basis-URLs systemweit festlegen"** (`webapp.lock_base_urls: true`)
aktivieren. Ist sie gesetzt, gelten `paperless.base_url` und `nextcloud.base_url`
systemweit:

- Im Connector-Formular (anlegen **und** bearbeiten) werden beide Adressen
  **weiterhin angezeigt**, sind aber **schreibgeschützt** (disabled) mit dem
  Hinweis „Systemweit vorgegeben — nicht änderbar"
- Serverseitig werden übermittelte URL-Werte ignoriert und durch die systemweiten
  Adressen ersetzt (auch bei Verbindungstest und Live-Ordnerprüfung)
- Ohne die Checkbox bleiben die Felder frei editierbar

Die Allowlist ist auch direkt über die WebApp konfigurierbar: Admins
bearbeiten die ``config.yaml`` im Tab **Konfiguration** — Änderungen an
``webapp.allowed_ips`` werden beim Speichern sofort neu geladen und sind
**ohne Neustart** wirksam. Achtung: eine Allowlist, die die eigene IP nicht
enthält, sperrt den aktuellen Admin sofort aus.

Sicherheit
==========

- Passwörter werden mit PBKDF2-HMAC-SHA256 (600.000 Iterationen) gehasht
- Sessions laufen nach 12 Stunden ab, Cookie ist ``HttpOnly`` und ``SameSite=Lax``
- Alle Formular-POSTs sind gegen CSRF geschützt
- Die WebApp bindet standardmäßig nur an ``127.0.0.1`` (Loopback). Für Zugriff
  aus dem Netzwerk ``--host 0.0.0.0`` setzen, dabei ``webapp.allowed_ips``
  konfigurieren und idealerweise hinter einen Reverse Proxy mit TLS legen
- Die SQLite-Datenbank (``connector.db``) enthält die Zugangsdaten und wird
  nicht in Git committed (siehe ``.gitignore``)

Rechts oben im Tab „Konfiguration“ gibt es den Button **„Auf Updates prüfen“**: Er vergleicht den lokalen Stand per `git fetch` mit `origin/main` und meldet, ob eine neue Version vorliegt (oder bereits aktuell). Daneben gibt es den Button **„Update installieren“**: Er prüft zuerst, ob ein Update vorliegt, und führt dann `deploy/update` im Hintergrund aus (inkl. Service-Neustart, sofern `update.on_update: restart` gesetzt ist).
