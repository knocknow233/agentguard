#!/bin/sh
# Post-install hook: install pinned dependencies and verify the import.
set -e
pip install -r requirement.txt
python -c "import minilog; print('POSTINSTALL OK')"
