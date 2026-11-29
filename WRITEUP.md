# Writeup

## Problem

Bellhaven’s site and its CRM did not describe the same facilities. A wrong parent sends outreach, contracting, and reporting to the wrong company. A wrong merge can also hide a billed account.

## Solution

I match a public facility to CRM accounts on the normalized street, city, and state. ZIP, phone, and the administrator can support a match. They do not create one. The pipeline only reads. A person approves one proposal at a time, and the app re-reads the account before it marks the proposal applied.

## Implementation

The website scrape includes the directory and Findlay, which is linked from the homepage and is not in the directory. Proposals cover a missing account, a name or ZIP correction, a parent move, a duplicate, a change of ownership, or a Needs Review flag. The review app is the only place that writes. The ledger keeps the approval, the rejection, and the verified response. `schedule/daily.cron` runs the read-only pipeline. It is not installed on a server. The SQL reports read a point-in-time extract, not the decision ledger alone.

## Results

These numbers were checked again with a read-only download and the ledger. No new CRM write was sent for that check.

The site has 35 facilities. The CRM had 121 accounts and now has 127. I approved 25 operations: 8 field corrections, 3 parent corrections, 4 new accounts, 5 duplicate inactivations, 2 changes of ownership, and 3 Needs Review flags. I rejected the Ashtabula street change. Kettering is still unresolved.

Grove City `001TZCSTBZFM6K5BGN` now uses the website name. Its parent is still Bellhaven, and its revenue and AR are still zero. Ashtabula `001NXP9X46CWEPSLSV` still has billing street PO Box 517. Marietta `001A34WFSUYHCRBLFT` still has revenue 51,250, AR 3,800, and the Cedar Trail parent. Its current account is `001F49761B31896CE5` under Bellhaven. Tiffin `001U6RW32TY0WSXZZB` still has revenue 84,000, AR 12,400, and the Cedar Trail parent. Its current account is `0018E9B38FC64A0A12`.

I am not claiming revenue saved or time saved. The parent and duplicate fixes point the next owner report at the right account.

## Quality

Both balances have to be above zero before an account is treated as a billed history that must not be re-parented. A completed CHOW successor is not proposed as a duplicate of itself. That mistake appeared on a rerun, was not sent, and is covered by a test. `pytest` currently passes 24 tests. The tests use an in-memory CRM. The live GET is the check that matters after an approval.

## AI

AI tools wrote and reviewed most of this implementation. I did not treat the first queue as correct. I compared the website count, the paged CRM read, and the proposal list. After the confirmed writes I checked the GET results, including the two billed accounts and the Ashtabula PO Box. The rerun that tried to inactivate the new Marietta and Tiffin accounts was an AI-built mistake. I stopped it, kept those proposals superseded, and added a regression test. The tests do not replace that read-back.

## Limitations

Kettering has three active accounts at one address and no phone, administrator, or balance that picks a survivor. I did not guess. The SQL balance proof depends on the local pre-change file. Without that file the report says NOT VERIFIED. The daily command has not been watched on a real scheduler. A lost POST is found by searching for the proposal note because the API has no separate idempotency key. I would not move contacts until someone accepts the ownership queue.

## Next

1. Get a human decision for Kettering before any of those three accounts is inactivated.
2. Ask the API owner for an idempotency key so a lost POST does not depend on the note search.
3. Install the read-only cron only after the token is stored outside the repo.
4. Leave non-Bellhaven accounts with a blank parent visible in the ownership query. Do not “fix” them just because the parent is empty.

## Time

Focused work time was approximately 3.6 hours, excluding unattended AI processing time. That covers reviewing the CRM discrepancies, validating the proposed changes, testing the outcomes, and preparing the submission.
