# Bellhaven CRM reconciliation

Matches the 35 Bellhaven website communities to your CRM sandbox and queues fixes. Nothing is written until you approve it in the local review app.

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

## Tests

```bash
pytest
```

## Two-minute recording

The 25 approvals and the Ashtabula rejection already happened. Do not click Approve again, and do not describe the recording as a live first write.

1. Open the app at `http://127.0.0.1:8765`. Set Status to Applied. Open “Correct Bellhaven Rehabilitation & Nursing of Grove City.” Say: “This was one approved name change. The address and phone already matched, revenue and AR were zero, and the read-back verified the name.”
2. Set Status to Rejected. Open “Update street for Bellhaven of Ashtabula.” Say: “The website has a physical street. The CRM billing street is PO Box 517. I rejected the overwrite because those are not the same kind of address.”
3. Set Status to Applied. Open “CHOW Bellhaven of Marietta.” Say: “Revenue and AR were both above zero, so the Cedar Trail account kept its parent and balances. The new Bellhaven account is linked from `chow_current_account`.”
4. Set Status to Pending. Open Kettering and do not select a survivor. Say: “Three accounts share the address and none matches the website phone or administrator, so this stays unresolved.”

## CHOW

If an account must change parent and both `lifetime_revenue` and `outstanding_ar` are above zero, the old account is not re-parented. A new Bellhaven account is created and `chow_current_account` on the old account is set to the new id. Otherwise the existing account is re-parented. A failed create is not posted again if the new account can already be found.
