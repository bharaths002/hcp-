"""
Full multi-turn conversational graph for HCP interaction logging.

Turn flow (each HTTP request = one graph invocation, resumed via the
Postgres checkpointer using a per-conversation thread_id):

    classify_intent
        |-- provide_info --> extract_interaction -> resolve_hcp -> ask_or_confirm --> END
        |-- confirm       --> log_interaction -> suggest_followups --> END
        |-- edit_request  --> edit_flow --> END
        |-- cancel        --> cancel_node --> END
        `-- other         --> other_node --> END

"confirm" only actually logs if awaiting_confirmation was True going into
this turn (checked inside route_after_classify) — otherwise there's nothing
to confirm, and it's routed to other_node instead of guessing.
"""
from app.agents.classify import classify_intent_node
from app.agents.confirmation import ask_or_confirm_node
from app.agents.extraction import extract_interaction_node
from app.agents.followup_node import suggest_followups_node
from app.agents.misc_nodes import cancel_node, edit_flow_node, other_node
from app.agents.state import AgentState
from app.agents.tools.hcp_tools import find_hcp
from app.agents.tools.interaction_tools import edit_interaction, log_interaction
from langgraph.graph import END, StateGraph


async def resolve_hcp_node(state: AgentState) -> dict:
    draft = dict(state["draft"])

    if draft.get("hcp_id"):
        return {}

    name_query = draft.get("hcp_name_as_typed") or ""
    if not name_query:
        return {}

    matches = await find_hcp.ainvoke({"name_query": name_query})
    missing = list(state.get("missing_fields", []))

    if len(matches) == 1:
        draft["hcp_id"] = matches[0]["id"]
        return {"draft": draft}
    elif len(matches) == 0:
        missing.append(f"hcp_not_found: I couldn't find an HCP matching '{name_query}'.")
        return {"missing_fields": missing}
    else:
        options = ", ".join(f"{m['name']} ({m['hospital_affiliation'] or 'no affiliation on file'})" for m in matches)
        missing.append(f"hcp_ambiguous: I found a few matches for '{name_query}': {options}. Which one did you mean?")
        return {"missing_fields": missing}


async def log_interaction_node(state: AgentState) -> dict:
    draft = state["draft"]

    if not draft.get("hcp_id"):
        missing = list(state.get("missing_fields", []))
        missing.append("cannot_log: hcp_id unresolved")
        return {"missing_fields": missing}

    existing_id = state.get("interaction_id")

    if existing_id:
        # Already logged once this session — a further "confirm" here means
        # the rep refined the draft afterward (added a material, a follow-up,
        # etc.), so patch that SAME record instead of creating a duplicate row.
        result = await edit_interaction.ainvoke({
            "interaction_id": existing_id,
            "interaction_type": draft.get("interaction_type"),
            "interaction_datetime": draft.get("interaction_datetime"),
            "topics_discussed": draft.get("topics_discussed"),
            "attendees": draft.get("attendees"),
            "materials_shared": draft.get("materials_shared"),
            "samples_distributed": draft.get("samples_distributed"),
            "sentiment": draft.get("sentiment"),
            "outcomes": draft.get("outcomes"),
            "follow_up_actions": draft.get("follow_up_actions"),
        })
        if result["success"]:
            return {"interaction_id": result["interaction_id"]}
        missing = list(state.get("missing_fields", []))
        missing.append(f"log_failed: {result['error']}")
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


def route_after_classify(state: AgentState) -> str:
    intent = state.get("intent", "provide_info")

    if intent == "confirm":
        return "log_interaction" if state.get("awaiting_confirmation") else "other_node"
    if intent == "edit_request":
        return "edit_flow"
    if intent == "cancel":
        return "cancel_node"
    if intent == "other":
        return "other_node"
    return "extract_interaction"  # provide_info, and the default fallback


def build_agent_graph(checkpointer=None):
    graph = StateGraph(AgentState)

    graph.add_node("classify_intent", classify_intent_node)
    graph.add_node("extract_interaction", extract_interaction_node)
    graph.add_node("resolve_hcp", resolve_hcp_node)
    graph.add_node("ask_or_confirm", ask_or_confirm_node)
    graph.add_node("log_interaction", log_interaction_node)
    graph.add_node("suggest_followups", suggest_followups_node)
    graph.add_node("edit_flow", edit_flow_node)
    graph.add_node("cancel_node", cancel_node)
    graph.add_node("other_node", other_node)

    graph.set_entry_point("classify_intent")

    graph.add_conditional_edges("classify_intent", route_after_classify, {
        "extract_interaction": "extract_interaction",
        "log_interaction": "log_interaction",
        "edit_flow": "edit_flow",
        "cancel_node": "cancel_node",
        "other_node": "other_node",
    })

    graph.add_edge("extract_interaction", "resolve_hcp")
    graph.add_edge("resolve_hcp", "ask_or_confirm")
    graph.add_edge("ask_or_confirm", END)

    graph.add_edge("log_interaction", "suggest_followups")
    graph.add_edge("suggest_followups", END)

    graph.add_edge("edit_flow", END)
    graph.add_edge("cancel_node", END)
    graph.add_edge("other_node", END)

    return graph.compile(checkpointer=checkpointer)