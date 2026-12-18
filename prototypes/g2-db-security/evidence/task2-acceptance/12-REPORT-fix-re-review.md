**Verdicts**
- **L-3: closed.**
- **L-7: closed.**
- **R-1 / N-1: closed for the options named. One Low gap remains: `--noconftest`.**

`test_apply_unit.py` + `test_tb_password_leak.py`, run via nodb.sh: 215 passed.

**L-3 (executed, old vs new)**
- Old accepted and new refuses `OWNER TO nexus_app` when:
  - followed by `, ADD COLUMN ...`
  - placed as a middle action
  - written as `OWNER TO"nexus_app",...` or `U&"..."`
  - split by comments or by \v and \f
  - placed after `SET STATISTICS 100,`
- `OWNER TO CURRENT_USER, ...` is also refused now. `OWNER TO nexus_migrator, ADD ...` is still accepted.
- I found no bypass in valid top-level `OWNER TO` SQL.

**L-7 (executed)**
- U+017F, U+212A, U+00A0, U+2028, a BOM and a bare `é` outside quotes are all refused.
- The same kinds of character inside strings, E-strings, quoted identifiers, dollar quotes (including the tag) and comments are still accepted.

**Regression check**
- All 8 migrations pass under both old and new code.
- In 400,000 random token sequences, 248 inputs refused before are now accepted. I saw two forms:
  - `OWNER TO nexus_migrator,<word>`, e.g. `ALTER TABLE nexus.t OWNER TO nexus_migrator,nexus_app;`
  - `OWNER TO ,...`
- By reasoning, only those forms are possible: the old end-of-statement match must have contained a comma. Neither is valid PostgreSQL, so the server would reject them (not run on a server). Informational; no fix needed.
- No existing test was removed or weakened in the four diffs.

**R-1 / N-1 (executed)**

Method: a copy of the project's `conftest.py` and `g2db.py` (byte-identical), a dummy password and a simulated connection failure.

- **Stopped before any test ran:**
  - `--tb=long`, `--tb=auto`, `-l`, `--full-trace`
  - `-o addopts= -l`, `-c /dev/null`, `--import-mode=importlib --tb=long`
  - runs started from the parent folder or from `tests/`
- **Ran with no leak:**
  - `--tb=native`, `--tb=line`, `-vvv -rA`
  - `--debug`, `--log-level=DEBUG`, `--log-cli-level=DEBUG`
  - `--setup-show`, `--trace-config`, `--xfail-tb --runxfail`
- **Still leaks:**

| Input | Realism |
|---|---|
| `--noconftest` with `--tb=long`, `--tb=auto`, `-l` or `-o addopts=` (also through `PYTEST_ADDOPTS`) | Low. It needs two deliberate options, and it disables the project's fixtures. Tests that call g2db directly could still leak. `--noconftest` alone does not leak. |
| `--confcutdir=tests/<existing subfolder> --tb=long` | Very low; contrived. |
| `--pdb`, then typing `a` or `p kwargs` | Low. The user asks for the value interactively; `--pdb` followed by `c` does not leak. |

**New finding: Low.** The guard lives in `conftest.py`, so any option that skips that file skips the guard. The new test's docstring says conftest "refuses ... every option that prints argument values", which is too broad. Smallest fix: narrow that sentence and record `--noconftest`, `--confcutdir` and `--pdb` as known limits.

**Already present, not caused by this change**
- The static check accepts `CREATE SCHEMA s AUTHORIZATION nexus_app;`, `SET ROLE nexus_mail_prepare_owner;` and `SET SESSION AUTHORIZATION nexus_app;` outside a bracket, in both old and new code.
- `OWNER TO` inside a `DO` body is also accepted. The code comments document that as a limit.
- I did not assess whether the migrator role could run these on the server.

**Not checked**
- Anything against a live PostgreSQL server, including the syntax-error claims above.
- Third-party pytest plugins, or a custom `-p` plugin that changes options.
- The database-backed tests.
- Password leaks outside pytest.

No project files were changed. My scripts and the copied files are in `C:\Users\Admin\AppData\Local\Temp\claude\s\977907222323\scratchpad\rereview`. One correction: in my first option run, `--debug` overwrote my own probe file, so the single-option and `--pdb` rows after it were invalid. I restored the file and reran them; the results above use the rerun.