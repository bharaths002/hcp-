"""
Turns free-text rep input ("Met Dr. Sharma today, discussed OncoBoost,
she seemed positive") into structured draft fields.

Design choices:
- Raw JSON prompting instead of with_structured_output/tool-calling: Groq's
  gemma2-9b-it support for native tool-calling isn't reliable enough to bet
  the core extraction path on it, so we prompt for strict JSON and validate
  with Pydantic ourselves — more portable across Groq models.
- Current datetime is injected into the prompt so the LLM resolves
  "today"/"tomorrow" to absolute ISO datetimes itself — log_interaction's
  dateutil parser deliberately does NOT understand relative words (see
  interaction_tools.py), so this resolution has to happen here.
- Merge, not overwrite: a field the LLM returns null for leaves the existing
  draft value untouched. This matters for edit_interaction later — a rep
  saying "actually make the sentiment positive" shouldn't wipe out
  topics_discussed just because that message didn't mention it.
- Falls back to the 70B model once on any parse/validation failure before
  giving up, rather than silently returning a bad partial draft.
"""
import json
from datetime import datetime, timezone

from langchain_core.messages import HumanMessage, SystemMessage

from app.agents.llm import get_fallback_llm, get_primary_llm
from app.agents.schemas import ExtractedFields
from app.agents.state import AgentState

EXTRACTION_SCHEMA_HINT = (
    '{"hcp_name_as_typed": string|null, '
    '"interaction_type": one of ["meeting","call","email","virtual_meeting","conference","other"]|null, '
    '"interaction_datetime": ISO 8601 string|null, '
    '"attendees": [string], '
    '"topics_discussed": string|null, '
    '"materials_shared": [{"name": string}], '
    '"samples_distributed": [{"name": string, "quantity": number}], '
    '"sentiment": one of ["positive","neutral","negative"]|null, '
    '"outcomes": string|null, '
    '"follow_up_actions": [string]}'
)


def _build_messages(rep_text: str, current_draft: dict | None = None) -> list:
    now_iso = datetime.now(timezone.utc).isoformat()

    draft_context = ""
    if current_draft:
        # ai_suggested_follow_ups is excluded deliberately — it's what the AI
        # itself proposed after a previous log, not something the rep said.
        # Including it here caused the model to confuse "the AI's own
        # suggestions" with "what the rep is asking to add now" and copy the
        # whole suggested list into follow_up_actions instead of parsing the
        # specific request.
        known = {
            k: v for k, v in current_draft.items()
            if v not in (None, "", [], {}) and k != "ai_suggested_follow_ups"
        }
        if known:
            draft_context = (
                "\n\nHere is what's already been captured in this interaction so far "
                f"(as JSON): {json.dumps(known)}\n"
                "If this new message only refines ONE piece of that — for example "
                "giving just a time ('around 9am') when a date is already known above, "
                "or just a date when a time is already known — COMBINE it with the "
                "already-known value to produce one complete corrected "
                "interaction_datetime, rather than leaving interaction_datetime null "
                "or treating it as a follow-up action/other field."
            )

    system = SystemMessage(content=(
        "You are a data-extraction assistant for a pharmaceutical CRM. A field "
        "sales rep describes a Healthcare Professional (HCP) interaction in free "
        "text and you extract structured fields from it.\n\n"
        f"The current date/time is {now_iso} (UTC). Resolve any relative dates "
        "or times ('today', 'tomorrow', 'yesterday', 'this morning') to absolute "
        "ISO 8601 datetimes using this as the reference point."
        f"{draft_context}\n\n"
        "Extract ONLY fields you are confident about from the text. If something "
        "isn't mentioned, leave it null or an empty list — never guess or invent "
        "a value that isn't supported by the text.\n\n"
        "'attendees' means OTHER people present besides the HCP being visited and "
        "the rep themselves (e.g. a nurse, a colleague) — never include the HCP's "
        "own name in attendees, even if their name appears in the text.\n\n"
        "If the message is ONLY adding a follow-up action, a material, or a "
        "sample — and does NOT explicitly restate or correct the HCP, "
        "interaction type, date/time, or sentiment — leave those four fields "
        "null so previously-confirmed values are preserved. Only set "
        "interaction_type/sentiment/interaction_datetime/hcp_name_as_typed when "
        "the message clearly and explicitly describes or corrects them.\n\n"
        "Respond with ONLY a single raw JSON object — no markdown code fences, "
        f"no commentary, matching exactly this shape:\n{EXTRACTION_SCHEMA_HINT}"
    ))
    return [system, HumanMessage(content=rep_text)]


def _parse_json_response(raw_text: str) -> dict:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:]
        cleaned = cleaned.strip()
    return json.loads(cleaned)


async def extract_interaction_node(state: AgentState) -> dict:
    last_message = state["messages"][-1]
    rep_text = getattr(last_message, "content", None) or str(last_message)

    messages = _build_messages(rep_text, current_draft=state["draft"])

    parsed: dict | None = None
    last_error: str | None = None

    for llm in (get_primary_llm(), get_fallback_llm()):
        try:
            response = await llm.ainvoke(messages)
            raw_dict = _parse_json_response(response.content)
            validated = ExtractedFields(**raw_dict)
            parsed = validated.model_dump(exclude_none=True)
            break
        except Exception as e:  # noqa: BLE001 — deliberately broad: fall back on ANY parse/schema/API issue
            last_error = f"{type(e).__name__}: {e}"
            continue

    missing = list(state.get("missing_fields", []))
    draft = dict(state["draft"])

    if parsed is None:
        missing.append(f"extraction_failed: {last_error}")
        return {"missing_fields": missing}

    for key, value in parsed.items():
        if value not in (None, "", [], {}):
            draft[key] = value

    # Fresh start for this turn's issue-tracking — resolve_hcp (next node)
    # appends any NEW issues on top of this. Without clearing here, a stale
    # "HCP not found" from an earlier turn would still show up in
    # ask_or_confirm's checks even after this turn successfully resolved it.
    return {"draft": draft, "missing_fields": []}