"""Read only: final state, raw ACL text, own sessions."""
import json, r_common as R, r_compare as C
c = R.ro(); s = C.snapshot(c)
print("final differences:", len(C.compare(s, lambda *_: None)), "| snapshot equals part 1:", s == json.loads((R.H/"evidence"/"r-m020-raw.json").read_text(encoding="utf-8")), C.digest(s))
print("raw relacl not NULL:", c.execute("SELECT oid::regclass::text, relacl::text FROM pg_class WHERE relnamespace IN ('nexus'::regnamespace,'nexus_meta'::regnamespace) AND relacl IS NOT NULL").fetchall())
print("zz objects:", c.execute("SELECT count(*) FROM pg_class WHERE relname LIKE '%zz\\_%'").fetchone(), "other sessions:", c.execute("SELECT count(*) FROM pg_stat_activity WHERE datname='nexus_g2' AND pid<>pg_backend_pid()").fetchone())
print("rows in tables:", [(t, c.execute(f"SELECT count(*) FROM {t}").fetchone()[0]) for t in sorted(C.TABLES)])
c.rollback()
vals = [v for k, v in R.g2db.load_env().items() if "PASSWORD" in k]
print("passwords checked:", len(vals), "| evidence files containing one:", [p.name for p in (R.H/"evidence").iterdir() if p.is_file() and any(v in p.read_text(encoding="utf-8", errors="replace") for v in vals)])
