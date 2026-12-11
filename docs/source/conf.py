"""
Sphinx configuration for paperless-nextcloud-connector.

This file configures the Sphinx documentation builder.
It is read by `sphinx-build` and IDE integrations.

The documentation is maintained bilingually: English in ``en/`` and
German in ``de/``, with a shared landing page in ``index.rst``.
"""

import os
import sys
from datetime import datetime

# -- Path configuration ------------------------------------------------------
# Add the src directory to the Python path so autodoc can find the modules
sys.path.insert(0, os.path.abspath('../../src'))

# -- Project information -----------------------------------------------------
project = 'paperless-nextcloud-connector'
copyright = f'{datetime.now().year}, Paperless-Nextcloud-Connector Contributors'
author = 'Paperless-Nextcloud-Connector Contributors'

# The full version, including alpha/beta/release-candidate tags
release = '0.1.0'
# The short X.Y version
version = '.'.join(release.split('.')[:2])

# -- General configuration ---------------------------------------------------
extensions = [
    'sphinx.ext.autodoc',           # Automatic documentation from docstrings
    'sphinx.ext.autosummary',       # Automatically generate summaries
    'sphinx.ext.napoleon',          # Support for Google/NumPy docstring style
    'sphinx.ext.viewcode',          # Links to the source code
    'sphinx.ext.intersphinx',       # Links to other Sphinx documentations
    'sphinx.ext.todo',              # TODO notes in the code
    'sphinx.ext.coverage',          # Documentation coverage
    'sphinx_autodoc_typehints',     # Show type hints in the documentation
    'myst_parser',                  # Markdown support
]

# Template paths
templates_path = ['_templates']

# Exclude patterns for the source files
exclude_patterns = ['_build', 'Thumbs.db', '.DS_Store']

# The primary language of the documentation (English; German lives in de/)
language = 'en'

# -- Options for HTML output -------------------------------------------------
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

# -- Options for autodoc -------------------------------------------------------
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

# -- Options for intersphinx ----------------------------------------------------
intersphinx_mapping = {
    'python': ('https://docs.python.org/3', None),
    'requests': ('https://requests.readthedocs.io/en/stable/', None),
}

# -- Options for myst-parser ----------------------------------------------------
myst_enable_extensions = [
    'colon_fence',
    'deflist',
]

# -- Options for todo -----------------------------------------------------------
todo_include_todos = True
