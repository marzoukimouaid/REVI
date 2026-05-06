import json
import os
from typing import Dict, List

from langchain_core.prompts import ChatPromptTemplate
from langchain_groq import ChatGroq

from agents import AGENT_REGISTRY
from core.orchestrator.orchestrator_state import OrchestratorState


AGENT_IDS = [
    "pr_summarizer",
    "code_quality",
    "security",
    "performance",
    "architecture_consistency",
]


def _get_llm():
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise ValueError("GROQ_API_KEY is required for orchestrator routing")
    model = os.getenv("GROQ_MODEL", "mixtral-8x7b-32768")
    return ChatGroq(model=model, api_key=api_key, temperature=0)


def _format_files_for_routing(files: List[Dict[str, str]]) -> str:
    lines = []
    for idx, file in enumerate(files, 1):
        filename = file.get("filename", "unknown")
        patch = file.get("patch", "")
        lines.append(f"{idx}. {filename}\n{patch}\n")
    return "\n".join(lines)


def _parse_routing_json(raw: str) -> Dict[str, List[str]]:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    if not isinstance(data, dict):
        return {}
    file_agents = data.get("file_agents")
    if not isinstance(file_agents, dict):
        return {}
    return file_agents


def route_files_by_agent(state: OrchestratorState) -> OrchestratorState:
    llm = _get_llm()
    files_blob = _format_files_for_routing(state.files)

    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                """
You are an orchestrator routing pull request file changes to specialized agents.
Available agents: pr_summarizer, code_quality, security, performance, architecture_consistency.
Return JSON only with this schema:
{{
    "file_agents": {{
        "path/to/file.ext": ["agent_id", "agent_id"]
    }}
}}
Rules:
- Every file must include pr_summarizer and code_quality.
- Add security if auth, secrets, tokens, permissions, crypto, or access control are involved.
- Add performance if caching, batching, queries, loops, or performance hot paths are touched.
- Add architecture_consistency if routing, database schema, config, or services are touched.
""",
            ),
            ("user", "Files:\n{files_blob}"),
        ]
    )

    response = llm.invoke(prompt.format(files_blob=files_blob))
    file_agents = _parse_routing_json(response.content)

    if not file_agents:
        file_agents = {
            file.get("filename", "unknown"): ["pr_summarizer", "code_quality"]
            for file in state.files
        }

    routing: Dict[str, List[str]] = {agent_id: [] for agent_id in AGENT_IDS}
    for filename, agents in file_agents.items():
        for agent_id in agents:
            if agent_id in routing:
                routing[agent_id].append(filename)

    state.file_agents = file_agents
    state.routing = routing
    return state


def run_agents(state: OrchestratorState) -> OrchestratorState:
    outputs: Dict[str, Dict[str, str]] = {}

    for agent_id, agent_class in AGENT_REGISTRY.items():
        file_list = state.routing.get(agent_id, [])
        files_for_agent = [
            file for file in state.files if file.get("filename") in file_list
        ]
        if not files_for_agent:
            continue
        agent = agent_class()
        outputs[agent_id] = agent.run(files_for_agent, state.pr_metadata)

    state.agent_outputs = outputs
    return state
