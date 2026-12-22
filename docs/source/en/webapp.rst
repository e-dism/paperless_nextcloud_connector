=======
WebApp
=======

For simple configuration and administration there is a web app with login.
It runs locally (default: ``127.0.0.1:8080``) and requires no additional
dependencies (Python standard library only).

Starting
========

.. code-block:: bash

   paperless-nextcloud-connector serve
   paperless-nextcloud-connector serve --host 0.0.0.0 --port 8080 --db /path/to/connector.db

On **first start** an admin user ``admin`` is created automatically.
The password is taken from the environment variable ``PNC_ADMIN_PASSWORD``
or generated and printed to the console once:

.. code-block:: bash

   export PNC_ADMIN_PASSWORD="my-admin-password"
   paperless-nextcloud-connector serve

Features
========

- **Login/logout** with a password-protected session cookie (PBKDF2 hashing, CSRF protection)
- **User management** (admins only): create users, set the role
  (``admin`` or ``user``), reset passwords, delete users
- **Connectors**: credentials for Nextcloud and Paperless-ngx per user
  - *Admins* can create and edit connectors for any user
  - *Users* can only create and edit connectors for themselves
- **Own settings**: each user sets their own Nextcloud watch folder
  and Paperless tags
- **Log view**: ring buffer of the application logs with filter by level
  and search text
- **Hint popups**: “?” next to API token and app password opens a popup with step-by-step
  instructions for creating the token (Paperless-ngx) or app password (Nextcloud)
- **Per-connector SSL check** (checkbox "verify SSL certificate"): can be disabled for self-signed certificates; error messages now distinguish SSL / DNS / port / reachability issues
- **Test connection**: button in the connector form checks Paperless, Nextcloud and the watch folder
  with the entered data and names the concrete cause on errors (auth, reachability, missing folder)
- **Live folder check**: when entering the Nextcloud watch folder, it is
  checked directly via WebDAV whether the folder exists (green = exists,
  red = does not exist, yellow = check not possible). If the folder is missing, the live check
  offers a "create path now" button (creates it via MKCOL, recursive, in Nextcloud);
  on save, a missing folder is created automatically instead of being rejected
- **Sync history** (tab "Sync history"): each user sees exclusively their
  own synchronisation runs (enforced server-side); admins see all runs
  including a user filter. A one-off sync can be triggered per connector via
  "Start sync"; every run is logged with status, statistics and errors.
  The list can be filtered server-side by connector, trigger (automatic/manual)
  and status
- **Language (DE/EN)**: a dropdown at the top right of the header, next to "Logout",
  switches between German and English. Default is **English**. The choice is stored
  persistently per user (also kept after logout for the next login); a cookie is also
  set so the login page uses the last selected language
- **Automatic sync**: connectors sync automatically at the configured scan interval
  (`sync.poll_interval` in `config.yaml`) by default; can be disabled per connector
  via the "Synchronize automatically" checkbox (then manual only via "Start sync").
  The trigger ("automatic" / "manual (webapp)") is visible in the sync history
- **Configuration** (tab "Configuration", admins only): edit the system-wide
  `config.yaml` as a **structured form** — every variable as its own input field
  with label/description (grouped by paperless / nextcloud / sync / logging /
  webapp; checkboxes for booleans, number fields, lists as comma-separated).
  Unknown keys of the file are preserved; the raw YAML is available in a
  collapsible view. Saving: atomic, YAML-validated, invalid numbers rejected.
  Non-admins get 403

Roles and permissions
=====================

.. list-table::
   :header-rows: 1

   * - Action
     - Admin
     - User
   * - Create/edit/delete users
     - yes
     - no
   * - Create a connector for others
     - yes
     - no
   * - Create a connector for yourself
     - yes
     - yes
   * - Edit/delete connector (own)
     - yes
     - yes
   * - Edit/delete connector (others')
     - yes
     - no
   * - Set Nextcloud folder & Paperless tags
     - yes (own)
     - yes (own)
   * - View logs
     - yes
     - yes
   * - View own sync history
     - yes
     - yes (own only)
   * - View all sync histories
     - yes
     - no
   * - Edit the system-wide config.yaml
     - yes
     - no

IP access restriction
=====================

Via the optional ``webapp`` section in the configuration file you can
restrict which IP addresses may access the web app (``serve`` automatically
reads ``config.yaml`` in the current directory, or use
``--config /path/to/config.yaml``):

.. code-block:: yaml

   webapp:
     # Allowed IPs/networks (CIDR). Empty = no restriction.
     allowed_ips:
       - "127.0.0.1"
       - "192.168.1.0/24"
       - "::1"

Clients that are not allowed receive ``403 - Access denied`` before any other
processing takes place. Without ``allowed_ips`` there is no IP restriction
(access is then controlled via the bound host ``--host``).

System-wide base URLs (URL lock)
================================

Admins can enable the checkbox **"Lock base URLs system-wide"**
(`webapp.lock_base_urls: true`) in the `config.yaml` (tab **Configuration**,
section *WebApp*). When set, `paperless.base_url` and `nextcloud.base_url`
apply system-wide:

- In the connector form (create **and** edit) both addresses are still
  **displayed** but **read-only** (disabled) with the note
  "Set system-wide — not editable"
- Server-side, submitted URL values are ignored and replaced by the system-wide
  addresses (also in the connection test and live folder check)
- Without the checkbox the fields remain freely editable

The allowlist is also configurable directly via the web app: admins edit the
``config.yaml`` in the **Configuration** tab — changes to
``webapp.allowed_ips`` are reloaded immediately on save and take effect
**without a restart**. Warning: an allowlist that does not include your own IP
immediately locks out the current admin.

Security
========

- Passwords are hashed with PBKDF2-HMAC-SHA256 (600,000 iterations)
- Sessions expire after 12 hours; the cookie is ``HttpOnly`` and ``SameSite=Lax``
- All form POSTs are protected against CSRF
- The web app binds to ``127.0.0.1`` (loopback) by default. For access
  from the network, set ``--host 0.0.0.0``, configure ``webapp.allowed_ips``
  and ideally place it behind a reverse proxy with TLS
- The SQLite database (``connector.db``) contains the credentials and is
  not committed to Git (see ``.gitignore``)

At the top of the "Configuration" tab there is a **"Check for updates"** button: it compares the local checkout via `git fetch` with `origin/main` and reports whether a new version is available (or already up to date). Next to it is an **"Install update"** button: it first checks whether an update is available and then runs `deploy/update` in the background (including a service restart if `update.on_update: restart` is set).
