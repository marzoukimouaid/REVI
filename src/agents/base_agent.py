import os
import json
from typing import Dict, List

from langchain_core.prompts import ChatPromptTemplate
from langchain_groq import ChatGroq
from langchain_ollama import ChatOllama


class BaseAgent:
    name = "base"
    purpose = ""

    def _get_llm(self):
        api_key = os.getenv("GROQ_API_KEY")
        if not api_key:
            raise ValueError("GROQ_API_KEY is required to run agents")
        model = os.getenv("GROQ_MODEL", "mixtral-8x7b-32768")
        # return ChatGroq(model=model, api_key=api_key, temperature=0)
        return ChatOllama(model="qwen3-vl:8b", temperature=0)

    def _format_files(self, files: List[Dict[str, str]]) -> str:
        parts = []
        for file in files:
            filename = file.get("filename", "unknown")
            patch = file.get("patch", "")
            parts.append(f"File: {filename}\n```diff\n{patch}\n```")
        return "\n\n".join(parts)

    def _invoke_json(self, prompt: ChatPromptTemplate, **kwargs) -> Dict[str, str]:
        llm = self._get_llm()
        response = llm.invoke(prompt.format(**kwargs))
        try:
            return json.loads(response.content)
        except json.JSONDecodeError:
            return {"raw": response.content}

    def build_prompt(self, files: List[Dict[str, str]], pr_metadata: Dict[str, str]) -> str:
        raise NotImplementedError

    def run(self, files: List[Dict[str, str]], pr_metadata: Dict[str, str]) -> Dict[str, str]:
        prompt = ChatPromptTemplate.from_messages(
            [
                ("system", self.purpose),
                ("user", "{content}"),
            ]
        )
        content = self.build_prompt(files, pr_metadata)
        llm = self._get_llm()
        analysis = llm.invoke(prompt.format(content=content)).content
        evaluation = self.evaluate(analysis, files, pr_metadata)
        return {
            "agent": self.name,
            "analysis": analysis,
            "evaluation": evaluation,
        }

    def evaluate(self, analysis: str, files: List[Dict[str, str]], pr_metadata: Dict[str, str]) -> Dict[str, str]:
        prompt = ChatPromptTemplate.from_messages(
            [
                (
                    "system",
                    """
You are an automated reviewer scoring the quality of an agent response.
Return JSON only with: score (1-5), strengths, weaknesses, missing.
""",
                ),
                ("user", "{analysis}"),
            ]
        )
        return self._invoke_json(prompt, analysis=analysis)
