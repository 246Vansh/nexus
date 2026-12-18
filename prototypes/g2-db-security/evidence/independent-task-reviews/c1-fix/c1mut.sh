#!/bin/bash
# usage: c1mut.sh <outfile> ; runs C1 as written and with each mutation, in a temporary sibling copy
set -u
P=/mnt/c/Users/Admin/Downloads/nexus/prototypes; W=$P/g2-celery-engine-mutcheck; OUT=$1
PY=$P/g2-db-security/.venv/bin/python
[ -e "$W" ] && { echo "exists: $W"; exit 1; }
trap 'rm -rf "$W"' EXIT
: > "$OUT"
for v in none no_dispose session_level; do
  rm -rf "$W"; mkdir "$W"; cp -r $P/g2-celery-engine/probe_app.py $P/g2-celery-engine/pyproject.toml $P/g2-celery-engine/tests "$W"/
  $PY -I - "$W/probe_app.py" $v <<'PYEOF'
import sys
p, v = sys.argv[1:]; s = open(p, encoding="utf-8", newline="").read()
if v == "no_dispose":
    assert s.count("@worker_process_shutdown.connect") == 1; s = s.replace("@worker_process_shutdown.connect", "")
if v == "session_level":
    assert s.count(":t, true)") == 1 and s.count("'', true)") == 1
    s = s.replace(":t, true)", ":t, false)").replace("'', true)", "'', false)")
open(p, "w", encoding="utf-8", newline="").write(s)
PYEOF
  { echo "=== variant: $v  $(date -u +%FT%TZ)"; (cd "$W" && $PY -m pytest -q -rfE -p no:cacheprovider 2>&1 | grep -v 'frozen site'); } >> "$OUT"
done
