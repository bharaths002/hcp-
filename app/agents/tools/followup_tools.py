"""
Tool 5 of 5: suggest_follow_ups — given a completed (or in-progress)
interaction, asks the LLM to propose concrete next actions. This is what
populates the "AI Suggested Follow-ups" panel in the UI, kept deliberately
separate from follow_up_actions (see interaction.py's model docstring) so we
always know what the AI proposed vs. what the rep actually accepted.

Kept as a plain LLM call rather than a DB-touching tool — it's a pure
suggestion generator, no persistence side effects, which makes it cheap to
re-run if the rep wants different ideas.
"""
import json

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import tool
import re

from app.agents.llm import get_primary_llm

SUGGESTION_SYSTEM_PROMPT = (
    "You are a sales-effectiveness assistant for a pharmaceutical field rep CRM. "
    "Given a summary of an HCP interaction, propose 2-4 concrete, specific "
    "follow-up actions the rep should consider. Favor concrete actions over "
    "vague ones — e.g. 'Send OncoBoost Phase III PDF' rather than 'Follow up "
    "with more information'. Base suggestions ONLY on what's in the summary; "
    "do not invent details about the HCP that weren't mentioned.\n\n"
    "Respond with ONLY a raw JSON array of strings, no markdown fences, no "
    'commentary. Example: ["Schedule follow-up meeting in 2 weeks", '
    '"Add Dr. Sharma to advisory board invite list"]'
)


@tool
async def suggest_follow_ups(interaction_summary: str) -> list[str]:
    """
    Generate suggested follow-up actions based on an interaction summary.

    Args:
        interaction_summary: A short description of what happened — e.g.
            "Meeting with Dr. Sharma, discussed OncoBoost Phase III data,
            positive sentiment, she wants to review data further."

    Returns:
        A list of 2-4 suggested follow-up action strings. Returns an empty
        list if the LLM call fails — callers should treat this as
        "no suggestions available" rather than an error, since suggestions
        are optional/non-blocking.
    """
    messages = [
        SystemMessage(content=SUGGESTION_SYSTEM_PROMPT),
        HumanMessage(content=interaction_summary),
    ]

    try:
        llm = get_primary_llm(temperature=0.4)  # a bit more creative than extraction
        response = await llm.ainvoke(messages)       
        match = re.search(r"\[.*\]", response.content, re.DOTALL)
        if not match:
            return []
        suggestions = json.loads(match.group(0))
        if isinstance(suggestions, list):
            return [str(s) for s in suggestions]
        return []
    except Exception:  # noqa: BLE001
        return []