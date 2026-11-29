"""Phase 16: news module - pluggable sources, RSS/Atom parsing, EDGAR behind SEC_USER_AGENT, licensed sources off
without a key, tagging, client linking and filters. All network calls are mocked."""
import json
import os
import shutil
import tempfile
import unittest

import helpers  # noqa: F401
from apibase import Env
from folionyx import api, news
from folionyx.news import sources as S
from folionyx.transport import MockTransport

ATOM = """<?xml version="1.0" encoding="utf-8"?><feed xmlns="http://www.w3.org/2005/Atom"><title>EXAMPLE</title>
<entry><id>tag:gov.uk,1</id><title>HMRC: EXAMPLE change to VAT late payment penalties</title><link rel="alternate" href="https://www.gov.uk/example"/>
<updated>2026-11-28T10:00:00Z</updated><summary type="html">&lt;p&gt;EXAMPLE summary&lt;/p&gt;</summary></entry>
<entry><id>tag:gov.uk,2</id><title>Companies House: identity verification EXAMPLE update</title><link href="https://www.gov.uk/example2"/><updated>2026-11-27T10:00:00Z</updated></entry></feed>"""
RSS = """<rss version="2.0"><channel><title>EXAMPLE</title><item><title>Commission EXAMPLE proposal on ViDA e-invoicing in Poland (KSeF)</title>
<link>https://ec.europa.eu/example</link><guid>ec-1</guid><pubDate>Fri, 27 Nov 2026 09:00:00 +0100</pubDate><description>EXAMPLE</description></item></channel></rss>"""
SUBMISSIONS = {"cik": "0000000001", "name": "EXAMPLE CORP", "filings": {"recent": {"accessionNumber": ["0000000001-26-000001"], "form": ["10-Q"],
               "filingDate": ["2026-11-10"], "reportDate": ["2026-09-30"], "primaryDocument": ["example-10q.htm"]}}}


