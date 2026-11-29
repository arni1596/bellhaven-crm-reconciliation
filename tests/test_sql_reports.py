"""SYNTHETIC TEST DATA. These rows are not CRM results."""

import sqlite3

from bellhaven.reporting import load_reporting, run_report_file


def _account(account_id, **kwargs):
    return {
        "account_id": account_id,
        "name": kwargs.get("name", account_id),
        "parent_id": kwargs.get("parent_id", ""),
        "parent_name": kwargs.get("parent_name", ""),
        "billing_street": kwargs.get("billing_street", ""),
        "billing_city": kwargs.get("billing_city", ""),
        "billing_state": kwargs.get("billing_state", ""),
        "billing_zip": kwargs.get("billing_zip", ""),
        "status": kwargs.get("status", "Active"),
        "lifetime_revenue": kwargs.get("lifetime_revenue", 0),
        "outstanding_ar": kwargs.get("outstanding_ar", 0),
        "chow_current_account": kwargs.get("chow_current_account", ""),
        "duplicate_of_account": kwargs.get("duplicate_of_account", ""),
    }


def _db():
    bellhaven = _account("BELL", name="Bellhaven Senior Living (Parent Account)")
    cedar = _account("CEDAR", name="Cedar Trail Communities (Parent Account)")
    missing = _account("SYN-MISSING", name="Bellhaven of Nowhere", billing_street="1 Missing St", billing_city="Lima", billing_state="OH", parent_id="")
    named = _account(
        "SYN-NAMED",
        name="Bellhaven of Nowhere Else",
        billing_street="2 Other St",
        billing_city="Lima",
        billing_state="OH",
        parent_id="CEDAR",
        parent_name="Cedar Trail Communities (Parent Account)",
    )
    ambiguous_a = _account("SYN-AMB-1", name="One", billing_street="3313 Wilmington Pike", billing_city="Kettering", billing_state="OH")
    ambiguous_b = _account("SYN-AMB-2", name="Two", billing_street="3313 Wilmington Pk", billing_city="Kettering", billing_state="OH", parent_id="CEDAR")
    historical = _account(
        "SYN-HIST",
        name="Historical",
        billing_street="805 Colegate Dr",
        billing_city="Marietta",
        billing_state="OH",
        parent_id="CEDAR",
        lifetime_revenue=100,
        outstanding_ar=5,
        chow_current_account="SYN-NEW",
    )
    successor = _account(
        "SYN-NEW",
        name="Current",
        billing_street="805 Colegate Drive",
        billing_city="Marietta",
        billing_state="OH",
        parent_id="BELL",
    )
    broken = _account(
        "SYN-BROKEN",
        name="Broken",
        billing_street="45 St Lawrence Dr",
        billing_city="Tiffin",
        billing_state="OH",
        parent_id="CEDAR",
        lifetime_revenue=80,
        outstanding_ar=4,
        chow_current_account="SYN-GONE",
    )
    survivor = _account("SYN-SURV", name="Survivor", billing_street="750 Stewart Rd", billing_city="Monroe", billing_state="MI", parent_id="BELL")
    loser = _account(
        "SYN-LOSER",
        name="Loser",
        billing_street="750 Stewart Road",
        billing_city="Monroe",
        billing_state="MI",
        parent_id="CEDAR",
        status="Inactive",
        duplicate_of_account="SYN-SURV",
    )
    self_dup = _account(
        "SYN-SELF",
        name="Self",
        billing_street="9 Loop St",
        billing_city="Lima",
        billing_state="OH",
        duplicate_of_account="SYN-SELF",
    )
    review = _account(
        "SYN-REVIEW",
        name="Review",
        billing_street="2715 Columbus Ave",
        billing_city="Sandusky",
        billing_state="OH",
        status="Needs Review",
        parent_id="BELL",
    )
    neighbor = _account(
        "SYN-NEIGHBOR",
        name="Neighbor",
        billing_street="2715 Columbus Avenue",
        billing_city="Sandusky",
        billing_state="OH",
        parent_id="CEDAR",
    )
    before_historical = _account(
        "SYN-HIST",
        billing_street="805 Colegate Dr",
        billing_city="Marietta",
        billing_state="OH",
        parent_id="CEDAR",
        lifetime_revenue=100,
        outstanding_ar=5,
    )
    before_broken = _account(
        "SYN-BROKEN",
        billing_street="45 St Lawrence Dr",
        billing_city="Tiffin",
        billing_state="OH",
        parent_id="CEDAR",
        lifetime_revenue=80,
        outstanding_ar=4,
    )
    after = [bellhaven, cedar, missing, named, ambiguous_a, ambiguous_b, historical, successor, broken, survivor, loser, self_dup, review, neighbor]
    conn = sqlite3.connect(":memory:")
    load_reporting(
        conn,
        before=[before_historical, before_broken],
        after=after,
        proposals=[
            {"key": "manual:synthetic-conflict", "status": "pending", "title": "Choose a survivor", "action": {"type": "manual_cluster"}},
            {"key": "create:missing-result", "status": "applied", "title": "Create", "action": {"type": "create"}, "created_account_id": "SYN-NOT-IN-EXTRACT", "verified": True},
        ],
        decisions=[{"id": 1, "proposal_key": "manual:synthetic-conflict", "action": "reconsider", "note": "", "created_at": "2026-01-01T00:00:00+00:00"}],
        source="SYNTHETIC TEST DATA",
        extracted_at="2026-01-01T00:00:00+00:00",
    )
    return conn


