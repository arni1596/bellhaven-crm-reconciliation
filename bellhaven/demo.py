"""Run a fictional read-only review through the existing reconciliation pipeline."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .crm import FixtureCrm
from .models import Facility
from .pipeline import run


def demo():
    accounts = [
        {"account_id": "PARENT", "name": "Bellhaven Senior Living (Parent Account)", "billing_street": ""},
        {"account_id": "BILLED", "name": "Fictional Ash Grove Care", "parent_id": "PRIOR",
         "parent_name": "Fictional former owner", "billing_street": "10 Example Avenue",
         "billing_city": "Example City", "billing_state": "OH", "billing_zip": "00001",
         "status": "Active", "lifetime_revenue": 2400, "outstanding_ar": 120},
    ]
    facility = Facility(slug="example", url="https://example.test/example", name="Fictional Ash Grove Care",
                        street="10 Example Avenue", city="Example City", state="OH", zip="00001")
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
