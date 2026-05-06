from langgraph.graph import StateGraph, START, END

from core.orchestrator.orchestrator_state import OrchestratorState
from core.orchestrator.orchestrator_node import route_files_by_agent, run_agents


def build_orchestrator_graph():
	graph = StateGraph(OrchestratorState)
	graph.add_node("route_files", route_files_by_agent)
	graph.add_node("run_agents", run_agents)
	graph.add_edge(START, "route_files")
	graph.add_edge("route_files", "run_agents")
	graph.add_edge("run_agents", END)
	return graph.compile()




