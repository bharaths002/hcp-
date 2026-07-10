"""
Full multi-turn conversation smoke test — this is the first test that
exercises the Postgres checkpointer for real, since state must persist
across separate graph.ainvoke() calls (simulating separate HTTP requests
against the same chat session).

Run with:  python -m app.agents.test_conversation

Expects seeded data ("Dr. Rakesh Iyer" among the seeded HCPs, mock rep id=1).

Turn-by-turn:
  1. Deliberately vague message (no HCP named) -> expect a clarifying question.
  2. Supplies the missing HCP name -> expect a confirmation summary.
  3. Confirms -> expect it to actually log + suggest follow-ups.
  4. Requests an edit on what was just logged -> expect the edit to apply.
"""
import asyncio

from langchain_core.messages import HumanMessage

from app.agents.graph import build_agent_graph
from app.agents.state import AgentState
from app.core.checkpointer import get_checkpointer

THREAD_ID = "test-conversation-1"


async def run_turn(graph, config, state_update: dict, label: str) -> dict:
    print(f"\n{'=' * 60}\nTURN: {label}\n{'=' * 60}")
    result = await graph.ainvoke(state_update, config=config)
    last_ai = result["messages"][-1]
    print("Agent replied:\n", getattr(last_ai, "content", last_ai))
    print("\n[intent]:", result.get("intent"), " [awaiting_confirmation]:", result.get("awaiting_confirmation"),
          " [interaction_id]:", result.get("interaction_id"))
    return result


async def main() -> None:
    async with get_checkpointer() as checkpointer:
        await checkpointer.setup()  # idempotent — safe to call every run
        graph = build_agent_graph(checkpointer=checkpointer)
        config = {"configurable": {"thread_id": THREAD_ID}}

        # Turn 1 — first message in this thread needs the FULL initial state.
        initial_state: AgentState = {
            "messages": [HumanMessage(content="Had a phone call today discussing OncoBoost pricing, went okay, neutral overall.")],
            "rep_id": 1,
            "draft": {},
            "interaction_id": None,
            "missing_fields": [],
            "awaiting_confirmation": False,
            "intent": None,
        }
        await run_turn(graph, config, initial_state, "1. Vague message, no HCP named")

        # Turn 2 onward — just supply the new message; checkpointer restores the rest.
        await run_turn(
            graph, config,
            {"messages": [HumanMessage(content="It was with Dr. Iyer")]},
            "2. Supplying the missing HCP name",
        )

        await run_turn(
            graph, config,
            {"messages": [HumanMessage(content="Yes, log it")]},
            "3. Confirming",
        )

        await run_turn(
            graph, config,
            {"messages": [HumanMessage(content="Actually, change the sentiment to positive")]},
            "4. Requesting an edit",
        )


if __name__ == "__main__":
    asyncio.run(main())