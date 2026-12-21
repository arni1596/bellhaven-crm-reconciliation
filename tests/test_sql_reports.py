import sqlite3

import pytest

from bellhaven.reporting import load_reporting, run_report_file

BELLHAVEN = "0015QAPLGS3FVYEEEM"
CEDAR = "001FWSQ30SFW6S7604"
MISSING_PARENT = "0016KTS1UAWBRXS09J"
NAMED_OTHER = "001LMA4RVN47000AR0"
KETTERING_CARE = "001WR41PYNWXCAE2X4"
KETTERING_CAMPUS = "001B7XZAA3AFALS9GP"
MARIETTA = "001A34WFSUYHCRBLFT"
MARIETTA_CURRENT = "001F49761B31896CE5"
TIFFIN = "001U6RW32TY0WSXZZB"
TIFFIN_MISSING = "0018E9B38FC64A0A12"
MONROE_KEEP = "001MNR0750STEWARTR"
MONROE_DUP = "001MNR0DUP750STWRD"
SELF_DUP = "001SELFDUPL00P0001"
SANDUSKY_REVIEW = "001SNDSK2715CLMBSA"
SANDUSKY_NEIGHBOR = "001SNDSK2715CLMBSB"
MISSING_CREATE = "001C00000000000099"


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
    bellhaven = _account(BELLHAVEN, name="Bellhaven Senior Living (Parent Account)")
    cedar = _account(CEDAR, name="Cedar Trail Communities (Parent Account)")
    missing = _account(
        MISSING_PARENT,
        name="Kettering Nursing & Rehabilitation",
        billing_street="3313 Wilmington Pike",
        billing_city="Kettering",
        billing_state="OH",
        parent_id="",
    )
    named = _account(
        NAMED_OTHER,
        name="Bellhaven Crossings of Lima",
        billing_street="3115 N Cole St",
        billing_city="Lima",
        billing_state="OH",
        parent_id=CEDAR,
        parent_name="Cedar Trail Communities (Parent Account)",
        lifetime_revenue="-412.18",
        outstanding_ar="1,240.55",
    )
    ambiguous_a = _account(KETTERING_CARE, name="Kettering Care Centre", billing_street="3313 Wilmington Pike", billing_city="Kettering", billing_state="OH")
    ambiguous_b = _account(KETTERING_CAMPUS, name="Kettering Senior Campus", billing_street="3313 Wilmington Pk", billing_city="Kettering", billing_state="OH", parent_id=CEDAR)
    historical = _account(
        MARIETTA,
        name="Bellhaven of Marietta",
        billing_street="805 Colegate Dr",
        billing_city="Marietta",
        billing_state="OH",
        parent_id=CEDAR,
        lifetime_revenue="51,250.00",
        outstanding_ar="$3,800.00",
        chow_current_account=MARIETTA_CURRENT,
    )
    successor = _account(
        MARIETTA_CURRENT,
        name="Bellhaven of Marietta",
        billing_street="805 Colegate Drive",
        billing_city="Marietta",
        billing_state="OH",
        parent_id=BELLHAVEN,
    )
    broken = _account(
        TIFFIN,
        name="Bellhaven of Tiffin",
        billing_street="45 St Lawrence Dr",
        billing_city="Tiffin",
        billing_state="OH",
        parent_id=CEDAR,
        lifetime_revenue="84,000.00",
        outstanding_ar="$12,400.00",
        chow_current_account=TIFFIN_MISSING,
    )
    survivor = _account(MONROE_KEEP, name="Bellhaven Gardens of Monroe", billing_street="750 Stewart Rd", billing_city="Monroe", billing_state="MI", parent_id=BELLHAVEN)
    loser = _account(
        MONROE_DUP,
        name="Monroe Gardens",
        billing_street="750 Stewart Road",
        billing_city="Monroe",
        billing_state="MI",
        parent_id=CEDAR,
        status="Inactive",
        duplicate_of_account=MONROE_KEEP,
    )
    self_dup = _account(
        SELF_DUP,
        name="Bellhaven of Lima",
        billing_street="2222 Gallia St",
        billing_city="Portsmouth",
        billing_state="OH",
        duplicate_of_account=SELF_DUP,
    )
    review = _account(
        SANDUSKY_REVIEW,
        name="Bellhaven of Sandusky",
        billing_street="2715 Columbus Ave",
        billing_city="Sandusky",
        billing_state="OH",
        status="Needs Review",
        parent_id=BELLHAVEN,
        lifetime_revenue="130,000.00",
        outstanding_ar="$5,200.00",
    )
    neighbor = _account(
        SANDUSKY_NEIGHBOR,
        name="Sandusky Care Center",
        billing_street="2715 Columbus Avenue",
        billing_city="Sandusky",
        billing_state="OH",
        parent_id=CEDAR,
    )
    before_historical = _account(
        MARIETTA,
        billing_street="805 Colegate Dr",
        billing_city="Marietta",
        billing_state="OH",
        parent_id=CEDAR,
        lifetime_revenue="51,250.00",
        outstanding_ar="$3,800.00",
    )
    before_broken = _account(
        TIFFIN,
        billing_street="45 St Lawrence Dr",
        billing_city="Tiffin",
        billing_state="OH",
        parent_id=CEDAR,
        lifetime_revenue="84,000.00",
        outstanding_ar="$12,400.00",
    )
    after = [bellhaven, cedar, missing, named, ambiguous_a, ambiguous_b, historical, successor, broken, survivor, loser, self_dup, review, neighbor]
    conn = sqlite3.connect(":memory:")
    load_reporting(
        conn,
        before=[before_historical, before_broken],
        after=after,
        proposals=[
            {"key": "manual:bellhaven-of-kettering", "status": "pending", "title": "Choose a survivor", "action": {"type": "manual_cluster"}},
            {"key": "create:bellhaven-of-batavia", "status": "applied", "title": "Create", "action": {"type": "create"}, "created_account_id": MISSING_CREATE, "verified": True},
        ],
        decisions=[
            {"id": 1, "proposal_key": "manual:bellhaven-of-kettering", "action": "reconsider", "note": "", "created_at": None},
            {"id": 2, "proposal_key": "create:bellhaven-of-batavia", "action": "apply", "note": "partial refund posted as -$412.18", "created_at": "2026-03-14T18:22:07-05:00"},
        ],
        source="sandbox extract",
        extracted_at="2026-03-14T18:22:07-05:00",
    )
    return conn


