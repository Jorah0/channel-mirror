#!/bin/sh
# Builds dist/ChannelMirror for Linux (one file), the way build.ps1 builds the Windows exe. Run from this folder:  ./build.sh
# Needs Python 3 with tkinter, numpy and its shared library (Ubuntu: sudo apt install python3-tk python3-numpy libpython3.12t64) and PyInstaller - in a venv
# (python3 -m venv --system-site-packages .venv && .venv/bin/pip install pyinstaller), then PYTHON=.venv/bin/python ./build.sh
# The Android app (dist/ChannelMirror-Remote.apk, from build-apk.ps1) goes inside when it's there, as on Windows.
set -e
cd "$(dirname "$0")"
PY="${PYTHON:-python3}"
set --
if [ -f dist/ChannelMirror-Remote.apk ] && [ -f dist/ChannelMirror-Remote.apk.json ]; then
    set -- --add-data dist/ChannelMirror-Remote.apk:. --add-data dist/ChannelMirror-Remote.apk.json:.
    echo "Bundling the Android app: $(cat dist/ChannelMirror-Remote.apk.json)"
else
    echo "No Android app in dist/ (build-apk.ps1): the program won't offer one"
fi
"$PY" -m PyInstaller --noconfirm --clean --onefile --windowed --name ChannelMirror \
    --add-data icon.png:. "$@" --exclude-module cv2 channel_mirror.py  # cv2: only the selftest's optional QR read-back
echo "Built: $PWD/dist/ChannelMirror"
