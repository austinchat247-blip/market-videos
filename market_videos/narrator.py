"""Free, rule-based script writer (no API key).

Turns the numbers into anchor-style narration: verbs scaled to the size of the
move, spoken company names, a one-line read on the day's tone, and phrasing
that rotates day to day so videos don't sound identical.
"""
from __future__ import annotations

import random
from datetime import date

from . import config

COMPANY = {
    "AAPL": "Apple", "MSFT": "Microsoft", "NVDA": "Nvidia", "AMZN": "Amazon", "GOOGL": "Alphabet",
    "META": "Meta", "TSLA": "Tesla", "AVGO": "Broadcom", "BRK-B": "Berkshire Hathaway",
    "JPM": "JPMorgan", "V": "Visa", "LLY": "Eli Lilly", "UNH": "UnitedHealth", "XOM": "Exxon Mobil",
    "MA": "Mastercard", "COST": "Costco", "HD": "Home Depot", "PG": "Procter and Gamble",
    "JNJ": "Johnson and Johnson", "NFLX": "Netflix", "AMD": "A M D", "CRM": "Salesforce",
    "ORCL": "Oracle", "ADBE": "Adobe", "WMT": "Walmart", "BAC": "Bank of America", "KO": "Coca-Cola",
    "PEP": "PepsiCo", "MRK": "Merck", "ABBV": "AbbVie", "CVX": "Chevron", "INTC": "Intel",
    "QCOM": "Qualcomm", "TXN": "Texas Instruments", "CSCO": "Cisco", "DIS": "Disney", "NKE": "Nike",
    "BA": "Boeing", "CAT": "Caterpillar", "GS": "Goldman Sachs", "MS": "Morgan Stanley",
    "PLTR": "Palantir", "UBER": "Uber", "SHOP": "Shopify", "COIN": "Coinbase", "MU": "Micron",
    "PYPL": "PayPal", "SBUX": "Starbucks", "T": "A T and T", "VZ": "Verizon", "DELL": "Dell",
}

SPOKEN = {
    "S&P 500": "the S and P 500", "Dow Jones": "the Dow", "Nasdaq": "the Nasdaq",
    "Russell 2000": "the small-cap Russell 2000", "S&P 500 Futures": "S and P 500 futures",
    "Nasdaq Futures": "Nasdaq futures", "Dow Futures": "Dow futures", "Russell Futures": "Russell futures",
    "Nikkei 225": "Japan's Nikkei", "Hang Seng": "Hong Kong's Hang Seng", "Shanghai": "the Shanghai Composite",
    "FTSE 100": "London's FTSE 100", "DAX": "Germany's DAX", "Euro Stoxx 50": "the Euro Stoxx 50",
    "Cons. Discretionary": "consumer discretionary", "Cons. Staples": "consumer staples",
    "Communication": "communication services", "Technology": "technology", "Financials": "financials",
    "Health Care": "health care", "Energy": "energy", "Industrials": "industrials", "Materials": "materials",
    "Utilities": "utilities", "Real Estate": "real estate",
}


def cap(t: str) -> str:
    return t[0].upper() + t[1:] if t else t


def updown(p: float) -> str:
    return "flat" if abs(p) < 0.05 else f"{'up' if p > 0 else 'down'} {pct(p)}"


def _sp(p: float) -> str:
    return f"{'+' if p >= 0 else ''}{p:.1f}%"


def name(x: dict) -> str:
    return COMPANY.get(x.get("ticker", ""), SPOKEN.get(x["name"], x["name"]))


def pct(p: float) -> str:
    a = abs(p)
    return f"{a:.1f} percent" if a >= 0.1 else f"{a:.2f} percent"


def num(v: float) -> str:
    if v >= 1000:
        return f"{v:,.0f}"
    return f"{v:,.2f}".rstrip("0").rstrip(".") if v < 100 else f"{v:,.1f}".rstrip("0").rstrip(".")


def lst(items: list[str]) -> str:
    items = [i for i in items if i]
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return f"{items[0]} and {items[1]}"
    return ", ".join(items[:-1]) + ", and " + items[-1]


