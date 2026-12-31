# OTT Radar India

Indian cinema and streaming releases for Instagram, with ratings where available.
Python 3.9+. Slides need Pillow (`sudo apt install python3-pil`).

## API comparison (checked 30 Dec 2026)

| | TMDB | OMDb | ReelDB |
|---|---|---|---|
| Role | Discovery, posters, metadata, platforms (JustWatch) | IMDb and RT ratings | Fallback |
| Coverage | Movies and TV; India digital dates can be incomplete | Lookup by IMDb id or title; some titles lack RT | Ratings, release data, providers by region |
| Free tier | Free for non-commercial use | 1,000 requests a day | Free key; limit not confirmed |
| Paid | Commercial agreement, no public price | Higher limits for patrons | Higher limits for Patreon supporters |
| Licence | Non-commercial; attribution required | CC BY-NC 4.0, non-commercial | **Terms not found** |

Sources: themoviedb.org/api-terms-of-use, developer.themoviedb.org/docs/faq,
omdbapi.com (as reported by packagist.org/packages/omnifilm/omdb),
github.com/linaspurinis/reeldb

## Decision

TMDB + OMDb as the core. ReelDB only as an optional fallback: leave `REELDB_KEY`
unset until you have read its terms. It can still be compared with `compare`.

**This free setup is for a non-commercial page only.** Sponsored posts, ads or
affiliate income need a TMDB commercial agreement, and OMDb's licence does not
allow commercial use.

## Setup

1. TMDB: create an account, then Settings > API, copy the **Read Access Token**.
2. OMDb: get a free key at omdbapi.com.
3. Set the keys:

       export TMDB_TOKEN="..."  OMDB_KEY="..."
       # optional: export REELDB_KEY="..."

4. Run:

       python ott_radar.py run
       python ott_radar.py run --add 12345     # a title you verified that TMDB missed
       python ott_radar.py compare tt0133093   # OMDb vs ReelDB
       python -m unittest -v                   # tests, no keys needed

## Slides

    python3 poster.py          # verified titles
    python3 poster.py --draft  # preview everything

Slides show four titles per image, including language and the known Indian
streaming provider. Cinema releases are labeled **In cinemas**; an unknown OTT
provider is labeled **OTT platform TBA** rather than guessed. The carousel keeps
already released titles separate from releases in the next seven days.

## Output (`output/`)

- `releases.csv`: every title, with the source of each value and a `review` note
- `caption.txt`: only titles with no review note
- `releases.json`: the same data for later automation

## GitHub Actions publishing

`FilmiDrop` is scheduled to publish every Thursday at **5:30 PM IST**
(12:00 UTC), starting January 7, 2027. Scheduled runs publish automatically;
manual runs still offer `check`, `preview`, and `publish`. Use `preview` to
inspect a carousel without posting.

In repository **Settings → Secrets and variables → Actions**, set:

- `IG_TOKEN`: a currently valid token for the selected Instagram API login.
- `IG_USER_ID`: the Instagram professional account ID from
  `instagram_business_account.id` (not the Facebook user or Page ID).

Run **Actions → FilmiDrop → Run workflow** with `preview` first; choose `publish`
only when the generated carousel is correct. The publish action creates a real
Instagram post. Graph Explorer user tokens can expire, so refresh the secret
when the token check fails. Scheduled publishing will fail if `IG_TOKEN` expires
or no longer has the required permissions.

## Fallbacks

| Failure | Behaviour |
|---|---|
| Timeout, 429, server error | 3 tries, then old cached copy, flagged |
| Bad key or daily limit | That source is skipped for the run |
| OMDb value missing | ReelDB fills it, if a key is set |
| No rating anywhere | "Rating unavailable", never guessed |
| No platform in TMDB | ReelDB fallback, if configured; flagged for review |
| TMDB discovery down | Stops and writes nothing (unless `--add`) |

## Limits

- Series: new series only, not new seasons. Upcoming series: Indian only.
- Upcoming dates can change.
- Upcoming releases cover tomorrow through the following seven days, cinema and OTT.
  Unreleased titles show no rating.
- A platform listed today does not prove the title arrived there this week.
  Check the platform's announcement before posting.
- ReelDB's provider format is unverified; test it with a real key.
- The `FilmiDrop` GitHub Actions workflow supports token checks, previews, and
  Instagram carousel publishing. Publishing commits the generated slides and
  caption to this public repository so Instagram can fetch the images. Keep API
  keys and tokens in GitHub Actions repository secrets only.
- For the workflow, `IG_USER_ID` must be the Instagram professional account ID
  (`instagram_business_account.id`), not the Facebook profile ID or Page ID.
  `IG_TOKEN` must be a valid token for the matching Instagram Graph API login.
