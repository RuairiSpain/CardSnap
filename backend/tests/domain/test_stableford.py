from app.domain import stableford


def test_points() -> None:
    assert stableford.points(4, 0, 4) == 2
    assert stableford.points(4, 1, 4) == 3
    assert stableford.points(4, 0, 8) == 0  # never negative
    assert stableford.points(5, 2, 3) == 6
    assert stableford.points(4, -1, 4) == 1  # plus handicap gives a stroke back
    assert stableford.points(4, 1, None) == 0  # pickup


def test_gross_from_points() -> None:
    assert stableford.gross_from_points(4, 1, 3) == 4
    assert stableford.gross_from_points(4, 0, 2) == 4
    assert stableford.gross_from_points(4, 0, 0) is None  # pickup


def test_par_bogey() -> None:
    assert stableford.par_bogey(4, 1, 4) == 1
    assert stableford.par_bogey(4, 0, 4) == 0
    assert stableford.par_bogey(4, 0, 5) == -1
    assert stableford.par_bogey(4, 2, None) == -1  # pickup counts -1
