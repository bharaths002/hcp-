"""
Tool 2 of 5 (mandatory): log_interaction — persists a completed interaction
draft as a real `Interaction` row.

This tool does NOT do entity extraction itself — that's a separate
responsibility (see extract_interaction_details in this same module), kept
apart so the agent graph can extract → confirm with the rep → THEN call this
tool, rather than silently writing to the DB the moment text is parsed. This
also means log_interaction can be called from the structured-form path too
(the rep hits "Log" on the form) without going through the LLM at all.
"""
from datetime import datetime, timezone

from dateutil import parser as date_parser
from langchain_core.tools import tool
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models import HCP, Interaction, InteractionType, LogSource, Sentiment, Rep


@tool
async def log_interaction(
    hcp_id: int,
    rep_id: int,
    interaction_type: str,
    interaction_datetime: str,
    topics_discussed: str = "",
    attendees: list[str] | None = None,
    materials_shared: list[dict] | None = None,
    samples_distributed: list[dict] | None = None,
    sentiment: str | None = None,
    outcomes: str | None = None,
    follow_up_actions: list[str] | None = None,
    ai_suggested_follow_ups: list[str] | None = None,
    source: str = "chat",
    raw_chat_transcript: str | None = None,
) -> dict:
    """
    Persist a new HCP interaction record. Call this only after the rep has
    confirmed the extracted details are correct — do not call speculatively.

    Args:
        hcp_id: The resolved HCP's database id (from find_hcp — never guess this).
        rep_id: The logging rep's id (from session context, not the chat text).
        interaction_type: One of "meeting", "call", "email", "virtual_meeting",
            "conference", "other".
        interaction_datetime: ISO 8601 or natural-language date/time
            (e.g. "2026-07-09T14:30:00" or "today at 2:30pm"); this tool parses it.
        topics_discussed: Free-text summary of what was discussed.
        attendees: Other people present besides the HCP and rep, if any.
        materials_shared: e.g. [{"name": "OncoBoost Phase III PDF"}].
        samples_distributed: e.g. [{"name": "OncoBoost 10mg", "quantity": 2}].
        sentiment: One of "positive", "neutral", "negative".
        outcomes: Key outcomes or agreements from the interaction.
        follow_up_actions: Next steps the rep committed to.
        ai_suggested_follow_ups: Follow-ups the agent proposed (kept separate
            from follow_up_actions so we know what the rep actually accepted).
        source: "form" or "chat" — which UI path produced this record.
        raw_chat_transcript: Original chat text, if source == "chat".

    Returns:
        {"success": True, "interaction_id": <id>} on success, or
        {"success": False, "error": "<message>"} on failure (e.g. bad HCP id,
        unparseable datetime) — the agent should relay the error to the rep
        rather than retrying blindly.
    """
    try:
        parsed_type = InteractionType(interaction_type)
    except ValueError:
        return {"success": False, "error": f"Invalid interaction_type '{interaction_type}'"}

    parsed_sentiment = None
    if sentiment:
        try:
            parsed_sentiment = Sentiment(sentiment)
        except ValueError:
            return {"success": False, "error": f"Invalid sentiment '{sentiment}'"}

    try:
        parsed_dt = date_parser.parse(interaction_datetime)
        if parsed_dt.tzinfo is None:
            parsed_dt = parsed_dt.replace(tzinfo=timezone.utc)
    except (ValueError, OverflowError):
        return {"success": False, "error": f"Could not parse interaction_datetime '{interaction_datetime}'"}

    async with AsyncSessionLocal() as session:
        hcp = await session.get(HCP, hcp_id)
        if not hcp:
            return {"success": False, "error": f"No HCP found with id {hcp_id}"}

        rep = await session.get(Rep, rep_id)
        if not rep:
            return {"success": False, "error": f"No rep found with id {rep_id}"}

        interaction = Interaction(
            hcp_id=hcp_id,
            rep_id=rep_id,
            interaction_type=parsed_type,
            interaction_datetime=parsed_dt,
            attendees=attendees or [],
            topics_discussed=topics_discussed or None,
            materials_shared=materials_shared or [],
            samples_distributed=samples_distributed or [],
            sentiment=parsed_sentiment,
            outcomes=outcomes,
            follow_up_actions=follow_up_actions or [],
            ai_suggested_follow_ups=ai_suggested_follow_ups or [],
            source=LogSource(source),
            raw_chat_transcript=raw_chat_transcript,
        )
        session.add(interaction)
        await session.commit()
        await session.refresh(interaction)

        return {"success": True, "interaction_id": interaction.id}


