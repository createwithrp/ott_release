#!/usr/bin/env python3
"""OTT Radar India: Indian cinema and streaming releases with ratings.

TMDB  -> discovery, posters, India streaming platforms (primary, required)
OMDb  -> IMDb and Rotten Tomatoes ratings (primary for ratings)
ReelDB-> fills gaps left by OMDb or TMDB (optional fallback)

Standard library only. Keys come from environment variables:
  TMDB_TOKEN (API Read Access Token), OMDB_KEY, REELDB_KEY (optional)

  python ott_radar.py run                      # this week and the next 7 days
  python ott_radar.py run --add 12345 67890    # add TMDB movie ids TMDB missed
  python ott_radar.py compare tt0133093        # OMDb vs ReelDB side by side
"""
import argparse, csv, datetime as dt, hashlib, json, os, sys, time
import urllib.error, urllib.parse, urllib.request
from pathlib import Path

TMDB = "https://api.themoviedb.org/3"
OMDB = "https://www.omdbapi.com/"
REELDB = "https://api.reeldb.io/v1/title"
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
CACHE = Path(".cache")
SECRET_PARAMS = {"apikey"}
LANGUAGES = {
    "ar": "Arabic", "as": "Assamese", "bn": "Bengali", "de": "German",
    "en": "English", "es": "Spanish", "fa": "Persian", "fr": "French",
    "gu": "Gujarati", "hi": "Hindi", "id": "Indonesian", "it": "Italian",
    "ja": "Japanese", "kn": "Kannada", "ko": "Korean", "ml": "Malayalam",
    "mr": "Marathi", "ms": "Malay", "ne": "Nepali", "nl": "Dutch",
    "or": "Odia", "pa": "Punjabi", "pl": "Polish", "pt": "Portuguese",
    "ru": "Russian", "sa": "Sanskrit", "sv": "Swedish", "ta": "Tamil",
    "te": "Telugu", "th": "Thai", "tr": "Turkish", "uk": "Ukrainian",
    "ur": "Urdu", "vi": "Vietnamese", "zh": "Chinese",
}


def language_name(code):
    if not code:
        return "Language TBA"
    return LANGUAGES.get(code.lower(), code.upper())


class SourceError(Exception):
    pass


class QuotaError(SourceError):
    """Key rejected or limit reached: stop calling this source for this run."""


def get_json(url, params, headers=None, ttl=6 * 3600):
    """GET with cache, retry and stale-cache fallback. Returns (data, is_stale)."""
    public = {k: v for k, v in params.items() if k not in SECRET_PARAMS}
    key = hashlib.sha256(json.dumps([url, public], sort_keys=True).encode()).hexdigest()
    path = CACHE / f"{key}.json"
    if path.exists() and time.time() - path.stat().st_mtime < ttl:
        return json.loads(path.read_text()), False

    full = url + "?" + urllib.parse.urlencode(params)
    head = {"User-Agent": "OTTRadarIndia/1.0", "Accept": "application/json", **(headers or {})}
    error = "unknown error"
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(full, headers=head), timeout=15) as r:
                data = json.load(r)
            if data.get("Error") == "Request limit reached!":
                raise QuotaError("daily limit reached")
            CACHE.mkdir(exist_ok=True)
            path.write_text(json.dumps(data))
            return data, False
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise QuotaError(f"HTTP {e.code}: bad key or limit reached")
            error = f"HTTP {e.code}"
            if e.code != 429 and e.code < 500:
                break
        except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError) as e:
            error = type(e).__name__
        if attempt < 2:
            time.sleep(2 ** attempt)
    if path.exists():
        return json.loads(path.read_text()), True
    raise SourceError(error)  # never include the URL: it may hold a key


def number(value):
    """'8.7', '83%', '2,100,000', 'N/A' -> float or None."""
    try:
        return float(str(value).replace(",", "").rstrip("%"))
    except ValueError:
        return None


def parse_omdb(d):
    if d.get("Response") != "True":
        return {}
    rt = next((r.get("Value") for r in d.get("Ratings", [])
               if r.get("Source") == "Rotten Tomatoes"), None)
    return {"imdb": number(d.get("imdbRating")), "votes": number(d.get("imdbVotes")),
            "rt": number(rt)}


