import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .crm import FixtureCrm
from .models import Facility
from .pipeline import run


def demo():
    accounts = [
        {
            "account_id": "0015QAPLGS3FVYEEEM",
            "name": "Bellhaven Senior Living (Parent Account)",
            "billing_street": "",
        },
        {
            "account_id": "001A34WFSUYHCRBLFT",
            "name": "Bellhaven of Marietta",
            "parent_id": "001FWSQ30SFW6S7604",
            "parent_name": "Cedar Trail Communities",
            "billing_street": "805 Colegate Dr",
            "billing_city": "Marietta",
            "billing_state": "OH",
            "billing_zip": "45750-1842",
            "status": "Active",
            "lifetime_revenue": "51,250.00",
            "outstanding_ar": "$3,800.00",
            "updated_at": None,
            "chow_current_account": "",
            "duplicate_of_account": "",
        },
        {
            "account_id": "001U6RW32TY0WSXZZB",
            "name": "Bellhaven of Tiffin",
            "parent_id": "001FWSQ30SFW6S7604",
            "parent_name": "Cedar Trail Communities",
            "billing_street": "45 St Lawrence Dr",
            "billing_city": "Tiffin",
            "billing_state": "OH",
            "billing_zip": "44883",
            "status": "Active",
            "lifetime_revenue": "-412.18",
            "outstanding_ar": "1,240.55",
            "updated_at": "2026-03-14T18:22:07-05:00",
            "chow_current_account": "",
            "duplicate_of_account": "",
        },
    ]
    facility = Facility(
        slug="bellhaven-of-marietta",
        url="https://analyst-assessment-production.up.railway.app/communities/bellhaven-of-marietta",
        name="Bellhaven of Marietta",
        street="805 Colegate Drive",
        city="Marietta",
        state="OH",
        zip="45750",
        phone="(614) 337-1967",
        administrator="Rosa Dietz",
    )
    with TemporaryDirectory(prefix="bellhaven-demo-") as work:
        directory = Path(work)
        fixture = directory / "accounts.json"
        fixture.write_text(json.dumps(accounts), encoding="utf-8")
        result = run(directory / "review.sqlite", FixtureCrm(fixture), [facility], source="synthetic demo")
        return {"mode": "synthetic", "fixture_can_write": False,
                "findings": [{k: v for k, v in finding.items() if k != "executable"}
                             for finding in result["open"]]}


if __name__ == "__main__":
    print(json.dumps(demo(), indent=2))
