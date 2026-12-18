import sys; sys.path.insert(0, sys.argv[1])
import ro
c,_=ro.connect()
for r in c.execute("""SELECT t.oid::regtype::text, t.typacl::text, has_type_privilege('public', t.oid, 'USAGE'), has_type_privilege('nexus_app', t.oid, 'USAGE'), has_type_privilege('nexus_mailer', t.oid, 'USAGE')
 FROM pg_type t WHERE t.typnamespace IN ('nexus'::regnamespace,'nexus_meta'::regnamespace) ORDER BY 1""").fetchall(): print(r)
c.rollback()
