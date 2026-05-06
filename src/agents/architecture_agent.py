from typing import Dict, List

from agents.base_agent import BaseAgent


class ArchitectureConsistencyAgent(BaseAgent):
    name = "architecture_consistency"
    purpose = "Review changes for architectural consistency and layering."

    def build_prompt(self, files: List[Dict[str, str]], pr_metadata: Dict[str, str]) -> str:
        files_blob = self._format_files(files)
        return (
            "Review the changes for architectural consistency and layering.\n"
            "Identify boundary violations, misplaced responsibilities, or layering issues.\n\n"
            f"Files:\n{files_blob}"
        )
