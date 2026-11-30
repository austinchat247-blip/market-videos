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
        "personal finance", " my ", " i ", " i'm ", " i’m ", " i've ", " i’ve ", " we're buying", "podcast", "video:", "watch:", "quiz", "newsletter",
        "dividend stock", "passive income", "jim cramer", "cramer", "motley", "if you invested", "would have",
        "better buy", "what's left", "what’s left", "deals on", "black friday deals", "gift", "?"]


def _clean(text: str) -> str:
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    text = re.sub(r"[\u200b-\u200f\u2060\ufeff]", "", text)   # invisible zero-width characters
    return re.sub(r"\s+", " ", text).strip()


DATELINE = re.compile(r"^(By [A-Z][\w.' -]+?(?:,? and [A-Z][\w.' -]+?)?\s+)?"
                      r"([A-Z][A-Za-z .,/]*?,?\s*)?[A-Z][a-z]{2}\.? \d{1,2} \((Reuters|AP|Bloomberg)\)\s*[-–—]\s*")
BAD_START = re.compile(r"^(But|And|However|Meanwhile|Still|Also|That|This|These|Those|It|Its|He|She|They|"
                       r"His|Her|Their|In (January|February|March|April|May|June|July|August|September|October|"
                       r"November|December)|[A-Z][a-z]+ (said|says|pointed|noted|told|added|warned|argued|wrote))\b")
US_WORDS = ["u.s.", "us ", "american", "wall street", "s&p", "dow", "nasdaq", "fed ", "federal reserve",
            "treasury", "treasuries", "dollar", "stocks", "washington", "trump", "white house", "jobs report"]
FOREIGN = ["india", "japan", "boj", "ueda", "rbi", "uk ", "britain", "europe", "ecb", "china", "germany",
           "australia", "canada", "korea", "brazil", "mexico"]


def _brief(summary: str, title: str, max_words=75) -> str:
    """Up to three complete sentences from the outlet's own text."""
    s = DATELINE.sub("", _clean(summary)).strip()
    s = re.sub(r"^[A-Z][A-Z .,'-]{2,40}\((AP|Reuters)\)\s*[—–-]\s*", "", s)   # "NEW YORK (AP) — "
    if not s or s.lower().rstrip(".") == title.lower().rstrip("."):
        return ""
    truncated = s[-1] not in ".!?\"”’'"
    if truncated:  # feed cut the text mid-sentence: keep only complete sentences
        if re.search(r"[.!?] ", s):
            s = s[:max(s.rfind(". "), s.rfind("! "), s.rfind("? ")) + 1]
        else:  # single cut-off sentence: end it at the last clause boundary
            cuts = [m.start() for m in re.finditer(r",\s| as | while | after | amid | but ", s)]
            cuts = [c for c in cuts if len(s[:c].split()) >= 12]
            if not cuts:
                return ""
            s = s[:cuts[-1]].rstrip(" ,") + "."
    if BAD_START.match(s) or s[0] in "\"“‘'":  # depends on context we don't have
        return ""
    toks = s.split()
    caps = sum(1 for t in toks if len(t) > 2 and t.isupper() and t.isalpha())
    if (sum(any(ch.isdigit() for ch in t) for t in toks) > len(toks) * 0.2 or (caps >= 5 and caps > len(toks) * 0.2)
            or re.search(r"open high low|settle chg|open int", s, re.I)):  # data tables, not news
        return ""
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z“\"])", s)
    out = ""
    for sent in sentences:
        cand = f"{out} {sent}".strip()
        if len(cand.split()) > max_words and out:
            break
        out = cand
        if len(out.split()) >= 50 or len(re.findall(r"[.!?](\s|$)", out)) >= 3:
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


def _headline(title: str) -> str:
    t = re.sub(r"\s*[-|–—]\s*(Reuters|AP|Bloomberg|CNBC|WSJ|MarketWatch|Barron's)\s*$", "", title.strip())
    return re.sub(r"\s*\((Reuters|AP)\)\s*$", "", t).strip()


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
            link = ((c.get("canonicalUrl") or {}).get("url") or (c.get("clickThroughUrl") or {}).get("url") or "")
            out.append({"title": _clean(c.get("title", "")), "summary": _clean(c.get("summary", "")),
                        "publisher": pub or "", "published": c.get("pubDate") or c.get("displayTime") or "",
                        "link": link})
    return out


