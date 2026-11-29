"""CLI:  python -m market_videos {recap|premarket} [options]

Exit code 0 with "SKIP" in output when today is not a trading day or the run is
outside the publishing window (used by the GitHub workflow for DST handling).
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path

from . import calendar_utils, config, render, script, slides, tts

log = logging.getLogger("market_videos")


def _gh_output(**kv):
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a") as f:
            for k, v in kv.items():
                f.write(f"{k}={v}\n")


# File names for the finished videos
VIDEO_FILE = {"recap": "market recap.mp4", "premarket": "Market preview.mp4"}


def in_window(kind: str, now: datetime) -> bool:
    """GitHub cron is UTC-only, so the workflow fires at both possible UTC hours.
    Only the run near the ET target hour proceeds; the workflow also skips if
    today's release already exists, so a late-firing duplicate does nothing."""
    target = now.replace(hour=config.TARGET_HOUR[kind], minute=0, second=0, microsecond=0)
    return target - timedelta(minutes=40) <= now <= target + timedelta(minutes=55)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="market_videos")
    ap.add_argument("kind", choices=["recap", "premarket"])
    ap.add_argument("--date", help="YYYY-MM-DD (default: today ET)")
    ap.add_argument("--out", default="output", help="output directory")
    ap.add_argument("--force", action="store_true", help="ignore trading-day and time-window checks")
    ap.add_argument("--check-window", action="store_true", help="skip if not near the ET publish time")
    ap.add_argument("--sample-data", help="path to JSON data file (skip live download)")
    ap.add_argument("--offline-voice", action="store_true", help="silent audio instead of TTS (testing)")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    now = calendar_utils.now_et()
    d = date.fromisoformat(args.date) if args.date else now.date()

    if not args.force:
        if not calendar_utils.is_trading_day(d):
            print(f"SKIP: {d} is not an NYSE trading day")
            _gh_output(skipped="true")
            return 0
        if args.check_window and not in_window(args.kind, now):
            print(f"SKIP: {now:%H:%M} ET is outside the {args.kind} publish window")
            _gh_output(skipped="true")
            return 0

    if args.sample_data:
        data = json.loads(Path(args.sample_data).read_text())
        data["kind"], data["date"] = args.kind, d.isoformat()
    else:
        from . import data as market_data
        data = (market_data.collect_recap(d) if args.kind == "recap"
                else market_data.collect_premarket(d))

    out_dir = Path(args.out) / d.isoformat()
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{args.kind}-data.json").write_text(json.dumps(data, indent=2, default=str))

    sc = script.write_script(data)
    (out_dir / f"{args.kind}-script.json").write_text(json.dumps(sc, indent=2))
    (out_dir / f"{args.kind}-script.txt").write_text(
        "\n\n".join(f"[{s['slide']}] {s['narration']}" for s in sc["segments"]))

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        images = []
        for i, seg in enumerate(sc["segments"]):
            p = tmp / f"slide{i:02d}.png"
            slides.render(seg, data, p)
            images.append(p)
        audios = tts.synthesize(sc["segments"], tmp, config.TARGET_SECONDS[args.kind],
                                offline=args.offline_voice)
        video = render.build(images, audios, out_dir / VIDEO_FILE[args.kind], tmp)
        # keep a thumbnail (title slide)
        images[0].replace(out_dir / f"{args.kind}-thumbnail.png")

    secs = tts.duration(video)
    print(f"DONE: {video} ({secs:.0f}s)")
    title = "market recap" if args.kind == "recap" else "Market preview"
    _gh_output(skipped="false", video=str(video), dir=str(out_dir), title=title,
               video_name=video.name, video_label=video.stem)
    return 0


if __name__ == "__main__":
    sys.exit(main())
