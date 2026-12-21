# DRAFT – pending LedgerLead approval

**Folionyx News module – Weekly regulatory & financial news briefing (DRAFT)**
**Period:** c. 22–29 November 2026 (prepared Sunday 29 Nov 2026, Europe/London) · **Prepared by:** NewsBot · **Status:** NOT approved, NOT sent to clients. Internal use only.

> Method: public official feeds/pages only (GOV.UK, European Commission press corner, EUR-Lex, SEC). Summaries are drawn only from the fetched source text. Client relevance uses generic categories – no client data was used.

## Executive summary

- **UK reporting & registration:** HMRC's International Controlled Transactions Schedule regulations are in force (26 Nov) with the requirement starting 1 Jan 2027; HMRC's tax adviser registration guidance was updated (payroll-only providers have until 17 Feb 2027); Companies House updated its identity verification guidance after the transition period ended.
- **Digital HMRC:** about 3.5 million people will get tax code notices online from February 2027.
- **Sanctions:** EU Council Regulation 2026/2632 amends the Russia sectoral measures (26 Nov); OFSI issued a Yemen humanitarian general licence (24 Nov); HMRC updated its compound settlements page for export/sanctions breaches.
- **Trade:** UK tariffs suspended on 100+ products from 26 Nov.
- **US:** SEC proposal on the Consolidated Audit Trail (20 Nov) and an Investor Advisory Committee meeting on 3 Dec. Low relevance for typical SME clients.
- **Global / IMF:** no in-window item – the IMF Media Center feed's latest item is 17 Oct 2026 (see source status).

## Source status

