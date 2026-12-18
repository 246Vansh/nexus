#!/usr/bin/env bash
# Runs the awk program of 06-reconcile-harness.sh, unchanged, on saved server logs instead of `docker logs`.
# One pass per server start, because PIDs restart with the container and the script pairs lines by PID.
cd "$(dirname "$0")"
prog=$(sed -n "/awk '\$/,/^}'\$/p" 06-reconcile-harness.sh | sed "1d;\$s/}'\$/}/")
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
for log in 06-server-log-stage-m020 06-server-log-1401-1556; do
  rm -f "$tmp"/*
  gunzip -c $log.log.gz | awk -v d="$tmp" '/LOG:  starting PostgreSQL/ {n++} {print > (d "/" sprintf("%02d", n))}'
  for f in "$tmp"/*; do
    echo "== $log, part $(basename "$f"): $(grep -oE '2026-12-[0-9]+ [0-9:]+' "$f" | head -1) to $(grep -oE '2026-12-[0-9]+ [0-9:]+' "$f" | tail -1) UTC"
    awk "$prog" "$f"
  done
done
