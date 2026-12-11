============
Installation
============

Requirements
============

* Python 3.12 or higher
* `uv <https://docs.astral.sh/uv/>`_ (recommended) or pip
* Paperless-ngx instance with API access
* Nextcloud instance with WebDAV access (enabled by default in Nextcloud)

Installation with uv (recommended)
===================================

.. code-block:: bash

   # Clone the repository
   git clone <repository-url>
   cd paperless_nextcloud_connector

   # Install dependencies and create a virtual environment
   uv sync

   # Activate the development environment
   source .venv/bin/activate

Installation with pip
=====================

.. code-block:: bash

   pip install paperless-nextcloud-connector

First steps
===========

.. code-block:: bash

   # 1. Create a sample configuration
   paperless-nextcloud-connector init-config

   # 2. Adjust the configuration
   nano config.example.yaml
   # ... and rename it to config.yaml

   # 3. Set environment variables (recommended for passwords/tokens)
   export PAPERLESS_TOKEN="your-paperless-api-token"
   export NEXTCLOUD_PASSWORD="your-nextcloud-app-password"

   # 4. Test the connection
   paperless-nextcloud-connector test

   # 5. Start continuous monitoring
   paperless-nextcloud-connector watch

Creating an app password in Nextcloud
=====================================

For the WebDAV connection you need an **app password** (not your
login password):

1. Log in to Nextcloud
2. Click your profile picture in the top right → **Settings**
3. Select **Security** in the left-hand menu
4. Scroll down to **App passwords**
5. Enter a name (e.g. "paperless-connector") and click **Create new app password**
6. Copy the displayed password and use it in the configuration

Creating an API token in Paperless-ngx
=======================================

1. Log in to Paperless-ngx
2. Click your profile picture in the top right → **My profile**
3. Scroll to the **API authentication token** section
4. Click **Create**
5. Copy the token and use it in the configuration

.. note::

   **Self-signed certificates on the local network**

   If Nextcloud or Paperless-ngx is running with a self-signed certificate
   (e.g. on a local IP such as ``192.168.x.x``), SSL verification fails.
   Set the following in ``config.yaml``:

   .. code-block:: yaml

      nextcloud:
        verify_ssl: false

   .. warning::

      ``verify_ssl: false`` disables certificate verification and is only
      recommended for local networks with self-signed certificates.

Building the documentation locally
====================================

.. code-block:: bash

   # Change into the docs directory
   cd docs

   # Build the HTML documentation
   make html

   # Open the result in a browser
   xdg-open build/html/index.html
