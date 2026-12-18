"""Part 2 (A-1). One case at a time: clean -> plant (committed, as nexus_migrator) -> project's own tests -> own comparison -> remove -> clean."""
import json, os, subprocess, sys
import r_common as R, r_compare as C
E = R.H/"evidence"; BASE = json.loads((E/"r-m020-raw.json").read_text(encoding="utf-8"))
T = ["tests/test_privileges.py::"+t for t in ("test_no_unexpected_objects", "test_full_acl_matches_spec", "test_every_table_classified",
     "test_effective_check_excludes_only_owners", "test_ownership_matches_spec", "test_ledger_acl_matches_spec", "test_grant_matches_spec")]
CASES = {
 "a-view": ("CREATE VIEW nexus.zz_a1_view AS SELECT id, title FROM nexus.tasks", "DROP VIEW nexus.zz_a1_view"),
 "b-meta-table": ("CREATE TABLE nexus_meta.zz_a1_table (id uuid PRIMARY KEY)", "DROP TABLE nexus_meta.zz_a1_table"),
 "c1-grant-pg_monitor": ("GRANT SELECT ON nexus.tasks TO pg_monitor", "REVOKE SELECT ON nexus.tasks FROM pg_monitor"),
 "c2-grant-pg_read_all_data": ("GRANT SELECT ON nexus.tasks TO pg_read_all_data", "REVOKE SELECT ON nexus.tasks FROM pg_read_all_data"),
}
def tests(tag):
    env = {**os.environ, "PYTHONPATH": str(E), "PYTHONDONTWRITEBYTECODE": "1"}
    for k in ("PYTEST_ADDOPTS", "PGOPTIONS"): env.pop(k, None)
    p = subprocess.run([sys.executable, "-m", "pytest", "-p", "r_port_plugin", "-p", "no:cacheprovider", "-W", "error", "-q", "-rfE", "-v", *T],
                       cwd=R.H, env=env, capture_output=True, text=True)
    (E/f"r-a1-{tag}.txt").write_text(p.stdout+p.stderr, encoding="utf-8")
    print(f"   project tests [{tag}] exit={p.returncode}: {p.stdout.strip().splitlines()[-1]}")
    for l in p.stdout.splitlines():
        if l.startswith(("FAILED", "ERROR")): print("      ", l[:260])
    return p.returncode
def own(tag):
    c = R.ro(); s = C.snapshot(c); c.rollback(); c.close(); lines = []
    hits = C.compare(s, lines.append); (E/f"r-a1-{tag}-own.txt").write_text("\n".join(lines), encoding="utf-8")
    print(f"   own comparison [{tag}]: {len(hits)} differences; snapshot equals part 1: {s == BASE}")
    for h in hits[:8]: print("      ", h)
    if len(hits) > 8: print(f"       ... {len(hits)-8} more (file)")
    return hits, s == BASE
def run(sql):
    c = R.rw_migrator()
    try: c.execute(sql); c.commit()
    finally: c.close()
    print("   as nexus_migrator:", sql)
assert own("0-start") == ([], True) and tests("0-start") == 0
for name, (plant, remove) in CASES.items():
    print("==", name); run(plant)
    try: rc = tests(name+"-planted"); hits, _ = own(name+"-planted")
    finally: run(remove)
    print("   RESULT project oracle detected:", rc == 1, "| own comparison detected:", bool(hits))
    rc2 = tests(name+"-removed"); h2, same = own(name+"-removed")
    print("   CLEAN AGAIN:", rc2 == 0 and not h2 and same)
    if rc2 or h2 or not same: sys.exit("not clean: stop")
