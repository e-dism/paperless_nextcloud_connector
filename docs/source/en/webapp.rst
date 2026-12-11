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

Security
========

- Passwords are hashed with PBKDF2-HMAC-SHA256 (600,000 iterations)
- Sessions expire after 12 hours; the cookie is ``HttpOnly`` and ``SameSite=Lax``
- All form POSTs are protected against CSRF
- The web app binds to ``127.0.0.1`` (loopback) by default. For access
  from the network, set ``--host 0.0.0.0`` and ideally place it behind a
  reverse proxy with TLS
- The SQLite database (``connector.db``) contains the credentials and is
  not committed to Git (see ``.gitignore``)
