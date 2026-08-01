from core.grade_format import format_score


def test_format_score_normal():
    assert format_score(45, 50) == "45/50"


def test_format_score_none_is_excused():
    """Canvas marks excused submissions graded with a null score."""
    assert format_score(None, 50) == "Excused / not scored"


def test_format_score_none_points_possible_shows_score_alone():
    assert format_score(45, None) == "45"


def test_format_score_drops_trailing_zeros_on_floats():
    """Real Canvas returns floats -- 45.0/50.0 should read as 45/50."""
    assert format_score(45.0, 50.0) == "45/50"


def test_format_score_keeps_meaningful_decimals():
    assert format_score(45.5, 50.0) == "45.5/50"


def test_format_score_none_score_wins_over_none_points_possible():
    assert format_score(None, None) == "Excused / not scored"
