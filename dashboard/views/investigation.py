"""
VouchFlow AI — Investigation page (Phase 8)
Run the Investigation Agent on an invoice and read its report.
The agent only ADVISES. Decisions happen on the Approvals page.
"""

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

DASHBOARD_DIR = Path(__file__).resolve().parent.parent
if str(DASHBOARD_DIR) not in sys.path:
    sys.path.insert(0, str(DASHBOARD_DIR))

import ui_common as ui  # noqa: E402

st.set_page_config(page_title="VouchFlow AI | Investigation", page_icon="🔎", layout="wide")
ui.apply_global_css()  # shared theme (colours from ui_common.PALETTE)
ui.apply_page_style(
    "🔎 Investigation",
    "The agent checks an invoice against its PO, goods received note and contract, "
    "then explains what it found. It never approves or pays.",
)

from backend.services import ai_usage_service, invoice_service  # noqa: E402

WS = ui.workspace_id()  # the logged-in user's workspace: every call below uses it

# ---------------------------------------------------------------------
# Pick an invoice
# ---------------------------------------------------------------------
invoices = ui.list_invoices()
if not invoices:
    st.info("No invoices found. Generate and seed data first (see CLAUDE.md).")
    st.stop()

options = {
    inv["id"]: f'#{inv["id"]} · {inv["invoice_number"]} · {inv.get("supplier_name") or "Unknown supplier"} · {ui.money(inv.get("grand_total"))}'
    for inv in invoices
}
pick_col, button_col = st.columns([4, 1])
with pick_col:
    # A link from an alert (n8n) opens this page with ?invoice=<id>; ignored if it is not in this workspace
    wanted = st.query_params.get("invoice")
    ids = list(options.keys())
    start = ids.index(int(wanted)) if wanted and str(wanted).isdigit() and int(wanted) in ids else 0
    invoice_id = st.selectbox(
        "Invoice", ids, index=start, format_func=lambda i: options[i], key="investigation_invoice"
    )
with button_col:
    st.write("")
    st.write("")
    run_clicked = st.button("Run investigation", type="primary", width="stretch")

# Phase 3: the template explanation is the default; Gemini only on request, 5 per user per day
USER_ID = ui.current_account()["user_id"]
ok_left, left = ui.run_db(lambda db: ai_usage_service.remaining_today(db, USER_ID))
left = left if ok_left else 0
ai_on = ai_usage_service.ai_available()
use_ai = st.checkbox(
    f"Use AI explanation (Gemini) — {left} of {ai_usage_service.DAILY_AI_LIMIT} left today",
    value=False, key="use_ai_explanation", disabled=not ai_on or left == 0,
    help="Off: a clear template explanation, written from the same evidence. On: Gemini writes it "
         "(checked by the grounding guardrail). Falls back to the template if Gemini fails.",
)
if not ai_on:
    st.caption("AI explanations are switched off on this server, so the template explanation is used.")

if run_clicked:
    with st.spinner("Agent is investigating... this can take up to a minute."):
        ok, data = ui.run_db(lambda db: invoice_service.investigate_invoice(
            db=db, invoice_id=invoice_id, workspace_id=WS, who=ui.current_account()["email"],
            use_ai=use_ai, user_id=USER_ID))
    if ok:
        st.success("Investigation finished. It is now waiting on the Approvals page.")
    else:
        st.error(f"Investigation failed: {data.get('detail')}")

ok, report = ui.run_db(lambda db: invoice_service.get_invoice_investigation(
    db=db, invoice_id=invoice_id, workspace_id=WS))
if not ok:
    st.info("This invoice has not been investigated yet. Click **Run investigation**.")
    st.stop()

# ---------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------
st.markdown("---")
m1, m2, m3, m4 = st.columns([2, 1, 1, 1])  # first box wider so "Mismatch detected" fits
SHORT_STATUS = {"verified": "Verified", "mismatch_detected": "Mismatch", "needs_review": "Needs review"}
m1.metric("Check status", SHORT_STATUS.get(report.get("status"), ui.status_label(report.get("status"))))
m2.metric("Confidence", f'{float(report.get("confidence", 0)) * 100:.0f}%')
m3.metric("Findings", len(report.get("findings", [])))
m4.metric("Contract quotes", len(report.get("contract_citations", [])))

action = report.get("recommended_next_action")
ui.action_box(action, f"**Agent recommendation:** {ui.action_label(action)} (advice only — a person decides)")

