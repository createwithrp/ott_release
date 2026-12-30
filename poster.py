#!/usr/bin/env python3
"""Turn output/releases.json into Instagram carousel slides (1080x1350 JPEG).

  python3 poster.py            # verified titles only
  python3 poster.py --draft    # include flagged titles, marked CHECK
"""
import datetime as dt, io, json, sys, urllib.request
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps

W, H, PER_SLIDE = 1080, 1350, 3
BG, CARD, WHITE, GREY = "#0f1020", "#1b1d36", "#ffffff", "#a9acc7"
ACCENT = {"now": "#ff4d6d", "soon": "#38d9a9"}
HEADING = {"now": "OUT THIS WEEK", "soon": "COMING THIS WEEK"}


def font(size, bold=False):
    for name in (f"/usr/share/fonts/truetype/dejavu/DejaVuSans{'-Bold' if bold else ''}.ttf",
                 "arialbd.ttf" if bold else "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default()


def fit(draw, text, f, width):
    if draw.textlength(text, font=f) <= width:
        return text
    while text and draw.textlength(text + "…", font=f) > width:
        text = text[:-1]
    return text.rstrip() + "…"


def poster_image(url, size):
    if url:
        try:
            with urllib.request.urlopen(url, timeout=15) as r:
                return ImageOps.fit(Image.open(io.BytesIO(r.read())).convert("RGB"), size)
        except (OSError, ValueError):
            pass
    img = Image.new("RGB", size, "#2b2e52")
    ImageDraw.Draw(img).text((size[0] // 2, size[1] // 2), "NO POSTER", font=font(22, True),
                             fill=GREY, anchor="mm")
    return img


LANGUAGES = {"hi": "Hindi", "en": "English", "ta": "Tamil", "te": "Telugu", "ml": "Malayalam",
             "kn": "Kannada", "mr": "Marathi", "bn": "Bengali", "pa": "Punjabi", "gu": "Gujarati",
             "ko": "Korean", "ja": "Japanese", "es": "Spanish"}


def wrap(draw, text, f, width, lines=2):
    out, words = [], text.split()
    while words and len(out) < lines:
        line = words.pop(0)
        while words and draw.textlength(f"{line} {words[0]}", font=f) <= width:
            line += " " + words.pop(0)
        out.append(line)
    if words:
        out[-1] += "…"
    return [fit(draw, line, f, width) for line in out]


def card(img, draw, record, top, color):
    draw.rounded_rectangle((40, top, W - 40, top + 360), 24, fill=CARD)
    img.paste(poster_image(record.get("poster"), (224, 336)), (52, top + 12))
    x, width = 300, W - 40 - 300 - 24

    def line(y, text, size, fill=WHITE, bold=False):
        f = font(size, bold)
        draw.text((x, top + y), fit(draw, text, f, width), font=f, fill=fill)

    line(18, record["title"], 38, bold=True)
    line(68, " • ".join([record["type"]] + record.get("genres", [])), 25, GREY)
    facts = []
    code = record.get("language")
    if code:
        facts.append(LANGUAGES.get(code, code.upper()))
    if record.get("runtime"):
        hours, minutes = divmod(record["runtime"], 60)
        facts.append(f"{hours}h {minutes:02}m" if hours else f"{minutes}m")
    if record.get("seasons"):
        facts.append(f"Season {record['seasons']}")
    line(102, " • ".join(facts), 25, GREY)
    day = record.get("release_date")
    when = f"{dt.date.fromisoformat(day):%a, %d %b}" if day else "Date to be confirmed"
    place = ("In cinemas" if record.get("where") == "Cinema"
             else ", ".join(record["platforms"]) or "OTT platform TBA")
    line(140, f"{when}  |  {place}", 28, color, True)
    if record.get("cast"):
        line(182, "Cast: " + ", ".join(record["cast"]), 24)
    for n, text in enumerate(wrap(draw, record.get("overview", ""), font(23), width)):
        line(222 + n * 32, text, 23, GREY)
    if record.get("released"):  # no rating line for unreleased titles
        parts = []
        if record.get("imdb") is not None:
            parts.append(f"★ IMDb {record['imdb']:.1f}")
        if record.get("rt") is not None:
            parts.append(f"RT {record['rt']:.0f}%")
        line(306, "   ".join(parts), 28, "#ffd166", True)
    if record.get("review"):
        draw.rounded_rectangle((W - 172, top + 304, W - 64, top + 344), 12, fill="#8a4b00")
        draw.text((W - 118, top + 324), "CHECK", font=font(22, True), fill=WHITE, anchor="mm")


def slide(section, records, page, pages):
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)
    color = ACCENT[section]
    draw.rectangle((0, 0, W, 12), fill=color)
    draw.text((40, 48), "OTT RADAR INDIA", font=font(30, True), fill=GREY)
    draw.text((40, 92), HEADING[section], font=font(62, True), fill=color)
    draw.text((W - 40, 52), f"{page}/{pages}", font=font(28), fill=GREY, anchor="ra")
    for i, record in enumerate(records):
        card(img, draw, record, 190 + i * 372, color)
    draw.text((W // 2, H - 30), "Data: TMDB • JustWatch • OMDb", font=font(22),
              fill=GREY, anchor="mm")
    return img


def make_slides(records, out, draft=False):
    groups = []
    for section in ("now", "soon"):
        rows = [r for r in records if r["section"] == section and (draft or not r["review"])]
        rows.sort(key=lambda r: (r.get("release_date") or "9999") if section == "soon" else "")
        groups += [(section, rows[i:i + PER_SLIDE]) for i in range(0, len(rows), PER_SLIDE)]
    groups = groups[:10]  # carousel limit for API publishing
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("slide_*.jpg"):
        old.unlink()
    paths = []
    for n, (section, rows) in enumerate(groups, 1):
        paths.append(out / f"slide_{n:02}.jpg")
        slide(section, rows, n, len(groups)).save(paths[-1], quality=92)
    return paths


if __name__ == "__main__":
    data = json.loads(Path("output/releases.json").read_text("utf-8"))
    made = make_slides(data, Path("output/slides"), "--draft" in sys.argv)
    print(f"{len(made)} slides in output/slides/" if made
          else "No verified titles. Try: python3 poster.py --draft")
