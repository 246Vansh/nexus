# D2b follow-up: live comparison at stage M020 and the A-1 demonstration

**Result:** the temporary cluster matches the M020 specification with zero differences in both directions. The project's own oracle detected every planted object live. The cluster is clean and still running, so you can remove the container.

## 1. Is the cluster exactly at M020?

**Yes.** I checked this myself, over read-only connections as `nexus_migrator`:
- **Server:** PostgreSQL 18.7, started 2026-12-15 17:04:12 UTC, reached on port 55433.
- **Ledger:** exactly `010_schema` and `020_tables`, both applied by `nexus_migrator`. Both checksums equal my own SHA-256 of the files.
- **Nothing added after M020:** M020 ran as transaction 762. No row in any catalog the migrator can read was written by a later transaction. Six catalogs are not readable by it: `pg_authid`, `pg_largeobject`, `pg_statistic`, `pg_statistic_ext_data`, `pg_subscription`, `pg_user_mapping`.
- **Source files:** the copied scripts, tests, bootstrap, spec and the two migrations are identical to the project's.

| File | SHA-256 (folder and project are the same) |
|---|---|
| `00_cluster.sql` | `82186fc9b25777c974fc527326c983cb49b6a6940737ed2e29ff0b82903d8bfb` |
| `010_schema.sql` | `a3e5c1b9e0bd8d7ea7040867bbd4cb85fa6fd251344764281cfb61e4e35a304e` |
| `020_tables.sql` | `0bced9e5bc93204ee96faa67ce7518230b8e61d292dc81c92e3e790c802af57a` |

The image digest comes from the build record only; I could not check it without docker. Bootstrap has no ledger checksum, so I tie it to its file by the hash, the build record and the matching result.

## 2. M020 comparison

I typed the expected state from the plan and ADR-005, then checked the YAML (entries with `since` up to M020) against it. `privspec.py` was not used.

**Differences: 0 missing, 0 unexpected.**

| Area | Counts |
|---|---|
| Inventory | 10 tables, 25 indexes, 20 row/array types; no functions, views, sequences, standalone types or other objects |
| Structure | 90 columns (type, NOT NULL, default), 105 constraints, 4 indexes without a constraint |
| Ownership | 10 tables, 25 indexes, 20 types, 6 schemas, 4 databases; no SECURITY DEFINER function in the database |
| ACLs, with grant option and grantor | 4 CONNECT, 8 schema USAGE; none on tables, columns or functions; no grant options |
| Default privileges | 12 rows, all global, owner only |
| Roles | 9 nexus roles plus `postgres`; 8 memberships (3 built in); 13 settings, all for `nexus_g2` |
| RLS, policies, user triggers | None. 32 internal foreign-key triggers, as expected. |
| System objects | No ACL differs from the initdb state |
| Effective privileges, 26 roles and PUBLIC | 2,160 table, 9,720 column, 162 schema, 324 database, 540 type and 1,540 role-reach checks |

**Points I had listed as not established for M020:**

| Point | Now |
|---|---|
| PUBLIC grants | None on databases, schemas, tables or columns. The only PUBLIC access is the built-in USAGE on the 20 row/array types (SR-4, recorded as accepted). |
| Exact privileges, grant options and grantors on the `nexus` schema, the 9 tables and the settings | Match |
| Effective privileges at M020 | Match |
| Which B0 file was used | Hash recorded above, with the limit stated in section 1 |

## 3. A-1 demonstration

Everything was planted and removed as `nexus_migrator`, one case at a time. My planting did not need the superuser.

I ran seven existing read-only test functions (96 cases) from the unedited copy, with the port set by a small plugin. The clean run gave 96 passed.

| Planted | Project oracle (live) | My comparison | Clean afterwards |
|---|---|---|---|
| View `nexus.zz_a1_view` | **Detected:** `test_no_unexpected_objects` failed and named it | Detected, 100 differences | 96 passed, 0 differences |
| Table `nexus_meta.zz_a1_table` | **Detected:** same test named the table and its index | Detected, 95 differences | 96 passed, 0 differences |
| SELECT on `nexus.tasks` to `pg_monitor` | **Detected:** `test_full_acl_matches_spec` failed and named the exact grant | Detected, 6 differences | 96 passed, 0 differences |
| SELECT on `nexus.tasks` to `pg_read_all_data` | **Detected:** same test | Detected, 1 difference | 96 passed, 0 differences |

