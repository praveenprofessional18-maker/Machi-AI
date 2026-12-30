import pytest

from machi_ai.agents.core import CapabilityCheckAgent, IntentClassifierAgent, TaskPlannerAgent


@pytest.mark.parametrize(
    ("request_text", "intent"),
    [("build a page", "create"), ("fix this", "debug"), ("vapt", "security_assessment"),
     ("list files", "inspect"), ("hello", "general")],
)
def test_intent_classification(request_text, intent):
    result = IntentClassifierAgent().execute({"request": request_text})

    assert result.output["intent"] == intent


def test_unknown_intent_uses_general_plan():
    result = TaskPlannerAgent().execute({"intent": "other", "request": "x"})

    assert result.output["steps"] == ["classify", "answer_or_route"]


def test_unknown_intent_is_not_ready():
    result = CapabilityCheckAgent().execute({"intent": "other"})

    assert result.output["ready"] is False