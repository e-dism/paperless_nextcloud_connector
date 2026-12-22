"""
SQLite-Persistenz f\u00fcr die WebApp.

Speichert Benutzerkonten (Admin/Benutzer), Login-Sessions und die
Connector-Konfigurationen der Benutzer (Nextcloud- und Paperless-Zugangsdaten,
Watch-Ordner und Paperless-Tags).
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
from pathlib import Path

from .crypto import decrypt, encrypt, get_db_key, is_encrypted

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'user' CHECK (role IN ('admin', 'user')),
    lang TEXT NOT NULL DEFAULT 'en',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    expires_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS connectors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    paperless_base_url TEXT NOT NULL,
    paperless_token TEXT NOT NULL,
    nextcloud_base_url TEXT NOT NULL,
    nextcloud_username TEXT NOT NULL,
    nextcloud_password TEXT NOT NULL,
    watch_folder TEXT NOT NULL DEFAULT '/',
    paperless_tags TEXT NOT NULL DEFAULT '[]',
    verify_ssl INTEGER NOT NULL DEFAULT 1,
    auto_sync INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS sync_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    connector_id INTEGER NOT NULL REFERENCES connectors(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    started_at TEXT NOT NULL DEFAULT (datetime('now')),
    finished_at TEXT,
    status TEXT NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'success', 'failed')),
    processed INTEGER NOT NULL DEFAULT 0,
    uploaded INTEGER NOT NULL DEFAULT 0,
    moved_to_trash INTEGER NOT NULL DEFAULT 0,
    skipped INTEGER NOT NULL DEFAULT 0,
    failed INTEGER NOT NULL DEFAULT 0,
    errors TEXT NOT NULL DEFAULT '[]',
    trigger TEXT NOT NULL DEFAULT 'webapp'
);
"""

VALID_ROLES = ('admin', 'user')