EVENT_SPOKEN = {
    "Non-Farm Employment Change": "the monthly jobs report",
    "Unemployment Rate": "the unemployment rate",
    "CPI m/m": "the consumer price index", "Core CPI m/m": "core inflation",
    "PPI m/m": "producer prices", "Core PPI m/m": "core producer prices",
    "Core PCE Price Index m/m": "the core P C E inflation gauge",
    "Federal Funds Rate": "the Federal Reserve's interest-rate decision",
    "FOMC Statement": "the Fed's policy statement", "FOMC Press Conference": "the Fed chair's press conference",
    "FOMC Meeting Minutes": "minutes from the Fed's last meeting",
    "Retail Sales m/m": "retail sales", "Core Retail Sales m/m": "core retail sales",
    "Advance GDP q/q": "the first read on G D P", "Prelim GDP q/q": "revised G D P",
    "ISM Manufacturing PMI": "the I S M manufacturing survey", "ISM Services PMI": "the I S M services survey",
    "JOLTS Job Openings": "job openings data", "Unemployment Claims": "weekly jobless claims",
    "CB Consumer Confidence": "consumer confidence", "Prelim UoM Consumer Sentiment": "consumer sentiment",
}


EVENT_DISPLAY = {
    "Non-Farm Employment Change": "Jobs report", "Unemployment Rate": "Unemployment rate",
    "Core PCE Price Index m/m": "Core PCE inflation", "CPI m/m": "CPI inflation", "Core CPI m/m": "Core CPI",
    "Federal Funds Rate": "Fed rate decision", "FOMC Statement": "Fed statement",
    "FOMC Press Conference": "Fed press conference", "FOMC Meeting Minutes": "Fed minutes",
    "Unemployment Claims": "Jobless claims", "Advance GDP q/q": "GDP (first read)",
}


def show_event(title: str) -> str:
    return EVENT_DISPLAY.get(title, title.replace(" m/m", "").replace(" q/q", "").replace(" y/y", " (y/y)"))


def speak_event(title: str) -> str:
    if title in EVENT_SPOKEN:
        return EVENT_SPOKEN[title]
    t = (title.replace(" m/m", "").replace(" y/y", " year over year").replace(" q/q", "")
         .replace("Prelim ", "preliminary ").replace("Flash ", "early ").replace("PMI", "P M I")
         .replace("GDP", "G D P").replace("CPI", "C P I").replace("PPI", "P P I").replace("PCE", "P C E"))
    return t


def speak_value(v: str) -> str:
    return (v.replace("K", " thousand").replace("M", " million").replace("B", " billion")
            .replace("%", " percent").replace("-", "minus "))


