# Closure audit of EVIDENCE §14 (2026-12-16)

Auditor: fresh agent; no part in the implementation, reviews or records. By reading, plus `uv pip check` and `uv lock --check --offline`. No database, Docker, `.env` or Git write.

## Verdicts

| Question | Verdict |
|---|---|
| Criterion 8 | **Not met yet, by a narrow margin.** Three deviations are not recorded as deviations with a valid reason (M-2), and some are hidden in a group row (L-4). Applying the text of M-1, M-2, L-3 and L-4 meets it. No new code, test or review is needed |
| Owner's condition for Step 10 | **Met for completeness:** every Low in §12.5 and §13.4 has a disposition, a rationale and a condition where one is needed; none was silently closed. **Not yet met for accuracy:** M-1, M-2 (T7-2), L-1 and L-5 must be corrected before the tick is relied on |
| Criterion 9 | Result correct; the closure of SR-1 is not stated (L-9) |
| Criterion 11 | "Not met as written; deviation accepted" is correct, but one point is missing (L-9) |
| Owner's other conditions | Single session not presented as separate implementers: yes. Two-reviewers rule not claimed as met: yes, except L-6 and L-7. Celery evidence: supported. ADR-005 **Proposed**: yes. No final acceptance declared: correct |

No High. 2 Medium, 11 Low, 5 Info. All are record defects; I found no new defect in the SQL.

## Findings and replacement text

**M-1, Medium. §14.4: two rationales understate the risk.** Task 6 T-2 says that a fault leaves events incomplete, so they "are mailed again up to the limits". T8-1 says that "the email may be sent twice". The register says "A fault would stop mail, not send it wrongly", and for T8 gives no effect. TESTING §10 does ask for T8-3.
- Task 6 T-1 to T-4, rationale: `Correct by reading. A fault in T-1 would raise an error, and one in T-3 or T-4 would stop mail. A fault in T-2 (completion of reset and invitation mail) would leave the event open, so the same mail, with the same token, could be sent again up to the limits`
- T8-1 to T8-3, item: `T8-1 to T8-3: four orders not forced (lock order of mail_mark_sent; resend during mail_record_token; supersession between claim and record check; contended claim under REPEATABLE READ)`. Rationale: `Correct by reading. A later fault in T8-1 could cause a deadlock, a lost report and a second email; in T8-2, a wrong hash on the new send, so that mail is refused. T8-3 is a deviation from TESTING §10 (§13.5); the plan's Task 8 table does not list it`

**M-2, Medium. Deviations without a valid record (criterion 8).** (a) Parent plan §7 (`OQ-34` row) says that the baseline implements the lookup **plus a conditional update by `nexus_app`**. That is SQL within the prototype and was never run, so "service code, which does not exist yet" is not a full reason. (b) ADR §2.8.8.2 promises "one indexed lookup either way"; the reset path scans the table. T7-3 is not recorded as a deviation, and no A5 condition corrects the ADR. (c) The plan makes C1 depend on approval of `celery`; C1 was built on 2026-12-15 and the approval is dated 2026-12-16.
- T7-2, rationale: `Deviation from parent plan §7, which includes the conditional update by nexus_app. It was not built or tested; no reason was recorded at the time. The columns, grants and guards it needs exist and are tested one by one, but a fault that blocks acceptance as a whole would not be noticed before Phase 2`
- T7-3, rationale: append `Deviation from ADR §2.8.8.2 ("one indexed lookup either way")`; condition: `P2-9, A5-5`
- §14.3, add: `**Order.** C1 was built on 2026-12-15 at the owner's request, before this explicit approval. The plan makes C1 depend on the approval, so this is a deviation; the approval of 2026-12-16 covers it.`

**L-1, Low. P2-1 does not cover SR-3 and A-4.** SR-3 includes `DISABLE ROW LEVEL SECURITY` and a trigger on the ledger; A-4 is a planted definer function. "Privileges, owners, role attributes and policies" does not include these.
- §14.5 and roadmap P2-1, first sentence: `Compare the list of objects, privileges, owners, SECURITY DEFINER flags, role attributes, RLS flags, policies and triggers with the specification inside the migration transaction, before commit, and roll back on any difference.`

**L-2, Low. Roadmap P2-7 is not the same list as §14.4.** The prototype will be discarded, so the roadmap must be complete. Missing: Task 3 L-1, T4-1, T4-2, T5-2, T5-4, Task 6 T-1, T8-3 (REPEATABLE READ), T8-5.
- Roadmap P2-7, append: `; deletion of a session past its absolute limit only; writes through member_self_read; the table owner under RLS with rows present; an absent context set to an empty string; no override of the role by connection arguments; redelivery of a completed event after its lease ended; a contended claim under REPEATABLE READ; expiry tests that first prove the record is still valid`