def provider_names(node):
    """Tolerant walk: ReelDB's provider shape is not verified."""
    names = []
    if isinstance(node, list):
        for item in node:
            names += provider_names(item)
    elif isinstance(node, dict):
        name = node.get("provider_name") or node.get("name")
        if name:
            names.append(name)
        for key, value in node.items():
            if key not in ("rent", "buy"):
                names += provider_names(value) if isinstance(value, (list, dict)) else []
    return names


def parse_reeldb(d):
    ratings = d.get("ratings") or {}
    pick = lambda source, field: number((ratings.get(source) or {}).get(field))
    providers = d.get("providers")
    india = providers.get("IN") if isinstance(providers, dict) else None
    return {"imdb": pick("imdb", "rating"), "votes": pick("imdb", "votes"),
            "rt": pick("tomatoes", "rating"),
            "platforms": sorted(set(provider_names(india or [])))}


class Ratings:
    def __init__(self, omdb_key, reeldb_key):
        self.keys = {"OMDb": omdb_key, "ReelDB": reeldb_key}
        self.disabled = {}

    def fetch(self, source, imdb_id=None, title=None, year=None):
        key = self.keys[source]
        if not key or source in self.disabled:
            return {}
        if source == "OMDb":
            url, params, parse = OMDB, {"apikey": key}, parse_omdb
            params.update({"i": imdb_id} if imdb_id else {"t": title, "y": year or ""})
        else:
            if not imdb_id:
                return {}
            url, parse = REELDB, parse_reeldb
            params = {"apikey": key, "imdb": imdb_id, "append": "providers"}
        try:
            data, stale = get_json(url, params, ttl=24 * 3600)
            result = parse(data)
            if stale and result:
                result["stale"] = True
            return result
        except QuotaError as e:
            self.disabled[source] = str(e)
        except SourceError as e:
            print(f"warning: {source} failed for {imdb_id or title}: {e}", file=sys.stderr)
        except (AttributeError, TypeError):
            print(f"warning: {source} returned an unexpected shape", file=sys.stderr)
        return {}


def week_of(day):
    start = day - dt.timedelta(days=day.weekday())
    return start, start + dt.timedelta(days=6)


def release_windows(day):
    """Return this week's releases and the seven days following the selected day."""
    week_start, week_end = week_of(day)
    return [
        (False, week_start, min(week_end, day)),
        (True, day + dt.timedelta(days=1), day + dt.timedelta(days=7)),
    ]


class Tmdb:
    def __init__(self, token):
        self.headers = {"Authorization": f"Bearer {token}"}

    def get(self, path, **params):
        return get_json(TMDB + path, params, self.headers)

    def discover(self, kind, start, end, upcoming=False):
        if kind == "movie":  # 2|3 = cinema, 4 = digital
            params = {"region": "IN", "with_release_type": "2|3|4" if upcoming else 4,
                      "release_date.gte": start.isoformat(), "release_date.lte": end.isoformat()}
        else:  # new series only; returning seasons are not covered
            params = {"first_air_date.gte": start.isoformat(),
                      "first_air_date.lte": end.isoformat()}
            if upcoming:  # platforms are rarely listed early, so Indian series only
                params.update(with_origin_country="IN", with_type="2|4")
            else:
                params.update(watch_region="IN", with_watch_monetization_types="flatrate|free|ads")
        ids, page, pages = [], 1, 1
        while page <= min(pages, 3):
            data, _ = self.get(f"/discover/{kind}", include_adult="false",
                               sort_by="popularity.desc", page=page, **params)
            ids += [m["id"] for m in data.get("results", [])]
            pages = data.get("total_pages", 1)
            page += 1
        return ids

    def details(self, kind, item_id):
        extra = "release_dates,credits" if kind == "movie" else "external_ids,credits"
        return self.get(f"/{kind}/{item_id}", append_to_response=f"watch/providers,{extra}")


def india_dates(movie, types=(4,)):
    for country in movie.get("release_dates", {}).get("results", []):
        if country.get("iso_3166_1") == "IN":
            dates = sorted(r["release_date"][:10] for r in country["release_dates"]
                           if r.get("type") in types)
            return dates
    return []


def rating_note(record, ratings):
    """Why a rating is missing, for releases.csv. Empty if nothing is missing."""
    if not record["released"]:
        return "not released yet"
    missing = [n for n, k in (("IMDb", "imdb"), ("RT", "rt")) if record[k] is None]
    if not missing:
        return ""
    if not ratings.keys["OMDb"]:
        why = "OMDB_KEY is not set in this terminal"
    elif "OMDb" in ratings.disabled:
        why = f"OMDb key problem, {ratings.disabled['OMDb']}"
    else:
        why = "OMDb returned no value (not rated or not listed yet, or request failed)"
    return f"{' and '.join(missing)} missing: {why}"


