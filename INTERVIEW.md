# Interview guide

This describes the code and the live sandbox after the confirmed batch. It does not describe a recording or a public GitHub publish, because those have not happened.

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

## Three code exercises

Do these on a scratch branch. Revert them afterward if you want the submitted behavior unchanged.

1. Make a matched PO Box proposal impossible to approve. In `bellhaven/proposals.py`, find `_street_correction`. It builds an executable patch of `billing_street`. Set `executable=False` and change the action to `{"type": "none"}`. Update `test_po_box_with_matching_phone_proposes_street_update` so it expects `executable is False` and `action["type"] == "none"`. The current behavior is intentional: the app proposes the change and a person rejects it, which is what happened to Ashtabula.

2. Add a regression test that a completed CHOW is not proposed again. The implementation is already in `_cluster`: if `chow_current_account` is set, `_chow` is not appended, and the linked account is skipped in the loser loop. The test is `test_completed_chow_does_not_duplicate_the_current_account`. Read that test and say which account would have been inactivated by the bad proposal: the current Bellhaven account, not the billed Cedar Trail account.

3. Restore a finished rejection after a false reconsideration. In `bellhaven/store.py`, `_completed_disposition` reads the latest `apply` or `reject` decision. `test_rejected_work_stays_rejected_when_it_is_no_longer_proposed` syncs a changed fingerprint, checks `needs_reconsideration`, then syncs an empty run and checks `rejected`. If you are asked to change it, keep `claim` from accepting `rejected` and `applied`. It does not include those statuses today.
