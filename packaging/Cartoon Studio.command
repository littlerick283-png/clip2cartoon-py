#!/bin/bash
# Mac / Linux: double-click (Mac) or run ./"Cartoon Studio.command". Needs Python 3.10+.
cd "$(dirname "$0")"
if [ ! -f .installed ] || ! cmp -s requirements.txt .installed; then
  echo "First run: installing what this needs..."
  python3 -m pip install --quiet -r requirements.txt faster-whisper && cp requirements.txt .installed
fi
python3 studio.py "$@"
