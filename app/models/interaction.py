import enum
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey,Text, func
from sqlalchemy.dialects.postgresql import ENUM, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.hcp import HCP


class InteractionType(str, enum.Enum):
    MEETING = "meeting"
    CALL = "call"
    EMAIL = "email"
    VIRTUAL_MEETING = "virtual_meeting"
    CONFERENCE = "conference"
    OTHER = "other"


class Sentiment(str, enum.Enum):
    POSITIVE = "positive"
    NEUTRAL = "neutral"
    NEGATIVE = "negative"


class LogSource(str, enum.Enum):
    FORM = "form"       # structured form path
    CHAT = "chat"       # conversational / AI-assisted path


class Interaction(Base):
    """
    A single logged HCP interaction. Mirrors every field on the
    'Log HCP Interaction' screen: HCP, type, date/time, attendees, topics,
    materials shared, samples distributed, sentiment, outcomes, follow-ups.
    """
    __tablename__ = "interactions"

    id: Mapped[int] = mapped_column(primary_key=True)

    hcp_id: Mapped[int] = mapped_column(ForeignKey("hcps.id", ondelete="RESTRICT"), nullable=False, index=True)
    rep_id: Mapped[int] = mapped_column(ForeignKey("reps.id", ondelete="RESTRICT"), nullable=False, index=True)

    interaction_type: Mapped[InteractionType] = mapped_column(
        ENUM(
            InteractionType,
            name="interaction_type_enum",
            create_type=True,
            values_callable=lambda enum_cls: [e.value for e in enum_cls],
        ),
        nullable=False,
    )
    interaction_datetime: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    # Free-typed names OR resolved rep/HCP ids down the line; kept simple as strings for now.
    attendees: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")

    topics_discussed: Mapped[str | None] = mapped_column(Text, nullable=True)

    # e.g. [{"name": "OncoBoost Phase III PDF", "material_id": "MAT-102"}]
    materials_shared: Mapped[list[dict]] = mapped_column(JSONB, default=list, server_default="[]")
    # e.g. [{"name": "OncoBoost 10mg", "quantity": 2, "batch_no": "B4471"}]
    samples_distributed: Mapped[list[dict]] = mapped_column(JSONB, default=list, server_default="[]")

    sentiment: Mapped[Sentiment | None] = mapped_column(
        ENUM(
            Sentiment,
            name="sentiment_enum",
            create_type=True,
            values_callable=lambda enum_cls: [e.value for e in enum_cls],
        ),
        nullable=True,
    )

    outcomes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Manually entered / agent-confirmed next steps.
    follow_up_actions: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")
    # Agent-generated suggestions shown in the "AI Suggested Follow-ups" panel,
    # kept separate so we can tell what the LLM proposed vs. what the rep accepted.
    ai_suggested_follow_ups: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")

    # Was this logged via the structured form or the chat/voice assistant?
    source: Mapped[LogSource] = mapped_column(
        ENUM(
            LogSource,
            name="log_source_enum",
            create_type=True,
            values_callable=lambda enum_cls: [e.value for e in enum_cls],
        ),
        nullable=False,
        default=LogSource.FORM,
    )
    # Raw chat transcript / voice-note transcript, kept for traceability when source == CHAT.
    raw_chat_transcript: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    hcp: Mapped["HCP"] = relationship(back_populates="interactions")