def _index(rows, key):
    return {row[key]: row for row in rows}


def test_sql_reports_detect_the_fixture_failures():
    conn = _db()
    reconciliation = run_report_file(conn, "reconciliation.sql")
    classes = _index(reconciliation[0], "operation_class")
    assert classes["created_account"]["operations"] == 1
    discrepancy = {row["created_account_id"] for row in reconciliation[2]}
    assert "SYN-NOT-IN-EXTRACT" in discrepancy
    queue = {(row["queue"], row["item_id"]) for row in reconciliation[3]}
    assert ("unresolved_proposal", "manual:synthetic-conflict") in queue
    assert ("needs_review_account", "SYN-REVIEW") in queue

    ownership = run_report_file(conn, "ownership_quality.sql")
    missing = _index(ownership[0], "account_id")
    assert missing["SYN-MISSING"]["parent_check"] == "missing_parent"
    unexpected = _index(ownership[1], "account_id")
    assert "SYN-NAMED" in unexpected
    assert "SYN-HIST" not in unexpected

    risks = run_report_file(conn, "duplicate_risks.sql")
    pairs = {(row["account_id"], row["pair_class"]) for row in risks[0]}
    assert ("SYN-AMB-1", "active_ambiguous") in pairs
    assert ("SYN-AMB-2", "active_ambiguous") in pairs
    assert ("SYN-HIST", "valid_chow_pair") in pairs
    assert ("SYN-NEW", "valid_chow_pair") in pairs
    assert ("SYN-LOSER", "recorded_duplicate") in pairs
    assert ("SYN-SURV", "recorded_survivor") in pairs
    assert ("SYN-REVIEW", "human_review") in pairs
    assert ("SYN-NEIGHBOR", "human_review") in pairs
    assert ("SYN-SELF", "self_duplicate") not in pairs
    self_links = _index(risks[1], "account_id")
    assert self_links["SYN-SELF"]["pair_class"] == "self_duplicate"

    chow = _index(run_report_file(conn, "chow_integrity.sql")[0], "historical_id")
    assert chow["SYN-HIST"]["revenue_unchanged"] == "PASS"
    assert chow["SYN-HIST"]["ar_unchanged"] == "PASS"
    assert chow["SYN-HIST"]["parent_retained"] == "PASS"
    assert chow["SYN-HIST"]["successor_is_bellhaven"] == "PASS"
    assert chow["SYN-HIST"]["successor_not_duplicate"] == "PASS"
    assert chow["SYN-HIST"]["not_self"] == "PASS"
    assert chow["SYN-BROKEN"]["successor_exists"] == "FAIL"

    summary = _index(run_report_file(conn, "executive_summary.sql")[0], "metric")
    assert summary["ambiguous_active_locations"]["value"] == 1
    assert summary["unresolved_proposals"]["value"] == 1
    assert summary["chow_balances_preserved"]["value"] == 1
