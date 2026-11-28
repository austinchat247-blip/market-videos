"""NYSE trading-day checks (holidays included)."""
from datetime import date, datetime

import exchange_calendars as xcals

from .config import ET

_NYSE = xcals.get_calendar("XNYS")


def now_et() -> datetime:
    return datetime.now(ET)


def is_trading_day(d: date) -> bool:
    return _NYSE.is_session(d.isoformat())


def previous_session(d: date) -> date:
    return _NYSE.previous_session(d.isoformat()).date()


def is_early_close(d: date) -> bool:
    if not is_trading_day(d):
        return False
    close = _NYSE.session_close(d.isoformat()).tz_convert(ET)
    return close.hour < 16
