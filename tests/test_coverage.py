"""SYNTHETIC coverage counts. No completion percentage."""

from bellhaven.coverage import coverage_table
from bellhaven.models import Facility


def test_coverage_keeps_exceptions_visible():
    facility = Facility(
        slug="lima",
        url="https://example.test/lima",
        name="Bellhaven of Lima",
        street="1 Main St",
        city="Lima",
        state="OH",
        zip="45801",
        administrator="Ada Quinn",
    )
    accounts = [
        {
            "account_id": "PARENT",
            "name": "Bellhaven Senior Living (Parent Account)",
            "billing_street": "",
            "billing_city": "",
            "billing_state": "",
            "status": "Active",
            "parent_id": "",
        },
        {
            "account_id": "KEEP",
            "name": "Bellhaven of Lima",
            "billing_street": "1 Main St",
            "billing_city": "Lima",
            "billing_state": "OH",
            "billing_zip": "45801",
            "status": "Active",
            "parent_id": "PARENT",
            "lifetime_revenue": 0,
            "outstanding_ar": 0,
            "chow_current_account": "",
            "duplicate_of_account": "",
        },
        {
            "account_id": "BILLED",
            "name": "Bellhaven of Marietta",
            "billing_street": "805 Colegate Dr",
            "billing_city": "Marietta",
            "billing_state": "OH",
            "status": "Active",
            "parent_id": "CEDAR",
            "lifetime_revenue": 51250,
            "outstanding_ar": 3800,
            "chow_current_account": "NEW",
            "duplicate_of_account": "",
        },
        {
            "account_id": "OLD",
            "name": "Old Lima",
            "billing_street": "1 Main St",
            "billing_city": "Lima",
            "billing_state": "OH",
            "status": "Inactive",
            "duplicate_of_account": "KEEP",
            "chow_current_account": "",
            "parent_id": "CEDAR",
            "lifetime_revenue": 0,
            "outstanding_ar": 0,
        },
    ]
    proposals = [
        {"status": "applied", "operation_class": "created_account", "action": {"type": "create"}},
        {"status": "rejected", "action": {"type": "patch"}},
        {"status": "pending", "action": {"type": "manual_cluster"}},
    ]
    rows = {row["metric"]: row for row in coverage_table([facility], accounts, [], proposals)}
    assert rows["website_facilities"]["count"] == 1
    assert rows["matched_facilities"]["count"] == 1
    assert rows["created_account_operations"]["count"] == 1
    assert rows["financially_protected_accounts"]["count"] == 1
    assert rows["duplicate_markers"]["count"] == 1
    assert rows["contact_reviews"]["count"] == 1
    assert rows["approved_operations"]["count"] == 1
    assert rows["rejections"]["count"] == 1
    assert rows["outstanding_exceptions"]["count"] == 2
    assert "percent" not in " ".join(row["meaning"] for row in rows.values()).lower()
