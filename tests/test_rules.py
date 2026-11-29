import json
from pathlib import Path

import pytest

from bellhaven.apply import ApplyError, StaleProposal, apply_proposal
from bellhaven.match import match_accounts
from bellhaven.models import Facility
from bellhaven.normalize import money, requires_chow
from bellhaven.proposals import build_proposals, ownership_branch
from bellhaven.scrape import parse_detail, parse_homepage_count, parse_listing, scrape
from bellhaven.store import connect, get_proposal, list_proposals, mark_applied, mark_rejected, sync_proposals, start_run

ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / "tests" / "fixtures" / "crm_seed.json"


def test_chow_boundaries():
    assert requires_chow(1, 1) is True
    assert requires_chow(0.01, 0.01) is True
    assert requires_chow(100, 0) is False
    assert requires_chow(0, 50) is False
    assert requires_chow(0, 0) is False
    assert requires_chow("0", "0.00") is False
    assert requires_chow("", None) is False
    assert requires_chow("n/a", 10) is True
    assert requires_chow(-1, 10) is False
    assert ownership_branch(-1, 10) == "hold"
    assert ownership_branch("n/a", 10) == "hold"
    assert ownership_branch(10, 0) == "direct"
    assert ownership_branch(0, 10) == "direct"
    assert ownership_branch(10, 10) == "chow"
    assert money(None) == 0


def test_listing_parser_counts_pages_and_detail():
    listing = """
    <html><body><div class="wrap"><p>Page 1 of 3 · 2 communities listed</p>
    <div class="card"><h3><a href="/communities/bellhaven-of-maplewood">Bellhaven of Maplewood</a></h3></div>
    <div class="card"><h3><a href="/communities/bellhaven-of-wooster">Bellhaven of Wooster</a></h3></div>
    <div class="pager"><a href="/communities?page=2">Next →</a></div></div></body></html>
    """
    slugs, nxt, count = parse_listing(listing)
    assert slugs == ["/communities/bellhaven-of-maplewood", "/communities/bellhaven-of-wooster"]
    assert nxt == "/communities?page=2"
    assert count == 2
    detail = """
    <html><body><div class="wrap"><h1>Bellhaven of Maplewood</h1>
    <dl class="detail">
      <dt>Address</dt><dd>210 Orchard Lane<br>Maplewood, OH 44280</dd>
      <dt>Care Offerings</dt><dd><span class="badge">Assisted Living</span></dd>
      <dt>Administrator</dt><dd>Nadia Duval</dd>
      <dt>Phone</dt><dd>(614) 250-9447</dd>
    </dl></div></body></html>
    """
    facility = parse_detail(detail, "/communities/bellhaven-of-maplewood", "https://example.test", True)
    assert facility.street == "210 Orchard Lane"
    assert facility.zip == "44280"
    assert facility.care_offerings == ("Assisted Living",)
    assert parse_homepage_count("<html><body><p>Today we proudly serve 35 communities and growing.</p></body></html>") == 35


def test_scrape_includes_homepage_only_facility():
    pages = {
        "/": '<html><body><p>serve 2 communities</p><a href="/communities/bellhaven-meadows-of-findlay">Findlay</a></body></html>',
        "/communities": """
            <html><body><p>1 communities listed</p>
            <div class="card"><h3><a href="/communities/bellhaven-of-lima">Lima</a></h3></div>
            </body></html>
        """,
        "/about": "<html><body><p>About</p></body></html>",
        "/communities/bellhaven-of-lima": """
            <html><body><div class="wrap"><h1>Bellhaven Crossings of Lima</h1>
            <dl class="detail"><dt>Address</dt><dd>3115 N Cole St<br>Lima, OH 45801</dd>
            <dt>Care Offerings</dt><dd><span class="badge">Assisted Living</span></dd></dl></div></body></html>
        """,
        "/communities/bellhaven-meadows-of-findlay": """
            <html><body><div class="wrap"><h1>Bellhaven Meadows of Findlay</h1>
            <dl class="detail"><dt>Address</dt><dd>1800 N Blanchard St<br>Findlay, OH 45840</dd>
            <dt>Care Offerings</dt><dd><span class="badge">Assisted Living</span><span class="badge">Memory Support</span></dd></dl></div></body></html>
        """,
    }
    facilities = scrape(lambda path: pages[path], "https://example.test")
    assert [item.name for item in facilities] == ["Bellhaven Crossings of Lima", "Bellhaven Meadows of Findlay"]
    assert facilities[1].in_directory is False
    assert facilities[1].care_offerings == ("Assisted Living", "Memory Support")


