"""Deterministic tests for the assessment's weather and route decisions."""

from fractions import Fraction
from math import inf, nan, nextafter

import pytest

from risk import Risk, classify, recommend, segment_risk, summarize
from routing import MM_PER_MILE as MILE


@pytest.mark.parametrize(
    ("component", "thresholds"),
    [
        (0, [25, 35, 45, 55]),
        (1, [0.10, 0.25, 0.50, 1.00]),
        (2, [0.5, 1.0, 2.0, 3.0]),
    ],
    ids=["wind", "rain", "snow"],
)
def test_weather_thresholds(component: int, thresholds: list[float]) -> None:
    """Check the closest representable values on both sides of every boundary."""
    readings = [0.0, 0.0, 0.0]
    for lower_score, boundary in enumerate(thresholds, start=1):
        strict_upper = component != 0 and lower_score == 4
        for reading, expected in [
            (nextafter(boundary, -inf), lower_score),
            (boundary, lower_score if strict_upper else lower_score + 1),
            (nextafter(boundary, inf), lower_score + 1),
        ]:
            readings[component] = reading
            result = classify(readings[0], readings[1], readings[2], load_lbs=0)
            assert result.risk_score == expected, (component, reading)
            assert result.final_risk.score == expected


@pytest.mark.parametrize(
    ("wind", "load", "expected"),
    [
        (34.999, 45_000, Risk.MODERATE),
        (35, 40_000, Risk.HIGH),
        (35, 40_001, Risk.SEVERE),
        (44.999, 40_000.01, Risk.SEVERE),
        (45, 30_000, Risk.SEVERE),
        (45, 30_001, Risk.NO_TRAVEL),
        (54.999, 30_000.01, Risk.NO_TRAVEL),
        (55, 0, Risk.NO_TRAVEL),
        (55, 45_000, Risk.NO_TRAVEL),
    ],
)
def test_load_only_escalates_wind(wind: float, load: float, expected: Risk) -> None:
    unloaded = classify(wind, 0.25, 0.5, 0)
    loaded = classify(wind, 0.25, 0.5, load)
    assert loaded.load_adjusted_wind_risk == expected
    assert loaded.wind_risk == unloaded.wind_risk
    assert loaded.rain_risk == unloaded.rain_risk == Risk.HIGH
    assert loaded.snow_risk == unloaded.snow_risk == Risk.MODERATE
    assert loaded.reasons


@pytest.mark.parametrize("invalid", [None, -1, nan, inf, -inf])
def test_invalid_weather_is_unknown(invalid: float | None) -> None:
    for values in [(invalid, 0, 0), (0, invalid, 0), (0, 0, invalid)]:
        result = classify(*values, load_lbs=0)
        assert result.final_risk == Risk.UNKNOWN
        assert result.risk_score is None
        assert result.reasons


@pytest.mark.parametrize("load", [-1, nan, inf, -inf])
def test_invalid_load_is_rejected(load: float) -> None:
    with pytest.raises(ValueError, match="load"):
        classify(0, 0, 0, load)


def test_no_travel_overrides_missing_weather() -> None:
    for readings in [(55, None, None), (48, None, None), (None, 1.01, None), (None, None, 3.01)]:
        result = classify(*readings, load_lbs=45_000)
        assert result.final_risk == Risk.NO_TRAVEL
        assert result.risk_score == 5
    assert classify(40, None, 0, 45_000).final_risk == Risk.UNKNOWN
    assert classify(40, 0, 3.01, 45_000).final_risk == Risk.NO_TRAVEL


def test_segment_uses_worse_endpoint_in_either_order() -> None:
    for left, right, expected in [
        (Risk.LOW, Risk.MODERATE, Risk.MODERATE),
        (Risk.HIGH, Risk.SEVERE, Risk.SEVERE),
        (Risk.SEVERE, Risk.UNKNOWN, Risk.UNKNOWN),
        (Risk.UNKNOWN, Risk.NO_TRAVEL, Risk.NO_TRAVEL),
    ]:
        assert segment_risk(left, right) == segment_risk(right, left) == expected


def test_short_final_segment_is_weighted_by_actual_length() -> None:
    route = summarize("A", [Risk.LOW, Risk.LOW, Risk.SEVERE], [100 * MILE, 20 * MILE], 7200)
    assert route.miles[Risk.LOW] == 100
    assert route.miles[Risk.SEVERE] == 20
    assert sum(route.miles.values()) == 120
    assert route.average_risk == Fraction(3, 2)
    assert route.eligibility_status == "ELIGIBLE"


