from bellhaven.match import match_accounts
from bellhaven.models import Facility
from bellhaven.proposals import build_proposals
from bellhaven.store import connect, get_proposal, mark_applied, mark_rejected, start_run, sync_proposals

BELLHAVEN = "0015QAPLGS3FVYEEEM"
CEDAR = "001FWSQ30SFW6S7604"
MARIETTA = "001A34WFSUYHCRBLFT"
MARIETTA_CURRENT = "001F49761B31896CE5"
KETTERING_CARE = "001WR41PYNWXCAE2X4"
KETTERING_NURSING = "0016KTS1UAWBRXS09J"
KETTERING_CAMPUS = "001B7XZAA3AFALS9GP"
ASHTABULA = "001NXP9X46CWEPSLSV"
INACTIVE_COPY = "001MRT0REV0ARPHN01"


def _parent():
    return {
        "account_id": BELLHAVEN,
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
        "parent_id": kwargs.get("parent_id", BELLHAVEN),
        "parent_name": kwargs.get("parent_name", "Bellhaven"),
        "billing_street": kwargs.get("street", "3115 N Cole St"),
        "billing_city": kwargs.get("city", "Lima"),
        "billing_state": "OH",
        "billing_zip": kwargs.get("zip", "45801-4418"),
        "status": kwargs.get("status", "Active"),
        "phone": kwargs.get("phone", "(231) 539-3617"),
        "lifetime_revenue": kwargs.get("lifetime_revenue", 0),
        "outstanding_ar": kwargs.get("outstanding_ar", 0),
        "chow_current_account": kwargs.get("chow_current_account", ""),
        "duplicate_of_account": kwargs.get("duplicate_of_account", ""),
        "care_type": "Skilled Nursing",
        "note": "",
        "updated_at": kwargs.get("updated_at", None),
    }


def _facility(**kwargs):
    return Facility(
        slug=kwargs["slug"],
        url="https://analyst-assessment-production.up.railway.app/communities/" + kwargs["slug"],
        name=kwargs["name"],
        street=kwargs["street"],
        city=kwargs["city"],
        state="OH",
        zip=kwargs["zip"],
        phone=kwargs.get("phone", "(231) 539-3617"),
        administrator=kwargs.get("administrator", "Tricia Fitch"),
    )


