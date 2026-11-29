# Repeat-run defect: a CHOW successor was proposed as a duplicate

After the confirmed Marietta and Tiffin writes, a read-only pipeline run proposed two new actions:

- `duplicate:001F49761B31896CE5`, loser the new Bellhaven of Marietta account, target `successor_of` `001A34WFSUYHCRBLFT`
- `duplicate:0018E9B38FC64A0A12`, the same pattern for Tiffin

## Why the match was wrong

`choose_survivor` prefers the only account with revenue or AR. For Marietta that is the historical Cedar Trail account, `001A34WFSUYHCRBLFT`, because it has revenue 51,250 and AR 3,800. The new Bellhaven account has neither, so the generator treated it as the loser.

The duplicate target was `{"successor_of": "<historical id>"}`. At apply time, `_resolve_survivor` follows `chow_current_account` and gets the new account back. The proposed PATCH would have set that current account Inactive and `duplicate_of_account` to its own id.

## Business risk

Approving it would have removed the current Bellhaven facility from active sales use and left only the historical billed account. The billed parent, revenue, and AR would still have been on Cedar Trail. Bellhaven would have had no active account for that community.

Those two proposals were not approved. They are `superseded`.

## The defect

`_cluster` in `bellhaven/proposals.py` always emitted a duplicate for every non-survivor at the address. It did not recognize that the other account was the one already stored in `chow_current_account`. The same gap re-opened finished duplicate and Needs Review rows, because their basis changed after the write and the generator still emitted them.

## The fix

In `_cluster`, a completed CHOW does not call `_chow` again, and the linked account is skipped in the loser loop. An Inactive account that already points at the survivor is not proposed again. A stale account already in Needs Review is not proposed again.

`_duplicate` in `bellhaven/apply.py` now refuses the write if the resolved survivor id is the loser id. That is the last line of defense if an old proposal is ever submitted.

`sync_proposals` restores `applied` or `rejected` when a finished row is no longer proposed, instead of leaving it open.

## Tests

- `test_completed_chow_does_not_duplicate_the_current_account` asserts the generator returns no CHOW and no duplicate once the link exists.
- `test_apply_refuses_to_inactivate_the_chow_successor` asserts the apply path raises and sends no PATCH.
- `test_finished_duplicate_and_review_flag_are_not_proposed_again`
- `test_completed_work_returns_to_applied_when_it_is_no_longer_proposed`

## What the rerun showed

The read-only pipeline after the fix reported one open proposal, Kettering. Account count stayed 127. The Marietta and Tiffin current accounts were still Active under Bellhaven, with empty `duplicate_of_account`. The historical accounts still held their Cedar Trail parent, balances, and CHOW links. No live write was sent for this fix.
