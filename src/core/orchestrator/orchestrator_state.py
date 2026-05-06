from typing import Dict, List

from pydantic import BaseModel, Field


class OrchestratorState(BaseModel):
	files: List[Dict[str, str]] = Field(default_factory=list)
	pr_metadata: Dict[str, str] = Field(default_factory=dict)
	routing: Dict[str, List[str]] = Field(default_factory=dict)
	file_agents: Dict[str, List[str]] = Field(default_factory=dict)
	agent_outputs: Dict[str, Dict[str, str]] = Field(default_factory=dict)


class OrchestratorDecision(BaseModel):
	routing: Dict[str, List[str]]
	file_agents: Dict[str, List[str]]
