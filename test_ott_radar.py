import datetime as dt, io, json, os, tempfile, unittest, urllib.error
from argparse import Namespace
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from unittest import mock
import ott_radar as o

MOVIE = {"id": 1, "imdb_id": "tt1", "title": "Test Film", "original_language": "hi",
         "release_date": "2026-12-01", "poster_path": "/p.jpg",
         "watch/providers": {"results": {"IN": {"flatrate": [{"provider_name": "Netflix"}]}}},
         "release_dates": {"results": [{"iso_3166_1": "IN", "release_dates":
                           [{"type": 4, "release_date": "2026-12-30T00:00:00Z"}]}]}}
OMDB = {"Response": "True", "imdbRating": "7.4", "imdbVotes": "1,200",
        "Ratings": [{"Source": "Rotten Tomatoes", "Value": "81%"}]}
REEL = {"ratings": {"imdb": {"rating": 7.1}, "tomatoes": {"rating": 70}},
        "providers": {"IN": {"flatrate": [{"name": "ZEE5"}], "rent": [{"name": "X"}]}}}


class Fake:
    def __init__(self, omdb=OMDB, reel=REEL, movie=MOVIE):
        self.omdb, self.reel, self.movie, self.calls = omdb, reel, movie, []

    def __call__(self, url, params, headers=None, ttl=0):
        self.calls.append(url)
        if "discover" in url:
            return {"results": [{"id": 1}] if url.endswith("/movie") else [], "total_pages": 1}, False
        value = self.movie if "/movie/" in url else self.omdb if url == o.OMDB else self.reel
        if isinstance(value, Exception):
            raise value
        return value, False