**L-3, Low. Conditions that do not cover their items, and open points without a condition.**
- §10.4 I-1 (errors instead of the uniform result) and T7-8 point to A5-5, which covers neither. The lock-wait rule is the reason for I-6 only. Group rationale: `I-1: no extra access. I-6 and T7-7: needed for the lock-wait rule`.
- Task 3 I-2 belongs to A5-3, and Task 3 I-4 to A5-4, not P2-7.
- Not carried: D-X1 and D7 (§8.5), the slug blocklist ("Phase 2 must", §8.5 I-3), ADR §5 risk 2 (T5-5), the undefined points in REPORT-task-7 §4.
- A5-3, append: `. Also define what the Task 7 review found undefined: clearing the hash on acceptance, comparison of emails, a suspended tenant, a disabled user`
- A5-4, append: `. Add the ledger schema nexus_meta (D-X1, §8.5) and, in DATABASE_DESIGN, users without updated_at (D7). State that guarded timestamps must use the database clock`
- A5-5: `State the lock-wait rule, and describe the lock, read and update pattern in §2.8.6.4 and §2.8.8.2. Correct "one indexed lookup either way" (T7-3). State which failures raise an error instead of the uniform result (§10.4 I-1), and that a reset token from a transaction still open stays valid (T7-8). Decide whether risk 2 (§5) is closed: savepoints were not tested`
- P2-6, append in both files: `; enforce the reserved-slug list, which the database does not enforce`
- P2-7, append in both files: `; a check that every new column of a guarded table has a guard decision`

**L-4, Low. Items missing from the register or merged without a trace.**
- Missing: §10.4 L-4 (Low) and the wrong bound in M060's comment (Task 6 I-1, Task 8 I-1); C1 re-review A-2 (Low), B-4 and B-5; T7-11; Task 6 I-5 and I-6; §8.7 CQ-5, CQ-7, SC-5, SC-6, SR-7 and SR-8; the open Infos of §8.8; the 7-day transaction (§9.2).
- Merged: "the Infos of Task 8 and C1" and "Explained in the reports" give no reason.
- New rows:
  - `| §10.4 L-4, Task 6 I-1, Task 8 I-1: the claim's clock can be as old as its lock wait | **Accepted** | Safe: mail_record_token then returns stale. The comment in M060 says "at most lock_timeout", but the mailer can change that setting; the file's checksum is locked | A5-5 |`
  - `| C1 re-review A-2, B-5: records of the fix | **Fixed** | §13.3, §14.6 | None |`
  - `| C1 re-review B-4: the same-transaction rule is not enforced by the database | **Accepted** | Stated in ADR §2.8.4.3 as an obligation of the application | P2-7 |`
  - `| T7-11, Task 6 I-5 and I-6 | As the M060 and M070 assertion, and the undefined mail_record_token results, above | | P2-1, A5-1 |`
  - `| §8.7 CQ-5, CQ-7, SC-5, SC-6, SR-7, SR-8; open Infos of §8.8; §9.2: a transaction open for 7 days | **Accepted** | By design, covered by other tests, or limited to the disposable test tooling; reasons in those sections | None |`
- Replace the group row by:
  - `| Task 3 I-2 (an expired invitation can be extended) | Same as B-2 | A5-3 |`
  - `| Task 3 I-4 (database clock needed), I-3 (write-once only after completion) | No current path to misuse | A5-4 |`
  - `| Task 3 I-5, I-6; T4-7; T5-6 to T5-8; T7-6, T7-10; Task 6 I-2; Task 8 I-3, I-5; C1 I-3; C1 re-review A-3 | Fail closed, retryable, or not in the plan's tables. T4-7 and T5-6 are in TESTING §5 and were not built | P2-7, P2-11 |`
  - `| T5-9, T7-9, Task 8 I-2, I-4, I-6; C1 I-1, I-2, I-4, I-5 | Test style, merged tests, or raw RED output that was not saved; no effect on a result | None |`

**L-5, Low. Task 3 L-2: "Only the wording is wrong" omits the effect.** Rationale: `The trigger cannot require all three values to differ, because a resend may use the same key. Effect: a resend that forgets to renew token_expires_at is accepted, and no test pins this`; condition: `A5-4, P2-7`.

**L-6, Low. §14.1 and parent plan §8: C1 did not have two full reviews.** The second reviewer re-reviewed the fixes only. §14.1: `C1, the only item with Medium findings, had one full review and a second independent reviewer for the fixes, who gave both verdicts on them. This is not the two-reviewer arrangement of rule 2 either.` Plan: replace "C1 had two." with `C1 had one, and a second one for its fixes only.`

**L-7, Low. §14.1 "What is lost" is too narrow.** A security review is not a second specification or quality review. Use: `**What is lost:** a separate second reading for specification and code quality on every item. The gap is widest for Tasks 5 and 8, which had no separate security review; they contain test code only, and their findings were Low or Info.`

