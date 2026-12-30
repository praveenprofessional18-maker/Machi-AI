from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True)
class BrainAnalysis:
    intent: str
    language: str
    complexity: str
    requires_tools: bool
    uncertainty: str | None


class DigitalBrain:
    """A lightweight local orchestrator: no separate models or hidden responses."""

    def understand(self, message: str, requested_language: str = "auto") -> BrainAnalysis:
        text = message.strip()
        lowered = text.lower()
        if requested_language in ("tamil", "tanglish"):
            language = requested_language
        elif re.search(r"[அ-ஹ]", text):
            language = "tamil"
        elif any(token in lowered for token in (
            "ahh", "ah", "enna", "epadi", "eppadi", "pannura", "pannara",
            "sollu", "saptiya", "naa ", "vanakkam",
        )) or re.search(r"\b(what|why|how|your|name)\b", lowered):
            language = "tanglish" if any(
                token in lowered for token in ("ahh", "ah", "enna", "epadi", "pannura", "saptiya", "sollu")
            ) else "english"
        else:
            language = "english"

        if re.search(r"\b(create|build|generate|make)\b", lowered):
            intent = "create"
        elif re.search(r"\b(read|list|search|delete|edit|write|run|check|compile)\b", lowered):
            intent = "tool"
        elif re.search(r"\b(debug|fix|error|trace|test)\b", lowered):
            intent = "debug"
        elif re.search(r"\b(security|cyber|scan|vapt|ctf|network)\b", lowered):
            intent = "security"
        elif re.search(r"\b(previous|before|earlier|remember|last)\b", lowered):
            intent = "context"
        else:
            intent = "conversation"

        words = len(text.split())
        complexity = "complex" if words >= 18 or "\n" in text else "simple"
        requires_tools = intent in ("create", "tool", "debug")
        uncertainty = None
        if not text:
            uncertainty = "The request is empty."
        elif words == 1 and text.lower() in ("it", "that", "this", "why", "how"):
            uncertainty = "The reference is ambiguous."
        return BrainAnalysis(intent, language, complexity, requires_tools, uncertainty)

    def relevant_memory(
        self,
        message: str,
        memory_entries: Iterable[dict[str, object]],
        limit: int = 8,
    ) -> list[dict[str, object]]:
        terms = {
            term.lower()
            for term in re.findall(r"[a-zA-Z][a-zA-Z0-9_-]{2,}", message)
        }
        scored: list[tuple[int, dict[str, object]]] = []
        for item in memory_entries:
            key = str(item.get("key", "")).lower()
            value = str(item.get("value", "")).lower()
            score = sum(1 for term in terms if term in key or term in value)
            if score:
                scored.append((score, item))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [item for _, item in scored[:limit]]

    def plan(self, analysis: BrainAnalysis, message: str) -> list[str]:
        if analysis.requires_tools:
            return ["validate request", "check permissions", "execute allowed action", "verify result"]
        if analysis.intent == "context":
            return ["retrieve conversation context", "answer from verified history"]
        if analysis.complexity == "complex":
            return ["identify subgoals", "reason step by step", "verify answer", "respond clearly"]
        return ["retrieve relevant memory", "answer directly"]
