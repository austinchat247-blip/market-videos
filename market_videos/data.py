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


def _premarket_movers(n=6) -> list[dict]:
    """Compare latest pre-market print to prior regular close."""
    df = _retry(lambda: yf.download(config.WATCHLIST, period="2d", interval="5m",
                                    prepost=True, progress=False, group_by="ticker",
                                    auto_adjust=False))
    daily = _download(config.WATCHLIST, period="5d", interval="1d")
    rows = []
    today = pd.Timestamp.now(tz=config.ET).date()
    for t in config.WATCHLIST:
        try:
            intr = df[t]["Close"].dropna()
            intr = intr[intr.index.tz_convert(config.ET).date == today]
            prev = _close_series(daily, t)
            prev = prev[prev.index.date < today]
            if intr.empty or prev.empty:
                continue
            last, pc = float(intr.iloc[-1]), float(prev.iloc[-1])
            rows.append({"ticker": t, "name": t, "price": round(last, 2),
                         "pct": round((last / pc - 1) * 100, 2)})
        except Exception:
            continue
    rows.sort(key=lambda r: abs(r["pct"]), reverse=True)
    return rows[:n]


def _news(limit=8) -> list[dict]:
    seen, out = set(), []
    for t in config.NEWS_TICKERS:
        try:
            items = yf.Ticker(t).news or []
        except Exception:
            continue
        for it in items:
            x = _item(it)
            if not x or x["title"] in seen:
                continue
            seen.add(x["title"])
            out.append(x)
            if len(out) >= limit:
                return out
    return out


def _item(it) -> dict | None:
    c = it.get("content", it)
    title = c.get("title")
    if not title:
        return None
    prov = c.get("provider", {})
    return {"title": title.strip(),
            "summary": (c.get("summary") or "")[:400],
            "publisher": prov.get("displayName") if isinstance(prov, dict) else c.get("publisher"),
            "published": c.get("pubDate") or c.get("displayTime") or ""}


def _ticker_news(ticker: str, d: date, n=2) -> list[dict]:
    """Recent headlines about one stock (published within ~36h of the session)."""
    from .narrator import COMPANY
    try:
        items = [x for x in map(_item, yf.Ticker(ticker).news or []) if x]
    except Exception:
        return []
    end = pd.Timestamp(d, tz=config.ET) + pd.Timedelta(hours=24)
    fresh = []
    for x in items:
        try:
            ts = pd.Timestamp(x["published"]).tz_convert(config.ET)
            if not (end - pd.Timedelta(hours=60) <= ts <= end):
                continue
        except Exception:
            pass
        fresh.append(x)
    return [x for x in fresh if _relevant(x["title"], ticker, COMPANY.get(ticker, ticker))][:n]


_MOVE_WORDS = ("shares", "stock", "jump", "soar", "surge", "rall", "climb", "gain", "rise", "rose",
               "fall", "fell", "drop", "slide", "slid", "sink", "sank", "tumble", "plunge", "slump",
               "earnings", "results", "revenue", "profit", "guidance", "forecast", "outlook", "quarter",
               "upgrade", "downgrade", "price target", "deal", "acquire", "acquisition", "merger",
               "lawsuit", "probe", "fda", "approval", "contract", "partnership", "launch", "ceo",
               "layoff", "beats", "misses", "record", "tariff", "ban", "chip", "ai ")
_CLICKBAIT = ("how many", "should you", "is it time", "buy now", "buy before", "millionaire", "retire",
              "dividend", "a month", "a year", "here's what", "here’s what", "jim cramer", "what's left",
              "what’s left", "if you invested", "would have", "better buy", " vs. ", " or ", "top stocks",
              "stocks to", "best stocks", "my favorite", "forever", "motley", "?")


def _relevant(title: str, ticker: str, company: str) -> bool:
    """Keep only headlines that name the company and describe news, not listicles."""
    t = title.lower()
    names = {ticker.lower(), company.split()[0].lower()}
    if not any(n in t for n in names):
        return False
    if any(c in t for c in _CLICKBAIT):
        return False
    return any(w in t for w in _MOVE_WORDS)


def _econ_calendar(d: date) -> list[dict]:
    """High/medium-impact U.S. economic releases for the day (free weekly feed)."""
    import requests
    try:
        r = requests.get("https://nfs.faireconomy.media/ff_calendar_thisweek.json", timeout=20,
                         headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
        rows = r.json()
    except Exception as e:
        log.warning("economic calendar unavailable: %s", e)
        return []
    out = []
    for e in rows:
        if e.get("country") != "USD" or e.get("impact") not in ("High", "Medium"):
            continue
        try:
            ts = pd.Timestamp(e["date"]).tz_convert(config.ET)
        except Exception:
            continue
        if ts.date() != d:
            continue
        out.append({"title": e.get("title", ""), "time": ts.strftime("%H:%M"),
                    "impact": e["impact"], "forecast": e.get("forecast") or "",
                    "previous": e.get("previous") or ""})
    out.sort(key=lambda x: (x["impact"] != "High", x["time"]))
    return out[:5]


def _attach_news(rows: list[dict], d: date, k: int):
    for r in sorted(rows, key=lambda r: abs(r["pct"]), reverse=True)[:k]:
        r["news"] = _ticker_news(r["ticker"], d)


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


def collect_recap(d: date) -> dict:
    stocks = _quotes(config.WATCHLIST, as_of=d)
    stocks.sort(key=lambda r: r["pct"], reverse=True)
    gainers, losers = stocks[:5], stocks[-5:][::-1]
    _attach_news(gainers + losers, d, 4)
    return {
        "kind": "recap",
        "date": d.isoformat(),
        "indices": _quotes(config.INDICES, as_of=d),
        "sectors": sorted(_quotes(config.SECTORS, as_of=d), key=lambda r: r["pct"], reverse=True),
        "macro": _quotes(config.MACRO, as_of=d),
        "gainers": gainers,
        "losers": losers,
        "calendar": _econ_calendar(d),
        "spx_intraday": _intraday("^GSPC"),
        "news": _news(),
    }


def collect_premarket(d: date) -> dict:
    movers = _premarket_movers()
    _attach_news(movers, d, 4)
    return {
        "kind": "premarket",
        "date": d.isoformat(),
        "futures": _quotes(config.FUTURES),
        "global": _quotes(config.GLOBAL),
        "macro": _quotes(config.MACRO),
        "prior_close": _quotes(config.INDICES),
        "movers": movers,
        "calendar": _econ_calendar(d),
        "es_overnight": _intraday("ES=F", prepost=True),
        "earnings_today": _earnings_today(d),
        "news": _news(),
    }
