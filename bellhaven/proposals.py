"""Turn matches into explainable proposed actions. This module does not call the API."""

from __future__ import annotations

import hashlib
import json

from .match import FacilityMatch, MatchIndex
from .models import Proposal
from .normalize import (
    blank,
    display_name,
    map_care_type,
    money,
    names_equal,
    phone_digits,
    requires_chow,
    zip5,
)

CONFIRMED = "Confirmed identity"
CORRECTION = "High-confidence match with a required correction"
AMBIGUOUS = "Ambiguous possible match"
NEW_FACILITY = "New facility"
STALE = "Stale CRM membership"
DUPLICATE = "Duplicate account"
CHOW = "CHOW-required ownership correction"

BASIS_FIELDS = (
    "name",
    "parent_id",
    "billing_street",
    "billing_city",
    "billing_state",
    "billing_zip",
    "status",
    "lifetime_revenue",
    "outstanding_ar",
    "chow_current_account",
    "duplicate_of_account",
    "phone",
)


def branch_for(account: dict) -> str:
    if "lifetime_revenue" not in account or "outstanding_ar" not in account:
        return "hold"
    return ownership_branch(account.get("lifetime_revenue"), account.get("outstanding_ar"))


def ownership_branch(lifetime_revenue, outstanding_ar) -> str:
    """Return chow, direct, or hold.

    hold means the figures are negative or unreadable, so no ownership write
    is proposed. Zero on either side is direct. Both above zero is CHOW.
    """
    revenue = money(lifetime_revenue)
    ar = money(outstanding_ar)
    if revenue is None or ar is None or revenue < 0 or ar < 0:
        return "hold"
    if requires_chow(lifetime_revenue, outstanding_ar):
        return "chow"
    return "direct"


def _basis(account: dict, fields: tuple[str, ...] = BASIS_FIELDS) -> dict:
    return {field: account.get(field) if account.get(field) is not None else "" for field in fields}


