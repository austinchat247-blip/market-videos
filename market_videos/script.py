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
        log.info("No ANTHROPIC_API_KEY - using the free built-in script writer")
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


def _story(item: dict) -> str:
    """Spoken one-to-two sentence summary with attribution."""
    b = item.get("brief") or ""
    if not b:
        return ""
    body = b[:-1] if b.endswith(".") else b
    return f"{body}, according to {item['publisher']}."


def _news_lines(data, n=4) -> str:
    return " ".join(x for x in (_story(i) for i in data.get("news", [])[:n]) if x)


def template_script(data: dict) -> dict:
    """Free script (no API key): rule-based anchor-style narration."""
    from datetime import date as _d
    from .narrator import Narrator
    d = _d.fromisoformat(data["date"]).strftime("%A, %B %-d")
    nar = Narrator(data)
    segs = nar.recap() if data["kind"] == "recap" else nar.premarket()
    # Fill the stories segment with as many summaries as fit the time budget.
    used = sum(len(c.split()) for _, _, c in segs) + 40  # + outro
    budget = _word_target(data["kind"]) - used
    count, best_gap = 0, None
    for n in range(1, 5):  # up to four stories: whichever count lands closest to the target length
        cand = _news_lines(data, n)
        if not cand:
            break
        words = len(cand.split()) + 6
        if words > budget * 1.08 + 10:
            break
        gap = abs(budget - words)
        if best_gap is None or gap < best_gap:
            count, best_gap = n, gap
    if count:
        stories = [_story(i) for i in data.get("news", [])[:count]]
        for k in range(0, count, 2):  # two stories per slide keeps text large
            text = " ".join(stories[k:k + 2])
            segs.append(("headlines", "Top stories" if k == 0 else "More top stories",
                         ("Now, the top stories. " if k == 0 else "") + text))
    else:
        segs.append(("headlines", "Top stories", "It was a relatively quiet news day for the markets."))
    segs.append(("outro", config.BRAND,
                 ("That's your market recap. "
                  if data["kind"] == "recap" else
                  "That's your market preview. ")
                 + "Thanks for watching. This video is for information only and is not investment advice."))
    order = SLIDE_TYPES[data["kind"]]
    segs.sort(key=lambda s: order.index(s[0]))
    segments = [{"slide": a, "headline": b, "narration": c} for a, b, c in segs]
    k = 0
    for s_ in segments:
        if s_["slide"] == "headlines":
            s_["stories"] = list(range(k, min(k + 2, count)))
            k += 2
    return {"title": f"{'Market Recap' if data['kind']=='recap' else 'Pre-Market Briefing'} - {d}",
            "segments": segments}
