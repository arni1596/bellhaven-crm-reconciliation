"""Apply one approved proposal. Re-reads the CRM and will not write from stale evidence."""

from __future__ import annotations

import json

from .crm import CrmError
from .normalize import address_key, blank, money, requires_chow, zip5
from .proposals import ownership_branch
from .store import claim, get_proposal, log_operation, mark_applied, mark_failed, operations_for

PRESERVE_ON_CHOW = (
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
    "duplicate_of_account",
)


class StaleProposal(Exception):
    def __init__(self, drift: dict):
        self.drift = drift
        parts = [f"{field}: expected {pair['expected']!r}, live is {pair['actual']!r}" for field, pair in drift.items()]
        super().__init__("; ".join(parts))


class ApplyError(Exception):
    pass


def _same(field: str, left, right) -> bool:
    if field in {"lifetime_revenue", "outstanding_ar"}:
        return money(left) == money(right) and money(left) is not None
    return blank(left) == blank(right)


def _drift(current: dict, expected: dict, ignore: set[str] | None = None) -> dict:
    ignore = ignore or set()
    drift = {}
    for field, value in expected.items():
        if field in ignore:
            continue
        if not _same(field, current.get(field), value):
            drift[field] = {"expected": value, "actual": current.get(field)}
    return drift


def _verify(record: dict, expected: dict) -> dict:
    return _drift(record, expected)


def _created_id_from_log(conn, key: str) -> str | None:
    for row in operations_for(conn, key):
        if row["step"] != "create" or not row["response_json"]:
            continue
        body = json.loads(row["response_json"])
        if isinstance(body, dict) and body.get("account_id"):
            return body["account_id"]
    return None


def _search_created(client, payload: dict, old_id: str | None, key: str) -> dict | None:
    zip_code = payload.get("billing_zip") or ""
    try:
        accounts = client.list_accounts()
    except AttributeError:
        accounts = []
    matches = []
    for account in accounts:
        if old_id and account.get("account_id") == old_id:
            continue
        note = account.get("note") or ""
        identity = (
            account.get("name") == payload.get("name")
            and address_key(account.get("billing_street"), account.get("billing_city"), account.get("billing_state"))
            == address_key(payload.get("billing_street"), payload.get("billing_city"), payload.get("billing_state"))
            and zip5(account.get("billing_zip")) == zip5(zip_code)
            and blank(account.get("parent_id")) == blank(payload.get("parent_id"))
        )
        ours = key in note or account.get("created_by_candidate") is True
        if identity and ours:
            matches.append(account)
    if len(matches) > 1:
        raise ApplyError(
            f"{len(matches)} existing accounts already match this create. Resolve them before retrying. No new account was posted."
        )
    return matches[0] if matches else None


def _get_or_search_created(conn, client, key: str, payload: dict, old_id: str | None) -> dict | None:
    logged = _created_id_from_log(conn, key)
    if logged:
        try:
            return client.get_account(logged)
        except CrmError as exc:
            raise ApplyError(f"create was logged as {logged} but it cannot be read: {exc}") from exc
    return _search_created(client, payload, old_id, key)


def _create_once(conn, client, key: str, payload: dict, old_id: str | None) -> dict:
    existing = _get_or_search_created(conn, client, key, payload, old_id)
    if existing:
        mismatch = _verify(existing, {k: v for k, v in payload.items() if k != "note" or k in existing})
        # Note text must still identify this proposal when we reuse a row.
        note = existing.get("note") or ""
        if key not in note and existing.get("created_by_candidate") is not True:
            raise ApplyError(f"account {existing.get('account_id')} looks similar but is not marked as this create")
        serious = {k: v for k, v in mismatch.items() if k != "note"}
        if serious:
            raise ApplyError(f"existing account {existing.get('account_id')} does not match the create payload: {serious}")
        log_operation(conn, key, "create", "GET", f"/accounts/{existing['account_id']}", payload, existing, True, "reused")
        return existing
    try:
        response = client.create_account(payload)
    except CrmError as exc:
        log_operation(conn, key, "create", "POST", "/accounts", payload, None, False, str(exc))
        # The POST may have landed. Search once before anyone retries blindly.
        found = _search_created(client, payload, old_id, key)
        if found:
            log_operation(conn, key, "create", "GET", f"/accounts/{found['account_id']}", payload, found, True, "recovered after error")
            return found
        raise ApplyError(
            "Account creation failed and no matching account was found. Nothing was retried. "
            f"Inspect the CRM before running this again. {exc}"
        ) from exc
    new_id = response.get("account_id") if isinstance(response, dict) else None
    if not new_id:
        log_operation(conn, key, "create", "POST", "/accounts", payload, response if isinstance(response, dict) else {"raw": str(response)}, False, "no account_id")
        raise ApplyError(f"POST /accounts returned no account_id: {str(response)[:300]}")
    log_operation(conn, key, "create", "POST", "/accounts", payload, response, False)
    created = client.get_account(new_id)
    mismatch = {k: v for k, v in _verify(created, payload).items() if k != "note"}
    note_ok = key in (created.get("note") or "")
    if mismatch or not note_ok:
        log_operation(conn, key, "create-verify", "GET", f"/accounts/{new_id}", payload, created, False, json.dumps({"mismatch": mismatch, "note_ok": note_ok}))
        raise ApplyError(f"created {new_id} but GET did not match the payload: {mismatch or 'note missing proposal key'}")
    log_operation(conn, key, "create-verify", "GET", f"/accounts/{new_id}", payload, created, True)
    return created


