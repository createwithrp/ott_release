#!/usr/bin/env python3
"""Turn output/releases.json into Instagram carousel slides (1080x1350 JPEG).

  python3 poster.py            # verified titles only
  python3 poster.py --draft    # include flagged titles, marked CHECK
"""
import datetime as dt, io, json, sys, urllib.request
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps
from ott_radar import language_name

W, H, PER_SLIDE = 1080, 1350, 4
CARD_H, CARD_GAP, FIRST_CARD_Y = 254, 12, 194
BG, CARD, WHITE, GREY = "#0c1020", "#171d32", "#f7f8ff", "#aab5cb"
ACCENT = {"now": "#ff4d6d", "soon": "#38d9a9"}
HEADING = {"now": "OUT THIS WEEK", "soon": "COMING NEXT 7 DAYS"}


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
    left, right = 36, W - 36
    draw.rounded_rectangle(
        (left, top, right, top + CARD_H), 22, fill=CARD, outline="#29314a", width=2
    )
    img.paste(poster_image(record.get("poster"), (150, 224)), (left + 14, top + 15))
    x, width = 220, right - 18 - 220

    def line(y, text, size, fill=WHITE, bold=False):
        f = font(size, bold)
        draw.text((x, top + y), fit(draw, text, f, width), font=f, fill=fill)

    line(15, record["title"], 31, bold=True)
    line(57, " • ".join([record["type"]] + record.get("genres", [])), 19, GREY)

    language = language_name(record.get("language")).upper()
    language_font = font(17, True)
    language_text = fit(draw, language, language_font, 205)
    pill_width = min(220, int(draw.textlength(language_text, font=language_font)) + 24)
    draw.rounded_rectangle(
        (x, top + 88, x + pill_width, top + 119), 12, fill="#22364a"
    )
    draw.text((x + 12, top + 103), language_text, font=language_font,
              fill="#73e4c0", anchor="lm")

    facts = []
    if record.get("runtime"):
        hours, minutes = divmod(record["runtime"], 60)
        facts.append(f"{hours}h {minutes:02}m" if hours else f"{minutes}m")
    if record.get("seasons"):
        facts.append(f"Season {record['seasons']}")
    if facts:
        draw.text((x + pill_width + 14, top + 103), " • ".join(facts),
                  font=font(18), fill=GREY, anchor="lm")

    day = record.get("release_date")
    when = f"{dt.date.fromisoformat(day):%a, %d %b}" if day else "Date to be confirmed"
    line(128, when, 22, WHITE, True)

    place = ("IN CINEMAS" if record.get("where") == "Cinema"
             else ", ".join(record.get("platforms", [])) or "OTT PLATFORM TBA")
    place_font = font(17, True)
    place_text = fit(draw, place.upper(), place_font, width - 18)
    place_width = min(width, int(draw.textlength(place_text, font=place_font)) + 28)
    place_bg = "#263b3b" if record.get("where") == "Cinema" else "#29314a"
    place_fg = "#73e4c0" if record.get("where") == "Cinema" else color
    draw.rounded_rectangle(
        (x, top + 162, x + place_width, top + 194), 12, fill=place_bg
    )
    draw.text((x + 14, top + 178), place_text, font=place_font,
              fill=place_fg, anchor="lm")

    if record.get("cast"):
        cast_font = font(16)
        cast = fit(draw, "Cast: " + ", ".join(record["cast"]), cast_font, width - 150)
        draw.text((x, top + 218), cast, font=cast_font, fill=GREY)
    if record.get("released"):
        parts = []
        if record.get("imdb") is not None:
            parts.append(f"IMDb {record['imdb']:.1f}")
        if record.get("rt") is not None:
            parts.append(f"RT {record['rt']:.0f}%")
        if parts:
            draw.text((right - 18, top + 218), "★ " + "  ".join(parts),
                      font=font(16, True), fill="#ffd166", anchor="ra")
    if record.get("review"):
        draw.rounded_rectangle((right - 104, top + 15, right - 14, top + 45),
                               10, fill="#563515")
        draw.text((right - 59, top + 30), "CHECK", font=font(14, True),
                  fill="#ffd166", anchor="mm")


def slide(section, records, page, pages):
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)
    color = ACCENT[section]
    draw.rectangle((0, 0, W, 9), fill=color)
    draw.text((42, 30), "OTT RADAR INDIA", font=font(24, True), fill=GREY)
    draw.text((42, 70), HEADING[section], font=font(54, True), fill=color)
    draw.text((W - 42, 36), f"{page:02}/{pages:02}", font=font(24, True),
              fill=GREY, anchor="ra")
    dates = sorted(r["release_date"] for r in records if r.get("release_date"))
    if dates:
        first, last = (dt.date.fromisoformat(dates[0]), dt.date.fromisoformat(dates[-1]))
        date_label = (f"{first:%d %b %Y}" if first == last
                      else f"{first:%d %b} – {last:%d %b %Y}")
    else:
        date_label = "INDIA • RELEASE DATES SUBJECT TO CHANGE"
    draw.text((44, 143), date_label.upper(), font=font(18, True), fill=GREY)
    draw.line((42, 174, W - 42, 174), fill="#29314a", width=2)
    for i, record in enumerate(records):
        card(img, draw, record, FIRST_CARD_Y + i * (CARD_H + CARD_GAP), color)
    draw.text((W // 2, 1285), "SAVE THIS LIST  •  SHARE WITH A MOVIE FAN",
              font=font(17, True), fill=color, anchor="mm")
    draw.text((W // 2, 1318), "Sources: TMDB / JustWatch / OMDb",
              font=font(15), fill=GREY, anchor="mm")
    return img


def make_slides(records, out, draft=False):
    groups = []
    for section in ("now", "soon"):
        rows = [r for r in records if r["section"] == section and (draft or not r["review"])]
        rows.sort(key=lambda r: r.get("release_date") or "9999")
        groups += [(section, rows[i:i + PER_SLIDE]) for i in range(0, len(rows), PER_SLIDE)]
    if len(groups) > 10:
        print("warning: showing the first 10 slides (Instagram carousel limit)", file=sys.stderr)
        groups = groups[:10]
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
