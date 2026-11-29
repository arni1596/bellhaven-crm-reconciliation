"""Local review app. A write happens only after Approve is clicked."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st

from bellhaven.apply import ApplyError, StaleProposal, apply_proposal
from bellhaven.config import DB_PATH, SITE_BASE, token_configured
from bellhaven.crm import CrmError, FixtureCrm
from bellhaven.pipeline import run
from bellhaven.store import acknowledged_no_write, connect, get_proposal, list_proposals, mark_rejected

st.set_page_config(page_title="Bellhaven reconciliation", layout="wide")
st.markdown(
    """
    <style>
      .block-container {max-width: 1100px; padding-top: 1.2rem;}
      h1 {font-size: 1.4rem; font-weight: 650; color: #16325c;}
      div[data-testid="stExpander"] details {border: 1px solid #e3e6ea; border-radius: 4px;}
    </style>
    """,
    unsafe_allow_html=True,
)

db_path = Path(os.environ.get("BH_DB_PATH", DB_PATH))


def live_client():
    if token_configured() and not os.environ.get("BH_CRM_FIXTURE"):
        from bellhaven.crm import CrmClient

        return CrmClient(), "live"
    fixture = os.environ.get("BH_CRM_FIXTURE")
    if fixture:
        return FixtureCrm(fixture), "fixture"
    return None, "unconfigured"


demo_label = os.environ.get("BH_DEMO_LABEL")
if demo_label:
    st.markdown(
        """
        <style>
          header, footer, [data-testid="stToolbar"] {visibility: hidden; height: 0;}
          html, body, [class*="css"] {font-size: 17px;}
          .stWarning {font-size: 16px;}
        </style>
        """,
        unsafe_allow_html=True,
    )

st.title("Bellhaven CRM reconciliation")
st.caption("Nothing is written until you approve it. Rejected items stay rejected unless the underlying facts change.")
if demo_label:
    st.warning(demo_label)

client, mode = live_client()
if mode == "live":
    st.write("Source: live CRM sandbox. The token stays in the environment and is not shown here.")
elif mode == "fixture":
    st.warning("Fixture mode. You can inspect proposals and record rejections. Approve will not write, because this is not the live sandbox.")
else:
    st.error("No CLIPBOARD_CRM_TOKEN and no BH_CRM_FIXTURE. The queue cannot be refreshed.")

left, right = st.columns([1, 3])
with left:
    if st.button("Refresh queue", disabled=client is None):
        with st.spinner("Scraping the website and reading accounts"):
            try:
                summary = run(db_path=db_path, client=client, source=mode)
                st.session_state["summary"] = summary
            except Exception as exc:
                st.session_state["refresh_error"] = f"{type(exc).__name__}: {exc}"
if st.session_state.get("refresh_error"):
    st.error(st.session_state["refresh_error"])

conn = connect(db_path)
rows = list_proposals(conn)
if not rows:
    st.info("No proposals stored yet. Refresh the queue after the token or fixture is configured.")
    st.stop()

statuses = ["pending", "needs_reconsideration", "failed", "blocked_stale", "applied", "rejected", "superseded"]
status = st.selectbox("Status", statuses, index=0)
categories = ["All"] + sorted({row["category"] for row in rows})
category = st.selectbox("Category", categories)
visible = [row for row in rows if row["status"] == status and (category == "All" or row["category"] == category)]
st.write(f"{len(visible)} shown · {sum(1 for row in rows if row['status'] == 'pending')} pending · {len(rows)} stored")

if not visible:
    st.info("Nothing in this filter.")
    st.stop()

table = [
    {
        "Category": row["category"],
        "Proposal": row["title"],
        "Confidence": row["confidence"],
        "Executable": "Yes" if row["executable"] else "No write",
        "Risk": "Yes" if row.get("risk") else "",
    }
    for row in visible
]
st.dataframe(table, hide_index=True, use_container_width=True)
choice = st.selectbox("Open", [row["title"] for row in visible])
proposal = next(row for row in visible if row["title"] == choice)
stored = get_proposal(conn, proposal["key"]) or proposal

st.subheader(proposal["title"])
st.write(proposal["key"])
st.write(proposal["discrepancy"])
st.write(proposal["reason"])
if proposal.get("risk"):
    st.warning(proposal["risk"])

web_col, crm_col = st.columns(2)
facility = proposal.get("facility") or {}
with web_col:
    st.markdown("**Website**")
    if facility:
        st.write(facility.get("name"))
        st.write(f"{facility.get('street')}, {facility.get('city')}, {facility.get('state')} {facility.get('zip')}")
        st.write("Care: " + ", ".join(facility.get("care_offerings") or []) or "n/a")
        st.write(f"Phone {facility.get('phone') or 'n/a'} · Administrator {facility.get('administrator') or 'n/a'}")
        if facility.get("url"):
            st.write(facility["url"])
    else:
        st.write("No website facility. This is a CRM account the site does not list.")
with crm_col:
    st.markdown("**CRM**")
    for account in proposal.get("accounts") or []:
        st.write(f"{account.get('name')} · {account.get('account_id')}")
        st.write(
            f"{account.get('billing_street')}, {account.get('billing_city')}, "
            f"{account.get('billing_state')} {account.get('billing_zip')}"
        )
        st.write(
            f"Parent {account.get('parent_name') or account.get('parent_id') or 'none'} · "
            f"{account.get('status')} · revenue {account.get('lifetime_revenue')} · AR {account.get('outstanding_ar')}"
        )

st.markdown("**Proposed change**")
st.write(proposal["proposed_change"])
if proposal.get("field_changes"):
    st.dataframe(proposal["field_changes"], hide_index=True, use_container_width=True)

with st.expander("Evidence"):
    for line in proposal.get("evidence") or []:
        st.write(line)
    st.write("Action")
    st.json(proposal.get("action") or {})

if stored.get("result"):
    st.success("Last outcome")
    st.json(stored["result"])
if stored.get("last_error"):
    st.error(stored["last_error"])

note = st.text_input("Note", key=f"note-{proposal['key']}")
survivor = None
if proposal["action"].get("type") == "manual_cluster":
    survivor = st.radio(
        "Surviving account",
        proposal["action"]["member_ids"],
        index=None,
        format_func=lambda account_id: next(
            (f"{account.get('name')} · {account_id}")
            for account in proposal["accounts"]
            if account.get("account_id") == account_id
        ),
    )

confirm = st.checkbox(
    "I reviewed the evidence and want this write sent to the CRM",
    key=f"confirm-{proposal['key']}",
    disabled=not proposal["executable"],
)
approve_col, reject_col = st.columns(2)
with approve_col:
    approve = st.button("Approve", key=f"approve-{proposal['key']}", disabled=proposal["status"] not in {"pending", "failed", "needs_reconsideration"})
with reject_col:
    reject = st.button("Reject", key=f"reject-{proposal['key']}", disabled=proposal["status"] not in {"pending", "failed", "needs_reconsideration", "blocked_stale"})

if reject:
    try:
        mark_rejected(conn, proposal["key"], note or "Rejected")
        st.success("Rejected. This item will not come back unless the evidence changes.")
    except (KeyError, ValueError) as exc:
        st.error(str(exc))

if approve:
    if proposal["action"].get("type") == "none" or not proposal["executable"]:
        acknowledged_no_write(conn, proposal["key"], note or "Reviewed with no CRM write")
        st.success("Recorded. No CRM request was sent.")
    elif not confirm:
        st.error("Check the confirmation box before Approve. Nothing was sent.")
    elif mode != "live":
        st.error("Approve did not run. Configure CLIPBOARD_CRM_TOKEN and refresh against the live sandbox.")
    elif proposal["action"].get("type") == "manual_cluster" and not survivor:
        st.error("Select the surviving account first. Nothing was sent.")
    else:
        try:
            result = apply_proposal(conn, client, proposal["key"], note or "Approved", survivor_id=survivor)
            st.success("The CRM read-back matched the write." if result.get("verified") or result.get("wrote") is False else "Finished")
            st.json(result)
            account_id = result.get("created") or result.get("account_id") or result.get("old_account_id")
            if account_id:
                st.write(
                    f"CRM browser path, with your token filled in locally: {SITE_BASE}/crm/<token>/accounts/{account_id}"
                )
        except StaleProposal as exc:
            st.error(f"Stopped. The live CRM no longer matches this proposal. Refresh the queue and review it again. {exc}")
        except (ApplyError, CrmError) as exc:
            st.error(f"The write did not verify. It was not marked applied. {exc}")
