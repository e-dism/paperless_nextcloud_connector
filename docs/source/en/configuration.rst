=============
Configuration
=============

The connector uses a YAML configuration file.

Creating the configuration file
===============================

.. code-block:: bash

   paperless-nextcloud-connector init-config
   mv config.example.yaml config.yaml

Full example
============

.. code-block:: yaml

   # Paperless-ngx connection — server address ONLY. Credentials (API token)
   # live per connector in the database (connector.db), not here!
   # Create a connector: paperless-nextcloud-connector connector add --name NAME
   paperless:
     base_url: "https://paperless.example.com"
     # HTTP timeout in seconds
     timeout: 30

   # Nextcloud connection — server address ONLY. Username/app password live per
   # connector in the database (connector.db), not here!
   nextcloud:
     base_url: "https://cloud.example.com"
     # Folder to watch (relative to the WebDAV root, connector default)
     watch_folder: "/Paperless-Uploads"
     # HTTP timeout in seconds
     timeout: 30
     # Verify SSL certificate (set to false for self-signed certificates on the local network)
     verify_ssl: true

   # Synchronisation settings
   sync:
     # Interval in seconds between folder checks
     poll_interval: 10
     # Move the file to the Nextcloud trashbin after a successful upload
     move_to_trash_after_upload: true
     # Allowed file extensions (everything else is ignored)
     allowed_extensions:
       - ".pdf"
       - ".png"
       - ".jpg"
       - ".jpeg"
       - ".tiff"
     # Create tags in Paperless automatically
     create_tags: true

   # Logging
   logging:
     # Log level: DEBUG, INFO, WARNING, ERROR
     level: "INFO"
     # Log file (empty = console only)
     file: ""

Configuration reference
=======================

paperless
---------

.. list-table::
   :header-rows: 1
   :widths: 20 15 65

   * - Field
     - Type
     - Description
   * - ``base_url``
     - string (required)
     - Base URL of the Paperless-ngx instance
   * - ``token``
     - string (deprecated)
     - removed — the API token lives per connector in the database (``connector add`` / web app)
   * - ``timeout``
     - integer
     - HTTP timeout in seconds (default: 30)

nextcloud
---------

.. list-table::
   :header-rows: 1
   :widths: 20 15 65

   * - Field
     - Type
     - Description
   * - ``base_url``
     - string (required)
     - Base URL of the Nextcloud instance
   * - ``username`` / ``password``
     - string (deprecated)
     - removed — Nextcloud username and app password live per connector in the
       database (``connector add`` / web app), no longer in config.yaml
   * - ``watch_folder``
     - string (required)
     - Folder to watch (relative to the WebDAV root)
   * - ``timeout``
     - integer
     - HTTP timeout in seconds (default: 30)
   * - ``verify_ssl``
     - boolean
     - Verify the SSL certificate (default: true). Set to ``false`` for self-signed certificates on the local network.

sync
----

.. list-table::
   :header-rows: 1
   :widths: 25 15 60

   * - Field
     - Type
     - Description
   * - ``poll_interval``
     - integer
     - Seconds between folder checks (default: 10)
   * - ``move_to_trash_after_upload``
     - boolean
     - Move the file to the Nextcloud trashbin after a successful upload (default: true)
   * - ``allowed_extensions``
     - list[string]
     - Allowed file extensions (default: [.pdf, .png, .jpg, .jpeg, .tiff])
   * - ``create_tags``
     - boolean
     - Create tags in Paperless automatically (default: true)

logging
-------

.. list-table::
   :header-rows: 1
   :widths: 15 15 70

   * - Field
     - Type
     - Description
   * - ``level``
     - string
     - Log level: DEBUG, INFO, WARNING, ERROR (default: INFO)
   * - ``file``
     - string
     - Path to the log file (empty = console only)

webapp (optional)
-----------------

Settings for the web app (command ``serve``). This section is optional and is
only evaluated by ``serve`` — ``watch``/``sync``/``test`` ignore it.

.. list-table::
   :header-rows: 1
   :widths: 20 15 65

   * - Field
     - Type
     - Description
   * - ``allowed_ips``
     - list[string]
     - Allowed IP addresses/networks (CIDR) for access to the web app.
       Empty = no IP restriction. Examples: ``["127.0.0.1", "192.168.1.0/24", "::1"]``
   * - ``lock_base_urls``
     - boolean
     - Lock base URLs system-wide (default: false). In the connector form,
       paperless.base_url / nextcloud.base_url are then shown read-only.

Environment variables
=====================

Credentials in the database
===========================

API token, Nextcloud username and app password are **no longer** kept in
config.yaml — they live per connector in the SQLite database (``connector.db``,
encrypted at rest). config.yaml only contains server addresses (``base_url``)
and global settings (sync, logging, webapp).

Create a connector via CLI (works without the web app)::

   paperless-nextcloud-connector connector add --name my-connector \
       --paperless-token "$PAPERLESS_TOKEN" --nextcloud-username your-username \
       --nextcloud-password "$NEXTCLOUD_PASSWORD" --watch-folder /Paperless-Uploads

or conveniently in the web app (``serve``). Then run
``sync --connector my-connector`` or ``watch --connector my-connector``.

.. note::

   The ``${VARIABLE}`` syntax is still supported in config.yaml (e.g. for
   ``base_url``). If a variable is not set, an error is raised.
