"""SYNTHETIC fixtures. Contact reviews never describe a CRM write."""

from bellhaven.contacts import administrator_reviews
from bellhaven.models import Facility


def _facility(**kwargs):
    return Facility(
        slug=kwargs.get("slug", "bellhaven-of-lima"),
        url="https://example.test/x",
        name=kwargs.get("name", "Bellhaven of Lima"),
        street=kwargs.get("street", "1 Main St"),
        city="Lima",
        state="OH",
        zip="45801",
        phone="(555) 010-0000",
        administrator=kwargs.get("administrator", "Ada Quinn"),
    )


def _parent():
    return {
        "account_id": "PARENT",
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
        "parent_id": kwargs.get("parent_id", "PARENT"),
        "billing_street": kwargs.get("billing_street", "1 Main St"),
        "billing_city": "Lima",
        "billing_state": "OH",
        "billing_zip": "45801",
        "status": kwargs.get("status", "Active"),
        "phone": "(555) 010-0000",
        "chow_current_account": kwargs.get("chow_current_account", ""),
        "duplicate_of_account": kwargs.get("duplicate_of_account", ""),
        "lifetime_revenue": 0,
        "outstanding_ar": 0,
    }


def test_matching_administrator_creates_no_review():
    contacts = [{"contact_id": "C1", "account_id": "KEEP", "name": "Ada Quinn", "title": "Administrator", "is_active": True}]
    reviews = administrator_reviews([_facility()], [_parent(), _account("KEEP")], contacts)
    assert reviews == []


def test_missing_administrator_is_not_a_write():
    reviews = administrator_reviews([_facility()], [_parent(), _account("KEEP")], [])
    assert len(reviews) == 1
    assert reviews[0].executable is False
    assert reviews[0].action == {"type": "none", "review": "contact"}
    assert "not an active administrator" in reviews[0].discrepancy


def test_contact_left_on_inactive_duplicate_is_review_only():
    contacts = [
        {"contact_id": "C1", "account_id": "KEEP", "name": "Ada Quinn", "title": "Administrator", "is_active": True},
        {"contact_id": "C2", "account_id": "OLD", "name": "Prior Admin", "title": "Administrator", "is_active": True},
    ]
    accounts = [
        _parent(),
        _account("KEEP"),
        _account("OLD", name="Old Lima", status="Inactive", duplicate_of_account="KEEP"),
    ]
    reviews = administrator_reviews([_facility()], accounts, contacts)
    assert len(reviews) == 1
    assert reviews[0].executable is False
    assert reviews[0].action["type"] == "none"
    assert "OLD" in reviews[0].key


def test_ambiguous_cluster_does_not_assign_a_contact():
    facility = _facility(slug="kettering", name="Bellhaven of Kettering", street="3313 Wilmington Pike", administrator="Priya Ashby")
    accounts = [
        _parent(),
        _account("A", name="Kettering Care Centre", billing_street="3313 Wilmington Pike"),
        _account("B", name="Kettering Nursing", billing_street="3313 Wilmington Pike"),
        _account("C", name="Kettering Senior Campus", billing_street="3313 Wilmington Pike"),
    ]
    reviews = administrator_reviews([facility], accounts, [])
    assert reviews == []
