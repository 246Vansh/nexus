# Independent review: L-6 and the SC-2 header (2026-12-16)

**Specification compliance: APPROVED WITH LOWS. Code quality: APPROVED WITH LOWS.** No High or Medium.
**L-6: closed.** **SC-2: closed** (the limit is stated and true; one section number is wrong, F-2).

## Read and run

Read: the brief, the diffs and raw runs 1 to 6, `spec/`, `tests/privspec.py`, `tests/test_privileges.py` (lock tests), `migrations/070` and `080`, Task 2 plan §4.1 and §4.4, parent plan §1 and §2, ADR-005 §2.4 and §2.8.8.4, EVIDENCE §8.5, §8.7, §8.8 and §13.
Run, without a database: my own mutation scripts on scratch copies, and `test_privileges.py` in the project (104 passed, 137 deselected). The live run (file 4, 241 passed) was read, not repeated.

| Check | Result |
|---|---|
| Digest recomputed | `ff563717…23ba`, equal to the lock file. Old spec gives `b3905696…7dd`. Material 370 -> 371 lines |
| Files under review | Their SHA-256 values equal those recorded in file 3. `privspec.py` is unchanged from `HEAD` |
| Expected privileges | `expected_acl` identical at all nine stages (943 entries in total). Objects, owners and definer flags (`spec_objects`) are identical too |
| YAML data | Old and new are equal once the two `name_provisional` markers are ignored; everything else is comments |

## Is L-6 closed? (38 mutations of the lookup, proved)

Old spec: 11 of the 38 left the digest unchanged (function name, case and schema; type name; argument `text`, `character varying`, `bytea[]`, two arguments, none; either marker, which was already there).
New spec: **all 38 change the digest.** They cover name, schema, argument type and count, function and type owner, definer flag, grantee removed, swapped or added, a grant on the type, deletion of either object, either marker put back, and `since` moved to each of the other eight stages for both objects.

## YAML against M070

Match: name, `bytea`, `SECURITY DEFINER`, owner, EXECUTE for `nexus_app` only, no PUBLIC, stage M070, type owner, no USAGE on the type. Compliant with ADR-005 §2.4 as far as this file can express it.

## Findings

| # | Severity | Where | Finding and scenario | Proposed fix |
|---|---|---|---|---|
| F-1 | Low (proved) | `tests/test_privileges.py:274-275`, `:193-194`; code `tests/privspec.py:706-707` | **The `since` part of a provisional contract line is no longer tested.** The cases `provisional-function-since` and `provisional-type-since` now act on unmarked objects, so they test object lines. With `since` in the contract line replaced by the constant `M070`, the new tests all pass (48); the old tests failed in both cases. If an object is marked later, its stage could move unseen | Add two cases to `test_final_lock_excludes_provisional_names`: `_lookup(d).update(since="M080")` and `_lookup_type(d).update(since="M080")`, both `True`. No change to the spec or the lock |
| F-2 | Info | `spec/privileges.yaml:20` | The header cites "parent plan s2". The list of nine tables and "one business table" are in parent plan **§1** (Minimal schema); §2 only says "The nine tables" in the M020 row. EVIDENCE §8.5 and §8.7 have the same reference | Write `parent plan s1`. A comment, so the digest does not change |
| F-3 | Info | `tests/test_privileges.py:201`; `tests/privspec.py:659-672` | **RETURNS is not in the lock** (see below). The docstring says the "result type" is locked; what is locked is the type's name, owner and stage, not its fields or that the function returns it | Reword the docstring: "the result type's name, owner and stage". Optional: compare `pg_get_function_result` for the five functions in `test_secdef_allow_list` |
| F-4 | Info | `tests/test_privileges.py:186`, `:205` | Two tests assert that nothing is marked. A later, legitimate marker would fail all nine mechanism cases, not only the one test about the approved lookup | Keep line 205 and delete line 186, or accept it as a deliberate stop |
| F-5 | Info, older than this change | `spec/privileges.yaml:280` | The guard names are called "open item O-2", but they are not marked, and I found no other record of O-2 in the plans or EVIDENCE. Parent plan §2 (M030) does fix the name pattern, so "Nothing is marked today" is still correct | Drop "open item O-2", or record it, at the next `spec/` change |

## The other questions

**RETURNS.** No function has this field: the loader rejects a `returns` key. The lookup is therefore covered exactly like the other functions, so this is not a gap left by the fix. It matters little here: the return type is not a privilege, §2.8.8.4 does not list it, and the applied migration's checksum is fixed by the ledger. `test_invitation_lookup_function` (`tests/test_token_consumption.py:177`) checks the six result columns by exact name, so an extra column, the case §2.4 forbids, fails there. It does not check column types.

**Provisional mechanism.** Coverage was kept, except F-1. Breaking either exclusion, or fixing the grants in the contract line, fails the tests. Keeping the mechanism is justified: `privspec.py` stays unchanged, the loader still validates the marker, and `lookup-marked-provisional` proves that a marker cannot be put back without changing the lock. Removing it would be a larger change than the owner approved. It has no user today, so removal is a fair later option.

**Red run (file 1).** The 16 failures are the expected ones: nine mechanism cases, the new signature test and six new mutation cases.

**SC-2 header.** Accurate: the YAML has exactly nine `nexus` tables plus the ledger, and the matrix rows it leaves out are the ones named.

**Unrelated changes.** None in this change. `git diff HEAD` on `test_privileges.py` also shows `nexus_app` replaced by `nexus_mailer` in two live tests; the saved "before" copy already had it, so it is earlier work.

**Stale statements.** In `spec/` and `tests/`: none about O-1 or L-6. Outside them, for the controller to update:
- Task 2 plan §4.4 (lines 647 to 653), §10 (line 910), and lines 970 and 999: markers "unchanged for now", the old lock value, L-6 open.
- EVIDENCE §13.1, §13.6 and §13.7: L-6 "due", SC-2 remaining.
- `migrations/070_auth_functions.sql:3` still says "placeholders". The ledger locks that file's checksum, and EVIDENCE §13.1 already explains it. Leave it.

## Not checked

The live catalog, directly. No live check is requested: the expected state is identical at every stage, and file 4 ran after the change.

## Confirmation after the fixes (2026-12-16; files 7 and 8)

- **F-1: closed, proved.** With the contract line's stage fixed to `M070` again, the new cases `since` and `type-since` fail (2 failed, 48 passed). Before the fix nothing failed.
- **F-2: closed.** The header cites parent plan s1, which is correct. **F-3: closed.** The docstring now says what is and is not locked.
- **F-4: closed.** The duplicate assertion is gone; the one in `test_final_lock_holds_approved_lookup_signature` remains. **F-5: open, Info**, older than this change.
- **Digest unchanged:** recomputed `ff563717…23ba`, equal to the lock file. The expected ACL is still identical at all nine stages, and all 38 mutations still change the digest.
- **Nothing else changed** in `tests/*.py`, `spec/`, `scripts/*.py`, `tools/*.py`, `migrations/`, `bootstrap/` or `pyproject.toml`, against the copy I took for the first review. Database-free `test_privileges.py`: 106 passed.

**Final verdicts. Specification compliance: APPROVED. Code quality: APPROVED.** L-6 and SC-2 stay closed.
