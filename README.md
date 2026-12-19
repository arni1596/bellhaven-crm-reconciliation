# Bellhaven CRM reconciliation

Bellhaven’s website and CRM disagreed about who owned 35 facilities. A wrong parent sends sales outreach, contracting, and reporting to the wrong company. I approved 25 CRM operations only after each proposal was checked. Two billed accounts, Marietta and Tiffin, kept their historical revenue, AR, and Cedar Trail parent. Ashtabula’s billing PO Box was rejected. Kettering is still unresolved: three accounts share one address, and nothing identifies a survivor.

Public repository: https://github.com/arni1596/bellhaven-crm-reconciliation

## Review in 60 seconds

**Problem.** Facility ownership differed across sources, so a mechanical update could move an account with billing history to the wrong parent.

**Guardrail.** Preserve billed revenue, balances and historical ownership. Use a linked successor when evidence supports an ownership change. Leave ambiguous matches pending for human review.

**Result.** The existing case study records 25 approved operations and documents the preserved histories, rejected address change and unresolved duplicate. See the verified results below and the [rerun incident](INCIDENT.md).

**Try it offline.** With the repository dependencies installed, run `python -m bellhaven.demo`. Fictional records exercise the existing review pipeline using a disposable SQLite ledger. It returns an ownership-change recommendation without visiting the website, reading CRM credentials or writing to CRM.


## For a reviewer

- [Writeup](WRITEUP.md) — problem, results, AI review, and 3.6 hours of focused work
- [SQL case study](SQL_CASE_STUDY.md) — Marietta, Kettering, and reconciliation completeness
- [Incident](INCIDENT.md) — the rerun that tried to inactivate the new CHOW accounts
- [Interview notes](INTERVIEW.md) — how to walk through the code
- [Recording](demo/bellhaven-review.mp4) — 59 seconds, with the timestamp map in [VIDEO_QA.md](VIDEO_QA.md)
- [Kettering hold](exceptions/kettering.md)

## Verified results

A later read-only download had 127 accounts: the original 121, four new facilities, and two change-of-ownership successors. No revenue impact was calculated.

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

## My approach and AI-assisted workflow

I reviewed and accepted these rules, and I did not approve a proposal that broke them:

- The facility identity is the normalized street, city, and state. Phone, ZIP, and a similar name can support a match. They do not create one.
- An account with both lifetime revenue and outstanding AR above zero keeps its parent. The current Bellhaven account is a new linked record.
- A shared address is not a duplicate unless one survivor is uniquely supported. Otherwise the proposal stays pending.

AI tools wrote most of the Python, the review app, the tests, and the SQL. I compared the proposal queue with the website count, the paged CRM read, and the account evidence. I approved the 25 operations, rejected the Ashtabula street change, and left Kettering pending. Those decisions are in [WRITEUP.md](WRITEUP.md) and [exceptions/kettering.md](exceptions/kettering.md).

Each approval was marked applied only after a live GET matched. A later read-only download confirmed the account count, the Grove City name, the Ashtabula PO Box, and the Marietta and Tiffin balances and successor links. A repeat run then proposed inactivating those two successors. I did not send those proposals. They remain superseded. [INCIDENT.md](INCIDENT.md) records the defect, and a regression test now refuses a self-duplicate. The 24 automated tests use an in-memory CRM. They do not replace that read-back.

This repository does not document a prior Salesforce job. The 3.6 hours in the writeup are focused review, validation, testing, and submission work, excluding unattended AI processing.

## How the solution works

```mermaid
flowchart LR
  site[Public website] --> match[Address match]
  crm[CRM read] --> match
  match --> queue[One proposal at a time]
  queue --> person[Person approves or rejects]
  person --> writer[app.py is the only writer]
  writer --> check[GET must match before applied]
```

`bellhaven/scrape.py` reads the public site, including Findlay, which is linked from the homepage and is not in the directory. `bellhaven/crm.py` reads the sandbox. `bellhaven/match.py` and `bellhaven/proposals.py` build one explainable proposal at a time. `python -m bellhaven pipeline` only reads. `bellhaven/app.py` is the only writer. `bellhaven/store.py` keeps the approval, the rejection, and the verified response. `schedule/daily.cron` would run the reader only. It is not installed on a server.

The SQL in `queries/` runs against a gitignored point-in-time extract, not against the decision ledger alone. The decision ledger does not contain the full CRM. `bellhaven/coverage.py` counts facilities, matches, protected accounts, duplicates, contact reviews, approvals, rejections, and open items. It does not calculate a completion percentage.

Marietta, before and after the confirmed change of ownership:

