# Bellhaven CRM reconciliation

This tool reads Bellhaven’s public facility pages and CRM account records, then writes a SQLite review queue of proposed name, parent, duplicate, and ownership changes. It exists because a wrong parent or a careless merge can move billed revenue and open receivables onto the wrong company.

## Run It Locally

```bash
git clone https://github.com/arni1596/bellhaven-crm-reconciliation.git
cd bellhaven-crm-reconciliation && python3 -m pip install -r requirements.txt
python3 -m pytest
```

## How It Works & Trade-offs

- Identity is the normalized street, city, and state. Phone and administrator can support a match. They do not create one.
- SQLite stores proposals, decisions, and operation logs. A second pipeline run keeps a rejection when the fingerprint is unchanged, and it restores an applied row when the generator stops emitting that proposal.
- The pipeline only reads. `bellhaven/app.py` is the only writer. Approve re-reads the account and marks the proposal applied only after a GET matches the write.
- If both lifetime revenue and outstanding AR are above zero, the billed account keeps its parent. A new account is created and `chow_current_account` points at it. Negative, blank, or unreadable money holds the ownership change.
- A lost POST is recovered by searching for the proposal key in the account note, because the API has no separate idempotency key. A missed search can still create a second account.
- CRM paging stops at 100 pages of 50 rows. A directory count that changes mid-scrape aborts the read. There is no Hold status, so an unresolved cluster stays pending.
- `schedule/daily.cron` only runs the reader and is not installed on a server. SQL reports read a point-in-time extract, not a live warehouse. Contact gaps are review-only and are not written to the CRM.

## Verification

```
$ python3 -m pytest
.................................                                        [100%]
33 passed in 0.27s
```

```
$ python3 -m bellhaven.demo
{
  "mode": "synthetic",
  "fixture_can_write": false,
  "findings": [
    {
      "key": "chow:001A34WFSUYHCRBLFT",
      "category": "CHOW-required ownership correction",
      "confidence": "high",
      "title": "CHOW Bellhaven of Marietta",
      "risk": "A retry must reuse the created account. Do not POST again if the create already landed."
    }
  ]
}
```

Project page: https://arni1596.github.io/projects/bellhaven/
