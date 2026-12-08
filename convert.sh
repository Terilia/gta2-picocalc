#!/usr/bin/env sh
set -eu
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE"

if [ $# -eq 0 ]; then
  echo "GTA 2 PicoCalc Asset Converter"
  echo "------------------------------"
  printf "Enter path to your PC GTA 2 folder: "
  IFS= read -r GTA_SRC
  printf "Enter SD card mount path or output folder: "
  IFS= read -r GTA_DST
  python3 convert.py "$GTA_SRC" "$GTA_DST"
else
  python3 convert.py "$@"
fi
