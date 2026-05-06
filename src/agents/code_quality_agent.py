from typing import Dict, List

from agents.base_agent import BaseAgent


class CodeQualityAgent(BaseAgent):
    name = "code_quality"
    purpose = "Review code quality, readability, and maintainability."

    def build_prompt(self, files: List[Dict[str, str]], pr_metadata: Dict[str, str]) -> str:
        files_blob = self._format_files(files)
        return (
            "Review the code quality. Focus on readability, correctness, and maintainability.\n"
            "Provide actionable feedback with file and line context when possible.\n\n"
            f"Files:\n{files_blob}"
        )