def _account(**kwargs):
    base = {
        "account_id": kwargs["account_id"],
        "name": kwargs.get("name", "Facility"),
        "parent_id": kwargs.get("parent_id", "PARENT"),
        "parent_name": kwargs.get("parent_name", "Other"),
        "billing_street": kwargs.get("billing_street", "1 Main St"),
        "billing_city": kwargs.get("billing_city", "Lima"),
        "billing_state": kwargs.get("billing_state", "OH"),
        "billing_zip": kwargs.get("billing_zip", "45801"),
        "care_type": "Skilled Nursing",
        "status": kwargs.get("status", "Active"),
        "phone": kwargs.get("phone", "(555) 010-0000"),
        "lifetime_revenue": kwargs.get("lifetime_revenue", 0),
        "outstanding_ar": kwargs.get("outstanding_ar", 0),
        "chow_current_account": kwargs.get("chow_current_account", ""),
        "duplicate_of_account": kwargs.get("duplicate_of_account", ""),
        "note": "",
        "created_by_candidate": False,
    }
    return base


def _parent():
    return _account(
        account_id="PARENT",
        name="Bellhaven Senior Living (Parent Account)",
        parent_id="",
        parent_name="",
        billing_street="",
        billing_city="",
        billing_state="",
        billing_zip="",
    )


def _facility(**kwargs):
    return Facility(
        slug=kwargs.get("slug", "bellhaven-of-lima"),
        url="https://example.test/communities/x",
        name=kwargs.get("name", "Bellhaven of Lima"),
        street=kwargs.get("street", "1 Main St"),
        city=kwargs.get("city", "Lima"),
        state=kwargs.get("state", "OH"),
        zip=kwargs.get("zip", "45801"),
        care_offerings=("Assisted Living",),
        phone=kwargs.get("phone", "(555) 010-0000"),
        administrator="Ada",
    )


def _kinds(facilities, accounts):
    proposals, confirmed = build_proposals(match_accounts(facilities, accounts), [])
    return proposals, confirmed


def test_exact_match_is_confirmed_and_similar_names_are_not():
    good = _account(account_id="GOOD", name="Bellhaven of Lima", parent_id="PARENT", parent_name="Bellhaven")
    lookalike = _account(
        account_id="ALIKE",
        name="Bellhaven of Lima Heights",
        billing_street="99 Other St",
        parent_id="OTHER",
        parent_name="Other",
    )
    proposals, confirmed = _kinds([_facility()], [_parent(), good, lookalike])
    assert proposals == []
    assert confirmed[0]["account_id"] == "GOOD"


def test_outdated_name_wrong_parent_missing_and_stale():
    renamed = _account(account_id="OLD", name="Sunny Acres", parent_id="PARENT", parent_name="Bellhaven", billing_street="8 Willow Creek Ln", billing_city="Portage", billing_state="MI", billing_zip="49024")
    wrong_parent = _account(account_id="MOVE", name="Bellhaven of Lima", parent_id="HARBOR", parent_name="Harborview", lifetime_revenue=10, outstanding_ar=0)
    missing = _facility(slug="bellhaven-of-batavia", name="Bellhaven of Batavia", street="2000 Hospital Dr", city="Batavia", zip="45103")
    stale = _account(account_id="GONE", name="Bellhaven of Coldwater", parent_id="PARENT", billing_street="90 N Michigan Ave", billing_city="Coldwater", billing_state="MI", billing_zip="49036")
    facilities = [
        _facility(slug="willow", name="Bellhaven Willow Creek", street="8 Willow Creek Lane", city="Portage", state="MI", zip="49024"),
        _facility(),
        missing,
    ]
    proposals, _confirmed = _kinds(facilities, [_parent(), renamed, wrong_parent, stale])
    by_key = {item.key: item for item in proposals}
    assert by_key["update:OLD"].action["body"]["name"] == "Bellhaven Willow Creek"
    assert "parent_id" not in by_key["update:OLD"].action["body"]
    assert by_key["update:MOVE"].action["body"] == {"parent_id": "PARENT"}
    assert by_key["update:MOVE"].category == "High-confidence match with a required correction"
    assert by_key["create:bellhaven-of-batavia"].action["type"] == "create"
    assert by_key["stale:GONE"].action["body"]["status"] == "Needs Review"
    assert "closure" in by_key["stale:GONE"].action["body"]["note"] or "not treated as a closure" in by_key["stale:GONE"].action["body"]["note"]


