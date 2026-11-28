"""Link website facilities to CRM accounts. Address is the identity signal."""

from __future__ import annotations

from dataclasses import dataclass, field

from .models import Facility
from .normalize import (
    address_key,
    blank,
    distinctive_tokens,
    is_po_box,
    loose_name,
    name_ratio,
    names_equal,
    phone_digits,
    zip5,
)


class MatchError(RuntimeError):
    pass


@dataclass
class FacilityMatch:
    facility: Facility
    method: str
    accounts: list[dict] = field(default_factory=list)
    near_misses: list[dict] = field(default_factory=list)


@dataclass
class MatchIndex:
    matches: list[FacilityMatch]
    parent: dict
    assigned_ids: set[str]
    stale_accounts: list[dict]
    colocated: dict[str, list[dict]]


def find_bellhaven_parent(accounts: list[dict]) -> dict:
    hits = []
    for account in accounts:
        if not blank(account.get("billing_street")):
            name = loose_name(account.get("name"))
            if "bellhaven" in name and "parent" in name:
                hits.append(account)
    if len(hits) != 1:
        found = [account.get("name") for account in hits]
        raise MatchError(f"expected one Bellhaven parent account, found {len(hits)}: {found}")
    return hits[0]


def _near_misses(facility: Facility, accounts: list[dict], skip: set[str]) -> list[dict]:
    found = []
    facility_tokens = distinctive_tokens(facility.name)
    for account in accounts:
        if account["account_id"] in skip or not blank(account.get("billing_street")):
            continue
        ratio = name_ratio(facility.name, account.get("name"))
        same_loose = names_equal(facility.name, account.get("name"))
        same_city = (account.get("billing_city") or "").strip().lower() == facility.city.strip().lower()
        same_state = (account.get("billing_state") or "").strip().lower() == facility.state.strip().lower()
        shared = facility_tokens & distinctive_tokens(account.get("name"))
        if same_loose or (same_city and same_state and (ratio >= 0.62 or len(shared) >= 2 or (len(shared) == 1 and ratio >= 0.45))):
            found.append(
                {
                    "account_id": account["account_id"],
                    "name": account.get("name"),
                    "billing_street": account.get("billing_street"),
                    "billing_city": account.get("billing_city"),
                    "billing_state": account.get("billing_state"),
                    "billing_zip": account.get("billing_zip"),
                    "parent_name": account.get("parent_name"),
                    "name_ratio": round(ratio, 3),
                    "why": "same normalized name" if same_loose else "similar name in the same city at a different street",
                }
            )
    found.sort(key=lambda item: item["name_ratio"], reverse=True)
    return found[:5]


def match_accounts(facilities: list[Facility], accounts: list[dict]) -> MatchIndex:
    parent = find_bellhaven_parent(accounts)
    by_address: dict[str, list[dict]] = {}
    for account in accounts:
        street = account.get("billing_street")
        if not blank(street) or is_po_box(street):
            continue
        by_address.setdefault(
            address_key(street, account.get("billing_city"), account.get("billing_state")),
            [],
        ).append(account)

    facility_addresses: dict[str, list[Facility]] = {}
    for facility in facilities:
        facility_addresses.setdefault(address_key(facility.street, facility.city, facility.state), []).append(facility)

    assigned: set[str] = set()
    matches: list[FacilityMatch] = []
    for facility in facilities:
        key = address_key(facility.street, facility.city, facility.state)
        if len(facility_addresses[key]) > 1:
            matches.append(FacilityMatch(facility, "ambiguous_shared_website_address"))
            continue
        group = list(by_address.get(key, []))
        if group:
            for account in group:
                assigned.add(account["account_id"])
            matches.append(FacilityMatch(facility, "exact_address", group))
            continue
        people = []
        for account in accounts:
            if not blank(account.get("billing_street")):
                continue
            if account["account_id"] in assigned:
                continue
            same_place = (
                (account.get("billing_city") or "").strip().lower() == facility.city.strip().lower()
                and (account.get("billing_state") or "").strip().lower() == facility.state.strip().lower()
                and zip5(account.get("billing_zip")) == zip5(facility.zip)
                and names_equal(account.get("name"), facility.name)
            )
            if not same_place:
                continue
            phones_agree = phone_digits(account.get("phone")) and phone_digits(account.get("phone")) == phone_digits(facility.phone)
            if is_po_box(account.get("billing_street")) and phones_agree:
                people.append(account)
            elif is_po_box(account.get("billing_street")):
                people.append(account)
        if len(people) == 1 and phone_digits(people[0].get("phone")) == phone_digits(facility.phone) and phone_digits(facility.phone):
            assigned.add(people[0]["account_id"])
            matches.append(FacilityMatch(facility, "same_people_po_box", people))
        elif people:
            matches.append(FacilityMatch(facility, "ambiguous_name_place", people))
        else:
            misses = _near_misses(facility, accounts, assigned)
            matches.append(FacilityMatch(facility, "unmatched", [], misses))

    stale = []
    colocated: dict[str, list[dict]] = {}
    parent_id = parent["account_id"]
    for account in accounts:
        if not blank(account.get("billing_street")):
            continue
        if account["account_id"] in assigned:
            continue
        if account.get("parent_id") != parent_id and "bellhaven" not in loose_name(account.get("name")):
            continue
        if account.get("parent_id") != parent_id:
            continue
        stale.append(account)
        key = address_key(account.get("billing_street"), account.get("billing_city"), account.get("billing_state"))
        neighbors = [
            other
            for other in accounts
            if other["account_id"] != account["account_id"]
            and blank(other.get("billing_street"))
            and address_key(other.get("billing_street"), other.get("billing_city"), other.get("billing_state")) == key
        ]
        if neighbors:
            colocated[account["account_id"]] = neighbors
    return MatchIndex(matches, parent, assigned, stale, colocated)
