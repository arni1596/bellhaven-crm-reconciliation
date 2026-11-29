# Bellhaven CRM reconciliation

Bellhaven’s public site listed 35 communities. The CRM sandbox had 121 accounts, and several of those communities pointed at the wrong owner, the wrong name, or no account at all. Sales ownership, contracting, and reporting follow the account parent, so a wrong parent sends the relationship to the wrong company.

This project reads the website and the CRM, proposes one explainable change at a time, and writes only after a person approves it. Every approval is re-read from the API before it is marked done.

Verified sandbox result: 25 approved operations, one rejected proposal, and one proposal left unresolved. The CRM now has 127 accounts. That is the original 121, four facilities that had no account, and two current accounts created for a change of ownership. No revenue change was measured. The parent and duplicate fixes are there so the next owner report is pointed at the right account.

| What happened | Count | What it means |
|---|---:|---|
| Field correction | 8 | Same account. Name or ZIP changed. Parent and balances stayed. |
| Parent correction | 3 | Same account moved to Bellhaven because revenue or AR was zero. Lima still has revenue 47,000. Findlay still has 22,000. |
| New account | 4 | Batavia, Union Square, Carlisle PA, and Amberly Manor in Hudson. Lookalike accounts in other cities were not reused. |
| Duplicate inactivation | 5 | The extra account is Inactive and points at the survivor. The survivor was not rewritten. |
| Change of ownership | 2 | Marietta and Tiffin kept the billed Cedar Trail account. A new Bellhaven account is linked with `chow_current_account`. |
| Needs Review | 3 | Alliance, Coldwater, and Sandusky are not on the site. Sandusky still has revenue 130,000 and AR 5,200. |
| Rejected | 1 | Ashtabula’s PO Box was not replaced with the website’s physical street. |
| Unresolved | 1 | Kettering has three accounts at one address and no evidence that picks a survivor. |

The safeguard that matters: when both lifetime revenue and outstanding AR are above zero, the billed account’s parent does not change. A repeat run does not inactivate the new Bellhaven account created by that rule. Kettering stays open. The details are in `WRITEUP.md`, and the repeat-run defect is in `INCIDENT.md`.

## Setup

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Put `CLIPBOARD_CRM_TOKEN` in `.env` or the environment. Do not commit it. `.env`, `data/*.db`, and `data/*.json` are gitignored.

Windows PowerShell, without printing the token:

```powershell
$secure = Read-Host "CRM token" -AsSecureString
$bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try { $env:CLIPBOARD_CRM_TOKEN = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr) }
finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
```

## Run

```bash
python -m bellhaven preflight
python -m bellhaven pipeline
python -m streamlit run bellhaven/app.py --server.port 8765 --server.address 127.0.0.1
```

`pipeline` only reads. Approve and Reject are in the app. A second pipeline run keeps a rejected item rejected unless the evidence changed. It also leaves a verified approval in place, and it does not inactivate the current account created by a completed CHOW.

The confirmed sandbox batch is recorded in `WRITEUP.md`. Kettering remains pending on purpose. See `exceptions/kettering.md`. The daily job is `schedule/daily.cron`. It runs `pipeline` only.

## Limitations

The review ledger has no Hold status. A human hold stays pending, with the reason written beside the proposal. Phone and administrator differences are shown as evidence and are not patched. A lost POST is recovered by searching for the proposal note. The API does not provide a separate idempotency key. Tests use an in-memory CRM. The live read-back is the check that matters after an approval.

This environment was verified with Python 3.12, requests 2.34.2, beautifulsoup4 4.15.0, pytest 9.2.0, and streamlit 1.67.0. `requirements.txt` allows newer compatible releases. Tests use an in-memory CRM. Live calls need `CLIPBOARD_CRM_TOKEN`. Without it, `preflight` and `pipeline` cannot read the sandbox. The app can still open a saved queue.

## Tests

```bash
pytest
python -m bellhaven report
```

`report` only downloads accounts and reads the local ledger. It writes `data/reporting.sqlite`, which is gitignored, and prints the queries in `queries/`. That file is a point-in-time extract, not a live warehouse. Balance checks use `data/crm_snapshot.json` from before the confirmed writes. Without that file, CHOW balance checks print NOT VERIFIED. `queries/ledger.sql` still reads only the decision database. The reports do not calculate savings or revenue impact. Blank parent ids on non-Bellhaven accounts are listed so they are visible. They were not part of the approved Bellhaven batch.

## Two-minute recording

The approvals and the Ashtabula rejection are already done. Do not click Approve, and do not talk as if the write is happening now.

The take-home asks for a short demo, and the interview is a 30-minute walkthrough with a small code change. If a reviewer wants to see the Approve button itself, say that the live batch was already confirmed and verified, and show the stored result. Do not create a new live write for the camera. Fixture mode will not send an approval either.

1. Start with the problem. “Thirty-five communities were on the site. The CRM had the wrong owner, the wrong name, or no account. I did not write anything until the evidence was confirmed.”
2. Status Applied. Open “Correct Bellhaven Rehabilitation & Nursing of Grove City.” “Same building, same phone. The only change was the name, and the read-back matched.”
3. Status Rejected. Open “Update street for Bellhaven of Ashtabula.” “The site shows a street. The bill-to address is a PO Box. I left the PO Box.”
4. Status Applied. Open “CHOW Bellhaven of Marietta.” “Both balances were above zero, so the old Cedar Trail account kept its parent and its money. The new Bellhaven account is the current one, linked from the old record.”
5. Status Pending. Open Kettering. Do not choose a survivor. “Three records, one address, no phone or administrator match. I did not guess.”
6. Close with the count. “Twenty-five verified writes, one rejection, one hold. The CRM went from 121 accounts to 127, and the two extra current accounts are the ownership successors, not duplicates.”

## CHOW

If an account must change parent and both `lifetime_revenue` and `outstanding_ar` are above zero, the old account is not re-parented. A new Bellhaven account is created and `chow_current_account` on the old account is set to the new id. Otherwise the existing account is re-parented. A failed create is not posted again if the new account can already be found.
