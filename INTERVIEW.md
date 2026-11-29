# Interview guide

This describes the code and the live sandbox after the confirmed batch. The recording is `demo/bellhaven-review.mp4`. It is a labeled database copy plus a read-only download, not footage of the original clicks. The public repository is https://github.com/arni1596/bellhaven-crm-reconciliation.

## Rehearsal

These minutes are a way to practice. Clipboard may not follow them.

0–3. Introduction and the business problem. A wrong parent sends the relationship to the wrong company. I did not write until a person confirmed the evidence.

3–8. Data flow. `scrape.py` reads the site. `crm.py` reads accounts. `match.py` and `proposals.py` build one proposal per discrepancy. `app.py` is the only writer. `store.py` remembers the decision. `schedule/daily.cron` only runs the reader. `reporting.py` builds a local extract for the SQL.

8–13. Matching and approval. The identity is the normalized street, city, and state. A duplicate is inactivated only when a survivor is unique and has no reason to keep a second billed account. Approve does nothing until the confirmation box is checked, then it re-reads the account.

13–18. Three decisions. Marietta and Tiffin kept the Cedar Trail account because both balances were above zero. Ashtabula’s PO Box stayed because the website street does not prove the billing address is wrong. Kettering has three accounts and no survivor.

18–22. SQL, tests, and the rerun. `queries/chow_integrity.sql` joins the later account to the pre-change extract. `queries/duplicate_risks.sql` does not call every shared address a duplicate. The rerun defect is in `INCIDENT.md`. AI wrote the first version. The live GET and the regression test are what caught it.

22–27. A small edit from the three exercises at the bottom of this file. Run the named test. If it fails, revert the edit and say what you were trying to protect.

27–30. Questions. Answer from the ledger and the read-back. Do not add a savings number.

### Ninety seconds, in my own words

Bellhaven published 35 communities. The CRM had 121 accounts, and some of those communities had the wrong name, the wrong owner, or no account. I treated the normalized street, city, and state as the identity. I did not write from the pipeline. I approved 25 changes after checking them, rejected Ashtabula because a street must not replace a billing PO Box, and left Kettering open because three accounts share the address and nothing picks a survivor. Marietta and Tiffin kept their billed accounts under Cedar Trail. The CRM now has 127 accounts. Two of the new ones are the current Bellhaven accounts, not duplicates. I would rather show the read-back than claim a revenue impact.

### Ten questions worth expecting

1. Why is the address the identity instead of the name? Names repeat across cities. The Kettering names are different and the address is the same, which is why a name match would have been the wrong tool.
2. Why not inner-join parents? A missing parent would disappear. `ownership_quality.sql` keeps it.
3. Why not merge Kettering? `choose_survivor` returns nothing. The SQL class is `active_ambiguous`.
4. Why is Marietta not a parent update? Both revenue and AR are above zero. `requires_chow` is that rule.
5. How do you know the money survived? The later GET matches the pre-change file: 51,250 and 3,800, parent unchanged, successor linked.
6. What if the pre-change file is missing? The SQL says NOT VERIFIED. It does not say PASS.
7. What did the rerun get wrong? It proposed the new Marietta account as a duplicate of the old one. That proposal is superseded and was not sent.
8. What does the cron do? It runs `pipeline`, which only reads. It cannot approve.
9. What did you personally check after the AI output? The facility count, the proposal list, the GET after each confirmed write, and the rerun that tried to inactivate the successors.
10. What is still open? Kettering. The cron is not installed on a server. The public repository is https://github.com/arni1596/bellhaven-crm-reconciliation.

### If a live edit fails

Stop. Do not click Approve. Run `pytest` on the test named in the exercise. If the failure is yours, `git diff` the function and put the old lines back. Say which account you were protecting. The sandbox batch is already verified, so a failed local edit does not require a CRM change.

## Three-minute explanation

Bellhaven publishes 35 communities. Thirty-four are in the directory and Findlay is only linked from the homepage. The CRM started with 121 accounts. I match a facility to accounts that share the normalized street, city, and state. Phone and administrator can support a match. They do not create one.

The pipeline only reads. The review app writes one approved proposal at a time, re-reads the account first, and marks it applied only after a GET matches. I approved 25 operations. I rejected the Ashtabula street change. Kettering is still pending because three accounts share the address and none matches the website phone or administrator.

The sandbox now has 127 accounts. Four are new facilities. Two are the current Marietta and Tiffin accounts created under Bellhaven. The old billed accounts stayed under Cedar Trail.

## How matching works