def build_record(movie, stale, ratings, start, end, manual=False, kind="movie", upcoming=False, today=None):
    title = movie.get("title") or movie.get("name")
    imdb_id = movie.get("imdb_id") or movie.get("external_ids", {}).get("imdb_id") or None
    year = (movie.get("release_date") or movie.get("first_air_date") or "")[:4]
    in_window = lambda days: next((d for d in days if start.isoformat() <= d <= end.isoformat()), None)
    where = "OTT"
    if kind == "movie":
        release_date = in_window(india_dates(movie))
        if upcoming and not release_date:
            release_date = in_window(india_dates(movie, (2, 3)))
            where = "Cinema" if release_date else "OTT"
    else:
        release_date = in_window([movie.get("first_air_date") or ""])
    today = today or dt.datetime.now(IST).date()
    released = bool(release_date) and release_date <= today.isoformat()
    if not release_date:  # added by hand: trust TMDB's original date
        released = (movie.get("release_date") or "9999") <= today.isoformat()
    india = movie.get("watch/providers", {}).get("results", {}).get("IN", {})
    platforms = sorted({p["provider_name"] for k in ("flatrate", "free", "ads")
                        for p in india.get(k, [])})
    platform_source = "TMDB/JustWatch" if platforms else None

    omdb = {} if not released else ratings.fetch("OMDb", imdb_id, title, year)
    reel = {}
    needs_rating_fallback = released and (
        omdb.get("imdb") is None or omdb.get("rt") is None
    )
    needs_platform_fallback = not platforms and where != "Cinema"
    if needs_rating_fallback or needs_platform_fallback:
        reel = ratings.fetch("ReelDB", imdb_id)

    record = {"tmdb_id": movie["id"], "imdb_id": imdb_id, "title": title,
              "type": "Movie" if kind == "movie" else "Series",
              "section": "soon" if upcoming else "now",
              "genres": [g["name"] for g in movie.get("genres", [])][:3],
              "language": movie.get("original_language"),
              "release_date": release_date, "where": where, "released": released,
              "overview": movie.get("overview") or "",
              "runtime": movie.get("runtime") or None,
              "seasons": movie.get("number_of_seasons"),
              "cast": [c["name"] for c in movie.get("credits", {}).get("cast", [])][:3],
              "poster": f"https://image.tmdb.org/t/p/w780{movie['poster_path']}"
                        if movie.get("poster_path") else None}
    for field in ("imdb", "rt"):
        for name, data in (("OMDb", omdb), ("ReelDB", reel)):
            if released and data.get(field) is not None:
                record[field], record[f"{field}_source"] = data[field], name
                break
        else:
            record[field], record[f"{field}_source"] = None, None
    if not platforms and reel.get("platforms"):
        platforms, platform_source = reel["platforms"], "ReelDB"
    record["platforms"], record["platform_source"] = platforms, platform_source

    review = []
    if not record["release_date"] and not manual:  # --add means you checked it
        review.append("no release date in window")
    if not platforms and not upcoming:
        review.append("platform unknown")
    elif platform_source == "ReelDB":
        review.append("platform from fallback")
    if not imdb_id and released:
        review.append("no IMDb id: ratings matched by title")
    if stale or omdb.get("stale") or reel.get("stale"):
        review.append("old cached data")
    record["review"] = "; ".join(review)
    record["rating_note"] = rating_note(record, ratings)
    return record


def caption(records, current_start, current_end, upcoming_start, upcoming_end):
    lines = ["🎬 OTT RADAR INDIA", "India's cinema and streaming picks"]
    sections = (
        ("now", "OUT THIS WEEK", current_start, current_end),
        ("soon", "COMING NEXT 7 DAYS", upcoming_start, upcoming_end),
    )
    for section, heading, start, end in sections:
        ready = [r for r in records if r["section"] == section and not r["review"]]
        if not ready:
            continue
        lines += ["", f"{heading} · {start:%d %b}–{end:%d %b %Y}"]
        for r in ready:
            place = ("In cinemas" if r["where"] == "Cinema"
                     else ", ".join(r["platforms"]) or "OTT platform TBA")
            parts = [r["title"]]
            if r.get("language"):
                parts.append(language_name(r["language"]))
            parts.append(place)
            if r["release_date"]:
                parts.append(f"{dt.date.fromisoformat(r['release_date']):%d %b}")
            if r["imdb"] is not None:
                parts.append(f"IMDb {r['imdb']:.1f}")
            line = "• " + " | ".join(parts)
            if len("\n".join(lines + [line])) > 1750:
                break
            lines.append(line)
    lines += ["", "Save this list and share it with a movie fan.",
              "Follow @createwithrp1 for weekly release updates.",
              "#IndianCinema #OTTReleases #MovieUpdates #NewReleases",
              "", "Availability: TMDB / JustWatch. Ratings: OMDb.",
              "This product uses the TMDB API but is not endorsed or certified by TMDB."]
    return "\n".join(lines)


