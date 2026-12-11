===========
Development
===========

Project structure
=================

.. code-block:: text

   paperless_nextcloud_connector/
   ├── docs/                                   # Sphinx documentation (bilingual: en/ + de/)
   │   ├── Makefile                            # Build helper
   │   └── source/
   │       ├── conf.py                         # Sphinx configuration
   │       ├── index.rst                       # Landing page (language selection)
   │       ├── en/                             # English documentation
   │       │   ├── index.rst                   # Main page
   │       │   ├── installation.rst            # Installation guide
   │       │   ├── usage.rst                   # User guide
   │       │   ├── webapp.rst                  # WebApp documentation
   │       │   ├── configuration.rst           # Configuration reference
   │       │   ├── api.rst                     # API reference (autodoc)
   │       │   └── development.rst               # Developer documentation
   │       └── de/                             # German documentation (same structure)
   ├── src/
   │   └── paperless_nextcloud_connector/
   │       ├── __init__.py                     # Main module, exports, main()
   │       ├── cli.py                          # Command-line interface
   │       ├── config.py                       # Configuration (YAML, validation)
   │       ├── paperless_client.py             # Paperless-ngx API client
   │       ├── nextcloud_client.py             # Nextcloud WebDAV client
   │       └── sync.py                         # Synchronisation logic
   ├── tests/                                  # Tests (planned)
   ├── pyproject.toml                          # Project configuration
   ├── .python-version                         # Python version (3.12)
   ├── config.example.yaml                     # Sample configuration
   └── README.md

Architecture
============

.. code-block:: text

   ┌─────────────┐     ┌─────────────────┐     ┌───────────────┐
   │  Nextcloud  │◄────┤   SyncManager   ├────►│  Paperless-ngx │
   │  (WebDAV)   │     │   (sync.py)     │     │  (REST API)   │
   │             │     │                 │     │               │
   │ • list_files()  │   │ • sync_once()   │     │ • upload_doc()  │
   │ • download()    │   │ • run()         │     │ • check_conn()  │
   │ • move_to_trash()│  │ • _sync_file()  │     │               │
   └─────────────┘     └─────────────────┘     └───────────────┘
                          ▲
                          │
                  ┌───────┴────────┐
                  │   CLI (cli.py) │
                  │  watch / sync  │
                  │  test / init   │
                  └────────────────┘

Data flow of a synchronisation
==============================

.. code-block:: text

   1. Nextcloud list_files()     → list of all files in the watch folder
   2. Filter (allowed_ext)      → only allowed file types
   3. Nextcloud download_file()  → download file to a temporary file
   4. Paperless upload_document() → upload to Paperless (OCR runs async)
   5. Nextcloud move_to_trash()  → move the original to the trashbin
   6. Delete temp file            → clean up

Setting up the development environment
======================================

.. code-block:: bash

   # Install dependencies (incl. dev dependencies)
   uv sync

   # Activate the development environment
   source .venv/bin/activate

Code quality
============

.. code-block:: bash

   # Install development dependencies
   uv add --dev ruff mypy pytest pytest-cov

   # Format code
   uv run ruff format

   # Linting
   uv run ruff check --fix

   # Type checking
   uv run mypy src/

Running tests
=============

.. code-block:: bash

   # All tests
   uv run pytest

   # With coverage
   uv run pytest --cov=paperless_nextcloud_connector --cov-report=html

Building the documentation
==========================

.. code-block:: bash

   cd docs
   make html

   # Live reload during development
   make livehtml
   # or:
   uv run sphinx-autobuild source build/html

Code conventions
================

* **Docstrings**: Google style (see :mod:`sphinx.ext.napoleon`)
* **Type hints**: all public functions and methods (PEP 484)
* **Formatting**: ruff (Black-compatible)
* **Import order**: isort-compatible via ruff
* **Python version**: 3.12+ (uses modern type-hint syntax such as ``str | None``)
* **Documentation**: bilingual — every change to the docs must be made in
  both ``docs/source/en/`` and ``docs/source/de/``

Example docstring
=================

.. code-block:: python

   def sync_file(self, nc_file: NextcloudFile) -> bool:
       """
       Synchronises a single file from Nextcloud to Paperless.

       Runs the full workflow for one file:
       1. Download from Nextcloud (to a temporary file)
       2. Upload to Paperless
       3. Delete from Nextcloud (on success)

       Args:
           nc_file: The Nextcloud file to synchronise.

       Returns:
           ``True`` if the synchronisation was successful.

       Raises:
           PaperlessError: On upload errors.
           NextcloudError: On download/delete errors.

       Example:
           >>> sync = SyncManager(config)
           >>> success = sync._sync_file(nc_file)
           >>> print(success)
           True
       """
       ...

Updating the documentation
==========================

The API documentation is generated automatically from the docstrings.
When you add new modules or functions:

1. Don't forget to write meaningful docstrings
2. Add new modules in ``docs/source/en/api.rst`` and ``docs/source/de/api.rst``:

   .. code-block:: rst

      .. automodule:: paperless_nextcloud_connector.new_module
         :members:
         :undoc-members:
         :show-inheritance:

3. Rebuild the documentation: ``cd docs && make html``
