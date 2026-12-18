from app.domain.redaction import ERASED_NAME, scrub_golfer

GID = "6f1c2d1e-0000-4000-8000-000000000001"
OTHER = "6f1c2d1e-0000-4000-8000-000000000002"


def test_scrubs_rounds_leaderboard_rows_and_golfer_objects() -> None:
    payload = {
        "type": "competition.published",
        "data": {
            "rounds": [
                {"golfer_id": GID, "golfer_display_name": "John Smith", "gross_total": 81},
                {"golfer_id": OTHER, "golfer_display_name": "Ana López"},
            ],
            "leaderboard": {"rows": [{"golfer_id": GID, "display_name": "John Smith", "membership_number": "1043"}]},
            "golfer": {"id": GID, "display_name": "John Smith", "email": "j@x.test", "first_name": "John"},
            "candidates": [{"golfer_id": GID, "display_name": "John Smith", "score": 0.9}],
            "id": GID,
        },
    }
    scrubbed, changed = scrub_golfer(payload, GID)
    data = scrubbed["data"]
    assert changed
    assert data["rounds"][0] == {"golfer_id": GID, "golfer_display_name": ERASED_NAME, "gross_total": 81}
    assert data["rounds"][1]["golfer_display_name"] == "Ana López"
    assert data["leaderboard"]["rows"][0] == {"golfer_id": GID, "display_name": ERASED_NAME, "membership_number": None}
    assert data["golfer"] == {"id": GID, "display_name": ERASED_NAME, "email": None, "first_name": None}
    assert data["candidates"][0]["display_name"] == ERASED_NAME and data["id"] == GID
    assert payload["data"]["rounds"][0]["golfer_display_name"] == "John Smith"  # input untouched


def test_reports_no_change_when_nothing_matches_or_already_erased() -> None:
    doc = {"rows": [{"golfer_id": OTHER, "display_name": "Ana"}], "golfer": {"id": OTHER, "display_name": "Ana"}}
    assert scrub_golfer(doc, GID) == (doc, False)
    erased = {"golfer_id": GID, "golfer_display_name": ERASED_NAME}
    assert scrub_golfer(erased, GID) == (erased, False)
    assert scrub_golfer("plain", GID) == ("plain", False)
