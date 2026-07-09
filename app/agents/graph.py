"""
Minimal LangGraph wiring for smoke-testing find_hcp + log_interaction against
the real DB, with NO LLM involved yet. Purpose: isolate graph/tool/DB wiring
bugs from LLM/prompt bugs — if this fails, the problem is in our code, not
in Groq or prompt design. Once this passes cleanly, extract_interaction_details
(the LLM layer) gets added as a node BEFORE resolve_hcp, feeding it a draft
instead of the draft being hand-built like it is in the test script.
"""
from app.agents.extraction import extract_interaction_node
from app.agents.state import AgentState
from app.agents.tools.hcp_tools import find_hcp
from app.agents.tools.interaction_tools import log_interaction
from langgraph.graph import END, StateGraph


async def resolve_hcp_node(state: AgentState) -> dict:
    draft = dict(state["draft"])

    if draft.get("hcp_id"):
        return {}  # already resolved, nothing to do

    name_query = draft.get("hcp_name_as_typed") or ""
    matches = await find_hcp.ainvoke({"name_query": name_query})

    missing = list(state.get("missing_fields", []))

    if len(matches) == 1:
        draft["hcp_id"] = matches[0]["id"]
        return {"draft": draft}
    elif len(matches) == 0:
        missing.append(f"hcp_not_found: no match for '{name_query}'")
        return {"missing_fields": missing}
    else:
        # Multiple matches — without an LLM/rep in the loop yet, this smoke
        # test can't disambiguate interactively, so it surfaces the ambiguity
        # rather than guessing. The real chat flow will ask the rep instead.
        missing.append(
            f"hcp_ambiguous: {len(matches)} matches for '{name_query}' — "
            f"ids {[m['id'] for m in matches]}"
        )
        return {"missing_fields": missing}


async def log_interaction_node(state: AgentState) -> dict:
    draft = state["draft"]

    if not draft.get("hcp_id"):
        missing = list(state.get("missing_fields", []))
        missing.append("cannot_log: hcp_id unresolved")
        return {"missing_fields": missing}

    result = await log_interaction.ainvoke({
        "hcp_id": draft["hcp_id"],
        "rep_id": state["rep_id"],
        "interaction_type": draft.get("interaction_type", "meeting"),
        "interaction_datetime": draft.get("interaction_datetime"),
        "topics_discussed": draft.get("topics_discussed", ""),
        "attendees": draft.get("attendees", []),
        "materials_shared": draft.get("materials_shared", []),
        "samples_distributed": draft.get("samples_distributed", []),
        "sentiment": draft.get("sentiment"),
        "outcomes": draft.get("outcomes"),
        "follow_up_actions": draft.get("follow_up_actions", []),
        "ai_suggested_follow_ups": draft.get("ai_suggested_follow_ups", []),
        "source": draft.get("source", "chat"),
        "raw_chat_transcript": draft.get("raw_chat_transcript"),
    })

    if result["success"]:
        return {"interaction_id": result["interaction_id"]}
    else:
        missing = list(state.get("missing_fields", []))
        missing.append(f"log_failed: {result['error']}")
        return {"missing_fields": missing}


def build_agent_graph(checkpointer=None):
    """
    checkpointer=None for this smoke-test stage (single-shot, no resumable
    session needed yet). The Postgres checkpointer gets passed in once the
    chat/LLM layer is added, where multi-turn state actually matters.
    """
    graph = StateGraph(AgentState)
    graph.add_node("extract_interaction", extract_interaction_node)
    graph.add_node("resolve_hcp", resolve_hcp_node)
    graph.add_node("log_interaction", log_interaction_node)
    graph.set_entry_point("extract_interaction")
    graph.add_edge("extract_interaction", "resolve_hcp")
    graph.add_edge("resolve_hcp", "log_interaction")
    graph.add_edge("log_interaction", END)
    return graph.compile(checkpointer=checkpointer)














# """
# Minimal LangGraph wiring for smoke-testing find_hcp + log_interaction against
# the real DB, with NO LLM involved yet. Purpose: isolate graph/tool/DB wiring
# bugs from LLM/prompt bugs — if this fails, the problem is in our code, not
# in Groq or prompt design. Once this passes cleanly, extract_interaction_details
# (the LLM layer) gets added as a node BEFORE resolve_hcp, feeding it a draft
# instead of the draft being hand-built like it is in the test script.
# """
# from app.agents.state import AgentState
# from app.agents.tools.hcp_tools import find_hcp
# from app.agents.tools.interaction_tools import log_interaction
# from langgraph.graph import END, StateGraph


# async def resolve_hcp_node(state: AgentState) -> dict:
#     draft = dict(state["draft"])

#     if draft.get("hcp_id"):
#         return {}  # already resolved, nothing to do

#     name_query = draft.get("hcp_name_as_typed") or ""
#     matches = await find_hcp.ainvoke({"name_query": name_query})

#     missing = list(state.get("missing_fields", []))

#     if len(matches) == 1:
#         draft["hcp_id"] = matches[0]["id"]
#         return {"draft": draft}
#     elif len(matches) == 0:
#         missing.append(f"hcp_not_found: no match for '{name_query}'")
#         return {"missing_fields": missing}
#     else:
#         # Multiple matches — without an LLM/rep in the loop yet, this smoke
#         # test can't disambiguate interactively, so it surfaces the ambiguity
#         # rather than guessing. The real chat flow will ask the rep instead.
#         missing.append(
#             f"hcp_ambiguous: {len(matches)} matches for '{name_query}' — "
#             f"ids {[m['id'] for m in matches]}"
#         )
#         return {"missing_fields": missing}


# async def log_interaction_node(state: AgentState) -> dict:
#     draft = state["draft"]

#     if not draft.get("hcp_id"):
#         missing = list(state.get("missing_fields", []))
#         missing.append("cannot_log: hcp_id unresolved")
#         return {"missing_fields": missing}

#     result = await log_interaction.ainvoke({
#         "hcp_id": draft["hcp_id"],
#         "rep_id": state["rep_id"],
#         "interaction_type": draft.get("interaction_type", "meeting"),
#         "interaction_datetime": draft.get("interaction_datetime"),
#         "topics_discussed": draft.get("topics_discussed", ""),
#         "attendees": draft.get("attendees", []),
#         "materials_shared": draft.get("materials_shared", []),
#         "samples_distributed": draft.get("samples_distributed", []),
#         "sentiment": draft.get("sentiment"),
#         "outcomes": draft.get("outcomes"),
#         "follow_up_actions": draft.get("follow_up_actions", []),
#         "ai_suggested_follow_ups": draft.get("ai_suggested_follow_ups", []),
#         "source": draft.get("source", "chat"),
#         "raw_chat_transcript": draft.get("raw_chat_transcript"),
#     })

#     if result["success"]:
#         return {"interaction_id": result["interaction_id"]}
#     else:
#         missing = list(state.get("missing_fields", []))
#         missing.append(f"log_failed: {result['error']}")
#         return {"missing_fields": missing}


# def build_agent_graph(checkpointer=None):
#     """
#     checkpointer=None for this smoke-test stage (single-shot, no resumable
#     session needed yet). The Postgres checkpointer gets passed in once the
#     chat/LLM layer is added, where multi-turn state actually matters.
#     """
#     graph = StateGraph(AgentState)
#     graph.add_node("resolve_hcp", resolve_hcp_node)
#     graph.add_node("log_interaction", log_interaction_node)
#     graph.set_entry_point("resolve_hcp")
#     graph.add_edge("resolve_hcp", "log_interaction")
#     graph.add_edge("log_interaction", END)
#     return graph.compile(checkpointer=checkpointer)