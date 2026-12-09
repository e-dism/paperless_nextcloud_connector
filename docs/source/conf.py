"""
Sphinx-Konfiguration für paperless-nextcloud-connector.

Diese Datei konfiguriert den Sphinx-Dokumentations-Builder.
Sie wird von `sphinx-build` und den IDE-Integrationen gelesen.
"""

import os
import sys
from datetime import datetime

# -- Pfad-Konfiguration ------------------------------------------------------
# Füge das src-Verzeichnis zum Python-Pfad hinzu, damit autodoc die Module findet
sys.path.insert(0, os.path.abspath('../../src'))

# -- Projekt-Informationen ----------------------------------------------------
project = 'paperless-nextcloud-connector'
copyright = f'{datetime.now().year}, Paperless-Nextcloud-Connector Contributors'
author = 'Paperless-Nextcloud-Connector Contributors'

# Die volle Version, inklusive Alpha/Beta/Release-Candidate-Tags
release = '0.1.0'
# Die kurze X.Y-Version
version = '.'.join(release.split('.')[:2])

# -- Allgemeine Konfiguration -------------------------------------------------
extensions = [
    'sphinx.ext.autodoc',           # Automatische Dokumentation aus Docstrings
    'sphinx.ext.autosummary',       # Zusammenfassungen automatisch generieren
    'sphinx.ext.napoleon',          # Unterstützung für Google/NumPy-Docstring-Stil
    'sphinx.ext.viewcode',          # Links zum Quellcode
    'sphinx.ext.intersphinx',       # Links zu anderen Sphinx-Dokumentationen
    'sphinx.ext.todo',              # TODO-Notizen im Code
    'sphinx.ext.coverage',          # Dokumentations-Abdeckung
    'sphinx_autodoc_typehints',     # Type Hints in der Dokumentation anzeigen
    'myst_parser',                  # Markdown-Unterstützung
]

# Vorlagen-Pfade
templates_path = ['_templates']

# Ausschlussmuster für die Quelldateien
exclude_patterns = ['_build', 'Thumbs.db', '.DS_Store']

# Die Hauptsprache der Dokumentation
language = 'de'

# -- Optionen für HTML-Ausgabe ------------------------------------------------
html_theme = 'sphinx_rtd_theme'
html_theme_options = {
    'navigation_depth': 4,
    'collapse_navigation': False,
    'sticky_navigation': True,
    'includehidden': True,
    'titles_only': False,
}
html_static_path = ['_static']
html_css_files = [
    'custom.css',
]

# -- Optionen für autodoc ------------------------------------------------------
autodoc_default_options = {
    'members': True,
    'member-order': 'bysource',
    'special-members': '__init__',
    'undoc-members': True,
    'exclude-members': '__weakref__',
    'show-inheritance': True,
}
autodoc_typehints = 'description'
autodoc_typehints_description_target = 'documented'

# -- Optionen für intersphinx --------------------------------------------------
intersphinx_mapping = {
    'python': ('https://docs.python.org/3', None),
    'requests': ('https://requests.readthedocs.io/en/stable/', None),
}

# -- Optionen für myst-parser -------------------------------------------------
myst_enable_extensions = [
    'colon_fence',
    'deflist',
]

# -- Optionen für todo ---------------------------------------------------------
todo_include_todos = True
