#!/bin/bash
# Double-click on macOS to start Folionyx (first time: right-click → Open).
cd "$(dirname "$0")" || exit 1
exec python3 app/server.py --open
