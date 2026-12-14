"""
Verschl\u00fcsselung at-rest f\u00fcr die WebApp (nur Standardbibliothek).

Die in der SQLite-Datenbank gespeicherten Zugangsdaten (Paperless-Token,
Nextcloud-Passwort) werden mit einem Schl\u00fcssel verschl\u00fcsselt, der aus der
Umgebungsvariable ``PNC_DB_KEY`` oder einer Datei ``<db>.key`` (chmod 600)
stammt. Gleicherma\u00dfen wird das Server-Secret (CSRF) persistent gehalten
(``PNC_SECRET`` bzw. ``<db>.secret``).

Verschl\u00fcsselung: HMAC-SHA256 im CTR-Modus als Stromchiffre plus
Encrypt-then-MAC (HMAC-SHA256 \u00fcber Nonce + Chiffretext). Format:
``v1:<base64(nonce || ciphertext || tag)>``. Werte ohne ``v1:``-Pr\u00e4fix
 gelten als Legacy-Klartext und werden beim Lesen unver\u00e4ndert
 durchgereicht (die Migration verschl\u00fcsselt sie beim n\u00e4chsten Schreiben).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
from pathlib import Path

ENC_PREFIX = 'v1:'
_NONCE_SIZE = 16
_TAG_SIZE = 32


def _keystream(key: bytes, nonce: bytes, length: int) -> bytes:
    """Erzeugt einen Schl\u00fcsselstrom aus HMAC-SHA256(key, nonce || counter)."""
    out = bytearray()
    counter = 0
    while len(out) < length:
        out.extend(hmac.new(key, nonce + counter.to_bytes(4, 'big'), hashlib.sha256).digest())
        counter += 1
    return bytes(out[:length])


def encrypt(value: str, key: bytes) -> str:
    """Verschl\u00fcsselt einen String. Ergebnis: ``v1:<base64>``."""
    nonce = secrets.token_bytes(_NONCE_SIZE)
    plain = value.encode('utf-8')
    cipher = bytes(a ^ b for a, b in zip(plain, _keystream(key, nonce, len(plain))))
    tag = hmac.new(key, nonce + cipher, hashlib.sha256).digest()
    return ENC_PREFIX + base64.b64encode(nonce + cipher + tag).decode('ascii')


def decrypt(value: str, key: bytes) -> str:
    """Entschl\u00fcsselt einen Wert; Legacy-Klartext (ohne ``v1:``) wird 1:1 zur\u00fcckgegeben."""
    if not value.startswith(ENC_PREFIX):
        return value
    try:
        raw = base64.b64decode(value[len(ENC_PREFIX):], validate=True)
        if len(raw) < _NONCE_SIZE + _TAG_SIZE:
            return value
        nonce, cipher, tag = raw[:_NONCE_SIZE], raw[_NONCE_SIZE:-_TAG_SIZE], raw[-_TAG_SIZE:]
        expected = hmac.new(key, nonce + cipher, hashlib.sha256).digest()
        if not hmac.compare_digest(tag, expected):
            return value
        plain = bytes(a ^ b for a, b in zip(cipher, _keystream(key, nonce, len(cipher))))
        return plain.decode('utf-8')
    except (ValueError, UnicodeDecodeError):
        return value


def is_encrypted(value: str) -> bool:
    """True, wenn der Wert bereits verschl\u00fcsselt vorliegt."""
    return value.startswith(ENC_PREFIX)


def _load_or_create_key_file(path: Path, env_var: str) -> bytes:
    """L\u00e4dt den Schl\u00fcssel aus der Umgebungsvariable oderlegt die Key-Datei neu an (chmod 600)."""
    env_value = os.environ.get(env_var)
    if env_value:
        raw = env_value.strip()
        try:
            key = base64.b64decode(raw, validate=True)
            if len(key) >= 32:
                return key
        except ValueError:
            pass
        key = hashlib.sha256(raw.encode('utf-8')).digest()
        return key
    if path.exists():
        data = path.read_bytes().strip()
        try:
            key = base64.b64decode(data, validate=True)
            if len(key) == 32:
                return key
        except ValueError:
            pass
        if len(data) == 32:
            return data
        return hashlib.sha256(data).digest()
    key = secrets.token_bytes(32)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'wb') as f:
        f.write(base64.b64encode(key))
    return key


def get_db_key(db_path: str | Path) -> bytes:
    """Schl\u00fcssel f\u00fcr die Verschl\u00fcsselung der Credentials (``PNC_DB_KEY`` oder ``<db>.key``)."""
    return _load_or_create_key_file(Path(str(db_path) + '.key'), 'PNC_DB_KEY')


def get_server_secret(db_path: str | Path) -> bytes:
    """Persistentes Server-Secret f\u00fcr CSRF-Tokens (``PNC_SECRET`` oder ``<db>.secret``)."""
    return _load_or_create_key_file(Path(str(db_path) + '.secret'), 'PNC_SECRET')
