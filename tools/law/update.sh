#!/usr/bin/env bash
# Bring the laws up to date: the official data of 全國法規資料庫, and the rulings of the Constitutional Court that are new.
# The site runs this every week for the laws (tools/law/workflow.yml); the court's site does not answer GitHub's machines,
# so the rulings are brought up to date when it is run by hand:
#
#   bash tools/law/update.sh law                # with --laws-only: not the rulings
#
# When a download fails (exit code 3) or the new data has clearly lost something (1), it stops and leaves the folder as it was.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
dest=${1:-law}
PY=python; command -v python >/dev/null || PY=python3
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

get() {   # the site sometimes answers with an error message in place of the archive
  for _ in 1 2 3 4; do
    if curl -sS -f -L -m 900 --retry 4 --retry-delay 20 --retry-all-errors -A Mozilla/5.0 -o "$2" "$1" && "$PY" -I -m zipfile -t "$2" >/dev/null 2>&1; then return; fi
    sleep 20
  done
  echo "! no archive from $1"; exit 3   # told apart from data that is wrong: tomorrow it may well be there
}
for k in law order; do
  get "https://law.moj.gov.tw/api/ch/$k/json" "$work/$k.zip"
  mkdir "$work/$k"
  "$PY" -I -m zipfile -e "$work/$k.zip" "$work/$k"
done
if [ "${2:-}" = --laws-only ]; then :
# when the court's site does not answer, the laws are still brought up to date
elif "$PY" -X utf8 "$here/fetch_shi.py" "$work/cons" --new "$dest"; then
  "$PY" -X utf8 "$here/build_shi.py" "$work/cons" -o "$dest"
else
  echo "! no answer from the Constitutional Court's site: the rulings stay as they are"
fi
"$PY" -X utf8 "$here/build_law.py" "$work" -o "$dest"
