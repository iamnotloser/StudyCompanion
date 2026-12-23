from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from .planner import plan_tasks


class PlanState(TypedDict):
    tasks: list[str]
    draft: list[dict[str, str]]
    mode: str


def make_draft(state: PlanState) -> dict:
    mode, draft = plan_tasks(state["tasks"])
    return {"draft": draft, "mode": mode}


def build_graph():
    workflow = StateGraph(PlanState)
    workflow.add_node("make_draft", make_draft)
    workflow.add_edge(START, "make_draft")
    workflow.add_edge("make_draft", END)
    return workflow.compile()


graph = build_graph()
