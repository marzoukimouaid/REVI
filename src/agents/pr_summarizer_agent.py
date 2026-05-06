from typing import Dict, List

from agents.base_agent import BaseAgent


class PRSummarizerAgent(BaseAgent):
    name = "pr_summarizer"
    purpose = "Summarize the pull request at a high level and per file."

    def build_prompt(self, files: List[Dict[str, str]], pr_metadata: Dict[str, str]) -> str:
        files_blob = self._format_files(files)
        summary = pr_metadata.get("summary", "")
        title = pr_metadata.get("title", "")
        return (
            "Summarize the pull request.\n\n"
            f"Title: {title}\n"
            f"Summary: {summary}\n\n"
            "Provide a short overall summary and a per-file summary.\n\n"
            f"Files:\n{files_blob}"
        )