# ---------------------------------------------------------------------
# Agent team: who did what, in order (multi-agent run)
# ---------------------------------------------------------------------
STEP_ICONS = {
    "intake_agent": "📥", "matching_agent": "⚖️", "contract_agent": "📜",
    "writer_agent": "✍️", "reviewer_agent": "🧐", "reporter_agent": "📋",
}
STATUS_TAGS = {"done": "✅ done", "revise": "🔁 sent back", "alert": "🚨 security alert"}
trace = report.get("agent_trace") or []
st.subheader("Agent team")
if not trace:
    st.caption("This report was made before the multi-agent team existed. Run the investigation again to see it.")
else:
    rounds = int(report.get("review_rounds", 0))
    st.caption(
        f"A Supervisor Agent sent the work to {len(trace)} agent steps. "
        + (f"The Reviewer sent the draft back {rounds} time(s) for corrections." if rounds
           else "The Reviewer accepted the first draft.")
    )
    for s in trace:
        icon = STEP_ICONS.get(s.get("agent"), "🤖")
        tag = STATUS_TAGS.get(s.get("status"), s.get("status", ""))
        with st.container(border=True):
            st.markdown(f"**{s.get('step')}. {icon} {s.get('title')}** · {tag}")
            st.write(s.get("summary") or "")
            extra = f"Supervisor: {s.get('why')}" if s.get("why") else ""
            if s.get("tools_used"):
                extra += ("  ·  " if extra else "") + "Tools: " + ", ".join(s["tools_used"])
            if extra:
                st.caption(extra)

st.subheader("Explanation")
st.write(report.get("explanation") or "—")
st.caption(
    ("Written by the LLM and checked by the grounding guardrail."
     if report.get("llm_used") else "Written from a fixed template (LLM not used).")
    + f' Report time: {report.get("created_at", "—")}'
)

# ---------------------------------------------------------------------
# Findings
# ---------------------------------------------------------------------
st.subheader("Findings and evidence")
findings = report.get("findings", [])
if not findings:
    st.write("No findings.")
else:
    table = pd.DataFrame([
        {
            "Check": f.get("check_name"),
            "Result": f.get("status"),
            "Mistake": f.get("mistake_type") or "—",
            "Difference": ui.money(f.get("difference_amount")),
            "Message": f.get("message"),
        }
        for f in findings
    ])
    st.dataframe(table, width="stretch", hide_index=True)
    for f in findings:
        if f.get("evidence"):
            passed = f.get("status") == "pass"
            raw = f["evidence"].get("raw_details") if isinstance(f["evidence"], dict) else None
            item = raw.get("item_name") if isinstance(raw, dict) else None
            title = f'Evidence for "{ui.humanize(f.get("check_name") or "check")}"'
            with st.expander(
                f"{title} · {item}" if item else title,  # item name tells the line items apart
                icon=":material/check_circle:" if passed else ":material/error:",
                expanded=not passed,  # open the problems straight away
            ):
                ui.render_evidence(f)

    # Raw JSON stays available for developers, out of the way
    with st.expander("Show raw data", icon=":material/data_object:"):
        st.json({f"{i + 1}. {f.get('check_name')}": f.get("evidence") for i, f in enumerate(findings)},
                expanded=False)

# ---------------------------------------------------------------------
# Contract citations
# ---------------------------------------------------------------------
st.subheader("Contract quotes")
citations = report.get("contract_citations", [])
if not citations:
    st.write("No contract clauses were cited.")
for c in citations:
    heading = " · ".join(x for x in [c.get("file_name"), c.get("clause_number"), c.get("clause_title")] if x)
    with st.expander(f'{heading or "Contract clause"} ({c.get("status", "found")})',
                     icon=":material/description:"):
        st.markdown(f"> {c.get('text', '')}")
        if c.get("relevance_to_finding"):
            st.caption(f"Why it matters: {c['relevance_to_finding']}")

# ---------------------------------------------------------------------
# Guardrails
# ---------------------------------------------------------------------
st.subheader("Guardrails")
g1, g2, g3 = st.columns(3)
checked = int(report.get("grounding_checked", 0))
failed = int(report.get("grounding_failed", 0))
g1.metric("Grounding", f"{checked - failed}/{checked} verified" if checked else "Not needed",
          help="Numbers and clauses in the explanation that were checked against the evidence")
g2.metric("Prompt injection", "Detected ⚠️" if report.get("injection_detected") else "None found")
blocked = report.get("blocked_actions", [])
g3.metric("Blocked actions", len(blocked))
if report.get("injection_detected"):
    st.error("Instruction-like text was found inside this invoice. It was ignored, but please check the document.")
if blocked:
    st.warning("The agent tried these actions and was blocked: " + ", ".join(blocked))

with st.expander("Limitations"):
    for item in report.get("limitations", []):
        st.write(f"- {item}")
