"""
HTTP-Server f\u00fcr die WebApp.

Server-gerenderte Weboberfl\u00e4che (nur Standardbibliothek) mit:
- Login/Logout (Session-Cookie, CSRF-Schutz)
- Dashboard mit Connector-\u00dcbersicht
- Connector anlegen/bearbeiten/l\u00f6schen (Admins f\u00fcr beliebige Benutzer,
  Benutzer nur f\u00fcr sich selbst; Watch-Ordner und Paperless-Tags frei w\u00e4hlbar)
- Benutzerverwaltung (nur Admins)
- Log-Einsicht (Ringpuffer der Anwendungslogs)
"""

from __future__ import annotations

import hmac
import html
import ipaddress
import json
import logging
import os
import re
import secrets
import socket
import subprocess
import tempfile
import threading
from pathlib import Path
from collections import deque
from datetime import datetime, timedelta, timezone
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, quote, urlsplit

import yaml

from ..config import (
    AppConfig,
    ConfigError,
    NextcloudConfig,
    PaperlessConfig,
    SyncConfig,
    UPDATE_ACTIONS,
    UPDATE_ACTION_DEFAULT,
    WebappConfig,
    load_webapp_config,
    parse_update_interval,
)
from ..nextcloud_client import NextcloudAuthError, NextcloudClient, NextcloudError
from ..paperless_client import PaperlessAuthError, PaperlessClient, PaperlessError
from ..sync import SyncManager
from .. import __version__
from .i18n import COOKIE_NAME, LOCALES, get_lang, normalize, set_lang, tr
from .auth import (
    csrf_token,
    hash_password,
    new_session_token,
    session_expiry,
    verify_csrf,
    verify_password,
)
from .crypto import get_server_secret
from .db import Database, connector_tags

logger = logging.getLogger(__name__)

SESSION_COOKIE = 'pnc_session'
LOGIN_CSRF_COOKIE = 'pnc_login_csrf'
MAX_BODY_SIZE = 1_000_000  # 1 MB: globales Limit f\u00fcr POST-Request-Bodies
LOGIN_MAX_FAILURES = 5     # fehlgeschlagene Logins ...
LOGIN_WINDOW_SECONDS = 15 * 60  # ... innerhalb dieses Fensters (danach 429)

