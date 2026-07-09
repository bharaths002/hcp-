"""
Validates the LLM's raw JSON extraction before it ever touches the draft
state. All fields optional — the LLM is instructed to leave anything
unmentioned as null rather than guessing, and this schema just gives us a
typed, safe object to work with instead of trusting raw dict access.
"""
from pydantic import BaseModel, Field


class ExtractedFields(BaseModel):
    hcp_name_as_typed: str | None = None
    interaction_type: str | None = None
    interaction_datetime: str | None = None
    attendees: list[str] = Field(default_factory=list)
    topics_discussed: str | None = None
    materials_shared: list[dict] = Field(default_factory=list)
    samples_distributed: list[dict] = Field(default_factory=list)
    sentiment: str | None = None
    outcomes: str | None = None
    follow_up_actions: list[str] = Field(default_factory=list)