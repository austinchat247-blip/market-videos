"""The world's largest companies by market value, with their latest daily move.

Uses Yahoo Finance's equity screener region by region (so new listings such as
recent IPOs are picked up automatically), converts market caps to U.S. dollars,
removes duplicate listings of the same company, and keeps the top N.
"""
from __future__ import annotations

import logging
import re
import time

log = logging.getLogger(__name__)

# Markets searched, with the currency their market caps are reported in
REGIONS = {
    "us": "USD", "ca": "CAD", "br": "BRL",     # (Mexico skipped: its exchange re-lists foreign shares)
    "gb": "GBP", "fr": "EUR", "de": "EUR", "nl": "EUR", "ch": "CHF", "es": "EUR", "it": "EUR",
    "ie": "EUR", "be": "EUR", "dk": "DKK", "se": "SEK", "no": "NOK", "fi": "EUR",
    "jp": "JPY", "cn": "CNY", "hk": "HKD", "tw": "TWD", "kr": "KRW", "in": "INR", "sg": "SGD",
    "au": "AUD", "sa": "SAR", "ae": "AED", "id": "IDR", "za": "ZAR",
}
# Main exchanges only, where a region's screener results are crowded by re-listed foreign shares
PRIMARY_EXCHANGES = {"us": ["NMS", "NYQ", "NGM", "NCM", "ASE"], "gb": ["LSE"], "de": ["GER"]}
MIN_CAP_USD = 25e9          # gather everything above this, then keep the top N
MAX_CAP_USD = 7e12          # anything above this is a data error

# Secondary venues that re-list foreign shares (often with wrong market caps / thin trading)
SECONDARY_EXCHANGES = {"PNK", "OQB", "OQX", "OEM", "OTC", "FRA", "STU", "BER", "MUN", "DUS", "HAM", "HAN",
                       "IOB", "CXE", "NEO", "DXE", "AQS", "TLO", "VIE"}
SECONDARY_SUFFIX = re.compile(r"\.(F|SG|BE|MU|DU|HM|HA|IL|XC|NE|VI)$")
BDR = re.compile(r"\d{2}\.SA$")       # Brazilian depositary receipts, e.g. AAPL34.SA
FRIENDLY = {"space exploration technologies": "SpaceX", "taiwan semiconductor manufacturing": "TSMC",
            "alphabet": "Alphabet", "meta platforms": "Meta", "berkshire hathaway": "Berkshire Hathaway",
            "saudi arabian oil": "Saudi Aramco", "the progressive": "Progressive",
            "the tjx companies": "TJX", "the home depot": "Home Depot", "the coca-cola": "Coca-Cola",
            "the walt disney": "Disney", "the goldman sachs group": "Goldman Sachs",
            "advanced micro devices": "AMD", "samsung electro-mechanics": "Samsung Electro-Mech",
            "international business machines": "IBM", "exxonmobil": "ExxonMobil", "exxon mobil": "ExxonMobil"}
_STOP = {"inc", "corp", "corporation", "co", "company", "ltd", "limited", "plc", "pbc", "ag", "se", "sa", "nv",
         "class", "adr", "ads", "gdr", "drn", "cdr", "the", "and", "of", "&", "group", "holdings", "holding"}

CURRENCY_SIGN = {"USD": "$", "EUR": "€", "GBP": "£", "GBp": "£", "JPY": "¥", "CNY": "¥", "HKD": "HK$",
                 "INR": "₹", "KRW": "₩", "TWD": "NT$", "CAD": "C$", "AUD": "A$", "CHF": "CHF ",
                 "BRL": "R$", "SGD": "S$", "DKK": "kr ", "SEK": "kr ", "NOK": "kr ", "SAR": "SAR ",
                 "AED": "AED ", "MXN": "MX$", "IDR": "Rp ", "ZAR": "R "}

_SUFFIX = re.compile(r"[,.]?\s+(inc|incorporated|corp|corporation|co|company|ltd|limited|plc|pbc|ag|se|sa|s\.a|nv|n\.v"
                     r"|spa|s\.p\.a|ab|asa|a/s|oyj|kk|k\.k|bhd|tbk|holdings? (?:inc|ltd|co)|class [abc]"
                     r"|adr|ads|\(the\)|group (?:inc|ltd))\.?$", re.I)


def _fx_to_usd(currencies: set[str]) -> dict[str, float]:
    import yfinance as yf
    rates = {"USD": 1.0}
    need = sorted(c for c in currencies if c and c not in ("USD", "GBp", "ZAc", "ILA"))
    if need:
        pairs = [f"{c}USD=X" for c in need]
        try:
            df = yf.download(pairs, period="5d", interval="1d", progress=False, group_by="ticker",
                             auto_adjust=False, threads=True)
            for c, p in zip(need, pairs):
                try:
                    s = (df[p]["Close"] if len(pairs) > 1 else df["Close"]).dropna()
                    if len(s):
                        rates[c] = float(s.iloc[-1])
                except Exception:
                    pass
        except Exception as e:
            log.warning("FX download failed: %s", e)
    if "GBP" in rates:
        rates["GBp"] = rates["GBP"] / 100     # London quotes in pence
    if "ZAR" in rates:
        rates["ZAc"] = rates["ZAR"] / 100
    return rates


