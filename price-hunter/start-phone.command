#!/bin/bash
# Double-click on a Mac: starts Price Hunter AND lets your phone (same Wi-Fi) open it. Close the window to stop.
cd "$(dirname "$0")" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 غير موجود. ثبّته من https://www.python.org/downloads/ ثم جرّب مرة ثانية."; read -r -p "Enter للخروج"; exit 1
fi
[ -d .venv ] || python3 -m venv .venv
source .venv/bin/activate
pip install -q -r requirements.txt || { echo "فشل التثبيت"; read -r -p "Enter للخروج"; exit 1; }
export PH_LAN=1
# caffeinate keeps the Mac awake while the tool runs, otherwise the phone loses it when the Mac sleeps
if command -v caffeinate >/dev/null 2>&1; then caffeinate -i python -m pricehunter.web; else python -m pricehunter.web; fi
