# Writeup

Matching uses the normalized street, city, and state as identity. ZIP, phone, and care offerings support a match. They do not create one. A same name in another city, or a similar name on a different street, stays a separate account. Findlay is included because it is linked from the homepage and is not in the directory.

When several CRM accounts share that address, the survivor is the only account with revenue or AR, otherwise the only Active Bellhaven account, otherwise the one whose phone matches the website. If none of those is unique, the review app asks for a choice. Kettering is that case and remains unresolved. Owosso is not: `001EGU7BMJ942ZTRE6` matches the website phone and administrator Gloria Lambert. The other Owosso account is Inactive and points at it with `duplicate_of_account`. Accounts with revenue or AR are not inactivated.

Parent moves follow the billing rule. Marietta `001A34WFSUYHCRBLFT` had revenue 51,250 and AR 3,800 under Cedar Trail, so its parent was not changed. The current account is `001F49761B31896CE5` under Bellhaven, and the old account’s `chow_current_account` is that id. Tiffin `001U6RW32TY0WSXZZB` had revenue 84,000 and AR 12,400. Its parent stayed Cedar Trail, and `chow_current_account` is `0018E9B38FC64A0A12`. Lima, Findlay, and Zanesville had a zero balance on one side, so those existing accounts were re-parented. Alliance, Coldwater, and Sandusky are Needs Review. Sandusky still has revenue 130,000, AR 5,200, and its Bellhaven parent. Millstone at the same address was not linked.

Ashtabula `001NXP9X46CWEPSLSV` still has billing street PO Box 517. The website street was not written. The proposal was rejected because a physical address does not prove the billing PO Box is wrong.

The confirmed batch was 25 approvals, applied through the ledger. Each one was marked applied only after a live GET matched. A second read showed 127 accounts: the original 121, four new facilities, and two CHOW current accounts. New Carlisle Ohio, Union Square at 240 Market St, and Amberly Manor in Colorado Springs were not changed. The only open proposal is Kettering.

The pipeline only reads. Each approval re-reads the account and refuses the write if the evidence changed. A CHOW create that lands and whose link fails is reused on retry. A later pipeline run does not reopen a rejected item unless the evidence changed, and it does not treat a completed CHOW successor as a duplicate.

AI tools wrote and reviewed this implementation. I checked the live website count, the paged CRM read, the proposal list, and the GET results after the confirmed writes. Tests cover the financial branches, a failed create, a partial CHOW, and a completed CHOW that must not be proposed again. They do not replace the live read-back.

Not done: the two-minute recording, publishing this repository to public GitHub, and any Kettering decision. I would not move contacts until the ownership queue is accepted, and I would add a server-side idempotency key so a lost POST does not depend on searching by note.