def _fingerprint(key: str, action: dict, basis: dict, facility: dict | None) -> str:
    material = {
        "key": key,
        "action": action,
        "basis": basis,
        "facility": None
        if not facility
        else {
            "name": facility.get("name"),
            "street": facility.get("street"),
            "city": facility.get("city"),
            "state": facility.get("state"),
            "zip": facility.get("zip"),
        },
    }
    raw = json.dumps(material, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()[:20]


def _finish(proposal: Proposal) -> Proposal:
    proposal.fingerprint = _fingerprint(
        proposal.key, proposal.action, proposal.basis, proposal.facility
    )
    return proposal


def _facility_dict(match: FacilityMatch) -> dict:
    return match.facility.to_dict()


def _admin_names(account_id: str, contacts: list[dict]) -> list[str]:
    names = []
    for contact in contacts:
        if contact.get("account_id") != account_id:
            continue
        if contact.get("is_active") is False:
            continue
        if (contact.get("title") or "").strip().lower() != "administrator":
            continue
        if contact.get("name"):
            names.append(contact["name"])
    return names


def _phone_match(account: dict, facility) -> bool:
    return bool(phone_digits(facility.phone)) and phone_digits(account.get("phone")) == phone_digits(facility.phone)


def _admin_match(account: dict, facility, contacts: list[dict]) -> bool:
    if not facility.administrator:
        return False
    return any(names_equal(name, facility.administrator) for name in _admin_names(account["account_id"], contacts))


def choose_survivor(accounts: list[dict], facility, contacts: list[dict]) -> tuple[dict | None, str]:
    """Pick a survivor only from documented evidence. A tie is not a guess."""
    if any("lifetime_revenue" not in account or "outstanding_ar" not in account for account in accounts):
        return None, "a clustered account is missing revenue or AR"
    financial = [account for account in accounts if (money(account.get("lifetime_revenue")) or 0) > 0 or (money(account.get("outstanding_ar")) or 0) > 0]
    # Unreadable money is not "zero", so it blocks an automatic loser/survivor split.
    if any(money(account.get("lifetime_revenue")) is None or money(account.get("outstanding_ar")) is None for account in accounts):
        return None, "a clustered account has unreadable revenue or AR"
    if any((money(account.get("lifetime_revenue")) or 0) < 0 or (money(account.get("outstanding_ar")) or 0) < 0 for account in accounts):
        return None, "a clustered account has a negative revenue or AR value"
    if len(financial) > 1:
        return None, "more than one account at this address has financial history"
    if len(financial) == 1:
        return financial[0], "this is the only account with lifetime revenue or outstanding AR"
    if len(accounts) == 1:
        return accounts[0], "it is the only CRM account at this normalized address"

    def under_bellhaven(account: dict) -> bool:
        return account.get("parent_id") == facility_parent_id(facility) and account.get("status") == "Active"

    # parent id is attached by the caller via a closure attribute
    bellhaven = [account for account in accounts if account.get("_bellhaven_parent") and account.get("status") == "Active"]
    phones = [account for account in accounts if _phone_match(account, facility)]
    admins = [account for account in accounts if _admin_match(account, facility, contacts)]
    if len(bellhaven) == 1:
        return bellhaven[0], "it is the only Active account already under Bellhaven"
    if len(bellhaven) > 1:
        ph = [account for account in bellhaven if account in phones]
        ad = [account for account in bellhaven if account in admins]
        if len(ph) == 1:
            return ph[0], "among the Bellhaven accounts, only this phone matches the website"
        if len(ad) == 1:
            return ad[0], "among the Bellhaven accounts, only this administrator matches the website"
        return None, "several Active Bellhaven accounts share this address and nothing else distinguishes them"
    if len(phones) == 1:
        return phones[0], "its phone matches the website and no Bellhaven or financial record is present"
    if len(admins) == 1:
        return admins[0], "its administrator matches the website and no Bellhaven or financial record is present"
    return None, "no financial history, Bellhaven parent, phone, or administrator distinguishes a survivor"


def facility_parent_id(facility) -> str:
    return getattr(facility, "parent_id", "")


def _mark_parent(accounts: list[dict], parent_id: str) -> list[dict]:
    marked = []
    for account in accounts:
        copy = dict(account)
        copy["_bellhaven_parent"] = account.get("parent_id") == parent_id
        marked.append(copy)
    return marked


def _public_account(account: dict) -> dict:
    return {key: value for key, value in account.items() if not key.startswith("_")}


def _changes_for_survivor(account: dict, facility, parent_id: str) -> dict:
    body = {}
    if display_name(account.get("name")) != display_name(facility.name):
        body["name"] = facility.name
    if zip5(account.get("billing_zip")) != zip5(facility.zip):
        body["billing_zip"] = facility.zip
    from .normalize import norm_street

    if norm_street(account.get("billing_street")) != norm_street(facility.street):
        body["billing_street"] = facility.street
    if account.get("parent_id") != parent_id:
        body["parent_id"] = parent_id
    if account.get("status") == "Inactive" and not blank(account.get("chow_current_account")):
        body.pop("parent_id", None)
    elif account.get("status") == "Inactive" and "parent_id" not in body and not body:
        body["status"] = "Active"
    elif account.get("status") == "Inactive" and not blank(account.get("duplicate_of_account")):
        return {}
    return body


def _field_rows(before: dict, body: dict) -> list[dict]:
    return [{"field": key, "before": before.get(key, ""), "after": value} for key, value in body.items()]


def _source_note(key: str, facility) -> str:
    offerings = ", ".join(facility.care_offerings) if facility.care_offerings else "not listed"
    return f"bellhaven-recon:{key}. Care offerings: {offerings}. Source: {facility.url}"


def _create_body(facility, parent_id: str, key: str) -> dict:
    body = {
        "name": facility.name,
        "billing_street": facility.street,
        "billing_city": facility.city,
        "billing_state": facility.state,
        "billing_zip": facility.zip,
        "parent_id": parent_id,
        "status": "Active",
        "phone": facility.phone,
        "note": _source_note(key, facility),
    }
    care = map_care_type(facility.care_offerings)
    if care:
        body["care_type"] = care
    return body


def build_proposals(index: MatchIndex, contacts: list[dict] | None = None) -> tuple[list[Proposal], list[dict]]:
    contacts = contacts or []
    parent_id = index.parent["account_id"]
    proposals: list[Proposal] = []
    confirmed: list[dict] = []

    for match in index.matches:
        facility = match.facility
        if match.method == "ambiguous_shared_website_address":
            proposals.append(_ambiguous(match, "Two website facilities share this normalized address."))
            continue
        if match.method == "ambiguous_name_place":
            proposals.append(
                _ambiguous(
                    match,
                    "The name, city, and ZIP agree with a CRM record whose street is not the website street, "
                    "and the phone does not confirm they are the same facility. No account will be created or edited.",
                )
            )
            continue
        if match.method == "unmatched":
            proposals.append(_create(match, parent_id))
            continue
        if match.method == "same_people_po_box":
            proposals.append(_street_correction(match, parent_id))
            continue
        proposals.extend(_cluster(match, parent_id, contacts, confirmed))

    for account in index.stale_accounts:
        if account.get("status") == "Needs Review":
            continue
        proposals.append(_stale(account, index.colocated.get(account["account_id"], [])))
    return proposals, confirmed


def _ambiguous(match: FacilityMatch, reason: str) -> Proposal:
    facility = _facility_dict(match)
    key = f"ambiguous:{match.facility.slug}"
    basis = {account["account_id"]: _basis(account) for account in match.accounts}
    proposal = Proposal(
        key=key,
        category=AMBIGUOUS,
        confidence="low",
        executable=False,
        title=f"Review {match.facility.name} without a CRM write",
        facility=facility,
        accounts=[_public_account(account) for account in match.accounts],
        evidence=[
            f"Website: {match.facility.street}, {match.facility.city}, {match.facility.state} {match.facility.zip}.",
            reason,
        ],
        discrepancy=reason,
        proposed_change="No CRM write. Approving records the decision so the item stays reviewed.",
        reason=reason,
        risk="An automatic create or re-parent here could attach the wrong facility.",
        action={"type": "none"},
        basis=basis,
    )
    return _finish(proposal)


def _create(match: FacilityMatch, parent_id: str) -> Proposal:
    facility = match.facility
    key = f"create:{facility.slug}"
    body = _create_body(facility, parent_id, key)
    misses = match.near_misses
    evidence = [
        f"No CRM account has the normalized street {facility.street}, {facility.city}, {facility.state}.",
        f"Website phone {facility.phone or 'n/a'}; administrator {facility.administrator or 'n/a'}.",
        "Care offerings are stored on the new account as context. They were not used to decide identity.",
    ]
    risk = ""
    confidence = "high"
    if misses:
        confidence = "medium"
        described = "; ".join(
            f"{item['name']} at {item['billing_street']}, {item['billing_city']} {item['billing_state']} ({item['why']})"
            for item in misses
        )
        evidence.append("Similar CRM records were not matched: " + described)
        risk = "A similarly named account exists at a different address. This create does not modify that account."
    proposal = Proposal(
        key=key,
        category=NEW_FACILITY,
        confidence=confidence,
        executable=True,
        title=f"Create {facility.name}",
        facility=facility.to_dict(),
        accounts=[],
        evidence=evidence,
        discrepancy="The website facility has no CRM account at this address.",
        proposed_change="POST /api/v1/accounts with the website name, address, phone, and Bellhaven parent.",
        reason="Exact normalized address is the identity rule. Nothing at this street matched.",
        risk=risk,
        action={"type": "create", "body": body},
        basis={},
        field_changes=[{"field": key, "before": "", "after": value} for key, value in body.items()],
    )
    return _finish(proposal)


def _street_correction(match: FacilityMatch, parent_id: str) -> Proposal:
    account = match.accounts[0]
    facility = match.facility
    body = {}
    if display_name(account.get("name")) != display_name(facility.name):
        body["name"] = facility.name
    if account.get("billing_street") != facility.street:
        body["billing_street"] = facility.street
    if zip5(account.get("billing_zip")) != zip5(facility.zip):
        body["billing_zip"] = facility.zip
    branch = branch_for(account)
    if account.get("parent_id") != parent_id:
        if branch == "hold":
            return _hold_parent(match, account, "The matched PO Box account has unreadable or negative financials.")
        if branch == "chow":
            return _chow(match, account, parent_id, body)
        body["parent_id"] = parent_id
    key = f"update:{account['account_id']}"
    evidence = [
        "Name, city, state, and ZIP match, and the website phone matches this account.",
        f"CRM street is {account.get('billing_street')!r}, a PO Box. Website street is {facility.street!r}.",
        "The phone agreement is supporting evidence. It is not enough, on its own, to match a different city.",
    ]
    proposal = Proposal(
        key=key,
        category=CORRECTION,
        confidence="high",
        executable=True,
        title=f"Update street for {facility.name}",
        facility=facility.to_dict(),
        accounts=[_public_account(account)],
        evidence=evidence,
        discrepancy="The CRM billing street is a PO Box. The website lists a physical street for the same facility.",
        proposed_change="PATCH the billing street (and any other listed fields). Parent, revenue, and AR stay as they are unless parent is included.",
        reason="Same name, city, ZIP, and phone. The street is the only material difference.",
        risk="Replacing a PO Box can change where invoices are sent. Reject this if the PO Box is the billing address you want to keep.",
        action={"type": "patch", "account_id": account["account_id"], "body": body},
        basis={account["account_id"]: _basis(account)},
        field_changes=_field_rows(account, body),
    )
    return _finish(proposal)


def _hold_parent(match: FacilityMatch, account: dict, reason: str) -> Proposal:
    key = f"hold:{account['account_id']}"
    proposal = Proposal(
        key=key,
        category=AMBIGUOUS,
        confidence="low",
        executable=False,
        title=f"Hold ownership change for {account.get('name')}",
        facility=_facility_dict(match),
        accounts=[_public_account(account)],
        evidence=[reason, f"Revenue {account.get('lifetime_revenue')!r}, AR {account.get('outstanding_ar')!r}."],
        discrepancy=reason,
        proposed_change="No CRM write until the financial fields are readable and non-negative.",
        reason="The CHOW rule is defined for zero and positive amounts. Other values are not treated as zero.",
        risk="Writing a parent change from a bad financial value could move or duplicate a billed account.",
        action={"type": "none"},
        basis={account["account_id"]: _basis(account)},
    )
    return _finish(proposal)


def _chow(match: FacilityMatch, account: dict, parent_id: str, desired: dict) -> Proposal:
    facility = match.facility
    key = f"chow:{account['account_id']}"
    create = _create_body(facility, parent_id, key)
    # The historical account keeps its current name and address. The new account carries the website identity.
    evidence = [
        f"Lifetime revenue {account.get('lifetime_revenue')} and outstanding AR {account.get('outstanding_ar')} are both above zero.",
        f"Current parent is {account.get('parent_name') or account.get('parent_id') or 'blank'}. Bellhaven parent is {parent_id}.",
        "The original account stays on its current parent. A new facility account is created under Bellhaven, then chow_current_account on the original points at the new id.",
    ]
    proposal = Proposal(
        key=key,
        category=CHOW,
        confidence="high",
        executable=True,
        title=f"CHOW {facility.name}",
        facility=facility.to_dict(),
        accounts=[_public_account(account)],
        evidence=evidence,
        discrepancy="The facility is on the Bellhaven website, but the billed account sits under a different parent and has both revenue and open AR.",
        proposed_change=(
            "POST a new Bellhaven facility account, verify it by GET, then PATCH "
            "chow_current_account on the original. The original parent, name, address, revenue, and AR are not edited."
        ),
        reason="SOP: lifetime_revenue > 0 AND outstanding_ar > 0 preserves the historical account.",
        risk="A retry must reuse the created account. Do not POST again if the create already landed.",
        action={
            "type": "chow",
            "old_account_id": account["account_id"],
            "create": create,
            "preserve": [
                "name",
                "parent_id",
                "billing_street",
                "billing_city",
                "billing_state",
                "billing_zip",
                "status",
                "lifetime_revenue",
                "outstanding_ar",
                "phone",
                "care_type",
            ],
        },
        basis={account["account_id"]: _basis(account)},
        field_changes=[
            {"field": "old.chow_current_account", "before": account.get("chow_current_account") or "", "after": "(new account id)"},
            {"field": "old.parent_id", "before": account.get("parent_id") or "", "after": account.get("parent_id") or ""},
            *[{"field": f"new.{k}", "before": "", "after": v} for k, v in create.items()],
        ],
    )
    return _finish(proposal)


def _cluster(match: FacilityMatch, parent_id: str, contacts: list[dict], confirmed: list[dict]) -> list[Proposal]:
    facility = match.facility
    marked = _mark_parent(match.accounts, parent_id)
    survivor, why = choose_survivor(marked, facility, contacts)
    if survivor is None:
        if why.startswith("a clustered") or why.startswith("more than one"):
            return [
                _ambiguous(
                    match,
                    f"No ownership or duplicate write: {why}.",
                )
            ]
        key = f"manual:{facility.slug}"
        basis = {account["account_id"]: _basis(account) for account in match.accounts}
        proposal = Proposal(
            key=key,
            category=DUPLICATE,
            confidence="low",
            executable=True,
            title=f"Choose the surviving record for {facility.name}",
            facility=facility.to_dict(),
            accounts=[_public_account(account) for account in match.accounts],
            evidence=[
                f"{len(match.accounts)} CRM accounts share {facility.street}, {facility.city}, {facility.state}.",
                f"No automatic survivor: {why}.",
                "Newest id and name tidiness are not used as tie-breaks.",
            ],
            discrepancy="These accounts are the same facility, but the evidence does not pick a survivor.",
            proposed_change="You select the surviving account. It is renamed and re-parented if needed. The others get duplicate_of_account and status Inactive.",
            reason=why,
            risk="Approving without a selected survivor does nothing. Financial accounts are not inactivated to avoid CHOW.",
            action={
                "type": "manual_cluster",
                "member_ids": [account["account_id"] for account in match.accounts],
                "parent_id": parent_id,
                "website_name": facility.name,
                "website_street": facility.street,
                "website_zip": facility.zip,
            },
            basis=basis,
        )
        return [_finish(proposal)]

    survivor_id = survivor["account_id"]
    original = next(account for account in match.accounts if account["account_id"] == survivor_id)
    out: list[Proposal] = []
    branch = branch_for(original)
    parent_wrong = original.get("parent_id") != parent_id
    if parent_wrong and branch == "hold":
        out.append(_hold_parent(match, original, "The surviving account has unreadable or negative financials, so its parent was not changed."))
    elif parent_wrong and branch == "chow":
        # A completed CHOW already points at the current Bellhaven account.
        # Do not create another one on the next run.
        if not blank(original.get("chow_current_account")):
            out.append(_chow(match, original, parent_id, {}))
    else:
        body = _changes_for_survivor(original, facility, parent_id)
        if parent_wrong and branch == "direct":
            body["parent_id"] = parent_id
        if body:
            evidence = [
                f"Matched on normalized address {facility.street}, {facility.city}, {facility.state}.",
                f"Survivor {original['account_id']} ({original.get('name')}): {why}.",
            ]
            if phone_digits(original.get("phone")) != phone_digits(facility.phone):
                evidence.append(
                    f"Phone differs (CRM {original.get('phone') or 'blank'}, website {facility.phone or 'blank'}). "
                    "Phone is evidence only and is not part of this write."
                )
            key = f"update:{survivor_id}"
            out.append(
                _finish(
                    Proposal(
                        key=key,
                        category=CORRECTION,
                        confidence="high",
                        executable=True,
                        title=f"Correct {facility.name}",
                        facility=facility.to_dict(),
                        accounts=[_public_account(original)],
                        evidence=evidence,
                        discrepancy=_describe_body(body),
                        proposed_change="PATCH only the fields listed below.",
                        reason=why if parent_wrong or "name" in body else "The address match is exact and the listed fields disagree with the website.",
                        risk=_money_risk(original, parent_wrong, branch),
                        action={"type": "patch", "account_id": survivor_id, "body": body},
                        basis={survivor_id: _basis(original)},
                        field_changes=_field_rows(original, body),
                    )
                )
            )
    linked = blank(original.get("chow_current_account"))
    for account in match.accounts:
        if account["account_id"] == survivor_id:
            continue
        # The CHOW successor is the current facility account, not a duplicate.
        if linked and account["account_id"] == linked:
            continue
        already = blank(account.get("duplicate_of_account"))
        if account.get("status") == "Inactive" and already and already in {survivor_id, linked}:
            continue
        if (money(account.get("lifetime_revenue")) or 0) > 0 or (money(account.get("outstanding_ar")) or 0) > 0:
            # Defensive: choose_survivor should have preferred this account.
            out.append(_hold_parent(match, account, "Refusing to inactivate an account that has revenue or AR."))
            continue
        target = {"successor_of": survivor_id} if parent_wrong and branch == "chow" else {"survivor_id": survivor_id}
        key = f"duplicate:{account['account_id']}"
        body = {"duplicate_of_account": target, "status": "Inactive"}
        out.append(
            _finish(
                Proposal(
                    key=key,
                    category=DUPLICATE,
                    confidence="high",
                    executable=True,
                    title=f"Mark {account.get('name')} duplicate of {original.get('name')}",
                    facility=facility.to_dict(),
                    accounts=[_public_account(account), _public_account(original)],
                    evidence=[
                        "Both accounts share the same normalized street, city, and state as the website facility.",
                        f"Survivor is {survivor_id} because {why}.",
                        "The losing account has no lifetime revenue and no outstanding AR.",
                    ],
                    discrepancy=f"{account['account_id']} is a second CRM account for {facility.name}.",
                    proposed_change="PATCH duplicate_of_account and set status to Inactive. No merge and no delete.",
                    reason="Same facility, weaker evidence than the survivor, and no billing history to preserve.",
                    risk="If this account later shows revenue or AR, the write is refused and must be reviewed again.",
                    action={"type": "duplicate", "loser_id": account["account_id"], "target": target},
                    basis={
                        account["account_id"]: _basis(account),
                        survivor_id: _basis(
                            original,
                            (
                                "parent_id",
                                "status",
                                "lifetime_revenue",
                                "outstanding_ar",
                                "duplicate_of_account",
                            )
                            if parent_wrong and branch == "chow"
                            else (
                                "parent_id",
                                "status",
                                "lifetime_revenue",
                                "outstanding_ar",
                                "chow_current_account",
                                "duplicate_of_account",
                            ),
                        ),
                    },
                    field_changes=[
                        {"field": "duplicate_of_account", "before": account.get("duplicate_of_account") or "", "after": json.dumps(target)},
                        {"field": "status", "before": account.get("status"), "after": "Inactive"},
                    ],
                )
            )
        )
    if not out:
        confirmed.append(
            {
                "name": facility.name,
                "slug": facility.slug,
                "account_id": survivor_id,
                "reason": why,
            }
        )
    return out


def _describe_body(body: dict) -> str:
    parts = []
    if "name" in body:
        parts.append("the CRM name is outdated")
    if "parent_id" in body:
        parts.append("the parent is not Bellhaven, and a direct re-parent is allowed")
    if "billing_zip" in body:
        parts.append("the ZIP does not match the website")
    if "billing_street" in body:
        parts.append("the street does not match the website after normalization")
    if "status" in body:
        parts.append("the account is Inactive even though the website still lists it")
    return "; ".join(parts) or "fields disagree with the website"


def _money_risk(account: dict, parent_wrong: bool, branch: str) -> str:
    if not parent_wrong:
        return ""
    if branch == "direct":
        return (
            f"Direct re-parent is allowed because revenue is {account.get('lifetime_revenue')} "
            f"and AR is {account.get('outstanding_ar')}. One of those is zero, so CHOW does not apply."
        )
    return ""


def _stale(account: dict, neighbors: list[dict]) -> Proposal:
    revenue = account.get("lifetime_revenue")
    ar = account.get("outstanding_ar")
    note = (
        "Not listed on the current Bellhaven website. Parent, revenue, and AR were not changed. "
        "Absence from the website is not treated as a closure or a sale."
    )
    if neighbors:
        described = "; ".join(
            f"{item.get('name')} ({item.get('account_id')}), parent {item.get('parent_name') or item.get('parent_id') or 'blank'}"
            for item in neighbors
        )
        note += f" Another CRM account is at the same address: {described}. No duplicate or CHOW link was proposed."
    body = {"status": "Needs Review", "note": note}
    key = f"stale:{account['account_id']}"
    risk = ""
    if (money(revenue) or 0) > 0 or (money(ar) or 0) > 0:
        risk = (
            f"This account has lifetime revenue {revenue} and outstanding AR {ar}. "
            "The proposal only sets Needs Review and a note. It does not inactivate, re-parent, or link it."
        )
    proposal = Proposal(
        key=key,
        category=STALE,
        confidence="medium",
        executable=True,
        title=f"Flag {account.get('name')} as not on the website",
        facility=None,
        accounts=[account],
        evidence=[
            f"{account.get('name')} is under Bellhaven at {account.get('billing_street')}, "
            f"{account.get('billing_city')} {account.get('billing_state')} {account.get('billing_zip')}.",
            "No website facility matched this normalized address, name, and phone.",
            "Website absence alone does not prove the community was sold or closed.",
        ],
        discrepancy="The account is an active Bellhaven child and is not on the public site.",
        proposed_change="PATCH status to Needs Review and set the note above. Parent and financial fields stay put.",
        reason="A conservative review flag is the supported disposition when the website no longer lists the community.",
        risk=risk,
        action={"type": "patch", "account_id": account["account_id"], "body": body},
        basis={account["account_id"]: _basis(account)},
        field_changes=_field_rows(account, body),
    )
    return _finish(proposal)
