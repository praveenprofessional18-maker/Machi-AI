import pytest

from machi_ai.routing import TaskRouter


@pytest.mark.parametrize("request_text", ["", "   ", None])
def test_empty_request_is_rejected(request_text):
    with pytest.raises(ValueError, match="non-empty"):
        TaskRouter().route(request_text)


def test_route_runs_all_three_agents():
    output = TaskRouter().route("list files")

    assert output["status"] == "completed"
    assert output["task_id"] is None
    assert len(output["agents"]) == 3


def test_engines_are_optional():
    router = TaskRouter()

    assert router.execute_tool_request("list files") is None
    assert router.execute_website_request("make a website") is None
