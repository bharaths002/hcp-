"""
The conversational path: the rep's chat panel POSTs here on every message.
The graph (with its Postgres checkpointer) handles all multi-turn state —
this route is a thin wrapper that just figures out whether a thread_id is
brand new (needs full initial state) or continuing (checkpointer already
has it), invokes the graph, and shapes the response for the frontend.
"""
from langchain_core.messages import HumanMessage

from app.api.schemas import ChatRequest, ChatResponse
from app.core.config import settings
from fastapi import APIRouter, Request

router = APIRouter(tags=["chat"])


@router.post("/chat", response_model=ChatResponse)
async def chat(request: Request, body: ChatRequest) -> ChatResponse:
    graph = request.app.state.graph
    config = {"configurable": {"thread_id": body.thread_id}}

    existing_state = await graph.aget_state(config)

    if existing_state.values:
        # Thread already has checkpointed history — just supply the new message.
        input_state = {"messages": [HumanMessage(content=body.message)]}
    else:
        # Brand new thread — needs the full initial state shape.
        input_state = {
            "messages": [HumanMessage(content=body.message)],
            "rep_id": body.rep_id or settings.MOCK_REP_ID,
            "draft": {},
            "interaction_id": None,
            "missing_fields": [],
            "awaiting_confirmation": False,
            "awaiting_clarification": False,
            "intent": None,
        }

    result = await graph.ainvoke(input_state, config=config)
    last_ai_message = result["messages"][-1]

    return ChatResponse(
        reply=getattr(last_ai_message, "content", str(last_ai_message)),
        draft=result.get("draft", {}),
        interaction_id=result.get("interaction_id"),
        awaiting_confirmation=result.get("awaiting_confirmation", False),
    )