"""Market data collection via yfinance (free, no key).

Produces a plain dict that is (a) fed to Claude to write the script and
(b) used to draw the slides.
"""
from __future__ import annotations

import logging
import time
from datetime import date

import pandas as pd
import yfinance as yf

from . import config

log = logging.getLogger(__name__)


def _retry(fn, tries=3, wait=5):
    for i in range(tries):
        try:
            return fn()
        except Exception as e:  # yfinance throws many types
            log.warning("attempt %d failed: %s", i + 1, e)
            if i == tries - 1:
                raise
            time.sleep(wait * (i + 1))


def _download(tickers, **kw) -> pd.DataFrame:
    df = _retry(lambda: yf.download(
        list(tickers), progress=False, auto_adjust=False, group_by="ticker",
        threads=True, **kw))
    if df is None or df.empty:
        raise RuntimeError(f"No data returned for {list(tickers)[:5]}...")
    return df


def _close_series(df: pd.DataFrame, t: str) -> pd.Series:
    try:
        s = df[t]["Close"] if isinstance(df.columns, pd.MultiIndex) else df["Close"]
    except KeyError:
        return pd.Series(dtype=float)
    return s.dropna()


def _quotes(names: dict[str, str] | list[str], as_of: date | None = None) -> list[dict]:
    """Last close vs prior close for each ticker (daily bars)."""
    tickers = list(names)
    df = _download(tickers, period="10d", interval="1d")
    out = []
    for t in tickers:
        s = _close_series(df, t)
        if as_of is not None:
            s = s[s.index.date <= as_of]
        if len(s) < 2:
            continue
        last, prev = float(s.iloc[-1]), float(s.iloc[-2])
        out.append({
            "ticker": t,
            "name": names[t] if isinstance(names, dict) else t,
            "price": round(last, 2),
            "change": round(last - prev, 2),
            "pct": round((last / prev - 1) * 100, 2),
            "date": str(s.index[-1].date()),
        })
    return out


def _intraday(ticker: str, prepost=False) -> list[dict]:
    df = _retry(lambda: yf.Ticker(ticker).history(period="1d", interval="5m", prepost=prepost))
    if df is None or df.empty:
        return []
    return [{"t": ts.tz_convert(config.ET).strftime("%H:%M"), "close": round(float(c), 2)}
            for ts, c in df["Close"].items()]


def _premarket_movers(n=6, tickers=None, names=None) -> list[dict]:
    """Compare latest pre-market print to prior regular close."""
    tickers = tickers or config.WATCHLIST
    names = names or {}
    df = _retry(lambda: yf.download(tickers, period="2d", interval="5m",
                                    prepost=True, progress=False, group_by="ticker",
                                    auto_adjust=False))
    daily = _download(tickers, period="5d", interval="1d")
    rows = []
    today = pd.Timestamp.now(tz=config.ET).date()
    for t in tickers:
        try:
            intr = df[t]["Close"].dropna()
            intr = intr[intr.index.tz_convert(config.ET).date == today]
            prev = _close_series(daily, t)
            prev = prev[prev.index.date < today]
            if intr.empty or prev.empty:
                continue
            last, pc = float(intr.iloc[-1]), float(prev.iloc[-1])
            rows.append({"ticker": t, "name": names.get(t, t), "price": round(last, 2),
                         "pct": round((last / pc - 1) * 100, 2), "currency": "USD"})
        except Exception:
            continue
    rows.sort(key=lambda r: abs(r["pct"]), reverse=True)
    return rows[:n]


def _news(limit=6) -> list[dict]:
    from .news import top_stories
    try:
        return top_stories(config.NEWS_TICKERS, limit=limit)
    except Exception as e:
        log.warning("news unavailable: %s", e)
        return []


def _earnings_today(d: date) -> list[str]:
    out = []
    for t in config.WATCHLIST:
        try:
            cal = yf.Ticker(t).calendar or {}
            dates = cal.get("Earnings Date") or []
            if any(getattr(x, "isoformat", lambda: str(x))()[:10] == d.isoformat() for x in dates):
                out.append(t)
        except Exception:
            continue
    return out


def _world(n=config.UNIVERSE_SIZE) -> list[dict]:
    from .universe import world_top
    try:
        rows = world_top(n)
        if len(rows) >= n * 0.6:
            return rows
        log.warning("universe returned only %d companies", len(rows))
    except Exception as e:
        log.warning("world universe unavailable: %s", e)
    return []


def _label(rows: list[dict]) -> list[dict]:
    from .universe import price_text
    for r in rows:
        r["price_str"] = price_text(r)
    return rows


def collect_recap(d: date) -> dict:
    world = []
    if d == pd.Timestamp.now(tz=config.ET).date():   # live screener data is "today" only
        from .universe import fresh
        world = fresh(_world())
    if world:
        stocks = sorted(world, key=lambda r: r["pct"], reverse=True)
        universe = f"world's {len(world)} largest companies"
    else:  # fallback: fixed watchlist (also used for past dates)
        stocks = sorted(_quotes(config.WATCHLIST, as_of=d), key=lambda r: r["pct"], reverse=True)
        universe = f"{len(stocks)} large U.S. stocks"
    gainers, losers = _label(stocks[:5]), _label(stocks[-5:][::-1])
    return {
        "universe": universe,
        "kind": "recap",
        "date": d.isoformat(),
        "indices": _quotes(config.INDICES, as_of=d),
        "sectors": sorted(_quotes(config.SECTORS, as_of=d), key=lambda r: r["pct"], reverse=True),
        "macro": _quotes(config.MACRO, as_of=d),
        "gainers": gainers,
        "losers": losers,
        "spx_intraday": _intraday("^GSPC"),
        "news": _news(),
    }


def collect_premarket(d: date) -> dict:
    world = _world()
    us = [r for r in world if r.get("us_listed")]
    if us:  # only U.S.-listed shares trade before the U.S. open
        movers = _premarket_movers(tickers=[r["ticker"] for r in us], names={r["ticker"]: r["name"] for r in us})
        universe = f"{len(us)} U.S.-listed shares among the world's {len(world)} largest companies"
    else:
        movers = _premarket_movers()
        universe = f"{len(config.WATCHLIST)} large U.S. stocks"
    movers = _label(movers)
    return {
        "universe": universe,
        "kind": "premarket",
        "date": d.isoformat(),
        "futures": _quotes(config.FUTURES),
        "global": _quotes(config.GLOBAL),
        "macro": _quotes(config.MACRO),
        "prior_close": _quotes(config.INDICES),
        "movers": movers,
        "es_overnight": _intraday("ES=F", prepost=True),
        "earnings_today": _earnings_today(d),
        "news": _news(),
    }
