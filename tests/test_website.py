import pytest

from machi_ai.website import WebsiteEngine


def test_portfolio_request_is_parsed(tmp_path):
    spec = WebsiteEngine(tmp_path).parse_natural_language("create a portfolio website called Demo")

    assert spec.website_type == "portfolio"
    assert spec.title == "Demo"
    assert spec.project_name == "demo"


@pytest.mark.parametrize("text", ["hello", "create a folder", "show the website"])
def test_other_requests_are_ignored(tmp_path, text):
    assert WebsiteEngine(tmp_path).parse_natural_language(text) is None