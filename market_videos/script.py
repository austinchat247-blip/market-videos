"""Turns market data into a narrated, segmented script using Claude.

Each segment = one slide + its narration. The slide `type` must be one the
renderer knows how to draw (see slides.py).
"""
from __future__ import annotations

import json
import logging
import os

from . import config

log = logging.getLogger(__name__)

SLIDE_TYPES = {
    "recap": ["title", "indices", "chart", "sectors", "movers", "macro", "headlines", "outro"],
    "premarket": ["title", "futures", "global", "macro", "movers", "headlines", "outro"],
}

SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "segments": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "slide": {"type": "string"},
                    "headline": {"type": "string"},
                    "narration": {"type": "string"},
                },
                "required": ["slide", "headline", "narration"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["title", "segments"],
    "additionalProperties": False,
}

SYSTEM = """You write scripts for short daily stock-market videos read aloud by a text-to-speech voice.

Style: a confident, plain-spoken financial news anchor. Concrete numbers, no hype, no filler.
Write for the ear: spell out symbols the way an anchor would say them ("the S and P 500",
"Nvidia", "the ten-year yield at four point two percent"). Round sensibly. Never use
markdown, bullet points, emojis, or abbreviations a voice would stumble on.
Only state facts present in the provided data; do not invent causes, quotes, or events.
When headlines suggest a reason for a move, attribute it ("according to reports").
End with a one-sentence reminder that this is not investment advice."""


def _word_target(kind: str) -> int:
    return int(config.TARGET_SECONDS[kind] / 60 * config.WORDS_PER_MINUTE)


def _prompt(data: dict) -> str:
    kind = data["kind"]
    words = _word_target(kind)
    what = ("an end-of-day market recap published at 5 PM Eastern"
            if kind == "recap" else
            "a pre-market briefing published at 8 AM Eastern, before the opening bell")
    return f"""Write {what} for {data['date']}.

Total narration must be about {words} words (it will be read at ~{config.WORDS_PER_MINUTE} wpm
to fill {config.TARGET_SECONDS[kind]} seconds). Distribute words sensibly across segments.

Use exactly these slides, in this order, one segment each: {SLIDE_TYPES[kind]}.
The "slide" field must be the slide name. "headline" is a short on-screen caption (max 8 words).
The title slide narration is a quick hook; the outro wraps up and gives the disclaimer.

Market data (JSON):
{json.dumps(data, default=str)}"""


def write_script(data: dict) -> dict:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        log.warning("ANTHROPIC_API_KEY not set - using template script")
        return template_script(data)

    import anthropic

    client = anthropic.Anthropic()
    target = _word_target(data["kind"])
    messages = [{"role": "user", "content": _prompt(data)}]
    script = None
    for attempt in range(3):
        with client.messages.stream(
            model=config.CLAUDE_MODEL,
            max_tokens=16000,
            system=SYSTEM,
            output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
            messages=messages,
        ) as stream:
            msg = stream.get_final_message()
        if msg.stop_reason == "refusal":
            log.error("Claude declined the request")
            break
        text = next(b.text for b in msg.content if b.type == "text")
        script = json.loads(text)
        words = sum(len(s["narration"].split()) for s in script["segments"])
        log.info("script attempt %d: %d words (target %d)", attempt + 1, words, target)
        if abs(words - target) <= target * 0.08:
            break
        # Ask for a revision so the video lands at the target length.
        messages += [
            {"role": "assistant", "content": msg.content},
            {"role": "user", "content": (
                f"That script is {words} words; it must be {target} words (within 5%) so the "
                f"video runs {config.TARGET_SECONDS[data['kind']]} seconds. "
                f"{'Expand with more detail from the data' if words < target else 'Tighten it'}, "
                "keeping the same slides and rules.")},
        ]
    if script is None:
        return template_script(data)
    valid = set(SLIDE_TYPES[data["kind"]])
    script["segments"] = [s for s in script["segments"] if s["slide"] in valid]
    return script


# ---------------------------------------------------------------- fallback

def _say_pct(p: float) -> str:
    if abs(p) < 0.005:
        return "flat"
    return f"{'up' if p >= 0 else 'down'} {abs(p):.1f} percent"


