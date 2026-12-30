import pytest

from machi_ai.browser import BrowserAutomation
from machi_ai.tools import ToolError


@pytest.fixture
def browser(tmp_path, monkeypatch):
    monkeypatch.setenv("MACHI_BROWSER_ALLOWLIST", "example.com")
    return BrowserAutomation(tmp_path)


def test_local_and_allowed_hosts_pass(browser):
    browser._validate_url("http://localhost:8001", False)
    browser._validate_url("https://example.com/page", False)


@pytest.mark.parametrize("url", ["file:///tmp/a", "ftp://example.com", "https://other.org"])
def test_unsafe_urls_are_rejected(browser, url):
    with pytest.raises(ToolError):
        browser._validate_url(url, False)