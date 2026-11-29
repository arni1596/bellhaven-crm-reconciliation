"""Read-only administrator reviews. Nothing here is sent to the CRM."""

from __future__ import annotations

from .match import match_accounts
from .models import Facility, Proposal
from .normalize import names_equal


def _active_administrators(account_id: str, contacts: list[dict]) -> list[dict]:
    found = []
    for contact in contacts:
        if contact.get("account_id") != account_id:
            continue
        if contact.get("is_active") is False:
            continue
        if (contact.get("title") or "").strip().lower() != "administrator":
            continue
        found.append(contact)
    return found


def _current_accounts(accounts: list[dict]) -> list[dict]:
    """The account a salesperson would call. Not a billed CHOW history row or an inactive duplicate."""
    current = []
    for account in accounts:
        if account.get("status") == "Inactive":
            continue
        if (account.get("duplicate_of_account") or "").strip():
            continue
        if (account.get("chow_current_account") or "").strip():
            continue
        current.append(account)
    return current


def _review(key: str, title: str, facility: Facility | None, accounts: list[dict], evidence: list[str], discrepancy: str) -> Proposal:
    return Proposal(
        key=key,
        category="Contact review",
        confidence="low",
        executable=False,
        title=title,
        facility=facility.to_dict() if facility else None,
        accounts=accounts,
        evidence=evidence,
        discrepancy=discrepancy,
        proposed_change="No CRM write. A person decides whether a contact should be added, moved, or left alone.",
        reason="Contact changes are a separate review. They are not part of an account approval.",
        risk="Moving or deactivating a contact from this screen is not possible. The action type is none.",
        action={"type": "none", "review": "contact"},
        basis={},
    )


def administrator_reviews(facilities: list[Facility], accounts: list[dict], contacts: list[dict]) -> list[Proposal]:
    """Surface administrator gaps. Every item is non-executable."""
    index = match_accounts(facilities, accounts)
    reviews: list[Proposal] = []
    for match in index.matches:
        facility = match.facility
        if not (facility.administrator or "").strip():
            continue
        if match.method not in {"exact_address", "same_people_po_box"}:
            continue
        current = _current_accounts(match.accounts)
        if len(current) != 1:
            continue
        account = current[0]
        admins = _active_administrators(account["account_id"], contacts)
        matched = [contact for contact in admins if names_equal(contact.get("name"), facility.administrator)]
        if not matched:
            names = ", ".join(contact.get("name") or "(unnamed)" for contact in admins) or "none"
            reviews.append(
                _review(
                    f"contact-review:{facility.slug}",
                    f"Review administrator for {facility.name}",
                    facility,
                    [account],
                    [
                        f"Website administrator: {facility.administrator}.",
                        f"Active administrator contacts on {account.get('name')}: {names}.",
                    ],
                    "The website administrator is not an active administrator contact on the current account.",
                )
            )
        for other in match.accounts:
            if other.get("status") != "Inactive":
                continue
            if not (other.get("duplicate_of_account") or "").strip():
                continue
            stuck = _active_administrators(other["account_id"], contacts)
            if not stuck:
                continue
            names = ", ".join(contact.get("name") or "(unnamed)" for contact in stuck)
            reviews.append(
                _review(
                    f"contact-review:{facility.slug}:{other['account_id']}",
                    f"Review contacts still on inactive {other.get('name')}",
                    facility,
                    [account, other],
                    [
                        f"Active administrator contacts on the inactive account: {names}.",
                        f"The current account is {account.get('account_id')}. No contact was moved.",
                    ],
                    "An inactive duplicate still has an active administrator contact.",
                )
            )
    reviews.sort(key=lambda item: item.key)
    return reviews