def _list(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + ", and " + items[-1] if items else ""


def _news_lines(data, n=4, with_summary=True) -> str:
    out = []
    for item in data.get("news", [])[:n]:
        src = f"{item['publisher']} reports: " if item.get("publisher") else ""
        summ = f" {item['summary']}" if with_summary and item.get("summary") else ""
        out.append(f"{src}{item['title'].rstrip('.')}.{summ}")
    return " ".join(out)


def template_script(data: dict) -> dict:
    """No-API fallback so a video is still produced (less polished, shorter)."""
    from datetime import date as _d
    d = _d.fromisoformat(data["date"]).strftime("%A, %B %-d")
    segs = []
    if data["kind"] == "recap":
        idx = {q["name"]: q for q in data["indices"]}
        sp = idx.get("S&P 500", {"pct": 0, "price": 0})
        segs.append(("title", "Here's how stocks finished",
                     f"Welcome to {config.BRAND}. This is your market recap for {d}. "
                     f"The S and P 500 finished the session {_say_pct(sp['pct'])}. Let's break down the day."))
        parts = [f"The {q['name']} closed at {q['price']:,.0f}, {_say_pct(q['pct'])}, a move of {abs(q['change']):,.0f} points."
                 for q in data["indices"] if q["name"] != "VIX"]
        vix = idx.get("VIX")
        if vix:
            parts.append(f"The VIX volatility index, Wall Street's fear gauge, ended at {vix['price']:.1f}, {_say_pct(vix['pct'])}.")
        segs.append(("indices", "Major indices", " ".join(parts)))
        pts = data.get("spx_intraday") or []
        if pts:
            hi = max(pts, key=lambda p: p["close"]); lo = min(pts, key=lambda p: p["close"])
            chart = (f"Here's the S and P 500 through the session. It opened near {pts[0]['close']:,.0f}, "
                     f"hit a high of {hi['close']:,.0f} around {hi['t']}, and a low of {lo['close']:,.0f} around {lo['t']}, "
                     f"before finishing near {pts[-1]['close']:,.0f}.")
        else:
            chart = "Here's a look at how the S and P 500 traded through the session."
        segs.append(("chart", "S&P 500 intraday", chart))
        sec = data["sectors"]
        up = [x for x in sec if x["pct"] >= 0]
        segs.append(("sectors", "Sector scorecard",
                     (f"Across the eleven S and P sectors, {len(up)} finished higher. "
                      f"Leading the way: {_list([f'{x['name']} {_say_pct(x['pct'])}' for x in sec[:3]])}. "
                      f"At the bottom: {_list([f'{x['name']} {_say_pct(x['pct'])}' for x in sec[-3:][::-1]])}.") if sec else
                     "Sector data was unavailable today."))
        g, l = data["gainers"], data["losers"]
        segs.append(("movers", "Biggest movers",
                     f"Among the biggest names, the top gainers were {_list([f'{x['ticker']}, {_say_pct(x['pct'])} to {x['price']:,.2f}' for x in g])}. "
                     f"On the downside, {_list([f'{x['ticker']}, {_say_pct(x['pct'])} to {x['price']:,.2f}' for x in l])}."))
    else:
        segs.append(("title", "What to know before the bell",
                     f"Good morning, and welcome to {config.BRAND}. Here's what you need to know before the opening bell on {d}."))
        segs.append(("futures", "Stock futures",
                     "Let's start with stock futures. " +
                     " ".join(f"{q['name']} are at {q['price']:,.0f}, {_say_pct(q['pct'])}." for q in data["futures"])))
        segs.append(("global", "Overseas markets",
                     "Overseas, " + " ".join(f"the {q['name']} {'closed' if q['ticker'] in ('^N225','^HSI','000001.SS') else 'is trading'} {_say_pct(q['pct'])} at {q['price']:,.0f}."
                                             for q in data["global"])))
        mv = data["movers"]
        txt = ("In pre-market trading among major stocks, " +
               _list([f"{x['ticker']} is {_say_pct(x['pct'])} at {x['price']:,.2f}" for x in mv]) + ".") if mv else               "Pre-market trading among the biggest names is fairly quiet so far."
        if data.get("earnings_today"):
            txt += f" On the earnings calendar today: {_list(data['earnings_today'])}."
        segs.append(("movers", "Pre-market movers", txt))
    segs.append(("macro", "Rates, dollar & commodities",
                 "In other markets, " + " ".join(
                     f"{q['name']} {'is at' if data['kind']=='premarket' else 'ended at'} {q['price']:,.2f}, {_say_pct(q['pct'])}."
                     for q in data["macro"])))
    # Fill the headlines segment with as much news as fits the time budget.
    used = sum(len(c.split()) for _, _, c in segs) + 40  # + outro
    budget = _word_target(data["kind"]) - used
    best = "It was a relatively quiet day for market-moving headlines."
    for n in range(1, 6):
        for with_summary in (False, True):
            cand = _news_lines(data, n, with_summary)
            if cand and len(best.split()) < len(cand.split()) + 3 <= budget:
                best = cand
    segs.append(("headlines", "Top headlines", "Now the headlines. " + best))
    segs.append(("outro", config.BRAND,
                 ("That's your recap. Join us tomorrow at eight A M Eastern for the pre-market briefing. "
                  if data["kind"] == "recap" else
                  "That's your morning briefing. We'll be back at five P M Eastern with the full market recap. ")
                 + "Thanks for watching. This video is for information only and is not investment advice."))
    order = SLIDE_TYPES[data["kind"]]
    segs.sort(key=lambda s: order.index(s[0]))
    return {"title": f"{'Market Recap' if data['kind']=='recap' else 'Pre-Market Briefing'} - {d}",
            "segments": [{"slide": a, "headline": b, "narration": c} for a, b, c in segs]}
