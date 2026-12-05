#!/bin/bash
# Mac/Linux equivalent of "Make Video.bat": double-click (Mac) or run it.
cd "$(dirname "$0")"
if [ ! -f .installed ]; then
  echo "First run: installing what this needs. This only happens once..."
  python3 -m pip install --quiet --disable-pip-version-check -r requirements.txt && touch .installed
fi
python3 easy.py "$@"