def test_similar_name_different_street_creates_instead_of_reparenting():
    other = _account(
        account_id="MARKET",
        name="Union Square Senior Living",
        billing_street="240 Market St",
        billing_city="New Albany",
        billing_state="OH",
        billing_zip="43054",
        parent_id="OTHER",
    )
    facility = _facility(
        slug="bellhaven-at-union-square",
        name="Bellhaven at Union Square",
        street="118 Union Square Dr",
        city="New Albany",
        zip="43054",
    )
    proposals, _confirmed = _kinds([facility], [_parent(), other])
    assert len(proposals) == 1
    assert proposals[0].action["type"] == "create"
    assert proposals[0].action["body"]["parent_id"] == "PARENT"
    assert "MARKET" not in json.dumps(proposals[0].action)


def test_duplicate_keeps_financial_record_and_chow_when_both_balances_positive():
    billed = _account(
        account_id="BILLED",
        name="Old Marietta",
        parent_id="CEDAR",
        parent_name="Cedar Trail",
        lifetime_revenue=51250,
        outstanding_ar=3800,
        phone="(111) 111-1111",
    )
    pretty = _account(
        account_id="PRETTY",
        name="Bellhaven of Lima",
        parent_id="PARENT",
        parent_name="Bellhaven",
        lifetime_revenue=0,
        outstanding_ar=0,
        phone="(555) 010-0000",
    )
    proposals, _confirmed = _kinds([_facility(name="Bellhaven of Lima")], [_parent(), billed, pretty])
    by_type = {item.action["type"]: item for item in proposals}
    assert by_type["chow"].action["old_account_id"] == "BILLED"
    assert by_type["duplicate"].action["loser_id"] == "PRETTY"
    assert by_type["duplicate"].action["target"] == {"successor_of": "BILLED"}
    assert "BILLED" not in [item.action.get("loser_id") for item in proposals]


def test_zero_ar_reparents_directly_even_with_revenue():
    account = _account(account_id="LIMA", name="Bellhaven of Lima", parent_id="HARBOR", lifetime_revenue=47000, outstanding_ar=0)
    proposals, _ = _kinds([_facility()], [_parent(), account])
    assert proposals[0].action == {"type": "patch", "account_id": "LIMA", "body": {"parent_id": "PARENT"}}


def test_zero_revenue_reparents_directly_with_open_ar():
    account = _account(account_id="LIMA", name="Bellhaven of Lima", parent_id="HARBOR", lifetime_revenue=0, outstanding_ar=15)
    proposals, _ = _kinds([_facility()], [_parent(), account])
    assert proposals[0].action["type"] == "patch"
    assert proposals[0].action["body"]["parent_id"] == "PARENT"


def test_negative_or_missing_financials_do_not_move_parent():
    negative = _account(account_id="NEG", name="Bellhaven of Lima", parent_id="HARBOR", lifetime_revenue=-5, outstanding_ar=10)
    proposals, _ = _kinds([_facility()], [_parent(), negative])
    assert proposals[0].executable is False
    assert proposals[0].action["type"] == "none"
    missing = _account(account_id="MISS", name="Bellhaven of Lima", parent_id="HARBOR", lifetime_revenue=10, outstanding_ar=10)
    del missing["outstanding_ar"]
    proposals, _ = _kinds([_facility()], [_parent(), missing])
    assert proposals[0].executable is False


def test_ambiguous_po_box_without_phone_does_not_create():
    po = _account(
        account_id="PO",
        name="Bellhaven of Ashtabula",
        parent_id="PARENT",
        billing_street="PO Box 517",
        billing_city="Ashtabula",
        billing_state="OH",
        billing_zip="44004",
        phone="(260) 000-0000",
    )
    facility = _facility(
        slug="bellhaven-of-ashtabula",
        name="Bellhaven of Ashtabula",
        street="3156 W Prospect Rd",
        city="Ashtabula",
        zip="44004",
        phone="(260) 440-4975",
    )
    proposals, _ = _kinds([facility], [_parent(), po])
    assert proposals[0].category == "Ambiguous possible match"
    assert proposals[0].executable is False


