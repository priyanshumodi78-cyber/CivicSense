"""Pure metric formulas and KPI definitions (zero fabricated values, zero div-by-zero).

Definitions:
- Eligible Complaints: ``total - rejected``. Rejected complaints are excluded from the
  resolution-rate denominator so invalid/duplicate rejections do not distort performance.
- Resolution Rate (%): ``(resolved / eligible) * 100`` rounded to 2 decimals; ``0.0`` if
  ``eligible == 0``.
- Average Resolution Time (hours): mean elapsed hours ``(resolved_at - created_at)`` across
  issues with ``status = 'resolved'`` and ``resolved_at IS NOT NULL`` and
  ``resolved_at >= created_at``. Reopened issues have ``resolved_at`` cleared by the state
  machine until resolved again, so only currently resolved issues contribute.
- Pending Age (hours): mean elapsed hours ``(now - created_at)`` across open issues
  (``reported``, ``verified``, ``in_progress``).
- Severity always reflects ``civic_issues.severity`` (never AI-predicted severity).
"""

from datetime import date, datetime, timezone
from typing import Literal

AggregationPeriod = Literal["day", "week", "month"]

PERIOD_TO_DATE_TRUNC: dict[AggregationPeriod, str] = {
    "day": "day",
    "week": "week",
    "month": "month",
}

KPI_DEFINITIONS: dict[str, str] = {
    "resolution_rate": "resolved_complaints / (total_complaints - rejected_complaints) * 100 (0.0 when denominator is 0).",
    "avg_resolution_time_hours": "Average hours from created_at to resolved_at for currently resolved issues with valid timestamps.",
    "avg_pending_age_hours": "Average hours from created_at to current UTC time for open issues (reported, verified, in_progress).",
    "high_critical_complaints": "Count of issues where civic_issues.severity IN ('high', 'critical') (never AI-predicted severity).",
    "overdue_complaints": "Not computed — no SLA deadline column exists on civic_issues.",
}


def compute_resolution_rate(*, resolved: int, total: int, rejected: int) -> float:
    """Compute resolution rate (%) safely, excluding rejected complaints from denominator."""
    eligible = max(0, total - rejected)
    if eligible == 0:
        return 0.0
    return round((resolved / eligible) * 100.0, 2)


def round_hours(value: float | None) -> float | None:
    """Round an elapsed duration in hours to 2 decimal places, preserving None."""
    if value is None:
        return None
    return round(max(0.0, float(value)), 2)


def to_utc_start(d: date) -> datetime:
    """Convert an inclusive calendar start date to UTC midnight."""
    return datetime(d.year, d.month, d.day, 0, 0, 0, tzinfo=timezone.utc)


def to_utc_end_exclusive(d: date) -> datetime:
    """Convert an inclusive calendar end date to exclusive next-day UTC midnight."""
    from datetime import timedelta

    next_day = d + timedelta(days=1)
    return datetime(next_day.year, next_day.month, next_day.day, 0, 0, 0, tzinfo=timezone.utc)


def format_period_key(dt: datetime, period: AggregationPeriod) -> str:
    """Format a UTC truncated timestamp as a clean ISO period label."""
    if period == "month":
        return dt.strftime("%Y-%m")
    return dt.strftime("%Y-%m-%d")
