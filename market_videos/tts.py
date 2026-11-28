"""Narration audio via Microsoft Edge neural voices (free, no key)."""
from __future__ import annotations

import asyncio
import logging
import subprocess
from pathlib import Path

from . import config

log = logging.getLogger(__name__)


def duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(path)],
        capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


async def _edge(text: str, out: Path, rate: str):
    import edge_tts
    await edge_tts.Communicate(text, config.VOICE, rate=rate).save(str(out))


def _silent(text: str, out: Path):
    """Offline fallback: silence sized to the text (used for local testing)."""
    secs = max(2.0, len(text.split()) / config.WORDS_PER_MINUTE * 60)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    "anullsrc=r=24000:cl=mono", "-t", f"{secs:.2f}", "-q:a", "9", str(out)],
                   check=True)


def synthesize(segments: list[dict], workdir: Path, target_seconds: float,
               offline: bool = False) -> list[Path]:
    """Render one mp3 per segment, then nudge speaking rate toward target length."""
    def run(rate_pct: int) -> list[Path]:
        rate = f"{rate_pct:+d}%"
        paths = []
        for i, seg in enumerate(segments):
            p = workdir / f"seg{i:02d}.mp3"
            if offline:
                _silent(seg["narration"], p)
            else:
                asyncio.run(_edge(seg["narration"], p, rate))
            paths.append(p)
        return paths

    rate = 0
    paths = run(rate)
    if offline:
        return paths
    # Up to two correction passes, clamped so the voice never sounds unnatural.
    for _ in range(2):
        total = sum(duration(p) for p in paths) + 0.6 * len(paths)
        if abs(total - target_seconds) <= 5:
            break
        speed = (1 + rate / 100) * total / target_seconds
        new_rate = max(-20, min(25, int(round((speed - 1) * 100))))
        if new_rate == rate:
            break
        rate = new_rate
        log.info("narration %.1fs vs target %.0fs -> rate %+d%%", total, target_seconds, rate)
        paths = run(rate)
    return paths
