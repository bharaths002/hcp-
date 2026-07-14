"""
edit_flow_node handles "actually change X" requests against an ALREADY
LOGGED interaction from this session. It re-uses the same extraction prompt
logic as the initial logging flow, but applies whatever it extracts directly
to the existing interaction via edit_interaction, rather than merging into
the in-progress draft (a rep saying "change sentiment to positive" while
editing shouldn't retroactively alter an unrelated field in a NEW draft
they might be starting next).

Limitation flagged deliberately: this only works when interaction_id is
already known from earlier in the SAME session (state["interaction_id"]).
Cross-session edits ("edit yesterday's meeting with Dr. Sharma" in a fresh
chat) need get_interaction_history to resolve the id first — noted as a
follow-up enhancement, not built here to keep this stage's scope contained.
"""
from langchain_core.messages import AIMessage

from app.agents.extraction import _build_messages, _parse_json_response
from app.agents.llm import get_fallback_llm, get_primary_llm
from app.agents.schemas import ExtractedFields
from app.agents.state import AgentState
from app.agents.tools.interaction_tools import edit_interaction


async def edit_flow_node(state: AgentState) -> dict:
    interaction_id = state.get("interaction_id")
    if not interaction_id:
        return {
            "messages": [AIMessage(
                content="I don't have a logged interaction to edit in this session yet. "
                        "Could you tell me which HCP and roughly when it was logged?"
            )]
        }

    last_message = state["messages"][-1]
    rep_text = getattr(last_message, "content", None) or str(last_message)
    messages = _build_messages(rep_text, current_draft=state["draft"])

    parsed = None
    for llm in (get_primary_llm(), get_fallback_llm()):
        try:
            response = await llm.ainvoke(messages)
            raw = _parse_json_response(response.content)
            parsed = ExtractedFields(**raw).model_dump(exclude_none=True)
            break
        except Exception:  # noqa: BLE001
            continue

    if not parsed:
        return {"messages": [AIMessage(content="Sorry, I couldn't quite parse that change — could you rephrase it?")]}

    edit_kwargs = {k: v for k, v in parsed.items() if v not in (None, "", [], {}) and k != "hcp_name_as_typed"}
    if not edit_kwargs:
        return {"messages": [AIMessage(content="I didn't catch a specific change to make — what would you like updated?")]}

    result = await edit_interaction.ainvoke({"interaction_id": interaction_id, **edit_kwargs})

    if result["success"]:
        changed = ", ".join(edit_kwargs.keys())
        # Keep the in-memory draft in sync with what was actually persisted —
        # without this, the chat's own confirmation summary AND the frontend
        # form (which reads state["draft"], not the DB row) would keep
        # showing stale pre-edit values even though the database is correct.
        draft = dict(state["draft"])
        draft.update(edit_kwargs)
        return {
            "draft": draft,
            "messages": [AIMessage(content=f"Updated interaction #{interaction_id} ({changed}).")],
        }
    else:
        return {"messages": [AIMessage(content=f"Couldn't apply that edit: {result['error']}")]}


async def cancel_node(state: AgentState) -> dict:
    return {
        "draft": {},
        "awaiting_confirmation": False,
        "messages": [AIMessage(content="No problem, discarded that draft. Let me know when you're ready to log something else.")],
    }


async def other_node(state: AgentState) -> dict:
    return {
        "messages": [AIMessage(content="I'm here to help log or update HCP interactions — let me know the details whenever you're ready.")],
    }