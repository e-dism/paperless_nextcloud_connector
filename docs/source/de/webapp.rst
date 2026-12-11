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

Beim **ersten Start** wird automatisch ein Admin-Benutzer ``admin`` angelegt.
Das Passwort wird aus der Umgebungsvariable ``PNC_ADMIN_PASSWORD`` übernommen
oder generiert und einmalig auf der Konsole ausgegeben:

.. code-block:: bash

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
- **Live-Ordnerprüfung**: Beim Eingeben des Nextcloud-Watch-Ordners wird direkt
  per WebDAV geprüft, ob der Ordner existiert (grün = existiert, rot = existiert
  nicht, gelb = Prüfung nicht möglich). Beim Speichern wird der Ordner erneut
  serverseitig geprüft; ein nicht existierender Ordner wird abgelehnt
- **Log-Einsicht**: Ringpuffer der Anwendungslogs mit Filter nach Level und
  Suchtext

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