class News(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="folionyx-news-")
        self.archive = os.path.join(self.root, "archive")
        for slug, meta in (("example-uk-ltd", {"name": "EXAMPLE UK Ltd", "entity": {"country": "GB"}}),
                           ("example-pl", {"name": "EXAMPLE PL sp. z o.o.", "entity": {"country": "PL"}})):
            os.makedirs(os.path.join(self.archive, slug))
            with open(os.path.join(self.archive, slug, "CLIENT.json"), "w") as f:
                json.dump(meta, f)
        self.mock = MockTransport({("GET", "gov.uk/search/news-and-communications.atom"): (200, ATOM), ("GET", "presscorner"): (200, RSS),
                                   ("GET", "browse-edgar"): (200, "<feed xmlns=\"http://www.w3.org/2005/Atom\"></feed>"),
                                   ("GET", "data.sec.gov/submissions"): (200, SUBMISSIONS)})
        api.TRANSPORT = self.mock

    def tearDown(self):
        api.TRANSPORT = None
        shutil.rmtree(self.root, ignore_errors=True)

    def test_parse_and_tag(self):
        items = news.parse_feed(ATOM)
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["summary"], "EXAMPLE summary")
        j, t = news.tag(items[0], S.by_id("govuk_hmrc_news"))
        self.assertIn("GB", j)
        self.assertTrue({"vat", "penalties"} <= set(t))
        r = news.parse_feed(RSS)[0]
        self.assertEqual(r["published"], "2026-11-27T08:00:00+00:00")
        self.assertEqual(news.tag(r, S.by_id("ec_press"))[0], ["EU", "PL"])
        with self.assertRaises(ValueError):
            news.parse_feed('<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><rss><channel></channel></rss>')

    def test_refresh_links_clients_and_filters(self):
        res = {r["source"]: r for r in news.refresh(self.archive, self.mock, only=["govuk_hmrc_news", "ec_press"], env={}, pause=0)}
        self.assertEqual(res["govuk_hmrc_news"]["added"], 2)
        again = news.refresh(self.archive, self.mock, only=["govuk_hmrc_news"], env={}, pause=0)
        self.assertEqual(again[0]["added"], 0)                         # de-duplicated
        uk = news.query(self.archive, client="example-uk-ltd")["items"]
        self.assertEqual(len(uk), 2)
        pl = news.query(self.archive, client="example-pl")["items"]
        self.assertEqual([i["source"] for i in pl], ["ec_press"])      # PL is an EU member
        self.assertEqual(len(news.query(self.archive, topic="e_invoicing")["items"]), 1)
        self.assertEqual(len(news.query(self.archive, jurisdiction="GB", q="identity")["items"]), 1)

    def test_edgar_requires_declared_user_agent(self):
        r = news.refresh(self.archive, self.mock, only=["sec_edgar"], env={}, pause=0)
        self.assertEqual(r[0]["status"], "skipped")
        self.assertIn("SEC_USER_AGENT", r[0]["reason"])
        self.assertEqual(self.mock.calls, [])
        ua = "EXAMPLE Practice ops@example.invalid"
        r = news.refresh(self.archive, self.mock, only=["sec_edgar"], env={"SEC_USER_AGENT": ua}, ciks=["1"], pause=0)
        self.assertEqual(r[0]["status"], "ok")
        self.assertTrue(all(c["headers"]["User-Agent"] == ua for c in self.mock.calls))
        self.assertTrue(any(c["url"].endswith("CIK0000000001.json") for c in self.mock.calls))
        item = news.query(self.archive, source="sec_edgar")["items"][0]
        self.assertIn("10-Q", item["title"])
        self.assertIn("US", item["jurisdictions"])

    def test_licensed_and_unverified_sources_stay_off(self):
        st = {s["id"]: s for s in S.public_view(env={})}
        for sid in ("ft_api", "bloomberg", "law360", "lexisnexis", "argus", "platts", "gulf_news", "nikkei", "scmp", "yahoo_finance", "ft_rss"):
            self.assertFalse(st[sid]["enabled"], sid)
        on = {s["id"]: s for s in S.public_view(env={"BLOOMBERG_LICENCE_KEY": "EXAMPLE-not-a-key"})}
        self.assertFalse(on["bloomberg"]["enabled"])                  # key alone is not a connector
        self.assertNotIn("EXAMPLE-not-a-key", json.dumps(on))          # credentials never echoed
        self.assertTrue(S.state(S.by_id("yahoo_finance"), {"FOLIONYX_NEWS_ENABLE_YAHOO": "1"})[0])
        r = news.refresh(self.archive, self.mock, only=["bloomberg", "ft_rss"], env={"BLOOMBERG_LICENCE_KEY": "x"}, pause=0)
        self.assertEqual({x["status"] for x in r}, {"skipped"})
        self.assertEqual(self.mock.calls, [])

    def test_api_routes(self):
        with Env(SEC_USER_AGENT=None):
            out = api.post(self.archive, "/api/news/refresh", {"confirm": True, "sources": ["govuk_hmrc_news"]}, 0)[1]
        self.assertEqual(out["results"][0]["added"], 2)
        api.post(self.archive, "/api/news/watch", {"confirm": True, "who": "EXAMPLE Tester", "slug": "example-pl", "term": "identity verification"}, 0)
        items = api.get(self.archive, "/api/news", {"client": ["example-pl"]}, 0)[1]["items"]
        self.assertEqual(items[0]["clients"][0]["why"].split()[0], "mentions")
        self.assertEqual(len(api.get(self.archive, "/api/news/sources", {}, 0)[1]["sources"]), len(S.SOURCES))
        with self.assertRaises(api.ApiError):
            api.post(self.archive, "/api/news/watch", {"confirm": True, "slug": "example-pl", "term": "x"}, 0)
        self.assertTrue(os.path.exists(os.path.join(self.root, "app", "data", "news.sqlite")))

    def test_imf_feed_and_override_limited_to_imf_hosts(self):
        src = S.by_id("imf")
        self.assertTrue(S.state(src, {})[0])
        self.assertEqual(S.feed_url(src, {}), "https://mediacenter.imf.org/rss")
        self.assertEqual(S.feed_url(src, {"FOLIONYX_IMF_FEED_URL": "https://www.imf.org/en/News/RSS"}), "https://www.imf.org/en/News/RSS")
        self.assertEqual(S.feed_url(src, {"FOLIONYX_IMF_FEED_URL": "https://evil.example/rss"}), "https://mediacenter.imf.org/rss")
        self.mock.routes[("GET", "mediacenter.imf.org")] = (200, RSS.replace("ec-1", "imf-1"))
        r = news.refresh(self.archive, self.mock, only=["imf"], env={}, pause=0)
        self.assertEqual(r[0]["added"], 1)

    def test_auto_refresh_off_unless_configured(self):
        self.assertIsNone(news.start_auto_refresh(self.archive, lambda: self.mock, env={}))

    def test_gulf_energy_and_asia_licensed_connectors_listed(self):
        ids = {s["id"]: s for s in S.SOURCES}
        for sid in ("argus", "platts", "gulf_news", "nikkei", "scmp", "ft_api", "bloomberg", "law360", "lexisnexis"):
            self.assertEqual(ids[sid]["kind"], "licensed")
            self.assertTrue(ids[sid]["licence_env"].endswith("_LICENCE_KEY"))


if __name__ == "__main__":
    unittest.main()