def test_unknown_masked_by_no_travel_remains_incomplete() -> None:
    route = summarize("A", [Risk.NO_TRAVEL, Risk.UNKNOWN], [MILE], None, ["Road closure"])
    assert route.miles[Risk.UNKNOWN] == 0
    assert route.miles[Risk.NO_TRAVEL] == 1
    assert route.average_risk is None
    assert not route.weather_complete
    assert route.eligibility_status == "NO_TRAVEL"
    assert len(route.eligibility_reasons) == 4
    assert "Road closure" in route.eligibility_reasons


def test_ineligible_routes_do_not_participate() -> None:
    restricted = summarize("A", [Risk.LOW, Risk.LOW], [MILE], 45, ["Road closure"])
    incomplete = summarize("B", [Risk.UNKNOWN, Risk.LOW], [MILE], 45)
    untimed = summarize("C", [Risk.LOW, Risk.LOW], [MILE], None)
    assert restricted.eligibility_status == "RESTRICTED"
    assert incomplete.eligibility_status == untimed.eligibility_status == "INCOMPLETE"
    assert incomplete.average_risk is None
    for routes in [[], [restricted, incomplete, untimed]]:
        result = recommend(routes)
        assert result.status == "NO_ELIGIBLE_ROUTE"
        assert result.recommended_route_ids == result.ranked_route_ids == []
        assert result.explanation


@pytest.mark.parametrize("lengths", [[], [0], [-1], [1, 1]])
def test_rejects_invalid_segment_lengths(lengths: list[int]) -> None:
    with pytest.raises(ValueError):
        summarize("A", [Risk.LOW, Risk.LOW], lengths, 45)


def test_each_ranking_priority_decides_before_later_fields() -> None:
    for preferred, other, reason in [
        (Risk.HIGH, Risk.SEVERE, "Severe"),
        (Risk.MODERATE, Risk.HIGH, "High"),
        (Risk.LOW, Risk.MODERATE, "average"),
        (Risk.LOW, Risk.LOW, "duration"),
    ]:
        winner = summarize("A", [preferred, preferred], [2 * MILE], 120 if preferred != other else 45)
        loser = summarize("B", [other, other], [MILE], 60)
        for routes in [[winner, loser], [loser, winner]]:
            result = recommend(routes)
            assert result.status == "RECOMMENDED"
            assert result.recommended_route_ids == ["A"]
            assert result.ranked_route_ids == ["A", "B"]
            assert reason.lower() in result.explanation.lower()


def test_exact_ties_and_small_real_differences() -> None:
    a = summarize("A", [Risk.LOW, Risk.LOW, Risk.MODERATE], [MILE, MILE], 120)
    b = summarize("B", [Risk.LOW, Risk.LOW, Risk.MODERATE], [2 * MILE, 2 * MILE], 120)
    c = summarize("C", [Risk.LOW, Risk.LOW, Risk.MODERATE], [MILE, MILE + 1], 60)
    result = recommend([c, b, a])
    assert result.recommended_route_ids == ["A", "B"]
    assert result.ranked_route_ids == ["A", "B", "C"]
    assert "tie" in result.explanation.lower()
    assert "unrounded" in recommend([a, c]).explanation


def test_assignment_routes_are_calculated_from_weather() -> None:
    low = (20, 0.05, 0.0)
    samples = {
        "A": [low, (40, 0.05, 0.0), low, (20, 0.30, 0.0), low],
        "B": [low, (30, 0.05, 0.0), (20, 0.05, 1.2), (20, 0.15, 0.0), low, low],
        "C": [low, low, (48, 0.05, 0.0), low],
    }
    durations = {"A": 7200, "B": 9000, "C": 5400}
    routes = {}
    for name, readings in samples.items():
        risks = [classify(*values, load_lbs=45_000).final_risk for values in readings]
        routes[name] = summarize(name, risks, [25 * MILE] * (len(risks) - 1), durations[name])
    assert routes["A"].miles[Risk.SEVERE] == 50
    assert routes["B"].miles[Risk.SEVERE] == 0
    assert routes["C"].miles[Risk.NO_TRAVEL] == 50
    assert routes["C"].eligibility_status == "NO_TRAVEL"
    assert [route.average_risk for route in routes.values()] == [Fraction(7, 2), Fraction(11, 5), Fraction(11, 3)]
    result = recommend(list(routes.values()))
    assert result.recommended_route_ids == ["B"]
    assert result.ranked_route_ids == ["B", "A"]
    assert "Severe" in result.explanation