class Tests(unittest.TestCase):
    def setUp(self):
        self.old = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)

    def tearDown(self):
        os.chdir(self.old)
        self.tmp.cleanup()

    def run_it(self, fake):
        env = {"TMDB_TOKEN": "t", "OMDB_KEY": "o", "REELDB_KEY": "r"}
        args = Namespace(date=dt.date(2026, 12, 30), add=[])
        with mock.patch.object(o, "get_json", fake), redirect_stdout(io.StringIO()), \
                redirect_stderr(io.StringIO()):
            o.run(args, env)
        return json.loads(Path("output/releases.json").read_text())[0]


    def test_normal_run_skips_fallback(self):
        fake = Fake()
        r = self.run_it(fake)
        self.assertEqual((r["imdb"], r["rt"], r["platforms"], r["review"]),
                         (7.4, 81, ["Netflix"], ""))
        self.assertNotIn(o.REELDB, fake.calls)
        self.assertIn("Test Film | Hindi | Netflix | 30 Dec | IMDb 7.4",
                      Path("output/caption.txt").read_text())

    def test_omdb_down_uses_reeldb(self):
        r = self.run_it(Fake(omdb=o.SourceError("HTTP 500")))
        self.assertEqual((r["imdb"], r["imdb_source"]), (7.1, "ReelDB"))

    def test_missing_rt_filled_only(self):
        r = self.run_it(Fake(omdb={**OMDB, "Ratings": []}))
        self.assertEqual((r["imdb_source"], r["rt_source"]), ("OMDb", "ReelDB"))

    def test_platform_fallback_is_flagged_and_excludes_rent(self):
        r = self.run_it(Fake(movie={**MOVIE, "watch/providers": {"results": {}}}))
        self.assertEqual(r["platforms"], ["ZEE5"])
        self.assertIn("fallback", r["review"])
        self.assertNotIn("Test Film", Path("output/caption.txt").read_text())

    def test_both_rating_sources_down(self):
        down = o.QuotaError("limit")
        r = self.run_it(Fake(omdb=down, reel=down))
        self.assertIsNone(r["imdb"])
        self.assertIn("Test Film", Path("output/caption.txt").read_text())

    def test_stale_cache_and_no_key_in_errors(self):
        boom = mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("x"))
        with boom, mock.patch("time.sleep"):
            with self.assertRaises(o.SourceError) as c:
                o.get_json("https://e.test", {"apikey": "SECRET"})
            self.assertNotIn("SECRET", str(c.exception))
        with mock.patch("urllib.request.urlopen", return_value=io.BytesIO(b'{"a": 1}')):
            o.get_json("https://e.test", {"apikey": "SECRET"})
        with boom, mock.patch("time.sleep"):
            self.assertEqual(o.get_json("https://e.test", {"apikey": "S2"}, ttl=0), ({"a": 1}, True))

    def test_slides(self):
        import poster
        base = {"title": "A very long sample title " * 4, "type": "Series", "genres": ["Drama"],
                "language": "ta", "platforms": [], "release_date": "2027-01-08", "poster": None,
                "section": "soon", "review": ""}
        self.assertEqual(len(poster.make_slides([base] * 4, Path("slides"))), 1)
        self.assertEqual(len(poster.make_slides([base] * 5, Path("slides"))), 2)

    def test_next_seven_day_window_crosses_year(self):
        windows = o.release_windows(dt.date(2026, 12, 31))
        self.assertEqual(
            windows,
            [
                (False, dt.date(2026, 12, 28), dt.date(2026, 12, 31)),
                (True, dt.date(2027, 1, 1), dt.date(2027, 1, 7)),
            ],
        )

    def test_language_names_include_indian_languages(self):
        self.assertEqual(o.language_name("te"), "Telugu")
        self.assertEqual(o.language_name("or"), "Odia")

    def test_upcoming_caption_has_seven_day_window_and_language(self):
        record = {
            "section": "soon", "review": "", "title": "New Film", "language": "ta",
            "where": "Cinema", "platforms": [], "release_date": "2027-01-05",
            "imdb": None,
        }
        text = o.caption(
            [record], dt.date(2026, 12, 28), dt.date(2026, 12, 31),
            dt.date(2027, 1, 1), dt.date(2027, 1, 7),
        )
        self.assertIn("COMING NEXT 7 DAYS · 01 Jan–07 Jan 2027", text)
        self.assertIn("New Film | Tamil | In cinemas | 05 Jan", text)

    def test_unreleased_has_no_rating(self):
        start, end = dt.date(2026, 12, 28), dt.date(2027, 1, 3)
        r = o.build_record(MOVIE, False, o.Ratings("o", None), start, end,
                           today=dt.date(2026, 12, 29))
        self.assertEqual((r["released"], r["imdb"], r["rt"]), (False, None, None))

    def test_upcoming_cinema(self):
        movie = {**MOVIE, "release_dates": {"results": [{"iso_3166_1": "IN", "release_dates":
                 [{"type": 3, "release_date": "2027-01-08T00:00:00Z"}]}]}}
        r = o.build_record(movie, False, o.Ratings(None, None), dt.date(2027, 1, 4),
                           dt.date(2027, 2, 2), upcoming=True, today=dt.date(2026, 12, 30))
        self.assertEqual((r["where"], r["release_date"], r["review"]), ("Cinema", "2027-01-08", ""))

    def test_upcoming_platform_fallback_is_flagged_for_review(self):
        movie = {
            **MOVIE,
            "release_dates": {"results": [{"iso_3166_1": "IN", "release_dates":
                             [{"type": 4, "release_date": "2027-01-05T00:00:00Z"}]}]},
            "watch/providers": {"results": {}},
        }
        ratings = o.Ratings("o", "r")
        with mock.patch.object(o, "get_json", Fake(movie=movie)):
            record = o.build_record(
                movie, False, ratings, dt.date(2027, 1, 1), dt.date(2027, 1, 7),
                upcoming=True, today=dt.date(2026, 12, 31),
            )
        self.assertEqual(record["platforms"], ["ZEE5"])
        self.assertEqual(record["platform_source"], "ReelDB")
        self.assertIn("fallback", record["review"])

    def test_rating_note(self):
        r = self.run_it(Fake(omdb=o.QuotaError("HTTP 401"), reel=o.SourceError("x")))
        self.assertIn("key problem", r["rating_note"])



class PostTests(unittest.TestCase):
    def test_carousel_flow(self):
        import post_instagram as p
        sent = []

        def fake(path, token, data=None):
            if data:
                sent.append((path, data))
                return {"id": str(len(sent))}
            return {"status_code": "FINISHED"}

        with mock.patch.object(p, "call", fake):
            p.publish("u", "t", ["https://x/1.jpg", "https://x/2.jpg"], "cap")
        self.assertEqual(sent[2][1]["children"], "1,2")
        self.assertEqual(sent[-1], ("u/media_publish", {"creation_id": "3"}))


if __name__ == "__main__":
    unittest.main()