def test_po_box_with_matching_phone_proposes_street_update():
    po = _account(
        account_id="PO",
        name="Bellhaven of Ashtabula",
        parent_id="PARENT",
        billing_street="P.O. Box 517",
        billing_city="Ashtabula",
        billing_state="OH",
        billing_zip="44004",
        phone="(260) 440-4975",
    )
    facility = _facility(
        slug="bellhaven-of-ashtabula",
        name="Bellhaven of Ashtabula",
        street="3156 W Prospect Rd",
        city="Ashtabula",
        zip="44004",
        phone="(260) 440-4975",
    )
    proposals, _ = _kinds([facility], [_parent(), po])
    assert proposals[0].action["body"]["billing_street"] == "3156 W Prospect Rd"


class MemoryCrm:
    def __init__(self, accounts):
        self.accounts = {row["account_id"]: dict(row) for row in accounts}
        self.creates = 0
        self.patches = []
        self.fail_patch = False
        self.commit_then_fail = False
        self.fail_before_commit = False

    def list_accounts(self):
        return [dict(row) for row in self.accounts.values()]

    def list_contacts(self):
        return []

    def get_account(self, account_id):
        from bellhaven.crm import CrmError

        if account_id not in self.accounts:
            raise CrmError(f"missing {account_id}")
        return dict(self.accounts[account_id])

    def create_account(self, payload):
        from bellhaven.crm import CrmError

        new_id = f"NEW{self.creates + 1:04d}"
        self.accounts[new_id] = {
            "account_id": new_id,
            "name": payload["name"],
            "parent_id": payload["parent_id"],
            "parent_name": "Bellhaven Senior Living (Parent Account)",
            "billing_street": payload["billing_street"],
            "billing_city": payload["billing_city"],
            "billing_state": payload["billing_state"],
            "billing_zip": payload["billing_zip"],
            "care_type": payload.get("care_type", ""),
            "status": payload.get("status", "Active"),
            "phone": payload.get("phone", ""),
            "lifetime_revenue": 0,
            "outstanding_ar": 0,
            "chow_current_account": "",
            "duplicate_of_account": "",
            "note": payload.get("note", ""),
            "created_by_candidate": True,
        }
        self.creates += 1
        if self.commit_then_fail:
            self.commit_then_fail = False
            raise CrmError("timeout after the account was stored")
        return {"account_id": new_id, "message": "created"}

    def update_account(self, account_id, payload):
        from bellhaven.crm import CrmError

        if self.fail_patch:
            self.fail_patch = False
            raise CrmError("patch failed")
        self.accounts[account_id].update(payload)
        self.patches.append((account_id, dict(payload)))
        return {"account_id": account_id, "message": "updated"}


def _queue(tmp_path, proposals):
    conn = connect(tmp_path / "state.db")
    run_id = start_run(conn, "test")
    sync_proposals(conn, [item.to_dict() for item in proposals], run_id)
    return conn


def test_chow_apply_preserves_history_and_retry_does_not_create_again(tmp_path):
    billed = _account(account_id="BILLED", name="Old Marietta", parent_id="CEDAR", lifetime_revenue=50, outstanding_ar=5, billing_street="805 Colegate Dr", billing_city="Marietta", billing_zip="45750")
    facility = _facility(slug="bellhaven-of-marietta", name="Bellhaven of Marietta", street="805 Colegate Dr", city="Marietta", zip="45750")
    proposals, _ = _kinds([facility], [_parent(), billed])
    chow = next(item for item in proposals if item.action["type"] == "chow")
    crm = MemoryCrm([_parent(), billed])
    crm.fail_patch = True
    conn = _queue(tmp_path, [chow])
    with pytest.raises(ApplyError):
        apply_proposal(conn, crm, chow.key, "approve")
    assert crm.creates == 1
    assert crm.accounts["BILLED"]["parent_id"] == "CEDAR"
    assert crm.accounts["BILLED"]["chow_current_account"] == ""
    created_ids = [account_id for account_id in crm.accounts if account_id.startswith("NEW")]
    assert len(created_ids) == 1
    apply_proposal(conn, crm, chow.key, "retry")
    assert crm.creates == 1
    linked = crm.accounts["BILLED"]
    assert linked["chow_current_account"] == created_ids[0]
    assert linked["parent_id"] == "CEDAR"
    assert linked["lifetime_revenue"] == 50
    assert linked["outstanding_ar"] == 5
    assert linked["name"] == "Old Marietta"
    successor = crm.accounts[created_ids[0]]
    assert successor["parent_id"] == "PARENT"
    assert successor["name"] == "Bellhaven of Marietta"


