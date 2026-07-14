"""
Request/response models for the FastAPI layer. Kept separate from the
SQLAlchemy models (app/models/) and the LLM-extraction schema
(app/agents/schemas.py) — this is the third and final schema layer, the one
that defines the actual HTTP contract the frontend codes against.
"""
from pydantic import BaseModel


# ---------- Chat path (LLM-driven, conversational) ----------

class ChatRequest(BaseModel):
    thread_id: str          # one per rep chat session — same id across a conversation
    message: str
    rep_id: int | None = None  # defaults to the mock rep if omitted


class ChatResponse(BaseModel):
    reply: str
    draft: dict
    interaction_id: int | None
    awaiting_confirmation: bool


# ---------- Structured-form path (no LLM — direct tool calls) ----------

class SavedInteractionOut(BaseModel):
    id: int
    hcp_id: int
    hcp_name: str
    interaction_type: str
    interaction_datetime: str
    topics_discussed: str | None
    materials_shared: list[dict]
    samples_distributed: list[dict]
    sentiment: str | None
    outcomes: str | None
    follow_up_actions: list[str]
    ai_suggested_follow_ups: list[str]
    source: str

class HCPCreateRequest(BaseModel):
    name: str
    specialty: str | None = None
    hospital_affiliation: str | None = None

class InteractionCreateRequest(BaseModel):
    hcp_id: int
    rep_id: int | None = None
    interaction_type: str
    interaction_datetime: str
    topics_discussed: str = ""
    attendees: list[str] = []
    materials_shared: list[dict] = []
    samples_distributed: list[dict] = []
    sentiment: str | None = None
    outcomes: str | None = None
    follow_up_actions: list[str] = []


class InteractionUpdateRequest(BaseModel):
    interaction_type: str | None = None
    interaction_datetime: str | None = None
    topics_discussed: str | None = None
    attendees: list[str] | None = None
    materials_shared: list[dict] | None = None
    samples_distributed: list[dict] | None = None
    sentiment: str | None = None
    outcomes: str | None = None
    follow_up_actions: list[str] | None = None


class InteractionActionResponse(BaseModel):
    success: bool
    interaction_id: int | None = None
    error: str | None = None


class HCPMatch(BaseModel):
    id: int
    name: str
    specialty: str | None
    hospital_affiliation: str | None


class InteractionHistoryItem(BaseModel):
    id: int
    interaction_type: str
    interaction_datetime: str
    topics_discussed: str | None
    sentiment: str | None
    outcomes: str | None