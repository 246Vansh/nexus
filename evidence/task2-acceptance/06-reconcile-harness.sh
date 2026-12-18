#!/usr/bin/env bash
# Run as: sudo bash reconcile-harness.sh
# Pairs every g2-harness "connection authorized" line with its backend's end-of-session line by PID.
# Prints only counts and startup-failure reasons (quoted names masked). No statement text, no secrets.
docker logs g2-postgres 2>&1 | awk '
function pid(){ if (match($0,/\[[0-9]+\]/)) return substr($0,RSTART,RLENGTH); return "" }
/connection authorized/ && /application_name=g2-harness/ { auth[pid()]=1; next }
/disconnection:/ { disc[pid()]=1; next }
/FATAL:/ { m=$0; sub(/.*FATAL: +/,"",m); gsub(/"[^"]*"/,"\"*\"",m); fatal[pid()]=m }
END {
  for (p in auth) { n++
    if (p in disc) d++
    else if (p in fatal) { f++; why[fatal[p]]++ }
    else o++ }
  printf "g2-harness authorized=%d  with_disconnection=%d  FATAL_during_startup=%d  neither=%d\n", n, d, f, o
  for (r in why) printf "  %6d  FATAL: %s\n", why[r], r
}'