def test_existing_chow_link_is_reused(tmp_path):
    billed = _account(account_id="BILLED", name="Old", parent_id="CEDAR", lifetime_revenue=50, outstanding_ar=5)
    successor = _account(account_id="SUCC", name="Bellhaven of Lima", parent_id="PARENT", parent_name="Bellhaven", billing_street="1 Main St", created_by_candidate=True)
    billed["chow_current_account"] = "SUCC"
    facility = _facility()
    proposals, _ = _kinds([facility], [_parent(), billed])
    # The matcher sees the successor at the same address too, so build from the historical account only.
    from bellhaven.proposals import _chow
    from bellhaven.match import FacilityMatch

    proposal = _chow(FacilityMatch(facility, "exact_address", [billed]), billed, "PARENT", {})
    crm = MemoryCrm([_parent(), billed, successor])
    # Basis still says chow is already SUCC, and the link matches the website identity.
    billed_live = dict(billed)
    crm.accounts["BILLED"] = billed_live
    crm.accounts["SUCC"]["note"] = proposal.action["create"]["note"]
    conn = _queue(tmp_path, [proposal])
    result = apply_proposal(conn, crm, proposal.key, "again")
    assert crm.creates == 0
    assert result["created"] == "SUCC"
    assert result["already_applied"] is True


def test_stale_proposal_and_failed_verification_do_not_mark_applied(tmp_path):
    account = _account(account_id="LIMA", name="Bellhaven of Lima", parent_id="HARBOR", lifetime_revenue=10, outstanding_ar=0)
    proposals, _ = _kinds([_facility()], [_parent(), account])
    conn = _queue(tmp_path, proposals)
    crm = MemoryCrm([_parent(), account])
    crm.accounts["LIMA"]["lifetime_revenue"] = 10
    crm.accounts["LIMA"]["outstanding_ar"] = 25
    with pytest.raises(StaleProposal):
        apply_proposal(conn, crm, proposals[0].key, "approve")
    assert crm.patches == []
    assert get_proposal(conn, proposals[0].key)["status"] == "blocked_stale"

    account = _account(account_id="LIMA", name="Old Name", parent_id="PARENT")
    facility = _facility(name="Bellhaven of Lima")
    proposals, _ = _kinds([facility], [_parent(), account])
    conn = _queue(tmp_path, proposals)
    crm = MemoryCrm([_parent(), account])

    def bad_update(account_id, payload):
        crm.accounts[account_id].update({"name": "Something Else"})
        return {"account_id": account_id, "message": "updated"}

    crm.update_account = bad_update
    with pytest.raises(ApplyError):
        apply_proposal(conn, crm, proposals[0].key, "approve")
    assert get_proposal(conn, proposals[0].key)["status"] == "failed"


def test_rejected_and_repeat_runs_do_not_reopen_the_same_decision(tmp_path):
    account = _account(account_id="LIMA", name="Old Name", parent_id="PARENT")
    proposals, _ = _kinds([_facility(name="Bellhaven of Lima")], [_parent(), account])
    conn = connect(tmp_path / "state.db")
    first = start_run(conn, "test")
    payload = [item.to_dict() for item in proposals]
    sync_proposals(conn, payload, first)
    mark_rejected(conn, proposals[0].key, "not this name")
    second = start_run(conn, "test")
    counts = sync_proposals(conn, payload, second)
    assert counts["rejected_kept"] == 1
    assert list_proposals(conn, "pending") == []
    assert get_proposal(conn, proposals[0].key)["status"] == "rejected"
    changed = json.loads(json.dumps(payload[0]))
    changed["facility"]["name"] = "Bellhaven of Lima North"
    changed["action"]["body"]["name"] = "Bellhaven of Lima North"
    from bellhaven.proposals import _fingerprint

    changed["fingerprint"] = _fingerprint(changed["key"], changed["action"], changed["basis"], changed["facility"])
    third = start_run(conn, "test")
    counts = sync_proposals(conn, [changed], third)
    assert counts["reconsider"] == 1
    assert get_proposal(conn, proposals[0].key)["status"] == "needs_reconsideration"