`bellhaven/match.py` builds an address key with `address_key`. Street suffixes and directions are normalized in `bellhaven/normalize.py`, including `pk` to `pike`, which is why the three Kettering streets cluster. A PO Box is not an exact street match. It is considered only when the name, city, state, and ZIP agree. If the phone also agrees, `same_people_po_box` proposes a street update. That is the Ashtabula proposal, and it was rejected.

Accounts under Bellhaven with a street and no website match become stale proposals. `build_proposals` skips that proposal once status is already Needs Review.

## Why Ashtabula was rejected

`001NXP9X46CWEPSLSV` already matches the website on name, city, ZIP 44004, phone (260) 440-4975, and administrator Ned Green. The CRM billing street is PO Box 517. The website street is 3156 W Prospect Rd. The API has only `billing_street`, so approving the proposal would replace the billing address. The proposal remains `rejected`. A repeat run keeps that rejection while the fingerprint is unchanged.

## Why Kettering was held

`001WR41PYNWXCAE2X4`, `0016KTS1UAWBRXS09J`, and `001B7XZAA3AFALS9GP` share 3313 Wilmington Pike. All have revenue 0 and AR 0. None is under Bellhaven. None has phone (231) 269-5449 or administrator Priya Ashby. `choose_survivor` returns no survivor, so the proposal is `manual_cluster`. The ledger has no Hold status. The row stays `pending`, and `exceptions/kettering.md` records why it was not rejected. Approving it requires a selected survivor. I did not select one.

## Why Marietta and Tiffin are CHOW

`requires_chow` is true only when both lifetime revenue and outstanding AR are greater than zero. Unreadable money is also treated as CHOW by that function, and `ownership_branch` turns negative or unreadable money into `hold`, so those accounts are not moved.

Marietta `001A34WFSUYHCRBLFT` has revenue 51,250 and AR 3,800. Tiffin `001U6RW32TY0WSXZZB` has revenue 84,000 and AR 12,400. Both parents are still Cedar Trail `001FWSQ30SFW6S7604`. The current accounts are `001F49761B31896CE5` and `0018E9B38FC64A0A12` under Bellhaven `0015QAPLGS3FVYEEEM`. The old rows store those ids in `chow_current_account`. Their names, addresses, revenue, and AR were not edited.

Lima had revenue 47,000 and AR 0, so the same account was re-parented. That is the direct path, not CHOW.

## How the ledger prevents unsafe reruns

`sync_proposals` keeps a rejected row rejected when the fingerprint matches. If the underlying action changes, the row becomes `needs_reconsideration` instead of being applied. `claim` allows a write only from `pending`, `failed`, or `needs_reconsideration`.

After a verified write, the basis changes, so a naive rerun used to emit the same proposal with a new fingerprint. The generator now omits a duplicate that is already Inactive and pointed at its survivor, a stale account already in Needs Review, and a CHOW pair whose historical account already has `chow_current_account`. If a finished row was moved to `needs_reconsideration` and the generator then stops emitting it, `_completed_disposition` restores `applied` or `rejected`. The two bad Marietta and Tiffin duplicate proposals were superseded. They were never sent.

## Partial API failure

`_create_once` logs the created id. If the POST errors after the account exists, it searches by name, address, ZIP, parent, and the proposal key in the note or `created_by_candidate`. `_chow` then PATCHes only `chow_current_account`. If that PATCH fails, the error tells the next approval to reuse the created id. `test_chow_apply_preserves_history_and_retry_does_not_create_again` fails the link once, asserts the old parent and balances are unchanged, retries, and asserts `creates` is still 1. A lost POST that never stored an account is not retried inside the same call. The next approval can create it. That is `test_create_searches_before_posting_a_second_account`.

## Three challenges

1. “Marietta is already named Bellhaven. Why not change its parent?” Both balances are above zero. The SOP keeps the billed account on Cedar Trail and creates the current account separately. I can show the old parent, the revenue, the AR, and the link id.

2. “You inactivated a Bellhaven Owosso account that had an admissions contact.” Both accounts are the same normalized address. The survivor matches the website phone and Gloria Lambert. The loser had no revenue or AR. The contact remains on the inactive account. I did not delete it, and I did not change the survivor.

3. “Willow Creek used to be Sunny Acres, and the phone does not match. Why rename it?” It is the only account at 8060 Willow Creek Lane and it was already under Bellhaven. The address is the identity rule. The missing phone and contact are why that approval was medium confidence. It was in the batch I confirmed, and the GET shows the new name with the same parent and zero balances.

## SQL reports

