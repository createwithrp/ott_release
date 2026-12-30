#!/usr/bin/env python3
"""Post output/slides + output/caption.txt to your Instagram account.

Needs IG_USER_ID, IG_TOKEN and IMAGE_BASE_URL (public folder holding the slides).
"""
import json, os, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

API = ("https://graph.instagram.com/v25.0" if os.environ.get("IG_TOKEN", "").startswith("IG")
       else "https://graph.facebook.com/v25.0")  # picked from the token type


def call(path, token, data=None):
    url = f"{API}/{path}"
    body = urllib.parse.urlencode(data).encode() if data else None
    req = urllib.request.Request(url, body, {"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"Instagram error {e.code}: {e.read().decode(errors='replace')[:500]}")
    except urllib.error.URLError as e:
        sys.exit(f"Network error: {e.reason}. Check your profile before running again.")


def wait(container, token):
    for _ in range(30):
        status = call(f"{container}?fields=status_code", token).get("status_code")
        if status == "FINISHED":
            return
        if status in ("ERROR", "EXPIRED"):
            sys.exit(f"Instagram could not process an image ({status}).")
        time.sleep(5)
    sys.exit("Timed out waiting for Instagram. Nothing was published.")


def publish(user, token, urls, caption):
    media = f"{user}/media"
    if len(urls) == 1:
        post = call(media, token, {"image_url": urls[0], "caption": caption})["id"]
    else:
        children = []
        for url in urls:
            child = call(media, token, {"image_url": url, "is_carousel_item": "true"})["id"]
            wait(child, token)
            children.append(child)
        post = call(media, token, {"media_type": "CAROUSEL", "caption": caption,
                                   "children": ",".join(children)})["id"]
    wait(post, token)
    return call(f"{user}/media_publish", token, {"creation_id": post})["id"]


def main():
    missing = [k for k in ("IG_USER_ID", "IG_TOKEN", "IMAGE_BASE_URL") if not os.environ.get(k)]
    if missing:
        sys.exit("Set these first: " + ", ".join(missing))
    slides = sorted(Path("output/slides").glob("slide_*.jpg"))[:10]
    if not slides:
        sys.exit("No slides. Run ott_radar.py run, then poster.py.")
    base = os.environ["IMAGE_BASE_URL"].rstrip("/")
    urls = [f"{base}/{p.name}" for p in slides]
    for slide, url in zip(slides, urls):  # the online copy must be this week's file
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                if r.read() != slide.read_bytes():
                    sys.exit(f"Online image is old: {url}\nUpload again, wait 5 minutes, retry.")
        except urllib.error.URLError:
            sys.exit(f"Cannot open {url}\nUpload the slides first.")
    caption = Path("output/caption.txt").read_text("utf-8")
    print(f"{len(urls)} image(s)\n\n{caption}\n")
    if input("Publish to Instagram? (yes/no) ").strip().lower() != "yes":
        sys.exit("Cancelled.")
    print("Published. Post id:",
          publish(os.environ["IG_USER_ID"], os.environ["IG_TOKEN"], urls, caption))


if __name__ == "__main__":
    main()