class Narrator:
    def __init__(self, data: dict):
        self.data = data
        self.d = date.fromisoformat(data["date"])
        self.rng = random.Random(data["date"] + data["kind"])
        self._vcache = {}

    def pick(self, *opts):
        return self.rng.choice(opts)

    def verb(self, p: float, past=True, singular=False) -> str:
        """Verb scaled to the size of the move (same choice for the same move)."""
        key = (round(p, 2), past)
        if key not in self._vcache:
            self._vcache[key] = self._verb(p, past)
        v = self._vcache[key]
        if singular and v.startswith("are "):
            v = "is " + v[4:]
        return v

    def _verb(self, p: float, past=True) -> str:
        a = abs(p)
        if a < 0.05:
            return self.pick("finished flat", "ended little changed") if past else self.pick("are flat", "are little changed")
        if p > 0:
            tiers = [(0.3, ("edged up", "inched higher", "ticked up")),
                     (1.0, ("rose", "gained", "climbed", "advanced")),
                     (2.0, ("jumped", "rallied", "climbed")),
                     (99, ("surged", "soared", "rocketed"))]
        else:
            tiers = [(0.3, ("edged down", "dipped", "slipped")),
                     (1.0, ("fell", "declined", "slipped")),
                     (2.0, ("dropped", "slid", "sank")),
                     (99, ("tumbled", "plunged", "sank"))]
        for limit, words in tiers:
            if a < limit:
                v = self.pick(*words)
                break
        if past:
            return f"{v} {pct(p)}"
        present = {"edged up": "are edging up", "inched higher": "are inching higher", "ticked up": "are ticking up",
                   "rose": "are rising", "gained": "are gaining", "climbed": "are climbing", "advanced": "are advancing",
                   "jumped": "are jumping", "rallied": "are rallying", "surged": "are surging", "soared": "are soaring",
                   "rocketed": "are rocketing", "edged down": "are edging down", "dipped": "are dipping",
                   "slipped": "are slipping", "fell": "are falling", "declined": "are declining",
                   "lost ground": "are losing ground", "dropped": "are dropping", "slid": "are sliding",
                   "sank": "are sinking", "tumbled": "are tumbling", "plunged": "are plunging"}
        return f"{present[v]} {pct(p)}"

    def tone(self, rows: list[dict]) -> str:
        if not rows:
            return "a mixed session"
        avg = sum(r["pct"] for r in rows) / len(rows)
        ups = sum(r["pct"] > 0 for r in rows)
        if ups == len(rows) and avg > 1:
            return self.pick("a broad rally", "a strong day across the board", "a decisive move higher")
        if ups == len(rows):
            return self.pick("gains across the board", "a solid session for the bulls", "a day of steady gains")
        if ups == 0 and avg < -1:
            return self.pick("a broad sell-off", "a rough day across the board", "heavy selling")
        if ups == 0:
            return self.pick("losses across the board", "a down day for stocks", "a cautious, lower session")
        return self.pick("a mixed session", "a split market", "a choppy, mixed day")

    # ------------------------------------------------------------- macro

    def macro_sentence(self, q: dict, live: bool) -> str:
        n, p, v = q["name"], q["pct"], q["price"]
        if n == "10-Yr Yield":
            bp = round(q["change"] * 100) if abs(q["change"]) < 1 else round(q["change"] * 10)
            dir_ = "rose" if bp > 0 else "fell" if bp < 0 else "held steady"
            if live:
                dir_ = {"rose": "is up", "fell": "is down", "held steady": "is steady"}[dir_]
            mv = f" {abs(bp)} basis points" if bp else ""
            return f"The ten-year Treasury yield {dir_}{mv}, to {v:.2f} percent."
        if n == "Crude Oil":
            return f"Oil {self.verb(p, not live, singular=True)}, to {num(v)} dollars a barrel."
        if n == "Gold":
            return f"Gold {self.verb(p, not live, singular=True)}, to {num(v)} dollars an ounce."
        if n == "Bitcoin":
            return f"And Bitcoin {self.verb(p, not live, singular=True)}, to around {v:,.0f} dollars."
        if n == "US Dollar":
            return f"The U S dollar index {self.verb(p, not live, singular=True)}."
        return f"{n} {self.verb(p, not live, singular=True)}."

    # ------------------------------------------------------------- recap

    def recap(self) -> list[tuple[str, str, str]]:
        D = self.data
        day = self.d.strftime("%A, %B %-d")
        idx = {q["name"]: q for q in D["indices"]}
        main = [q for q in D["indices"] if q["name"] != "VIX"]
        sp = idx.get("S&P 500", main[0] if main else {"pct": 0, "price": 0})
        tone = self.tone(main)
        segs = []

        hook = self.pick(
            f"It was {tone} on Wall Street. The S and P 500 {self.verb(sp['pct'])}.",
            f"Stocks closed out {day} with {tone}, as the S and P 500 {self.verb(sp['pct'])}.",
            f"{tone[0].upper() + tone[1:]} for stocks today. The S and P 500 {self.verb(sp['pct'])}.",
        )
        segs.append(("title", self.pick("Here's how stocks finished", "Your closing bell recap", "How the market closed"),
                     f"Welcome to {config.BRAND}. I'm here with your market recap for {day}. {hook} "
                     f"{self.pick("Here's what moved markets.", "Let's get into the details.", "Here's the full picture.")}"))

        parts = []
        leads = ["", "", self.pick("Meanwhile, ", "Elsewhere, "), self.pick("And ", "Finally, ")]
        for i, q in enumerate(main):
            lead = leads[i] if i < len(leads) else ""
            nm = name(q) if lead else cap(name(q))
            parts.append(f"{lead}{nm} {self.verb(q['pct'])}, closing at {num(q['price'])}"
                         f", a move of {abs(q['change']):,.0f} points.")
        best = max(main, key=lambda r: r["pct"]) if main else None
        if best and len(main) > 1:
            parts.append(f"{cap(name(best))} was the standout of the major averages.")
        vix = idx.get("VIX")
        if vix:
            mood = "fear eased" if vix["pct"] < 0 else "nerves picked up"
            parts.append(f"The VIX, Wall Street's fear gauge, {self.verb(vix['pct'])} to {vix['price']:.1f}, a sign {mood}.")
        segs.append(("indices", "The major averages", " ".join(parts)))

        pts = D.get("spx_intraday") or []
        if len(pts) > 3:
            hi = max(pts, key=lambda p: p["close"])
            lo = min(pts, key=lambda p: p["close"])
            first, last = pts[0]["close"], sp.get("price") or pts[-1]["close"]
            if hi["t"] < lo["t"]:
                shape = (f"it peaked early, near {num(hi['close'])} around {self._clock(hi['t'])}, "
                         f"then faded to a low of {num(lo['close'])} around {self._clock(lo['t'])}")
            else:
                shape = (f"it hit its low of {num(lo['close'])} around {self._clock(lo['t'])}, "
                         f"then climbed to a high of {num(hi['close'])} around {self._clock(hi['t'])}")
            close_vs = "near the highs" if last >= hi["close"] - (hi["close"] - lo["close"]) * 0.2 else \
                       "near the lows" if last <= lo["close"] + (hi["close"] - lo["close"]) * 0.2 else "in the middle of its range"
            chart = (f"Here's how the S and P 500 traded. After opening around {num(first)}, {shape}. "
                     f"It finished {close_vs}, at {num(last)}, a trading range of about "
                     f"{hi['close'] - lo['close']:,.0f} points.")
        else:
            chart = "Here's a look at how the S and P 500 traded through the session."
        segs.append(("chart", "S&P 500 intraday", chart))

        sec = D.get("sectors") or []
        if sec:
            up = sum(x["pct"] > 0 for x in sec)
            breadth = (f"All eleven sectors finished higher." if up == len(sec) else
                       f"All eleven sectors finished lower." if up == 0 else
                       f"{up} of the eleven sectors finished higher.")
            segs.append(("sectors", "Sector scorecard",
                         f"{breadth} {cap(name(sec[0]))} led the way, {updown(sec[0]['pct'])}, "
                         f"followed by {lst([f'{name(x)}, {updown(x['pct'])}' for x in sec[1:3]])}. "
                         f"At the bottom of the board, {name(sec[-1])} {self.verb(sec[-1]['pct'])}, "
                         f"with {lst([name(x) for x in sec[-3:-1][::-1]])} also "
                         f"{'lagging' if sec[-1]['pct'] < 0 or up < len(sec) else 'trailing the pack'}."))
        else:
            segs.append(("sectors", "Sector scorecard", "Sector data was unavailable today."))

        g, l = D.get("gainers") or [], D.get("losers") or []
        txt = ""
        if g:
            txt += (f"Among the biggest stocks, {name(g[0])} led the pack, {updown(g[0]['pct'])} at {num(g[0]['price'])} dollars a share. "
                    f"{cap(lst([f'{name(x)} {self.verb(x['pct'])}' for x in g[1:4]]))}. ")
        if l:
            txt += (f"On the losing side, {name(l[0])} {self.verb(l[0]['pct'])}, to {num(l[0]['price'])} dollars, "
                    f"while {lst([f'{name(x)} {self.verb(x['pct'])}' for x in l[1:4]])}.")
        segs.append(("movers", "Biggest movers", txt or "Large-cap movers were quiet today."))

        segs.append(("macro", "Rates, dollar & commodities",
                     self.pick("Turning to other markets. ", "In the bond and commodity markets. ", "Outside of stocks. ") +
                     " ".join(self.macro_sentence(q, live=False) for q in D.get("macro", []))))
        return segs

    # ------------------------------------------------------------- premarket

    def premarket(self) -> list[tuple[str, str, str]]:
        D = self.data
        day = self.d.strftime("%A, %B %-d")
        fut = D.get("futures") or []
        es = next((q for q in fut if q["ticker"] == "ES=F"), fut[0] if fut else None)
        segs = []
        if es:
            lean = ("Stock futures are pointing higher" if es["pct"] > 0.15 else
                    "Stock futures are pointing lower" if es["pct"] < -0.15 else
                    "Stock futures are little changed")
        else:
            lean = "Here's the setup"
        segs.append(("title", self.pick("What to know before the bell", "Your morning market briefing", "Before the opening bell"),
                     f"Good morning, and welcome to {config.BRAND}. It's {day}. {lean} ahead of the opening bell. "
                     f"{self.pick("Here's everything you need to know.", "Let's get you ready for the trading day.", "Here's your briefing.")}"))

        parts = [f"{cap(name(q))} {self.verb(q['pct'], past=False)}, at {num(q['price'])}." for q in fut]
        pc = {q["name"]: q for q in D.get("prior_close", [])}
        if "S&P 500" in pc:
            p = pc["S&P 500"]
            parts.append(f"That follows the previous session, when the S and P 500 {self.verb(p['pct'])} to close at {num(p['price'])}.")
        pts = D.get("es_overnight") or []
        if len(pts) > 3:
            hi = max(p["close"] for p in pts)
            lo = min(p["close"] for p in pts)
            parts.append(f"Overnight, S and P futures traded in a range of about {hi - lo:,.0f} points.")
        segs.append(("futures", "Stock futures", "Let's start with futures. " + " ".join(parts)))

        glob = D.get("global") or []
        asia = [q for q in glob if q["ticker"] in ("^N225", "^HSI", "000001.SS")]
        eur = [q for q in glob if q not in asia]
        txt = ""
        if asia:
            txt += "In Asia overnight, " + lst([f"{name(q)} {self.verb(q['pct'])}" for q in asia]) + ". "
        if eur:
            txt += "In Europe, where trading is underway, " + lst([f"{name(q)} is {self._live(q['pct'])}" for q in eur]) + "."
        segs.append(("global", "Global markets", txt or "Overseas data was unavailable this morning."))

        segs.append(("macro", "Rates, dollar & commodities",
                     self.pick("Checking other markets this morning. ", "In bonds and commodities. ", "Outside of stocks. ") +
                     " ".join(self.macro_sentence(q, live=True) for q in D.get("macro", []))))

        mv = D.get("movers") or []
        txt = ""
        if mv:
            txt = ("Now the stocks on the move before the bell. " +
                   " ".join(f"{name(x)} is {self._live(x['pct'])} in pre-market trading, at {num(x['price'])} dollars."
                            for x in mv[:5]))
        else:
            txt = "Pre-market trading among the biggest names is fairly quiet so far this morning."
        if D.get("earnings_today"):
            txt += f" On the earnings calendar today, keep an eye on {lst([COMPANY.get(t, t) for t in D['earnings_today']])}."
        segs.append(("movers", "Pre-market movers", txt))
        return segs

    # ------------------------------------------------------------- drivers

    def _ev(self, e: dict, live: bool) -> str:
        t = speak_event(e["title"])
        if live and e.get("forecast"):
            return f"{t} at {self._clock(e['time'])}, where economists expect {speak_value(e['forecast'])}"
        if live:
            return f"{t} at {self._clock(e['time'])}"
        return t

    def _stock_news_cards(self, rows: list[dict], live: bool, k=2) -> list[dict]:
        cards = []
        for r in sorted(rows, key=lambda r: abs(r["pct"]), reverse=True):
            news = r.get("news") or []
            if abs(r["pct"]) < 2 or not news:
                continue
            nm = COMPANY.get(r["ticker"], r["ticker"])
            title = news[0]["title"].rstrip(".")
            move = self._live(r["pct"]) if live else self.verb(r["pct"])
            cards.append({
                "label": f"{r['ticker']}  {'+' if r['pct'] >= 0 else ''}{r['pct']:.1f}%",
                "line": title,
                "sub": news[0].get("publisher") or "",
                "say": (f"{nm} is {move} before the bell. The top headline on the stock: {title}."
                        if live else f"{nm} {move}. The top headline on the stock: {title}."),
                "tone": r["pct"]})
            if len(cards) >= k:
                break
        return cards

    def _macro_cards(self, live: bool) -> list[dict]:
        D = self.data
        m = {q["name"]: q for q in D.get("macro", [])}
        sec = {q["name"]: q["pct"] for q in D.get("sectors", [])}
        med = sorted(sec.values())[len(sec) // 2] if sec else 0
        cards = []
        y = m.get("10-Yr Yield")
        if y:
            bp = round(y["change"] * 100) if abs(y["change"]) < 1 else round(y["change"] * 10)
            if abs(bp) >= 5:
                rs = [sec[n] for n in ("Real Estate", "Utilities") if n in sec]
                avg = sum(rs) / len(rs) if rs else None
                word = "jumped" if bp >= 10 else "rose" if bp > 0 else "dropped" if bp <= -10 else "fell"
                if live:
                    word = {"jumped": "are up sharply", "rose": "are higher", "dropped": "are down sharply",
                            "fell": "are lower"}[word]
                    say = f"Treasury yields {word} this morning, with the ten-year at {y['price']:.2f} percent, {abs(bp)} basis points {'higher' if bp > 0 else 'lower'}."
                elif avg is not None and bp > 0 and avg < med:
                    say = f"Treasury yields {word} {abs(bp)} basis points, to {y['price']:.2f} percent, and rate-sensitive real estate and utilities lagged."
                elif avg is not None and bp < 0 and avg > med:
                    say = f"Treasury yields {word} {abs(bp)} basis points, to {y['price']:.2f} percent, giving a lift to rate-sensitive real estate and utilities."
                else:
                    say = f"Treasury yields {word} {abs(bp)} basis points, with the ten-year ending at {y['price']:.2f} percent."
                cards.append({"label": "BOND YIELDS",
                              "line": f"10-yr yield {'+' if bp > 0 else '-'}{abs(bp)} bp to {y['price']:.2f}%",
                              "sub": "", "say": say, "tone": -bp, "w": abs(bp) / 5})
        o = m.get("Crude Oil")
        if o and abs(o["pct"]) >= 2:
            e = sec.get("Energy")
            follow = ""
            if e is not None and not live:
                follow = (" Energy stocks followed." if (e > 0) == (o["pct"] > 0) else
                          " Energy stocks moved the other way.")
            cards.append({"label": "OIL", "line": f"Crude {'+' if o['pct'] > 0 else ''}{o['pct']:.1f}% to ${o['price']:.2f}",
                          "sub": "", "say": f"Oil {self.verb(o['pct'], not live, singular=True)}, to {num(o['price'])} dollars a barrel.{follow}",
                          "tone": o["pct"], "w": abs(o["pct"]) / 2})
        return cards

    def driver_cards(self) -> list[dict]:
        """Up to four concrete, data-backed drivers for the day."""
        D, live = self.data, self.data["kind"] == "premarket"
        cards = []
        cal = D.get("calendar") or []
        high = [e for e in cal if e["impact"] == "High"] or cal[:2]
        if high:
            evs = [self._ev(e, live) for e in high[:3]]
            cards.append({"label": "ECONOMIC DATA" + (" TODAY" if live else ""),
                          "line": ",  ".join(show_event(e["title"]) for e in high[:3]),
                          "sub": ("   |   ".join(f"{show_event(e['title'])} at {self._clock(e['time']).replace(' M', 'M').replace('A M','AM')}"
                                                 + (f", forecast {e['forecast']}" if e.get('forecast') else "")
                                                 for e in high[:2]) if live else ""),
                          "say": (f"On the economic calendar today: " + ". Also, ".join(evs) + ". That could set the tone for trading."
                                  if live else f"Investors were digesting fresh economic data today, including {lst(evs)}."),
                          "tone": 0, "w": 9})
        if live:
            glob = D.get("global") or []
            if glob:
                avg = sum(q["pct"] for q in glob) / len(glob)
                if abs(avg) >= 0.75:
                    best = max(glob, key=lambda q: abs(q["pct"]))
                    cards.append({"label": "GLOBAL MARKETS",
                                  "line": f"Overseas markets {'higher' if avg > 0 else 'lower'}; {best['name']} {'+' if best['pct'] > 0 else ''}{best['pct']:.1f}%",
                                  "sub": "", "tone": avg, "w": abs(avg) * 2,
                                  "say": f"Global markets are setting a {'positive' if avg > 0 else 'negative'} tone, led by {name(best)}, which {self.verb(best['pct'])}."})
        else:
            sec = D.get("sectors") or []
            idx = {q["name"]: q for q in D.get("indices", [])}
            sp = idx.get("S&P 500", {"pct": 0})["pct"]
            if sec:
                top, bot = sec[0], sec[-1]
                lead_stocks = [g for g in D.get("gainers", []) if config.STOCK_SECTOR.get(g["ticker"]) == top["name"]][:2]
                lag_stocks = [g for g in D.get("losers", []) if config.STOCK_SECTOR.get(g["ticker"]) == bot["name"]][:2]
                if top["pct"] - sp >= 0.4 or sp >= 0:
                    extra = f", powered by {lst([COMPANY.get(g['ticker'], g['ticker']) for g in lead_stocks])}" if lead_stocks else ""
                    cards.append({"label": "SECTOR LEADERSHIP",
                                  "line": f"{top['name']} led ({_sp(top['pct'])}); {bot['name']} lagged ({_sp(bot['pct'])})",
                                  "sub": "", "tone": top["pct"], "w": abs(top["pct"] - bot["pct"]),
                                  "say": f"{cap(name(top))} stocks led the market{extra}, while {name(bot)} lagged"
                                         + (f", dragged by {lst([COMPANY.get(g['ticker'], g['ticker']) for g in lag_stocks])}." if lag_stocks else ".")})
            vix = idx.get("VIX")
            if vix and abs(vix["pct"]) >= 8:
                cards.append({"label": "VOLATILITY", "line": f"VIX {_sp(vix['pct'])} to {vix['price']:.1f}",
                              "sub": "", "tone": -vix["pct"], "w": abs(vix["pct"]) / 8,
                              "say": f"Volatility {'eased' if vix['pct'] < 0 else 'spiked'}, with the VIX {self.verb(vix['pct'])}, "
                                     f"a sign investors were {'more comfortable taking risk' if vix['pct'] < 0 else 'reaching for protection'}."})
        cards += self._macro_cards(live)
        movers = D.get("movers") if live else (D.get("gainers", []) + D.get("losers", []))
        stock_cards = self._stock_news_cards(movers or [], live)
        # rank: economic data first, then strongest signals, keep room for stock stories
        fixed = [c for c in cards if c["label"].startswith("ECONOMIC")]
        rest = sorted([c for c in cards if not c["label"].startswith("ECONOMIC")], key=lambda c: -c.get("w", 1))
        out = fixed + rest[: max(1, 4 - len(fixed) - min(2, len(stock_cards)))]
        out += stock_cards[: 4 - len(out)]
        if live and D.get("earnings_today") and len(out) < 4:
            e = D["earnings_today"]
            out.append({"label": "EARNINGS", "line": "Reporting today: " + ", ".join(e[:6]), "sub": "", "tone": 0,
                        "say": f"Earnings are also in focus, with {lst([COMPANY.get(t, t) for t in e[:4]])} reporting."})
        if not out:
            out.append({"label": "QUIET TAPE", "line": "No single dominant driver", "sub": "", "tone": 0,
                        "say": "There was no single dominant driver today; moves were spread across stocks and sectors."})
        return out[:4]

    def drivers_segment(self) -> tuple[str, str, str]:
        cards = self.driver_cards()
        intro = self.pick("So what's moving markets? ", "Here's what's driving the action. ", "What's behind the moves? ") \
            if self.data["kind"] == "premarket" else \
            self.pick("So what drove the market today? ", "Here's what moved stocks today. ", "What was behind today's moves? ")
        return ("drivers", "What's driving the market", intro + " ".join(c["say"] for c in cards))

    def _live(self, p: float) -> str:
        v = self.verb(p, past=False)
        return v[4:] if v.startswith("are ") else v  # "are rising 1 percent" -> "rising 1 percent"

    @staticmethod
    def _clock(t: str) -> str:
        h, m = map(int, t.split(":"))
        ap = "A M" if h < 12 else "P M"
        h12 = h % 12 or 12
        return f"{h12}:{m:02d} {ap}" if m else f"{h12} {ap}"
