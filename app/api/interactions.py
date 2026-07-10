"""
The structured-form path: when the rep fills out the visible form fields
directly instead of chatting, these routes call the same underlying tools
(log_interaction, edit_interaction, get_interaction_history, find_hcp)
directly — completely bypassing the LLM/graph. This is the "reporting"
path you described: same data, same validation, just no NLU step needed
since the rep already picked exact values from dropdowns/fields.
"""
from app.agents.tools.hcp_tools import find_hcp
from app.agents.tools.interaction_tools import edit_interaction, get_interaction_history, log_interaction
from app.api.schemas import (
    HCPMatch,
    InteractionActionResponse,
    InteractionCreateRequest,
    InteractionHistoryItem,
    InteractionUpdateRequest,
)
from app.core.config import settings
from fastapi import APIRouter, HTTPException, Query

router = APIRouter(tags=["interactions"])


@router.get("/hcps/search", response_model=list[HCPMatch])
async def search_hcps(q: str = Query(..., min_length=1)) -> list[HCPMatch]:
    matches = await find_hcp.ainvoke({"name_query": q})
    return [HCPMatch(**m) for m in matches]


@router.post("/interactions", response_model=InteractionActionResponse)
async def create_interaction(body: InteractionCreateRequest) -> InteractionActionResponse:
    result = await log_interaction.ainvoke({
        "hcp_id": body.hcp_id,
        "rep_id": body.rep_id or settings.MOCK_REP_ID,
        "interaction_type": body.interaction_type,
        "interaction_datetime": body.interaction_datetime,
        "topics_discussed": body.topics_discussed,
        "attendees": body.attendees,
        "materials_shared": body.materials_shared,
        "samples_distributed": body.samples_distributed,
        "sentiment": body.sentiment,
        "outcomes": body.outcomes,
        "follow_up_actions": body.follow_up_actions,
        "ai_suggested_follow_ups": [],
        "source": "form",
        "raw_chat_transcript": None,
    })
    if not result["success"]:
        raise HTTPException(status_code=400, detail=result["error"])
    return InteractionActionResponse(**result)


@router.patch("/interactions/{interaction_id}", response_model=InteractionActionResponse)
async def update_interaction(interaction_id: int, body: InteractionUpdateRequest) -> InteractionActionResponse:
    update_fields = body.model_dump(exclude_none=True)
    result = await edit_interaction.ainvoke({"interaction_id": interaction_id, **update_fields})
    if not result["success"]:
        raise HTTPException(status_code=400, detail=result["error"])
    return InteractionActionResponse(**result)


@router.get("/interactions/hcp/{hcp_id}", response_model=list[InteractionHistoryItem])
async def hcp_interaction_history(hcp_id: int, limit: int = Query(5, ge=1, le=50)) -> list[InteractionHistoryItem]:
    history = await get_interaction_history.ainvoke({"hcp_id": hcp_id, "limit": limit})
    return [InteractionHistoryItem(**h) for h in history]