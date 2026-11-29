"""News source registry. Sources are data: adding one is a dict entry, not code.

kinds:
  feed      - public RSS / Atom feed published by the owner for subscription (headline, link, the feed's own summary)
  edgar     - SEC EDGAR; requires SEC_USER_AGENT (your organisation name and contact email - SEC fair-access policy)
  licensed  - paid / licensed publishers. Disabled until the licence key env var is set; even then only an official
              API under a signed licence may be used. No scraping, no paywall bypass, no article bodies.
Statuses follow SOURCES.md: terms that have not been checked are PENDING and such sources stay off unless you opt in.
"""
import os

SOURCES = [
    {"id": "govuk_hmrc_news", "name": "GOV.UK - HMRC news and communications", "kind": "feed", "format": "atom",
     "url": "https://www.gov.uk/search/news-and-communications.atom?organisations%5B%5D=hm-revenue-customs",
     "jurisdictions": ["GB"], "topics": ["tax"], "terms": "Open Government Licence v3.0 (GOV.UK footer, checked 29 Nov 2026)", "terms_status": "CONFIRMED",
     "source": "news_govuk_atom", "default_enabled": True},
    {"id": "govuk_hmrc_org", "name": "GOV.UK - HM Revenue & Customs organisation feed", "kind": "feed", "format": "atom",
     "url": "https://www.gov.uk/government/organisations/hm-revenue-customs.atom",
     "jurisdictions": ["GB"], "topics": ["tax"], "terms": "Open Government Licence v3.0", "terms_status": "CONFIRMED", "source": "news_govuk_atom", "default_enabled": True},
    {"id": "govuk_companies_house", "name": "GOV.UK - Companies House organisation feed", "kind": "feed", "format": "atom",
     "url": "https://www.gov.uk/government/organisations/companies-house.atom",
     "jurisdictions": ["GB"], "topics": ["company_law"], "terms": "Open Government Licence v3.0", "terms_status": "CONFIRMED", "source": "news_govuk_atom", "default_enabled": True},
    {"id": "ec_press", "name": "European Commission - Press corner", "kind": "feed", "format": "rss",
     "url": "https://ec.europa.eu/commission/presscorner/api/rss?language=en",
     "jurisdictions": ["EU"], "topics": [], "terms": "Commission reuse policy - not yet checked (PENDING); headline and link only",
     "terms_status": "PENDING", "source": "news_ec_press", "default_enabled": True},
    {"id": "eurlex", "name": "EUR-Lex RSS (feed 162)", "kind": "feed", "format": "rss", "url": "https://eur-lex.europa.eu/EN/display-feed.rss?rssId=162",
     "jurisdictions": ["EU"], "topics": ["legislation"], "terms": "EUR-Lex reuse notice - not yet checked (PENDING); headline and link only",
     "terms_status": "PENDING", "source": "news_eurlex_rss", "default_enabled": True},
    {"id": "sec_edgar", "name": "SEC EDGAR - current filings and company submissions", "kind": "edgar",
     "url": "https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&output=atom", "submissions_url": "https://data.sec.gov/submissions/CIK%010d.json",
     "jurisdictions": ["US"], "topics": ["securities"], "terms": "SEC fair access: declared User-Agent, at most 10 requests per second. Endpoint URLs not fetched from the build machine (SEC returns 403 without a declared User-Agent) - confirm on first run (PENDING).",
     "terms_status": "CONFIRMED", "source": "us_edgar_access", "requires_env": "SEC_USER_AGENT", "default_enabled": True},
    {"id": "imf", "name": "IMF Media Center (press briefings and news)", "kind": "feed", "format": "rss", "url": "https://mediacenter.imf.org/rss",
     "url_env": "FOLIONYX_IMF_FEED_URL", "url_env_hosts": ["www.imf.org", "mediacenter.imf.org"],
     "jurisdictions": ["GLOBAL"], "topics": ["macro"],
     "terms": "Official IMF Media Center RSS (fetched and parsed 29 Nov 2026; www.imf.org RSS returned 403 from the build machine). Reuse terms not yet read - PENDING; headline and link only. Set FOLIONYX_IMF_FEED_URL to use another imf.org feed.",
     "terms_status": "PENDING", "source": "news_imf_media", "default_enabled": True},
    {"id": "yahoo_finance", "name": "Yahoo Finance headline RSS", "kind": "feed", "format": "rss",
     "url": "https://feeds.finance.yahoo.com/rss/2.0/headline?s={ticker}&region=US&lang=en-US", "jurisdictions": ["US"], "topics": ["markets"],
     "terms": "Personal-use terms not reviewed for commercial use - PENDING. Opt in with FOLIONYX_NEWS_ENABLE_YAHOO=1 after checking the terms.",
     "terms_status": "PENDING", "source": None, "optin_env": "FOLIONYX_NEWS_ENABLE_YAHOO", "default_enabled": False, "per_ticker": True},
    {"id": "ft_rss", "name": "Financial Times - headlines RSS", "kind": "feed", "format": "rss", "url": "https://www.ft.com/rss/home/international",
     "jurisdictions": ["GLOBAL"], "topics": ["markets"], "terms": "FT terms for RSS reuse not reviewed - PENDING. Headlines and links only; articles are paywalled and never fetched. Opt in with FOLIONYX_NEWS_ENABLE_FT_RSS=1.",
     "terms_status": "PENDING", "source": None, "optin_env": "FOLIONYX_NEWS_ENABLE_FT_RSS", "default_enabled": False},
]

