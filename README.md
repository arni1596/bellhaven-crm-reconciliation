# Bellhaven CRM reconciliation

## What it does

Reconciles facility ownership across a public website and a sandbox CRM. Produces a proposal queue that protects billed history and requires human approval before writes.

## Quickstart

```sh
python -m pip install -r requirements.txt
python -m bellhaven.demo
python -m pytest
```

## Architecture & trade-offs

Normalize street/city/state before matching. `bellhaven/app.py` is the only writer; mark a proposal applied only after read-back verifies it. Billed accounts with outstanding receivables keep their owner and use linked successors; ambiguous matches remain pending. The offline demo uses fictional records and disposable SQLite, never credentials or live writes. [Incident](INCIDENT.md) · [Decision record and contributions](WRITEUP.md) · [SQL and evidence](SQL_CASE_STUDY.md).

## Live demo / proof

[Recorded review](demo/bellhaven-review.mp4) · [Portfolio exhibit](https://arni1596.github.io/projects/bellhaven/). The sandbox case records 25 approvals and a later 127-account read-back, not a production revenue impact.
