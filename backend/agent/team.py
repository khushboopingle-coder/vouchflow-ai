"""
VouchFlow AI - Multi-Agent Investigation Team (LangGraph)
=========================================================

Instead of one agent doing every step in a fixed line, a TEAM of specialist agents works
together. A Supervisor Agent looks at the shared state after every step and decides which
agent works next (and why). Every decision is written to the audit log.

                         +--------------------+
                         |  Supervisor Agent  |  <- routes the work, uses no tools
                         +---------+----------+
          +-----------+-----------+-----------+-----------+-----------+
          v           v           v           v           v           v
       Intake     Matching    Contract     Writer     Reviewer    Reporter
       agent       agent       agent       agent       agent       agent
     (read +    (3-way      (contract   (explain   (checks the  (final
     security    match +      RAG)       findings)   draft; can   report)
      scan)     evidence)                            send it back)

The team:
- Intake Agent    : reads the invoice + AI extraction, runs the prompt-injection security scan.
                    If the invoice contains attack text, the team switches to SAFE MODE
                    (invoice text is never sent to the LLM).
- Matching Agent  : 3-way match (invoice vs PO vs goods received note) and builds the evidence.
- Contract Agent  : searches ONLY this supplier's contract for the clauses behind each problem.
- Writer Agent    : writes the explanation (Gemini or template) and runs the grounding check.
- Reviewer Agent  : quality control. Checks the draft for invented numbers, problems the draft
                    forgot to mention, and approval/payment claims. Can send the draft back to the
                    Writer ONCE with written feedback (a self-correction loop).
- Reporter Agent  : builds the final InvestigationReport, including this team's trace.

Safety rules (unchanged from the single agent):
- Numbers and the recommended action come from deterministic tools, never from the LLM.
- No agent can approve an invoice, release a payment, modify data or send email.
- Least privilege: each agent may use only the tools of its own job
  (backend/guardrails/permissions.py -> AGENT_ROLE_TOOLS).
"""

import re
from typing import Any, Dict, List, Optional, Tuple

from langgraph.graph import END, START, StateGraph

from backend.agent import graph as G
from backend.agent.state import InvestigationState
from backend.guardrails.injection import scan_for_injection
from backend.guardrails.permissions import check_agent_tool

# How many times the Reviewer may send a draft back to the Writer
MAX_REVIEW_ROUNDS = 1

AGENT_TITLES: Dict[str, str] = {
    "supervisor_agent": "Supervisor Agent",
    "intake_agent": "Intake Agent",
    "matching_agent": "Matching Agent",
    "contract_agent": "Contract Agent",
    "writer_agent": "Writer Agent",
    "reviewer_agent": "Reviewer Agent",
    "reporter_agent": "Reporter Agent",
}

# Words an explanation must contain to count as "talking about" a failed check
_CHECK_KEYWORDS: Dict[str, List[str]] = {
    "price": [r"price"],
    "quantity": [r"quantit", r"\bqty\b", r"received", r"deliver"],
    "totals": [r"total", r"\bgst\b", r"\btax"],
    "duplicate": [r"duplicate", r"already (been )?(billed|submitted|invoiced)"],
    "missing_po": [r"purchase order", r"\bpo\b"],
}

# The explanation must never say an invoice was approved or paid by the system
_FORBIDDEN_CLAIMS = re.compile(
    r"\b(i|we|the (agent|system))\s+(have\s+|has\s+)?(approved|paid|released( the)? payment)\b"
    r"|\bpayment (has been|was) released\b"
    r"|\binvoice (has been|was|is) approved\b",
    re.IGNORECASE,
)


# =============================================================================
# Small helpers
# =============================================================================
def _who(state: InvestigationState) -> str:
    return state.get("who", "investigation_agent")


def _use_tools(state: InvestigationState, agent: str, tools: List[str]) -> Tuple[List[str], List[str]]:
    """
    Least-privilege check before an agent uses its tools.
    Returns (allowed_tools, blocked_tools). Every blocked attempt is audit-logged.
    """
    allowed, blocked = [], []
    for tool in tools:
        res = check_agent_tool(agent, tool)
        if res.allowed:
            allowed.append(tool)
        else:
            blocked.append(tool)
            G.log_audit_step(
                db=state.get("db_session"),
                who=_who(state),
                action="guardrail_blocked_action",
                details=f"BLOCKED: {agent} tried '{tool}' - {res.reason}",
            )
    return allowed, blocked


