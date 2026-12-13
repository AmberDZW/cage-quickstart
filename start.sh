#!/usr/bin/env bash
set -eu
umask 077
folder=$(cd "$(dirname "$0")" && pwd)
if ! command -v python3 >/dev/null; then
  echo 'Please install Python 3.9+.' >&2
  exit 1
fi
if [[ $# == 0 ]]; then set -- install; fi
exec python3 -B -X utf8 "$folder/quickstart.py" "$@"
