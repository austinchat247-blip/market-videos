"""Draws 1920x1080 slide images with Pillow + matplotlib."""
from __future__ import annotations

import glob
import io
from datetime import date
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from . import config  # noqa: E402

W, H = 1920, 1080
BG = (11, 16, 28)
PANEL = (22, 30, 48)
FG = (236, 240, 246)
MUTED = (140, 152, 175)
ACCENT = (64, 156, 255)
UP = (34, 197, 94)
DOWN = (239, 68, 68)


def _font_path(bold: bool) -> str | None:
    pats = (["**/Inter-Bold.otf", "**/Inter-Bold.ttf", "**/DejaVuSans-Bold.ttf"] if bold else
            ["**/Inter-Regular.otf", "**/Inter-Regular.ttf", "**/DejaVuSans.ttf"])
    for p in pats:
        hits = glob.glob(f"/usr/share/fonts/{p}", recursive=True)
        if hits:
            return hits[0]
    return None


_REG, _BOLD = _font_path(False), _font_path(True)


def F(size: int, bold=False):
    path = _BOLD if bold else _REG
    return ImageFont.truetype(path, size) if path else ImageFont.load_default(size)


def _color(v: float):
    return UP if v >= 0 else DOWN


def _fmt_pct(v: float) -> str:
    return f"{'+' if v >= 0 else ''}{v:.2f}%"


def _fmt_price(v: float) -> str:
    return f"{v:,.2f}" if v < 100000 else f"{v:,.0f}"


def _base(headline: str, kind: str, d: str) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGB", (W, H), BG)
    dr = ImageDraw.Draw(img)
    dr.rectangle([0, 0, W, 8], fill=ACCENT)
    label = "MARKET RECAP" if kind == "recap" else "MARKET PREVIEW"
    dr.text((80, 60), label, font=F(30, True), fill=ACCENT)
    dr.text((80, 105), headline, font=F(68, True), fill=FG)
    pretty = date.fromisoformat(d).strftime("%A, %B %-d, %Y")
    dr.text((80, H - 70), config.BRAND, font=F(28, True), fill=MUTED)
    tw = dr.textlength(pretty, font=F(28))
    dr.text((W - 80 - tw, H - 70), pretty, font=F(28), fill=MUTED)
    return img, dr


def _table(dr: ImageDraw.ImageDraw, rows: list[dict], x0=80, y0=240, width=W - 160, row_h=None,
           name_key="name"):
    if not rows:
        dr.text((x0, y0), "Data unavailable", font=F(40), fill=MUTED)
        return
    row_h = row_h or min(110, (H - y0 - 120) // len(rows))
    fs = int(row_h * 0.42)
    for i, r in enumerate(rows):
        y = y0 + i * row_h
        dr.rounded_rectangle([x0, y, x0 + width, y + row_h - 14], radius=14, fill=PANEL)
        cy = y + (row_h - 14) / 2
        dr.text((x0 + 30, cy), r[name_key], font=F(fs, True), fill=FG, anchor="lm")
        dr.text((x0 + width * 0.62, cy), _fmt_price(r["price"]), font=F(fs), fill=FG, anchor="rm")
        col = _color(r["pct"])
        pill_w = fs * 5.2
        px1 = x0 + width - 30
        dr.rounded_rectangle([px1 - pill_w, cy - fs * 0.75, px1, cy + fs * 0.75], radius=12,
                             fill=tuple(int(c * 0.25) for c in col))
        dr.text((px1 - pill_w / 2, cy), _fmt_pct(r["pct"]), font=F(fs, True), fill=col, anchor="mm")


def _mpl_to_img(fig) -> Image.Image:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor=fig.get_facecolor(), dpi=100)
    plt.close(fig)
    buf.seek(0)
    return Image.open(buf).convert("RGB")


def _style(ax):
    ax.set_facecolor([c / 255 for c in BG])
    for s in ax.spines.values():
        s.set_visible(False)
    ax.tick_params(colors=[c / 255 for c in MUTED], labelsize=16)
    ax.grid(axis="y", color=[c / 255 for c in PANEL], linewidth=1.5)


