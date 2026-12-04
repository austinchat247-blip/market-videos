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
# Light theme (all text colors meet WCAG AA contrast on BG and PANEL)
BG = (244, 246, 250)       # page
PANEL = (255, 255, 255)    # cards / table rows
BORDER = (222, 227, 236)   # card outlines
GRID = (226, 231, 239)     # chart gridlines
FG = (15, 23, 42)          # primary text
SUBTLE = (51, 65, 85)      # body text (story summaries)
MUTED = (93, 104, 122)     # labels, footer
ACCENT = (29, 91, 214)     # brand blue
UP = (16, 110, 52)         # green
DOWN = (190, 30, 45)       # red


def tint(col, amount=0.13):
    """Light background tint of a color, for value pills."""
    return tuple(int(255 - (255 - c) * amount) for c in col)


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
    dr.text((80, 105), headline, font=F(_fit(dr, headline, 68, W - 160, True), True), fill=FG)
    pretty = date.fromisoformat(d).strftime("%A, %B %-d, %Y")
    dr.text((80, H - 70), config.BRAND, font=F(28, True), fill=MUTED)
    tw = dr.textlength(pretty, font=F(28))
    dr.text((W - 80 - tw, H - 70), pretty, font=F(28), fill=MUTED)
    return img, dr


def _fit(dr, text, size, max_w, bold=False, min_size=18):
    """Largest font size <= size at which text fits max_w."""
    while size > min_size and dr.textlength(text, font=F(size, bold)) > max_w:
        size -= 2
    return size


def _table(dr: ImageDraw.ImageDraw, rows: list[dict], x0=80, y0=240, width=W - 160, row_h=None,
           name_key="name", bottom=H - 120, fs_max=None, dry=False):
    """Name | price | %change rows. Font shrinks until every column fits with clear gaps.
    dry=True only returns the font size, so side-by-side tables can share one size."""
    if not rows:
        if not dry:
            dr.text((x0, y0), "Data unavailable", font=F(40), fill=MUTED)
        return 99
    row_h = row_h or min(110, (bottom - y0) // len(rows))
    pad, gap = 28, 40
    names = [str(r.get(name_key) or r.get("ticker", "")) for r in rows]
    names = [n if len(n) <= 20 else n[:19].rstrip(" -") + "…" for n in names]
    prices = [r.get("price_str") or _fmt_price(r["price"]) for r in rows]
    pcts = [_fmt_pct(r["pct"]) for r in rows]
    fs = int(row_h * 0.42)
    while fs > 16:
        nw = max(dr.textlength(t, font=F(fs, True)) for t in names)
        pw = max(dr.textlength(t, font=F(fs)) for t in prices)
        cw = max(dr.textlength(t, font=F(fs, True)) for t in pcts) + fs * 1.2
        if pad + nw + gap + pw + gap + cw + pad <= width:
            break
        fs -= 2
    if fs_max:
        fs = min(fs, fs_max)
    if dry:
        return fs
    pill_w = max(dr.textlength(t, font=F(fs, True)) for t in pcts) + fs * 1.2
    px1 = x0 + width - pad
    price_r = px1 - pill_w - gap
    for i, r in enumerate(rows):
        y = y0 + i * row_h
        dr.rounded_rectangle([x0, y, x0 + width, y + row_h - 14], radius=14, fill=PANEL, outline=BORDER, width=2)
        cy = y + (row_h - 14) / 2
        dr.text((x0 + pad, cy), names[i], font=F(fs, True), fill=FG, anchor="lm")
        dr.text((price_r, cy), prices[i], font=F(fs), fill=FG, anchor="rm")
        col = _color(r["pct"])
        dr.rounded_rectangle([px1 - pill_w, cy - fs * 0.75, px1, cy + fs * 0.75], radius=12,
                             fill=tint(col))
        dr.text((px1 - pill_w / 2, cy), pcts[i], font=F(fs, True), fill=col, anchor="mm")


def _mpl_to_img(fig) -> Image.Image:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor=fig.get_facecolor(), dpi=100)
    plt.close(fig)
    buf.seek(0)
    return Image.open(buf).convert("RGB")