def _check_basis(client, basis: dict, ignore: dict[str, set[str]] | None = None) -> dict[str, dict]:
    ignore = ignore or {}
    live = {}
    drift = {}
    for account_id, expected in basis.items():
        current = client.get_account(account_id)
        live[account_id] = current
        found = _drift(current, expected, ignore.get(account_id, set()))
        for field, pair in found.items():
            drift[f"{account_id}.{field}"] = pair
    if drift:
        raise StaleProposal(drift)
    return live


def apply_proposal(conn, client, key: str, note: str = "", survivor_id: str | None = None) -> dict:
    proposal = get_proposal(conn, key)
    if proposal is None:
        raise KeyError(key)
    if not claim(conn, key):
        current = get_proposal(conn, key)
        raise ApplyError(f"{key} is {current['status'] if current else 'missing'}, not open for approval")
    try:
        result = _dispatch(conn, client, proposal, survivor_id)
    except StaleProposal as exc:
        mark_failed(conn, key, str(exc), status="blocked_stale")
        raise
    except (ApplyError, CrmError) as exc:
        mark_failed(conn, key, str(exc), status="failed")
        raise
    mark_applied(conn, key, result, note)
    return result


def _dispatch(conn, client, proposal: dict, survivor_id: str | None) -> dict:
    action = proposal["action"]
    kind = action.get("type")
    if kind == "none":
        return {"wrote": False}
    if kind == "patch":
        return _patch(conn, client, proposal, action["account_id"], action["body"])
    if kind == "create":
        created = _create_once(conn, client, proposal["key"], action["body"], None)
        return {"wrote": True, "created": created["account_id"], "verified": True}
    if kind == "chow":
        return _chow(conn, client, proposal)
    if kind == "duplicate":
        return _duplicate(conn, client, proposal)
    if kind == "manual_cluster":
        if not survivor_id:
            raise ApplyError("Select the surviving account before approving this cluster.")
        return _manual(conn, client, proposal, survivor_id)
    raise ApplyError(f"unsupported action {kind}")


def _guard_parent_change(current: dict, body: dict) -> None:
    if "parent_id" not in body or blank(body["parent_id"]) == blank(current.get("parent_id")):
        return
    branch = ownership_branch(current.get("lifetime_revenue"), current.get("outstanding_ar"))
    if "lifetime_revenue" not in current or "outstanding_ar" not in current:
        branch = "hold"
    if branch == "chow":
        raise ApplyError(
            "Refusing a direct parent change. lifetime_revenue and outstanding_ar are both above zero. Use the CHOW proposal."
        )
    if branch == "hold":
        raise ApplyError("Refusing a parent change because revenue or AR is missing, negative, or unreadable.")


def _patch(conn, client, proposal: dict, account_id: str, body: dict) -> dict:
    live = _check_basis(client, proposal.get("basis") or {account_id: {}})
    current = live[account_id]
    _guard_parent_change(current, body)
    if all(_same(field, current.get(field), value) for field, value in body.items()):
        log_operation(conn, proposal["key"], "patch", "GET", f"/accounts/{account_id}", body, current, True, "already applied")
        return {"wrote": False, "already_applied": True, "account_id": account_id, "verified": True}
    try:
        response = client.update_account(account_id, body)
    except CrmError as exc:
        log_operation(conn, proposal["key"], "patch", "PATCH", f"/accounts/{account_id}", body, None, False, str(exc))
        raise
    log_operation(conn, proposal["key"], "patch", "PATCH", f"/accounts/{account_id}", body, response if isinstance(response, dict) else {}, False)
    refreshed = client.get_account(account_id)
    mismatch = _verify(refreshed, body)
    if mismatch:
        log_operation(conn, proposal["key"], "patch-verify", "GET", f"/accounts/{account_id}", body, refreshed, False, json.dumps(mismatch))
        raise ApplyError(f"PATCH was sent but GET does not show the change: {mismatch}")
    log_operation(conn, proposal["key"], "patch-verify", "GET", f"/accounts/{account_id}", body, refreshed, True)
    return {"wrote": True, "account_id": account_id, "verified": True, "operation": "patch"}