def test_duplicate_apply_sets_marker_and_refuses_financial_loser(tmp_path):
    loser = _account(account_id="COPY", name="Cedar Trail of Lima", parent_id="CEDAR", phone="(555) 019-9999")
    winner = _account(account_id="KEEP", name="Bellhaven of Lima", parent_id="PARENT", parent_name="Bellhaven", phone="(555) 010-0000")
    proposals, _ = _kinds([_facility()], [_parent(), loser, winner])
    duplicate = next(item for item in proposals if item.action["type"] == "duplicate")
    crm = MemoryCrm([_parent(), loser, winner])
    conn = _queue(tmp_path, [duplicate])
    result = apply_proposal(conn, crm, duplicate.key, "approve")
    assert result["verified"] is True
    assert crm.accounts["COPY"]["status"] == "Inactive"
    assert crm.accounts["COPY"]["duplicate_of_account"] == "KEEP"
    assert crm.accounts["COPY"]["parent_id"] == "CEDAR"
    crm.accounts["COPY"]["lifetime_revenue"] = 20
    crm.accounts["COPY"]["outstanding_ar"] = 4
    crm.accounts["COPY"]["status"] = "Active"
    crm.accounts["COPY"]["duplicate_of_account"] = ""
    # Rebuild a fresh pending row after the verified apply.
    conn2 = _queue(tmp_path / "again", [duplicate])
    with pytest.raises(StaleProposal):
        apply_proposal(conn2, crm, duplicate.key, "again")


def test_create_searches_before_posting_a_second_account(tmp_path):
    facility = _facility(slug="bellhaven-of-batavia", name="Bellhaven of Batavia", street="2000 Hospital Dr", city="Batavia", zip="45103")
    proposals, _ = _kinds([facility], [_parent()])
    created = proposals[0]
    crm = MemoryCrm([_parent()])
    crm.commit_then_fail = True
    conn = _queue(tmp_path, [created])
    result = apply_proposal(conn, crm, created.key, "approve")
    assert result["verified"] is True
    assert crm.creates == 1
    assert sum(1 for row in crm.accounts.values() if row["name"] == "Bellhaven of Batavia") == 1
    # A lost POST that never landed does not leave an account behind, and a later approval creates one.
    crm.fail_before_commit = True

    def create_account(payload):
        from bellhaven.crm import CrmError

        if crm.fail_before_commit:
            crm.fail_before_commit = False
            raise CrmError("timeout before anything was stored")
        return MemoryCrm.create_account(crm, payload)

    crm.create_account = create_account
    facility2 = _facility(slug="bellhaven-of-carlisle", name="Bellhaven of Carlisle", street="640 Walnut Bottom Rd", city="Carlisle", state="PA", zip="17015")
    second, _ = _kinds([facility2], [_parent()])
    conn2 = _queue(tmp_path / "other", second)
    with pytest.raises(ApplyError):
        apply_proposal(conn2, crm, second[0].key, "approve")
    assert crm.creates == 1
    apply_proposal(conn2, crm, second[0].key, "retry")
    assert crm.creates == 2


def test_apply_refuses_to_inactivate_the_chow_successor(tmp_path):
    billed = _account(
        account_id="BILLED",
        parent_id="CEDAR",
        lifetime_revenue=51250,
        outstanding_ar=3800,
        chow_current_account="NEW",
    )
    current = _account(account_id="NEW", name="Bellhaven of Marietta", parent_id="PARENT", parent_name="Bellhaven")
    from bellhaven.proposals import _basis

    proposal = {
        "key": "duplicate:NEW",
        "action": {"type": "duplicate", "loser_id": "NEW", "target": {"successor_of": "BILLED"}},
        "basis": {"NEW": _basis(current)},
    }
    crm = MemoryCrm([_parent(), billed, current])
    conn = connect(tmp_path / "state.db")
    with pytest.raises(ApplyError, match="not a duplicate of itself"):
        from bellhaven.apply import _duplicate

        _duplicate(conn, crm, proposal)
    assert crm.patches == []
    assert crm.accounts["NEW"]["status"] == "Active"
    assert crm.accounts["BILLED"]["parent_id"] == "CEDAR"