# Sicherheits-Header f\u00fcr alle HTML/JSON-Antworten
SECURITY_HEADERS = [
    ('X-Content-Type-Options', 'nosniff'),
    ('X-Frame-Options', 'DENY'),
    ('Referrer-Policy', 'no-referrer'),
    ('Content-Security-Policy', "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                                "style-src 'self' 'unsafe-inline'"),
]

PAGE_STYLE = """
* { box-sizing: border-box; }
body { font-family: -apple-system, 'Segoe UI', Roboto, sans-serif; margin: 0;
       background: #f4f5f7; color: #1c1e21; }
header { background: #2c3e50; color: #fff; padding: 0.8rem 1.5rem;
         display: flex; align-items: center; gap: 1.5rem; }
header .brand { font-weight: 700; font-size: 1.1rem; }
header nav a { color: #cfd8e3; text-decoration: none; margin-right: 1rem; }
header nav a:hover { color: #fff; }
header .spacer { flex: 1; }
header .user { color: #cfd8e3; font-size: 0.9rem; }
main { width: 90%; margin: 1.5rem auto; padding: 0; }  /* 90% der Bildschirmbreite statt fester 1000px */
.card { background: #fff; border-radius: 8px; padding: 1.25rem 1.5rem;
        margin-bottom: 1.25rem; box-shadow: 0 1px 3px rgba(0,0,0,0.08); }
/* card-fit: Karte umschließt die Tabelle exakt (Überstand links == rechts durch gleiches padding) */
.card-fit { width: fit-content; max-width: 100%; }
.table-wrap { overflow-x: auto; max-width: 100%; min-width: 0; }
.table-wrap table { width: max-content; min-width: 100%; }
h1 { font-size: 1.4rem; margin-top: 0; }
h2 { font-size: 1.1rem; }
table { width: 100%; border-collapse: separate; border-spacing: 0; }  /* separate: vermeidet 1px-Verschiebung des th-Hintergrunds bei collapse */
th, td { text-align: left; padding: 0.5rem 0.6rem; border-bottom: 1px solid #e4e6eb;
         vertical-align: top; border-right: none; }
th { background: #f0f2f5; font-weight: 600; }
label { display: block; margin: 0.7rem 0 0.2rem; font-weight: 600; font-size: 0.9rem; }
input[type=text], input[type=password], input[type=url], select, textarea {
  width: 100%; padding: 0.45rem 0.6rem; border: 1px solid #ccd0d5;
  border-radius: 5px; font-size: 0.95rem; }
textarea { font-family: inherit; }
button, .btn { background: #2c3e50; color: #fff; border: none; border-radius: 5px;
  padding: 0.5rem 1rem; font-size: 0.95rem; cursor: pointer; text-decoration: none;
  display: inline-block; margin-top: 0.8rem; }
button.danger, .btn.danger { background: #c0392b; }
button.secondary, .btn.secondary { background: #7f8c9b; }
.btn.small, button.small { padding: 0.25rem 0.6rem; font-size: 0.85rem; margin-top: 0; }
.notice { background: #e8f5e9; border: 1px solid #a5d6a7; color: #1b5e20;
  border-radius: 5px; padding: 0.6rem 0.9rem; margin-bottom: 1rem; }
.error { background: #fdecea; border: 1px solid #f5b7b1; color: #922b21;
  border-radius: 5px; padding: 0.6rem 0.9rem; margin-bottom: 1rem; }
.muted { color: #65676b; font-size: 0.85rem; }
code { background: #f0f2f5; padding: 0.1rem 0.35rem; border-radius: 4px; }
.logline { font-family: 'SFMono-Regular', Consolas, monospace; font-size: 0.82rem;
  padding: 0.3rem 0.6rem; border-bottom: 1px solid #eef0f2; white-space: pre-wrap;
  word-break: break-all; }
.loglevel-DEBUG { color: #5f6368; }
.loglevel-INFO { color: #1a73e8; }
.loglevel-WARNING { color: #b06000; }
.loglevel-ERROR, .loglevel-CRITICAL { color: #c0392b; font-weight: 600; }
.hint-ok { color: #1b5e20; font-weight: 600; font-size: 0.85rem; }
.hint-err { color: #c0392b; font-weight: 600; font-size: 0.85rem; }
.hint-warn { color: #b06000; font-size: 0.85rem; }
.hint-btn { display: inline-flex; align-items: center; justify-content: center;
  width: 1.3rem; height: 1.3rem; border-radius: 50%; border: 1px solid #2c3e50;
  background: #fff; color: #2c3e50; font-weight: 700; font-size: 0.8rem;
  cursor: pointer; padding: 0; margin: 0; vertical-align: middle; }
.hint-btn:hover { background: #2c3e50; color: #fff; }
.modal-overlay { display: none; position: fixed; inset: 0; background: rgba(0,0,0,0.45);
  z-index: 100; align-items: center; justify-content: center; }
.modal-overlay.open { display: flex; }
.modal { background: #fff; border-radius: 8px; max-width: 520px; width: 92%;
  padding: 1.25rem 1.5rem; box-shadow: 0 8px 30px rgba(0,0,0,0.3); }
.modal h3 { margin-top: 0; font-size: 1.05rem; }
.modal ol { padding-left: 1.2rem; }
.modal li { margin-bottom: 0.35rem; }
.modal .close-btn { float: right; background: #7f8c9b; }
.test-result { margin-top: 0.8rem; }
.test-result .res-line { padding: 0.4rem 0.6rem; border-radius: 5px; margin-bottom: 0.3rem;
  font-size: 0.88rem; }
.test-result .res-ok { background: #e8f5e9; color: #1b5e20; }
.test-result .res-err { background: #fdecea; color: #922b21; }
"""


def esc(value: object) -> str:
    """HTML-escaped Ausgabe eines Wertes."""
    return html.escape(str(value), quote=True)


def parse_tags(text: str) -> list[str]:
    """Parst eine kommaseparierte/zeilenweise Tag-Liste.

    Args:
        text: Roher Text aus dem Formularfeld.

    Returns:
        Liste eindeutiger, getrimmter Tag-Namen (Reihenfolge erhalten).
    """
    tags: list[str] = []
    for part in re.split(r'[,\n]', text or ''):
        tag = part.strip()
        if tag and tag not in tags:
            tags.append(tag)
    return tags


def normalize_watch_folder(folder: str) -> str:
    """Stellt sicher, dass der Watch-Ordner mit ``/`` beginnt."""
    folder = (folder or '').strip()
    if not folder:
        return '/'
    return folder if folder.startswith('/') else '/' + folder


# Popups mit Anleitungen zum Erstellen von API-Token bzw. App-Passwort (Connector-Formular).
def connector_form_modals() -> str:
    """Rendert die Hinweis-Popups (API-Token / App-Passwort) in der aktuellen Sprache."""
    return f"""
<div class="modal-overlay" id="modal-paperless-token">
<div class="modal">
<button type="button" class="close-btn small" data-close>&times; {tr("ui.close")}</button>
<h3>{tr("modal.token.title")}</h3>
<ol>
<li>{tr("modal.token.s1")}</li>
<li>{tr("modal.token.s2")}</li>
<li>{tr("modal.token.s3")}</li>
<li>{tr("modal.token.s4")}</li>
<li>{tr("modal.token.s5")}</li>
</ol>
<p class="muted">{tr("modal.token.note")}</p>
</div>
</div>
<div class="modal-overlay" id="modal-nextcloud-pass">
<div class="modal">
<button type="button" class="close-btn small" data-close>&times; {tr("ui.close")}</button>
<h3>{tr("modal.nc.title")}</h3>
<ol>
<li>{tr("modal.nc.s1")}</li>
<li>{tr("modal.nc.s2")}</li>
<li>{tr("modal.nc.s3")}</li>
<li>{tr("modal.nc.s4")}</li>
<li>{tr("modal.nc.s5")}</li>
</ol>
<p class="muted">{tr("modal.nc.note")}</p>
</div>
</div>
"""

# JavaScript für die Live-Prüfung des Nextcloud-Ordners im Connector-Formular.
# Als eigene Konstante (kein f-String), damit die JS-Klammern nicht escapt werden müssen.
CONNECTOR_FORM_JS = r"""
<script>
(function () {
  function esc(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c];
    });
  }
  var form = document.querySelector('form[action^="/connectors"]');
  if (!form) return;
  var folder = document.getElementById('watch_folder');
  var hint = document.getElementById('watch_folder_hint');
  var fields = ['nextcloud_base_url', 'nextcloud_username', 'nextcloud_password'];
  var timer = null;
  function setHint(text, cls) {
    hint.textContent = text;
    hint.className = cls || '';
  }
  function check() {
    var csrf = form.querySelector('input[name="csrf"]').value;
    var body = new URLSearchParams({
      csrf: csrf,
      nextcloud_base_url: document.getElementById('nextcloud_base_url').value,
      nextcloud_username: document.getElementById('nextcloud_username').value,
      nextcloud_password: document.getElementById('nextcloud_password').value,
      watch_folder: folder.value,
      nextcloud_verify_ssl: document.getElementById('nextcloud_verify_ssl').checked ? 'on' : ''
    });
    setHint('Prüfe Ordner in Nextcloud ...', 'muted');
    fetch('/api/nextcloud/check-folder', {
      method: 'POST',
      headers: {'Content-Type': 'application/x-www-form-urlencoded'},
      body: body.toString()
    }).then(function (r) { return r.json(); }).then(function (d) {
      if (d.status === 'ok' && d.exists) {
        setHint('✓ Ordner existiert in Nextcloud', 'hint-ok');
      } else if (d.status === 'not_found') {
        hint.innerHTML = '%%t:js.folder_missing%% &nbsp;'
          + '<button type="button" id="create-folder-btn" class="small">%%t:js.create_path%%</button>';
        hint.className = 'hint-err';
        var cbtn = document.getElementById('create-folder-btn');
        if (cbtn) cbtn.addEventListener('click', function () {
          var csrf = form.querySelector('input[name="csrf"]').value;
          var body = new URLSearchParams({
            csrf: csrf,
            nextcloud_base_url: document.getElementById('nextcloud_base_url').value,
            nextcloud_username: document.getElementById('nextcloud_username').value,
            nextcloud_password: document.getElementById('nextcloud_password').value,
            watch_folder: folder.value,
            nextcloud_verify_ssl: document.getElementById('nextcloud_verify_ssl').checked ? 'on' : ''
          });
          setHint('Lege Ordner an ...', 'muted');
          fetch('/api/nextcloud/create-folder', {
            method: 'POST',
            headers: {'Content-Type': 'application/x-www-form-urlencoded'},
            body: body.toString()
          }).then(function (r) { return r.json(); }).then(function (d2) {
            if (d2.exists) {
              setHint('✓ ' + esc(d2.message), 'hint-ok');
            } else {
              setHint('✗ ' + esc(d2.message), 'hint-err');
            }
          }).catch(function () {
            setHint('✗ Anlegen fehlgeschlagen (Server nicht erreichbar)', 'hint-err');
          });
        });
      } else {
        setHint('%%t:js.check_failed%%' + d.message, 'hint-warn');
      }
    }).catch(function () {
      setHint('Prüfung fehlgeschlagen (Server nicht erreichbar)', 'hint-warn');
    });
  }
  function onInput() {
    clearTimeout(timer);
    timer = setTimeout(check, 700);
  }
  folder.addEventListener('input', onInput);
  fields.forEach(function (id) {
    var el = document.getElementById(id);
    if (el) el.addEventListener('input', onInput);
  });
  check();

  // Hinweis-Popups (Modal)
  document.querySelectorAll('.hint-btn').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var m = document.getElementById(btn.getAttribute('data-modal'));
      if (m) m.classList.add('open');
    });
  });
  document.querySelectorAll('.modal-overlay').forEach(function (ov) {
    ov.addEventListener('click', function (e) { if (e.target === ov) ov.classList.remove('open'); });
    ov.querySelectorAll('[data-close]').forEach(function (b) {
      b.addEventListener('click', function () { ov.classList.remove('open'); });
    });
  });

  // Sicherheitswarnung bei deaktivierter SSL-Prüfung
  var vssl = document.getElementById('nextcloud_verify_ssl');
  var vsslWarn = document.getElementById('verify_ssl_warning');
  function updateVsslWarning() {
    if (vssl && vsslWarn) vsslWarn.style.display = vssl.checked ? 'none' : 'block';
  }
  if (vssl) {
    vssl.addEventListener('change', updateVsslWarning);
    updateVsslWarning();
    form.addEventListener('submit', function (e) {
      if (!vssl.checked) {
        if (!confirm('ACHTUNG: SSL-Zertifikatsprüfung ist DEAKTIVIERT.\n\n'
          + 'Die Verbindung zum Nextcloud-Server ist dann nicht gegen Man-in-the-Middle-Angriffe geschützt.\n'
          + 'Nur im vertrauenswürdigen eigenen Netzwerk verwenden!\n\n'
          + 'Trotzdem speichern?')) {
          e.preventDefault();
        }
      }
    });
  }

  // Test connection
  var testBtn = document.getElementById('test-connection-btn');
  var testRes = document.getElementById('test-result');
  if (testBtn) {
    testBtn.addEventListener('click', function () {
      var csrf = form.querySelector('input[name="csrf"]').value;
      var body = new URLSearchParams({
        csrf: csrf,
        paperless_base_url: document.getElementById('paperless_base_url').value,
        paperless_token: document.getElementById('paperless_token').value,
        nextcloud_base_url: document.getElementById('nextcloud_base_url').value,
        nextcloud_username: document.getElementById('nextcloud_username').value,
        nextcloud_password: document.getElementById('nextcloud_password').value,
        watch_folder: folder.value,
        nextcloud_verify_ssl: document.getElementById('nextcloud_verify_ssl').checked ? 'on' : ''
      });
      testBtn.disabled = true;
      testRes.innerHTML = '<div class="res-line" style="background:#f0f2f5">%%t:js.testing%%</div>';
      fetch('/api/test-connection', {
        method: 'POST',
        headers: {'Content-Type': 'application/x-www-form-urlencoded'},
        body: body.toString()
      }).then(function (r) { return r.json(); }).then(function (d) {
        testBtn.disabled = false;
        if (d.error) {
          testRes.innerHTML = '<div class="res-line res-err">' + esc(d.error) + '</div>';
          return;
        }
        var html = '';
        [['Paperless-ngx', d.paperless], ['Nextcloud', d.nextcloud], ['%%t:js.watch_folder%%', d.watch_folder]].forEach(function (pair) {
          var label = pair[0], r = pair[1];
          var cls = r.ok ? 'res-ok' : 'res-err';
          var icon = r.ok ? '✓' : '✗';
          html += '<div class="res-line ' + cls + '"><strong>' + icon + ' ' + label + ':</strong> ' + esc(r.message || '') + '</div>';
        });
        testRes.innerHTML = html;
      }).catch(function () {
        testBtn.disabled = false;
        testRes.innerHTML = '<div class="res-line res-err">%%t:js.test_failed%%</div>';
      });
    });
  }
})();
</script>
"""


def connector_form_js() -> str:
    """Gibt das Connector-Formular-JS in der aktuellen Sprache zurück (Platzhalter %%t:key%%)."""
    out = CONNECTOR_FORM_JS
    for key in ('js.folder_missing', 'js.create_path', 'js.check_failed', 'js.testing',
                'js.test_failed', 'js.watch_folder'):
        out = out.replace('%%t:' + key + '%%', tr(key))
    return out


# Struktur-Schema für den Konfigurations-Tab: (Sektion, Titel, Felder).
# Feld: (Key, Label, Typ, Default/Hinweis). Typen: text, password, number, checkbox, select, list
CONFIG_SCHEMA = [
    # Hinweis: Zugangsdaten (API-Token, Nextcloud-Benutzer/-Passwort) werden NICHT mehr
    # global in der config.yaml gepflegt, sondern pro Connector in der Datenbank.
    ('paperless', 'Paperless-ngx', [
        ('base_url', 'Basis-URL', 'text', 'https://paperless.example.com'),
        ('timeout', 'HTTP-Timeout (Sekunden)', 'number', '30'),
    ]),
    ('nextcloud', 'Nextcloud', [
        ('base_url', 'Basis-URL', 'text', 'https://cloud.example.com'),
        ('watch_folder', 'Watch-Ordner (relativ zum WebDAV-Root)', 'text', '/Paperless-Uploads'),
        ('timeout', 'HTTP-Timeout (Sekunden)', 'number', '30'),
        ('verify_ssl', 'SSL-Zertifikat pr\u00fcfen (false bei selbstsigniert)', 'checkbox', True),
    ]),
    ('sync', 'Synchronisation', [
        ('poll_interval', 'Poll-Intervall (Sekunden)', 'number', '10'),
        ('move_to_trash_after_upload', 'Nach Upload in Papierkorb verschieben', 'checkbox', True),
        ('allowed_extensions', 'Erlaubte Dateiendungen (kommagetrennt)', 'list', '.pdf, .png, .jpg, .jpeg, .tiff'),
        ('create_tags', 'Tags in Paperless automatisch anlegen', 'checkbox', True),
        ('upload_tags', 'Paperless-Tags f\u00fcr Uploads (kommagetrennt)', 'list', 'Nextcloud-Sync'),
    ]),
    ('logging', 'Logging', [
        ('level', 'Log-Level', 'select', 'INFO'),
        ('file', 'Log-Datei (leer = nur Konsole)', 'text', ''),
    ]),
    ('webapp', 'WebApp (nur Befehl serve)', [
        ('allowed_ips', 'Erlaubte IPs/Netzwerke (kommagetrennt, leer = keine Einschr\u00e4nkung)', 'list', ''),
        ('lock_base_urls', 'Basis-URLs systemweit festlegen (paperless.base_url / nextcloud.base_url im Connector-Formular schreibgesch\u00fctzt)', 'checkbox', False),
        ('tls_enabled', 'TLS/HTTPS f\u00fcr die WebApp aktivieren (empfohlen bei Zugriff \u00fcber das Netzwerk)', 'checkbox', False),
        ('tls_cert', 'TLS-Zertifikat (PEM, Pfad auf dem Server)', 'text', ''),
        ('tls_key', 'TLS-Private-Key (PEM, Pfad auf dem Server)', 'text', ''),
        ('block_private_urls', 'Private/Loopback-Ziel-URLs bei Connector-Tests ablehnen (SSRF-Schutz; deaktivieren, wenn Paperless/Nextcloud im LAN erreichbar sind)', 'checkbox', False),
    ]),
    ('update', 'Auto-Update (GitHub main)', [
        ('enabled', 'Automatisch auf neue Version von GitHub main prüfen und aktualisieren', 'checkbox', True),
        ('interval', 'Prüfintervall (z.B. 30m = Minuten, 12h = Stunden, 1d = Tage)', 'text', '1d'),
        ('on_update', 'Nach einem Update: Services automatisch neu starten (Admins per Popup informieren) ODER nur Popup in der WebApp anzeigen', 'select', 'restart'),
    ]),
]

LOG_LEVELS = ['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL']


def fmt_local(ts: str | None) -> str:
    """Wandelt einen UTC-Zeitstempel aus der DB (SQLite ``datetime('now')``,
    Format ``%Y-%m-%d %H:%M:%S``) in die lokale Serverzeit um.

    Anzeigezwecke: In der Datenbank bleiben alle Zeitstempel UTC; nur die
    Darstellung in der WebApp erfolgt in der Zeitzone des Serverstandorts.
    """
    if not ts:
        return '-'
    try:
        dt = datetime.strptime(ts, '%Y-%m-%d %H:%M:%S').replace(tzinfo=timezone.utc)
    except ValueError:
        return ts
    return dt.astimezone().strftime('%Y-%m-%d %H:%M:%S')


def _select_options(field: str) -> list[str]:
    """Optionen f\u00fcr Select-Felder des Konfigurationsformulars."""
    if field == 'on_update':
        return list(UPDATE_ACTIONS)
    return LOG_LEVELS


def _config_value(config: dict, section: str, field: str, default):
    """Liest einen Wert aus der geparsten config.yaml (mit Fallbacks)."""
    sec = config.get(section)
    if not isinstance(sec, dict):
        return default
    value = sec.get(field, default)
    if isinstance(value, bool):
        return value
    if isinstance(value, list):
        return ', '.join(str(v) for v in value)
    return value


def _parse_config_form(form: dict) -> tuple[dict, list[str]]:
    """Baut aus den Formularfeldern wieder ein config-Dict. Returns (config, errors)."""
    config: dict = {}
    errors: list[str] = []
    for section, _title, fields in CONFIG_SCHEMA:
        sec: dict = {}
        for field, _label, ftype, default in fields:
            name = f'{section}.{field}'
            raw = form.get(name)
            if ftype == 'checkbox':
                sec[field] = raw is not None  # Checkbox nur gesendet, wenn angehakt
            elif ftype == 'number':
                try:
                    sec[field] = int(raw) if raw not in (None, '') else int(default)
                except (ValueError, TypeError):
                    errors.append(f'{section}.{field}: „{raw}“{tr("err.not_number_suffix")}')
                    sec[field] = int(default) if str(default).isdigit() else 0
            elif ftype == 'list':
                sec[field] = [t.strip() for t in re.split(r'[,\n]', raw or '') if t.strip()]
            elif ftype == 'select':
                valid = _select_options(field)
                sec[field] = raw if raw in valid else str(default)
            else:
                sec[field] = raw if raw is not None else ''
        config[section] = sec
    return config, errors


def classify_connection_error(e: Exception, url: str = '') -> str:
    """Detaillierte Fehlerdiagnose für Verbindungsfehler (Nextcloud/Paperless).

    Unterscheidet SSL/TLS (mit MITM-Hinweis), DNS, verweigerte Verbindung,
    Zeitüberschreitung und allgemeine Erreichbarkeit — jeweils mit Ziel-URL/Host.
    """
    msg = str(e)
    low = msg.lower()
    host = ''
    m = re.match(r'https?://([^/:]+)', url or '')
    if m:
        host = m.group(1)
    target = tr('cls.target', url=url) if url else (tr('cls.host', host=host) if host else '')
    prefix = f" [{target}]" if target else ''

    if 'ssl' in low or 'certificate' in low or 'tls' in low:
        return tr('cls.ssl', prefix=prefix, msg=msg)
    if 'getaddrinfo' in low or 'name or service not known' in low or 'nodename' in low or 'dns' in low:
        hint = f"getent hosts {host}" if host else 'getent hosts <hostname>'
        hostpart = f" '{host}'" if host else ''
        return tr('cls.dns', prefix=prefix, hostpart=hostpart, msg=msg, hint=hint)
    if 'connection refused' in low:
        return tr('cls.refused', prefix=prefix, msg=msg)
    if 'timed out' in low or 'timeout' in low:
        return tr('cls.timeout', prefix=prefix, msg=msg)
    return tr('cls.unreachable', prefix=prefix, msg=msg)


def classify_nextcloud_error(e: Exception, url: str = '') -> str:
    """Alias für Nextcloud-Fehler (mit Ziel-URL für detailliertere Meldung)."""
    return classify_connection_error(e, url)


class RingBufferHandler(logging.Handler):
    """Logging-Handler, der die letzten N Eintr\u00e4ge im Speicher h\u00e4lt.

    Wird an den Root-Logger geh\u00e4ngt und erm\u00f6glicht die Log-Einsicht
    in der WebApp.
    """

    def __init__(self, capacity: int = 1000) -> None:
        super().__init__()
        self.capacity = capacity
        self.records: deque[dict] = deque(maxlen=capacity)
        self.setFormatter(logging.Formatter('%(asctime)s [%(levelname)s] %(name)s: %(message)s',
                                              datefmt='%Y-%m-%d %H:%M:%S'))

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self.records.append({
                'time': self.formatter.formatTime(record, '%Y-%m-%d %H:%M:%S'),
                'level': record.levelname,
                'logger': record.name,
                'message': record.getMessage(),
            })
        except Exception:
            self.handleError(record)


class WebApp:
    """Kern der WebApp: Datenbank, Sessions, Routen und Templating.

    Attributes:
        db: Die SQLite-Datenbank.
        secret: Server-Secret f\u00fcr CSRF-Tokens.
        log_buffer: Ringpuffer f\u00fcr die Log-Einsicht.
        allowed_ips: Originale Allowlist aus der Konfiguration.
    """

    def __init__(self, db_path: str, secret: bytes | None = None,
                 allowed_ips: list[str] | None = None,
                 config_path: str = 'config.yaml') -> None:
        self.db = Database(db_path)
        self.secret = secret if secret is not None else get_server_secret(db_path)
        self.log_buffer = RingBufferHandler()
        self.config_path = config_path
        self._allowed_networks: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = []
        self._allowed_raw: list[str] = []
        self.set_allowed_ips(allowed_ips or [])
        self.webapp_config = WebappConfig(allowed_ips=self.allowed_ips)
        # TLS/SSRF-Einstellungen (werden bei reload_config_settings aktualisiert)
        self.tls_enabled = False
        self.tls_cert = ''
        self.tls_key = ''
        self.block_private_urls = False
        # Auto-Update (GitHub main) — Default: aktiv, täglich
        self.update_enabled = True
        self.update_interval = '1d'
        self.update_on_update = UPDATE_ACTION_DEFAULT
        self._update_state_file = self.db.path + '.last-update-check'
        self._update_notice_file = self.db.path + '.update-notice.json'
        self._update_running = False
        self.update_notice = self._load_update_notice()
        # Brute-Force-Schutz: fehlgeschlagene Logins pro (IP, Benutzername)
        self._login_failures: dict[str, tuple[int, float]] = {}
        self._login_lock = threading.Lock()
        # Abgebrochene Läufe (Service-Neustart/Update) als failed markieren,
        # damit der Auto-Sync nicht ewig blockiert bleibt
        stale = self.db.fail_stale_running_runs()
        if stale:
            logger.warning("Auto-Sync: %d durch Neustart abgebrochene(r) Lauf/Läufe als fehlgeschlagen markiert.", stale)
        self.reload_config_settings()
        # Hintergrund-Scheduler für automatische Syncs (auto_sync=1)
        self._scheduler_stop = threading.Event()
        self._scheduler_thread: threading.Thread | None = None

    def set_allowed_ips(self, allowed_ips: list[str]) -> None:
        """Setzt die IP-Allowlist und parst die Einträge (CIDR oder einzelne IP).

        Ungültige Einträge werden als Klartext-Einträge gemerkt und matchen nie.
        """
        self.allowed_ips = list(allowed_ips)
        self._allowed_networks = []
        self._allowed_raw = []
        for entry in self.allowed_ips:
            try:
                self._allowed_networks.append(ipaddress.ip_network(entry, strict=False))
            except ValueError:
                self._allowed_raw.append(entry)

    def reload_config_settings(self) -> None:
        """Lädt webapp-Einstellungen (Allowlist, URL-Sperre, systemweite Basis-URLs) aus der config.yaml neu."""
        try:
            cfg = load_webapp_config(self.config_path)
        except ConfigError as e:
            logger.warning("Neuladen der WebApp-Einstellungen aus %s fehlgeschlagen: %s",
                           self.config_path, e)
            return
        self.webapp_config = cfg
        self.set_allowed_ips(cfg.allowed_ips)
        self.tls_enabled = cfg.tls_enabled
        self.tls_cert = cfg.tls_cert
        self.tls_key = cfg.tls_key
        self.block_private_urls = cfg.block_private_urls
        self.update_enabled = cfg.update_enabled
        self.update_interval = cfg.update_interval
        self.update_on_update = cfg.update_on_update
        logger.info("WebApp-Einstellungen neu geladen (%s): allowed_ips=%s, lock_base_urls=%s, tls=%s, block_private_urls=%s, update=%s/%s",
                    self.config_path, ', '.join(cfg.allowed_ips) or '(leer)',
                    cfg.lock_base_urls, cfg.tls_enabled, cfg.block_private_urls,
                    cfg.update_enabled, cfg.update_interval)

    @property
    def base_urls_locked(self) -> bool:
        """True, wenn die Basis-URLs systemweit vorgegeben sind."""
        return bool(self.webapp_config.lock_base_urls)

    @property
    def locked_paperless_url(self) -> str:
        return self.webapp_config.paperless_base_url if self.base_urls_locked else ''

    @property
    def locked_nextcloud_url(self) -> str:
        return self.webapp_config.nextcloud_base_url if self.base_urls_locked else ''

    def apply_locked_urls(self, values: dict) -> dict:
        """Erzwingt die systemweiten Basis-URLs in einem Formular-Dict (serverseitig).

        Greift nur, wenn die Sperre aktiv ist UND eine systemweite URL konfiguriert ist.
        """
        if self.base_urls_locked:
            if self.locked_paperless_url:
                values['paperless_base_url'] = self.locked_paperless_url
            if self.locked_nextcloud_url:
                values['nextcloud_base_url'] = self.locked_nextcloud_url
        return values

    def reload_allowed_ips(self) -> None:
        """Lädt die IP-Allowlist aus der config.yaml neu (z.B. nach Änderung über /config).

        Wirksam ohne Neustart. Bei Fehlern bleibt die bisherige Allowlist aktiv.
        """
        try:
            allowed = load_webapp_config(self.config_path).allowed_ips
        except ConfigError as e:
            logger.warning("Neuladen der IP-Allowlist aus %s fehlgeschlagen: %s",
                           self.config_path, e)
            return
        self.set_allowed_ips(allowed)
        logger.info("IP-Allowlist neu geladen (%s): %s",
                    self.config_path, ', '.join(self.allowed_ips) or '(leer = keine Einschränkung)')

    def ip_allowed(self, client_ip: str) -> bool:
        """Prüft, ob eine Client-IP gegen die Allowlist verstoßen darf.

        Ohne konfigurierte Allowlist ist jeder Zugriff erlaubt.

        Args:
            client_ip: IP-Adresse des Clients.

        Returns:
            ``True`` wenn der Zugriff erlaubt ist.
        """
        if not self.allowed_ips:
            return True
        if client_ip in self._allowed_raw:
            return True
        try:
            addr = ipaddress.ip_address(client_ip)
        except ValueError:
            return False
        return any(addr in net for net in self._allowed_networks)

    def validate_target_url(self, url: str) -> str | None:
        """Pr\u00fcft eine Ziel-URL gegen SSRF (nur http/https, keine internen/loopback-Adressen).

        Args:
            url: Die zu pr\u00fcfende URL (Paperless/Nextcloud-Basis-URL).

        Returns:
            ``None`` wenn die URL erlaubt ist, sonst eine Fehlerkategorie
            (``'scheme'``, ``'host'`` oder ``'blocked'``).
        """
        if not re.match(r'^https?://', url or ''):
            return 'scheme'
        host = urlsplit(url).hostname or ''
        if not host:
            return 'host'
        try:
            infos = socket.getaddrinfo(host, None)
        except (socket.gaierror, UnicodeError):
            return 'host'
        for info in infos:
            try:
                addr = ipaddress.ip_address(info[4][0])
            except ValueError:
                return 'blocked'
            if addr.is_loopback or addr.is_link_local or addr.is_unspecified \
                    or addr.is_multicast or addr.is_reserved:
                return 'blocked'
            if self.block_private_urls and addr.is_private:
                return 'blocked'
        return None

    def _login_blocked(self, key: str) -> bool:
        """True, wenn f\u00fcr diesen Schl\u00fcssel (IP+User) das Login-Limit erreicht ist."""
        now = datetime.now(timezone.utc).timestamp()
        with self._login_lock:
            count, first = self._login_failures.get(key, (0, now))
            if now - first > LOGIN_WINDOW_SECONDS:
                count, first = 0, now
            return count >= LOGIN_MAX_FAILURES

    def _login_failed(self, key: str) -> None:
        """Registriert einen fehlgeschlagenen Login-Versuch."""
        now = datetime.now(timezone.utc).timestamp()
        with self._login_lock:
            count, first = self._login_failures.get(key, (0, now))
            if now - first > LOGIN_WINDOW_SECONDS:
                count, first = 0, now
            self._login_failures[key] = (count + 1, first)
            # gelegentlich alte Eintr\u00e4ge entfernen
            if len(self._login_failures) > 1000:
                self._login_failures = {k: v for k, v in self._login_failures.items()
                                        if now - v[1] <= LOGIN_WINDOW_SECONDS}

    def _login_succeeded(self, key: str) -> None:
        """Setzt den Fehlversuch-Z\u00e4hler nach erfolgreichem Login zur\u00fcck."""
        with self._login_lock:
            self._login_failures.pop(key, None)

    def _is_secure_request(self, handler: BaseHTTPRequestHandler) -> bool:
        """True, wenn der Request \u00fcber TLS lief (direkt oder per Reverse-Proxy X-Forwarded-Proto)."""
        if self.tls_enabled:
            return True
        proto = (handler.headers.get('X-Forwarded-Proto') or '').strip().lower()
        return proto == 'https'

    def install_log_handler(self, level: str = "INFO") -> None:
        """H\u00e4ngt den Ringpuffer-Handler an den Root-Logger (für die Log-Seite)."""
        root = logging.getLogger()
        root.setLevel(getattr(logging, level.upper(), logging.INFO))
        if not any(isinstance(h, RingBufferHandler) for h in root.handlers):
            root.addHandler(self.log_buffer)

    # ------------------------------------------------------------------
    # Templating
    # ------------------------------------------------------------------

    def page(self, title: str, content: str, user: dict | None = None,
             notice: str = '', error: str = '') -> str:
        """Rendert eine vollst\u00e4ndige HTML-Seite mit Navigation."""
        if user:
            nav = (
                f'<a href="/">{tr("nav.dashboard")}</a>'
                f'<a href="/connectors/new">{tr("nav.new_connector")}</a>'
                f'<a href="/syncs">{tr("nav.syncs")}</a>'
                + (f'<a href="/users">{tr("nav.users")}</a>' if user['role'] == 'admin' else '')
                + (f'<a href="/config">{tr("nav.config")}</a>' if user['role'] == 'admin' else '')
                + f'<a href="/logs">{tr("nav.logs")}</a>'
            )
            lang = normalize(user.get('lang')) if user.get('lang') else get_lang()
            lang_options = ''.join(
                f'<option value="{code}"{" selected" if code == lang else ""}>{esc(name)}</option>'
                for code, name in LOCALES.items()
            )
            lang_form = (f'<form method="post" action="/language" style="display:inline;margin-right:0.5rem">'
                         f'<input type="hidden" name="csrf" value="{esc(user.get("csrf", ""))}">'
                         f'<label style="display:inline;margin:0" title="{tr("ui.language")}">'
                         f'<select name="lang" style="width:auto;padding:0.2rem 0.4rem;font-size:0.85rem" '
                         f'onchange="this.form.submit()">{lang_options}</select></label></form>')
            user_box = (f'<span class="user">{esc(user["username"])} '
                        f'({tr("role.admin") if user["role"] == "admin" else tr("role.user")})</span>'
                        + lang_form +
                        f'<form method="post" action="/logout" style="display:inline">'
                        f'<input type="hidden" name="csrf" value="{esc(user.get("csrf", ""))}">'
                        f'<button class="small secondary" type="submit">{tr("ui.logout")}</button></form>')
        else:
            nav = ''
            user_box = ''
        notice_html = f'<div class="notice">{esc(notice)}</div>' if notice else ''
        error_html = f'<div class="error">{esc(error)}</div>' if error else ''
        update_popup = self._update_notice_html(user) if user else ''
        return f"""<!DOCTYPE html>
<html lang="{get_lang()}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} - paperless-nextcloud-connector</title>
<style>{PAGE_STYLE}</style>
</head>
<body>
<header><span class="brand">paperless-nextcloud-connector</span>
<nav>{nav}</nav><span class="spacer"></span>{user_box}</header>
<main>
{notice_html}{error_html}
{content}
</main>
{update_popup}
<footer class="muted" style="text-align:center;padding:1rem;font-size:0.75rem">v{__version__}</footer>
</body>
</html>"""

    def login_page(self, error: str = '', csrf: str = '') -> str:
        """Rendert die Login-Seite (mit CSRF-Token gegen Login-CSRF)."""
        content = f"""
<div class="card" style="max-width:380px;margin:3rem auto">
<h1>{tr('login.title')}</h1>
<form method="post" action="/login">
<input type="hidden" name="csrf" value="{esc(csrf)}">
<label for="username">{tr('ui.username')}</label>
<input type="text" id="username" name="username" required autofocus autocomplete="username">
<label for="password">{tr('ui.password')}</label>
<input type="password" id="password" name="password" required autocomplete="current-password">
<button type="submit">{tr('login.title')}</button>
</form>
</div>"""
        return self.page(f'{tr("login.title")}', content, error=error)

    # ------------------------------------------------------------------
    # Formulare
    # ------------------------------------------------------------------

    def _connector_form(self, action: str, csrf: str, conn: dict | None,
                        users: list | None, selected_user_id: int | None,
                        error: str = '', locked_urls: tuple[str, str] | None = None) -> str:
        """Rendert das Connector-Formular (anlegen/bearbeiten)."""
        c = conn or {}
        raw_tags = c.get('paperless_tags', '')
        if isinstance(raw_tags, str):
            # DB-Zeile: paperless_tags ist ein JSON-String (z.B. '["A", "B"]') -> als Liste anzeigen
            try:
                parsed = json.loads(raw_tags)
                tags_value = ', '.join(str(t) for t in parsed) if isinstance(parsed, list) else raw_tags
            except (json.JSONDecodeError, TypeError):
                tags_value = raw_tags
        else:
            tags_value = ', '.join(connector_tags(c)) if c else ''
        # Systemweite URL-Sperre: Felder schreibgeschützt, Wert = systemweite URL
        locked_paperless, locked_nextcloud = locked_urls if locked_urls else ('', '')
        paperless_value = locked_paperless or c.get('paperless_base_url', '')
        nextcloud_value = locked_nextcloud or c.get('nextcloud_base_url', '')
        paperless_lock_attr = 'disabled' if locked_paperless else ''
        nextcloud_lock_attr = 'disabled' if locked_nextcloud else ''
        # verify_ssl-Default: bestehender Connector-Wert, sonst systemweiter Default aus config.yaml
        if c and 'verify_ssl' in c:
            verify_ssl_val = bool(c['verify_ssl'])
        else:
            verify_ssl_val = self.webapp_config.nextcloud_verify_ssl
        verify_ssl_checked = ' checked' if verify_ssl_val else ''
        # auto_sync-Default: bestehender Connector-Wert, sonst automatisch (Scanintervall)
        auto_sync_val = bool(c['auto_sync']) if c and 'auto_sync' in c else True
        auto_sync_checked = ' checked' if auto_sync_val else ''
        paperless_lock_note = (f'<p class="muted">{tr("conn.locked_note")}</p>'
                               if locked_paperless else '')
        nextcloud_lock_note = (f'<p class="muted">{tr("conn.locked_note")}</p>'
                               if locked_nextcloud else '')
        if users is not None:
            options = ''.join(
                f'<option value="{u["id"]}"{" selected" if u["id"] == selected_user_id else ""}>'
                f'{esc(u["username"])}</option>'
                for u in users
            )
            owner_field = (f'<label for="user_id">{tr("col.owner")}</label>'
                           f'<select id="user_id" name="user_id">{options}</select>')
        else:
            owner_field = ''
        hint = (f'<p class="muted">{tr("conn.keep_pw")}</p>'
                if c else '')
        return f"""
<div class="card">
<h1>{'Connector bearbeiten' if c else 'Connector anlegen'}</h1>
<form method="post" action="{esc(action)}">
<input type="hidden" name="csrf" value="{esc(csrf)}">
{owner_field}
<label for="name">{tr('col.name')}</label>
<input type="text" id="name" name="name" required value="{esc(c.get('name', ''))}">
<h2>Paperless-ngx</h2>
<label for="paperless_base_url">{tr('conn.base_url')}</label>
<input type="url" id="paperless_base_url" name="paperless_base_url" required {paperless_lock_attr}
       placeholder="https://paperless.example.com" value="{esc(paperless_value)}">
{paperless_lock_note}
<label for="paperless_token">{tr('conn.api_token')} <button type="button" class="hint-btn" data-modal="modal-paperless-token" title="{tr('conn.hint_token')}">?</button></label>
<input type="password" id="paperless_token" name="paperless_token" {'' if c else 'required'}
       value="{esc(c.get('paperless_token', '')) if c else ''}" autocomplete="off">
<label for="paperless_tags">{tr('conn.tags_label')}</label>
<input type="text" id="paperless_tags" name="paperless_tags"
       placeholder="{tr('conn.tags_ph')}" value="{esc(tags_value)}">
<h2>Nextcloud</h2>
<label for="nextcloud_base_url">{tr('conn.base_url')}</label>
<input type="url" id="nextcloud_base_url" name="nextcloud_base_url" required {nextcloud_lock_attr}
       placeholder="https://cloud.example.com" value="{esc(nextcloud_value)}">
{nextcloud_lock_note}
<label for="nextcloud_username">{tr('ui.username')}</label>
<input type="text" id="nextcloud_username" name="nextcloud_username" required
       value="{esc(c.get('nextcloud_username', ''))}">
<label for="nextcloud_password">{tr('conn.app_password')} <button type="button" class="hint-btn" data-modal="modal-nextcloud-pass" title="{tr('conn.hint_pass')}">?</button></label>
<input type="password" id="nextcloud_password" name="nextcloud_password" {'' if c else 'required'}
       value="{esc(c.get('nextcloud_password', '')) if c else ''}" autocomplete="off">
<label for="watch_folder">{tr('conn.folder_label')}</label>
<input type="text" id="watch_folder" name="watch_folder" required
       placeholder="/Paperless-Uploads" value="{esc(c.get('watch_folder', '/'))}">
<div><span id="watch_folder_hint" class="muted"></span></div>
<label style="font-weight:400;display:flex;gap:0.5rem;align-items:center">
<input type="checkbox" id="nextcloud_verify_ssl" name="nextcloud_verify_ssl"{verify_ssl_checked}>
 {tr('conn.verify_ssl')}</label>
<div id="verify_ssl_warning" class="hint-err" style="display:none;margin:0.3rem 0 0 1.6rem">
 {tr("conn.verify_warn")}</div>
<h2>{tr("conn.sync_section")}</h2>
<label style="font-weight:400;display:flex;gap:0.5rem;align-items:center">
<input type="checkbox" id="auto_sync" name="auto_sync"{auto_sync_checked}>
 {tr('conn.auto_sync')}</label>
<p class="muted">{tr('conn.auto_sync_hint')}</p>
{hint}
<button type="submit">{tr('ui.save')}</button>
<button type="button" id="test-connection-btn" class="secondary">{tr('conn.test_btn')}</button>
<a class="btn secondary" href="/">{tr('ui.cancel')}</a>
<div id="test-result" class="test-result"></div>
</form>
</div>
{connector_form_modals()}
{connector_form_js()}"""

    # ------------------------------------------------------------------
    # Request-Handling
    # ------------------------------------------------------------------

    def handle(self, handler: BaseHTTPRequestHandler, method: str) -> None:
        """Dispatcht eine HTTP-Anfrage an die passende Route."""
        split = urlsplit(handler.path)
        path = split.path
        query = dict(parse_qsl(split.query))

        # IP-Allowlist: nicht erlaubte Clients bekommen 403, bevor irgendetwas anderes passiert
        client_ip = handler.client_address[0] if handler.client_address else ''
        if not self.ip_allowed(client_ip):
            logger.warning("Zugriff von nicht erlaubter IP %s verweigert (%s %s)",
                           client_ip, method, path)
            self.send_html(handler, 403, self.page(
                f'{tr("err.forbidden")}',
                f'<div class="card"><h1>403 - {tr("err.forbidden")}</h1>'
                f'<p>{tr("err.forbidden_body")}</p></div>'))
            return

        form: dict[str, str] = {}
        if method == 'POST':
            try:
                length = int(handler.headers.get('Content-Length') or 0)
            except ValueError:
                length = 0
            if length > MAX_BODY_SIZE:
                logger.warning("POST %s abgelehnt: Body %d Bytes > Limit %d (%s)",
                               path, length, MAX_BODY_SIZE, client_ip)
                self.send_html(handler, 413, self.page(
                    f'{tr("err.413")}',
                    f'<div class="card"><h1>413 - {tr("err.413")}</h1>'
                    f'<p>{tr("err.413_body")}</p></div>'))
                return
            body = handler.rfile.read(length).decode('utf-8', errors='replace') if length else ''
            form = dict(parse_qsl(body))

        cookie_header = handler.headers.get('Cookie', '')
        jar = cookies.SimpleCookie()
        try:
            jar.load(cookie_header)
        except cookies.CookieError:
            pass
        session_token = jar[SESSION_COOKIE].value if SESSION_COOKIE in jar else ''
        user = self.db.get_session_user(session_token) if session_token else None
        user_dict = dict(user) if user else None
        if user_dict is not None:
            user_dict['csrf'] = csrf_token(self.secret, session_token)
        # Sprache des Requests setzen: bei Login aus der Benutzer-Spalte (persistent),
        # sonst aus dem Cookie (z. B. Login-Seite nach Logout), sonst Default (en)
        if user_dict is not None and user_dict.get('lang'):
            set_lang(user_dict['lang'])
        else:
            set_lang(jar[COOKIE_NAME].value if COOKIE_NAME in jar else None)

        routes = [
            ('GET', r'^/login$', self.route_login_get, False),
            ('POST', r'^/login$', self.route_login_post, False),
            ('POST', r'^/logout$', self.route_logout, True),
            ('POST', r'^/language$', self.route_language, False),
            ('GET', r'^/$', self.route_dashboard, True),
            ('GET', r'^/connectors/new$', self.route_connector_new_get, True),
            ('POST', r'^/connectors/new$', self.route_connector_new_post, True),
            ('GET', r'^/connectors/(\d+)/edit$', self.route_connector_edit_get, True),
            ('POST', r'^/connectors/(\d+)/edit$', self.route_connector_edit_post, True),
            ('POST', r'^/connectors/(\d+)/delete$', self.route_connector_delete, True),
            ('POST', r'^/api/nextcloud/check-folder$', self.route_check_folder, True),
            ('POST', r'^/api/nextcloud/create-folder$', self.route_create_folder, True),
            ('POST', r'^/api/test-connection$', self.route_test_connection, True),
            ('GET', r'^/syncs$', self.route_syncs, True),
            ('POST', r'^/connectors/(\d+)/sync$', self.route_connector_sync, True),
            ('GET', r'^/config$', self.route_config_get, True),
            ('POST', r'^/config$', self.route_config_post, True),
            ('GET', r'^/users$', self.route_users, True),
            ('GET', r'^/users/new$', self.route_user_new_get, True),
            ('POST', r'^/users/new$', self.route_user_new_post, True),
            ('GET', r'^/users/(\d+)/edit$', self.route_user_edit_get, True),
            ('POST', r'^/users/(\d+)/edit$', self.route_user_edit_post, True),
            ('POST', r'^/users/(\d+)/delete$', self.route_user_delete, True),
            ('GET', r'^/logs$', self.route_logs, True),
            ('POST', r'^/update-notice/dismiss$', self.route_update_notice_dismiss, True),
            ('POST', r'^/config/check-update$', self.route_config_check_update, True),
            ('POST', r'^/config/install-update$', self.route_config_install_update, True),
        ]

        for r_method, pattern, func, needs_auth in routes:
            if r_method != method:
                continue
            match = re.match(pattern, path)
            if not match:
                continue
            if needs_auth and user_dict is None:
                self.redirect(handler, '/login')
                return
            try:
                func(handler, user_dict, session_token, query, form, *match.groups())
            except Exception as e:
                # Rohtext der Exception nur ins Log, nicht an den Client
                logger.exception("Fehler bei %s %s", method, path)
                self.send_html(handler, 500, self.page(
                    f'{tr("ui.error")}', f'<div class="card"><h1>{tr("err.500")}</h1>'
                              f'<p>{tr("err.500_body")}</p></div>', user_dict))
            return

        self.send_html(handler, 404, self.page(
            f'{tr("err.not_found")}', f'<div class="card"><h1>{tr("err.404")}</h1></div>',
            user_dict))

    # -- Hilfsmethoden f\u00fcr Antworten --------------------------------

    def send_html(self, handler: BaseHTTPRequestHandler, status: int, body: str,
                  extra_headers: list[tuple[str, str]] | None = None) -> None:
        data = body.encode('utf-8')
        handler.send_response(status)
        handler.send_header('Content-Type', 'text/html; charset=utf-8')
        handler.send_header('Content-Length', str(len(data)))
        for key, value in SECURITY_HEADERS:
            handler.send_header(key, value)
        for key, value in (extra_headers or []):
            handler.send_header(key, value)
        handler.end_headers()
        handler.wfile.write(data)

    def send_json(self, handler: BaseHTTPRequestHandler, status: int, payload: dict) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode('utf-8')
        handler.send_response(status)
        handler.send_header('Content-Type', 'application/json; charset=utf-8')
        handler.send_header('Content-Length', str(len(data)))
        handler.send_header('Cache-Control', 'no-store')
        for key, value in SECURITY_HEADERS:
            handler.send_header(key, value)
        handler.end_headers()
        handler.wfile.write(data)

    def redirect(self, handler: BaseHTTPRequestHandler, location: str,
                 extra_headers: list[tuple[str, str]] | None = None) -> None:
        handler.send_response(303)
        # CR/LF entfernen (Header-Injection verhindern), dann latin-1-sicher kodieren
        location = re.sub(r'[\r\n]', '', location)
        handler.send_header('Location', quote(location, safe='/?=&'))
        for key, value in (extra_headers or []):
            handler.send_header(key, value)
        handler.send_header('Content-Length', '0')
        handler.end_headers()

    def check_csrf(self, user_dict: dict, session_token: str, form: dict) -> bool:
        return verify_csrf(self.secret, session_token, form.get('csrf', ''))

    def check_folder_exists(self, base_url: str, username: str, password: str,
                            folder: str, timeout: int = 8, verify_ssl: bool = True) -> tuple[str, str]:
        """Prüft per WebDAV, ob ein Ordner in Nextcloud existiert.

        Args:
            base_url: Nextcloud-Basis-URL.
            username: Nextcloud-Benutzername.
            password: App-Passwort.
            folder: Zu prüfender Ordner (relativ zum WebDAV-Root).
            timeout: HTTP-Timeout in Sekunden.

        Returns:
            Tuple aus Status und Nachricht. Status ist einer von:
            ``'ok'`` (Ordner existiert), ``'not_found'`` (Ordner fehlt),
            ``'auth_error'`` (Zugangsdaten falsch) oder ``'error'`` (nicht erreichbar).
        """
        folder = normalize_watch_folder(folder)
        url_error = self.validate_target_url(base_url)
        if url_error is not None:
            logger.warning("URL-Pr\u00fcfung abgelehnt (%s): %s", url_error, base_url)
            return 'blocked', tr('err.url_blocked')
        client = NextcloudClient(
            base_url=base_url.rstrip('/'),
            username=username,
            password=password,
            watch_folder=folder,
            timeout=timeout,
            verify_ssl=verify_ssl,
        )
        try:
            if client.folder_exists(folder):
                return 'ok', f"{tr('folder.prefix')}{folder}{tr('folder.exists_suffix')}"
            return 'not_found', f"{tr('folder.prefix')}{folder}{tr('folder.not_found_suffix')}"
        except NextcloudAuthError as e:
            return 'auth_error', f"{tr('err.nc_auth_prefix')}{e}"
        except NextcloudError as e:
            return 'error', classify_nextcloud_error(e, base_url)
        finally:
            client.close()


    def can_manage_connector(self, user_dict: dict, conn: dict) -> bool:
        """Admins d\u00fcrfen alle Connectoren verwalten, Benutzer nur eigene."""
        return user_dict['role'] == 'admin' or conn['user_id'] == user_dict['id']

    # ------------------------------------------------------------------
    # Routen: Auth
    # ------------------------------------------------------------------

    def route_login_get(self, handler, user, token, query, form) -> None:
        if user:
            self.redirect(handler, '/')
            return
        # Double-Submit-Cookie als CSRF-Schutz f\u00fcr das Login-Formular
        login_csrf = secrets.token_urlsafe(32)
        secure = '; Secure' if self._is_secure_request(handler) else ''
        cookie = f'{LOGIN_CSRF_COOKIE}={login_csrf}; Path=/; HttpOnly; SameSite=Lax{secure}'
        self.send_html(handler, 200, self.login_page(csrf=login_csrf),
                       extra_headers=[('Set-Cookie', cookie)])

    def route_login_post(self, handler, user, token, query, form) -> None:
        username = form.get('username', '').strip()
        password = form.get('password', '')
        client_ip = handler.client_address[0] if handler.client_address else ''
        # Login-CSRF: Formular-Token muss zum Cookie passen
        jar = cookies.SimpleCookie()
        try:
            jar.load(handler.headers.get('Cookie', ''))
        except cookies.CookieError:
            pass
        cookie_csrf = jar[LOGIN_CSRF_COOKIE].value if LOGIN_CSRF_COOKIE in jar else ''
        if not cookie_csrf or not hmac.compare_digest(cookie_csrf, form.get('csrf', '')):
            logger.warning("Login-POST ohne g\u00fcltiges CSRF-Token (%s).", client_ip)
            self.send_html(handler, 403, self.login_page(f'{tr("err.csrf")}'))
            return
        # Brute-Force-Schutz
        rl_key = f'{client_ip}:{username}'
        if self._login_blocked(rl_key):
            logger.warning("Login f\u00fcr '%s' von %s wegen zu vieler Fehlversuche abgelehnt (429).",
                           username, client_ip)
            self.send_html(handler, 429, self.login_page(f'{tr("login.too_many")}'))
            return
        row = self.db.get_user_by_name(username)
        if row is None or not verify_password(password, row['password_hash']):
            self._login_failed(rl_key)
            logger.warning("Fehlgeschlagener Login-Versuch f\u00fcr Benutzer '%s' (%s)", username, client_ip)
            self.send_html(handler, 401, self.login_page(f'{tr("login.error")}'))
            return
        self._login_succeeded(rl_key)
        new_token = new_session_token()
        self.db.create_session(new_token, row['id'], session_expiry())
        logger.info("Benutzer '%s' angemeldet.", username)
        secure = '; Secure' if self._is_secure_request(handler) else ''
        cookie = f'{SESSION_COOKIE}={new_token}; Path=/; HttpOnly; SameSite=Lax{secure}'
        self.redirect(handler, '/', extra_headers=[('Set-Cookie', cookie)])

    def route_logout(self, handler, user, token, query, form) -> None:
        if not self.check_csrf(user, token, form):
            self.send_html(handler, 403, self.page(f'{tr("ui.error")}', f'<div class="card"><p>{tr("err.csrf")}</p></div>', user))
            return
        if token:
            self.db.delete_session(token)
        secure = '; Secure' if self._is_secure_request(handler) else ''
        cookie = f'{SESSION_COOKIE}=; Path=/; HttpOnly; SameSite=Lax{secure}; Max-Age=0'
        self.redirect(handler, '/login', extra_headers=[('Set-Cookie', cookie)])

    def route_language(self, handler, user, token, query, form) -> None:
        """Ändert die UI-Sprache: persistent pro Benutzer (DB) + Cookie (für Login-Seite)."""
        if user is not None and not self.check_csrf(user, token, form):
            self.send_html(handler, 403, self.page(f'{tr("ui.error")}', f'<div class="card"><p>{tr("err.csrf")}</p></div>', user))
            return
        lang = normalize(form.get('lang', ''))
        set_lang(lang)
        headers = []
        if user is not None:
            self.db.set_user_lang(user['id'], lang)
            logger.info("Benutzer '%s' hat die Sprache auf '%s' geändert.", user['username'], lang)
        # Cookie merken, damit die Sprache auch nach dem Logout (Login-Seite) erhalten bleibt
        headers.append(('Set-Cookie', f'{COOKIE_NAME}={lang}; Path=/; SameSite=Lax; Max-Age=31536000'))
        referer = handler.headers.get('Referer') or '/'
        target = urlsplit(referer).path or '/'
        if not target.startswith('/'):
            target = '/'
        self.redirect(handler, target, extra_headers=headers)

    # ------------------------------------------------------------------
    # Routen: Dashboard & Connectoren
    # ------------------------------------------------------------------

    def route_dashboard(self, handler, user, token, query, form) -> None:
        notice = query.get('notice', '')
        if user['role'] == 'admin':
            rows = self.db.list_connectors()
        else:
            rows = self.db.list_connectors(user_id=user['id'])
        body_rows = []
        poll = self.webapp_config.sync_poll_interval
        for c in rows:
            tags = ', '.join(connector_tags(c)) or '<span class="muted">-</span>'
            last_ok = self.db.latest_sync_run(c['id'], status='success')
            running = self.db.get_running_run(c['id'])
            last_any = self.db.latest_sync_run(c['id'])
            last_ok_txt = fmt_local(last_ok['finished_at'] or last_ok['started_at']) if last_ok else f'<span class="muted">{tr("dash.never")}</span>'
            auto = bool(c['auto_sync'])
            if running is not None:
                next_txt = f'<span class="hint-warn">{tr("dash.running")}</span>'
            elif not auto:
                next_txt = f'<span class="muted">{tr("dash.manual")}</span>'
            elif last_any is not None and last_any['finished_at']:
                try:
                    finished = datetime.strptime(last_any['finished_at'], '%Y-%m-%d %H:%M:%S').replace(tzinfo=timezone.utc)
                    nxt = finished + timedelta(seconds=poll)
                    now = datetime.now(timezone.utc)
                    next_txt = (f'{tr("dash.next_at", time=nxt.astimezone().strftime("%H:%M:%S"), poll=poll)}'
                                if nxt > now else f'{tr("dash.overdue", poll=poll)}')
                except ValueError:
                    next_txt = '<span class="muted">-</span>'
            elif last_any is not None:
                next_txt = f'<span class="hint-warn">{tr("dash.running")}</span>'
            else:
                next_txt = f'<span class="hint-warn">{tr("dash.soon", poll=poll)}</span>'
            body_rows.append(
                '<tr>'
                f'<td>{esc(c["name"])}</td>'
                f'<td>{esc(c["owner"])}</td>'
                f'<td><code>{esc(c["watch_folder"])}</code></td>'
                f'<td>{esc(tags)}</td>'
                f'<td>{last_ok_txt}</td>'
                f'<td>{next_txt}</td>'
                f'<td><a class="btn small" href="/connectors/{c["id"]}/edit">{tr("ui.edit")}</a> '
                f'<form method="post" action="/connectors/{c["id"]}/sync" style="display:inline">'
                f'<input type="hidden" name="csrf" value="{esc(csrf_token(self.secret, token))}">'
                f'<button class="small" type="submit">{tr("dash.sync_start")}</button></form> '
                f'<form method="post" action="/connectors/{c["id"]}/delete" style="display:inline">'
                f'<input type="hidden" name="csrf" value="{esc(csrf_token(self.secret, token))}">'
                f'<button class="small danger" type="submit">{tr("ui.delete")}</button></form></td>'
                '</tr>'
            )
        table = (
            f'<table><tr><th>{tr("col.name")}</th><th>{tr("col.owner")}</th><th>{tr("col.folder")}</th>'
            f'<th>{tr("col.tags")}</th><th>{tr("dash.last_ok")}</th><th>{tr("dash.next_run")}</th><th>{tr("col.actions")}</th></tr>'
            + ''.join(body_rows) + '</table>'
            if body_rows else
            f'<p class="muted">{tr("dash.empty")}'
            f'<a href="/connectors/new">{tr("dash.empty_link")}</a>.</p>'
        )
        content = f'<div class="card"><h1>{tr("dash.title")}</h1><div class="table-wrap">{table}</div></div>'
        self.send_html(handler, 200, self.page(f'{tr("nav.dashboard")}', content, user, notice=notice))

    def _connector_form_data(self, form: dict) -> tuple[dict, list[str]]:
        """Validiert das Connector-Formular.

        Returns:
            Tuple aus (Daten-Dict, Fehlerliste).
        """
        errors: list[str] = []
        required = ['name', 'paperless_base_url', 'nextcloud_base_url',
                    'nextcloud_username', 'watch_folder']
        data = {key: (form.get(key) or '').strip() for key in required}
        data['paperless_token'] = (form.get('paperless_token') or '').strip()
        data['nextcloud_password'] = (form.get('nextcloud_password') or '').strip()
        data['watch_folder'] = normalize_watch_folder(data['watch_folder'])
        data['paperless_tags'] = parse_tags(form.get('paperless_tags', ''))
        data['verify_ssl'] = 'nextcloud_verify_ssl' in form
        data['auto_sync'] = 'auto_sync' in form
        # Systemweite URL-Sperre VOR der Pflichtfeld-Prüfung anwenden: bei gesperrten
        # URLs sind die Felder im Formular "disabled" und fehlen daher im POST.
        data = self.apply_locked_urls(data)
        for key in required:
            if not data[key]:
                errors.append(f"{tr('err.required_prefix')}{key}")
        if not data['paperless_token']:
            errors.append(f"{tr('err.required_token')}")
        if not data['nextcloud_password']:
            errors.append(f"{tr('err.required_pass')}")
        for key in ('paperless_base_url', 'nextcloud_base_url'):
            if data[key] and not re.match(r'^https?://', data[key]):
                errors.append(f"{key}{tr('err.url_scheme_suffix')}")
        return data, errors

    def route_connector_new_get(self, handler, user, token, query, form) -> None:
        users = self.db.list_users() if user['role'] == 'admin' else None
        selected = user['id']
        content = self._connector_form('/connectors/new', csrf_token(self.secret, token),
                                       None, users, selected, locked_urls=(self.locked_paperless_url, self.locked_nextcloud_url))
        self.send_html(handler, 200, self.page(f'{tr("nav.new_connector")}', content, user))

    def route_connector_new_post(self, handler, user, token, query, form) -> None:
        if not self.check_csrf(user, token, form):
            self.send_html(handler, 403, self.page(f'{tr("ui.error")}', f'<div class="card"><p>{tr("err.csrf")}</p></div>', user))
            return
        if user['role'] == 'admin':
            try:
                owner_id = int(form.get('user_id', ''))
            except ValueError:
                owner_id = user['id']
            if self.db.get_user(owner_id) is None:
                owner_id = user['id']
        else:
            owner_id = user['id']
        data, errors = self._connector_form_data(form)
        # (URL-Sperre wird bereits in _connector_form_data vor der Pflichtfeld-Prüfung angewendet)
        if not errors:
            # Serverseitige Live-Prüfung: Ordner muss in Nextcloud existieren
            fstatus, fmessage = self.check_folder_exists(
                data['nextcloud_base_url'], data['nextcloud_username'],
                data['nextcloud_password'], data['watch_folder'],
                verify_ssl=data.get('verify_ssl', True))
            if fstatus == 'not_found':
                # Ordner fehlt -> automatisch in Nextcloud anlegen
                cstatus, cmessage = self.create_remote_folder(
                    data['nextcloud_base_url'], data['nextcloud_username'],
                    data['nextcloud_password'], data['watch_folder'],
                    verify_ssl=data.get('verify_ssl', True))
                if cstatus in ('created', 'already_exists'):
                    logger.info("Ordner '%s' beim Anlegen automatisch erstellt (%s).",
                                data['watch_folder'], cstatus)
                else:
                    errors.append(f"{tr('col.folder')} '{data['watch_folder']}'{tr('folder.not_found_suffix')} "
                                  f"{tr('err.folder_create_suffix')}{cmessage}")
            elif fstatus == 'auth_error':
                errors.append(fmessage)
            elif fstatus == 'error':
                logger.warning("Ordnerprüfung beim Anlegen fehlgeschlagen (speichere trotzdem): %s", fmessage)
        if errors:
            users = self.db.list_users() if user['role'] == 'admin' else None
            content = f'<div class="error">{"<br>".join(esc(e) for e in errors)}</div>' + \
                self._connector_form('/connectors/new', csrf_token(self.secret, token),
                                     {**form, 'paperless_tags': form.get('paperless_tags', '')},
                                     users, owner_id, locked_urls=(self.locked_paperless_url, self.locked_nextcloud_url))
            self.send_html(handler, 400, self.page(f'{tr("nav.new_connector")}', content, user))
            return
        conn_id = self.db.create_connector(
            user_id=owner_id,
            name=data['name'],
            paperless_base_url=data['paperless_base_url'].rstrip('/'),
            paperless_token=data['paperless_token'],
            nextcloud_base_url=data['nextcloud_base_url'].rstrip('/'),
            nextcloud_username=data['nextcloud_username'],
            nextcloud_password=data['nextcloud_password'],
            watch_folder=data['watch_folder'],
            paperless_tags=data['paperless_tags'],
            verify_ssl=data.get('verify_ssl', True),
            auto_sync=data.get('auto_sync', True),
        )
        owner = self.db.get_user(owner_id)
        logger.info("Connector '%s' (ID %s) angelegt f\u00fcr Benutzer '%s' von '%s'.",
                    data['name'], conn_id, owner['username'], user['username'])
        self.redirect(handler, '/?notice=' + (f'{tr("notice.conn_created")}'))

    def _load_connector_for_user(self, user: dict, conn_id: str) -> dict | None:
        try:
            cid = int(conn_id)
        except ValueError:
            return None
        row = self.db.get_connector(cid)
        if row is None or not self.can_manage_connector(user, row):
            return None
        return dict(row)

    def route_connector_edit_get(self, handler, user, token, query, form, conn_id: str) -> None:
        conn = self._load_connector_for_user(user, conn_id)
        if conn is None:
            self.send_html(handler, 403, self.page(f'{tr("ui.error")}', f'<div class="card"><p>{tr("err.conn_forbidden")}</p></div>', user))
            return
        content = self._connector_form(f'/connectors/{conn_id}/edit', csrf_token(self.secret, token),
                                       conn, None, user['id'], locked_urls=(self.locked_paperless_url, self.locked_nextcloud_url))
        self.send_html(handler, 200, self.page(f'{tr("conn.edit_title")}', content, user))

    def route_connector_edit_post(self, handler, user, token, query, form, conn_id: str) -> None:
        if not self.check_csrf(user, token, form):
            self.send_html(handler, 403, self.page(f'{tr("ui.error")}', f'<div class="card"><p>{tr("err.csrf")}</p></div>', user))
            return
        conn = self._load_connector_for_user(user, conn_id)
        if conn is None:
            self.send_html(handler, 403, self.page(f'{tr("ui.error")}', f'<div class="card"><p>{tr("err.conn_forbidden")}</p></div>', user))
            return
        data, errors = self._connector_form_data(form)
        # Leere Passwortfelder beim Bearbeiten beibehalten
        if not data['paperless_token']:
            data['paperless_token'] = conn['paperless_token']
            errors = [e for e in errors if 'paperless_token' not in e]
        if not data['nextcloud_password']:
            data['nextcloud_password'] = conn['nextcloud_password']
            errors = [e for e in errors if 'nextcloud_password' not in e]
        if not errors:
            # Serverseitige Live-Prüfung: Ordner muss in Nextcloud existieren
            fstatus, fmessage = self.check_folder_exists(
                data['nextcloud_base_url'], data['nextcloud_username'],
                data['nextcloud_password'], data['watch_folder'],
                verify_ssl=data.get('verify_ssl', True))
            if fstatus == 'not_found':
                # Ordner fehlt -> automatisch in Nextcloud anlegen
                cstatus, cmessage = self.create_remote_folder(
                    data['nextcloud_base_url'], data['nextcloud_username'],
                    data['nextcloud_password'], data['watch_folder'],
                    verify_ssl=data.get('verify_ssl', True))
                if cstatus in ('created', 'already_exists'):
                    logger.info("Ordner '%s' beim Speichern automatisch erstellt (%s).",
                                data['watch_folder'], cstatus)
                else:
                    errors.append(f"{tr('col.folder')} '{data['watch_folder']}' existiert nicht "
                                  f"{tr('err.folder_create_suffix')}{cmessage}")
            elif fstatus == 'auth_error':
                errors.append(fmessage)
            elif fstatus == 'error':
                logger.warning("Ordnerprüfung beim Speichern fehlgeschlagen (speichere trotzdem): %s", fmessage)
        if errors:
            merged = {**conn, **form}
            content = f'<div class="error">{"<br>".join(esc(e) for e in errors)}</div>' + \
                self._connector_form(f'/connectors/{conn_id}/edit', csrf_token(self.secret, token),
                                     merged, None, user['id'], locked_urls=(self.locked_paperless_url, self.locked_nextcloud_url))
            self.send_html(handler, 400, self.page(f'{tr("conn.edit_title")}', content, user))
            return
        self.db.update_connector(
            conn['id'],
            name=data['name'],
            paperless_base_url=data['paperless_base_url'].rstrip('/'),
            paperless_token=data['paperless_token'],
            nextcloud_base_url=data['nextcloud_base_url'].rstrip('/'),
            nextcloud_username=data['nextcloud_username'],
            nextcloud_password=data['nextcloud_password'],
            watch_folder=data['watch_folder'],
            paperless_tags=data['paperless_tags'],
            verify_ssl=data.get('verify_ssl', True),
            auto_sync=data.get('auto_sync', True),
        )
        logger.info("Connector '%s' (ID %s) von '%s' aktualisiert.", data['name'], conn['id'], user['username'])
        self.redirect(handler, '/?notice=' + (f'{tr("notice.conn_saved")}'))

    def route_connector_delete(self, handler, user, token, query, form, conn_id: str) -> None:
        if not self.check_csrf(user, token, form):
            self.send_html(handler, 403, self.page(f'{tr("ui.error")}', f'<div class="card"><p>{tr("err.csrf")}</p></div>', user))
            return
        conn = self._load_connector_for_user(user, conn_id)
        if conn is None:
            self.send_html(handler, 403, self.page(f'{tr("ui.error")}', f'<div class="card"><p>{tr("err.conn_forbidden")}</p></div>', user))
            return
        self.db.delete_connector(conn['id'])
        logger.info("Connector '%s' (ID %s) von '%s' gel\u00f6scht.", conn['name'], conn['id'], user['username'])
        self.redirect(handler, '/?notice=' + (f'{tr("notice.conn_deleted")}'))

    def create_remote_folder(self, base_url: str, username: str, password: str,
                             folder: str, timeout: int = 8, verify_ssl: bool = True) -> tuple[str, str]:
        """Legt einen Ordner in Nextcloud an, falls er fehlt.

        Returns:
            Status: ``'created'``, ``'already_exists'``, ``'auth_error'`` oder ``'error'``.
        """
        folder = normalize_watch_folder(folder)
        url_error = self.validate_target_url(base_url)
        if url_error is not None:
            logger.warning("URL-Pr\u00fcfung abgelehnt (%s): %s", url_error, base_url)
            return 'blocked', tr('err.url_blocked')
        client = NextcloudClient(
            base_url=base_url.rstrip('/'),
            username=username,
            password=password,
            watch_folder=folder,
            timeout=timeout,
            verify_ssl=verify_ssl,
        )
        try:
            if client.folder_exists(folder):
                return 'already_exists', f"{tr('folder.prefix')}{folder}' existiert bereits."
            client.create_folder(folder)
            if client.folder_exists(folder):
                return 'created', f"{tr('folder.prefix')}{folder}{tr('folder.created_suffix')}"
            return 'error', f"{tr('folder.prefix')}{folder}{tr('folder.unverified_suffix')}"
        except NextcloudAuthError as e:
            return 'auth_error', f"{tr('err.nc_auth_prefix')}{e}"
        except NextcloudError as e:
            return 'error', f"{tr('folder.create_failed')}{classify_nextcloud_error(e, base_url)}"
        finally:
            client.close()

    def route_create_folder(self, handler, user, token, query, form) -> None:
        """AJAX-Endpunkt: legt den eingegebenen Nextcloud-Ordner an, falls er fehlt.

        JSON-Antwort wie bei check-folder: ``{"status": "created"|"already_exists"|
        "auth_error"|"error", "exists": bool, "message": str}``.
        """
        if not self.check_csrf(user, token, form):
            self.send_json(handler, 403, {'status': 'error', 'message': f'{tr("err.csrf")}'})
            return
        base_url = (form.get('nextcloud_base_url') or '').strip().rstrip('/')
        username = (form.get('nextcloud_username') or '').strip()
        password = form.get('nextcloud_password') or ''
        folder = (form.get('watch_folder') or '').strip()
        base_url = self.apply_locked_urls({'nextcloud_base_url': base_url})['nextcloud_base_url']
        verify_ssl = 'nextcloud_verify_ssl' in form
        if not base_url or not username or not password or not folder:
            self.send_json(handler, 200, {
                'status': 'error', 'exists': False,
                'message': f'{tr("err.nc_fill")}',
            })
            return
        status, message = self.create_remote_folder(base_url, username, password, folder, verify_ssl=verify_ssl)
        logger.info("Ordner-Anlage durch '%s': %s -> %s", user['username'], folder, status)
        self.send_json(handler, 200, {
            'status': status,
            'exists': status in ('created', 'already_exists'),
            'message': message,
        })

    def route_check_folder(self, handler, user, token, query, form) -> None:
        """AJAX-Endpunkt: prüft live, ob der eingegebene Nextcloud-Ordner existiert.

        Antwortet mit JSON: ``{"status": "ok"|"not_found"|"auth_error"|"error",
        "exists": bool, "message": str}``. Das Passwort wird nicht zurückgegeben.
        """
        if not self.check_csrf(user, token, form):
            self.send_json(handler, 403, {'status': 'error', 'message': f'{tr("err.csrf")}'})
            return
        base_url = (form.get('nextcloud_base_url') or '').strip().rstrip('/')
        username = (form.get('nextcloud_username') or '').strip()
        password = form.get('nextcloud_password') or ''
        folder = (form.get('watch_folder') or '').strip()
        # Systemweite URL-Sperre serverseitig erzwingen
        base_url = self.apply_locked_urls({'nextcloud_base_url': base_url})['nextcloud_base_url']
        verify_ssl = 'nextcloud_verify_ssl' in form
        if not base_url or not username or not password or not folder:
            self.send_json(handler, 200, {
                'status': 'error', 'exists': False,
                'message': f'{tr("err.nc_fill")}',
            })
            return
        if not re.match(r'^https?://', base_url):
            self.send_json(handler, 200, {
                'status': 'error', 'exists': False,
                'message': f'Die Nextcloud-URL{tr("err.url_scheme_suffix")}.',
            })
            return
        if self.validate_target_url(base_url) is not None:
            self.send_json(handler, 200, {
                'status': 'blocked', 'exists': False,
                'message': f'{tr("err.url_blocked")}',
            })
            return
        status, message = self.check_folder_exists(base_url, username, password, folder, verify_ssl=verify_ssl)
        logger.info("Live-Ordnerprüfung durch '%s': %s -> %s", user['username'], folder, status)
        self.send_json(handler, 200, {
            'status': status,
            'exists': status == 'ok',
            'message': message,
        })

    # ------------------------------------------------------------------
    # Routen: Benutzerverwaltung (nur Admins)
    # ------------------------------------------------------------------

    def _require_admin(self, handler, user) -> bool:
        if user['role'] != 'admin':
            self.send_html(handler, 403, self.page(
                f'{tr("ui.error")}', f'<div class="card"><p>{tr("err.admin_only")}</p></div>', user))
            return False
        return True

    def route_users(self, handler, user, token, query, form) -> None:
        if not self._require_admin(handler, user):
            return
        notice = query.get('notice', '')
        rows = []
        for u in self.db.list_users():
            rows.append(
                '<tr>'
                f'<td>{esc(u["username"])}</td>'
                f'<td>{"Admin" if u["role"] == "admin" else "Benutzer"}</td>'
                f'<td>{esc(u["created_at"])}</td>'
                f'<td><a class="btn small" href="/users/{u["id"]}/edit">{tr("ui.edit")}</a> '
                + (f'<form method="post" action="/users/{u["id"]}/delete" style="display:inline">'
                   f'<input type="hidden" name="csrf" value="{esc(csrf_token(self.secret, token))}">'
                   f'<button class="small danger" type="submit">{tr("ui.delete")}</button></form>'
                   if u['id'] != user['id'] else f'<span class="muted">{tr("users.self")}</span>')
                + '</td></tr>'
            )
        content = (f'<div class="card"><h1>{tr("nav.users")}</h1>'
                   f'<p><a class="btn small" href="/users/new">{tr("users.new_btn")}</a></p>'
                   f'<div class="table-wrap"><table><tr><th>{tr("ui.username")}</th><th>{tr("users.role_label")}</th><th>{tr("col.created")}</th><th>{tr("col.actions")}</th></tr>'
                   + ''.join(rows) + '</table></div>')
        self.send_html(handler, 200, self.page(f'{tr("nav.users")}', content, user, notice=notice))

    def _user_form(self, action: str, csrf: str, u: dict | None, error: str = '') -> str:
        """Rendert das Benutzer-Formular (anlegen/bearbeiten)."""
        is_edit = u is not None
        role_options = ''.join(
            f'<option value="{r}"{" selected" if u and u["role"] == r else ""}>'
            f'{"Admin" if r == "admin" else "Benutzer"}</option>'
            for r in ('user', 'admin')
        )
        return f"""
<div class="card" style="max-width:480px">
<h1>{'Benutzer bearbeiten' if is_edit else 'Benutzer anlegen'}</h1>
<form method="post" action="{esc(action)}">
<input type="hidden" name="csrf" value="{esc(csrf)}">
<label for="username">{tr('ui.username')}</label>
<input type="text" id="username" name="username" required value="{esc(u["username"]) if is_edit else ''}">
<label for="role">{tr('users.role_label')}</label>
<select id="role" name="role">{role_options}</select>
<label for="password">{'Neues Passwort (leer = unver\u00e4ndert)' if is_edit else 'Passwort'}</label>
<input type="password" id="password" name="password" {'' if is_edit else 'required'} autocomplete="new-password">
<button type="submit">{tr('ui.save')}</button>
<a class="btn secondary" href="/users">{tr('ui.cancel')}</a>
</form>
</div>"""

    def route_user_new_get(self, handler, user, token, query, form) -> None:
        if not self._require_admin(handler, user):
            return
        content = self._user_form('/users/new', csrf_token(self.secret, token), None)
        self.send_html(handler, 200, self.page(f'{tr("users.new_title")}', content, user))

    def route_user_new_post(self, handler, user, token, query, form) -> None:
        if not self._require_admin(handler, user):
            return
        if not self.check_csrf(user, token, form):
            self.send_html(handler, 403, self.page(f'{tr("ui.error")}', f'<div class="card"><p>{tr("err.csrf")}</p></div>', user))
            return
        username = form.get('username', '').strip()
        password = form.get('password', '')
        role = form.get('role', 'user')
        if not username or not password:
            content = f'<div class="error">{tr("err.user_pw_required")}</div>' + \
                self._user_form('/users/new', csrf_token(self.secret, token), None)
            self.send_html(handler, 400, self.page(f'{tr("users.new_title")}', content, user))
            return
        try:
            uid = self.db.create_user(username, hash_password(password), role)
        except ValueError as e:
            content = f'<div class="error">{esc(e)}</div>' + \
                self._user_form('/users/new', csrf_token(self.secret, token), None)
            self.send_html(handler, 400, self.page(f'{tr("users.new_title")}', content, user))
            return
        logger.info("Benutzer '%s' (ID %s, Rolle %s) von '%s' angelegt.", username, uid, role, user['username'])
        self.redirect(handler, '/users?notice=' + (f"{tr('notice.user_prefix')}{username}{tr('notice.created_post')}"))

    def route_user_edit_get(self, handler, user, token, query, form, target_id: str) -> None:
        if not self._require_admin(handler, user):
            return
        target = self.db.get_user(int(target_id))
        if target is None:
            self.send_html(handler, 404, self.page(f'{tr("ui.error")}', f'<div class="card"><p>{tr("err.user_not_found")}</p></div>', user))
            return
        content = self._user_form(f'/users/{target_id}/edit', csrf_token(self.secret, token), dict(target))
        self.send_html(handler, 200, self.page(f'{tr("users.edit_title")}', content, user))

    def route_user_edit_post(self, handler, user, token, query, form, target_id: str) -> None:
        if not self._require_admin(handler, user):
            return
        if not self.check_csrf(user, token, form):
            self.send_html(handler, 403, self.page(f'{tr("ui.error")}', f'<div class="card"><p>{tr("err.csrf")}</p></div>', user))
            return
        target = self.db.get_user(int(target_id))
        if target is None:
            self.send_html(handler, 404, self.page(f'{tr("ui.error")}', f'<div class="card"><p>{tr("err.user_not_found")}</p></div>', user))
            return
        role = form.get('role', 'user')
        password = form.get('password', '')
        try:
            self.db.update_user(
                target['id'],
                role=role,
                password_hash=hash_password(password) if password else None,
            )
        except ValueError as e:
            content = f'<div class="error">{esc(e)}</div>' + \
                self._user_form(f'/users/{target_id}/edit', csrf_token(self.secret, token), dict(target))
            self.send_html(handler, 400, self.page(f'{tr("users.edit_title")}', content, user))
            return
        logger.info("Benutzer '%s' (ID %s) von '%s' aktualisiert.", target['username'], target['id'], user['username'])
        self.redirect(handler, '/users?notice=' + (f"{tr('notice.user_prefix')}{target['username']}{tr('notice.saved_post')}"))

    def route_user_delete(self, handler, user, token, query, form, target_id: str) -> None:
        if not self._require_admin(handler, user):
            return
        if not self.check_csrf(user, token, form):
            self.send_html(handler, 403, self.page(f'{tr("ui.error")}', f'<div class="card"><p>{tr("err.csrf")}</p></div>', user))
            return
        target = self.db.get_user(int(target_id))
        if target is None:
            self.redirect(handler, '/users')
            return
        if target['id'] == user['id']:
            self.redirect(handler, '/users?notice=' + (f'{tr("err.cannot_delete_self")}'))
            return
        if target['role'] == 'admin' and self.db.count_admins() <= 1:
            self.redirect(handler, '/users?notice=' + (f'{tr("err.last_admin")}'))
            return
        self.db.delete_user(target['id'])
        logger.info("Benutzer '%s' (ID %s) von '%s' gel\u00f6scht.", target['username'], target['id'], user['username'])
        self.redirect(handler, '/users?notice=' + (f"{tr('notice.user_prefix')}{target['username']}{tr('notice.deleted_post')}"))

    # ------------------------------------------------------------------
    # Routen: Logs
    # ------------------------------------------------------------------

    def route_logs(self, handler, user, token, query, form) -> None:
        level = query.get('level', '')
        search = query.get('q', '').strip().lower()
        levels = ['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL']
        options = f'<option value="">{tr("filter.all")}</option>' + ''.join(
            f'<option value="{l}"{" selected" if l == level else ""}>{l}</option>' for l in levels
        )
        entries = list(self.log_buffer.records)
        if level:
            entries = [e for e in entries if e['level'] == level]
        if search:
            entries = [e for e in entries if search in (e['message'] + ' ' + e['logger']).lower()]
        entries.reverse()
        lines = ''.join(
            f'<div class="logline loglevel-{esc(e["level"])}">'
            f'{esc(e["time"])} [{esc(e["level"])}] {esc(e["logger"])}: {esc(e["message"])}</div>'
            for e in entries[:500]
        ) or f'<p class="muted">{tr("logs.empty")}</p>'
        content = f"""
<div class="card">
<h1>{tr('nav.logs')}</h1>
<form method="get" action="/logs" style="display:flex;gap:0.5rem;align-items:end;flex-wrap:wrap">
<label style="margin:0">Level <select name="level" style="width:auto">{options}</select></label>
<label style="margin:0">{tr('logs.search')} <input type="text" name="q" value="{esc(query.get('q', ''))}" style="width:16rem"></label>
<button type="submit" style="margin-top:0">{tr('ui.filter')}</button>
</form>
<p class="muted">{tr('logs.entries_prefix')}{len(self.log_buffer.records)}{tr('logs.entries_suffix')}</p>
<div style="background:#fff;border:1px solid #e4e6eb;border-radius:6px">{lines}</div>
</div>"""
        self.send_html(handler, 200, self.page(f'{tr("nav.logs")}', content, user))


    def route_update_notice_dismiss(self, handler, user, token, query, form) -> None:
        """Schlie\u00dft das Update-Popup (nur Admins, CSRF)."""
        if user['role'] != 'admin':
            self.send_html(handler, 403, self.page(f'{tr("ui.error")}', f'<div class="card"><p>{tr("err.admin_only")}</p></div>', user))
            return
        if not self.check_csrf(user, token, form):
            self.send_html(handler, 403, self.page(f'{tr("ui.error")}', f'<div class="card"><p>{tr("err.csrf")}</p></div>', user))
            return
        self._dismiss_update_notice()
        logger.info("Admin '%s' hat die Update-Benachrichtigung geschlossen.", user['username'])
        self.redirect(handler, '/')

    def route_test_connection(self, handler, user, token, query, form) -> None:
        """AJAX-Endpunkt: testet Paperless- und Nextcloud-Verbindung mit den eingegebenen Daten.

        Antwortet mit JSON: ``{"paperless": {"ok": bool, "message": str},
        "nextcloud": {...}, "watch_folder": {...}}`` — inkl. konkreter Fehlerursache
        (Auth vs. Erreichbarkeit vs. fehlender Ordner). Passwörter werden nicht zurückgegeben.
        """
        if not self.check_csrf(user, token, form):
            self.send_json(handler, 403, {'error': f'{tr("err.csrf")}'})
            return
        p_url = (form.get('paperless_base_url') or '').strip().rstrip('/')
        p_token = form.get('paperless_token') or ''
        n_url = (form.get('nextcloud_base_url') or '').strip().rstrip('/')
        # Systemweite URL-Sperre serverseitig erzwingen
        locked = self.apply_locked_urls({'paperless_base_url': p_url, 'nextcloud_base_url': n_url})
        p_url, n_url = locked['paperless_base_url'], locked['nextcloud_base_url']
        n_user = (form.get('nextcloud_username') or '').strip()
        n_pass = form.get('nextcloud_password') or ''
        n_verify = 'nextcloud_verify_ssl' in form
        folder = (form.get('watch_folder') or '').strip()

        result: dict = {'paperless': {}, 'nextcloud': {}, 'watch_folder': {}}

        # --- Paperless testen ---
        if not p_url or not p_token:
            result['paperless'] = {'ok': False, 'message': f'{tr("err.pl_missing")}'}
        elif not re.match(r'^https?://', p_url):
            result['paperless'] = {'ok': False, 'message': f'URL{tr("err.url_scheme_suffix")}.'}
        elif self.validate_target_url(p_url) is not None:
            result['paperless'] = {'ok': False, 'message': f'{tr("err.url_blocked")}'}
        else:
            client = PaperlessClient(base_url=p_url, token=p_token, timeout=8)
            try:
                client.check_connection()
                result['paperless'] = {'ok': True, 'message': f'{tr("err.pl_ok_prefix")}{p_url}{tr("err.pl_ok_suffix")}'}
            except PaperlessAuthError:
                result['paperless'] = {'ok': False,
                                       'message': f'{tr("err.pl_auth")}'}
            except PaperlessError as e:
                result['paperless'] = {'ok': False,
                                       'message': classify_connection_error(e, p_url)}
            finally:
                client.close()

        # --- Nextcloud testen ---
        if not n_url or not n_user or not n_pass:
            result['nextcloud'] = {'ok': False, 'message': f'{tr("err.nc_missing")}'}
        elif not re.match(r'^https?://', n_url):
            result['nextcloud'] = {'ok': False, 'message': f'URL{tr("err.url_scheme_suffix")}.'}
        elif self.validate_target_url(n_url) is not None:
            result['nextcloud'] = {'ok': False, 'message': f'{tr("err.url_blocked")}'}
        else:
            client = NextcloudClient(base_url=n_url, username=n_user, password=n_pass,
                                     watch_folder=normalize_watch_folder(folder), timeout=8,
                                     verify_ssl=n_verify)
            try:
                client.check_connection()
                result['nextcloud'] = {'ok': True, 'message': f'{tr("err.pl_ok_prefix")}{n_url} {tr("err.nc_ok")}'}
            except NextcloudAuthError:
                result['nextcloud'] = {'ok': False,
                                       'message': f'{tr("err.nc_auth_bad")}'}
            except NextcloudError as e:
                result['nextcloud'] = {'ok': False,
                                       'message': classify_nextcloud_error(e, n_url)}
            finally:
                client.close()

        # --- Watch-Ordner separat prüfen (nur wenn Nextcloud-Grundlagen ok) ---
        if n_url and n_user and n_pass and folder and re.match(r'^https?://', n_url):
            fstatus, fmessage = self.check_folder_exists(n_url, n_user, n_pass, folder, verify_ssl=n_verify)
            result['watch_folder'] = {'ok': fstatus == 'ok', 'status': fstatus, 'message': fmessage}
        else:
            result['watch_folder'] = {'ok': False, 'status': 'skipped',
                                      'message': f'{tr("err.nc_not_checked")}'}

        logger.info("Verbindungstest durch '%s': paperless=%s, nextcloud=%s, ordner=%s",
                    user['username'], result['paperless'].get('ok'),
                    result['nextcloud'].get('ok'), result['watch_folder'].get('status'))
        self.send_json(handler, 200, result)

    # ------------------------------------------------------------------
    # Routen: Sync-Verlauf
    # ------------------------------------------------------------------

    def _connector_app_config(self, conn: dict) -> AppConfig:
        """Baut aus einem Connector-Datensatz eine AppConfig für den SyncManager."""
        tags = connector_tags(conn) or ['Nextcloud-Sync']
        return AppConfig(
            paperless=PaperlessConfig(
                base_url=conn['paperless_base_url'],
                token=conn['paperless_token'],
            ),
            nextcloud=NextcloudConfig(
                base_url=conn['nextcloud_base_url'],
                username=conn['nextcloud_username'],
                password=conn['nextcloud_password'],
                watch_folder=conn['watch_folder'],
                verify_ssl=bool(conn.get('verify_ssl', 1)),
            ),
            sync=SyncConfig(upload_tags=tags),
        )

    # ------------------------------------------------------------------
    # Hintergrund-Scheduler: automatische Syncs im Scanintervall
    # ------------------------------------------------------------------

    def start_scheduler(self) -> None:
        """Startet den Hintergrund-Scheduler für automatische Connector-Syncs (idempotent)."""
        if self._scheduler_thread is not None and self._scheduler_thread.is_alive():
            return
        self._scheduler_stop.clear()
        self._scheduler_thread = threading.Thread(target=self._scheduler_loop, daemon=True,
                                                  name='sync-scheduler')
        self._scheduler_thread.start()
        logger.info("Sync-Scheduler gestartet (Scanintervall aus config.yaml wird pro Connector geprüft).")

    def stop_scheduler(self) -> None:
        """Stoppt den Hintergrund-Scheduler (wartet kurz auf das Thread-Ende)."""
        self._scheduler_stop.set()
        if self._scheduler_thread is not None:
            self._scheduler_thread.join(timeout=5)
            self._scheduler_thread = None

    def _scheduler_loop(self) -> None:
        """Schleife des Hintergrund-Schedulers: prüft jede Sekunde, welche Connectoren fällig sind."""
        while not self._scheduler_stop.is_set():
            try:
                self._run_due_syncs()
            except Exception as e:
                logger.error("Fehler im Sync-Scheduler: %s", e)
            try:
                self._run_due_update_check()
            except Exception as e:
                logger.error("Fehler im Auto-Update-Check: %s", e)
            # Jede Sekunde aufwachen: reagiert so schnell auf Stop und Config-Reloads
            self._scheduler_stop.wait(1)
        logger.info("Sync-Scheduler gestoppt.")

    # ------------------------------------------------------------------
    # Auto-Update: prüft in konfigurierbarem Intervall auf GitHub main
    # ------------------------------------------------------------------

    def _load_update_notice(self) -> dict | None:
        """L\u00e4dt die ausstehende Update-Benachrichtigung (Popup f\u00fcr Admins) aus der State-Datei."""
        try:
            data = json.loads(Path(self._update_notice_file).read_text(encoding='utf-8'))
            return data if isinstance(data, dict) else None
        except (OSError, json.JSONDecodeError, ValueError):
            return None

    def _save_update_notice(self, version: str, restarted: bool) -> None:
        """Speichert die Update-Benachrichtigung persistent (Popup \u00fcberlebt auch einen Restart)."""
        notice = {
            'version': version,
            'time': datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S'),
            'restarted': restarted,
        }
        try:
            Path(self._update_notice_file).write_text(
                json.dumps(notice, ensure_ascii=False), encoding='utf-8')
        except OSError as e:
            logger.warning("Update-Notice nicht speicherbar: %s", e)
            return
        self.update_notice = notice

    def _dismiss_update_notice(self) -> None:
        """Verwirft die Update-Benachrichtigung (Popup schlie\u00dfen)."""
        self.update_notice = None
        try:
            Path(self._update_notice_file).unlink()
        except OSError:
            pass

    def _update_notice_html(self, user: dict) -> str:
        """Rendert das Update-Popup (nur f\u00fcr Admins, wenn eine Benachrichtigung aussteht)."""
        if not self.update_notice or user.get('role') != 'admin':
            return ''
        n = self.update_notice
        body_key = 'update.notice.body_restart' if n.get('restarted') else 'update.notice.body_notify'
        return f"""
<div class="modal-overlay open" id="modal-update-notice">
<div class="modal">
<h3>{esc(tr('update.notice.title'))}</h3>
<p>{esc(tr(body_key, version=n.get('version', '?'), time=fmt_local(n.get('time', ''))))}</p>
<form method="post" action="/update-notice/dismiss">
<input type="hidden" name="csrf" value="{esc(user.get('csrf', ''))}">
<button type="submit">{esc(tr('ui.dismiss'))}</button>
</form>
</div>
</div>"""

    def _run_due_update_check(self) -> None:
        """Prüft, ob das Auto-Update-Intervall abgelaufen ist, und startet ggf. die Prüfung."""
        if not self.update_enabled or self._update_running:
            return
        interval = parse_update_interval(self.update_interval)
        now = datetime.now(timezone.utc).timestamp()
        try:
            last = float(Path(self._update_state_file).read_text().strip())
        except (OSError, ValueError):
            last = 0.0
        if now - last < interval:
            return
        # Zeitstempel vor dem Lauf setzen, damit ein hängender/fehlschlagender
        # Lauf nicht bei jedem Scheduler-Tick erneut startet
        try:
            Path(self._update_state_file).write_text(str(now))
        except OSError as e:
            logger.warning("Auto-Update: State-Datei %s nicht schreibbar: %s",
                           self._update_state_file, e)
            return
        self._update_running = True
        threading.Thread(target=self._auto_update, daemon=True, name='auto-update').start()

    def _check_remote(self) -> tuple[str, str]:
        """Prüft per git fetch, ob origin/branch einen neueren Commit als lokal hat.

        Returns:
            Tuple (lokaler HEAD, remote HEAD).

        Raises:
            FileNotFoundError: Wenn kein Git-Repository gefunden wird.
            Exception: Bei git-Fehlern (fetch/rev-parse).
        """
        app_dir = Path(os.environ.get('PNC_APP_DIR') or '/opt/paperless-nextcloud-connector')
        if not (app_dir / '.git').is_dir():
            # Fallback: Repo-Root relativ zum installierten Paket (Entwicklung)
            app_dir = Path(__file__).resolve().parents[3]
        if not (app_dir / '.git').is_dir():
            raise FileNotFoundError('kein Git-Repository gefunden')
        branch = os.environ.get('PNC_UPDATE_BRANCH') or 'main'
        env = dict(os.environ)
        env['PATH'] = os.path.expanduser('~/.local/bin') + os.pathsep + env.get('PATH', '')
        env['APP_DIR'] = str(app_dir)
        logger.info("Update-Check: prüfe %s auf neue Version (Branch %s)...", app_dir, branch)
        subprocess.run(['git', '-C', str(app_dir), 'fetch', 'origin', branch],
                       check=True, capture_output=True, text=True, env=env, timeout=120)
        local = subprocess.run(['git', '-C', str(app_dir), 'rev-parse', 'HEAD'],
                               check=True, capture_output=True, text=True, env=env).stdout.strip()
        remote = subprocess.run(['git', '-C', str(app_dir), 'rev-parse', f'origin/{branch}'],
                                check=True, capture_output=True, text=True, env=env).stdout.strip()
        return local, remote

    def _auto_update(self) -> None:
        """Hintergrund-Thread: prüft GitHub main und führt bei neuer Version deploy/update aus."""
        try:
            app_dir = Path(os.environ.get('PNC_APP_DIR') or '/opt/paperless-nextcloud-connector')
            if not (app_dir / '.git').is_dir():
                # Fallback: Repo-Root relativ zum installierten Paket (Entwicklung)
                app_dir = Path(__file__).resolve().parents[3]
            if not (app_dir / '.git').is_dir():
                logger.info("Auto-Update übersprungen: kein Git-Repository gefunden.")
                return
            branch = os.environ.get('PNC_UPDATE_BRANCH') or 'main'
            env = dict(os.environ)
            env['PATH'] = os.path.expanduser('~/.local/bin') + os.pathsep + env.get('PATH', '')
            env['APP_DIR'] = str(app_dir)
            local, remote = self._check_remote()
            if local == remote:
                logger.info("Auto-Update: bereits aktuell (%s).", local[:8])
                return
            self._deploy_update(app_dir, local, remote, reason='Auto-Update')
        except Exception as e:
            logger.error("Auto-Update abgebrochen: %s", e)
        finally:
            self._update_running = False

    def _deploy_update(self, app_dir: Path, local: str, remote: str, reason: str = 'Update') -> bool:
        """Führt deploy/update aus (inkl. Service-Restart je nach update.on_update).

        Returns:
            True bei Erfolg.
        """
        restart = self.update_on_update == 'restart'
        logger.info("%s: neue Version gefunden (%s -> %s), starte Update (Modus: %s)...",
                    reason, local[:8], remote[:8], self.update_on_update)
        # Admins per Popup informieren (Notice überlebt auch den Service-Restart)
        self._save_update_notice(remote[:12], restarted=restart)
        env = dict(os.environ)
        env['PATH'] = os.path.expanduser('~/.local/bin') + os.pathsep + env.get('PATH', '')
        env['APP_DIR'] = str(app_dir)
        if not restart:
            env['SKIP_RESTART'] = '1'  # nur aktualisieren, Services nicht neu starten
        result = subprocess.run([str(app_dir / 'deploy' / 'update')],
                                capture_output=True, text=True, env=env, timeout=600)
        if result.returncode == 0:
            logger.info("%s erfolgreich abgeschlossen.", reason)
            return True
        logger.error("%s fehlgeschlagen (Exit %s): %s",
                     reason, result.returncode, (result.stderr or result.stdout)[-500:])
        return False

    def _run_due_syncs(self) -> None:
        """Startet für alle fälligen auto_sync-Connectoren einen Sync-Lauf (Trigger 'auto').

        Ein Connector ist fällig, wenn er nicht gerade läuft und seit dem letzten
        abgeschlossenen Lauf mindestens ``sync.poll_interval`` Sekunden vergangen sind
        (bei noch nie gelaufenem Connector sofort).
        """
        poll = self.webapp_config.sync_poll_interval
        now = datetime.now(timezone.utc)
        for c in self.db.list_connectors():
            if not c['auto_sync']:
                continue
            if self.db.get_running_run(c['id']) is not None:
                continue
            last = self.db.latest_sync_run(c['id'])
            if last is None:
                due = True
            elif last['finished_at']:
                try:
                    finished = datetime.strptime(last['finished_at'], '%Y-%m-%d %H:%M:%S').replace(tzinfo=timezone.utc)
                    due = now >= finished + timedelta(seconds=poll)
                except ValueError:
                    due = True
            else:
                continue
            if not due:
                continue
            conn = dict(c)
            run_id = self.db.create_sync_run(c['id'], c['user_id'], trigger='auto')
            logger.info("Automatischer Sync-Lauf %s für Connector '%s' (ID %s, alle %ss).",
                        run_id, conn['name'], conn['id'], poll)
            threading.Thread(target=self._run_sync, args=(run_id, conn), daemon=True).start()

    def _run_sync(self, run_id: int, conn: dict) -> None:
        """Führt eine einmalige Synchronisation für einen Connector aus und protokolliert sie.

        Läuft in einem Hintergrund-Thread; das Ergebnis landet in sync_runs.
        """
        try:
            config = self._connector_app_config(conn)
            sync = SyncManager(config)
            try:
                sync.connect()
                result = sync.sync_once()
                status = 'success' if result.failed == 0 else 'failed'
                self.db.finish_sync_run(
                    run_id,
                    status=status,
                    processed=result.processed,
                    uploaded=result.uploaded,
                    moved_to_trash=result.moved_to_trash,
                    skipped=result.skipped,
                    failed=result.failed,
                    errors=result.errors,
                )
                logger.info(
                    "Sync-Lauf %s (Connector '%s', Benutzer-ID %s): %s - "
                    "%s verarbeitet, %s hochgeladen, %s fehlgeschlagen",
                    run_id, conn['name'], conn['user_id'], status,
                    result.processed, result.uploaded, result.failed,
                )
            finally:
                sync.close()
        except Exception as e:
            logger.error("Sync-Lauf %s (Connector '%s') abgebrochen: %s", run_id, conn['name'], e)
            self.db.finish_sync_run(
                run_id,
                status='failed',
                processed=0, uploaded=0, moved_to_trash=0, skipped=0, failed=1,
                errors=[f"Sync abgebrochen: {e}"],
            )

    def route_connector_sync(self, handler, user, token, query, form, conn_id: str) -> None:
        """Startet eine einmalige Synchronisation für einen Connector (Besitzer oder Admin)."""
        if not self.check_csrf(user, token, form):
            self.send_html(handler, 403, self.page(f'{tr("ui.error")}', f'<div class="card"><p>{tr("err.csrf")}</p></div>', user))
            return
        conn = self._load_connector_for_user(user, conn_id)
        if conn is None:
            self.send_html(handler, 403, self.page(f'{tr("ui.error")}', f'<div class="card"><p>{tr("err.conn_forbidden")}</p></div>', user))
            return
        if self.db.get_running_run(conn['id']) is not None:
            self.redirect(handler, '/?notice=' + (f'{tr("notice.sync_running")}'))
            return
        run_id = self.db.create_sync_run(conn['id'], conn['user_id'], trigger='webapp')
        logger.info("Sync-Lauf %s für Connector '%s' (ID %s) von '%s' gestartet.",
                    run_id, conn['name'], conn['id'], user['username'])
        thread = threading.Thread(target=self._run_sync, args=(run_id, conn), daemon=True)
        thread.start()
        self.redirect(handler, '/syncs?notice=' + (f'{tr("notice.sync_started")}'))

    def route_syncs(self, handler, user, token, query, form) -> None:
        """Zeigt den Sync-Verlauf — Benutzer sehen nur ihre eigenen Läufe, Admins alle."""
        notice = query.get('notice', '')
        is_admin = user['role'] == 'admin'
        # Server-seitige Sichtbarkeit: Nicht-Admins bekommen ausschließlich eigene Läufe
        filter_user_id = user['id'] if not is_admin else None
        if is_admin and query.get('user', '').isdigit():
            filter_user_id = int(query['user'])
        # Filter aus den Query-Parametern (serverseitig ausgewertet und validiert)
        f_connector = query.get('connector', '')
        f_trigger = query.get('trigger', '')
        f_status = query.get('status', '')
        filter_connector_id = int(f_connector) if f_connector.isdigit() else None
        filter_trigger = f_trigger if f_trigger in ('auto', 'webapp', 'cli') else None
        filter_status = f_status if f_status in ('running', 'success', 'failed') else None
        if not is_admin and filter_connector_id is not None:
            # Nicht-Admins dürfen nur nach eigenen Connectoren filtern
            own_ids = {c['id'] for c in self.db.list_connectors(user_id=user['id'])}
            if filter_connector_id not in own_ids:
                filter_connector_id = None
        runs = self.db.list_sync_runs(user_id=filter_user_id, connector_id=filter_connector_id,
                                      trigger=filter_trigger, status=filter_status)

        status_label = {'running': (f'{tr("st.running")}', 'hint-warn'), 'success': (f'{tr("st.success")}', 'hint-ok'),
                        'failed': (f'{tr("st.failed")}', 'hint-err')}
        trigger_label = {'auto': f'{tr("trig.auto")}', 'webapp': f'{tr("trig.webapp")}', 'cli': 'CLI'}
        rows = []
        for r in runs:
            label, cls = status_label.get(r['status'], (r['status'], ''))
            try:
                errors = json.loads(r['errors'])
            except (json.JSONDecodeError, TypeError):
                errors = []
            error_html = ''
            if errors:
                error_html = ('<details><summary>' + esc(tr("syncs.errors_count", n=len(errors))) + '</summary><pre '
                              'style="white-space:pre-wrap;font-size:0.8rem">'
                              + esc('\n'.join(errors)) + '</pre></details>')
            rows.append(
                '<tr>'
                f'<td>{r["id"]}</td>'
                f'<td>{esc(fmt_local(r["started_at"]))}</td>'
                f'<td>{esc(r["connector_name"])}</td>'
                + (f'<td>{esc(r["owner"])}</td>' if is_admin else '')
                + f'<td><span class="{cls}">{esc(label)}</span></td>'
                + f'<td>{esc(trigger_label.get(r["trigger"], r["trigger"]))}</td>'
                f'<td>{r["processed"]}</td>'
                f'<td>{r["uploaded"]}</td>'
                f'<td>{r["moved_to_trash"]}</td>'
                f'<td>{r["skipped"]}</td>'
                f'<td>{r["failed"]}</td>'
                f'<td>{error_html}</td>'
                '</tr>'
            )
        owner_col = f'<th>{tr("nav.users")}</th>' if is_admin else ''
        table = (
            f'<div class="table-wrap"><table><tr><th>ID</th><th>{tr("col.started")}</th><th>Connector</th>' + owner_col +
            f'<th>{tr("col.status")}</th><th>{tr("col.trigger")}</th><th>{tr("col.processed")}</th><th>{tr("col.uploaded")}</th><th>{tr("col.trash")}</th>'
            f'<th>{tr("col.skipped")}</th><th>{tr("col.failed")}</th><th>{tr("ui.error")}</th></tr>'
            + ''.join(rows) + '</table></div>'
            if rows else
            f'<p class="muted">{tr("syncs.empty")}</p>'
        )
        # Filter-Formular: Benutzer (nur Admins), Connector, Auslöser, Status
        user_select = ''
        if is_admin:
            options = f'<option value="">{tr("filter.all_users")}</option>' + ''.join(
                f'<option value="{u["id"]}"{" selected" if query.get("user") == str(u["id"]) else ""}>'
                f'{esc(u["username"])}</option>'
                for u in self.db.list_users()
            )
            user_select = (f'<label style="margin:0">{tr("nav.users")} '
                           f'<select name="user" style="width:auto">{options}</select></label>')
        own_connectors = self.db.list_connectors() if is_admin else self.db.list_connectors(user_id=user['id'])
        conn_options = f'<option value="">{tr("filter.all_connectors")}</option>' + ''.join(
            f'<option value="{c["id"]}"{" selected" if f_connector == str(c["id"]) else ""}>'
            f'{esc(c["name"]) + (" (" + esc(c["owner"]) + ")") if is_admin else ""}</option>'
            for c in own_connectors
        )
        trigger_options = f'<option value="">{tr("filter.all")}</option>' + ''.join(
            f'<option value="{t}"{" selected" if f_trigger == t else ""}>{esc(lbl)}</option>'
            for t, lbl in (('auto', f'{tr("trig.auto")}'), ('webapp', f'{tr("trig.webapp")}'), ('cli', 'CLI'))
        )
        status_options = f'<option value="">{tr("filter.all")}</option>' + ''.join(
            f'<option value="{s}"{" selected" if f_status == s else ""}>{esc(lbl)}</option>'
            for s, lbl in (('running', f'{tr("st.running")}'), ('success', f'{tr("st.success")}'), ('failed', f'{tr("st.failed")}'))
        )
        filter_html = (f'<form method="get" action="/syncs" style="display:inline-flex;gap:0.5rem;align-items:center;flex-wrap:wrap">'
                       + user_select +
                       f'<label style="margin:0">Connector <select name="connector" style="width:auto">{conn_options}</select></label>'
                       f'<label style="margin:0">{tr("col.trigger")} <select name="trigger" style="width:auto">{trigger_options}</select></label>'
                       f'<label style="margin:0">{tr("col.status")} <select name="status" style="width:auto">{status_options}</select></label>'
                       f'<button type="submit" style="margin-top:0" class="small">{tr("ui.filter")}</button>'
                       f'<a class="btn secondary small" href="/syncs">{tr("ui.reset")}</a></form>')
        content = (f'<div class="card"><h1>{tr("nav.syncs")}</h1>{filter_html}'
                   f'<p class="muted">{"Alle Synchronisationen aller Benutzer." if is_admin and filter_user_id is None else "Nur deine eigenen Synchronisationen."} Neueste zuerst.</p>'
                   f'<div class="table-wrap">{table}</div></div>')
        self.send_html(handler, 200, self.page(f'{tr("nav.syncs")}', content, user, notice=notice))

    # ------------------------------------------------------------------
    # Routen: systemweite Konfiguration (nur Admins)
    # ------------------------------------------------------------------

    MAX_CONFIG_SIZE = 1_000_000  # 1 MB Schutz gegen riesige Uploads

    def _config_form_html(self, config: dict, csrf: str) -> str:
        """Rendert das strukturierte Konfigurationsformular (Sektionen mit benannten Feldern).

        Die URL-Sperre (webapp.lock_base_urls) wird als eigener Punkt ganz oben gerendert.
        """
        cards = []
        lock_card = ''
        for section, title, fields in CONFIG_SCHEMA:
            if section == 'webapp':
                # lock_base_urls als eigener Top-Block (wird vor alle Karten gestellt)
                lock_fields = [f for f in fields if f[0] == 'lock_base_urls']
                rest_fields = [f for f in fields if f[0] != 'lock_base_urls']
                for field, label, ftype, default in lock_fields:
                    lock_card = self._config_field_card(tr('config.security_title'), [field, label, ftype, default], config, section)
                fields = rest_fields
                if not fields:
                    continue
            rows = []
            for field, label, ftype, default in fields:
                name = f'{section}.{field}'
                value = _config_value(config, section, field, default)
                fid = f'f_{section}_{field}'
                label = tr('cfg.' + section + '.' + field)
                if ftype == 'checkbox':
                    checked = ' checked' if value is True else ''
                    rows.append(
                        f'<label style="font-weight:400;display:flex;gap:0.5rem;align-items:center">'
                        f'<input type="checkbox" id="{fid}" name="{esc(name)}"{checked}> {esc(label)}</label>')
                elif ftype == 'select':
                    options = ''.join(
                        f'<option value="{l}"{" selected" if str(value) == l else ""}>{esc(l)}</option>'
                        for l in _select_options(field))
                    rows.append(
                        f'<label for="{fid}">{esc(label)}</label>'
                        f'<select id="{fid}" name="{esc(name)}" style="width:auto">{options}</select>')
                elif ftype == 'number':
                    rows.append(
                        f'<label for="{fid}">{esc(label)}</label>'
                        f'<input type="number" id="{fid}" name="{esc(name)}" value="{esc(value)}" style="width:8rem">')
                elif ftype == 'password':
                    rows.append(
                        f'<label for="{fid}">{esc(label)}</label>'
                        f'<input type="password" id="{fid}" name="{esc(name)}" value="{esc(value)}" autocomplete="off">')
                else:
                    rows.append(
                        f'<label for="{fid}">{esc(label)}</label>'
                        f'<input type="text" id="{fid}" name="{esc(name)}" value="{esc(value)}">')
            sec_title = tr('cfgsec.' + section)
            cards.append(
                f'<div class="card"><h2>{esc(sec_title)}</h2>{"".join(rows)}</div>')
        if lock_card:
            cards.insert(0, lock_card)  # URL-Sperre als eigener Punkt ganz oben
        return ''.join(cards)

    def _config_field_card(self, title: str, field_tuple, config: dict, section: str) -> str:
        """Rendert eine einzelne Konfigurationskarte (z.B. für den Top-Block URL-Sperre)."""
        field, label, ftype, default = field_tuple
        name = f'{section}.{field}'
        value = _config_value(config, section, field, default)
        fid = f'f_{section}_{field}'
        label = tr(f'cfg.{section}.{field}')
        if ftype == 'checkbox':
            checked = ' checked' if value is True else ''
            row = (f'<label style="font-weight:400;display:flex;gap:0.5rem;align-items:center">'
                   f'<input type="checkbox" id="{fid}" name="{esc(name)}"{checked}> {esc(label)}</label>')
        else:
            row = (f'<label for="{fid}">{esc(label)}</label>'
                   f'<input type="text" id="{fid}" name="{esc(name)}" value="{esc(value)}">')
        return f'<div class="card"><h2>{esc(title)}</h2>{row}</div>'

    def route_config_check_update(self, handler, user, token, query, form) -> None:
        """Manueller Update-Check (nur Admins, CSRF): prüft GitHub auf neuere Version."""
        if not self._require_admin(handler, user):
            return
        if not self.check_csrf(user, token, form):
            self.send_html(handler, 403, self.page(f'{tr("ui.error")}', f'<div class="card"><p>{tr("err.csrf")}</p></div>', user))
            return
        try:
            local, remote = self._check_remote()
        except FileNotFoundError:
            self.redirect(handler, '/config?notice=' + tr('upd.no_repo'))
            return
        except Exception as e:
            logger.warning("Manueller Update-Check fehlgeschlagen: %s", e)
            self.redirect(handler, '/config?error=' + tr('upd.error', msg=str(e)[:300]))
            return
        if local == remote:
            self.redirect(handler, '/config?notice=' + tr('upd.up_to_date', commit=local[:12]))
        else:
            self.redirect(handler, '/config?notice=' + tr('upd.new_version', local=local[:12], remote=remote[:12]))

    def route_config_install_update(self, handler, user, token, query, form) -> None:
        """Manuelles Update installieren (nur Admins, CSRF): prüft zuerst, ob eine neue
        Version vorliegt, und startet dann deploy/update im Hintergrund."""
        if not self._require_admin(handler, user):
            return
        if not self.check_csrf(user, token, form):
            self.send_html(handler, 403, self.page(f'{tr("ui.error")}', f'<div class="card"><p>{tr("err.csrf")}</p></div>', user))
            return
        if self._update_running:
            self.redirect(handler, '/config?notice=' + tr('upd.installing'))
            return
        try:
            local, remote = self._check_remote()
        except FileNotFoundError:
            self.redirect(handler, '/config?notice=' + tr('upd.no_repo'))
            return
        except Exception as e:
            logger.warning("Manuelles Update: Check fehlgeschlagen: %s", e)
            self.redirect(handler, '/config?error=' + tr('upd.error', msg=str(e)[:300]))
            return
        if local == remote:
            self.redirect(handler, '/config?notice=' + tr('upd.up_to_date', commit=local[:12]))
            return
        app_dir = Path(os.environ.get('PNC_APP_DIR') or '/opt/paperless-nextcloud-connector')
        if not (app_dir / '.git').is_dir():
            app_dir = Path(__file__).resolve().parents[3]

        def _install() -> None:
            try:
                self._deploy_update(app_dir, local, remote, reason='Manuelles Update')
            finally:
                self._update_running = False

        self._update_running = True
        threading.Thread(target=_install, daemon=True, name='manual-update').start()
        self.redirect(handler, '/config?notice=' + tr('upd.installing', remote=remote[:12]))

    def route_config_get(self, handler, user, token, query, form) -> None:
        """Zeigt die systemweite config.yaml als strukturiertes Formular an (nur Admins)."""
        if not self._require_admin(handler, user):
            return
        notice = query.get('notice', '')
        error = query.get('error', '')
        path = self.config_path
        config: dict = {}
        raw_yaml = ''
        exists = os.path.exists(path)
        if exists:
            with open(path, 'r', encoding='utf-8') as f:
                raw_yaml = f.read()
            try:
                parsed = yaml.safe_load(raw_yaml)
                if isinstance(parsed, dict):
                    config = parsed
            except yaml.YAMLError:
                config = {}
        status_note = (f'{tr("config.file")} <code>{esc(path)}</code>'
                       + ('' if exists else f' <span class="muted">({tr("config.not_exists")})</span>'))
        body = f"""
<div class="card">
<h1>{tr('nav.config')} (config.yaml)</h1>
<p class="muted">{tr('config.intro')}<code>watch</code>/<code>sync</code>/<code>test</code>{tr("config.intro_suffix")}{status_note}</p>
<form method="post" action="/config/check-update" style="display:inline">
<input type="hidden" name="csrf" value="{esc(csrf_token(self.secret, token))}">
<button type="submit" class="secondary">{tr('upd.check_btn')}</button>
</form>
<form method="post" action="/config/install-update" style="display:inline;margin-left:0.5rem">
<input type="hidden" name="csrf" value="{esc(csrf_token(self.secret, token))}">
<button type="submit">{tr('upd.install_btn')}</button>
</form>
</div>
<form method="post" action="/config">
<input type="hidden" name="csrf" value="{esc(csrf_token(self.secret, token))}">
{self._config_form_html(config, csrf_token(self.secret, token))}
<div class="card">
<button type="submit">{tr('ui.save')}</button>
</div>
<details class="card"><summary>{tr('config.raw_yaml')}</summary>
<pre style="white-space:pre-wrap;font-size:0.8rem">{esc(raw_yaml)}</pre></details>
</form>"""
        self.send_html(handler, 200, self.page(f'{tr("nav.config")}', body, user, notice=notice, error=error))

    def route_config_post(self, handler, user, token, query, form) -> None:
        """Speichert die config.yaml aus dem strukturierten Formular (nur Admins, CSRF, atomar)."""
        if not self._require_admin(handler, user):
            return
        if not self.check_csrf(user, token, form):
            self.send_html(handler, 403, self.page(f'{tr("ui.error")}', f'<div class="card"><p>{tr("err.csrf")}</p></div>', user))
            return
        path = self.config_path

        # Bestehende Datei laden (unbekannte Schlüssel bleiben erhalten)
        existing: dict = {}
        if os.path.exists(path):
            try:
                with open(path, 'r', encoding='utf-8') as f:
                    parsed = yaml.safe_load(f)
                if isinstance(parsed, dict):
                    existing = parsed
            except yaml.YAMLError:
                logger.warning("Bestehende config.yaml ist ung\u00fcltig; \u00c4nderung abgelehnt.")
                self.redirect(handler, '/config?error=' + (f'{tr("err.existing_invalid_yaml")}'))
                return

        new_config, errors = _parse_config_form(form)
        if errors:
            self.redirect(handler, '/config?error=' + (' | '.join(errors)))
            return

        # Formularwerte in die bestehende Struktur mergen
        merged = dict(existing)
        for section, sec in new_config.items():
            if isinstance(merged.get(section), dict):
                merged[section].update(sec)
            else:
                merged[section] = sec

        # Validieren: muss serialisierbares YAML-Dictionary sein
        try:
            content = yaml.safe_dump(merged, allow_unicode=True, sort_keys=False)
            check = yaml.safe_load(content)
        except yaml.YAMLError:
            self.redirect(handler, '/config?error=' + (f'{tr("err.invalid_yaml")}'))
            return
        if not isinstance(check, dict):
            self.redirect(handler, '/config?error=' + (f'{tr("err.not_dict")}'))
            return
        if len(content.encode('utf-8')) > self.MAX_CONFIG_SIZE:
            self.redirect(handler, '/config?error=' + (f'{tr("err.file_too_big")}'))
            return

        # Atomar schreiben (tempäre Datei + rename)
        try:
            dirname = os.path.dirname(os.path.abspath(path)) or '.'
            fd, tmp = tempfile.mkstemp(prefix='.config-', suffix='.yaml.tmp', dir=dirname)
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                f.write(content)
            os.replace(tmp, path)
        except OSError as e:
            logger.error("Admin '%s': Schreiben von %s fehlgeschlagen: %s", user['username'], path, e)
            self.redirect(handler, '/config?error=' + (f'{tr("err.write_failed")}'))
            return
        logger.info("Admin '%s' hat die Konfiguration '%s' aktualisiert.", user['username'], path)
        # Änderungen sofort übernehmen (ohne Neustart): webapp.allowed_ips + URL-Sperre
        self.reload_config_settings()

        self.redirect(handler, '/config?notice=' + (f'{tr("notice.config_saved")}'))


def make_handler(app: WebApp) -> type[BaseHTTPRequestHandler]:
    """Erzeugt die Handler-Klasse f\u00fcr den HTTP-Server.

    Args:
        app: Die WebApp-Instanz.

    Returns:
        Eine BaseHTTPRequestHandler-Unterklasse.
    """
    class WebAppHandler(BaseHTTPRequestHandler):
        server_version = 'PaperlessNextcloudConnectorWebApp/0.1'

        def do_GET(self) -> None:
            app.handle(self, 'GET')

        def do_POST(self) -> None:
            app.handle(self, 'POST')

        def log_message(self, format: str, *args: object) -> None:
            logger.debug("HTTP %s", format % args)

    return WebAppHandler


def create_server(app: WebApp, host: str = '127.0.0.1', port: int = 8080,
                  tls_cert: str | None = None, tls_key: str | None = None) -> ThreadingHTTPServer:
    """Erstellt den HTTP-Server f\u00fcr die WebApp (optional mit TLS/HTTPS).

    Args:
        app: Die WebApp-Instanz.
        host: Host/IP zum Binden (Standard: ``127.0.0.1``, nur lokal erreichbar).
        port: Port (Standard: 8080).
        tls_cert: Pfad zum TLS-Zertifikat (PEM). Mit ``tls_key`` aktiviert das HTTPS.
        tls_key: Pfad zum TLS-Private-Key (PEM).

    Returns:
        Ein konfigurierter ThreadingHTTPServer (noch nicht gestartet).
    """
    server = ThreadingHTTPServer((host, port), make_handler(app))
    tls_cert = tls_cert or app.tls_cert or None
    tls_key = tls_key or app.tls_key or None
    if tls_cert and tls_key:
        import ssl
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(certfile=tls_cert, keyfile=tls_key)
        server.socket = context.wrap_socket(server.socket, server_side=True)
        app.tls_enabled = True
    return server
