"""Noteworthy market news from reputable outlets, as short summaries.

Sources: free RSS feeds published by CNBC, The Wall Street Journal, MarketWatch
and the Federal Reserve, plus Yahoo Finance stories syndicated from Reuters,
AP, Bloomberg and similar wire services. Everything else is discarded.
Stories are ranked for market relevance, clickbait/opinion/personal-finance
pieces are dropped, and near-duplicates are merged.
"""
from __future__ import annotations

import html
import logging
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

log = logging.getLogger(__name__)

FEEDS = [
    ("CNBC", "https://www.cnbc.com/id/100003114/device/rss/rss.html"),      # top news
    ("CNBC", "https://www.cnbc.com/id/20910258/device/rss/rss.html"),       # economy
    ("CNBC", "https://www.cnbc.com/id/15839069/device/rss/rss.html"),       # markets
    ("The Wall Street Journal", "https://feeds.a.dj.com/rss/RSSMarketsMain.xml"),
    ("The Wall Street Journal", "https://feeds.a.dj.com/rss/WSJcomUSBusiness.xml"),
    ("MarketWatch", "https://feeds.content.dowjones.io/public/rss/mw_topstories"),
    ("MarketWatch", "https://feeds.content.dowjones.io/public/rss/mw_marketpulse"),
    ("the Federal Reserve", "https://www.federalreserve.gov/feeds/press_all.xml"),
]

# Publisher names as they appear in Yahoo Finance's feed -> spoken name, weight
REPUTABLE = {
    "reuters": ("Reuters", 5), "associated press": ("the Associated Press", 5), "ap": ("the Associated Press", 5),
    "bloomberg": ("Bloomberg", 5), "the wall street journal": ("The Wall Street Journal", 5),
    "wsj": ("The Wall Street Journal", 5), "financial times": ("the Financial Times", 5),
    "cnbc": ("CNBC", 4), "barrons.com": ("Barron's", 4), "barron's": ("Barron's", 4),
    "marketwatch": ("MarketWatch", 3), "the federal reserve": ("the Federal Reserve", 5),
    "the new york times": ("The New York Times", 4), "axios": ("Axios", 3),
}

MARKET_WORDS = {
    3: ["fed ", "federal reserve", "powell", "interest rate", "rate cut", "rate hike", "inflation", "cpi",
        "pce", "jobs report", "payroll", "unemployment", "gdp", "recession", "tariff", "treasury",
        "bond yield", "yields"],
    2: ["stocks", "s&p", "dow", "nasdaq", "wall street", "earnings", "guidance", "outlook", "oil", "opec",
        "economy", "economic", "consumer", "retail sales", "housing", "manufacturing", "china", "trade",
        "merger", "acquisition", "deal", "bank", "layoffs", "ipo", "antitrust", "sec ", "dollar"],
    1: ["ai ", "chip", "semiconductor", "bitcoin", "crypto", "profit", "revenue", "forecast", "shares",
        "investors", "market"],
}

JUNK = ["opinion", "commentary", "column", "here's why", "here’s why", "here's what", "here’s what", "how to",
        "should you", "is it time", "buy now", "best stocks", "stocks to buy", "top stocks", "millionaire",
        "retire", "401(k)", " ira ", "social security", "mortgage rates today", "credit card", "savings account",
        "personal finance", " my ", " i ", " i'm ", "podcast", "video:", "watch:", "quiz", "newsletter",
        "dividend stock", "passive income", "jim cramer", "cramer", "motley", "if you invested", "would have",
        "better buy", "what's left", "what’s left", "deals on", "black friday deals", "gift", "?"]


def _clean(text: str) -> str:
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    return re.sub(r"\s+", " ", text).strip()


