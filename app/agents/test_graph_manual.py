"""
Smoke test: runs the graph with a HAND-BUILT draft (simulating what the LLM
extraction step will eventually produce) against your real Postgres DB.
No Groq API key needed for this — it's purely testing that resolve_hcp and
log_interaction work correctly wired together.

Run with:  python -m app.agents.test_graph_manual

Expects your DB to already have the seeded data from `python -m app.core.seed`
(specifically "Dr. Anitha Sharma" and mock rep id=1).
"""
import asyncio

from app.agents.graph import build_agent_graph
from app.agents.state import AgentState


async def main() -> None:
    graph = build_agent_graph()

    initial_state: AgentState = {
        "messages": [],
        "rep_id": 1,
        "draft": {
            "hcp_id": None,
            "hcp_name_as_typed": "Sharma",
            "interaction_type": "meeting",
            "interaction_datetime": "2026-07-09T15:00:00",
            "topics_discussed": "Discussed OncoBoost Phase III efficacy data",
            "attendees": [],
            "materials_shared": [{"name": "OncoBoost Phase III PDF"}],
            "samples_distributed": [],
            "sentiment": "positive",
            "outcomes": "Agreed to review the data further next week",
            "follow_up_actions": ["Send follow-up email in 2 weeks"],
            "ai_suggested_follow_ups": [],
        },
        "interaction_id": None,
        "missing_fields": [],
        "awaiting_confirmation": False,
    }

    print("Running graph with mock draft (HCP name: 'Sharma')...\n")
    result = await graph.ainvoke(initial_state)

    print("=== Final state ===")
    print("Resolved hcp_id:      ", result["draft"].get("hcp_id"))
    print("interaction_id:       ", result.get("interaction_id"))
    print("missing_fields:       ", result.get("missing_fields"))

    if result.get("interaction_id"):
        print("\n✅ SUCCESS — interaction logged with id", result["interaction_id"])
    else:
        print("\n❌ Did not log — check missing_fields above for why.")


if __name__ == "__main__":
    asyncio.run(main())