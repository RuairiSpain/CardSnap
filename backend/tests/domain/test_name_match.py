from app.domain import name_match
from app.domain.name_match import Candidate, GolferEntry
from app.domain.nicknames import NICKNAMES, canonical


def test_nicknames_table() -> None:
    assert len(NICKNAMES) >= 60
    assert canonical("bill") == "william"
    assert canonical("paco") == "francisco"
    assert canonical("zebedee") == "zebedee"


def test_normalize_diacritics_and_nicknames() -> None:
    assert name_match.normalize("José Müller") == "jose muller"
    assert name_match.normalize("  Bill   O'Brien-Smith ") == "william o brien smith"
    assert name_match.normalize("Pepe 123") == "jose"


def test_jaro_and_jaro_winkler() -> None:
    assert name_match.jaro("abc", "abc") == 1.0
    assert name_match.jaro("", "abc") == 0.0
    assert name_match.jaro("abc", "xyz") == 0.0
    assert round(name_match.jaro("martha", "marhta"), 4) == 0.9444
    assert round(name_match.jaro_winkler("martha", "marhta"), 4) == 0.9611
    assert round(name_match.jaro_winkler("dixon", "dicksonx"), 3) == 0.813


def test_levenshtein_family() -> None:
    assert name_match.levenshtein("kitten", "sitting") == 3
    assert name_match.levenshtein("a", "abc") == 2
    assert name_match.lev_ratio("", "") == 1.0
    assert name_match.token_sort_ratio("smith john", "john smith") == 1.0


def test_score_rules() -> None:
    assert name_match.score("J Smith", "John Smith") == 0.9  # initial rule
    assert name_match.score("John Smith", "J Smith") == 0.9
    assert name_match.score("José Müller", "Jose Muller") == 1.0
    assert name_match.score("Bill Jones", "William Jones") == 1.0
    assert name_match.score("Smith", "John Smith") < 0.9  # single token: no initial rule
    assert name_match.score("A Smith", "John Smith") < 0.9  # initial differs
    assert name_match.score("J Smith", "John Smyth") < 0.9  # surname differs


def test_golfer_score_alias_and_membership() -> None:
    golfer = GolferEntry("g1", "John Smith", aliases=("Johnny S",), membership_number="1043")
    assert name_match.golfer_score("johnny s", golfer) == 1.0
    assert name_match.golfer_score("JS 1043", golfer) == 1.0
    assert name_match.golfer_score("J Smith", golfer) == 0.9
    no_number = GolferEntry("g2", "Ann Lee")
    assert name_match.golfer_score("Ann 77", no_number) < 1.0


def test_match_and_auto_link() -> None:
    golfers = [
        GolferEntry("g1", "John Smith"),
        GolferEntry("g2", "Jane Smith"),
        GolferEntry("g3", "Peter Brown"),
        GolferEntry("g4", "Anna Black"),
        GolferEntry("g5", "Zed Zulu"),
        GolferEntry("g6", "Yan Yolo"),
    ]
    result = name_match.match("John Smith", golfers)
    assert len(result) == 5
    assert result[0].golfer_id == "g1" and result[0].score == 1.0
    assert name_match.match("   ", golfers) == []
    assert name_match.auto_link(result) == result[0]
    assert name_match.auto_link([]) is None
    close = [Candidate("a", "A", 0.95), Candidate("b", "B", 0.93)]
    assert name_match.auto_link(close) is None
    single = [Candidate("a", "A", 0.93)]
    assert name_match.auto_link(single) == single[0]
    low = [Candidate("a", "A", 0.5)]
    assert name_match.auto_link(low) is None
