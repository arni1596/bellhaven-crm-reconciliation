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

`pipeline` only reads. Approve and Reject are in the app. A second pipeline run does not reopen a rejected item unless the evidence changed.

The daily job is `schedule/daily.cron`. It runs `pipeline` only.

## Tests

```bash
pytest
```

## CHOW

If an account must change parent and both `lifetime_revenue` and `outstanding_ar` are above zero, the old account is not re-parented. A new Bellhaven account is created and `chow_current_account` on the old account is set to the new id. Otherwise the existing account is re-parented. A failed create is not posted again if the new account can already be found.