- **Only one test caught each case.** The other 95 passed every time, including all 90 `test_grant_matches_spec` cases. So `test_no_unexpected_objects` and `test_full_acl_matches_spec` must not be deselected or weakened. The effective-privilege test does not cover `pg_*` roles.
- **One raw leftover:** after the REVOKEs, the ACL field of `nexus.tasks` holds the owner's entry explicitly instead of NULL. The meaning is identical and the comparison treats them as equal, but the raw text differs from part 1.

## 4. Updated verdicts

| Item | Verdict |
|---|---|
| SR-1 | **Requirement met, in my view.** An independent live comparison at M020 now exists, plus the earlier one at M080. I recommend closing it; the owner decides. |
| A-1 | **Settled by demonstration.** Optional: add these cases as rolled-back tests, because nothing in the suite repeats the demonstration. |
| D2b gate | **I have no open High or Medium finding apart from SR-1's formal closure.** This relies on the recorded owner acceptance of the SEC-L4 Medium risk, which I cannot verify. |
| Step 10 | **No review work remains on my side.** It can close once the owner closes SR-1 and accepts or schedules the open Lows: L-3, L-6, L-7, SR-3, R-1, N-1, A-2, A-3, A-4. |

**Acceptance criteria (plan s8)**

| # | Independently supported now? |
|---|---|
| 1 | **Mostly.** The state behind C-1 to C-5 is confirmed at M020, and C-6 by my review. I ran only one of the named tests (`test_ownership_matches_spec`). |
| 2 | **No.** The full GREEN run is reported only. |
| 3 | **No.** R1 was outside my scope; I read R2 but did not reproduce it. |
| 4 | **Yes.** My comparison gives zero differences, and all 90 role/table cases passed at M020. |
| 5 | **Partly.** Unexpected grants are shown live. I did not run the missing-grant, table-versus-column, grant-option and membership tests. |
| 6 | **Yes for the tests** (database-free run), and my matrix equals the YAML. Formal approval belongs to the spec reviewer. |
| 7 | **Partly.** Ledger access and unit tests are confirmed; the live lock, atomicity and rejection tests are reported only. |
| 8 | **Partly.** No non-owner CREATE at M020. The transfer and composite-return tests are reported only. |
| 9 | **Security part:** ready, subject to SR-1's closure. The other reviews are on record; I did not repeat them. |
| 10 | **No.** Needs docker or root; I found no recorded `neither=0`. |
| 11 | **Not met as written.** 11 commits use a personal identity and later-task files exist. |

## 5. Not verified, and other notes

- **Not checked:** the image digest, password verifiers and other superuser-only catalogs, and the cause of the A-2 rewrites on the main database.
- **Limit of my expected values:** I had seen PostgreSQL's wording of the constraints in the earlier M080 output, so their text form was not typed blind. Their content comes from the plan.
- **Compliance:**
  - I made no connection to 55432, ran no docker and made no commits.
  - I wrote only in `m020\evidence`. The only project file changed since I started is `.git/FETCH_HEAD`; I ran no fetch, so something else on this machine updates it.
  - A scan found none of the five passwords in any evidence file.

**Evidence folder:** `C:\Users\Admin\AppData\Local\Temp\claude\s\018871932025\scratchpad\m020\evidence\`
- **Part 1:** `r-m020-comparison.txt`, `r-m020-raw.json`, `r-after-m020.txt`, `r-hashes.txt`
- **Part 2:** `r-a1-summary.txt`, plus for each case `r-a1-<case>-planted.txt`, `-planted-own.txt`, `-removed.txt` and `-removed-own.txt`; the clean start is `r-a1-0-start.txt` and `r-a1-0-start-own.txt`
- **Final state:** `r-final.txt`
- **Scripts:** `r_common.py`, `r_compare.py`, `r_after_m020.py`, `r_port_plugin.py`, `r_plant.py`, `r_final.py`. These use `r_` instead of `r-` so Python can import them.

The scratchpad is temporary; copy the folder if the evidence must be kept.