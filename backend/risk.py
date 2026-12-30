"""Pure checkpoint and route decisions for the assessment's weather model."""

from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from fractions import Fraction
from math import isfinite

from routing import MM_PER_MILE


class Risk(StrEnum):
    """Wire labels for the five scored bands and unavailable weather."""

    LOW = "LOW"
    MODERATE = "MODERATE"
    HIGH = "HIGH"
    SEVERE = "SEVERE"
    NO_TRAVEL = "NO_TRAVEL"
    UNKNOWN = "UNKNOWN"

    @property
    def score(self) -> int | None:
        """Return the ordinal score for known conditions."""
        return _SCORES.get(self)


_BANDS = (Risk.LOW, Risk.MODERATE, Risk.HIGH, Risk.SEVERE, Risk.NO_TRAVEL)
_SCORES = {risk: score for score, risk in enumerate(_BANDS, start=1)}


@dataclass(frozen=True)
class CheckpointRisk:
    """Component ratings and the reasons for the final rating."""

    wind_risk: Risk
    load_adjusted_wind_risk: Risk
    rain_risk: Risk
    snow_risk: Risk
    final_risk: Risk
    reasons: tuple[str, ...]

    @property
    def risk_score(self) -> int | None:
        """Return the score of the final rating."""
        return self.final_risk.score


def _band(value: float | None, thresholds: tuple[float, ...], *, strict_upper: bool = False) -> Risk:
    if value is None or not isfinite(value) or value < 0:
        return Risk.UNKNOWN
    if strict_upper and value == thresholds[-1]:
        return Risk.SEVERE
    return _BANDS[bisect_right(thresholds, value)]


def _worst(*risks: Risk) -> Risk:
    if Risk.NO_TRAVEL in risks:
        return Risk.NO_TRAVEL
    if Risk.UNKNOWN in risks:
        return Risk.UNKNOWN
    return max(risks, key=_SCORES.__getitem__)


def classify(
    wind_mph: float | None, rain_in_hr: float | None, snow_in_hr: float | None, load_lbs: float
) -> CheckpointRisk:
    """Classify one checkpoint using mph, inches per hour and cargo pounds."""
    if not isfinite(load_lbs) or load_lbs < 0:
        raise ValueError("Cargo load must be finite and nonnegative.")

    wind = _band(wind_mph, (25, 35, 45, 55))
    rain = _band(rain_in_hr, (0.10, 0.25, 0.50, 1.00), strict_upper=True)
    snow = _band(snow_in_hr, (0.5, 1.0, 2.0, 3.0), strict_upper=True)
    adjusted = wind
    reasons: list[str] = []
    if wind == Risk.SEVERE and load_lbs > 30_000:
        adjusted = Risk.NO_TRAVEL
        reasons.append("Wind from 45 to below 55 mph with cargo over 30,000 lb triggers No Travel.")
    elif wind == Risk.HIGH and load_lbs > 40_000:
        adjusted = Risk.SEVERE
        reasons.append("Wind from 35 to below 45 mph with cargo over 40,000 lb raises High to Severe.")

    for name, value, unit, risk in (
        ("Wind", wind_mph, "mph", wind),
        ("Rain", rain_in_hr, "in/hr", rain),
        ("Snow", snow_in_hr, "in/hr", snow),
    ):
        if risk == Risk.UNKNOWN:
            reasons.append(f"{name} data is unavailable.")
        elif risk != Risk.LOW and (name != "Wind" or wind == adjusted):
            reasons.append(f"{name} at {value} {unit} is {risk.replace('_', ' ').title()}.")
    if not reasons:
        reasons.append("All three weather readings are Low.")
    return CheckpointRisk(wind, adjusted, rain, snow, _worst(adjusted, rain, snow), tuple(reasons))


def segment_risk(start: Risk, end: Risk) -> Risk:
    """Apply the higher endpoint risk to the entire intervening segment."""
    return _worst(start, end)


@dataclass(frozen=True)
class RouteSummary:
    """Exact risk-mile totals, weighted mean and all exclusion reasons."""

    route_id: str
    miles: dict[Risk, Fraction]
    average_risk: Fraction | None
    duration_seconds: int | None
    weather_complete: bool
    eligibility_status: str
    eligibility_reasons: tuple[str, ...]


