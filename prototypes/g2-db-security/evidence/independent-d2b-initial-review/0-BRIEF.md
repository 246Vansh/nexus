# D2b review brief (Task 2 plan, section 7; Step 10 / SR-1)

Package: 1-b0.diff, 2-m010-m020.diff (M010, M020), 3-apply.diff, 4-oracle-and-tests.diff, 5-earlier-findings.md (earlier reviewers' text), 6-test-results.md.
All diffs run from the Task 1 base `e48e079` to the current working tree. The ledger DDL is in 1-b0.diff.
Base for uncommitted work: `4724b8c`. B0, M010, M020, the YAML, the lock and privspec.py have no uncommitted change.

Scope, word for word from the plan: "Rebuild safety; default ACL form; migrator database privileges; settings scoping; ledger ownership, permissions, atomicity and checksum handling; harness mutations rolled back; no secret in output. Also confirms that each D8 deferred item is not security-relevant. If one is, it is pulled into Task 2."
Gate: "No open High or Medium finding".

D8 items: (1) eager migrator fixture; (2) weak POSIX `--force` test; (3) wide-scope fixture finalizers under the item gate state; (4) private `_gate_open` read in conftest; (5) walrus readability in `apply.py`.

SR-1: "Live database privileges not independently compared with the spec", at stage M020.
