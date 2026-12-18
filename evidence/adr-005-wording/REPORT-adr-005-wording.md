# Review: final ADR-005 wording of 2026-12-16

Reviewer: fresh agent, no part in the text or the earlier reviews. Read-only: no database, Docker, Git write or `.env` read. The file hash matches `reviewed-file.sha256` (`d4649686...`). Line numbers are those of the ADR.

## Verdict: APPROVED WITH LOWS (the wording, not the ADR)

No High or Medium. Four Lows, four Infos. The status is still **Proposed** (line 5; line 6 says so too), and nothing in the changed text implies acceptance.

## Changed sentences against the SQL

| Line | Statement | Result |
|---|---|---|
| 6 | Order of claim and record check amended; status stays Proposed | Correct; incomplete, W-5 |
| 552 | Condition 5 withdrawn, record checked after the claim | Correct (`060:49-61`, then `80-101`) |
| 557 | Missing, wrong purpose or invalid: closed as `skipped`, returns `skip`, generation stays raised | Correct (`060:103-111`) |
| 559 | Contradicted §2.8.5.4, item 2; only the updated row is re-evaluated | Correct (line 735); precision, W-6 |
| 559 | No usable lease is visible; the caller gets no generation; redispatch stops | Correct: one transaction, `r := NULL`, sweep condition on line 591 |
| 559 | `mail_record_token` re-checks under the row lock before a send | Correct (`060:158-183`) |
| 561 | Closing cannot be undone; the database does not enforce the same-transaction rule | Correct (`030:48-54`; no foreign key on either link column in `020`). The rule itself is in §2.8.2 a (line 301) |
| 561 | Extending `expires_at` later does not reopen the event | Correct; `nexus_app` may update the column (`050:39`) and no guard stops it (`030:153-191`) |
| 580 | A business event fails condition 1 | Correct (`060:54`) |
| 883 | `mail_prepare` reads without a lock, then closes; this authorizes no send | Correct |
| 883 | The closure is correct because event and record are committed together | True for a missing record only: W-1 |
| 883 | `mail_record_token` also departs; that amendment is proposed, not decided | Correct (`060:158-193`; EVIDENCE §10.2, §13.4) |

## Findings

| ID | Severity | Line | Finding | Replacement text |
|---|---|---|---|---|
| W-1 | Low | 883 | Committing together shows that a *missing* record is not still to come. It does not show that an *invalid* record stays invalid; that rests on requirement 3 | Replace "and the closure is correct because the event and its record are committed together." with "and the closure is correct because a missing record cannot still be to come (the event and its record are committed together) and an invalid record does not become valid again (requirement 3; for an extended `invitations.expires_at`, see §2.8.4.3)." |
| W-2 | Low | 884 | B-2 is open in EVIDENCE §13.4 but not marked in the ADR. Line 884 says that the guards enforce monotonic validity; line 561 now describes a case where they do not | Append: " *(Open, 2026-12-16)* No guard stops `nexus_app` from extending `invitations.expires_at`, so an expired invitation can become valid again. Whether to name this as an exception or to add a guard is not decided (prototype EVIDENCE §13.4)." |
| W-3 | Low | 893 | Under the old condition 5, a missing record gave no claim and no closure. Closing now depends on the same-transaction rule, which is not among requirements 1-10 | Replace "With requirements 1–10 and the guards," with "With requirements 1–10, the same-transaction rule of §2.8.2 a (see §2.8.4.3) and the guards," |
| W-4 | Low | 445 | The function table closes the event only if the record is "no longer valid". A missing or wrong-purpose record falls under "Otherwise returns `skip`", with no closure. §2.8.4 governs (line 489), so the rule is clear, but the table is now wrong | Replace "If the event is eligible but its token record is no longer valid (consumed," with "If the claim succeeds but the linked token record is missing, has another purpose than the event, or is no longer valid (consumed," |
| W-5 | Info | 6 | The note names only the order, not the closure of an event without a record, which is new behaviour in the ADR | After "linked-record check in `mail_prepare`" insert ", and closure of an event without a valid record" |
| W-6 | Info | 559 | Re-evaluation happens only if the lock holder changed the row, and other tables are still read from the statement's old snapshot | Replace "PostgreSQL re-evaluates only the updated row after a lock wait" with "after waiting for a concurrent change of the event row, PostgreSQL re-evaluates the conditions with the new version of that row only, and still reads other tables from the statement's original snapshot" |
| W-7 | Info | 875 | The row still gives the single conditional `UPDATE`. That is right while the amendment is undecided, but a reader of the table alone misses the departure | Append to the cell: " The G2 prototype departs from this (requirement 2)." |
| W-8 | Info | 561 | B-4 also asked for a Phase 2 test of the same-transaction rule. I found none in TESTING or the roadmap | Append to "it is an obligation of the application": ", to be covered by a Phase 2 test" |