def _index(rows, key):
    return {row[key]: row for row in rows}


def test_sql_reports_detect_the_fixture_failures():
    conn = _db()
    stored = list(conn.execute("SELECT id, created_at FROM decisions ORDER BY id"))
    assert stored[0][1] == ""
    assert stored[1][1] == "2026-03-14T18:22:07-05:00"

    reconciliation = run_report_file(conn, "reconciliation.sql")
    classes = _index(reconciliation[0], "operation_class")
    assert classes["created_account"]["operations"] == 1
    discrepancy = {row["created_account_id"] for row in reconciliation[2]}
    assert MISSING_CREATE in discrepancy
    queue = {(row["queue"], row["item_id"]) for row in reconciliation[3]}
    assert ("unresolved_proposal", "manual:bellhaven-of-kettering") in queue
    assert ("needs_review_account", SANDUSKY_REVIEW) in queue

    ownership = run_report_file(conn, "ownership_quality.sql")
    missing = _index(ownership[0], "account_id")
    assert missing[MISSING_PARENT]["parent_check"] == "missing_parent"
    unexpected = _index(ownership[1], "account_id")
    assert NAMED_OTHER in unexpected
    assert MARIETTA not in unexpected

    risks = run_report_file(conn, "duplicate_risks.sql")
    pairs = {(row["account_id"], row["pair_class"]) for row in risks[0]}
    assert (KETTERING_CARE, "active_ambiguous") in pairs
    assert (KETTERING_CAMPUS, "active_ambiguous") in pairs
    assert (MARIETTA, "valid_chow_pair") in pairs
    assert (MARIETTA_CURRENT, "valid_chow_pair") in pairs
    assert (MONROE_DUP, "recorded_duplicate") in pairs
    assert (MONROE_KEEP, "recorded_survivor") in pairs
    assert (SANDUSKY_REVIEW, "human_review") in pairs
    assert (SANDUSKY_NEIGHBOR, "human_review") in pairs
    assert (SELF_DUP, "self_duplicate") not in pairs
    self_links = _index(risks[1], "account_id")
    assert self_links[SELF_DUP]["pair_class"] == "self_duplicate"

    chow = _index(run_report_file(conn, "chow_integrity.sql")[0], "historical_id")
    assert chow[MARIETTA]["revenue_unchanged"] == "PASS"
    assert chow[MARIETTA]["ar_unchanged"] == "PASS"
    assert chow[MARIETTA]["parent_retained"] == "PASS"
    assert chow[MARIETTA]["successor_is_bellhaven"] == "PASS"
    assert chow[MARIETTA]["successor_not_duplicate"] == "PASS"
    assert chow[MARIETTA]["not_self"] == "PASS"
    assert chow[TIFFIN]["successor_exists"] == "FAIL"

    summary = _index(run_report_file(conn, "executive_summary.sql")[0], "metric")
    assert summary["ambiguous_active_locations"]["value"] == 1
    assert summary["unresolved_proposals"]["value"] == 1
    assert summary["chow_balances_preserved"]["value"] == 1


def test_duplicate_account_id_in_one_snapshot_is_rejected():
    conn = sqlite3.connect(":memory:")
    row = _account(MARIETTA, name="Bellhaven of Marietta", billing_street="805 Colegate Dr", billing_city="Marietta", billing_state="OH")
    with pytest.raises(sqlite3.IntegrityError):
        load_reporting(
            conn,
            before=[],
            after=[row, dict(row)],
            proposals=[],
            decisions=[],
            source="sandbox extract",
            extracted_at="2026-03-14T18:22:07-05:00",
        )