def _score(x: dict, now: datetime) -> float:
    t = f" {x['title'].lower()} {x['brief'].lower()} "
    s = x["weight"]
    for pts, words in MARKET_WORDS.items():
        s += pts * sum(1 for w in words if w in t)
    us = sum(1 for w in US_WORDS if w in t)
    foreign = sum(1 for w in FOREIGN if w in t)
    s += 2 * min(us, 3)
    if foreign and not us:
        return -99      # overseas story with no U.S. angle
    ts = _ts(x.get("published", ""))
    if ts:
        s -= min(6, (now - ts).total_seconds() / 3600 / 4)   # fresher is better
    return s


def _similar(a: str, b: str) -> bool:
    wa = {w for w in re.findall(r"[a-z]{4,}", a.lower())}
    wb = {w for w in re.findall(r"[a-z]{4,}", b.lower())}
    return bool(wa and wb) and len(wa & wb) / min(len(wa), len(wb)) >= 0.5


_SKIP_PARA = re.compile(r"sign up|subscribe|reporting by|editing by|writing by|additional reporting|©|"
                        r"all rights reserved|click here|read more|related:|getty images|this story", re.I)


def _article_text(url: str, publisher: str) -> str:
    """Opening of the article: CNBC 'Key Points' bullets, else the first body paragraphs."""
    if not url:
        return ""
    import requests
    try:
        r = requests.get(url, timeout=12, headers={"User-Agent": "Mozilla/5.0 (market-videos)"})
        if r.status_code != 200:
            return ""
        page = r.text
    except Exception:
        return ""
    if "cnbc.com" in url:
        m = re.search(r'class="RenderKeyPoints[^"]*".*?</ul>', page, re.S)
        if m:
            pts = [_clean(li) for li in re.findall(r"<li[^>]*>(.*?)</li>", m.group(0), re.S)]
            pts = [p if p[-1:] in ".!?" else p + "." for p in pts if len(p.split()) >= 6]
            if pts:
                return " ".join(pts[:3])
    page = re.sub(r"<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", page, flags=re.S | re.I)
    m = re.search(r'<(article|div)[^>]+(?:class="[^"]*\b(?:body|caas-body|article-body)\b[^"]*"|data-testid="article-body")[^>]*>(.*)',
                  page, re.S)
    body = m.group(2) if m else page

    def prose(p):
        words = p.split()
        letters = sum(c.isalpha() or c.isspace() for c in p)
        common = sum(w.lower() in ("the", "a", "and", "of", "to", "in", "on", "for", "as", "said") for w in words)
        return (len(words) >= 15 and letters / max(1, len(p)) > 0.85 and common >= 3
                and not _SKIP_PARA.search(p))

    paras = [_clean(p) for p in re.findall(r"<p[^>]*>(.*?)</p>", body, re.S)]
    paras = [p for p in paras if prose(p)]
    return " ".join(paras[:3])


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
        m = re.match(r"^([A-Z][\w.'’-]+(?: [A-Z][\w.'’-]+){0,2}): ", x["title"])
        if m and m.group(1).lower() not in ("exclusive", "breaking", "update", "factbox", "explainer"):  # "Name Surname: ..." = interview/opinion
            continue
        ts = _ts(x.get("published", ""))
        if ts and now - ts > timedelta(hours=hours):
            continue
        x["brief"] = _brief(x["summary"], x["title"])
        if not x["brief"] or any(j in f" {x['brief'].lower()} " for j in ("opinion", "?")):
            continue
        x["score"] = _score(x, now)
        if x["score"] < 0:
            continue
        rel = sum(pts * sum(1 for w in words if w in f" {x['brief'].lower()} ") for pts, words in MARKET_WORDS.items())
        if rel < 2:      # the summary itself must be about markets/economy
            continue
        picked.append(x)
    picked.sort(key=lambda x: -x["score"])
    out = []
    for x in picked:
        if any(_similar(x["title"] + " " + x["brief"], y["title"] + " " + y["brief"]) for y in out):
            continue
        x["headline"] = _headline(x["title"])
        # Go deeper than the feed's one-liner when the article can be read
        longer = _brief(_article_text(x.get("link", ""), x["publisher"]), x["title"])
        if longer and len(longer.split()) > len(x["brief"].split()) + 8 and not BAD_START.match(longer):
            x["brief"] = longer
        out.append({k: x.get(k, "") for k in ("title", "headline", "brief", "publisher", "published", "link")})
        if len(out) >= limit:
            break
    log.info("news: %d raw items -> %d stories", len(raw), len(out))
    return out
