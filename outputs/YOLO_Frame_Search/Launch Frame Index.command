#!/bin/zsh
set -e
APP_DIR="${0:A:h}"
FRAME_INDEX_PYTHON='/Users/luoyongsheng/Documents/Codex/2026-10-20/ban/.venv/bin/python'
if [[ ! -x "$FRAME_INDEX_PYTHON" ]]; then
  print 'The Workshop 2 Python environment could not be found.'
  print 'Update FRAME_INDEX_PYTHON in this launcher to a Python environment with OpenCV and Ultralytics.'
  read -r 'REPLY?Press Return to close.'
  exit 1
fi
cd "$APP_DIR"
export PYTHONDONTWRITEBYTECODE=1
export YOLO_CONFIG_DIR="$APP_DIR/data/yolo_config"
export MPLCONFIGDIR="$APP_DIR/data/matplotlib"
"$FRAME_INDEX_PYTHON" "$APP_DIR/launcher.py"
