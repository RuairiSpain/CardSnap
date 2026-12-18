"""Golfers, aliases, handicap history, import, GDPR export/erase (API.md §7)."""

from __future__ import annotations

from tests.conftest import STAFF, Api


def test_golfer_crud_match_and_aliases(api: Api) -> None:
    api.create_club()
    api.add_member(STAFF, "staff")
    john = api.golfer("John Smith", 12.4, "1043")
    dup = api.client.post("/api/v1/golfers", json={"display_name": "Other", "membership_number": "1043"}, headers=api.h())
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "membership_number_taken"
    api.golfer("José Müller")
    listed = api.client.get("/api/v1/golfers", params={"q": "jose"}, headers=api.h()).json()["items"]
    assert [g["display_name"] for g in listed] == ["José Müller"]
    assert api.client.get("/api/v1/golfers", params={"q": "1043"}, headers=api.h()).json()["items"][0]["id"] == john
    matches = api.client.get("/api/v1/golfers/match", params={"name": "J Smith"}, headers=api.h()).json()["items"]
    assert matches[0]["golfer_id"] == john and matches[0]["score"] == 0.9 and matches[0]["handicap_index"] == 12.4
    alias = api.client.post(f"/api/v1/golfers/{john}/aliases", json={"alias": "Johnny S"}, headers=api.h(STAFF))
    assert alias.status_code == 201 and alias.json()["source"] == "manual"
    again = api.client.post(f"/api/v1/golfers/{john}/aliases", json={"alias": "johnny  s"}, headers=api.h())
    assert again.json()["error"]["code"] == "alias_exists"
    assert api.client.get("/api/v1/golfers/match", params={"name": "Johnny S"}, headers=api.h()).json()["items"][0]["score"] == 1.0
    assert api.client.delete(f"/api/v1/golfers/{john}/aliases/{alias.json()['id']}", headers=api.h(STAFF)).status_code == 403
    assert api.client.delete(f"/api/v1/golfers/{john}/aliases/{alias.json()['id']}", headers=api.h()).status_code == 204
    gone = api.client.delete(f"/api/v1/golfers/{john}/aliases/{alias.json()['id']}", headers=api.h())
    assert gone.status_code == 404
    patched = api.client.patch(f"/api/v1/golfers/{john}", json={"display_name": "John A. Smith", "gender": "male", "email": None}, headers=api.h())
    assert patched.json()["display_name"] == "John A. Smith" and patched.json()["gender"] == "male"
    inactive = api.client.patch(f"/api/v1/golfers/{john}", json={"active": False, "gender": None}, headers=api.h()).json()
    assert inactive["active"] is False and inactive["gender"] == "unspecified"
    assert api.client.get("/api/v1/golfers", headers=api.h()).json()["items"][0]["display_name"] == "José Müller"
    assert len(api.client.get("/api/v1/golfers", params={"active": "false"}, headers=api.h()).json()["items"]) == 1
    hi_forbidden = api.client.patch(f"/api/v1/golfers/{john}", json={"handicap_index": 3.0}, headers=api.h())
    assert hi_forbidden.status_code == 422


def test_handicap_history(api: Api) -> None:
    api.create_club()
    golfer = api.golfer("Ann Lee")
    future = api.client.post(
        f"/api/v1/golfers/{golfer}/handicap-history", json={"handicap_index": 15.0, "effective_date": "2030-01-01"}, headers=api.h()
    )
    assert future.status_code == 201
    assert api.client.get(f"/api/v1/golfers/{golfer}", headers=api.h()).json()["handicap_index"] is None
    past = {"handicap_index": -1.5, "effective_date": "2026-05-01", "note": "plus"}
    assert api.client.post(f"/api/v1/golfers/{golfer}/handicap-history", json=past, headers=api.h()).status_code == 201
    assert api.client.get(f"/api/v1/golfers/{golfer}", headers=api.h()).json()["handicap_index"] == -1.5
    history = api.client.get(f"/api/v1/golfers/{golfer}/handicap-history", headers=api.h()).json()["items"]
    assert [h["effective_date"] for h in history] == ["2030-01-01", "2026-05-01"] and history[1]["note"] == "plus"
    bad = api.client.post(f"/api/v1/golfers/{golfer}/handicap-history", json={"handicap_index": 60, "effective_date": "2026-01-01"}, headers=api.h())
    assert bad.status_code == 422


