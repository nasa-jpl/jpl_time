# Sphinx configuration for the jpl_time documentation.
# Build with: make html (from the docs directory, with sphinx installed)

import os
import sys

sys.path.insert(0, os.path.abspath('..'))

project = 'jpl_time'
copyright = '2026, Flora Ridenhour'
author = 'Flora Ridenhour'
release = '2.0.0'

extensions = [
    'sphinx.ext.autodoc',
    'sphinx.ext.viewcode',
]

templates_path = ['_templates']
exclude_patterns = ['_build', 'Thumbs.db', '.DS_Store']

# use the readthedocs theme when available, otherwise the builtin default
try:
    import sphinx_rtd_theme  # noqa: F401
    html_theme = 'sphinx_rtd_theme'
except ImportError:
    html_theme = 'alabaster'

html_static_path = ['_static']

# document members in source order to match the class layout
autodoc_member_order = 'bysource'
