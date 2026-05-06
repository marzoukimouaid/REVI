from agents.architecture_agent import ArchitectureConsistencyAgent
from agents.code_quality_agent import CodeQualityAgent
from agents.performance_agent import PerformanceAgent
from agents.pr_summarizer_agent import PRSummarizerAgent
from agents.security_agent import SecurityAgent

AGENT_REGISTRY = {
    "pr_summarizer": PRSummarizerAgent,
    "code_quality": CodeQualityAgent,
    "security": SecurityAgent,
    "performance": PerformanceAgent,
    "architecture_consistency": ArchitectureConsistencyAgent,
}
