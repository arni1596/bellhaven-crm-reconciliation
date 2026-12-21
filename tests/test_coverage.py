from bellhaven.coverage import coverage_table
from bellhaven.models import Facility

BELLHAVEN = "0015QAPLGS3FVYEEEM"
CEDAR = "001FWSQ30SFW6S7604"
LIMA = "001LMA3115NCOLE001"
LIMA_DUP = "001OWSSODUP1120WMA"
MARIETTA = "001A34WFSUYHCRBLFT"
MARIETTA_CURRENT = "001F49761B31896CE5"


def test_coverage_keeps_exceptions_visible():
    facility = Facility(
        slug="bellhaven-crossings-of-lima",
        url="https://analyst-assessment-production.up.railway.app/communities/bellhaven-crossings-of-lima",
        name="Bellhaven of Lima",
        street="3115 N. Cole Street",
        city="Lima",
        state="OH",
        zip="45801",
        administrator="Tricia Fitch",
    )
    accounts = [
        {
            "account_id": BELLHAVEN,
            "name": "Bellhaven Senior Living (Parent Account)",
            "billing_street": "",
            "billing_city": "",
            "billing_state": "",
            "status": "Active",
            "parent_id": "",
        },
        {
            "account_id": LIMA,
            "name": "Bellhaven of Lima",
            "billing_street": "3115 N Cole St",
            "billing_city": "Lima",
            "billing_state": "OH",
            "billing_zip": "45801-4418",
            "status": "Active",
            "parent_id": BELLHAVEN,
            "lifetime_revenue": 0,
            "outstanding_ar": 0,
            "chow_current_account": "",
            "duplicate_of_account": "",
            "updated_at": None,
        },
        {
            "account_id": MARIETTA,
            "name": "Bellhaven of Marietta",
            "billing_street": "805 Colegate Dr",
            "billing_city": "Marietta",
            "billing_state": "OH",
            "status": "Active",
            "parent_id": CEDAR,
            "lifetime_revenue": "51,250.00",
            "outstanding_ar": "$3,800.00",
            "chow_current_account": MARIETTA_CURRENT,
            "duplicate_of_account": "",
            "updated_at": "2026-11-02T19:14:33-05:00",
        },
        {
            "account_id": LIMA_DUP,
            "name": "Cedar Trail of Lima",
            "billing_street": "3115 N Cole St",
            "billing_city": "Lima",
            "billing_state": "OH",
            "status": "Inactive",
            "duplicate_of_account": LIMA,
            "chow_current_account": "",
            "parent_id": CEDAR,
            "lifetime_revenue": "-412.18",
            "outstanding_ar": "0.00",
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
