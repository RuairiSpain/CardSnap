from app.domain import feedback as fb
from app.domain.enums import FeedbackStatus
from tests.domain._helpers import raises


def test_clean_text() -> None:
    assert fb.clean_text(None, 10) is None
    assert fb.clean_text("   ", 10) is None
    assert fb.clean_text(" a\r\nb\rc\x00\x07\td ", 20) == "a\nb\nc\td"
    assert fb.clean_text("a\n\n\n\n\nb", 20) == "a\n\nb"
    assert fb.clean_text("<b>x</b>", 20) == "<b>x</b>"  # escaped on render, never stripped
    assert fb.clean_text("e\u0301", 5) == "\u00e9"
    err = raises(fb.FeedbackError, fb.clean_text, "x" * 11, 10)
    assert err.field == "comment"  # type: ignore[attr-defined]


def test_rating_and_nps() -> None:
    assert fb.validate_rating(1) == 1 and fb.validate_rating(5) == 5
    assert raises(fb.FeedbackError, fb.validate_rating, 0).field == "rating"  # type: ignore[attr-defined]
    raises(fb.FeedbackError, fb.validate_rating, 6)
    assert fb.validate_nps(None) is None and fb.validate_nps(0) == 0 and fb.validate_nps(10) == 10
    assert raises(fb.FeedbackError, fb.validate_nps, 11).field == "nps"  # type: ignore[attr-defined]
    raises(fb.FeedbackError, fb.validate_nps, -1)
    assert fb.is_satisfied(4) and not fb.is_satisfied(3)


def test_route_and_version_are_whitelisted() -> None:
    assert fb.clean_route(None) is None and fb.clean_route("") is None
    assert fb.clean_route("competition-detail") == "competition-detail"
    assert fb.clean_route("/c/123/scans?x=1") is None
    assert fb.clean_app_version(None) is None
    assert fb.clean_app_version("1.4.0+abc") == "1.4.0+abc"
    assert fb.clean_app_version("1.0 <script>") is None


def test_transition_allowed() -> None:
    assert fb.transition_allowed(FeedbackStatus.NEW, FeedbackStatus.NEW)
    assert not fb.transition_allowed(FeedbackStatus.DONE, FeedbackStatus.NEW)
    assert fb.transition_allowed(FeedbackStatus.DONE, FeedbackStatus.TRIAGED)
    assert fb.transition_allowed(FeedbackStatus.NEW, FeedbackStatus.WONT_FIX)
