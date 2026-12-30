from machi_ai.website import WebsiteEngine

def test_business_type_is_detected(tmp_path):
    spec = WebsiteEngine(tmp_path).parse_natural_language("build a business website")
    assert spec.website_type == "business"