def _style(ax):
    ax.set_facecolor([c / 255 for c in BG])
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.tick_params(colors=[c / 255 for c in SUBTLE], labelsize=22, length=0, pad=10)
    ax.grid(axis="y", color=[c / 255 for c in GRID], linewidth=1.5)
    ax.set_axisbelow(True)


def _line_chart(points: list[dict], size=(1760, 760), tone: float | None = None) -> Image.Image | None:
    if len(points) < 3:
        return None
    from matplotlib.ticker import FuncFormatter, MaxNLocator
    fig = plt.figure(figsize=(size[0] / 100, size[1] / 100), facecolor=[c / 255 for c in BG])
    narrow = size[0] < 1000
    ax = fig.add_axes([0.15 if narrow else 0.07, 0.12, 0.78 if narrow else 0.89, 0.82])
    _style(ax)
    ys = [p["close"] for p in points]
    xs = list(range(len(ys)))
    col = [c / 255 for c in _color(tone if tone is not None else ys[-1] - ys[0])]
    ax.plot(xs, ys, color=col, linewidth=4)
    lo, hi = min(ys), max(ys)
    padv = (hi - lo) * 0.08 or 1
    ax.set_ylim(lo - padv, hi + padv)
    ax.fill_between(xs, ys, lo - padv, color=col, alpha=0.15)
    ax.yaxis.set_major_locator(MaxNLocator(5))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
    n_ticks = 4 if narrow else 7
    step = max(1, len(points) // n_ticks)
    ticks = [x for x in xs[::step] if x <= len(xs) - 1 - step * 0.4]  # keep last label off the edge
    ax.set_xticks(ticks)
    ax.set_xticklabels([points[x]["t"] for x in ticks])
    ax.set_xlim(0, len(xs) - 1)
    return _mpl_to_img(fig)


def _bar_chart(rows: list[dict], size=(1760, 760)) -> Image.Image:
    fig = plt.figure(figsize=(size[0] / 100, size[1] / 100), facecolor=[c / 255 for c in BG])
    longest = max((r["name"] for r in rows), key=len, default="")
    lbl_w = len(longest) * 26 * 0.72 + 50           # generous label width in px at 26pt
    left = min(0.4, lbl_w / size[0])
    ax = fig.add_axes([left, 0.03, 0.97 - left, 0.94])
    _style(ax)
    ax.grid(False)
    rows = rows[::-1]
    vals = [r["pct"] for r in rows]
    ax.barh([r["name"] for r in rows], vals,
            color=[[c / 255 for c in _color(v)] for v in vals], height=0.68)
    ax.tick_params(axis="y", labelsize=26, colors=[c / 255 for c in FG])
    ax.set_xticks([])
    ax.axvline(0, color=[c / 255 for c in MUTED], linewidth=1.5)
    lo, hi = min(0, min(vals)), max(0, max(vals))
    span = (hi - lo) or 1
    ax.set_xlim(lo - span * (0.28 if lo < 0 else 0.02), hi + span * (0.28 if hi > 0 else 0.02))
    for i, v in enumerate(vals):
        ax.text(v + (span * 0.015 if v >= 0 else -span * 0.015), i, _fmt_pct(v), va="center",
                ha="left" if v >= 0 else "right", color=[c / 255 for c in FG], fontsize=22,
                fontweight="bold")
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


def _ellipsize(dr, text, font, max_w) -> str:
    if dr.textlength(text, font=font) <= max_w:
        return text
    while text and dr.textlength(text + "…", font=font) > max_w:
        text = text[:-1]
    return text.rstrip(" ,.:;—-") + "…"


def _story_cards(dr, stories: list[dict], top=232, bottom=H - 110, gap=16):
    """Source label, headline, then a short summary for each story; fonts shrink to fit."""
    if not stories:
        return
    x_text, tw = 124, W - 260
    n = len(stories)
    head_lines = 2

    def layout(hs, ss, max_sum_lines):
        cards = []
        for st in stories:
            head = st.get("headline") or st.get("title") or ""
            hl = _wrap(dr, head, F(hs, True), tw)
            if len(hl) > head_lines:
                hl = hl[:head_lines]
                hl[-1] = _ellipsize(dr, hl[-1] + " …", F(hs, True), tw)
            sl = _wrap(dr, st["brief"], F(ss), tw)
            if len(sl) > max_sum_lines:
                sl = sl[:max_sum_lines]
                sl[-1] = _ellipsize(dr, sl[-1] + " …", F(ss), tw)
            h = 26 + 26 + 14 + len(hl) * hs * 1.22 + 12 + len(sl) * ss * 1.36 + 26
            cards.append((st, hl, sl, h))
        return cards

    for hs, ss, msl in [(44, 34, 5), (42, 32, 5), (40, 31, 5), (38, 30, 5), (36, 29, 5), (34, 28, 5)]:
        cards = layout(hs, ss, msl)
        if sum(c[3] for c in cards) + gap * (n - 1) <= bottom - top:
            break
    y = top
    for st, hl, sl, h in cards:
        dr.rounded_rectangle([80, y, W - 80, y + h], radius=16, fill=PANEL, outline=BORDER, width=2)
        dr.rounded_rectangle([80, y, 92, y + h], radius=6, fill=ACCENT)
        src = st["publisher"][4:] if st["publisher"].lower().startswith("the ") else st["publisher"]
        yy = y + 26
        dr.text((x_text, yy), src.upper(), font=F(26, True), fill=ACCENT)
        yy += 26 + 14
        for ln in hl:
            dr.text((x_text, yy), ln, font=F(hs, True), fill=FG)
            yy += hs * 1.22
        yy += 12
        for ln in sl:
            dr.text((x_text, yy), ln, font=F(ss), fill=SUBTLE)
            yy += ss * 1.36
        y += h + gap * 2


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
        if slide == "global":
            rows = [dict(r, name=r["name"] + (f"  ({date.fromisoformat(r['date']).strftime('%a')} close)"
                                              if r.get("date") and r["date"] != data["date"] else ""))
                    for r in rows]
        if slide == "futures" and data.get("es_overnight"):
            _table(dr, rows, width=1000, row_h=120)
            es = next((r for r in rows if r.get("ticker") == "ES=F"), None)
            ch = _line_chart(data["es_overnight"], size=(700, 560), tone=es["pct"] if es else None)
            if ch:
                dr.text((1140, 240), "S&P 500 FUTURES, LATEST SESSION", font=F(26, True), fill=MUTED)
                img.paste(ch, (1140, 290))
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
            lag = any(x["pct"] >= 0 for x in data["losers"])
            dr.text((1000, 220), "LAGGARDS" if lag else "TOP DECLINERS", font=F(30, True),
                    fill=MUTED if lag else DOWN)
            fs = min(_table(dr, data["gainers"], width=840, y0=270, dry=True),
                     _table(dr, data["losers"], width=840, y0=270, dry=True))   # same text size both sides
            _table(dr, data["gainers"], x0=80, y0=270, width=840, name_key="name", fs_max=fs)
            _table(dr, data["losers"], x0=1000, y0=270, width=840, name_key="name", fs_max=fs)
        else:
            earn = data.get("earnings_today") or []
            _table(dr, data.get("movers") or [], name_key="name", bottom=H - (230 if earn else 120))
            if earn:
                txt = "EARNINGS TODAY:  " + ", ".join(earn)
                dr.text((80, H - 175), txt, font=F(_fit(dr, txt, 34, W - 160, True), True), fill=ACCENT)
    elif slide == "headlines":
        allst = [n for n in (data.get("news") or []) if n.get("brief")]
        idx = seg.get("stories", list(range(min(2, len(allst)))))
        stories = [allst[i] for i in idx if i < len(allst)]
        if not stories:
            dr.text((80, 260), "A quiet news day for the markets.", font=F(44, True), fill=MUTED)
        _story_cards(dr, stories)
    img.save(out)