def run(args, env):
    if not env.get("TMDB_TOKEN"):
        sys.exit("Set TMDB_TOKEN first.")
    tmdb = Tmdb(env["TMDB_TOKEN"])
    ratings = Ratings(env.get("OMDB_KEY"), env.get("REELDB_KEY"))
    reference_day = args.date or dt.datetime.now(IST).date()
    windows = [window for window in release_windows(reference_day)
               if window[1] <= window[2]]
    records, failures = [], 0
    for upcoming, first, last in windows:
        for kind in ("movie", "tv"):
            try:
                found = tmdb.discover(kind, first, last, upcoming)
            except SourceError as e:
                print(f"warning: {kind} search failed: {e}", file=sys.stderr)
                found, failures = [], failures + 1
            added = args.add if kind == "movie" and not upcoming else []
            for item_id in list(dict.fromkeys(added + found))[:20]:
                try:
                    item, stale = tmdb.details(kind, item_id)
                except SourceError as e:
                    print(f"warning: skipped TMDB id {item_id}: {e}", file=sys.stderr)
                    continue
                records.append(build_record(item, stale, ratings, first, last,
                                            item_id not in found, kind, upcoming,
                                            today=reference_day))
    if failures == 2 * len(windows) and not records:
        sys.exit("TMDB unavailable. Nothing written.")

    out = Path("output")
    out.mkdir(exist_ok=True)
    (out / "releases.json").write_text(json.dumps(records, indent=2, ensure_ascii=False), "utf-8")
    fields = ["section", "where", "type", "title", "genres", "language", "release_date", "platforms",
              "imdb", "rt", "review", "imdb_source", "rt_source", "platform_source",
              "tmdb_id", "imdb_id", "poster", "rating_note", "released", "overview", "runtime",
              "seasons", "cast"]
    with open(out / "releases.csv", "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fields)
        writer.writeheader()
        for r in records:
            writer.writerow({**r, "platforms": ", ".join(r["platforms"]),
                             "genres": ", ".join(r["genres"]),
                             "cast": ", ".join(r["cast"])})
    current_start, current_end = windows[0][1], windows[0][2]
    upcoming_start, upcoming_end = windows[1][1], windows[1][2]
    (out / "caption.txt").write_text(
        caption(records, current_start, current_end, upcoming_start, upcoming_end), "utf-8"
    )
    for source, why in ratings.disabled.items():
        print(f"warning: {source} stopped: {why}", file=sys.stderr)
    for r in records:
        if r["released"] and r["rating_note"]:
            print(f"  {r['title']}: {r['rating_note']}")
    print(f"{len(records)} titles, {sum(bool(r['review']) for r in records)} need review. See output/")


def compare(args, env):
    ratings = Ratings(env.get("OMDB_KEY"), env.get("REELDB_KEY"))
    for imdb_id in args.ids:
        print(imdb_id)
        for source in ("OMDb", "ReelDB"):
            data = ratings.fetch(source, imdb_id)
            why = ratings.disabled.get(source) or ("" if ratings.keys[source] else "no key")
            print(f"  {source:7}", data or f"no data {why}")


def main():
    parser = argparse.ArgumentParser(description="OTT Radar India")
    sub = parser.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run")
    r.add_argument("--date", type=dt.date.fromisoformat, help="any date in the week")
    r.add_argument("--add", type=int, nargs="+", default=[], help="extra TMDB movie ids")
    c = sub.add_parser("compare")
    c.add_argument("ids", nargs="+", help="IMDb ids")
    args = parser.parse_args()
    (run if args.command == "run" else compare)(args, os.environ)


if __name__ == "__main__":
    main()