## Contradictions: caused by this change, or older

- **Caused by it:** W-3 and W-4. W-2 is an older gap that line 561 now exposes.
- **Older, not caused by it:** line 875 against the SQL (W-7); line 720 asks for an alert on a purpose mismatch and the SQL gives none (EVIDENCE §13.4); `skip` or `stale` after completion (lines 606 and 709, same place).
- **Consistent:** lines 327, 461, 571, 576, 586, 605, 634, 710, 728, 735, 873, 874 and 939.

## Scope

Within the owner's decision. Closing an event without a valid record is part of the implemented order and of the amendment proposed in EVIDENCE §11.4, 2. The same-transaction rule is not new (line 301). The `mail_record_token` departure is marked as not decided. W-2 marks a question as open and decides nothing.

## Earlier findings

| ID | Status |
|---|---|
| B-1 | **Resolved** on line 883, as a disclosed and undecided departure, not as the "two exceptions" first proposed. Line 875: W-7 |
| B-2 | Open, and visible in EVIDENCE §13.4 only. **Not visibly open in the ADR**: W-2 |
| B-3 | **Resolved** as proposed; the added reason is incomplete: W-1 |
| B-4 | **Resolved** for the obligation; the test is not planned: W-8 |
| B-5 | **Resolved.** The header names §2.8.6.4. EVIDENCE line 1479 still says Open, but §13 states that it overrides earlier sections and §13.1 records the decision |

Not checked: live PostgreSQL behaviour, and parts of the ADR unrelated to the mail functions.

## Confirmation of the final wording

Final file: `2553c63e198e09dab06e8330e26d41af46502ce2c1ec7616abac5bf789839dce`, equal to `final-file.sha256`. I applied W-1 to W-8 from this report to the reviewed version (`d4649686...`) with a script: the result is **identical** to the current file, so nothing else changed.

| Item | Status |
|---|---|
| W-1, W-3, W-4, W-5, W-7, W-8 | **Closed.** Applied exactly; they read correctly together and agree with the SQL |
| W-6 | **Closed.** Applied exactly; correct for READ COMMITTED: if the awaited transaction changed the row, the `WHERE` clause is checked again with that row's new version, and other tables keep the statement's snapshot |
| W-2 | **Applied exactly, but my text was imprecise: W-9.** The question is now visibly open in the ADR, so B-2 is too |

| ID | Severity | Line | Finding | Replacement text |
|---|---|---|---|---|
| W-9 | Low | 884 | Requirement 3 is about *token* validity, which also needs `token_expires_at` (`060:85-86`). That column changes only with a new send event (`030:169-180`) and equals `expires_at` at the send (line 299). So extending `expires_at` alone revives the token only if the two differ, which no constraint prevents. My text left this out | Replace "so an expired invitation can become valid again." with "so the token of an expired invitation can become valid again if its `token_expires_at` is still in the future. §2.8.2 a sets the two times equal at each send, but the database does not enforce it." |
| W-10 | Info | 893 | "Cross-row conditions are monotonic" has no qualifier, while requirement 3 now has an open point | Replace with "Cross-row conditions are monotonic, apart from the open point in requirement 3." |

**Final verdict: APPROVED WITH LOWS** (wording only). No High or Medium; W-9 is the only Low. The status is still Proposed. B-2 itself stays open for the owner.

**Last confirmation (W-9, W-10).** File hash `beaf1bf1a9eefd8692e75c4cf04bc49559cb8ff2eea7435a17bd18a8d32bc2b6`, equal to `final-file.sha256`. Applying my two replacements to the previous version (`2553c63e...`) gives exactly this file, so only those two sentences changed. Both read correctly in place and agree with the SQL. W-9 and W-10 are **closed**.
**Final verdict for the wording: APPROVED**, with no open finding on the text. ADR-005 is still Proposed; B-2 (name the exception, or add a guard) stays open for the owner.
