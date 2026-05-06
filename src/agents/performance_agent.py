from typing import Dict, List

from agents.base_agent import BaseAgent


class PerformanceAgent(BaseAgent):
    name = "performance"
    purpose = "Review the changes for performance concerns or opportunities."

    def build_prompt(self, files: List[Dict[str, str]], pr_metadata: Dict[str, str]) -> str:
        files_blob = self._format_files(files)
        return (
            "Review the changes for performance issues or optimizations.\n"
            "Consider queries, loops, caching, and algorithmic complexity.\n\n"
            f"Files:\n{files_blob}"
        )