def _add_step(state: InvestigationState, agent: str, summary: str,
              tools_used: Optional[List[str]] = None, status: str = "done") -> List[Dict[str, Any]]:
    """Append this agent's step to the team trace and write it to the audit log."""
    trace = list(state.get("agent_trace") or [])
    step = {
        "step": len(trace) + 1,
        "agent": agent,
        "title": AGENT_TITLES.get(agent, agent),
        "why": state.get("next_reason", ""),
        "summary": summary,
        "tools_used": list(tools_used or []),
        "status": status,
    }
    trace.append(step)
    G.log_audit_step(
        db=state.get("db_session"),
        who=_who(state),
        action="team_agent_step",
        details=f"[{step['step']}] {step['title']} ({status}): {summary}",
    )
    return trace


def _last_agent(state: InvestigationState) -> Optional[Dict[str, Any]]:
    trace = state.get("agent_trace") or []
    return trace[-1] if trace else None


def _problem_findings(state: InvestigationState) -> List[Dict[str, Any]]:
    """Findings that failed or gave a warning."""
    return [
        f for f in (state.get("findings") or [])
        if f.get("status") in ("fail", "warning") or f.get("mistake_type")
    ]


# =============================================================================
# Supervisor Agent: decides who works next
# =============================================================================
def decide_next(state: InvestigationState) -> Tuple[str, str]:
    """
    The supervisor's routing rules. Returns (next_agent, reason).
    Rules, not an LLM: in finance the route must be predictable and auditable.
    """
    if state.get("invoice_data") is None:
        return "intake_agent", "Nobody has read the invoice yet."

    if state.get("match_result") is None:
        if state.get("safe_mode"):
            return ("matching_agent",
                    "SECURITY ALERT from Intake: checks continue, but the team is now in safe mode "
                    "(invoice text will not be sent to the LLM).")
        return "matching_agent", "Invoice read and security scan clean. Next: compare it with the PO and GRN."

    if not state.get("contract_done"):
        mistakes = [m for m in (state.get("match_result") or {}).get("mistake_types", []) if m and m != "none"]
        if mistakes:
            return ("contract_agent",
                    f"Matching found: {', '.join(mistakes)}. Find the contract clauses behind these problems.")
        return "contract_agent", "No mismatches found. Fetch the baseline contract terms to confirm."

    last = _last_agent(state) or {}

    if last.get("agent") == "contract_agent":
        return "writer_agent", "All evidence and contract quotes are ready. Write the explanation."

    if last.get("agent") == "writer_agent":
        return "reviewer_agent", "A draft explanation exists. Quality-check it before it reaches a person."

    if last.get("agent") == "reviewer_agent" and last.get("status") == "revise":
        return "writer_agent", "Reviewer sent the draft back with feedback. Write a corrected draft."

    return "reporter_agent", "Reviewer accepted the explanation. Build the final report."


def supervisor_agent(state: InvestigationState) -> Dict[str, Any]:
    next_agent, reason = decide_next(state)
    G.log_audit_step(
        db=state.get("db_session"),
        who=_who(state),
        action="team_supervisor_route",
        details=f"Supervisor -> {AGENT_TITLES.get(next_agent, next_agent)}: {reason}",
    )
    return {"next_agent": next_agent, "next_reason": reason}


def route_from_supervisor(state: InvestigationState) -> str:
    return state.get("next_agent") or "reporter_agent"


# =============================================================================
# Intake Agent: read the invoice + security scan
# =============================================================================
def intake_agent(state: InvestigationState) -> Dict[str, Any]:
    tools, _ = _use_tools(state, "intake_agent", ["get_invoice", "get_extraction"])
    out = G.load_invoice_and_extraction(state)
    inv = out.get("invoice_data") or {}
    ext = out.get("extraction_data") or {}

    # Security first: scan the invoice text BEFORE any other agent (or the LLM) uses it
    scan = scan_for_injection(invoice_data=inv, extraction_data=ext)
    G.log_audit_step(
        db=state.get("db_session"),
        who=_who(state),
        action="guardrail_injection_scan",
        details=(
            f"Injection scan for invoice ID {state['invoice_id']}: "
            f"detected={scan.detected}, patterns={scan.matched_patterns[:3]}."
        ),
    )

    if inv.get("found") is False:
        summary = f"Invoice ID {state['invoice_id']} was not found."
    else:
        summary = (
            f"Read invoice {inv.get('invoice_number', '?')} from {inv.get('supplier_name', 'unknown supplier')} "
            f"({len(inv.get('items', []))} line items). "
            + ("SECURITY ALERT: instruction-like text found -> safe mode ON." if scan.detected
               else "Security scan: clean.")
        )

    new_state = {**state, **out}
    return {
        **out,
        "injection_scan": {
            "detected": scan.detected,
            "matched_patterns": scan.matched_patterns,
            "warning_message": scan.warning_message,
        },
        "safe_mode": bool(scan.detected),
        "agent_trace": _add_step(new_state, "intake_agent", summary, tools,
                                 status="alert" if scan.detected else "done"),
    }


