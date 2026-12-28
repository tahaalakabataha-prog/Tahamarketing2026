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


def test_individual_product_uses_personal_angle():
    draft = build_marketing_draft("محفظة")
    assert draft["audience"] == "الأفراد والمناسبات"
    assert "بلمستك" in draft["title"]
    assert draft["category"] == "محافظ وهدايا شخصية"

def test_business_product_and_unknown_are_not_forced():
    pen = build_marketing_draft("قلم معدني")
    assert pen["audience"] == "الشركات والمؤسسات"
    assert "علامتك" in pen["title"]
    unknown = build_marketing_draft("منتج جديد")
    assert unknown["audience"] == "يحدد حسب طبيعة المنتج والطلب"
    assert "سعر" not in unknown["details"]

def test_explicit_audience_overrides_default():
    draft = build_marketing_draft("قلم", "الأفراد")
    assert draft["audience"] == "الأفراد"
    assert "بلمستك" in draft["title"]


def test_campaign_has_three_angles_and_requires_review():
    draft = build_marketing_draft("قلم معدني")
    assert len(draft["ideas"]) == 3
    assert len({idea["name"] for idea in draft["ideas"]}) == 3
    assert set(draft["copy_by_channel"]) == {"whatsapp", "facebook"}
    assert draft["review"]["status"] == "draft"
    assert draft["review"]["checklist"]


def test_editable_knowledge_changes_draft():
    profile = {"category": "منتج خاص", "audience": "المؤسسات", "angle": "زاوية معتمدة",
               "visual": "صورة معتمدة", "check": "تأكيد التفاصيل", "channels": ["واتساب"]}
    draft = build_marketing_draft("قلم معدني", knowledge_profile=profile)
    assert draft["category"] == "منتج خاص"
    assert draft["angle"] == "زاوية معتمدة"
    assert draft["ideas"][0]["idea"] == "زاوية معتمدة"


def test_overlay_survives_new_repository_instance(tmp_path):
    from knowledge_management.repository import SQLiteOverlayKnowledgeRepository
    root = tmp_path / "app"
    (root / "knowledge").mkdir(parents=True)
    db = tmp_path / "persistent" / "data.sqlite"
    first = SQLiteOverlayKnowledgeRepository(root, db)
    path = "knowledge/marketing-product/pen.md"
    first.write_text(path, "approved knowledge")
    second = SQLiteOverlayKnowledgeRepository(root, db)
    assert second.read_text(path) == "approved knowledge"
    assert path in second.list_paths()
    second.delete(path)
    assert path not in SQLiteOverlayKnowledgeRepository(root, db).list_paths()


def test_overlay_rejects_traversal(tmp_path):
    from knowledge_management.repository import SQLiteOverlayKnowledgeRepository
    repo = SQLiteOverlayKnowledgeRepository(tmp_path, tmp_path / "db.sqlite")
    with pytest.raises(ValueError):
        repo.write_text("knowledge/../../outside.md", "unsafe")


def test_pipeline_reads_only_active_structured_knowledge():
    from types import SimpleNamespace
    from unified_workspace.pipeline import UnifiedRequestPipeline
    import json
    profile = {"terms": ["قلم"], "category": "معرفة مخصصة", "audience": "الشركات",
               "angle": "زاوية", "visual": "صورة", "check": "تحقق", "channels": ["واتساب"]}
    items = [SimpleNamespace(category="marketing-product", status="archived", body=json.dumps(profile)),
             SimpleNamespace(category="marketing-product", status="active", body="invalid"),
             SimpleNamespace(category="marketing-product", status="active", body=json.dumps(profile))]
    service = SimpleNamespace(list_items=lambda: SimpleNamespace(items=items))
    pipeline = UnifiedRequestPipeline(SimpleNamespace(), knowledge_service=service)
    assert pipeline._marketing_profile("قلم معدني")["category"] == "معرفة مخصصة"
    assert pipeline._marketing_profile("محفظة") is None


def test_product_knowledge_prefers_specific_normalized_terms():
    import json
    from types import SimpleNamespace
    from unified_workspace.pipeline import UnifiedRequestPipeline
    def item(path, term, category):
        return SimpleNamespace(path=path, category="marketing-product", status="active",
            body=json.dumps({"terms":[term], "category":category, "audience":"الشركات",
                             "angle":"ميزة", "visual":"صورة", "check":"تأكيد", "channels":["واتساب"]}))
    service=SimpleNamespace(list_items=lambda: SimpleNamespace(items=[
        item("b","قلم","عام"), item("a","قلم معدني","خاص")]))
    pipeline=UnifiedRequestPipeline(SimpleNamespace(), knowledge_service=service)
    assert pipeline._marketing_profile("قلم معدني فاخر")["category"] == "خاص"
    assert pipeline._marketing_profile("أقلام معدنية") is None
    assert pipeline._marketing_profile("مقلم") is None


def test_atomic_overlay_rename_and_tombstone(tmp_path):
    from knowledge_management.repository import SQLiteOverlayKnowledgeRepository
    root = tmp_path / "app"
    seed = root / "knowledge"
    seed.mkdir(parents=True)
    (seed / "old.md").write_text("seed", encoding="utf-8")
    db = tmp_path / "overlay.sqlite"
    repo = SQLiteOverlayKnowledgeRepository(root, db)
    old, new = "knowledge/old.md", "knowledge/new.md"
    repo.move_text(old, new, "edited")
    reopened = SQLiteOverlayKnowledgeRepository(root, db)
    assert old not in reopened.list_paths()
    assert reopened.read_text(new) == "edited"
    with pytest.raises(FileNotFoundError):
        reopened.read_text(old)
    with pytest.raises(FileNotFoundError):
        reopened.last_updated(old)


def test_failed_atomic_rename_rolls_back(tmp_path):
    import sqlite3
    from knowledge_management.repository import SQLiteOverlayKnowledgeRepository
    repo = SQLiteOverlayKnowledgeRepository(tmp_path, tmp_path / "overlay.sqlite")
    old, new = "knowledge/old.md", "knowledge/new.md"
    repo.write_text(old, "original")
    with repo._connect() as db:
        db.execute("""CREATE TRIGGER fail_tombstone BEFORE INSERT ON knowledge_overlay
                      WHEN NEW.deleted=1 BEGIN SELECT RAISE(ABORT, 'test'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        repo.move_text(old, new, "edited")
    assert repo.read_text(old) == "original"
    assert new not in repo.list_paths()
