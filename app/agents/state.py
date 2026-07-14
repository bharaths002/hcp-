"""
LangGraph state for the HCP interaction-logging agent.

Design note: `draft` mirrors the Interaction model's loggable fields. It gets
progressively filled as the rep chats, is shown live in the structured form
(frontend reads this via the API), and only becomes a real `Interaction` row
once `log_interaction` is invoked with a complete-enough draft. `interaction_id`
is set once persisted — its presence is what `edit_interaction` uses to know
it's patching an existing row rather than needing a fresh log.
"""
from typing import Annotated, Any, TypedDict

from langgraph.graph.message import add_messages


class InteractionDraft(TypedDict, total=False):
    hcp_id: int | None
    hcp_name_as_typed: str | None       # raw name before resolution, kept for disambiguation prompts
    interaction_type: str | None
    interaction_datetime: str | None    # ISO string; parsed/validated before persistence
    attendees: list[str]
    topics_discussed: str | None
    materials_shared: list[dict[str, Any]]
    samples_distributed: list[dict[str, Any]]
    sentiment: str | None
    outcomes: str | None
    follow_up_actions: list[str]
    ai_suggested_follow_ups: list[str]


class AgentState(TypedDict):
    # Full chat history for this session; add_messages appends rather than overwrites.
    messages: Annotated[list, add_messages]

    rep_id: int
    draft: InteractionDraft

    # Set once the draft has been persisted via log_interaction; edit_interaction
    # operates on this id. None means "nothing logged yet in this session."
    interaction_id: int | None

    # Fields the agent still needs before it can log — drives clarification questions.
    missing_fields: list[str]

    # True once the agent has shown the rep a summary and is waiting on a yes/no
    # before actually calling log_interaction (avoids silently logging on a guess).
    awaiting_confirmation: bool

    # Set by classify_intent_node each turn; drives conditional routing.
    # One of: "provide_info", "confirm", "edit_request", "cancel", "other".
    intent: str | None

    # True when ask_or_confirm_node just asked a clarifying question (missing
    # HCP/type/datetime) and is waiting on an answer — distinct from
    # awaiting_confirmation (which means a full summary was shown instead).
    awaiting_clarification: bool