def _chow(conn, client, proposal: dict) -> dict:
    action = proposal["action"]
    old_id = action["old_account_id"]
    # Allow the CHOW pointer to already name the account this proposal created.
    try:
        live = _check_basis(client, proposal["basis"], {old_id: {"chow_current_account"}})
    except StaleProposal:
        current = client.get_account(old_id)
        logged = _created_id_from_log(conn, proposal["key"])
        if not logged or blank(current.get("chow_current_account")) != logged:
            raise
        live = {old_id: current}
    current = live[old_id]
    if "lifetime_revenue" not in current or "outstanding_ar" not in current:
        raise ApplyError("CHOW refused: revenue or AR is missing on the fresh read.")
    if not requires_chow(current.get("lifetime_revenue"), current.get("outstanding_ar")):
        raise StaleProposal(
            {
                "billing": {
                    "expected": "lifetime_revenue > 0 and outstanding_ar > 0",
                    "actual": f"revenue {current.get('lifetime_revenue')}, AR {current.get('outstanding_ar')}",
                }
            }
        )
    before = {field: current.get(field) for field in PRESERVE_ON_CHOW}
    existing_link = blank(current.get("chow_current_account"))
    if existing_link:
        linked = client.get_account(existing_link)
        payload = action["create"]
        same_identity = (
            linked.get("name") == payload.get("name")
            and address_key(linked.get("billing_street"), linked.get("billing_city"), linked.get("billing_state"))
            == address_key(payload.get("billing_street"), payload.get("billing_city"), payload.get("billing_state"))
            and blank(linked.get("parent_id")) == blank(payload.get("parent_id"))
        )
        if not same_identity:
            raise ApplyError(
                f"{old_id} already points chow_current_account at {existing_link}, which is not the Bellhaven successor. No account was created."
            )
        log_operation(conn, proposal["key"], "create", "GET", f"/accounts/{existing_link}", payload, linked, True, "existing chow link")
        _assert_preserved(current, before)
        return {"wrote": False, "already_applied": True, "created": existing_link, "old_account_id": old_id, "verified": True}
    created = _create_once(conn, client, proposal["key"], action["create"], old_id)
    new_id = created["account_id"]
    if blank(current.get("chow_current_account")) == new_id:
        _assert_preserved(client.get_account(old_id), before)
        return {"wrote": False, "already_applied": True, "created": new_id, "old_account_id": old_id, "verified": True}
    if blank(current.get("chow_current_account")):
        raise ApplyError(
            f"{old_id} is already linked to {current.get('chow_current_account')}, not {new_id}. No second account will be created."
        )
    link = {"chow_current_account": new_id}
    try:
        response = client.update_account(old_id, link)
    except CrmError as exc:
        log_operation(conn, proposal["key"], "link", "PATCH", f"/accounts/{old_id}", link, None, False, str(exc))
        raise ApplyError(
            f"Created {new_id} but could not set chow_current_account. Retry this approval. The create will be reused, not repeated. {exc}"
        ) from exc
    log_operation(conn, proposal["key"], "link", "PATCH", f"/accounts/{old_id}", link, response if isinstance(response, dict) else {}, False)
    refreshed = client.get_account(old_id)
    if blank(refreshed.get("chow_current_account")) != new_id:
        raise ApplyError(f"link PATCH did not stick. {old_id} chow_current_account is {refreshed.get('chow_current_account')!r}")
    _assert_preserved(refreshed, before)
    log_operation(conn, proposal["key"], "link-verify", "GET", f"/accounts/{old_id}", link, refreshed, True)
    return {"wrote": True, "created": new_id, "old_account_id": old_id, "verified": True}


def _assert_preserved(refreshed: dict, before: dict) -> None:
    changed = _drift(refreshed, before)
    if changed:
        raise ApplyError(f"CHOW link changed fields that must stay on the historical account: {changed}")


def _resolve_survivor(client, target: dict) -> dict:
    if "survivor_id" in target:
        survivor = client.get_account(target["survivor_id"])
    elif "successor_of" in target:
        original = client.get_account(target["successor_of"])
        linked = blank(original.get("chow_current_account"))
        if not linked:
            raise ApplyError(
                f"CHOW successor for {target['successor_of']} is not linked yet. Approve the CHOW proposal first."
            )
        survivor = client.get_account(linked)
    else:
        raise ApplyError(f"duplicate target is invalid: {target}")
    if survivor.get("status") != "Active" or blank(survivor.get("duplicate_of_account")):
        raise ApplyError(f"survivor {survivor.get('account_id')} is not an active primary account")
    return survivor


