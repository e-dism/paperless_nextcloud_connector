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

   # Paperless-ngx connection
   paperless:
     # Base URL of your Paperless-ngx instance
     base_url: "https://paperless.example.com"
     # API token (Paperless-ngx → Profile → API authentication token)
     token: "${PAPERLESS_TOKEN}"
     # HTTP timeout in seconds
     timeout: 30

   # Nextcloud connection
   nextcloud:
     # Base URL of your Nextcloud instance
     base_url: "https://cloud.example.com"
     # Your Nextcloud username
     username: "your-username"
     # App password (Nextcloud → Settings → Security → App passwords)
     password: "${NEXTCLOUD_PASSWORD}"
     # Folder to watch (relative to the WebDAV root)
     watch_folder: "/Paperless-Uploads"
     # HTTP timeout in seconds
     timeout: 30
     # Verify the SSL certificate (set to false for self-signed certificates on the local network)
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
     - string (required)
     - API token for authentication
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
   * - ``username``
     - string (required)
     - Nextcloud username
   * - ``password``
     - string (required)
     - App password (not the login password!)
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

Sensitive data (tokens, passwords) should not be stored directly in the
configuration file but set via environment variables:

.. code-block:: bash

   export PAPERLESS_TOKEN="your-paperless-api-token"
   export NEXTCLOUD_PASSWORD="your-nextcloud-app-password"

In the configuration you then use:

.. code-block:: yaml

   paperless:
     base_url: "https://paperless.example.com"
     token: "${PAPERLESS_TOKEN}"

   nextcloud:
     base_url: "https://cloud.example.com"
     username: "your-username"
     password: "${NEXTCLOUD_PASSWORD}"

.. note::

   The ``${VARIABLE}`` syntax is supported. If a variable is not set,
   an error is raised.
