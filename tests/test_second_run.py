"""SYNTHETIC second run. No network and no CRM token."""

from bellhaven.match import match_accounts
from bellhaven.models import Facility
from bellhaven.proposals import build_proposals
from bellhaven.store import connect, get_proposal, mark_applied, mark_rejected, start_run, sync_proposals


def _parent():
    return {
        "account_id": "PARENT",
        "name": "Bellhaven Senior Living (Parent Account)",
        "parent_id": "",
        "parent_name": "",
        "billing_street": "",
        "billing_city": "",
        "billing_state": "",
        "billing_zip": "",
        "status": "Active",
        "phone": "",
        "lifetime_revenue": 0,
        "outstanding_ar": 0,
        "chow_current_account": "",
        "duplicate_of_account": "",
    }


def _account(account_id, **kwargs):
    return {
        "account_id": account_id,
        "name": kwargs.get("name", account_id),
        "parent_id": kwargs.get("parent_id", "PARENT"),
        "parent_name": kwargs.get("parent_name", "Bellhaven"),
        "billing_street": kwargs.get("street", "1 Main St"),
        "billing_city": kwargs.get("city", "Lima"),
        "billing_state": "OH",
        "billing_zip": kwargs.get("zip", "45801"),
        "status": kwargs.get("status", "Active"),
        "phone": kwargs.get("phone", "(555) 010-0000"),
        "lifetime_revenue": kwargs.get("lifetime_revenue", 0),
        "outstanding_ar": kwargs.get("outstanding_ar", 0),
        "chow_current_account": kwargs.get("chow_current_account", ""),
        "duplicate_of_account": kwargs.get("duplicate_of_account", ""),
        "care_type": "Skilled Nursing",
        "note": "",
    }


def _facility(**kwargs):
    return Facility(
        slug=kwargs["slug"],
        url="https://example.test/" + kwargs["slug"],
        name=kwargs["name"],
        street=kwargs["street"],
        city=kwargs["city"],
        state="OH",
        zip=kwargs["zip"],
        phone=kwargs.get("phone", "(555) 010-0000"),
        administrator=kwargs.get("administrator", "Ada"),
    )


def test_second_run_preserves_history_rejections_and_ambiguity(tmp_path):
    marietta = _facility(slug="marietta", name="Bellhaven of Marietta", street="805 Colegate Dr", city="Marietta", zip="45750")
    kettering = _facility(
        slug="kettering",
        name="Bellhaven of Kettering",
        street="3313 Wilmington Pike",
        city="Kettering",
        zip="45429",
        phone="(231) 269-5449",
        administrator="Priya Ashby",
    )
    ashtabula = _facility(
        slug="ashtabula",
        name="Bellhaven of Ashtabula",
        street="3156 W Prospect Rd",
        city="Ashtabula",
        zip="44004",
        phone="(260) 440-4975",
    )
    facilities = [marietta, kettering, ashtabula]
    before = [
        _parent(),
        _account("BILLED", name="Bellhaven of Marietta", parent_id="CEDAR", parent_name="Cedar Trail", street="805 Colegate Dr", city="Marietta", zip="45750", lifetime_revenue=51250, outstanding_ar=3800),
        _account("K1", name="Kettering Care Centre", street="3313 Wilmington Pike", city="Kettering", zip="45429", parent_id="OTHER", phone="(555) 111-1111"),
        _account("K2", name="Kettering Nursing", street="3313 Wilmington Pike", city="Kettering", zip="45429", parent_id="OTHER", phone="(555) 222-2222"),
        _account("K3", name="Kettering Senior Campus", street="3313 Wilmington Pike", city="Kettering", zip="45429", parent_id="CEDAR", phone="(555) 333-3333"),
        _account("ASH", name="Bellhaven of Ashtabula", street="PO Box 517", city="Ashtabula", zip="44004", phone="(260) 440-4975"),
    ]
    first, _ = build_proposals(match_accounts(facilities, before), [])
    keys = {item.key: item for item in first}
    assert any(item.action.get("type") == "chow" for item in first)
    assert any(item.action.get("type") == "manual_cluster" for item in first)
    street = keys["update:ASH"]
    assert street.action["body"]["billing_street"] == "3156 W Prospect Rd"

    after_write = [
        _parent(),
        _account(
            "BILLED",
            name="Bellhaven of Marietta",
            parent_id="CEDAR",
            parent_name="Cedar Trail",
            street="805 Colegate Dr",
            city="Marietta",
            zip="45750",
            lifetime_revenue=51250,
            outstanding_ar=3800,
            chow_current_account="NEW",
        ),
        _account("NEW", name="Bellhaven of Marietta", street="805 Colegate Dr", city="Marietta", zip="45750"),
        _account("K1", name="Kettering Care Centre", street="3313 Wilmington Pike", city="Kettering", zip="45429", parent_id="OTHER", phone="(555) 111-1111"),
        _account("K2", name="Kettering Nursing", street="3313 Wilmington Pike", city="Kettering", zip="45429", parent_id="OTHER", phone="(555) 222-2222"),
        _account("K3", name="Kettering Senior Campus", street="3313 Wilmington Pike", city="Kettering", zip="45429", parent_id="CEDAR", phone="(555) 333-3333"),
        _account("ASH", name="Bellhaven of Ashtabula", street="PO Box 517", city="Ashtabula", zip="44004", phone="(260) 440-4975"),
        _account("COPY", name="Old Marietta", street="805 Colegate Dr", city="Marietta", zip="45750", status="Inactive", duplicate_of_account="NEW"),
    ]
    second, _ = build_proposals(match_accounts(facilities, after_write), [])
    second_types = {(item.key, item.action.get("type")) for item in second}
    assert ("duplicate:NEW", "duplicate") not in second_types
    assert not any(item.action.get("type") == "chow" for item in second)
    assert any(item.action.get("type") == "manual_cluster" and "kettering" in item.key for item in second)
    assert not any(item.action.get("type") == "duplicate" and item.action.get("loser_id") == "COPY" for item in second)
    billed = next(account for account in after_write if account["account_id"] == "BILLED")
    assert billed["lifetime_revenue"] == 51250
    assert billed["outstanding_ar"] == 3800
    assert billed["parent_id"] == "CEDAR"
    assert next(account for account in after_write if account["account_id"] == "NEW")["status"] == "Active"

    conn = connect(tmp_path / "state.db")
    run_id = start_run(conn, "synthetic")
    sync_proposals(conn, [item.to_dict() for item in first], run_id)
    chow_key = next(item.key for item in first if item.action.get("type") == "chow")
    mark_applied(conn, chow_key, {"verified": True, "created": "NEW"}, "approved")
    mark_rejected(conn, "update:ASH", "keep the PO Box")
    later = start_run(conn, "synthetic-rerun")
    sync_proposals(conn, [item.to_dict() for item in second], later)
    assert get_proposal(conn, chow_key)["status"] == "applied"
    assert get_proposal(conn, "update:ASH")["status"] == "rejected"
    assert get_proposal(conn, next(item.key for item in second if item.action.get("type") == "manual_cluster"))["status"] == "pending"
