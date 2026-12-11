=====
Usage
=====

Overview of commands
====================

.. code-block:: text

   paperless-nextcloud-connector <command> [options]

   Commands:
     watch         Start continuous monitoring
     sync          Run a one-off synchronisation
     test          Test the connections
     init-config   Create a sample configuration

Continuous monitoring (watch)
===============================

The main mode: monitors the configured Nextcloud folder and
synchronises new files automatically.

.. code-block:: bash

   # Default: uses config.yaml in the current directory
   paperless-nextcloud-connector watch

   # With an alternative configuration
   paperless-nextcloud-connector watch --config /path/to/config.yaml

   # Stop with Ctrl+C

One-off synchronisation (sync)
===============================

Runs a single synchronisation and then exits.
Useful for cron jobs or manual tests.

.. code-block:: bash

   paperless-nextcloud-connector sync
   paperless-nextcloud-connector sync --config my-config.yaml

Testing the connection (test)
==============================

Checks whether both connections (Paperless and Nextcloud) work.

.. code-block:: bash

   paperless-nextcloud-connector test

Creating the configuration (init-config)
========================================

Creates a commented sample configuration.

.. code-block:: bash

   paperless-nextcloud-connector init-config
   paperless-nextcloud-connector init-config --output my-config.yaml

Programmatic usage
==================

.. code-block:: python

   from paperless_nextcloud_connector import load_config, SyncManager

   # Load the configuration
   config = load_config("config.yaml")

   # Create a SyncManager
   sync = SyncManager(config)

   # Test the connections
   sync.connect()

   # One-off synchronisation
   result = sync.sync_once()
   print(f"Processed: {result.processed}")
   print(f"Uploaded: {result.uploaded}")
   print(f"Moved to trash: {result.moved_to_trash}")
   print(f"Failed: {result.failed}")

   # Clean up
   sync.close()

Continuous monitoring (programmatic)
======================================

.. code-block:: python

   import threading
   from paperless_nextcloud_connector import load_config, SyncManager

   config = load_config("config.yaml")
   sync = SyncManager(config)
   sync.connect()

   # Stop event for a clean shutdown
   stop_event = threading.Event()

   try:
       sync.run(stop_event=stop_event)
   except KeyboardInterrupt:
       stop_event.set()
       sync.stop()

   sync.close()

Running as a systemd service
============================

Example file ``/etc/systemd/system/paperless-connector.service``:

.. code-block:: ini

   [Unit]
   Description=Paperless-Nextcloud Connector
   After=network.target

   [Service]
   Type=simple
   User=your-user
   WorkingDirectory=/path/to/paperless_nextcloud_connector
   Environment="PAPERLESS_TOKEN=your-token"
   Environment="NEXTCLOUD_PASSWORD=your-password"
   ExecStart=/path/to/paperless_nextcloud_connector/.venv/bin/paperless-nextcloud-connector watch
   Restart=always
   RestartSec=10

   [Install]
   WantedBy=multi-user.target

Enable it:

.. code-block:: bash

   sudo systemctl daemon-reload
   sudo systemctl enable paperless-connector
   sudo systemctl start paperless-connector
   sudo systemctl status paperless-connector
   # Show logs:
   sudo journalctl -u paperless-connector -f
