from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph

Completion = Literal["partial", "complete"]
Branch = Literal["flag_pending", "ready_for_review"]


class SmokeState(TypedDict, total=False):
    completion: Completion
    branch: Branch


def choose_branch(state: SmokeState) -> Branch:
    if state["completion"] == "partial":
        return "flag_pending"
    return "ready_for_review"


def flag_pending(_: SmokeState) -> SmokeState:
    return {"branch": "flag_pending"}


def ready_for_review(_: SmokeState) -> SmokeState:
    return {"branch": "ready_for_review"}


builder = StateGraph(SmokeState)
builder.add_node("flag_pending", flag_pending)
builder.add_node("ready_for_review", ready_for_review)
builder.add_conditional_edges(START, choose_branch)
builder.add_edge("flag_pending", END)
builder.add_edge("ready_for_review", END)
graph = builder.compile()


def run_smoke(completion: Completion) -> Branch:
    return graph.invoke({"completion": completion})["branch"]