class Database:
    """Thread-sichere SQLite-Datenbank f\u00fcr die WebApp.

    Attributes:
        path: Pfad zur SQLite-Datei.
    """

    def __init__(self, path: str | Path, key: bytes | None = None) -> None:
        """Initialisiert die Datenbank und legt das Schema an.

        Args:
            path: Pfad zur SQLite-Datei (z.B. ``connector.db``).
            key: Schl\u00fcssel f\u00fcr die Verschl\u00fcsselung der Credentials. Wenn nicht
                angegeben, wird er aus ``PNC_DB_KEY`` bzw. ``<db>.key`` ermittelt.
        """
        self.path = str(path)
        self._key = key if key is not None else get_db_key(self.path)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass
        with self._lock, self._conn:
            self._conn.executescript(SCHEMA)
            # Migration: verify_ssl-Spalte bei älteren Datenbanken nachziehen
            cols = [r[1] for r in self._conn.execute("PRAGMA table_info(connectors)")]
            if 'verify_ssl' not in cols:
                self._conn.execute(
                    "ALTER TABLE connectors ADD COLUMN verify_ssl INTEGER NOT NULL DEFAULT 1")
                self._conn.commit()
            # Migration: auto_sync-Spalte bei älteren Datenbanken nachziehen
            cols = [r[1] for r in self._conn.execute("PRAGMA table_info(connectors)")]
            if 'auto_sync' not in cols:
                self._conn.execute(
                    "ALTER TABLE connectors ADD COLUMN auto_sync INTEGER NOT NULL DEFAULT 1")
                self._conn.commit()
            # Migration: lang-Spalte bei älteren Datenbanken nachziehen (Default: en)
            ucols = [r[1] for r in self._conn.execute("PRAGMA table_info(users)")]
            if 'lang' not in ucols:
                self._conn.execute(
                    "ALTER TABLE users ADD COLUMN lang TEXT NOT NULL DEFAULT 'en'")
                self._conn.commit()
            self._migrate_encrypt_credentials()
            self._migrate_hash_sessions()

    def _migrate_encrypt_credentials(self) -> None:
        """Verschl\u00fcsselt Klartext-Credentials in bestehenden Connectoren (einmalig)."""
        rows = self._conn.execute(
            "SELECT id, paperless_token, nextcloud_password FROM connectors").fetchall()
        for row in rows:
            updates = {}
            if not is_encrypted(row['paperless_token']):
                updates['paperless_token'] = encrypt(row['paperless_token'], self._key)
            if not is_encrypted(row['nextcloud_password']):
                updates['nextcloud_password'] = encrypt(row['nextcloud_password'], self._key)
            if updates:
                sets = ', '.join(f"{k} = ?" for k in updates)
                self._conn.execute(
                    f"UPDATE connectors SET {sets} WHERE id = ?",
                    (*updates.values(), row['id']))
        self._conn.commit()

    def _migrate_hash_sessions(self) -> None:
        """Ersetzt Klartext-Session-Tokens durch SHA-256-Hashes (bestehende Sessions bleiben g\u00fcltig)."""
        rows = self._conn.execute("SELECT token FROM sessions").fetchall()
        for row in rows:
            token = row['token']
            if len(token) == 64:
                continue  # bereits ein Hash
            self._conn.execute(
                "UPDATE sessions SET token = ? WHERE token = ?",
                (hashlib.sha256(token.encode('utf-8')).hexdigest(), token))
        self._conn.commit()

    @staticmethod
    def _hash_token(token: str) -> str:
        return hashlib.sha256(token.encode('utf-8')).hexdigest()

    def _decrypt_row(self, row: sqlite3.Row) -> sqlite3.Row:
        data = dict(row)
        for field in ('paperless_token', 'nextcloud_password'):
            if field in data and data[field]:
                data[field] = decrypt(data[field], self._key)
        return data  # type: ignore[return-value]

    def close(self) -> None:
        """Schlie\u00dft die Datenbankverbindung."""
        with self._lock:
            self._conn.close()

    # ------------------------------------------------------------------
    # Benutzer
    # ------------------------------------------------------------------

    def create_user(self, username: str, password_hash: str, role: str = 'user') -> int:
        """Legt einen Benutzer an.

        Args:
            username: Eindeutiger Benutzername.
            password_hash: Gehashktes Passwort (siehe auth.hash_password).
            role: ``'admin'`` oder ``'user'``.

        Returns:
            Die ID des neuen Benutzers.

        Raises:
            ValueError: Bei ung\u00fcltiger Rolle oder doppeltem Benutzernamen.
        """
        if role not in VALID_ROLES:
            raise ValueError(f"Ung\u00fcltige Rolle: {role!r}")
        with self._lock, self._conn:
            try:
                cur = self._conn.execute(
                    "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                    (username, password_hash, role),
                )
            except sqlite3.IntegrityError as e:
                raise ValueError(f"Benutzername bereits vergeben: {username!r}") from e
            return int(cur.lastrowid)

    def get_user(self, user_id: int) -> sqlite3.Row | None:
        """L\u00e4dt einen Benutzer anhand seiner ID."""
        with self._lock:
            cur = self._conn.execute("SELECT * FROM users WHERE id = ?", (user_id,))
            return cur.fetchone()

    def get_user_by_name(self, username: str) -> sqlite3.Row | None:
        """L\u00e4dt einen Benutzer anhand seines Namens."""
        with self._lock:
            cur = self._conn.execute("SELECT * FROM users WHERE username = ?", (username,))
            return cur.fetchone()

    def list_users(self) -> list[sqlite3.Row]:
        """Listet alle Benutzer (ohne Passwort-Hash)."""
        with self._lock:
            cur = self._conn.execute(
                "SELECT id, username, role, created_at FROM users ORDER BY username"
            )
            return cur.fetchall()

    def update_user(self, user_id: int, *, role: str | None = None, password_hash: str | None = None) -> None:
        """Aktualisiert Rolle und/oder Passwort eines Benutzers.

        Raises:
            ValueError: Bei ung\u00fcltiger Rolle.
        """
        if role is not None and role not in VALID_ROLES:
            raise ValueError(f"Ung\u00fcltige Rolle: {role!r}")
        with self._lock, self._conn:
            if role is not None and password_hash is not None:
                self._conn.execute(
                    "UPDATE users SET role = ?, password_hash = ? WHERE id = ?",
                    (role, password_hash, user_id),
                )
            elif role is not None:
                self._conn.execute("UPDATE users SET role = ? WHERE id = ?", (role, user_id))
            elif password_hash is not None:
                self._conn.execute(
                    "UPDATE users SET password_hash = ? WHERE id = ?",
                    (password_hash, user_id),
                )

    def set_user_lang(self, user_id: int, lang: str) -> None:
        """Speichert die UI-Sprache eines Benutzers persistent (Default: 'en')."""
        with self._lock, self._conn:
            self._conn.execute("UPDATE users SET lang = ? WHERE id = ?", (lang, user_id))

    def delete_user(self, user_id: int) -> None:
        """L\u00f6scht einen Benutzer (Sessions und Connectoren werden kaskadiert gel\u00f6scht)."""
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM users WHERE id = ?", (user_id,))

    def count_admins(self) -> int:
        """Z\u00e4hlt die verbleibenden Admin-Konten."""
        with self._lock:
            cur = self._conn.execute("SELECT COUNT(*) AS n FROM users WHERE role = 'admin'")
            return int(cur.fetchone()['n'])

    def has_users(self) -> bool:
        """Pr\u00fcft, ob bereits Benutzer existieren (f\u00fcr den Bootstrap-Admin)."""
        with self._lock:
            cur = self._conn.execute("SELECT COUNT(*) AS n FROM users")
            return int(cur.fetchone()['n']) > 0

    # ------------------------------------------------------------------
    # Sessions
    # ------------------------------------------------------------------

    def create_session(self, token: str, user_id: int, expires_at: str) -> None:
        """Speichert eine Login-Session (nur der SHA-256-Hash des Tokens wird abgelegt)."""
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO sessions (token, user_id, expires_at) VALUES (?, ?, ?)",
                (self._hash_token(token), user_id, expires_at),
            )

    def get_session_user(self, token: str) -> sqlite3.Row | None:
        """L\u00e4dt den Benutzer einer g\u00fcltigen Session (l\u00e4uft abgelaufene auf)."""
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM sessions WHERE expires_at <= datetime('now')")
            cur = self._conn.execute(
                "SELECT u.id, u.username, u.role, u.lang FROM sessions s "
                "JOIN users u ON u.id = s.user_id WHERE s.token = ?",
                (self._hash_token(token),),
            )
            return cur.fetchone()

    def delete_session(self, token: str) -> None:
        """L\u00f6scht eine Session (Logout)."""
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM sessions WHERE token = ?", (self._hash_token(token),))

    # ------------------------------------------------------------------
    # Connectoren
    # ------------------------------------------------------------------

    def create_connector(
        self,
        user_id: int,
        name: str,
        paperless_base_url: str,
        paperless_token: str,
        nextcloud_base_url: str,
        nextcloud_username: str,
        nextcloud_password: str,
        watch_folder: str,
        paperless_tags: list[str],
        verify_ssl: bool = True,
        auto_sync: bool = True,
    ) -> int:
        """Legt einen Connector f\u00fcr einen Benutzer an.

        Returns:
            Die ID des neuen Connectors.
        """
        with self._lock, self._conn:
            cur = self._conn.execute(
                "INSERT INTO connectors (user_id, name, paperless_base_url, paperless_token, "
                "nextcloud_base_url, nextcloud_username, nextcloud_password, watch_folder, paperless_tags, "
                "verify_ssl, auto_sync) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    user_id,
                    name,
                    paperless_base_url,
                    encrypt(paperless_token, self._key),
                    nextcloud_base_url,
                    nextcloud_username,
                    encrypt(nextcloud_password, self._key),
                    watch_folder,
                    json.dumps(paperless_tags, ensure_ascii=False),
                    1 if verify_ssl else 0,
                    1 if auto_sync else 0,
                ),
            )
            return int(cur.lastrowid)

    def get_connector(self, connector_id: int) -> dict | None:
        """L\u00e4dt einen Connector anhand seiner ID (Credentials entschl\u00fcsselt)."""
        with self._lock:
            cur = self._conn.execute(
                "SELECT * FROM connectors WHERE id = ?", (connector_id,)
            )
            row = cur.fetchone()
            return self._decrypt_row(row) if row is not None else None

    def get_connector_by_name(self, name: str) -> dict | None:
        """Lädt einen Connector anhand seines Namens (Credentials entschlüsselt)."""
        with self._lock:
            cur = self._conn.execute(
                "SELECT * FROM connectors WHERE name = ?", (name,)
            )
            row = cur.fetchone()
            return self._decrypt_row(row) if row is not None else None

    def list_connectors(self, user_id: int | None = None) -> list[dict]:
        """Listet Connectoren \u2014 alle (Admin) oder nur die eines Benutzers.

        Args:
            user_id: Wenn gesetzt, nur Connectoren dieses Benutzers.
        """
        with self._lock:
            if user_id is None:
                cur = self._conn.execute(
                    "SELECT c.*, u.username AS owner FROM connectors c "
                    "JOIN users u ON u.id = c.user_id ORDER BY u.username, c.name"
                )
            else:
                cur = self._conn.execute(
                    "SELECT c.*, u.username AS owner FROM connectors c "
                    "JOIN users u ON u.id = c.user_id WHERE c.user_id = ? ORDER BY c.name",
                    (user_id,),
                )
            return [self._decrypt_row(row) for row in cur.fetchall()]

    def update_connector(
        self,
        connector_id: int,
        *,
        name: str,
        paperless_base_url: str,
        paperless_token: str,
        nextcloud_base_url: str,
        nextcloud_username: str,
        nextcloud_password: str,
        watch_folder: str,
        paperless_tags: list[str],
        verify_ssl: bool = True,
        auto_sync: bool = True,
    ) -> None:
        """Aktualisiert einen Connector vollst\u00e4ndig."""
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE connectors SET name = ?, paperless_base_url = ?, paperless_token = ?, "
                "nextcloud_base_url = ?, nextcloud_username = ?, nextcloud_password = ?, "
                "watch_folder = ?, paperless_tags = ?, verify_ssl = ?, auto_sync = ?, "
                "updated_at = datetime('now') "
                "WHERE id = ?",
                (
                    name,
                    paperless_base_url,
                    encrypt(paperless_token, self._key),
                    nextcloud_base_url,
                    nextcloud_username,
                    encrypt(nextcloud_password, self._key),
                    watch_folder,
                    json.dumps(paperless_tags, ensure_ascii=False),
                    1 if verify_ssl else 0,
                    1 if auto_sync else 0,
                    connector_id,
                ),
            )

    def delete_connector(self, connector_id: int) -> None:
        """L\u00f6scht einen Connector."""
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM connectors WHERE id = ?", (connector_id,))


    # ------------------------------------------------------------------
    # Sync-Verlauf (sync_runs)
    # ------------------------------------------------------------------

    def create_sync_run(self, connector_id: int, user_id: int, trigger: str = 'webapp') -> int:
        """Legt einen neuen Sync-Lauf an (Status ``running``).

        Returns:
            Die ID des neuen Sync-Laufs.
        """
        with self._lock, self._conn:
            cur = self._conn.execute(
                "INSERT INTO sync_runs (connector_id, user_id, trigger) VALUES (?, ?, ?)",
                (connector_id, user_id, trigger),
            )
            return int(cur.lastrowid)

    def finish_sync_run(
        self,
        run_id: int,
        *,
        status: str,
        processed: int,
        uploaded: int,
        moved_to_trash: int,
        skipped: int,
        failed: int,
        errors: list[str],
    ) -> None:
        """Schließt einen Sync-Lauf mit Ergebnis ab."""
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE sync_runs SET finished_at = datetime('now'), status = ?, "
                "processed = ?, uploaded = ?, moved_to_trash = ?, skipped = ?, "
                "failed = ?, errors = ? WHERE id = ?",
                (status, processed, uploaded, moved_to_trash, skipped, failed,
                 json.dumps(errors, ensure_ascii=False), run_id),
            )

    def fail_stale_running_runs(self, reason: str = "abgebrochen (Service-Neustart)") -> int:
        """Markiert alle noch auf ``running`` stehenden Sync-Läufe als ``failed``.

        Wird beim Start der WebApp aufgerufen: Läufe, die durch einen Neustart
        (z.B. nach einem Update) unterbrochen wurden, würden sonst ewig als
        „laufend“ gelten und den Auto-Sync des Connectors blockieren.

        Returns:
            Anzahl der betroffenen Läufe.
        """
        with self._lock, self._conn:
            cur = self._conn.execute(
                "UPDATE sync_runs SET finished_at = datetime('now'), status = 'failed', "
                "failed = failed + 1, errors = ? WHERE status = 'running'",
                (json.dumps([reason], ensure_ascii=False),),
            )
            return int(cur.rowcount)

    def get_running_run(self, connector_id: int) -> sqlite3.Row | None:
        """Lädt den aktuell laufenden Sync-Lauf eines Connectors (falls vorhanden)."""
        with self._lock:
            cur = self._conn.execute(
                "SELECT * FROM sync_runs WHERE connector_id = ? AND status = 'running' "
                "ORDER BY id DESC LIMIT 1",
                (connector_id,),
            )
            return cur.fetchone()

    def latest_sync_run(self, connector_id: int, status: str | None = None) -> sqlite3.Row | None:
        """Neuester Sync-Lauf eines Connectors (optional gefiltert nach Status)."""
        with self._lock:
            if status is None:
                cur = self._conn.execute(
                    "SELECT * FROM sync_runs WHERE connector_id = ? ORDER BY id DESC LIMIT 1",
                    (connector_id,))
            else:
                cur = self._conn.execute(
                    "SELECT * FROM sync_runs WHERE connector_id = ? AND status = ? "
                    "ORDER BY id DESC LIMIT 1",
                    (connector_id, status))
            return cur.fetchone()

    def list_sync_runs(self, user_id: int | None = None, limit: int = 100,
                       connector_id: int | None = None,
                       trigger: str | None = None,
                       status: str | None = None) -> list[sqlite3.Row]:
        """Listet Sync-Läufe — für Benutzer nur die eigenen, für Admins alle.

        Args:
            user_id: Wenn gesetzt, nur Läufe dieses Benutzers (erzwungen für
                Nicht-Admins in der WebApp); sonst alle.
            limit: Maximale Anzahl (neueste zuerst).
            connector_id: Wenn gesetzt, nur Läufe dieses Connectors.
            trigger: Wenn gesetzt, nur Läufe mit diesem Auslöser (z.B. 'auto', 'webapp').
            status: Wenn gesetzt, nur Läufe mit diesem Status ('running', 'success', 'failed').
        """
        with self._lock:
            where: list[str] = []
            params: list = []
            if user_id is not None:
                where.append("r.user_id = ?")
                params.append(user_id)
            if connector_id is not None:
                where.append("r.connector_id = ?")
                params.append(connector_id)
            if trigger:
                where.append("r.trigger = ?")
                params.append(trigger)
            if status:
                where.append("r.status = ?")
                params.append(status)
            where_sql = (" WHERE " + " AND ".join(where)) if where else ""
            cur = self._conn.execute(
                "SELECT r.*, c.name AS connector_name, u.username AS owner "
                "FROM sync_runs r "
                "JOIN connectors c ON c.id = r.connector_id "
                "JOIN users u ON u.id = r.user_id " + where_sql +
                " ORDER BY r.id DESC LIMIT ?",
                (*params, limit),
            )
            return cur.fetchall()


def connector_tags(row: sqlite3.Row) -> list[str]:
    """Deserialisiert die Paperless-Tags eines Connector-Datensatzes."""
    try:
        tags = json.loads(row['paperless_tags'])
        return [str(t) for t in tags] if isinstance(tags, list) else []
    except (json.JSONDecodeError, TypeError):
        return []
