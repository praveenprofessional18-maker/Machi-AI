from __future__ import annotations

from typing import Any

from .agents.base import Agent, AgentResult
from .agents.core import CapabilityCheckAgent, IntentClassifierAgent, TaskPlannerAgent
from .storage import TaskStorage
from .tools import ToolEngine, ToolError, ToolResult
from .website import WebsiteEngine, WebsiteSpec


class TaskRouter:
    def __init__(
        self,
        storage: TaskStorage | None = None,
        tool_engine: ToolEngine | None = None,
        website_engine: WebsiteEngine | None = None,
    ) -> None:
        self.agents: dict[str, Agent] = {
            "intent_classifier": IntentClassifierAgent(),
            "task_planner": TaskPlannerAgent(),
            "capability_check": CapabilityCheckAgent(),
        }
        self.storage = storage
        self.tool_engine = tool_engine
        self.website_engine = website_engine

    def route(self, request: str) -> dict[str, Any]:
        if not isinstance(request, str) or not request.strip():
            raise ValueError("request must be a non-empty string")
        task_id = self.storage.create_task(request) if self.storage else None
        results: list[AgentResult] = []
        intent_result = self._run("intent_classifier", {"request": request})
        results.append(intent_result)
        intent = intent_result.output["intent"]
        results.append(self._run("task_planner", {"intent": intent, "request": request}))
        results.append(self._run("capability_check", {"intent": intent}))
        output = {
            "task_id": task_id,
            "intent": intent,
            "plan": results[1].output["steps"],
            "capabilities": results[2].output["capabilities"],
            "ready": results[2].output["ready"],
            "agents": [result.agent_id for result in results],
            "status": "completed",
        }
        if self.storage and task_id is not None:
            self.storage.update_task(task_id, "completed", output)
        return output

    def _run(self, agent_name: str, input_data: dict[str, Any]) -> AgentResult:
        result = self.agents[agent_name].execute(input_data)
        if self.storage:
            self.storage.record_agent_run(
                result.agent_id, input_data, result.output, result.status
            )
        return result

    def execute_tool_request(
        self,
        request: str,
        conversation_id: int | None = None,
    ) -> ToolResult | None:
        if self.tool_engine is None:
            return None
        action = self.tool_engine.parse_natural_language(request)
        if action is None:
            return None
        task_id = self.storage.create_task(request) if self.storage else None
        try:
            result = self.tool_engine.execute(action)
        except ToolError as exc:
            if self.storage and task_id is not None:
                self.storage.update_task(task_id, "failed", {"error": str(exc)})
            return ToolResult("failed", str(exc))
        if result.status == "approval_required":
            if self.storage and task_id is not None and result.action is not None:
                permission_id = self.storage.create_permission_request(
                    task_id, conversation_id, result.action
                )
                self.storage.update_task(
                    task_id,
                    "approval_required",
                    {"permission_id": permission_id, "action": result.action},
                )
                return ToolResult(
                    "approval_required",
                    result.message,
                    action=result.action,
                    data={"permission_id": permission_id, "task_id": task_id},
                )
            return result
        if self.storage and task_id is not None:
            self.storage.update_task(task_id, "completed", result.to_dict())
        return result