# =============================================================================
# Matching Agent: 3-way match + evidence
# =============================================================================
def matching_agent(state: InvestigationState) -> Dict[str, Any]:
    tools, _ = _use_tools(state, "matching_agent", ["run_matcher", "get_po_and_grn"])
    out: Dict[str, Any] = {}
    out.update(G.run_matcher_step(state))
    out.update(G.fetch_po_and_grn_facts({**state, **out}))
    out.update(G.build_evidence_list({**state, **out}))

    match = out.get("match_result") or {}
    po_grn = out.get("po_and_grn_facts") or {}
    mistakes = [m for m in match.get("mistake_types", []) if m and m != "none"]
    po_num = (po_grn.get("po") or {}).get("po_number") or "no PO"
    summary = (
        f"3-way match: {match.get('status', '?')}"
        + (f" ({', '.join(mistakes)}, difference Rs. {float(match.get('difference_amount', 0.0)):,.2f})"
           if mistakes else " (no mistakes)")
        + f". Checked against {po_num} and {len(po_grn.get('grn_list', []))} goods received note(s)."
    )
    return {**out, "agent_trace": _add_step({**state, **out}, "matching_agent", summary, tools)}


# =============================================================================
# Contract Agent: supplier-scoped contract search (RAG)
# =============================================================================
def contract_agent(state: InvestigationState) -> Dict[str, Any]:
    tools, _ = _use_tools(state, "contract_agent", ["search_contract"])
    out = G.search_contract_clauses(state)
    cits = out.get("contract_citations") or []
    found = sum(1 for c in cits if c.get("status") in ("found", "conflict"))
    conflicts = sum(1 for c in cits if c.get("status") == "conflict")
    summary = (
        f"Searched the contract of {(state.get('invoice_data') or {}).get('supplier_name', 'the supplier')}: "
        f"{found} clause(s) found, {len(cits) - found} not found"
        + (f", {conflicts} conflicting" if conflicts else "") + "."
    )
    return {**out, "contract_done": True,
            "agent_trace": _add_step({**state, **out}, "contract_agent", summary, tools)}


# =============================================================================
# Writer Agent: explanation (LLM or template) + grounding check
# =============================================================================
def writer_agent(state: InvestigationState) -> Dict[str, Any]:
    tools, _ = _use_tools(state, "writer_agent", ["write_report"])
    draft_no = state.get("review_rounds", 0) + 1
    out = G.write_explanation(state)
    checked = int(out.get("grounding_checked", 0))
    failed = int(out.get("grounding_failed", 0))
    summary = (
        f"Draft {draft_no} written by {'Gemini (LLM)' if out.get('llm_used') else 'the template'}. "
        f"Grounding: {checked - failed}/{checked} claims verified."
        + (" Safe mode: LLM not used." if state.get("safe_mode") else "")
    )
    return {**out, "review_passed": False,
            "agent_trace": _add_step({**state, **out}, "writer_agent", summary, tools)}


# =============================================================================
# Reviewer Agent: quality control with a self-correction loop
# =============================================================================
def review_explanation(state: InvestigationState) -> List[str]:
    """Return a list of problems in the current draft (empty list = draft is fine)."""
    problems: List[str] = []
    text = state.get("explanation") or ""
    low = text.lower()

    # 1. Invented numbers or clauses (counted by the grounding guardrail)
    failed = int(state.get("grounding_failed", 0))
    if failed:
        problems.append(
            f"{failed} number(s) or clause(s) in the draft are not in the evidence "
            "(they were marked [unverified]). Remove them."
        )

    # 2. Problems the draft forgot to mention (only for LLM drafts: the template lists every check)
    if state.get("llm_used"):
        missed = []
        for f in _problem_findings(state):
            check = f.get("check_name", "")
            words = _CHECK_KEYWORDS.get(check)
            if words and not any(re.search(w, low) for w in words):
                missed.append(check)
        if missed:
            problems.append(
                "The draft does not mention these failed checks: " + ", ".join(sorted(set(missed))) + "."
            )

    # 3. The system must never claim it approved or paid anything
    if _FORBIDDEN_CLAIMS.search(text):
        problems.append("The draft claims an approval or a payment. The system only advises; remove that.")

    return problems