**L-8, Low. §14.2: "nothing that it reads has changed" is false.** `test_rls.py:18` and `test_mail_functions.py:16` also load `spec/privileges.yaml`. They use only its `tables` section, which did not change. Use: `The rest of the live suite was not run again. test_rls.py and test_mail_functions.py also read privileges.yaml, but only its tables section, which is unchanged.` In the GREEN row, change "because its input changed" to `because it tests the changed entries`. The unchanged catalog has no saved output; add `(observed; output not saved)`.

**L-9, Low. §14.7, criteria 9 and 11.**
- 9: `**Met**: the specification, code-quality and security reviewers have no open High or Medium after the fix rounds (§8.8, §8.9, §12.2). SR-1 (Medium) is closed with Step 10: the independent M020 review it required is done. The SEC-L4 Medium is the owner's accepted risk (§8.13)`
- 11: append `. ADR-005 was unchanged during Task 2; its text was amended on 2026-12-16 by the owner's decision and it is still Proposed`

**L-10, Low. §12.1: "`SHA256SUMS` there lists every file" is no longer true.** It lacks the 15 files in `l6-lock/` and `adr-005-wording/`, and this report. Regenerate it last. The 104 listed files all match.

**L-11, Low. Parent plan status contradicts §14.** Line 43 says "Execution has not started"; line 636 says "Nothing has been installed or executed"; all step boxes are empty. Line 43: `**Execution:** Tasks 1 to 8 and C1 are done; status in EVIDENCE §14.7. The step boxes below were not maintained.` Line 636: `At the time of this list (2026-12-12), nothing had been installed or executed.`

**Info.** I-1: §14.8 is cited twice but does not exist; write it from this report. I-2: §9.2 L-4 also covers the role's own **password**: `a role can change its own settings and password`. I-3: §14.3's `uv` output was not saved; I repeated both checks with the same result. I-4: the Task 2 plan title still says revision 3.2 (now 3.4), and the roadmap header still says 2026-12-12. I-5: the accepted SEC-L4 Medium (planted code run by autovacuum) has no Phase 2 condition; consider adding to P2-1: `decide whether to refuse indexes and statistics that depend on user-defined functions (§8.13)`.

## Figures and quotations checked

| Item | Result |
|---|---|
| L-6: both lock values, 943 entries, 16/88, 392, 241, 394, 38 and 11 mutations, seven new cases | Match files 1 to 8 and the report. The spec, lock and test hashes equal file 7 |
| Celery: 5.7.0 in `pyproject.toml`, lock and environment; kombu 5.7.0, billiard 4.3.2, vine 5.1.0; 26 packages; Python >= 3.10 and 3.14 classifier; Python 3.14.10 | Match. C1: 5 passed; the four file hashes equal the current files |
| ADR-005 hash `beaf1bf1…c2b6`; W-1 to W-10 | Match; status line: Proposed |
| 841 live; database-free 385, then 392 and 394 | Match, and consistent with 456 live tests |
| G2 blockers: ADR-003 and ADR-004 Proposed; four questions Open | Match the source documents |
| Condition IDs | All P2 and A5 IDs used in §14.4 exist in §14.5. Roadmap P2-1 to P2-12 match, except L-2 and the missing "query plan as proof" in P2-9 |

## After the corrections

Criterion 8 may then read: `**Met** after the corrections of the closure audit (§14.8).` The prototype still needs the owner's final acceptance. G2 is not passed.

## Confirmation after the corrections (2026-12-16)

| Finding | Status |
|---|---|
| M-1, M-2 | **Closed.** Text applied; the rationales now agree with the source findings |
| L-1, L-3 to L-9, L-11 | **Closed.** Applied in EVIDENCE, both plans and the roadmap. L-8: the saved catalog differs from `11-catalog-after-c1.txt` only in the size of `users` (8192 against 0 bytes) |
| L-2 | **Closed** for the gaps I listed. The two additions are correct. See N-1 |
| L-10 | **Text closed.** The file itself is regenerated last, after this report; check it then |
| I-1 to I-5 | **Closed** (I-1 once the placeholder in §14.8 is replaced) |

**N-1, Info, caused by my own L-4 rows.** They send T4-7, T5-6, T7-10 and C1 re-review A-3 to P2-7, but the roadmap list does not name them. Not a condition of the verdicts. Append to roadmap P2-7: `; inserts without a tenant context, and concurrent requests of two tenants on a small pool; context after a worker task that fails; the invitation lookup with several hashes stored and inside another tenant's context`

No other new contradiction found. The spec, lock, test and ADR hashes are unchanged; ADR-005 is **Proposed**.

**Parent criterion 8: Met**, as a judgement on the records. **Owner's condition for Step 10: fully satisfied**, for completeness and accuracy. Neither is the owner's final acceptance, and neither passes G2.
