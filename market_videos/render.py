"""Stitches slide images + narration into a single MP4 with ffmpeg."""
from __future__ import annotations

import subprocess
from pathlib import Path

from .tts import duration

GAP = 0.6   # seconds of breathing room after each segment
FADE = 0.4


def _clip(img: Path, audio: Path, out: Path, first: bool = False):
    from .slides import BG
    d = duration(audio) + GAP
    bg = "0x%02X%02X%02X" % BG          # transitions fade through the page color, never black
    fades = [] if first else [f"fade=t=in:st=0:d={FADE}:color={bg}"]   # video opens directly on the title
    fades.append(f"fade=t=out:st={d - FADE:.2f}:d={FADE}:color={bg}")
    vf = "scale=1920:1080,format=yuv420p," + ",".join(fades)
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error",
        "-loop", "1", "-framerate", "30", "-i", str(img), "-i", str(audio),
        "-vf", vf, "-af", f"apad=pad_dur={GAP},aresample=44100",
        "-t", f"{d:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage",
        "-crf", "22", "-c:a", "aac", "-b:a", "160k", "-ac", "2", str(out),
    ], check=True)


def build(images: list[Path], audios: list[Path], out: Path, workdir: Path) -> Path:
    clips = []
    for i, (img, aud) in enumerate(zip(images, audios)):
        c = workdir / f"clip{i:02d}.mp4"
        _clip(img, aud, c, first=(i == 0))
        clips.append(c)
    lst = workdir / "concat.txt"
    lst.write_text("".join(f"file '{c.resolve()}'\n" for c in clips))
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                    "-i", str(lst), "-c", "copy", "-movflags", "+faststart", str(out)], check=True)
    return out