| | Billed account `001A34WFSUYHCRBLFT` | Current account |
|---|---|---|
| Before | Cedar Trail parent. Revenue 51,250. AR 3,800. No successor. | Did not exist. |
| After | Same parent, revenue, and AR. `chow_current_account` is `001F49761B31896CE5`. | New Bellhaven account. Revenue 0. AR 0. Not a duplicate. |

## Contact review, not a write

Phone and administrator are used to choose a survivor or to support a PO Box match. They do not create a facility match by themselves. `bellhaven/contacts.py` lists administrator gaps: a website administrator with no active administrator contact on the current account, or an active administrator still sitting on an inactive duplicate. Every item has `executable` false and action type `none`. The generator is not called by the pipeline, so it cannot be approved into a CRM write. Phone and care type on an existing account are shown as evidence. They are not patched.

## Financial-integrity safeguards

If both `lifetime_revenue` and `outstanding_ar` are above zero, the billed account is not re-parented. A new Bellhaven account is created, and `chow_current_account` on the old account points at it. Marietta stayed at revenue 51,250 and AR 3,800 under Cedar Trail. Tiffin stayed at revenue 84,000 and AR 12,400 under Cedar Trail. A completed successor is not proposed as a duplicate of the historical account. `queries/chow_integrity.sql` compares the later rows with the saved pre-change extract and returns NOT VERIFIED when that file is absent. It does not treat a missing file as a pass.

## Demo

[demo/bellhaven-review.mp4](demo/bellhaven-review.mp4) is 59 seconds and has no voiceover. It is not footage of the original approval clicks.

The first 46 seconds use a copy of the ledger in fixture mode. Approve cannot reach the CRM. Grove City, Ashtabula, Marietta, and Kettering appear there as stored decisions. The Approve and Reject button presses are on a row titled LOCAL DEMO COPY. The last 13 seconds are a separate read-only download: 127 accounts, the corrected Grove City name, Ashtabula still at PO Box 517, and Marietta’s billed revenue and successor. [VIDEO_QA.md](VIDEO_QA.md) maps each timestamp.

## Reproducibility

Verified here with Python 3.12. `requirements.txt` allows newer compatible releases of requests, beautifulsoup4, pytest, and streamlit.

Unix:

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python -m pytest
```

Windows PowerShell:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m pytest
```

If PowerShell blocks the activate script, run `.\.venv\Scripts\python -m pytest` instead.

Without the sandbox token, `python -m pytest` is the check that runs. GitHub Actions runs that same command on pushes and pull requests, with no CRM secret. The recording, writeup, SQL files, and incident note are in the clone. `preflight`, `pipeline`, and `report` cannot read the sandbox. A fresh clone also has no review queue, because `data/` is not published.

With a token, put `CLIPBOARD_CRM_TOKEN` in the environment or in an untracked `.env` copied from `.env.example`. Do not commit it. Do not print it.

Unix:

```bash
cp .env.example .env
python -m bellhaven preflight
python -m bellhaven pipeline
python -m streamlit run bellhaven/app.py --server.port 8765 --server.address 127.0.0.1
```

Windows PowerShell, without printing the token:

```powershell
Copy-Item .env.example .env
$secure = Read-Host "CRM token" -AsSecureString
$bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try { $env:CLIPBOARD_CRM_TOKEN = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr) }
finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
python -m bellhaven preflight
python -m bellhaven pipeline
python -m streamlit run bellhaven/app.py --server.port 8765 --server.address 127.0.0.1
```

`pipeline` only reads. Approve and Reject are in the app, and Approve requires the confirmation box. A second pipeline run keeps a rejection unless the evidence changed, leaves a verified approval in place, and does not inactivate a completed CHOW successor.

`python -m bellhaven report` is also read-only. It needs the token and the local pre-change file `data/crm_snapshot.json`. It writes gitignored `data/reporting.sqlite` and prints `queries/`. Without the pre-change file, the CHOW balance columns say NOT VERIFIED.

## Limitations and documentation

The ledger has no Hold status. Kettering stays pending, with the reason in [exceptions/kettering.md](exceptions/kettering.md). Phone and administrator differences are shown and are not patched. A lost POST is recovered by searching for the proposal note, because the API has no separate idempotency key. Blank parents on non-Bellhaven accounts are listed in `queries/ownership_quality.sql`. They were not part of the approved batch.

The full decision record is [WRITEUP.md](WRITEUP.md). The SQL examples are [SQL_CASE_STUDY.md](SQL_CASE_STUDY.md). The rerun defect is [INCIDENT.md](INCIDENT.md).
