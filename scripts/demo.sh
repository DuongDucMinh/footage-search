#!/bin/sh
set -eu
script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_dir=$(CDPATH= cd -- "$script_dir/.." && pwd)
python_bin="$repo_dir/.venv/bin/python"
if [ ! -x "$python_bin" ]; then
  echo "Missing project virtualenv: $python_bin" >&2
  exit 1
fi
exec "$python_bin" "$script_dir/demo.py" "$@"