def _duplicate(conn, client, proposal: dict) -> dict:
    action = proposal["action"]
    loser_id = action["loser_id"]
    live = _check_basis(client, proposal["basis"])
    loser = live[loser_id]
    if requires_chow(loser.get("lifetime_revenue"), loser.get("outstanding_ar")) or (money(loser.get("lifetime_revenue")) or 0) > 0 or (money(loser.get("outstanding_ar")) or 0) > 0:
        raise ApplyError("Refusing to inactivate an account with revenue or outstanding AR. That would bypass CHOW.")
    survivor = _resolve_survivor(client, action["target"])
    if survivor["account_id"] == loser_id:
        raise ApplyError(
            f"Refusing to inactivate {loser_id}. It is the current CHOW account, not a duplicate of itself."
        )
    body = {"duplicate_of_account": survivor["account_id"], "status": "Inactive"}
    if blank(loser.get("duplicate_of_account")) == survivor["account_id"] and loser.get("status") == "Inactive":
        return {"wrote": False, "already_applied": True, "account_id": loser_id, "duplicate_of_account": survivor["account_id"], "verified": True}
    try:
        response = client.update_account(loser_id, body)
    except CrmError as exc:
        log_operation(conn, proposal["key"], "duplicate", "PATCH", f"/accounts/{loser_id}", body, None, False, str(exc))
        raise
    log_operation(conn, proposal["key"], "duplicate", "PATCH", f"/accounts/{loser_id}", body, response if isinstance(response, dict) else {}, False)
    refreshed = client.get_account(loser_id)
    mismatch = _verify(refreshed, body)
    if mismatch:
        raise ApplyError(f"duplicate PATCH did not verify: {mismatch}")
    if blank(refreshed.get("parent_id")) != blank(loser.get("parent_id")) or money(refreshed.get("lifetime_revenue")) != money(loser.get("lifetime_revenue")):
        raise ApplyError("duplicate update changed parent or revenue")
    log_operation(conn, proposal["key"], "duplicate-verify", "GET", f"/accounts/{loser_id}", body, refreshed, True)
    return {"wrote": True, "account_id": loser_id, "duplicate_of_account": survivor["account_id"], "verified": True}


def _manual(conn, client, proposal: dict, survivor_id: str) -> dict:
    members = proposal["action"]["member_ids"]
    if survivor_id not in members:
        raise ApplyError("selected survivor is not in this cluster")
    live = _check_basis(client, proposal["basis"])
    for account in live.values():
        branch = ownership_branch(account.get("lifetime_revenue"), account.get("outstanding_ar"))
        if "lifetime_revenue" not in account or "outstanding_ar" not in account or branch == "hold":
            raise ApplyError("cluster financials changed or are unreadable; rerun the pipeline")
        if (money(account.get("lifetime_revenue")) or 0) > 0 or (money(account.get("outstanding_ar")) or 0) > 0:
            raise ApplyError("a clustered account now has financial history; rerun the pipeline instead of guessing a survivor")
    facility = proposal["facility"]
    survivor = live[survivor_id]
    body = {}
    if blank(survivor.get("name")) != facility["name"]:
        body["name"] = facility["name"]
    if blank(survivor.get("parent_id")) != proposal["action"]["parent_id"]:
        body["parent_id"] = proposal["action"]["parent_id"]
    if zip5(survivor.get("billing_zip")) != zip5(facility.get("zip")):
        body["billing_zip"] = facility["zip"]
    results = []
    if body:
        results.append(_patch(conn, client, {**proposal, "basis": {survivor_id: proposal["basis"][survivor_id]}}, survivor_id, body))
    for member_id in members:
        if member_id == survivor_id:
            continue
        loser = client.get_account(member_id)
        if (money(loser.get("lifetime_revenue")) or 0) > 0 or (money(loser.get("outstanding_ar")) or 0) > 0:
            raise ApplyError(f"refusing to inactivate {member_id} because it has financial history")
        dup_body = {"duplicate_of_account": survivor_id, "status": "Inactive"}
        if blank(loser.get("duplicate_of_account")) == survivor_id and loser.get("status") == "Inactive":
            results.append({"account_id": member_id, "already_applied": True})
            continue
        response = client.update_account(member_id, dup_body)
        log_operation(conn, proposal["key"], f"duplicate:{member_id}", "PATCH", f"/accounts/{member_id}", dup_body, response if isinstance(response, dict) else {}, False)
        refreshed = client.get_account(member_id)
        mismatch = _verify(refreshed, dup_body)
        if mismatch:
            raise ApplyError(f"duplicate verify failed for {member_id}: {mismatch}")
        log_operation(conn, proposal["key"], f"duplicate-verify:{member_id}", "GET", f"/accounts/{member_id}", dup_body, refreshed, True)
        results.append({"account_id": member_id, "duplicate_of_account": survivor_id, "verified": True})
    return {"wrote": True, "survivor_id": survivor_id, "results": results, "verified": True}
