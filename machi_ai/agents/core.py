from __future__ import annotations

from typing import Any

from .base import Agent, AgentProfile, AgentResult


def _profile(identity: str, responsibility: str, input_fields: tuple[str, ...]) -> AgentProfile:
    return AgentProfile(
        identity=identity,
        department="Core Intelligence",
        responsibilities=(responsibility,),
        allowed_tools=("deterministic_router",),
        input_schema={"type": "object", "required": list(input_fields)},
        output_schema={"type": "object", "required": ["status"]},
        resource_requirements={"ram_mb": 2, "cpu": "one core", "network": False},
        permission_requirements=("none",),
        validation_method="schema and focused unit test",
        implementation_status="implemented",
    )


class IntentClassifierAgent(Agent):
    profile = _profile("core.intent_classifier", "Classify requests without inference", ("request",))

    def execute(self, input_data: dict[str, Any]) -> AgentResult:
        self.validate_input(input_data)
        request = str(input_data["request"]).strip().lower()
        if any(word in request for word in ("create", "build", "generate", "write")):
            intent = "create"
        elif any(word in request for word in ("debug", "fix", "error", "test")):
            intent = "debug"
        elif any(word in request for word in ("scan", "security", "vapt")):
            intent = "security_assessment"
        elif any(word in request for word in ("list", "show", "read", "find")):
            intent = "inspect"
        else:
            intent = "general"
        return AgentResult(
            self.profile.identity,
            "completed",
            {"intent": intent, "request": input_data["request"]},
            {"method": "deterministic_keyword_rules", "matched_intent": intent},
        )


class TaskPlannerAgent(Agent):
    profile = _profile("core.task_planner", "Create bounded deterministic plans", ("intent", "request"))

    def execute(self, input_data: dict[str, Any]) -> AgentResult:
        self.validate_input(input_data)
        intent = str(input_data["intent"])
        request = str(input_data["request"])
        steps = {
            "create": ["validate_request", "select_capabilities", "execute", "verify"],
            "debug": ["reproduce", "diagnose", "apply_fix", "run_tests"],
            "security_assessment": ["validate_authorization", "check_scope", "execute_limited_scan", "report"],
            "inspect": ["parse_request", "inspect_target", "deliver_result"],
            "general": ["classify", "answer_or_route"],
        }
        return AgentResult(
            self.profile.identity,
            "completed",
            {"intent": intent, "request": request, "steps": steps.get(intent, steps["general"])},
            {"method": "intent_to_steps_lookup", "step_count": len(steps.get(intent, steps["general"]))},
        )


class CapabilityCheckAgent(Agent):
    profile = _profile("core.capability_check", "Check available local capabilities", ("intent",))

    def execute(self, input_data: dict[str, Any]) -> AgentResult:
        self.validate_input(input_data)
        intent = str(input_data["intent"])
        available = {
            "general": ("chat",),
            "inspect": ("filesystem_read",),
            "create": ("website_generation",),
            "debug": ("testing",),
            "security_assessment": ("authorized_vapt",),
        }
        capabilities = available.get(intent, ())
        return AgentResult(
            self.profile.identity,
            "completed",
            {"intent": intent, "capabilities": list(capabilities), "ready": bool(capabilities)},
            {"method": "local_capability_registry", "available": bool(capabilities)},
        )
