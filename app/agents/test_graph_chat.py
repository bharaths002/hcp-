"""
Full pipeline smoke test: rep types free text -> LLM extracts structured
fields -> HCP resolved -> logged to DB. This is the first test that actually
calls Groq, so it needs GROQ_API_KEY set in your .env.

Run with:  python -m app.agents.test_graph_chat

Expects the seeded data from `python -m app.core.seed` to exist
(specifically "Dr. Anitha Sharma" and mock rep id=1).
"""
import asyncio

from langchain_core.messages import HumanMessage

from app.agents.graph import build_agent_graph
from app.agents.state import AgentState

# Try changing this to test different phrasings, including "today"/"tomorrow"
# resolution and fields the model has to leave out (e.g. no samples mentioned).
REP_MESSAGE = (
    "Met Dr. Sharma today for a meeting, discussed OncoBoost Phase III "
    "efficacy data with her. She seemed positive about it and agreed to "
    "review the data further next week. Shared the OncoBoost Phase III PDF. "
    "Need to send her a follow-up email in 2 weeks."
)


async def main() -> None:
    graph = build_agent_graph()

    initial_state: AgentState = {
        "messages": [HumanMessage(content=REP_MESSAGE)],
        "rep_id": 1,
        "draft": {},
        "interaction_id": None,
        "missing_fields": [],
        "awaiting_confirmation": False,
    }

    print("Rep said:", REP_MESSAGE)
    print("\nRunning full pipeline (extract -> resolve_hcp -> log)...\n")

    result = await graph.ainvoke(initial_state)

    print("=== Extracted draft ===")
    for key, value in result["draft"].items():
        print(f"  {key}: {value}")

    print("\n=== Final state ===")
    print("interaction_id:", result.get("interaction_id"))
    print("missing_fields:", result.get("missing_fields"))

    if result.get("interaction_id"):
        print("\n✅ SUCCESS — full chat-to-log pipeline worked, interaction id", result["interaction_id"])
    else:
        print("\n❌ Did not log — check missing_fields above for why.")


if __name__ == "__main__":
    asyncio.run(main())