def summarize(
    route_id: str,
    risks: Sequence[Risk],
    lengths_mm: Sequence[int],
    duration_seconds: int | None,
    restrictions: Sequence[str] = (),
    *,
    weather_complete: bool = True,
) -> RouteSummary:
    """Aggregate one positive segment length per pair of checkpoint ratings."""
    if not lengths_mm or len(risks) != len(lengths_mm) + 1 or any(length <= 0 for length in lengths_mm):
        raise ValueError("Provide a positive segment length for each adjacent checkpoint pair.")

    lengths = dict.fromkeys(Risk, 0)
    for start, end, length in zip(risks[:-1], risks[1:], lengths_mm, strict=True):
        lengths[segment_risk(start, end)] += length
    miles = {risk: Fraction(length, MM_PER_MILE) for risk, length in lengths.items()}
    # A No Travel segment can conceal an Unknown endpoint in the mileage totals.
    complete = weather_complete and Risk.UNKNOWN not in risks
    average = None
    if complete:
        weighted = sum(lengths[risk] * score for risk, score in _SCORES.items())
        average = Fraction(weighted, sum(lengths_mm))

    reasons: list[str] = []
    status = "ELIGIBLE"
    if restrictions:
        status = "RESTRICTED"
        reasons.extend(restrictions)
    if duration_seconds is None or duration_seconds <= 0:
        status = "INCOMPLETE"
        reasons.append("Route timing is unavailable or invalid.")
    if not complete:
        status = "INCOMPLETE"
        reasons.append(
            "At least one checkpoint has unknown weather risk."
            if Risk.UNKNOWN in risks
            else "Some weather readings are missing."
        )
    if lengths[Risk.NO_TRAVEL]:
        status = "NO_TRAVEL"
        reasons.append(f"{float(miles[Risk.NO_TRAVEL])} miles are classified No Travel.")
    return RouteSummary(route_id, miles, average, duration_seconds, complete, status, tuple(reasons))


@dataclass(frozen=True)
class Recommendation:
    """Eligible route order, tied winners and the deciding criterion."""

    recommended_route_ids: list[str]
    ranked_route_ids: list[str]
    status: str
    explanation: str


def _priority(route: RouteSummary) -> tuple[Fraction, Fraction, Fraction, int]:
    if route.average_risk is None or route.duration_seconds is None:
        raise ValueError("An eligible route requires a complete score and duration.")
    return route.miles[Risk.SEVERE], route.miles[Risk.HIGH], route.average_risk, route.duration_seconds


def recommend(summaries: Sequence[RouteSummary]) -> Recommendation:
    """Rank eligible routes by the first different field and retain all ties."""
    eligible = [route for route in summaries if route.eligibility_status == "ELIGIBLE"]
    if not eligible:
        return Recommendation([], [], "NO_ELIGIBLE_ROUTE", "No eligible routes are available.")

    ranked = sorted(eligible, key=lambda route: (_priority(route), route.route_id))
    best = _priority(ranked[0])
    winners = [route.route_id for route in ranked if _priority(route) == best]
    ordered = [route.route_id for route in ranked]
    if len(winners) > 1:
        explanation = f"Routes {', '.join(winners)} tie on Severe miles, High miles, average risk and duration."
    elif len(ranked) == 1:
        explanation = f"Route {winners[0]} is the only eligible route."
    else:
        runner_up = _priority(ranked[1])
        labels = ("Severe miles", "High miles", "average risk", "duration")
        index = next(i for i, value in enumerate(best) if value != runner_up[i])
        first, second = float(best[index]), float(runner_up[index])
        if index == 3:
            difference = int(second - first)
            minutes, seconds = divmod(difference, 60)
            return Recommendation(
                winners,
                ordered,
                "RECOMMENDED",
                f"Route {winners[0]} wins on duration. It is {minutes} min {seconds} sec faster than Route {ordered[1]}.",
            )
        if f"{first:g}" == f"{second:g}":
            explanation = f"Route {winners[0]} has a lower unrounded {labels[index]} than Route {ordered[1]}."
        elif index in (0, 1):
            explanation = (
                f"Route {winners[0]} has {first:g} {labels[index]} compared with {second:g} for Route {ordered[1]}."
            )
        else:
            explanation = (
                f"Route {winners[0]} wins on {labels[index]} ({first:g} vs {second:g} for Route {ordered[1]})."
            )
    return Recommendation(winners, ordered, "RECOMMENDED", explanation)
