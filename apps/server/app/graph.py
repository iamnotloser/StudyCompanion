from typing import TypedDict

from langgraph.graph import END, START, StateGraph


class PlanState(TypedDict):
    tasks: list[str]
    draft: list[dict[str, str]]


def make_draft(state: PlanState) -> dict:
    # A deterministic stub to exercise the workflow, not an AI-generated plan.
    return {"draft": [{"title": task, "note": "待用户安排时间"} for task in state["tasks"]]}


def build_graph():
    workflow = StateGraph(PlanState)
    workflow.add_node("make_draft", make_draft)
    workflow.add_edge(START, "make_draft")
    workflow.add_edge("make_draft", END)
    return workflow.compile()


graph = build_graph()
