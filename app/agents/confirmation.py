"""
Runs right after resolve_hcp. Decides one of two things:
  1. Something required is still missing (HCP unresolved/ambiguous,
     interaction_type, or interaction_datetime) -> ask a clarifying question,
     leave awaiting_confirmation False so the next turn goes back through
     provide_info -> extract -> resolve_hcp -> here again.
  2. Everything required is present -> show a plain-language summary and set
     awaiting_confirmation True, so next turn's classify_intent can treat a
     "yes" as `confirm` rather than more info.

Deliberately NOT calling log_interaction here — logging only happens after
an explicit rep confirmation (see graph.py's routing), so the agent never
persists on a guess.
"""
from langchain_core.messages import AIMessage

from app.agents.state import AgentState

REQUIRED_FIELDS = ["hcp_id", "interaction_type", "interaction_datetime"]

FIELD_LABELS = {
    "hcp_id": "which HCP this was with",
    "interaction_type": "the interaction type (meeting, call, email, etc.)",
    "interaction_datetime": "when this happened",
}


def _summarize_draft(draft: dict, is_update: bool = False) -> str:
    lines = ["Here's what I've got — let me know if anything needs fixing:"]
    if draft.get("hcp_name_as_typed"):
        lines.append(f"- HCP: {draft['hcp_name_as_typed']}")
    if draft.get("interaction_type"):
        lines.append(f"- Type: {draft['interaction_type']}")
    if draft.get("interaction_datetime"):
        lines.append(f"- When: {draft['interaction_datetime']}")
    if draft.get("topics_discussed"):
        lines.append(f"- Topics: {draft['topics_discussed']}")
    if draft.get("sentiment"):
        lines.append(f"- Sentiment: {draft['sentiment']}")
    if draft.get("materials_shared"):
        names = ", ".join(m.get("name", "?") for m in draft["materials_shared"])
        lines.append(f"- Materials shared: {names}")
    if draft.get("samples_distributed"):
        samples = ", ".join(f"{s.get('name', '?')} (x{s.get('quantity', '?')})" for s in draft["samples_distributed"])
        lines.append(f"- Samples distributed: {samples}")    
    if draft.get("outcomes"):
        lines.append(f"- Outcomes: {draft['outcomes']}")
    if draft.get("follow_up_actions"):
        lines.append(f"- Follow-ups: {', '.join(draft['follow_up_actions'])}")
    lines.append("\nShall I save these updates?" if is_update else "\nShall I log this?")
    return "\n".join(lines)


async def ask_or_confirm_node(state: AgentState) -> dict:
    draft = state["draft"]
    still_missing_required = [f for f in REQUIRED_FIELDS if not draft.get(f)]
    tool_level_issues = [m for m in state.get("missing_fields", []) if m.startswith(("hcp_not_found", "hcp_ambiguous"))]

    if still_missing_required or tool_level_issues:
        needed_labels = [FIELD_LABELS[f] for f in still_missing_required if f in FIELD_LABELS]
        parts = []
        if tool_level_issues:
            parts.append(tool_level_issues[0].split(": ", 1)[-1])
        if needed_labels:
            parts.append("Could you tell me " + " and ".join(needed_labels) + "?")
        question = " ".join(parts) if parts else "Could you give me a bit more detail?"
        return {
            "messages": [AIMessage(content=question)],
            "awaiting_confirmation": False,
            "awaiting_clarification": True,
        }

    summary = _summarize_draft(draft, is_update=state.get("interaction_id") is not None)
    return {
        "messages": [AIMessage(content=summary)],
        "awaiting_confirmation": True,
        "awaiting_clarification": False,
    }