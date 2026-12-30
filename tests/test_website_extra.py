from machi_ai.website import WebsiteEngine

def test_business_type_is_detected(tmp_path):
    spec = WebsiteEngine(tmp_path).parse_natural_language("build a business website")
    assert spec.website_type == "business"

def test_default_title_is_used(tmp_path):
    spec = WebsiteEngine(tmp_path).parse_natural_language("make a dashboard website")
    assert spec.title == "My Dashboard"

def test_project_name_is_slugged(tmp_path):
    spec = WebsiteEngine(tmp_path).parse_natural_language("create a website called My Shop")
    assert spec.project_name == "my-shop"

def test_non_website_build_is_ignored(tmp_path):
    assert WebsiteEngine(tmp_path).parse_natural_language("build a robot") is None