@tool
async def edit_interaction(
    interaction_id: int,
    interaction_type: str | None = None,
    interaction_datetime: str | None = None,
    topics_discussed: str | None = None,
    attendees: list[str] | None = None,
    materials_shared: list[dict] | None = None,
    samples_distributed: list[dict] | None = None,
    sentiment: str | None = None,
    outcomes: str | None = None,
    follow_up_actions: list[str] | None = None,
) -> dict:
    """
    Modify fields on an already-logged interaction. Only the fields the rep
    actually wants changed should be passed — anything left as None is left
    untouched on the existing record (this is a PATCH, not a full overwrite).

    Args:
        interaction_id: The id of the interaction to modify. If the agent
            doesn't already know this (e.g. no interaction was logged earlier
            in this session), it must resolve it first — e.g. via
            get_interaction_history — rather than guessing.
        interaction_type, interaction_datetime, topics_discussed, attendees,
        materials_shared, samples_distributed, sentiment, outcomes,
        follow_up_actions: Same meaning as in log_interaction. Pass only the
            field(s) the rep asked to change; leave the rest as None.

    Returns:
        {"success": True, "interaction_id": <id>} on success, or
        {"success": False, "error": "<message>"} if the interaction doesn't
        exist or a value fails validation (e.g. bad enum).
    """
    async with AsyncSessionLocal() as session:
        interaction = await session.get(Interaction, interaction_id)
        if not interaction:
            return {"success": False, "error": f"No interaction found with id {interaction_id}"}

        if interaction_type is not None:
            try:
                interaction.interaction_type = InteractionType(interaction_type)
            except ValueError:
                return {"success": False, "error": f"Invalid interaction_type '{interaction_type}'"}

        if interaction_datetime is not None:
            try:
                parsed_dt = date_parser.parse(interaction_datetime)
                if parsed_dt.tzinfo is None:
                    parsed_dt = parsed_dt.replace(tzinfo=timezone.utc)
                interaction.interaction_datetime = parsed_dt
            except (ValueError, OverflowError):
                return {"success": False, "error": f"Could not parse interaction_datetime '{interaction_datetime}'"}

        if sentiment is not None:
            try:
                interaction.sentiment = Sentiment(sentiment)
            except ValueError:
                return {"success": False, "error": f"Invalid sentiment '{sentiment}'"}

        if topics_discussed is not None:
            interaction.topics_discussed = topics_discussed
        if attendees is not None:
            interaction.attendees = attendees
        if materials_shared is not None:
            interaction.materials_shared = materials_shared
        if samples_distributed is not None:
            interaction.samples_distributed = samples_distributed
        if outcomes is not None:
            interaction.outcomes = outcomes
        if follow_up_actions is not None:
            interaction.follow_up_actions = follow_up_actions

        await session.commit()
        return {"success": True, "interaction_id": interaction.id}


@tool
async def get_interaction_history(hcp_id: int, limit: int = 5) -> list[dict]:
    """
    Retrieve the most recent logged interactions for a specific HCP, newest first.

    Args:
        hcp_id: The HCP's database id (from find_hcp).
        limit: Max number of interactions to return (default 5).

    Returns:
        A list of interaction summaries, each with id, interaction_type,
        interaction_datetime, topics_discussed, sentiment, and outcomes.
        Empty list if this HCP has no logged interactions yet.
    """
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Interaction)
            .where(Interaction.hcp_id == hcp_id)
            .order_by(Interaction.interaction_datetime.desc())
            .limit(limit)
        )
        interactions = result.scalars().all()
        return [
            {
                "id": i.id,
                "interaction_type": i.interaction_type.value,
                "interaction_datetime": i.interaction_datetime.isoformat(),
                "topics_discussed": i.topics_discussed,
                "sentiment": i.sentiment.value if i.sentiment else None,
                "outcomes": i.outcomes,
            }
            for i in interactions
        ]