def _line_chart(points: list[dict], size=(1760, 760)) -> Image.Image | None:
    if len(points) < 3:
        return None
    fig = plt.figure(figsize=(size[0] / 100, size[1] / 100), facecolor=[c / 255 for c in BG])
    ax = fig.add_axes([0.06, 0.1, 0.92, 0.85])
    _style(ax)
    ys = [p["close"] for p in points]
    xs = range(len(ys))
    col = [c / 255 for c in _color(ys[-1] - ys[0])]
    ax.plot(xs, ys, color=col, linewidth=4)
    ax.fill_between(xs, ys, min(ys), color=col, alpha=0.15)
    step = max(1, len(points) // 7)
    ax.set_xticks(list(xs)[::step])
    ax.set_xticklabels([p["t"] for p in points][::step])
    return _mpl_to_img(fig)


def _bar_chart(rows: list[dict], size=(1760, 760)) -> Image.Image:
    fig = plt.figure(figsize=(size[0] / 100, size[1] / 100), facecolor=[c / 255 for c in BG])
    ax = fig.add_axes([0.2, 0.05, 0.75, 0.9])
    _style(ax)
    ax.grid(axis="x", color=[c / 255 for c in PANEL], linewidth=1.5)
    ax.grid(axis="y", visible=False)
    ax.set_axisbelow(True)
    rows = rows[::-1]
    vals = [r["pct"] for r in rows]
    ax.barh([r["name"] for r in rows], vals,
            color=[[c / 255 for c in _color(v)] for v in vals], height=0.65)
    ax.tick_params(axis="y", labelsize=24, colors=[c / 255 for c in FG])
    ax.axvline(0, color=[c / 255 for c in MUTED], linewidth=1)
    for i, v in enumerate(vals):
        ax.text(v, i, f"  {_fmt_pct(v)}  ", va="center", ha="left" if v >= 0 else "right",
                color=[c / 255 for c in FG], fontsize=16)
    lim = max(0.5, max(abs(v) for v in vals) * 1.35)
    ax.set_xlim(-lim, lim)
    return _mpl_to_img(fig)


def _wrap(dr, text, font, width) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = f"{cur} {w}".strip()
        if dr.textlength(t, font=font) <= width:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def render(seg: dict, data: dict, out: Path):
    kind, d, slide = data["kind"], data["date"], seg["slide"]
    img, dr = _base(seg["headline"], kind, d)

    if slide == "title":
        img = Image.new("RGB", (W, H), BG)
        dr = ImageDraw.Draw(img)
        dr.rectangle([0, 0, 24, H], fill=ACCENT)
        dr.text((140, 330), config.BRAND.upper(), font=F(44, True), fill=ACCENT)
        label = "Market Recap" if kind == "recap" else "Market Preview"
        dr.text((140, 400), label, font=F(120, True), fill=FG)
        dr.text((140, 560), date.fromisoformat(d).strftime("%A, %B %-d, %Y"), font=F(52), fill=MUTED)
        lines = _wrap(dr, seg["headline"], F(44), W - 280)
        for i, ln in enumerate(lines[:2]):
            dr.text((140, 680 + i * 60), ln, font=F(44), fill=FG)
    elif slide == "outro":
        img = Image.new("RGB", (W, H), BG)
        dr = ImageDraw.Draw(img)
        dr.text((W / 2, 440), config.BRAND, font=F(110, True), fill=FG, anchor="mm")
        nxt = "Market Preview before the open  •  Market Recap after the close"
        dr.text((W / 2, 560), nxt, font=F(42), fill=ACCENT, anchor="mm")
        dr.text((W / 2, 680), "For information only. Not investment advice.", font=F(32), fill=MUTED, anchor="mm")
    elif slide in ("indices", "futures", "global", "macro"):
        rows = data.get(slide) or []
        if slide == "futures" and data.get("es_overnight"):
            _table(dr, rows, width=860)
            ch = _line_chart(data["es_overnight"], size=(860, 640))
            if ch:
                img.paste(ch, (980, 240))
                dr.text((1000, 220), "S&P futures overnight", font=F(26, True), fill=MUTED)
        else:
            _table(dr, rows)
    elif slide == "chart":
        ch = _line_chart(data.get("spx_intraday") or [])
        if ch:
            img.paste(ch, (80, 230))
        else:
            _table(dr, data.get("indices", [])[:4])
    elif slide == "sectors":
        img.paste(_bar_chart(data.get("sectors") or []), (80, 230))
    elif slide == "movers":
        if kind == "recap":
            dr.text((80, 220), "TOP GAINERS", font=F(30, True), fill=UP)
            dr.text((1000, 220), "TOP DECLINERS", font=F(30, True), fill=DOWN)
            _table(dr, data["gainers"], x0=80, y0=270, width=840, name_key="ticker")
            _table(dr, data["losers"], x0=1000, y0=270, width=840, name_key="ticker")
        else:
            _table(dr, data.get("movers") or [], name_key="ticker")
            if data.get("earnings_today"):
                dr.text((80, H - 130), "Earnings today: " + ", ".join(data["earnings_today"]),
                        font=F(30, True), fill=ACCENT)
    elif slide == "headlines":
        y = 250
        for n in (data.get("news") or [])[:5]:
            lines = _wrap(dr, n["title"], F(40, True), W - 220)[:2]
            dr.ellipse([84, y + 14, 100, y + 30], fill=ACCENT)
            for ln in lines:
                dr.text((130, y), ln, font=F(40, True), fill=FG)
                y += 54
            if n.get("publisher"):
                dr.text((130, y), n["publisher"], font=F(26), fill=MUTED)
                y += 40
            y += 30
            if y > H - 180:
                break
    img.save(out)