def test_import_csv(api: Api) -> None:
    api.create_club()
    api.golfer("Existing Person", None, "77")
    csv = (
        "display_name,first_name,last_name,membership_number,gender,handicap_index,email,aliases\r\n"
        "John Smith,John,Smith,1043,male,12.4,john@x.test,J Smith|Johnny\r\n"
        "Renamed Person,,,77,,+2.3,,\r\n"
        ",,,,,,,\r\n"
        "Bad Hcp,,,,,abc,,\r\n"
        "Bad Gender,,,,robot,,,\r\n"
        "John Smith Dup,,,1043,,,,\r\n"
        "Out Of Range,,,,,60.0,,\r\n"
    )
    files = {"file": ("golfers.csv", ("\ufeff" + csv).encode(), "text/csv")}
    res = api.client.post("/api/v1/golfers/import", files=files, headers=api.h())
    body = res.json()
    assert res.status_code == 200, res.text
    assert body["created"] == 1 and body["updated"] == 1
    assert body["errors"] == [
        {"line": 4, "code": "display_name_missing"},
        {"line": 5, "code": "handicap_invalid"},
        {"line": 6, "code": "gender_invalid"},
        {"line": 7, "code": "duplicate_in_file"},
        {"line": 8, "code": "handicap_invalid"},
    ]
    john = api.client.get("/api/v1/golfers", params={"q": "john"}, headers=api.h()).json()["items"][0]
    detail = api.client.get(f"/api/v1/golfers/{john['id']}", headers=api.h()).json()
    assert {a["alias"] for a in detail["aliases"]} == {"J Smith", "Johnny"} and detail["handicap_index"] == 12.4
    renamed = api.client.get("/api/v1/golfers", params={"q": "77"}, headers=api.h()).json()["items"][0]
    assert renamed["display_name"] == "Renamed Person" and renamed["handicap_index"] == -2.3
    no_header = api.client.post("/api/v1/golfers/import", files={"file": ("x.csv", b"a,b\r\n1,2\r\n", "text/csv")}, headers=api.h())
    assert no_header.status_code == 422
    not_utf8 = api.client.post("/api/v1/golfers/import", files={"file": ("x.csv", b"\xff\xfe\x00", "text/csv")}, headers=api.h())
    assert not_utf8.status_code == 422
    too_big = api.client.post("/api/v1/golfers/import", files={"file": ("x.csv", b"a" * (2 * 1024 * 1024 + 1), "text/csv")}, headers=api.h())
    assert too_big.status_code == 413 and too_big.json()["error"]["code"] == "payload_too_large"


def test_export_and_erase(api: Api) -> None:
    from tests.api.test_scans import PARS, setup_card_course
    from tests.conftest import truth_card

    course_id, tee_id, john, _ana = setup_card_course(api)
    scan_id = api.scan(truth=truth_card([("J. Smith", PARS, "36")]), course_id=course_id, tee_id=tee_id).json()["id"]
    detail = api.client.get(f"/api/v1/scans/{scan_id}", headers=api.h()).json()
    if detail["players"][0]["golfer_id"] != john:
        api.client.patch(f"/api/v1/scans/{scan_id}/players/1", json={"golfer_id": john}, headers=api.h())
    assert api.client.post(f"/api/v1/scans/{scan_id}/approve", json={}, headers=api.h()).status_code == 200
    aliases = api.client.get(f"/api/v1/golfers/{john}", headers=api.h()).json()["aliases"]
    assert [a["alias"] for a in aliases] == ["J. Smith"] and aliases[0]["source"] == "learned"
    export = api.client.get(f"/api/v1/golfers/{john}/export", headers=api.h())
    assert export.headers["content-disposition"] == f'attachment; filename="golfer-{john}.json"'
    data = export.json()
    assert data["golfer"]["id"] == john and len(data["rounds"]) == 1 and data["scans"][0]["scan_id"] == scan_id
    wrong = api.client.post(f"/api/v1/golfers/{john}/erase", json={"confirm": "yes"}, headers=api.h())
    assert wrong.status_code == 422
    erased = api.client.post(f"/api/v1/golfers/{john}/erase", json={"confirm": "ERASE"}, headers=api.h()).json()
    assert erased["erased"] is True and erased["display_name"] == "Erased golfer" and erased["membership_number"] is None
    assert api.client.post(f"/api/v1/golfers/{john}/erase", json={"confirm": "ERASE"}, headers=api.h()).status_code == 200
    after = api.client.get(f"/api/v1/scans/{scan_id}", headers=api.h()).json()
    assert after["image"] is None and after["image_deleted"] is True and after["players"][0]["name_text"] is None
    assert api.client.patch(f"/api/v1/golfers/{john}", json={"active": True}, headers=api.h()).json()["error"]["code"] == "golfer_erased"
    assert api.client.get(f"/api/v1/golfers/{john}/rounds", headers=api.h()).json()["items"][0]["golfer_display_name"] == "Erased golfer"
