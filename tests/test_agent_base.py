import pytest

from machi_ai.agents.base import Agent, AgentProfile


def make_agent(required):
    agent = Agent()
    agent.profile = AgentProfile(
        "demo", "test", (), (), {"required": required}, {}, {}, (), "none", "test"
    )
    return agent


def test_complete_input_is_accepted():
    make_agent(["request"]).validate_input({"request": "hi"})


def test_missing_fields_are_named():
    with pytest.raises(ValueError, match="request, intent"):
        make_agent(["request", "intent"]).validate_input({})


def test_execute_must_be_overridden():
    with pytest.raises(NotImplementedError):
        make_agent([]).execute({})
