.. paperless-nextcloud-connector documentation master file

===========================================
paperless-nextcloud-connector Dokumentation
===========================================

Ein Python-Tool zur automatischen Synchronisation von Dokumenten
von `Nextcloud <https://nextcloud.com/>`_ zu `Paperless-ngx <https://docs.paperless-ngx.com/>`_.

**Funktionsweise:**

1. Überwachung eines konfigurierbaren Nextcloud-Ordners (via WebDAV)
2. Erkennung neuer Dateien im Ordner
3. Herunterladen der neuen Dateien aus Nextcloud
4. Hochladen der Dateien zu Paperless-ngx (inkl. OCR-Verarbeitung)
5. Löschen der Dateien aus Nextcloud nach erfolgreichem Upload

.. note::
   Diese Dokumentation ist auf Deutsch und Englisch verfügbar.
   English version: :doc:`/en/index`

.. toctree::
   :maxdepth: 2
   :caption: Inhalt:

   installation
   usage
   webapp
   configuration
   api
   development

Indizes und Tabellen
====================

* :ref:`genindex`
* :ref:`modindex`
* :ref:`search`