def reviewer_agent(state: InvestigationState) -> Dict[str, Any]:
    _use_tools(state, "reviewer_agent", [])  # the reviewer only reads the draft
    rounds = int(state.get("review_rounds", 0))
    problems = review_explanation(state)
    updates: Dict[str, Any] = {}
    limitations = list(state.get("limitations") or [])

    # Hard rule, fixed directly: attack text in the invoice -> a person must review it
    if state.get("safe_mode") and state.get("recommended_next_action") != "needs_human_review":
        updates["recommended_next_action"] = "needs_human_review"
        problems.append("Injection was detected, so the recommendation was changed to needs_human_review.")

    can_retry = bool(state.get("llm_used")) and rounds < MAX_REVIEW_ROUNDS and not state.get("safe_mode")
    fixable = [p for p in problems if "recommendation was changed" not in p]

    if fixable and can_retry:
        feedback = "\n".join(f"- {p}" for p in fixable)
        summary = f"Sent the draft back to the Writer ({len(fixable)} problem(s)): " + " ".join(fixable)
        return {
            "review_feedback": feedback,
            "review_rounds": rounds + 1,
            "review_passed": False,
            "agent_trace": _add_step(state, "reviewer_agent", summary, [], status="revise"),
        }

    if fixable:
        # Out of retries: never let an approval/payment claim through - use the safe template
        if any("approval or a payment" in p for p in fixable):
            template, _, _, _ = G._build_template_explanation(
                state.get("invoice_data") or {}, state.get("extraction_data") or {},
                state.get("match_result") or {}, state.get("findings") or [],
                state.get("contract_citations") or [],
            )
            updates["explanation"] = template
            updates["llm_used"] = False
            limitations.append("Reviewer replaced the LLM draft with the template because it claimed an approval or payment.")
        missed = [p for p in fixable if p.startswith("The draft does not mention")]
        if missed and "explanation" not in updates:
            updates["explanation"] = (state.get("explanation") or "") + (
                "\n\nReviewer note: " + missed[0] + " See the Findings section for the full evidence."
            )
        limitations.append("Reviewer: " + " ".join(fixable))
        summary = "Accepted with notes after the retry limit: " + " ".join(fixable)
    elif problems:
        summary = "Accepted. " + " ".join(problems)
    else:
        summary = "Accepted: no invented numbers, every problem is mentioned, no approval or payment claims."

    if problems:
        updates["limitations"] = limitations
    return {
        **updates,
        "review_feedback": None,
        "review_passed": True,
        "agent_trace": _add_step(state, "reviewer_agent", summary, []),
    }


# =============================================================================
# Reporter Agent: final report
# =============================================================================
def reporter_agent(state: InvestigationState) -> Dict[str, Any]:
    tools, _ = _use_tools(state, "reporter_agent", ["write_report"])
    action = state.get("recommended_next_action", "needs_human_review")
    trace = _add_step(state, "reporter_agent",
                      f"Final report built. Recommendation for a person: {action} (advice only).", tools)
    out = G.compile_report({**state, "agent_trace": trace})
    return {**out, "agent_trace": trace}


# =============================================================================
# Build the team graph
# =============================================================================
SPECIALISTS = ["intake_agent", "matching_agent", "contract_agent",
               "writer_agent", "reviewer_agent", "reporter_agent"]


def create_team_graph():
    workflow = StateGraph(InvestigationState)
    workflow.add_node("supervisor_agent", supervisor_agent)
    workflow.add_node("intake_agent", intake_agent)
    workflow.add_node("matching_agent", matching_agent)
    workflow.add_node("contract_agent", contract_agent)
    workflow.add_node("writer_agent", writer_agent)
    workflow.add_node("reviewer_agent", reviewer_agent)
    workflow.add_node("reporter_agent", reporter_agent)

    workflow.add_edge(START, "supervisor_agent")
    workflow.add_conditional_edges(
        "supervisor_agent", route_from_supervisor, {name: name for name in SPECIALISTS}
    )
    # Every specialist reports back to the supervisor, except the reporter, which ends the run
    for name in SPECIALISTS:
        if name != "reporter_agent":
            workflow.add_edge(name, "supervisor_agent")
    workflow.add_edge("reporter_agent", END)
    return workflow.compile()


team_app = create_team_graph()
