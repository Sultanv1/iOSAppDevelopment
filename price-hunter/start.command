#!/bin/bash
# Double-click this file on a Mac to start Price Hunter. Close the window (or press Control+C) to stop.
cd "$(dirname "$0")" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 غير موجود. ثبّته من https://www.python.org/downloads/ ثم جرّب مرة ثانية."; read -r -p "Enter للخروج"; exit 1
fi
[ -d .venv ] || python3 -m venv .venv
source .venv/bin/activate
pip install -q -r requirements.txt || { echo "فشل التثبيت"; read -r -p "Enter للخروج"; exit 1; }
python -m pricehunter.web
