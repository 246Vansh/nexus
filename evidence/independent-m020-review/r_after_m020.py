"""Read only: which catalog rows were written after M020's transaction (xid 762)?"""
import r_common as R
c = R.ro(); tot = 0
for (t,) in c.execute("SELECT relname::text FROM pg_class WHERE relnamespace='pg_catalog'::regnamespace AND relkind='r' AND has_table_privilege(oid,'SELECT') ORDER BY 1").fetchall():
    n, x = c.execute(f"SELECT count(*), array_agg(DISTINCT xmin::text) FROM pg_catalog.{t} WHERE xmin::text::int8 BETWEEN 763 AND 4000000000").fetchone()
    if n: print(t, n, x); tot += n
print("readable catalogs: rows written after xid 762 =", tot)
print("unreadable for the migrator:", [r[0] for r in c.execute("SELECT relname::text FROM pg_class WHERE relnamespace='pg_catalog'::regnamespace AND relkind='r' AND NOT has_table_privilege(oid,'SELECT') ORDER BY 1")])
print("autovacuum/analyze runs:", c.execute("SELECT relid::regclass::text, autovacuum_count, autoanalyze_count FROM pg_stat_all_tables WHERE autovacuum_count+autoanalyze_count>0 ORDER BY 1").fetchall())
c.rollback()
