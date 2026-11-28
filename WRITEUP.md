# Writeup

Matching uses the normalized street, city, and state as identity. ZIP, phone, and care offerings support a match. They do not create one. A same name in another city, or a similar name on a different street, stays a separate account. Findlay is included because it is linked from the homepage and is not in the directory.

When several CRM accounts share that address, the survivor is the only account with revenue or AR, otherwise the only Active Bellhaven account, otherwise the one whose phone matches the website. If none of those is unique, the review app asks for a choice. Kettering is that case. Owosso is not: one phone matches the website. The loser gets `duplicate_of_account` and status Inactive. Accounts with revenue or AR are not inactivated.

Parent moves follow the billing rule. Marietta and Tiffin have revenue and outstanding AR, so they are CHOW creates plus a link. Lima, Findlay, and Zanesville have a zero balance on one side, so they are direct `parent_id` updates. Alliance, Coldwater, and Sandusky are not on the website. They are flagged Needs Review. Sandusky keeps its parent because it has revenue and AR, and a Millstone account shares the address.

The pipeline only reads. Each approval re-reads the account, refuses the write if the evidence changed, and marks the change applied only after a GET matches. A CHOW create that lands and whose link fails is reused on retry.

AI tools wrote and reviewed this implementation. I checked the live website count, the paged CRM read, and the proposal list against account ids and balances. Tests cover the financial branches and a failed create. They do not replace the live read-back after each approval.

Not done yet: the approved writes themselves, the end-state check after those writes, and the two-minute recording. Next I would add contact updates only after the ownership queue is verified, and a server-side idempotency key so a lost POST cannot depend on searching by note.