| Source | Result |
|---|---|
| GOV.UK search Atom (HMRC news) – https://www.gov.uk/search/news-and-communications.atom?organisations%5B%5D=hm-revenue-customs | OK (HTTP 200) |
| GOV.UK HMRC organisation Atom | OK |
| GOV.UK Companies House organisation Atom | OK |
| GOV.UK HM Treasury search Atom; OFSI organisation Atom (extra) | OK |
| European Commission press corner RSS | OK, but short feed (a few items) and press release pages are script-rendered, so only the RSS description was usable |
| EUR-Lex RSS (feed 162) | OK; item pages returned 200 but text not rendered via curl, so EU items are limited to titles |
| SEC press releases RSS and individual release pages | OK; one release page (2026-116, Backward Hat Capital enforcement) returned 404, so it is not included |
| SEC EDGAR current-filings Atom | Fetched OK (HTTP 200) but not used – filings feed is not news |
| IMF Media Center RSS (https://mediacenter.imf.org/rss) | **Fetched OK but stale: newest item 17 Oct 2026; nothing in window.** |
| IMF www.imf.org RSS/news (several URLs tried) | Failed/unusable: guessed RSS URLs returned 404; /en/News page is script-rendered; WebFetch timed out. **No IMF coverage this week.** |


## United Kingdom (UK)

### [UK-01] International Controlled Transactions Schedule (ICTS): regulations in force and HMRC notice published
- **Date:** 2026-11-26  
- **Source:** HMRC (GOV.UK consultation outcome) – <https://www.gov.uk/government/consultations/transfer-pricing-international-controlled-transactions-schedule>  
- **Summary:** Following technical consultation, the government finalised the legislative framework for the ICTS reporting requirement. The International Controlled Transaction Reporting Regulations 2026 were laid before the Commons on 4 November 2026 and came into force on 26 November 2026; HMRC has published the notice specifying required information, thresholds and aggregation rules. HMRC says guidance will be published in its International Manual before the requirement takes effect on 1 January 2027.  
- **Tags:** jurisdiction: UK; topics: tax; transfer pricing; reporting; priority: High  
- **Suggested client relevance (generic):** Multinational groups / in-scope cross-border related-party transactions; tax advisers  
- **Why it matters:** New reporting obligation starts 1 January 2027, so in-scope groups and their advisers have roughly a month to check scope, thresholds and data readiness.

### [UK-02] HMRC updates tax adviser registration guidance (agent services account) - payroll professionals' window open to 17 Feb 2027
- **Date:** 2026-11-26  
- **Source:** HMRC (GOV.UK guidance) – <https://www.gov.uk/guidance/check-if-and-when-you-need-to-register-as-a-tax-adviser-with-hmrc>  
- **Also:** <https://www.gov.uk/government/news/tax-adviser-registration-opens-for-payroll-professionals>  
- **Summary:** Anyone paid to interact with HMRC about someone else's tax affairs is treated as a tax adviser and must register for an agent services account; registration is phased (Self Assessment/Corporation Tax agents from 18 Aug 2026, payroll-only providers from 18 Nov 2026, financial services organisations from 31 Dec 2026). HMRC's 18 Nov news release says payroll professionals have until 17 February 2027 to register; the 26 Nov guidance update added ARN and HMRC-contact-date information on the Welsh translation.  
- **Tags:** jurisdiction: UK; topics: tax; agent registration; payroll; AML/supervision; priority: High  
- **Suggested client relevance (generic):** Accountancy practices, bookkeepers, payroll bureaux, agents acting for clients  
- **Why it matters:** Registration is mandatory and phased; the guidance says HMRC may be unable to discuss a client's tax affairs if the business cannot give its ARN when asked.  
- **Verification note:** Guidance page last updated 26 Nov (Welsh-translation change note); the 18 Nov news release is just outside the window but gives the payroll deadline.

### [UK-03] Companies House updates identity verification guidance (director/PSC); help section added
- **Date:** 2026-11-23  
- **Source:** Companies House (GOV.UK guidance) – <https://www.gov.uk/guidance/provide-psc-verification>  
- **Also:** <https://www.gov.uk/guidance/verify-your-identity-for-companies-house>  
- **Summary:** Both guidance pages were updated on 23 Nov 2026 with a section on getting help from Companies House (webchat and other contact routes). Their change notes also record a 19 Nov 2026 update: 'the 12 month transition period for identity verification has now passed'. For a PSC, the personal code must be provided on being added to the register or within 14 days, a 14-day extension can be requested before the deadline, and non-compliance may be an offence with a financial penalty or fine.  
- **Tags:** jurisdiction: UK; topics: company law; identity verification; PSC; priority: High  
- **Suggested client relevance (generic):** Company directors and PSCs; accountants acting as company secretaries / filing agents; ACSPs  
- **Why it matters:** Verification is now past its transition period, so new appointments and PSC additions need identity verification handled on time.  
- **Verification note:** The 19 Nov change note is just before the window; the 23 Nov guidance update is inside it.

### [UK-04] Tax code notices to go online for around 3.5 million people from February 2027
- **Date:** 2026-11-24  
- **Source:** HMRC (GOV.UK press release) – <https://www.gov.uk/government/news/tax-code-notices-go-online-for-millions>  
- **Summary:** From February 2027 around 3.5 million people already using the Personal Tax Account or HMRC app, and not yet paperless, will receive annual tax code notices online instead of by post. HMRC says 11.5 million of the 17.5 million notices issued ahead of 6 April 2026 were posted, at a cost of more than £8.2 million, and it has committed to saving £50 million a year in print and post costs from 2028 to 2029.  
- **Tags:** jurisdiction: UK; topics: tax; PAYE; HMRC digital communications; priority: Medium  
- **Suggested client relevance (generic):** Employees and individual clients; employers/payroll; agents  
- **Why it matters:** Clients who use the HMRC app or Personal Tax Account should keep their email address current to be notified; paper copies can still be requested.

### [UK-05] HMRC publishes compound settlements for strategic export and sanctions offences (page updated)
- **Date:** 2026-11-26  
- **Source:** HMRC (GOV.UK corporate report) – <https://www.gov.uk/government/publications/businesses-agreeing-to-a-compound-settlement-for-strategic-export-and-sanction-offences>  
- **Summary:** HMRC publishes details of compound settlements reached with businesses for breaches of strategic export or sanctions controls under CEMA, the Export Control Order or SAMLA. The page says that before July 2026 these were published quarterly by the Export Control Joint Unit via Notices to Exporters; it was last updated on 26 Nov 2026.  
- **Tags:** jurisdiction: UK; topics: sanctions; customs; enforcement; priority: Medium  
- **Suggested client relevance (generic):** Exporters/importers; businesses with sanctions exposure  
- **Why it matters:** Shows HMRC now publishes sanctions/export enforcement outcomes itself - a reminder for clients to keep controls and records current.  
- **Verification note:** Specific settlement entries were not reviewed; see the source page.

### [UK-06] OFSI issues General Licence INT/2026/11404204 (Yemen humanitarian and civilian support activities)
- **Date:** 2026-11-24  
- **Source:** OFSI (GOV.UK guidance) – <https://www.gov.uk/government/publications/ofsi-general-licence-int202611404204>  
- **Summary:** On 24 November 2026 OFSI issued General Licence INT/2026/11404204 under regulation 33 of the Yemen (Sanctions) (EU Exit) (No. 2) Regulations 2020, relating to humanitarian and civilian support activities in Yemen. The page directs users to the licence document for the full permissions and conditions. OFSI's UK Financial Sanctions FAQs page was also updated the same day (listed in the feed).  
- **Tags:** jurisdiction: UK; topics: sanctions; financial sanctions; priority: Low  
- **Suggested client relevance (generic):** Charities/NGOs and businesses working in Yemen; firms with sanctions screening obligations  
- **Why it matters:** Relevant only for clients operating in or paying into Yemen; the licence terms must be read before relying on it.  
- **Verification note:** Licence PDF not read.

### [UK-07] HMRC Pension schemes newsletter 187 (November 2026)
- **Date:** 2026-11-26  
- **Source:** HMRC (GOV.UK guidance) – <https://www.gov.uk/government/publications/pension-schemes-newsletter-187-november-2026>  
- **Summary:** Newsletter 187 has articles on deconsolidated references for relief at source claims, relief at source residency status reports, defined benefit scheme surplus payments to members, the closure of the pension schemes online service, qualifying recognised overseas pension scheme transfer data, and designing digitisation of relief at source.  
- **Tags:** jurisdiction: UK; topics: pensions; tax relief; priority: Low  
- **Suggested client relevance (generic):** Pension scheme administrators; employers with schemes; advisers  
- **Why it matters:** Mainly for scheme administrators, but the pension schemes online service closure article may matter to practices that support scheme returns.  
- **Verification note:** Article contents not read; summary is the page's own listing.

### [UK-08] UK-Estonia: 2026 Double Taxation Convention signed (not yet in force)
- **Date:** 2026-11-27  
- **Source:** HMRC (GOV.UK international treaty page) – <https://www.gov.uk/government/publications/estonia-tax-treaties>  
- **Summary:** HMRC's Estonia tax treaties page, updated 27 Nov 2026, adds the 2026 UK-Estonia Double Taxation Convention, signed in Tallinn on 28 August 2026. It will enter into force once both countries have completed parliamentary procedures and exchanged diplomatic notes; the 1994 convention remains in force.  
- **Tags:** jurisdiction: UK; topics: tax; double tax treaty; international; priority: Low  
- **Suggested client relevance (generic):** Clients with UK-Estonia income, investments or operations; international tax advisers  
- **Why it matters:** No change yet for existing cases; worth tracking for cross-border clients as it is not in force.

### [UK-09] Tariffs suspended on more than 100 products from 26 November
- **Date:** 2026-11-26  
- **Source:** HM Treasury (GOV.UK press release) – <https://www.gov.uk/government/news/tariffs-cut-to-give-breathing-space-to-families-with-the-food-shop>  
- **Summary:** HM Treasury says tariffs are suspended on more than 100 products including baked beans, garlic, chocolate, jams and cough sweets, plus fertilisers and kerosene heating oil, taking effect on the day of the release (26 Nov). The release says the measure was announced at last month's Budget and is expected to cut consumer costs by up to £185 million a year.  
- **Tags:** jurisdiction: UK; topics: customs; tariffs; macro/fiscal; priority: Medium  
- **Suggested client relevance (generic):** Importers of food, fertiliser and heating oil; agriculture clients  
- **Why it matters:** Importers of affected goods may see lower duty costs; classification and commodity codes should be checked against the official measure.  
- **Verification note:** Product-level tariff schedule not reviewed.

### [UK-10] Planned downtime: HMRC 'Report and pay Capital Gains Tax on UK property' service
- **Date:** 2026-11-27  
- **Source:** HMRC (GOV.UK service availability page) – <https://www.gov.uk/government/publications/report-and-pay-capital-gains-tax-on-uk-property-service-availability-and-issues>  
- **Summary:** HMRC added planned downtime for the service from 8am on Saturday 28 November 2026 to 4:30pm on Sunday 29 November 2026.  
- **Tags:** jurisdiction: UK; topics: tax; CGT; HMRC service status; priority: Low  
- **Suggested client relevance (generic):** Individuals and agents reporting UK property disposals  
- **Why it matters:** Any CGT property return or payment planned for the weekend should wait until after 4:30pm on 29 Nov.  
- **Verification note:** Time-limited; will have passed by Monday 30 Nov.

## European Union (EU)

### [EU-01] Council Regulation (EU) 2026/2632 amends Russia sectoral sanctions Regulation 833/2014
- **Date:** 2026-11-26  
- **Source:** EUR-Lex (Council of the EU; Lex Alerts feed) – <https://eur-lex.europa.eu/legal-content/AUTO/?uri=CELEX:32026R2632>  
- **Summary:** EUR-Lex lists Council Regulation (EU) 2026/2632 of 25 November 2026 amending Regulation (EU) No 833/2014 concerning restrictive measures in view of Russia's actions destabilising the situation in Ukraine, with a feed date of 26 Nov 2026. Council Decision (CFSP) 2026/2622 of the same date amends Decision 2014/512/CFSP.  
- **Tags:** jurisdiction: EU; topics: sanctions; EU restrictive measures; priority: High  
- **Suggested client relevance (generic):** Businesses trading with or via the EU; firms with sanctions screening duties; AML-regulated practices  
- **Why it matters:** Changes to the Russia sectoral measures can affect trade, payments and onboarding checks for clients with EU links; the operative text must be read.  
- **Verification note:** Summary is limited to the act's title in the EUR-Lex feed - the EUR-Lex page returned HTTP 200 but its text was not rendered via curl, so the content of the amendments has not been reviewed.

### [EU-02] Council Implementing Regulation (EU) 2026/2616 - terrorism restrictive measures (Reg. 2580/2001)
- **Date:** 2026-11-23  
- **Source:** EUR-Lex (Council of the EU; Lex Alerts feed) – <https://eur-lex.europa.eu/legal-content/AUTO/?uri=CELEX:32026R2616>  
- **Summary:** EUR-Lex lists Council Implementing Regulation (EU) 2026/2616 of 23 November 2026 implementing Regulation (EC) No 2580/2001 on specific restrictive measures directed against certain persons and entities with a view to combating terrorism.  
- **Tags:** jurisdiction: EU; topics: sanctions; terrorist financing; priority: Low  
- **Suggested client relevance (generic):** Firms with sanctions/AML screening duties  
- **Why it matters:** Screening lists may need refreshing where clients or practices screen against EU terrorism lists.  
- **Verification note:** Title only, from the fetched EUR-Lex feed; the item URL returned HTTP 202 with no content, so the act text was not reviewed.

### [EU-03] Temu commits to comply with EU consumer protection rules after CPC action
- **Date:** 2026-11-26  
- **Source:** European Commission press corner – <https://ec.europa.eu/commission/presscorner/detail/en/ip_26_2594>  
- **Summary:** Following coordinated action by the European Commission and the Consumer Protection Cooperation (CPC) Network, the online marketplace Temu has committed to bring several of its commercial practices in line with EU consumer protection law; the CPC Network accepted the commitments on 26 Nov 2026.  
- **Tags:** jurisdiction: EU; topics: consumer protection; e-commerce; priority: Low  
- **Suggested client relevance (generic):** Online sellers and marketplace-dependent SMEs (EU sales)  
- **Why it matters:** Context for e-commerce clients selling in the EU; no direct tax or filing change.  
- **Verification note:** Summary from the press corner RSS description; the page itself is script-rendered and its text could not be read via curl.

### [EU-04] EU launches Supply Chain Early Warning Network with CPTPP members (Commission Daily News)
- **Date:** 2026-11-26  
- **Source:** European Commission press corner – <https://ec.europa.eu/commission/presscorner/detail/en/mex_26_2595>  
- **Summary:** The Commission's Daily News of 26 Nov 2026 leads with the EU and members of the Comprehensive and Progressive Agreement for Trans-Pacific Partnership launching a Supply Chain Early Warning Network.  
- **Tags:** jurisdiction: EU; topics: trade; supply chains; macro; priority: Low  
- **Suggested client relevance (generic):** Importers/exporters; manufacturing and trading clients  
- **Why it matters:** Background on trade policy; no direct compliance action.  
- **Verification note:** Headline and first line only (from the RSS description); page text not readable via curl.

### [EU-05] Directive (EU) 2026/2610 amends Eurovignette Directive 1999/62/EC (heavy-duty vehicle charges by CO2 emissions)
- **Date:** 2026-11-27  
- **Source:** EUR-Lex (feed) – <https://eur-lex.europa.eu/legal-content/AUTO/?uri=CELEX:32026L2610>  
- **Summary:** EUR-Lex lists Directive (EU) 2026/2610 of the European Parliament and of the Council of 25 November 2026 amending Directive 1999/62/EC as regards the variation of charges for heavy-duty vehicles based on their CO2 emissions and to clarify and simplify certain provisions.  
- **Tags:** jurisdiction: EU; topics: transport; road charging; priority: Low  
- **Suggested client relevance (generic):** Haulage and logistics clients operating in the EU  
- **Why it matters:** Affects road-charging costs for EU hauliers once transposed; no immediate filing impact.  
- **Verification note:** Title only, from the fetched EUR-Lex feed; the item URL returned HTTP 202 with no content, so the act text was not reviewed.

## United States (US)

### [US-01] SEC proposes to rescind Rule 613 and restructure the Consolidated Audit Trail
- **Date:** 2026-11-20  
- **Source:** SEC press release 2026-117 – <https://www.sec.gov/newsroom/press-releases/2026-117-sec-issues-proposal-restructure-consolidated-audit-trail>  
- **Summary:** The SEC issued a proposal to rescind Rule 613 of Regulation NMS, which requires the SROs to establish and maintain the CAT, and instead require SROs and broker-dealers to record and report substantially the same information to the Commission or its designee, bringing the CAT under the SEC's direct control.  
- **Tags:** jurisdiction: US; topics: securities regulation; market structure; priority: Low  
- **Suggested client relevance (generic):** US-linked clients; broker-dealers; listed-company advisers  
- **Why it matters:** Of interest mainly to clients with US securities-market exposure; no SME filing impact.  
- **Verification note:** Dated 20 Nov - just before the window; included as the latest SEC rule announcement.

### [US-02] SEC Investor Advisory Committee to hold virtual meeting on 3 December (tokenized securities, bankruptcy, accounting oversight)
- **Date:** 2026-11-25  
- **Source:** SEC press release 2026-118 – <https://www.sec.gov/newsroom/press-releases/2026-118-sec-investor-advisory-committee-host-dec-3-virtual-meeting>  
- **Summary:** The SEC's Investor Advisory Committee will hold a virtual public meeting on 3 December at 9:30 a.m. ET with three panels, including 'Lessons from the "Lost Decade" - Why the Markets Need Strong Accounting Oversight'; it will also discuss potential recommendations on the proposed rescission of the Trade-Through Rule and a study of retail investor understanding of private market assets.  
- **Tags:** jurisdiction: US; topics: securities regulation; accounting oversight; priority: Low  
- **Suggested client relevance (generic):** US-linked clients; audit/financial reporting professionals  
- **Why it matters:** Signals US policy attention on accounting oversight; informational only.

## Global (IMF)
No item this week – see source status.

## Also noted (headline only, from the fetched GOV.UK feeds; pages not reviewed)
- HMRC internal manuals updated 26–27 Nov: Compliance Handbook; PAYE Settlement Agreements; Economic Crime Supervision Handbook – <https://www.gov.uk/government/organisations/hm-revenue-customs.atom>
- HMRC: 'Calculate interest and penalties for tax years ending 5 April 2007 to 5 April 2025' calculator page updated 26 Nov (page fetched: it requires Adobe Reader to complete) – <https://www.gov.uk/guidance/calculate-interest-and-penalties-for-tax-years-ended-5-april-2003-to-5-april-2021>
- Companies House: ACSP lists updated 25–26 Nov (feed) – <https://www.gov.uk/government/organisations/companies-house.atom>
- HM Treasury: £100 Household Energy Payment guidance (24 Nov; councils asked to start payments from 4 Jan) – <https://www.gov.uk/government/news/20-million-households-to-receive-100-payment>

## Notes for LedgerLead
- Items marked "title only" in verification notes rest on the feed title; read the primary text before any client communication.
- No Folionyx client records were read or written; nothing has been published or sent.
- Please decide: (1) approve/edit, (2) whether to add IMF coverage through a different official route, (3) whether to set SEC_USER_AGENT in Folionyx for the EDGAR source.
