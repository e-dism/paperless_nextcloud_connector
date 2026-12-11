"""
Authentifizierung f\u00fcr die WebApp.

Passwort-Hashing mit PBKDF2-HMAC-SHA256 (Standardbibliothek), zuf\u00e4llige
Session-Tokens und CSRF-Tokens, die aus einem Server-Secret abgeleitet werden.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

PBKDF2_ITERATIONS = 600_000
SESSION_TTL_HOURS = 12


def hash_password(password: str) -> str:
    """Hasht ein Passwort mit PBKDF2-HMAC-SHA256.

    Args:
        password: Klartext-Passwort.

    Returns:
        Hash im Format ``pbkdf2_sha256$iterations$salt_hex$hash_hex``.
    """
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Pr\u00fcft ein Passwort gegen einen gespeicherten Hash.

    Args:
        password: Klartext-Passwort.
        stored_hash: zuvor mit :func:`hash_password` erzeugter Hash.

    Returns:
        ``True`` wenn das Passwort korrekt ist.
    """
    try:
        algorithm, iterations, salt_hex, hash_hex = stored_hash.split('$')
        if algorithm != 'pbkdf2_sha256':
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
        digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, int(iterations))
        return hmac.compare_digest(digest, expected)
    except (ValueError, TypeError):
        return False


def new_session_token() -> str:
    """Erzeugt ein zuf\u00e4lliges Session-Token."""
    return secrets.token_urlsafe(32)


def session_expiry() -> str:
    """Berechnet den Ablaufzeitpunkt einer Session (SQLite-datetime-Format, UTC)."""
    expires = datetime.now(timezone.utc) + timedelta(hours=SESSION_TTL_HOURS)
    return expires.strftime('%Y-%m-%d %H:%M:%S')


def csrf_token(server_secret: bytes, session_token: str) -> str:
    """Leitet ein CSRF-Token aus Server-Secret und Session-Token ab.

    Das Token ist pro Session eindeutig und ohne Server-Secret nicht
    vorhersagbar.
    """
    return hmac.new(server_secret, session_token.encode('utf-8'), hashlib.sha256).hexdigest()


def verify_csrf(server_secret: bytes, session_token: str, token: str) -> bool:
    """Pr\u00fcft ein CSRF-Token im Vergleich mit dem abgeleiteten Wert."""
    if not token:
        return False
    return hmac.compare_digest(csrf_token(server_secret, session_token), token)
