"""
Runs immediately after a successful log_interaction. Calls suggest_follow_ups
with a short summary of what was just logged, stores the suggestions on the
draft (ai_suggested_follow_ups — kept separate from the rep's own
follow_up_actions, per the Interaction model's design), and tells the rep
what was logged plus the suggestions.
"""
from langchain_core.messages import AIMessage

from app.agents.state import AgentState
from app.agents.tools.followup_tools import suggest_follow_ups


def _build_summary_for_suggestions(draft: dict) -> str:
    parts = [f"Interaction type: {draft.get('interaction_type', 'meeting')}."]
    if draft.get("topics_discussed"):
        parts.append(f"Discussed: {draft['topics_discussed']}.")
    if draft.get("sentiment"):
        parts.append(f"Sentiment: {draft['sentiment']}.")
    if draft.get("outcomes"):
        parts.append(f"Outcome: {draft['outcomes']}.")
    return " ".join(parts)


async def suggest_followups_node(state: AgentState) -> dict:
    draft = dict(state["draft"])

    # If logging itself failed, don't bother suggesting follow-ups.
    if not state.get("interaction_id"):
        return {}

    summary = _build_summary_for_suggestions(draft)
    suggestions = await suggest_follow_ups.ainvoke({"interaction_summary": summary})
    draft["ai_suggested_follow_ups"] = suggestions

    message_lines = [f"✅ Logged (interaction #{state['interaction_id']})."]
    if suggestions:
        message_lines.append("\nSuggested follow-ups:")
        message_lines.extend(f"- {s}" for s in suggestions)

    return {
        "draft": draft,
        "messages": [AIMessage(content="\n".join(message_lines))],
        "awaiting_confirmation": False,
    }