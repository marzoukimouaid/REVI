from typing import Dict, List

from agents.base_agent import BaseAgent


class SecurityAgent(BaseAgent):
    name = "security"
    purpose = "Review the changes for security risks and unsafe patterns."

    def build_prompt(self, files: List[Dict[str, str]], pr_metadata: Dict[str, str]) -> str:
        files_blob = self._format_files(files)
        return (
            "Review the changes for security risks, data exposure, and auth issues.\n"
            "Call out any sensitive data handling or auth problems.\n\n"
            f"Files:\n{files_blob}"
        )