def test_second_run_preserves_history_rejections_and_ambiguity(tmp_path):
    marietta = _facility(slug="bellhaven-of-marietta", name="Bellhaven of Marietta", street="805 Colegate Drive", city="Marietta", zip="45750")
    kettering = _facility(
        slug="bellhaven-of-kettering",
        name="Bellhaven of Kettering",
        street="3313 Wilmington Pike",
        city="Kettering",
        zip="45429",
        phone="(231) 269-5449",
        administrator="Priya Ashby",
    )
    ashtabula = _facility(
        slug="bellhaven-of-ashtabula",
        name="Bellhaven of Ashtabula",
        street="3156 W Prospect Rd",
        city="Ashtabula",
        zip="44004",
        phone="(260) 440-4975",
    )
    facilities = [marietta, kettering, ashtabula]
    before = [
        _parent(),
        _account(
            MARIETTA,
            name="Bellhaven of Marietta",
            parent_id=CEDAR,
            parent_name="Cedar Trail",
            street="805 Colegate Dr",
            city="Marietta",
            zip="45750-1842",
            lifetime_revenue="51,250.00",
            outstanding_ar="$3,800.00",
            updated_at=None,
        ),
        _account(KETTERING_CARE, name="Kettering Care Centre", street="3313 Wilmington Pike", city="Kettering", zip="45429", parent_id="001HBRV1EW9K2M4N7P", phone="(937) 293-4100"),
        _account(KETTERING_NURSING, name="Kettering Nursing", street="3313 Wilmington Pk", city="Kettering", zip="45429", parent_id="001HBRV1EW9K2M4N7P", phone="(937) 293-4101"),
        _account(KETTERING_CAMPUS, name="Kettering Senior Campus", street="3313 Wilmington Pike", city="Kettering", zip="45429", parent_id=CEDAR, phone="(937) 293-4102"),
        _account(ASHTABULA, name="Bellhaven of Ashtabula", street="PO Box 517", city="Ashtabula", zip="44004", phone="(260) 440-4975"),
    ]
    first, _ = build_proposals(match_accounts(facilities, before), [])
    keys = {item.key: item for item in first}
    assert any(item.action.get("type") == "chow" for item in first)
    assert any(item.action.get("type") == "manual_cluster" for item in first)
    street = keys[f"update:{ASHTABULA}"]
    assert street.action["body"]["billing_street"] == "3156 W Prospect Rd"

    after_write = [
        _parent(),
        _account(
            MARIETTA,
            name="Bellhaven of Marietta",
            parent_id=CEDAR,
            parent_name="Cedar Trail",
            street="805 Colegate Dr",
            city="Marietta",
            zip="45750-1842",
            lifetime_revenue="51,250.00",
            outstanding_ar="$3,800.00",
            chow_current_account=MARIETTA_CURRENT,
            updated_at="2026-11-02T19:14:33-05:00",
        ),
        _account(MARIETTA_CURRENT, name="Bellhaven of Marietta", street="805 Colegate Dr", city="Marietta", zip="45750"),
        _account(KETTERING_CARE, name="Kettering Care Centre", street="3313 Wilmington Pike", city="Kettering", zip="45429", parent_id="001HBRV1EW9K2M4N7P", phone="(937) 293-4100"),
        _account(KETTERING_NURSING, name="Kettering Nursing", street="3313 Wilmington Pk", city="Kettering", zip="45429", parent_id="001HBRV1EW9K2M4N7P", phone="(937) 293-4101"),
        _account(KETTERING_CAMPUS, name="Kettering Senior Campus", street="3313 Wilmington Pike", city="Kettering", zip="45429", parent_id=CEDAR, phone="(937) 293-4102"),
        _account(ASHTABULA, name="Bellhaven of Ashtabula", street="PO Box 517", city="Ashtabula", zip="44004", phone="(260) 440-4975"),
        _account(INACTIVE_COPY, name="Old Marietta", street="805 Colegate Dr", city="Marietta", zip="45750", status="Inactive", duplicate_of_account=MARIETTA_CURRENT),
    ]
    second, _ = build_proposals(match_accounts(facilities, after_write), [])
    second_types = {(item.key, item.action.get("type")) for item in second}
    assert (f"duplicate:{MARIETTA_CURRENT}", "duplicate") not in second_types
    assert not any(item.action.get("type") == "chow" for item in second)
    assert any(item.action.get("type") == "manual_cluster" and "kettering" in item.key for item in second)
    assert not any(item.action.get("type") == "duplicate" and item.action.get("loser_id") == INACTIVE_COPY for item in second)
    billed = next(account for account in after_write if account["account_id"] == MARIETTA)
    assert billed["lifetime_revenue"] == "51,250.00"
    assert billed["outstanding_ar"] == "$3,800.00"
    assert billed["parent_id"] == CEDAR
    assert next(account for account in after_write if account["account_id"] == MARIETTA_CURRENT)["status"] == "Active"

    conn = connect(tmp_path / "state.db")
    run_id = start_run(conn, "synthetic")
    sync_proposals(conn, [item.to_dict() for item in first], run_id)
    chow_key = next(item.key for item in first if item.action.get("type") == "chow")
    mark_applied(conn, chow_key, {"verified": True, "created": MARIETTA_CURRENT}, "approved")
    mark_rejected(conn, f"update:{ASHTABULA}", "keep the PO Box")
    later = start_run(conn, "synthetic-rerun")
    sync_proposals(conn, [item.to_dict() for item in second], later)
    assert get_proposal(conn, chow_key)["status"] == "applied"
    assert get_proposal(conn, f"update:{ASHTABULA}")["status"] == "rejected"
    assert get_proposal(conn, next(item.key for item in second if item.action.get("type") == "manual_cluster"))["status"] == "pending"