def _screen_region(region: str, min_cap_local: float) -> list[dict]:
    import yfinance as yf
    from yfinance import EquityQuery
    parts = [EquityQuery("eq", ["region", region]), EquityQuery("gt", ["intradaymarketcap", min_cap_local])]
    if region in PRIMARY_EXCHANGES:
        parts.append(EquityQuery("is-in", ["exchange", *PRIMARY_EXCHANGES[region]]))
    q = EquityQuery("and", parts)
    out, offset = [], 0
    while True:
        for attempt in range(3):
            try:
                res = yf.screen(q, offset=offset, size=250, sortField="intradaymarketcap", sortAsc=False)
                break
            except Exception as e:
                if attempt == 2:
                    log.warning("screen %s failed: %s", region, e)
                    return out
                time.sleep(3 * (attempt + 1))
        quotes = (res or {}).get("quotes", [])
        out += [dict(q, _region=region) for q in quotes]
        if len(quotes) < 250 or offset >= 750:
            return out
        offset += 250


def display_name(q: dict, max_len: int = 26) -> str:
    n = (q.get("longName") or q.get("shortName") or q.get("symbol") or "").strip()
    n = re.split(r"\s+[-–—]\s+", n)[0]
    for _ in range(3):
        n = _SUFFIX.sub("", n).strip(" ,.")
    low = n.lower()
    for k, v in FRIENDLY.items():
        if low.startswith(k):
            return v
    if len(n) > max_len:  # trim at a word boundary: "Taiwan Semiconductor Manufacturing" -> "Taiwan Semiconductor"
        words, out = n.split(), ""
        for w in words:
            if len(f"{out} {w}".strip()) > max_len:
                break
            out = f"{out} {w}".strip()
        n = out or n[:max_len]
    n = re.sub(r"(\s+(and|&|of|the|-))+$", "", n, flags=re.I).strip(" ,")
    return n


def _key(name: str) -> str:
    """Company identity across listings: first two meaningful words."""
    toks = [t for t in re.findall(r"[a-z0-9]+", name.lower()) if t not in _STOP and len(t) > 1]
    return " ".join(toks[:2]) or name.lower()


def world_top(n: int = 500) -> list[dict]:
    """Top-n companies worldwide by U.S.-dollar market cap, one row per company."""
    # Rough local-currency thresholds first (one FX download), exact USD conversion after.
    rates = _fx_to_usd(set(REGIONS.values()))
    raw = []
    for region, cur in REGIONS.items():
        rate = rates.get(cur)
        if not rate:
            continue
        found = _screen_region(region, MIN_CAP_USD / rate * 0.8)
        log.info("universe: %s -> %d companies", region, len(found))
        raw += found
    rates.update(_fx_to_usd({q.get("currency", "") for q in raw} - set(rates)))

    best: dict[str, dict] = {}
    for q in raw:
        sym, exch = q.get("symbol", ""), q.get("exchange", "")
        if exch in SECONDARY_EXCHANGES or SECONDARY_SUFFIX.search(sym) or BDR.search(sym):
            continue
        cur, cap = q.get("currency", ""), q.get("marketCap")
        home = REGIONS.get(q.get("_region", "us"), "USD")
        if q.get("_region", "us") != "us" and cur not in (home, {"GBP": "GBp", "ZAR": "ZAc"}.get(home)):
            continue        # e.g. a USD receipt traded in London: use the home listing instead
        rate, pct, price = rates.get(cur), q.get("regularMarketChangePercent"), q.get("regularMarketPrice")
        if not (cap and rate and pct is not None and price) or cap * rate > MAX_CAP_USD:
            continue
        name = display_name({**q, "longName": q.get("longName") or q.get("shortName")})
        row = {
            "ticker": q["symbol"], "name": name, "price": round(float(price), 2),
            "pct": round(float(pct), 2), "currency": cur,
            "cap_usd": cap * rate, "exchange": q.get("fullExchangeName") or q.get("exchange", ""),
            "dollar_volume": (q.get("regularMarketVolume") or 0) * price * rate,
            "time": q.get("regularMarketTime"), "us_listed": cur == "USD" and "." not in q["symbol"],
            "pre_pct": q.get("preMarketChangePercent"),
        }
        k = _key(name)
        # Same company listed twice (e.g. ADR + home market): keep the most-traded listing
        if k not in best or row["dollar_volume"] > best[k]["dollar_volume"]:
            best[k] = row
    rows = sorted(best.values(), key=lambda r: -r["cap_usd"])[:n]
    log.info("universe: %d raw listings -> top %d companies (smallest $%.0fB)",
             len(raw), len(rows), (rows[-1]["cap_usd"] / 1e9) if rows else 0)
    return rows


def fresh(rows: list[dict], max_age_hours: float = 30) -> list[dict]:
    """Drop listings whose last trade is stale (e.g. market closed for a holiday)."""
    now = time.time()
    return [r for r in rows if not r.get("time") or now - float(r["time"]) <= max_age_hours * 3600]


def price_text(r: dict) -> str:
    cur = r.get("currency", "USD")
    p = r["price"] / 100 if cur in ("GBp", "ZAc") else r["price"]
    sign = CURRENCY_SIGN.get(cur, "")
    return f"{sign}{p:,.0f}" if p >= 10000 else f"{sign}{p:,.2f}"
