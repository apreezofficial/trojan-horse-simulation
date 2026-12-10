#!/bin/zsh
cd -- "${0:A:h}" || exit 1
if command -v python3.12 >/dev/null 2>&1; then
  python3.12 run.py
else
  python3 run.py
fi
result=$?
if (( result != 0 )); then
  echo 'Launch failed. Install Python 3.12 or later with Tcl/Tk support, then retry.'
  read '?Press Enter to close...'
fi
exit $result
