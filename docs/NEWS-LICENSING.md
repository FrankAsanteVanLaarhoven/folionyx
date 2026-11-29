# Folionyx news module — sources and licensing (phase 16)

Folionyx shows only **headline, link and the feed's own short summary** from sources it may use. It never scrapes web
pages, never fetches article bodies and never works around a paywall. Sources are data in
`app/folionyx/news/sources.py`; whether each one is on, and why, is shown on the News page and at `/api/news/sources`.
Live check on 29 Nov 2026: GOV.UK (3 feeds, 60 items), European Commission (10), EUR-Lex (100) and IMF (30) were all fetched and parsed. Feeds refresh on demand from the News page, or every `FOLIONYX_NEWS_AUTO_REFRESH_MINUTES` minutes (minimum 15; off by default) while the server runs. Items are stored in `app/data/news.sqlite`, tagged by jurisdiction and topic, and linked to clients by the client's
country (and EU membership) or by watch terms.

| Source | How | Default | What is needed | Terms status |
| --- | --- | --- | --- | --- |
| GOV.UK — HMRC news, HMRC and Companies House organisation feeds | Atom | On | Nothing | CONFIRMED: Open Government Licence v3.0 (GOV.UK footer, checked 29 Nov 2026) |
| European Commission press corner | RSS | On (headline + link) | Nothing | PENDING: Commission reuse policy not yet read |
| EUR-Lex legislative acts (feed 162) | RSS | On (headline + link) | Nothing | PENDING: EUR-Lex reuse notice not yet read |
| SEC EDGAR — current filings and company submissions (`data.sec.gov`) | Atom / JSON | On only when `SEC_USER_AGENT` is set | `SEC_USER_AGENT="<organisation> <contact email>"`. The SEC fair-access policy requires a declared User-Agent and at most 10 requests a second (Folionyx pauses 0.15 s between requests). Watch `CIK:##########` to follow a company. | CONFIRMED policy (SOURCES `us_edgar_access`). Endpoint URLs return 403 without a User-Agent, so they are confirmed on first run (PENDING). |
| IMF Media Center (press briefings and news) | RSS `https://mediacenter.imf.org/rss` (fetched and parsed live on 29 Nov 2026) | On (headline + link) | Nothing; `FOLIONYX_IMF_FEED_URL` may point at another imf.org feed (www.imf.org RSS returned 403 from the build machine) | PENDING: IMF reuse terms not yet read |
| Yahoo Finance headline RSS | RSS per ticker | Off | Review Yahoo's terms for commercial use, then set `FOLIONYX_NEWS_ENABLE_YAHOO=1`; watch `TICKER:XYZ` | PENDING |
| Financial Times headlines RSS | RSS | Off | Review FT's RSS terms, then set `FOLIONYX_NEWS_ENABLE_FT_RSS=1`. Articles are paywalled and never fetched. | PENDING |
| FT content licence (API) | Licensed API | Off | Licence with the FT, then `FT_LICENCE_KEY` and a connector built to the FT's API specification | PENDING |
| Bloomberg (Data License / B-PIPE / Terminal) | Licensed | Off | Enterprise licence; `BLOOMBERG_LICENCE_KEY` plus a connector | PENDING |
| Law360 | Licensed | Off | Subscription / API terms (LexisNexis); `LAW360_LICENCE_KEY` | PENDING |
| LexisNexis (Nexis Data+ / Lexis APIs) | Licensed | Off | API licence; `LEXISNEXIS_LICENCE_KEY` | PENDING |
| Argus Media (energy and Gulf oil prices) | Licensed | Off | Price-data licence; `ARGUS_LICENCE_KEY` | PENDING |
| S&P Global Commodity Insights (Platts) | Licensed | Off | Data licence; `PLATTS_LICENCE_KEY` | PENDING |
| Gulf News | Licensed | Off | Syndication terms; no official headline feed verified; `GULFNEWS_LICENCE_KEY` | PENDING |
| Nikkei / Nikkei Asia | Licensed | Off | Corporate licence; `NIKKEI_LICENCE_KEY` | PENDING |
| South China Morning Post | Licensed | Off | Syndication / corporate licence; `SCMP_LICENCE_KEY` | PENDING |

The descriptions of the licensed products above are general descriptions, not readings of each vendor's terms. Before
any of these is switched on, Frank needs to:

1. Sign the vendor's licence for business use, covering display to staff and, if wanted, to clients.
2. Get the vendor's official API specification and credentials. Credentials go in environment variables only, never in files.
3. Have a connector written to that specification. A licence key alone does **not** switch a source on: the code reports
   "licence key present, connector not built yet".

## Asia and Gulf coverage

No official free feed for Asian markets or Gulf oil news was verified in this phase. Coverage there depends on the licensed
sources above (Nikkei, SCMP, Argus, Platts, Gulf News) or on official regulator feeds still to be researched (for example
MAS, HKMA, SAMA, the UAE Ministry of Finance). These are on the roadmap.
