from machi_ai.website import WebsiteEngine

def test_business_type_is_detected(tmp_path):
    spec = WebsiteEngine(tmp_path).parse_natural_language("build a business website")
    assert spec.website_type == "business"

def test_default_title_is_used(tmp_path):
    spec = WebsiteEngine(tmp_path).parse_natural_language("make a dashboard website")
    assert spec.title == "My Dashboard"