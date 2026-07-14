"""
Classifies what the rep's latest message is trying to do, so the graph can
route to the right branch. This runs on EVERY turn (every HTTP request in
the eventual API), using the checkpointer-restored state to know context
like "were we waiting on a yes/no?" or "is there already a logged
interaction this session?".

Intents:
- "provide_info": rep is giving/continuing interaction details (default
  when building up a draft — most messages during initial logging).
- "confirm": rep is approving a summary we showed them ("yes", "looks
  good", "correct").
- "edit_request": rep wants to change something on an ALREADY-LOGGED
  interaction ("actually change the sentiment to positive").
- "cancel": rep wants to abandon the current in-progress draft.
- "other": small talk, unrelated question — no state-changing action taken.
"""
import json
import re

from langchain_core.messages import HumanMessage, SystemMessage

from app.agents.llm import get_primary_llm
from app.agents.state import AgentState

CLASSIFY_SYSTEM_PROMPT = (
    "You classify a pharma sales rep's chat message into exactly one intent "
    "for a CRM agent. Respond with ONLY a raw JSON object, no markdown, no "
    'commentary: {{"intent": "<one of: provide_info, confirm, edit_request, '
    'cancel, other>"}}\n\n'
    "Context for this turn:\n"
    "- awaiting_confirmation: {awaiting_confirmation} (true means the agent "
    "just showed the rep a summary and is waiting for a yes/no)\n"
    "- has_existing_logged_interaction: {has_existing} (true means an "
    "interaction was already logged earlier in this session, so edit "
    "requests are plausible)\n\n"
    "Rules:\n"
    "- If awaiting_confirmation is true and the message is affirmative "
    "('yes', 'correct', 'looks good', 'log it') -> confirm.\n"
    "- If awaiting_confirmation is true and the message asks to change "
    "something before logging ('actually make it negative') -> provide_info "
    "(it's still refining the draft, not editing a persisted record).\n"
    "- If has_existing_logged_interaction is true and the message asks to "
    "change something already logged ('change the sentiment on that to "
    "positive') -> edit_request.\n"
    "- If the message describes a new interaction or adds details "
    "(HCP name, topics, sentiment, materials, etc.) -> provide_info.\n"
    "- If the rep wants to abandon/discard -> cancel.\n"
    "- Anything else (greetings, unrelated questions) -> other."
)


AFFIRMATIVE_WORDS = {"yes", "yeah", "yep", "correct", "confirm", "confirmed", "log it", "looks good", "that's right", "sounds good"}
NEGATIVE_WORDS = {"no", "nope", "cancel", "discard", "never mind", "forget it"}
EDIT_TRIGGER_WORDS = {"change", "update", "actually", "modify", "edit", "fix that", "correct that"}


async def classify_intent_node(state: AgentState) -> dict:
    last_message = state["messages"][-1]
    rep_text = getattr(last_message, "content", None) or str(last_message)
    normalized = rep_text.strip().lower()

    if state.get("awaiting_confirmation"):
        if any(word in normalized for word in AFFIRMATIVE_WORDS) and len(normalized) < 40:
            return {"intent": "confirm"}
        if any(word in normalized for word in NEGATIVE_WORDS) and len(normalized) < 40:
            return {"intent": "cancel"}

    # We just asked a clarifying question (missing HCP/type/datetime) — almost
    # any reply here is an attempt to answer it, even a bare word like "today"
    # or a date. These are too short/ambiguous for the LLM to reliably read as
    # provide_info out of context, so skip the LLM and assume that's what it
    # is, unless it's clearly a cancel.
    elif state.get("awaiting_clarification"):
        if any(word in normalized for word in NEGATIVE_WORDS) and len(normalized) < 40:
            return {"intent": "cancel"}
        return {"intent": "provide_info"}

    # Once something is already logged this session (and we're not mid-way
    # through confirming a fresh draft), a "change X" style message almost
    # always means "edit the thing I just logged" — the LLM was not
    # reliably picking this rule out of the prompt on its own.
    elif state.get("interaction_id") is not None:
        if any(word in normalized for word in EDIT_TRIGGER_WORDS):
            return {"intent": "edit_request"}

    system_prompt = CLASSIFY_SYSTEM_PROMPT.format(
        awaiting_confirmation=state.get("awaiting_confirmation", False),
        has_existing=state.get("interaction_id") is not None,
    )

    try:
        llm = get_primary_llm(temperature=0.0)
        response = await llm.ainvoke([
            SystemMessage(content=system_prompt),
            HumanMessage(content=rep_text),
        ])
        # gemma2-9b-it doesn't always return PURE JSON despite instructions —
        # pull out the first {...} substring rather than requiring the whole
        # response to be valid JSON on its own.
        match = re.search(r"\{[^{}]*\}", response.content)
        if not match:
            raise ValueError(f"No JSON object found in response: {response.content!r}")
        intent = json.loads(match.group(0)).get("intent", "provide_info")
        if intent not in ("provide_info", "confirm", "edit_request", "cancel", "other"):
            intent = "provide_info"
    except Exception:  # noqa: BLE001 — default to the safest assumption on any failure
        intent = "provide_info"

    return {"intent": intent}