def test_completed_chow_does_not_duplicate_the_current_account():
    billed = _account(
        account_id="BILLED",
        name="Bellhaven of Marietta",
        parent_id="CEDAR",
        lifetime_revenue=51250,
        outstanding_ar=3800,
        chow_current_account="NEW",
        billing_street="805 Colegate Dr",
        billing_city="Marietta",
        billing_zip="45750",
    )
    current = _account(
        account_id="NEW",
        name="Bellhaven of Marietta",
        parent_id="PARENT",
        parent_name="Bellhaven",
        billing_street="805 Colegate Dr",
        billing_city="Marietta",
        billing_zip="45750",
    )
    facility = _facility(slug="bellhaven-of-marietta", name="Bellhaven of Marietta", street="805 Colegate Dr", city="Marietta", zip="45750")
    proposals, _ = _kinds([facility], [_parent(), billed, current])
    assert [item.action["type"] for item in proposals] == []


def test_finished_duplicate_and_review_flag_are_not_proposed_again():
    loser = _account(account_id="COPY", name="Cedar Trail of Lima", parent_id="CEDAR", status="Inactive", duplicate_of_account="KEEP")
    winner = _account(account_id="KEEP", name="Bellhaven of Lima", parent_id="PARENT", parent_name="Bellhaven")
    gone = _account(
        account_id="GONE",
        name="Bellhaven of Coldwater",
        parent_id="PARENT",
        parent_name="Bellhaven",
        status="Needs Review",
        billing_street="90 N Michigan Ave",
        billing_city="Coldwater",
        billing_state="MI",
        billing_zip="49036",
    )
    proposals, _ = _kinds([_facility()], [_parent(), loser, winner, gone])
    assert [item.key for item in proposals] == []


def test_completed_work_returns_to_applied_when_it_is_no_longer_proposed(tmp_path):
    account = _account(account_id="LIMA", name="Old Name", parent_id="PARENT")
    proposals, _ = _kinds([_facility(name="Bellhaven of Lima")], [_parent(), account])
    conn = connect(tmp_path / "state.db")
    first = start_run(conn, "test")
    payload = [item.to_dict() for item in proposals]
    sync_proposals(conn, payload, first)
    mark_applied(conn, proposals[0].key, {"verified": True}, "done")
    changed = json.loads(json.dumps(payload[0]))
    changed["basis"][account["account_id"]]["name"] = "Bellhaven of Lima"
    from bellhaven.proposals import _fingerprint

    changed["fingerprint"] = _fingerprint(changed["key"], changed["action"], changed["basis"], changed["facility"])
    second = start_run(conn, "test")
    assert sync_proposals(conn, [changed], second)["reconsider"] == 1
    assert get_proposal(conn, proposals[0].key)["status"] == "needs_reconsideration"
    third = start_run(conn, "test")
    sync_proposals(conn, [], third)
    assert get_proposal(conn, proposals[0].key)["status"] == "applied"
    assert get_proposal(conn, proposals[0].key)["result"]["verified"] is True


def test_rejected_work_stays_rejected_when_it_is_no_longer_proposed(tmp_path):
    account = _account(account_id="LIMA", name="Old Name", parent_id="PARENT")
    proposals, _ = _kinds([_facility(name="Bellhaven of Lima")], [_parent(), account])
    conn = connect(tmp_path / "state.db")
    first = start_run(conn, "test")
    payload = [item.to_dict() for item in proposals]
    sync_proposals(conn, payload, first)
    mark_rejected(conn, proposals[0].key, "keep the old name")
    changed = json.loads(json.dumps(payload[0]))
    changed["facility"]["name"] = "Bellhaven of Lima North"
    changed["action"]["body"]["name"] = "Bellhaven of Lima North"
    from bellhaven.proposals import _fingerprint

    changed["fingerprint"] = _fingerprint(changed["key"], changed["action"], changed["basis"], changed["facility"])
    second = start_run(conn, "test")
    sync_proposals(conn, [changed], second)
    assert get_proposal(conn, proposals[0].key)["status"] == "needs_reconsideration"
    third = start_run(conn, "test")
    sync_proposals(conn, [], third)
    assert get_proposal(conn, proposals[0].key)["status"] == "rejected"
