"""Counts a reviewer can read without a completion percentage."""

from __future__ import annotations

from .contacts import administrator_reviews
from .match import match_accounts
from .models import Facility
from .normalize import money


def coverage_table(
    facilities: list[Facility],
    accounts: list[dict],
    contacts: list[dict] | None = None,
    proposals: list[dict] | None = None,
) -> list[dict]:
    """One row per fact. Outstanding work stays visible. There is no percent complete."""
    contacts = contacts or []
    proposals = proposals or []
    index = match_accounts(facilities, accounts)
    matched = sum(1 for match in index.matches if match.method in {"exact_address", "same_people_po_box"})
    protected = [
        account
        for account in accounts
        if (account.get("chow_current_account") or "").strip()
        and money(account.get("lifetime_revenue")) > 0
        and money(account.get("outstanding_ar")) > 0
    ]
    duplicates = [account for account in accounts if (account.get("duplicate_of_account") or "").strip()]
    contact_gaps = administrator_reviews(facilities, accounts, contacts)
    approved = [row for row in proposals if row.get("status") == "applied"]
    rejected = [row for row in proposals if row.get("status") == "rejected"]
    unresolved = [
        row
        for row in proposals
        if row.get("status") in {"pending", "needs_reconsideration", "failed", "blocked_stale"}
    ]
    creates = [row for row in proposals if row.get("operation_class") == "created_account" or (row.get("action") or {}).get("type") == "create"]
    return [
        {"metric": "website_facilities", "count": len(facilities), "meaning": "Facilities in this input. Not a claim that every one is finished."},
        {"metric": "matched_facilities", "count": matched, "meaning": "Facilities with one exact address match or one confirmed PO Box match."},
        {"metric": "created_account_operations", "count": len(creates), "meaning": "Create operations in the supplied proposal list."},
        {"metric": "financially_protected_accounts", "count": len(protected), "meaning": "Accounts with a CHOW successor and both revenue and AR above zero."},
        {"metric": "duplicate_markers", "count": len(duplicates), "meaning": "Accounts that point at another account with duplicate_of_account."},
        {"metric": "contact_reviews", "count": len(contact_gaps), "meaning": "Administrator gaps waiting for a person. None of these is a CRM write."},
        {"metric": "approved_operations", "count": len(approved), "meaning": "Proposals marked applied in the supplied list."},
        {"metric": "rejections", "count": len(rejected), "meaning": "Proposals a person rejected."},
        {"metric": "outstanding_exceptions", "count": len(unresolved) + len(contact_gaps), "meaning": "Open proposals plus contact reviews. This is remaining work, not a success rate."},
    ]
