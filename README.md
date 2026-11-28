# Market Videos

Automatically produces two narrated videos every NYSE trading day:

| Video | Ready by (ET) | Length | Content |
|---|---|---|---|
| Pre-market briefing | 8:00 AM | ~2.5 min | Stock futures, overnight Asia/Europe, rates/dollar/oil/gold/bitcoin, pre-market movers, earnings today, headlines |
| Market recap | 5:00 PM | ~3 min | Index closes, S&P 500 intraday chart, sector scorecard, top gainers/losers, macro, headlines |

Weekends and NYSE holidays are skipped automatically.

## How it works

```
yfinance data ──► script writer ──► Edge neural voice ──► slides (Pillow/matplotlib) ──► ffmpeg MP4
```

- `market_videos/data.py` – pulls quotes, intraday charts, movers and headlines (free, no key)
- `market_videos/narrator.py` – free rule-based script writer (anchor-style phrasing, no API key, no cost)
- `market_videos/script.py` – picks the writer; optionally uses Claude if an `ANTHROPIC_API_KEY` secret is ever added (not required)
- `market_videos/tts.py` – Microsoft Edge neural TTS (free), auto-adjusts speaking rate to hit the target length
- `market_videos/slides.py` – draws the 1920×1080 slides
- `market_videos/render.py` – stitches slides and audio into one MP4
- `.github/workflows/market-videos.yml` – the schedule

## Where videos go

Each run creates a **GitHub Release** in this repo named `premarket-YYYY-MM-DD` or `recap-YYYY-MM-DD`, containing the MP4, a thumbnail, the script text, and the raw data. They are also kept as workflow artifacts for 30 days.

## Setup

1. Push this folder to a GitHub repo.
2. (Optional, paid) add an `ANTHROPIC_API_KEY` secret to have Claude write the scripts. Without it everything runs free.
3. Make sure Actions are enabled. That's it – the schedule starts on its own.

To make a video on demand: Actions → *Market videos* → *Run workflow* → pick premarket/recap (and optionally a date).

## Customize

Everything lives in `market_videos/config.py`: brand name, voice (`edge-tts --list-voices`), target lengths, tickers for indices/sectors/movers.

## Run locally

```bash
pip install -r requirements.txt          # also needs ffmpeg
export ANTHROPIC_API_KEY=...
python -m market_videos recap --force     # or: premarket
# offline test with sample data and silent audio:
python -m market_videos recap --force --sample-data tests/sample_recap.json --offline-voice
```

## Notes

- GitHub's scheduler can run a few minutes late at busy times; jobs start ~15 min early to cover this, and a late duplicate is skipped.
- yfinance is an unofficial Yahoo Finance wrapper. It is free but can break or get rate-limited. For production reliability, swap `data.py` to a paid feed (Polygon, Alpaca, FMP, etc.).
- GitHub disables scheduled workflows in repos with no activity for 60 days. Each run creates a release, but a commit now and then keeps it safe.
