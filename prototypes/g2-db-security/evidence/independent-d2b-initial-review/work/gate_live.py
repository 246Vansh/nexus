import sys, pathlib; sys.path.insert(0, sys.argv[1])
import ro
sys.path.insert(0, str(pathlib.Path.cwd()/"scripts"))
import apply
c,_=ro.connect()
print("SEC-L4 gate query on the live catalog (False = no violation):", c.execute(apply._SCHEMA_CREATE_CHECK_SQL).fetchone())
c.rollback()
