"""Turns '7d' or a pair of dates into a period and the equal one before it."""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from config import TZ

RANGES = {"today": 1, "7d": 7, "30d": 30, "90d": 90}


@dataclass(frozen=True)
class Period:
    start: datetime
    end: datetime
    days: int
    label: str
    shift_days: int | None = None

    @property
    def shift(self) -> timedelta:
        return timedelta(days=self.shift_days or self.days)

    @property
    def params(self) -> dict:
        """Bind values. The comparison stops at the same time of day, so a day
        that is half over is compared with half a day."""
        return {"start": self.start, "end": self.end, "shift": self.days,
                "prev_start": self.start - self.shift, "prev_end": self.end - self.shift}


def midnight(day: date) -> datetime:
    return datetime.combine(day, time(), TZ)


def last_days(n: int, now: datetime | None = None, label: str | None = None) -> Period:
    now = now or datetime.now(TZ)
    return Period(midnight(now.date() - timedelta(days=n - 1)), now, n,
                  label or ("today" if n == 1 else f"the last {n} days"))


def between(first: date, last: date, label: str | None = None, now: datetime | None = None,
            shift_days: int | None = None) -> Period:
    now = now or datetime.now(TZ)
    if last < first:
        raise ValueError("The end date is before the start date.")
    if (last - first).days > 366:
        raise ValueError("Choose a period of one year or less.")
    if first > now.date():
        raise ValueError("The start date is in the future.")
    end = min(midnight(last + timedelta(days=1)), now)
    return Period(midnight(first), end, (last - first).days + 1,
                  label or f"{first:%d %b %Y} to {last:%d %b %Y}", shift_days)


def parse_period(range_: str, start: date | None, end: date | None) -> Period:
    if start and end:
        return between(start, end)
    if start or end:
        raise ValueError("Give both a start and an end date.")
    if range_ not in RANGES:
        raise ValueError(f"Unknown range '{range_}'. Use one of: {', '.join(RANGES)}.")
    return last_days(RANGES[range_])
