import pytest
from unified_workspace.marketing_draft import build_marketing_draft

def test_draft_uses_product_and_no_invented_price():
    draft = build_marketing_draft("قلم معدني", "الشركات")
    assert draft["product"] == "قلم معدني"
    assert "قلم معدني" in draft["title"]
    assert draft["audience"] == "الشركات"
    assert not any(char.isdigit() for char in draft["details"])

def test_empty_product_rejected():
    with pytest.raises(ValueError):
        build_marketing_draft("   ")
