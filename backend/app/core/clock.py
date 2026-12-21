"""Time helpers. The LLM never computes dates: presets are resolved here."""
from datetime import date, datetime, time, timedelta
from typing import Literal, Protocol
from zoneinfo import ZoneInfo

DatePreset = Literal["last_week", "this_week", "last_7_days", "last_30_days"]


class Clock(Protocol):
    def now(self) -> datetime: ...


class SystemClock:
    def __init__(self, tz_name: str) -> None:
        self._tz = ZoneInfo(tz_name)

    @property
    def tz(self) -> ZoneInfo:
        return self._tz

    def now(self) -> datetime:
        return datetime.now(self._tz)


def monday_of(d: datetime) -> datetime:
    start = datetime.combine(d.date(), time.min, tzinfo=d.tzinfo)
    return start - timedelta(days=d.weekday())


def resolve_preset(preset: str, now: datetime) -> tuple[datetime, datetime]:
    """Return an inclusive (start, end) range in the timezone of `now`."""
    this_monday = monday_of(now)
    if preset == "last_week":
        return this_monday - timedelta(days=7), this_monday - timedelta(microseconds=1)
    if preset == "this_week":
        return this_monday, now
    if preset == "last_7_days":
        return now - timedelta(days=7), now
    if preset == "last_30_days":
        return now - timedelta(days=30), now
    raise ValueError(f"unknown date preset: {preset}")


def resolve_dates(date_from: date | None, date_to: date | None, tz: ZoneInfo) -> tuple[datetime | None, datetime | None]:
    """date_from and date_to are inclusive calendar dates in the app timezone."""
    start = datetime.combine(date_from, time.min, tzinfo=tz) if date_from else None
    end = datetime.combine(date_to, time.max, tzinfo=tz) if date_to else None
    return start, end