def _brief(summary: str, title: str, max_words=38) -> str:
    """One or two complete sentences from the outlet's own description."""
    s = _clean(summary)
    if not s or s.lower().rstrip(".") == title.lower().rstrip("."):
        return ""
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z“\"])", s)
    out = ""
    for sent in sentences:
        cand = f"{out} {sent}".strip()
        if len(cand.split()) > max_words and out:
            break
        out = cand
        if len(out.split()) >= 14:
            break
    words = out.split()
    if len(words) > max_words:  # one very long sentence: cut at a clause boundary
        cut = " ".join(words[:max_words])
        m = re.search(r"^(.*[,;:—])\s", cut)
        out = (m.group(1).rstrip(",;:—") if m and len(m.group(1).split()) >= 12 else cut)
    out = out.rstrip(" ,;:—")
    if out and out[-1] not in ".!?":
        out += "."
    return out if len(out.split()) >= 8 else ""


def _ts(s: str) -> datetime | None:
    if not s:
        return None
    try:
        return parsedate_to_datetime(s).astimezone(timezone.utc)
    except Exception:
        try:
            return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)
        except Exception:
            return None


def _rss(source: str, url: str) -> list[dict]:
    import requests
    try:
        r = requests.get(url, timeout=15, headers={"User-Agent": "Mozilla/5.0 (market-videos)"})
        r.raise_for_status()
        root = ET.fromstring(r.content)
    except Exception as e:
        log.warning("feed %s unavailable: %s", url, e)
        return []
    out = []
    for item in root.iter("item"):
        g = lambda tag: (item.findtext(tag) or "").strip()  # noqa: E731
        out.append({"title": _clean(g("title")), "summary": _clean(g("description")),
                    "publisher": source, "published": g("pubDate"), "link": g("link")})
    return out


def _yahoo(tickers) -> list[dict]:
    import yfinance as yf
    out = []
    for t in tickers:
        try:
            items = yf.Ticker(t).news or []
        except Exception:
            continue
        for it in items:
            c = it.get("content", it)
            prov = c.get("provider", {})
            pub = prov.get("displayName") if isinstance(prov, dict) else c.get("publisher")
            out.append({"title": _clean(c.get("title", "")), "summary": _clean(c.get("summary", "")),
                        "publisher": pub or "", "published": c.get("pubDate") or c.get("displayTime") or ""})
    return out


def _score(x: dict) -> float:
    t = f" {x['title'].lower()} {x['summary'].lower()} "
    s = x["weight"]
    for pts, words in MARKET_WORDS.items():
        s += pts * sum(1 for w in words if w in t)
    return s


def _similar(a: str, b: str) -> bool:
    wa = {w for w in re.findall(r"[a-z]{4,}", a.lower())}
    wb = {w for w in re.findall(r"[a-z]{4,}", b.lower())}
    return bool(wa and wb) and len(wa & wb) / min(len(wa), len(wb)) >= 0.5


def top_stories(news_tickers, hours=30, limit=6) -> list[dict]:
    raw = []
    for src, url in FEEDS:
        raw += _rss(src, url)
    raw += _yahoo(news_tickers)
    now = datetime.now(timezone.utc)
    picked = []
    for x in raw:
        rep = REPUTABLE.get((x["publisher"] or "").strip().lower())
        if not rep or not x["title"]:
            continue
        x["publisher"], x["weight"] = rep
        low = f" {x['title'].lower()} "
        if any(j in low for j in JUNK):
            continue
        ts = _ts(x.get("published", ""))
        if ts and now - ts > timedelta(hours=hours):
            continue
        x["brief"] = _brief(x["summary"], x["title"])
        if not x["brief"] or any(j in f" {x['brief'].lower()} " for j in ("opinion", "?")):
            continue
        x["score"] = _score(x)
        if x["score"] < x["weight"] + 2:      # needs some market relevance
            continue
        picked.append(x)
    picked.sort(key=lambda x: -x["score"])
    out = []
    for x in picked:
        if any(_similar(x["title"] + " " + x["brief"], y["title"] + " " + y["brief"]) for y in out):
            continue
        out.append({k: x[k] for k in ("title", "brief", "publisher", "published")})
        if len(out) >= limit:
            break
    log.info("news: %d raw items -> %d stories", len(raw), len(out))
    return out
