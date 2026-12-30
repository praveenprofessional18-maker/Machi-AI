from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class AgentProfile:
    identity: str
    department: str
    responsibilities: tuple[str, ...]
    allowed_tools: tuple[str, ...]
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    resource_requirements: dict[str, Any]
    permission_requirements: tuple[str, ...]
    validation_method: str
    implementation_status: str


@dataclass(frozen=True)
class AgentResult:
    agent_id: str
    status: str
    output: dict[str, Any]
    evidence: dict[str, Any]


class Agent:
    profile: AgentProfile

    def execute(self, input_data: dict[str, Any]) -> AgentResult:
        raise NotImplementedError

    def validate_input(self, input_data: dict[str, Any]) -> None:
        required = self.profile.input_schema.get("required", [])
        missing = [key for key in required if key not in input_data]
        if missing:
            raise ValueError(f"Missing required input fields: {', '.join(missing)}")
