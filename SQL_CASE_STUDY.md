# SQL case study

These results came from `python -m bellhaven report` on the read-only extract. The pre-change file had 121 accounts. The later download had 127. No CRM write was made for this report.

## Case 1 — Marietta CHOW

Business question: did the billed Marietta account keep its parent, revenue, and AR after the current Bellhaven account was created?

`queries/chow_integrity.sql` joins the later historical row to its successor and to the saved pre-change row.

Verified output for `001A34WFSUYHCRBLFT`:

| Check | Result |
|---|---|
| Successor | `001F49761B31896CE5` |
| Not its own successor | PASS |
| Successor exists | PASS |
| Successor parent is Bellhaven | PASS |
| Successor is not a duplicate | PASS |
| Parent retained | PASS |
| Revenue 51,250 unchanged | PASS |
| AR 3,800 unchanged | PASS |

Tiffin `001U6RW32TY0WSXZZB` had the same seven passes, with revenue 84,000 and AR 12,400, successor `0018E9B38FC64A0A12`.

Decision this supports: the two CHOW writes preserved the billed accounts. They are not duplicates.

Limitation: the comparison is only as good as the local pre-change file. If that file is absent, the query returns NOT VERIFIED instead of PASS.

## Case 2 — Kettering ambiguity

Business question: which addresses have more than one account, and which of those are safe to ignore?

`queries/duplicate_risks.sql` counts accounts with `COUNT(*) OVER (PARTITION BY location_key)` and keeps locations with `HAVING COUNT(DISTINCT account_id) > 1`. It then labels each row. A CHOW pair is `valid_chow_pair`. An inactive row with `duplicate_of_account` is `recorded_duplicate`. Three active rows with neither link are `active_ambiguous`.

Verified Kettering output, all `active_ambiguous`, three accounts at `3313 wilmington pike|kettering|oh`:

- `001WR41PYNWXCAE2X4` Kettering Care Centre
- `0016KTS1UAWBRXS09J` Kettering Nursing & Rehabilitation
- `001B7XZAA3AFALS9GP` Kettering Senior Campus

The same query labels Marietta and Tiffin as `valid_chow_pair`, and Owosso’s inactive row as `recorded_duplicate`.

Decision this supports: Kettering stays unresolved. Sharing an address is not a reason to pick a survivor.

Limitation: the location key is the normalized street, city, and state. It does not know which of the three legal entities, if any, bought the building.

## Case 3 — Reconciliation completeness

Business question: do the approved decisions agree with the account extract, and what is still open?

`queries/reconciliation.sql` counts distinct applied proposals by `operation_class`. It left-joins each created or CHOW account id to the later extract. A third statement lists Needs Review accounts, rejected proposals, and pending proposals.

Verified counts: 8 field corrections, 2 parent corrections, 1 parent-and-name correction, 4 creates, 5 duplicate inactivations, 2 CHOW operations, and 3 Needs Review flags. That is 25 applied proposals. Rejected: 1. Pending: 1, Kettering. The created-account discrepancy query returned no rows, so every created id was in the later download.

`queries/executive_summary.sql` repeats the same counts in one table: 121 before, 127 after, 2 CHOW balance checks preserved, 0 not verified, 1 ambiguous active location.

Decision this supports: the batch is complete except Kettering, and the account count grew by the four new facilities plus the two CHOW successors.

Limitation: this checks the extract against the ledger. It does not re-open the website, and it does not treat the 19 other accounts with a blank parent as Bellhaven errors. Those rows are in `queries/ownership_quality.sql` because the parent id is empty, including one of the Kettering accounts.
