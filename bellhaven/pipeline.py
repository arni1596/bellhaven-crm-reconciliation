"""Read the website and the CRM, then refresh the review queue. Never writes."""

from __future__ import annotations

import json
from collections import Counter
from contextlib import closing
from pathlib import Path

from .config import CRM_FIXTURE, DB_PATH, token_configured
from .crm import CrmClient, FixtureCrm
from .match import match_accounts
from .models import Facility
from .proposals import build_proposals
from .scrape import scrape_live
from .store import connect, finish_run, list_proposals, start_run, sync_proposals


def run(db_path=None, client=None, facilities: list[Facility] | None = None, source: str | None = None) -> dict:
    db_path = Path(db_path or DB_PATH)
    if facilities is None:
        facilities = scrape_live()
    if client is None:
        if token_configured():
            client = CrmClient()
            source = source or "live"
        elif CRM_FIXTURE:
            client = FixtureCrm(CRM_FIXTURE)
            source = source or "fixture"
        else:
            raise RuntimeError(
                "Set CLIPBOARD_CRM_TOKEN to read your sandbox, or BH_CRM_FIXTURE to review the offline seed. "
                "This command does not write to the CRM."
            )
    source = source or "injected"
    accounts = client.list_accounts()
    contacts = client.list_contacts()
    index = match_accounts(facilities, accounts)
    proposals, confirmed = build_proposals(index, contacts)
    payload = [item.to_dict() for item in proposals]
    with closing(connect(db_path)) as conn:
        run_id = start_run(conn, source)
        counts = sync_proposals(conn, payload, run_id)
        finish_run(
            conn,
            run_id,
            website_count=len(facilities),
            crm_count=len(accounts),
            proposal_count=len(payload),
            confirmed_count=len(confirmed),
            error="",
        )
        open_rows = list_proposals(conn, "pending") + list_proposals(conn, "needs_reconsideration")
    by_category = Counter(item["category"] for item in open_rows)
    return {
        "source": source,
        "website_count": len(facilities),
        "crm_count": len(accounts),
        "bellhaven_parent_id": index.parent["account_id"],
        "confirmed": len(confirmed),
        "generated": len(payload),
        "sync": counts,
        "open_by_category": dict(by_category),
        "open": [
            {
                "key": item["key"],
                "category": item["category"],
                "confidence": item["confidence"],
                "title": item["title"],
                "executable": item["executable"],
                "risk": item["risk"],
            }
            for item in open_rows
        ],
    }


def dump_website(path: str | Path, facilities: list[Facility]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps([item.to_dict() for item in facilities], indent=2), encoding="utf-8")
