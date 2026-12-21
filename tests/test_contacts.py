from bellhaven.contacts import administrator_reviews
from bellhaven.models import Facility

BELLHAVEN = "0015QAPLGS3FVYEEEM"
LIMA = "001LMA3115NCOLE001"
LIMA_DUP = "001OWSSODUP1120WMA"
KETTERING_CARE = "001WR41PYNWXCAE2X4"
KETTERING_NURSING = "0016KTS1UAWBRXS09J"
KETTERING_CAMPUS = "001B7XZAA3AFALS9GP"


def _facility(**kwargs):
    return Facility(
        slug=kwargs.get("slug", "bellhaven-crossings-of-lima"),
        url="https://analyst-assessment-production.up.railway.app/communities/bellhaven-crossings-of-lima",
        name=kwargs.get("name", "Bellhaven of Lima"),
        street=kwargs.get("street", "3115 N. Cole Street"),
        city=kwargs.get("city", "Lima"),
        state="OH",
        zip=kwargs.get("zip", "45801"),
        phone="(231) 539-3617",
        administrator=kwargs.get("administrator", "Tricia Fitch"),
    )


def _parent():
    return {
        "account_id": BELLHAVEN,
        "name": "Bellhaven Senior Living (Parent Account)",
        "parent_id": "",
        "billing_street": "",
        "billing_city": "",
        "billing_state": "",
        "billing_zip": "",
        "status": "Active",
    }


def _account(account_id, **kwargs):
    return {
        "account_id": account_id,
        "name": kwargs.get("name", "Bellhaven of Lima"),
        "parent_id": kwargs.get("parent_id", BELLHAVEN),
        "billing_street": kwargs.get("billing_street", "3115 N Cole St"),
        "billing_city": kwargs.get("billing_city", "Lima"),
        "billing_state": "OH",
        "billing_zip": kwargs.get("billing_zip", "45801-4418"),
        "status": kwargs.get("status", "Active"),
        "phone": "(231) 539-3617",
        "chow_current_account": kwargs.get("chow_current_account", ""),
        "duplicate_of_account": kwargs.get("duplicate_of_account", ""),
        "lifetime_revenue": 0,
        "outstanding_ar": 0,
        "updated_at": kwargs.get("updated_at", None),
    }


def test_matching_administrator_creates_no_review():
    contacts = [{"contact_id": "003TRC1AF1TCH0001", "account_id": LIMA, "name": "Tricia Fitch", "title": "Administrator", "is_active": True}]
    reviews = administrator_reviews([_facility()], [_parent(), _account(LIMA)], contacts)
    assert reviews == []


def test_missing_administrator_is_not_a_write():
    reviews = administrator_reviews([_facility()], [_parent(), _account(LIMA, updated_at=None)], [])
    assert len(reviews) == 1
    assert reviews[0].executable is False
    assert reviews[0].action == {"type": "none", "review": "contact"}
    assert "not an active administrator" in reviews[0].discrepancy


def test_contact_left_on_inactive_duplicate_is_review_only():
    contacts = [
        {"contact_id": "003TRC1AF1TCH0001", "account_id": LIMA, "name": "Tricia Fitch", "title": "Administrator", "is_active": True},
        {"contact_id": "003PR10RADM1N0002", "account_id": LIMA_DUP, "name": "Dale Amato", "title": "Administrator", "is_active": True},
    ]
    accounts = [
        _parent(),
        _account(LIMA),
        _account(LIMA_DUP, name="Cedar Trail of Lima", status="Inactive", duplicate_of_account=LIMA, updated_at="2026-03-14T18:22:07-05:00"),
    ]
    reviews = administrator_reviews([_facility()], accounts, contacts)
    assert len(reviews) == 1
    assert reviews[0].executable is False
    assert reviews[0].action["type"] == "none"
    assert LIMA_DUP in reviews[0].key


def test_ambiguous_cluster_does_not_assign_a_contact():
    facility = _facility(
        slug="bellhaven-of-kettering",
        name="Bellhaven of Kettering",
        street="3313 Wilmington Pike",
        city="Kettering",
        zip="45429",
        administrator="Priya Ashby",
    )
    accounts = [
        _parent(),
        _account(KETTERING_CARE, name="Kettering Care Centre", billing_street="3313 Wilmington Pike", billing_city="Kettering", billing_zip="45429"),
        _account(KETTERING_NURSING, name="Kettering Nursing", billing_street="3313 Wilmington Pk", billing_city="Kettering", billing_zip="45429"),
        _account(KETTERING_CAMPUS, name="Kettering Senior Campus", billing_street="3313 Wilmington Pike", billing_city="Kettering", billing_zip="45429"),
    ]
    reviews = administrator_reviews([facility], accounts, [])
    assert reviews == []
