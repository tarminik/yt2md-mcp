from yt2md_mcp.planner import Attempt, build_plan, is_fallback, pick_lang

EN = {"en": []}
RU = {"ru": []}


def test_default_priority_original_first():
    plan = build_plan({"ru": [], "en": []}, {"en": []}, "ru")
    assert plan[0] == Attempt("ru", True)
    assert Attempt("en", True) in plan
    assert Attempt("en", False) in plan


def test_auto_before_manual_for_same_language():
    plan = build_plan(EN, EN, "en")
    assert plan.index(Attempt("en", True)) < plan.index(Attempt("en", False))


def test_prefix_match_en_us():
    assert pick_lang("en", {"en-US": []}) == "en-US"
    assert pick_lang("en-GB", {"en": []}) == "en"
    assert pick_lang("en", RU) is None


def test_live_chat_filtered():
    plan = build_plan({"live_chat": []}, {"rechat": []}, "en")
    assert plan == []


def test_any_picks_alphabetical():
    plan = build_plan({"fr": [], "de": []}, None, None, ["@any"])
    assert plan[0] == Attempt("de", True)


def test_user_language_prepended():
    plan = build_plan({"ru": [], "en": []}, None, "en", ["ru", "@original"])
    assert plan[0] == Attempt("ru", True)


def test_dedup_attempts():
    plan = build_plan(EN, None, "en", ["@original", "@english", "@any"])
    assert plan == [Attempt("en", True)]


def test_is_fallback():
    assert is_fallback("en", "ru")
    assert not is_fallback("en-US", "en")
    assert not is_fallback("en", None)
