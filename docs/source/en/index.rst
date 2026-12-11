.. paperless-nextcloud-connector documentation master file

===========================================
paperless-nextcloud-connector Documentation
===========================================

A Python tool for automatically synchronising documents
from `Nextcloud <https://nextcloud.com/>`_ to `Paperless-ngx <https://docs.paperless-ngx.com/>`_.

**How it works:**

1. Monitoring a configurable Nextcloud folder (via WebDAV)
2. Detecting new files in the folder
3. Downloading the new files from Nextcloud
4. Uploading the files to Paperless-ngx (incl. OCR processing)
5. Deleting the files from Nextcloud after a successful upload

.. note::
   This documentation is available in English and German.
   Deutsche Version: :doc:`/de/index`

.. toctree::
   :maxdepth: 2
   :caption: Contents:

   installation
   usage
   webapp
   configuration
   api
   development

Indices and tables
==================

* :ref:`genindex`
* :ref:`modindex`
* :ref:`search`