LICENSED = [
    ("ft_api", "Financial Times (FT content API / licence)", "FT_LICENCE_KEY", ["GLOBAL"], "Content licence with the FT for business use; API access and permitted display defined by the licence."),
    ("bloomberg", "Bloomberg (Data License / Terminal / B-PIPE)", "BLOOMBERG_LICENCE_KEY", ["GLOBAL"], "Enterprise data licence; redistribution limits; terminal content may not be re-published."),
    ("law360", "Law360 (LexisNexis)", "LAW360_LICENCE_KEY", ["US", "GB"], "Subscription and API terms from LexisNexis; legal news is paywalled."),
    ("lexisnexis", "LexisNexis (Nexis / Lexis+ APIs)", "LEXISNEXIS_LICENCE_KEY", ["GLOBAL"], "Nexis Data+ or Lexis API licence; per-seat or per-document terms."),
    ("argus", "Argus Media (energy and commodity prices)", "ARGUS_LICENCE_KEY", ["GLOBAL", "GULF"], "Price-data licence; assessments are proprietary."),
    ("platts", "S&P Global Commodity Insights (Platts)", "PLATTS_LICENCE_KEY", ["GLOBAL", "GULF"], "Platts data licence via S&P Global APIs."),
    ("gulf_news", "Gulf News", "GULFNEWS_LICENCE_KEY", ["AE", "GULF"], "Syndication terms not reviewed; an official headline feed has not been verified."),
    ("nikkei", "Nikkei / Nikkei Asia", "NIKKEI_LICENCE_KEY", ["JP", "ASIA"], "Subscription and corporate licence; paywalled."),
    ("scmp", "South China Morning Post", "SCMP_LICENCE_KEY", ["HK", "CN", "ASIA"], "Syndication / corporate licence; paywalled."),
]
for _id, _name, _env, _j, _terms in LICENSED:
    SOURCES.append({"id": _id, "name": _name, "kind": "licensed", "url": None, "jurisdictions": _j, "topics": [], "licence_env": _env,
                    "terms": _terms, "terms_status": "PENDING", "source": None, "default_enabled": False})


def feed_url(s, env=None):
    """The source URL, or an override from the environment restricted to the source's own hosts."""
    env = os.environ if env is None else env
    o = (env.get(s.get("url_env") or "") or "").strip()
    if o:
        from urllib.parse import urlparse
        u = urlparse(o)
        if u.scheme == "https" and u.hostname in (s.get("url_env_hosts") or []):
            return o
    return s.get("url")


def by_id(sid):
    for s in SOURCES:
        if s["id"] == sid:
            return s
    raise KeyError(sid)


def state(s, env=None):
    """(enabled, reason). Credentials are read from the environment only and never returned."""
    env = os.environ if env is None else env
    if s["kind"] == "licensed":
        if not env.get(s["licence_env"]):
            return False, "Disabled: needs a licence. Set %s once a licence is signed." % s["licence_env"]
        return False, "Licence key present, but no connector is built yet: the vendor's official API specification must be supplied under the licence (PENDING)."
    if not s.get("url"):
        return False, s["terms"]
    if s.get("optin_env") and env.get(s["optin_env"]) != "1":
        return False, "Off until you review the terms and set %s=1" % s["optin_env"]
    if s.get("requires_env") and not (env.get(s["requires_env"]) or "").strip():
        return False, "Set %s to 'Your organisation name contact@yourdomain' (SEC fair-access policy)" % s["requires_env"]
    return True, "Enabled"


def public_view(env=None):
    out = []
    for s in SOURCES:
        on, why = state(s, env)
        v = {k: s.get(k) for k in ("id", "name", "kind", "url", "jurisdictions", "topics", "terms", "terms_status", "source", "licence_env", "optin_env", "requires_env")}
        v.update(enabled=on, reason=why)
        out.append(v)
    return out