I do not have a verified prior job as a SQL developer. These queries belong to this project. One realistic change, if asked: in `queries/duplicate_risks.sql`, wrap the shared-location select so it returns only `pair_class = 'active_ambiguous'`. Kettering should remain and Marietta should disappear from that result. Revert it afterward. The checked-in query keeps every class because a CHOW pair and a duplicate are different decisions. Run `python -m bellhaven report`. It performs a read-only account download, reads the local ledger and the pre-change snapshot, and writes the gitignored file `data/reporting.sqlite`. The decision database alone does not contain the CRM.

`queries/executive_summary.sql` is the 30-second table: 121 accounts before, 127 after, 25 approved operations, one rejection, one unresolved proposal, and two CHOW pairs whose parent, revenue, and AR still match the pre-change file. `queries/chow_integrity.sql` is the join that produces the Marietta and Tiffin PASS rows. `queries/duplicate_risks.sql` uses a window count by normalized address and does not call Kettering a duplicate. `queries/ownership_quality.sql` uses a left join so a missing parent still appears. `queries/reconciliation.sql` counts proposals, not HTTP calls, and left-joins created ids to prove they exist.

Five questions:

1. Why left join instead of inner join? In `ownership_quality.sql`, an inner join to the parent would drop accounts whose parent id is blank or unknown. The left join keeps them and the `CASE` labels them `missing_parent` or `invalid_parent_reference`.

2. How does the duplicate query find shared locations? `duplicate_risks.sql` computes `COUNT(*) OVER (PARTITION BY location_key)` and then keeps keys with `HAVING COUNT(DISTINCT account_id) > 1`. The location key is the normalized street, city, and state built when the extract is loaded.

3. Why not merge every same-address pair? The same query labels a CHOW link `valid_chow_pair`, an inactive pointer `recorded_duplicate`, and Kettering’s three active rows `active_ambiguous`. Same address is not enough to choose a survivor.

4. How do you prove CHOW preserved the balances? `chow_integrity.sql` joins the later historical account to `snapshot = 'before'` and to the successor. Marietta stayed at revenue 51,250 and AR 3,800 under Cedar Trail, and the successor `001F49761B31896CE5` is under Bellhaven and is not a duplicate. If the before row is missing, the result is NOT VERIFIED.

5. What happens if the data is missing or stale? The extract is one point in time. A missing pre-change file makes the balance columns NOT VERIFIED. A created id that is absent from the later download shows up in the reconciliation discrepancy query. The report does not refresh itself and does not write to the CRM.

Five-minute exercise, only if asked: in `queries/ownership_quality.sql`, add `AND f.name LIKE 'Bellhaven %'` to the missing-parent query. Re-run `python -m bellhaven report`. Say what disappeared: non-Bellhaven accounts with a blank parent. Also say what that filter would hide inside Kettering: `0016KTS1UAWBRXS09J` does not start with Bellhaven, so the narrower query would no longer show that one of the three unresolved accounts has no parent. Revert the filter afterward. The checked-in query is the wider one on purpose.

The posted technical walkthrough is 30 minutes: demo, explain a decision, and make a small change. These three are the changes to practice. The first one is already in the code. The other two are not, so make them only if asked, then revert them if you do not want them in the submission.

1. Refuse a self-duplicate. `bellhaven/apply.py`, `_duplicate`, after `_resolve_survivor`. If `survivor["account_id"] == loser_id`, raise `ApplyError` and do not PATCH. That stops the CHOW successor from being inactivated as a duplicate of itself. The test is `test_apply_refuses_to_inactivate_the_chow_successor`. It expects no patches and the current account still Active. To reverse it, delete that `if` and the test.

2. Keep a name correction from changing the parent. In `bellhaven/proposals.py`, `_changes_for_survivor`, the function adds `parent_id` only when the survivor’s parent is not Bellhaven. If asked to separate those writes, remove the `parent_id` assignment from this function and leave parent changes to the direct-reparent branch in `_cluster`. Run `pytest`. `test_zero_ar_reparents_directly_even_with_revenue` must still find `parent_id` on the Lima patch, because that path sets it in `_cluster`. To reverse, restore the assignment.

3. Do not propose a PO Box overwrite. In `bellhaven/proposals.py`, `_street_correction` currently builds an executable `billing_street` patch. Set `executable=False` and `action={"type": "none"}`. Change `test_po_box_with_matching_phone_proposes_street_update` to expect that. Say out loud that Ashtabula was rejected by a person, and this edit would stop the button from sending it. To reverse, restore the patch and the old assertion.
