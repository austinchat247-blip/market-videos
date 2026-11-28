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
    with client.messages.stream(
        model=config.CLAUDE_MODEL,
        max_tokens=16000,
        system=SYSTEM,
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": _prompt(data)}],
    ) as stream:
        msg = stream.get_final_message()

    if msg.stop_reason == "refusal":
        log.error("Claude declined the request; falling back to template")
        return template_script(data)
    text = next(b.text for b in msg.content if b.type == "text")
    script = json.loads(text)
    valid = set(SLIDE_TYPES[data["kind"]])
    script["segments"] = [s for s in script["segments"] if s["slide"] in valid]
    return script


# ---------------------------------------------------------------- fallback

def _say_pct(p: float) -> str:
    return f"{'up' if p >= 0 else 'down'} {abs(p):.1f} percent"


def template_script(data: dict) -> dict:
    """No-API fallback so a video is still produced."""
    d = data["date"]
    segs = []
    if data["kind"] == "recap":
        idx = {q["name"]: q for q in data["indices"]}
        sp = idx.get("S&P 500", {"pct": 0})
        segs.append(("title", f"Market Recap {d}",
                     f"Here's your market recap for {d}. The S and P 500 finished {_say_pct(sp['pct'])}."))
        segs.append(("indices", "Major indices",
                     " ".join(f"The {q['name']} closed at {q['price']:,.0f}, {_say_pct(q['pct'])}."
                              for q in data["indices"] if q["name"] != "VIX")))
        segs.append(("chart", "S&P 500 intraday", "Here's how the S and P 500 traded through the session."))
        s = data["sectors"]
        segs.append(("sectors", "Sector scorecard",
                     f"{s[0]['name']} led the sectors, {_say_pct(s[0]['pct'])}, while {s[-1]['name']} lagged, {_say_pct(s[-1]['pct'])}." if s else ""))
        g, l = data["gainers"], data["losers"]
        segs.append(("movers", "Biggest movers",
                     "Top gainers: " + ", ".join(f"{x['ticker']} {_say_pct(x['pct'])}" for x in g[:3]) +
                     ". Biggest decliners: " + ", ".join(f"{x['ticker']} {_say_pct(x['pct'])}" for x in l[:3]) + "."))
    else:
        segs.append(("title", f"Pre-Market Briefing {d}", f"Good morning. Here's what to know before the bell on {d}."))
        segs.append(("futures", "Stock futures",
                     " ".join(f"{q['name']} are {_say_pct(q['pct'])}." for q in data["futures"])))
        segs.append(("global", "Overseas markets",
                     " ".join(f"The {q['name']} is {_say_pct(q['pct'])}." for q in data["global"])))
        segs.append(("movers", "Pre-market movers",
                     "In pre-market trading: " + ", ".join(f"{x['ticker']} {_say_pct(x['pct'])}" for x in data["movers"][:4]) + "."))
    segs.append(("macro", "Rates, dollar & commodities",
                 " ".join(f"{q['name']} {_say_pct(q['pct'])}." for q in data["macro"])))
    segs.append(("headlines", "Headlines",
                 " ".join(n["title"] + "." for n in data["news"][:3]) or "That's the news flow today."))
    segs.append(("outro", config.BRAND,
                 "That's the wrap. Thanks for watching. This is not investment advice."))
    order = SLIDE_TYPES[data["kind"]]
    segs.sort(key=lambda s: order.index(s[0]))
    return {"title": segs[0][1], "segments": [
        {"slide": a, "headline": b, "narration": c} for a, b, c in segs]}
