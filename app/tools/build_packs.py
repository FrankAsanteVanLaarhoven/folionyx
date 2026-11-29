"""Write the jurisdiction packs (app/folionyx/data/packs/*.json) and the pack source list.

The JSON files are the source of truth that the engine reads. This script only exists so the
packs can be regenerated in one go and reviewed side by side. Every fact carries a status
(CONFIRMED / ANNOUNCED / PROPOSED / DERIVED / STATUTORY / PENDING) and, unless it is PENDING,
a source id that resolves to an official page in _sources.json (also listed in SOURCES.md).
PENDING facts carry value null - they are never guessed.

Run:  python3 app/tools/build_packs.py
"""
import json, os

ACCESSED = "2026-11-29"
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "folionyx", "data", "packs")

# ------------------------------------------------------------------ sources (official only)
S = {}
def src(key, n, title, url, how="fetched"):
    S[key] = {"n": n, "title": title, "url": url, "accessed": ACCESSED, "how": how}

# existing SOURCES.md entries reused by the UK pack
for n, t, u in [
    (4, "Companies House - Preparing and filing Companies House accounts (size thresholds, deadlines)", "https://www.gov.uk/government/publications/filing-your-companies-house-accounts"),
    (7, "GOV.UK - VAT rates", "https://www.gov.uk/vat-rates"),
    (12, "GOV.UK - Accounts and tax returns for private limited companies", "https://www.gov.uk/prepare-file-annual-accounts-for-limited-company"),
    (13, "GOV.UK - Pay your Corporation Tax bill", "https://www.gov.uk/pay-corporation-tax"),
    (14, "GOV.UK - Confirmation statement", "https://www.gov.uk/running-a-limited-company/confirmation-statement"),
    (15, "Companies House accounts guidance - private 9 months, public 6 months", "https://www.gov.uk/government/publications/filing-your-companies-house-accounts"),
    (16, "SI 2008/410 Large and Medium-sized Companies Regulations", "https://www.legislation.gov.uk/uksi/2008/410"),
    (17, "SI 2008/409 Small Companies Regulations", "https://www.legislation.gov.uk/uksi/2008/409"),
    (18, "FRC - FRS 105", "https://www.frc.org.uk/"),
    (19, "IAS 1 Presentation of Financial Statements", "https://www.ifrs.org/"),
    (25, "GOV.UK - When to register for VAT (threshold 90,000 GBP); Sending a VAT Return", "https://www.gov.uk/vat-registration/when-to-register"),
    (26, "GOV.UK - Pay employers' PAYE (22nd electronic)", "https://www.gov.uk/pay-paye-tax"),
    (27, "GOV.UK - CIS contractor monthly returns (19th)", "https://www.gov.uk/what-you-must-do-as-a-cis-contractor/file-your-monthly-returns"),
    (28, "GOV.UK - CIS contractor: pay deductions to HMRC (22nd)", "https://www.gov.uk/what-you-must-do-as-a-cis-contractor/pay-deductions-to-hmrc"),
    (30, "GOV.UK - Self Assessment deadlines", "https://www.gov.uk/self-assessment-tax-returns/deadlines"),
    (32, "GOV.UK - Payments on account", "https://www.gov.uk/understand-self-assessment-bill/payments-on-account"),
    (33, "GOV.UK - Self Assessment penalties", "https://www.gov.uk/self-assessment-tax-returns/penalties"),
    (34, "GOV.UK - Payroll annual reporting (final FPS, P60 31 May, P11D 6 July)", "https://www.gov.uk/payroll-annual-reporting"),
    (35, "GOV.UK - Pay Class 1A NIC (22 July)", "https://www.gov.uk/pay-class-1a-national-insurance"),
    (37, "GOV.UK - Annual Investment Allowance (1 million GBP)", "https://www.gov.uk/capital-allowances/annual-investment-allowance"),
    (44, "HMRC Developer Hub - VAT (MTD) API", "https://developer.service.hmrc.gov.uk/api-documentation/docs/api/service/vat-api/1.0"),
]:
    src("SOURCES#%d" % n, n, t, u, "existing SOURCES.md entry")

n = 72
def nsrc(key, title, url, how="fetched"):
    global n
    src(key, n, title, url, how); n += 1

# UK additions (phase 13-15)
nsrc("uk_vat_register", "GOV.UK - Register for VAT: when to register (over 90,000 GBP in the last 12 months - register within 30 days of the end of that month, effective the first day of the second month after; or expected to go over in the next 30 days - effective that date); deregistration below 88,000 GBP", "https://www.gov.uk/register-for-vat")
nsrc("uk_ct_rates", "GOV.UK - Corporation Tax rates (25% main, 19% small profits) and Marginal Relief (50,000 / 250,000 GBP)", "https://www.gov.uk/guidance/corporation-tax-marginal-relief")
nsrc("uk_ch_penalties", "Companies House - Late filing penalties (updated 16 January 2026)", "https://www.gov.uk/government/publications/late-filing-penalties-from-companies-house/late-filing-penalties")
nsrc("uk_ct_penalties", "GOV.UK - Company Tax Returns: penalties for late filing (200 GBP, 200 GBP, 10%, 10%; 1,000 GBP if late 3 times in a row)", "https://www.gov.uk/company-tax-returns/penalties-for-late-filing")
nsrc("uk_vat_late_sub", "HMRC - Penalty points and penalties if you submit your VAT Return late", "https://www.gov.uk/guidance/penalty-points-and-penalties-if-you-submit-your-vat-return-late")
nsrc("uk_vat_late_pay", "HMRC - How late payment penalties work if you pay VAT late (3% day 15, 3% day 30, 10% a year from day 31)", "https://www.gov.uk/guidance/how-late-payment-penalties-work-if-you-pay-vat-late")
nsrc("uk_paye_penalties", "HMRC - What happens if you do not report payroll information on time (100-400 GBP a month)", "https://www.gov.uk/guidance/what-happens-if-you-dont-report-payroll-information-on-time")
nsrc("uk_eps", "GOV.UK - Running payroll: Employer Payment Summary by the 19th of the following tax month", "https://www.gov.uk/running-payroll/reporting-to-hmrc-eps")
nsrc("uk_ca2006_registers", "Companies Act 2006 s113 (members), s162 (directors), s790M (PSC), s859P (charge instruments), s248 and s355 (minutes and resolutions, 10 years), s288 (written resolutions), s336 (public company AGM within 6 months), s399 (group accounts; small groups exempt); also s154, s168, s177, s182, s282, s283, s288, s297, s30, s307, s324, s337, s510 used in the company secretary templates", "https://www.legislation.gov.uk/ukpga/2006/46/contents")
nsrc("uk_patent_box", "HMRC - Use the Patent Box to reduce your Corporation Tax (10%)", "https://www.gov.uk/guidance/corporation-tax-the-patent-box")
nsrc("uk_rd_merged", "HMRC - R&D tax relief: the merged scheme (20% RDEC) and ERIS (186% deduction, 14.5% credit, 30% intensity) for periods beginning on or after 1 April 2024 (updated 8 January 2026)", "https://www.gov.uk/guidance/research-and-development-rd-tax-relief-the-merged-scheme-and-enhanced-rd-intensive-support")
nsrc("uk_capital_allowances", "GOV.UK - Claim capital allowances: full expensing 100% / 50% special rate FYA from 1 April 2023; 40% FYA; cars excluded", "https://www.gov.uk/capital-allowances/first-year-allowances")
nsrc("uk_emi", "GOV.UK - Enterprise Management Incentives (assets 120m GBP or less and fewer than 500 employees; 30m / 250 on or before 5 April 2026; 250,000 GBP per employee in 3 years)", "https://www.gov.uk/tax-employee-share-schemes/enterprise-management-incentives-emis")
nsrc("uk_pension_aa", "GOV.UK - Pension annual allowance (60,000 GBP)", "https://www.gov.uk/tax-on-your-private-pension/annual-allowance")
nsrc("uk_group_relief", "HMRC Company Taxation Manual CTM80105 - group relief structural outline (Part 5 CTA 2010)", "https://www.gov.uk/hmrc-internal-manuals/company-taxation-manual/ctm80105")
nsrc("uk_dotas", "HMRC - Disclosure of tax avoidance schemes overview (DOTAS / DASVOIT; updated 31 July 2026)", "https://www.gov.uk/guidance/disclosure-of-tax-avoidance-schemes-overview")
nsrc("uk_gaar", "HMRC - Tax avoidance: General Anti-Abuse Rule (collection)", "https://www.gov.uk/government/collections/tax-avoidance-general-anti-abuse-rule")
nsrc("uk_einvoicing", "HM Treasury / HMRC - E-invoicing implementation roadmap (28 October 2026): VAT invoices issued and received as e-invoices from 1 April 2029 (announced at Budget 2025; legislation to follow)", "https://www.gov.uk/government/publications/e-invoicing-implementation-roadmap/roadmap-for-e-invoicing-implementation")
# EU
nsrc("eurostat_gdp", "Eurostat - GDP and main components (nama_10_gdp), current prices, updated 27 November 2026", "https://ec.europa.eu/eurostat/databrowser/view/nama_10_gdp/default/table")
nsrc("eu_vat_rates", "Your Europe (European Commission) - VAT rules and rates (last checked 13/07/2026)", "https://europa.eu/youreurope/business/taxation/vat/vat-rules-rates/index_en.htm")
nsrc("eu_size", "Directive 2013/34/EU art. 3 as amended by Commission Delegated Directive (EU) 2023/2775 (OJ L 21.12.2023) - micro 450k/900k EUR, small 5m/10m EUR (member states may raise to 7.5m/15m), medium 25m/50m EUR; employees 10/50/250", "https://eur-lex.europa.eu/eli/dir_del/2023/2775/oj/eng")
nsrc("eu_vida", "European Commission DG TAXUD - VAT in the Digital Age (ViDA): adopted 11 March 2025, OJ 25 March 2025 (Directive (EU) 2025/516, Regulation 2025/517, Implementing Regulation 2025/518), in force 14 April 2025, platforms 1 July 2028, digital reporting 1 July 2030, domestic alignment by 1 January 2035", "https://taxation-customs.ec.europa.eu/taxation/vat/vat-digital-age-vida_en")
nsrc("de_kstg", "KStG 23 (gesetze-im-internet.de) - 15% to 2027, 14/13/12/11% 2028-2031, 10% from 2032 (BGBl. I 2025 Nr. 161)", "https://www.gesetze-im-internet.de/kstg_1977/__23.html")
nsrc("de_einv", "BMF - FAQ E-Rechnung, Q11: transition to 31 Dec 2026 for all issuers; to end of 2027 for prior-year turnover up to 800,000 EUR and for EDI; receiving mandatory from 1 Jan 2025", "https://www.bundesfinanzministerium.de/Content/DE/FAQ/e-rechnung.html")
nsrc("fr_is", "impots.gouv.fr - Impot sur les societes: 25%; 15% up to 42,500 EUR where turnover is 10m EUR or less (conditions); CGI art. 219", "https://www.impots.gouv.fr/international-professionnel/impot-sur-les-societes")
nsrc("fr_einv", "impots.gouv.fr - Facturation electronique: calendrier (reception 1 Sep 2026; issue large/ETI 1 Sep 2026, PME/micro 1 Sep 2027)", "https://www.impots.gouv.fr/professionnel/questions/partir-de-quand-suis-je-concerne-par-la-reforme-de-la-facturation")
nsrc("it_ires", "Agenzia delle Entrate - IRES (updated 13/07/2026)", "https://www.agenziaentrate.gov.it/portale/imposta-sui-redditi-societa-ires/infogen-imposta-sui-redditi-societa-ires-imprese")
nsrc("it_sdi", "Agenzia delle Entrate - Fattura elettronica e corrispettivi telematici (SDI); updated technical specifications v1.10 usable from 11 January 2027", "https://www.agenziaentrate.gov.it/portale/aree-tematiche/fatturazione-elettronica")
nsrc("es_is", "AEAT - Impuesto sobre Sociedades: tipo impositivo (general 25%; micropymes 2026 19% to 50,000 EUR / 21% rest; ERD 23%; new entities 15%)", "https://sede.agenciatributaria.gob.es/Sede/impuesto-sobre-sociedades/que-base-imponible-se-determina-sociedades/tipo-impositivo.html")
nsrc("es_einv", "AEAT - Factura electronica: calendario de implantacion (RD 238/2026): issue and receive from 6 Oct 2027 where VAT turnover exceeded 8m EUR; 6 Oct 2028 for the rest", "https://sede.agenciatributaria.gob.es/Sede/iva/factura-electronica/calendario-implantacion.html")
nsrc("es_verifactu", "AEAT - Sistemas Informaticos de Facturacion / VERI*FACTU: deadline moved by Real Decreto-ley 43/2026 of 24 November 2026 (updated 25/11/2026)", "https://sede.agenciatributaria.gob.es/Sede/iva/sistemas-informaticos-facturacion-verifactu/nota-informativa-ampliacion-plazo-adaptacion-facturacion.html")
nsrc("nl_vpb", "Belastingdienst - Tarieven vennootschapsbelasting (19% to 200,000 EUR; 25.8% above)", "https://www.belastingdienst.nl/wps/wcm/connect/bldcontentnl/belastingdienst/zakelijk/winst/vennootschapsbelasting/tarieven_vennootschapsbelasting")
nsrc("pl_cit", "podatki.gov.pl - Stawki i limity (updated 26.11.2026); art. 19 ustawy o CIT", "https://podatki.gov.pl/podatki-firmowe/cit/cit-klasyczny/stawki-i-limity")
nsrc("pl_ksef", "Ministerstwo Finansow - KSeF: zakres obowiazkowego KSeF (1 Feb 2026 over 200m PLN; 1 Apr 2026 others; 10,000 PLN monthly exemption to end of 2026)", "https://ksef.podatki.gov.pl/informacje-ogolne-ksef-20/zakres-obowiazkowego-ksef/")
nsrc("be_isoc", "SPF Finances - Declaration a l'impot des societes 2026 (form 121): normal rate; code 1754 reduced rate of 20% on the first 100,000 EUR (art. 215 CIR 92)", "https://finances.belgium.be/sites/default/files/downloads/121-declaration-isoc-2026.pdf")
nsrc("be_einv", "SPF Finances - eFacture: B2B structured e-invoicing from 1 January 2026", "https://efacture.belgium.be/")
nsrc("se_bolag", "Skatteverket - Aktiebolag: bolagsskatt 20.6%", "https://www.skatteverket.se/foretag/drivaforetag/foretagsformer/aktiebolag.4.5c13cb6b1198121ee8580002546.html")
nsrc("ie_ct", "Revenue - Corporation Tax: basis of charge (12.5% trading, 25% non-trading)", "https://www.revenue.ie/en/companies-and-charities/corporation-tax-for-companies/corporation-tax/basis-of-charge.aspx")
nsrc("ie_einv", "Revenue - VAT Modernisation timeline (published 20 July 2026): Phase 1 November 2028, Phase 2 November 2029, Phase 3 July 2030", "https://www.revenue.ie/en/vat/vida-vat-modernisation/vat-modernisation-timeline.aspx")
nsrc("at_kost", "Unternehmensserviceportal (usp.gv.at) - Koerperschaftsteuer 23%", "https://www.usp.gv.at/themen/steuern-finanzen/koerperschaftsteuer-ueberblick.html")
nsrc("dk_sel", "Skattestyrelsen - Den juridiske vejledning C.D.10.1.2 Skatteprocenter: 22% (2026 level), hydrocarbon income 25% (SEL 17)", "https://info.skat.dk/data.aspx?oid=2049049")
nsrc("ro_micro", "ANAF (AJFP Arges) - Comunicat impozit micro 2026: plafon 100,000 EUR; cota 1% (OUG 8/2026, Legea 227/2015)", "https://static.anaf.ro/static/30/Ploiesti/20260317144006_comunicat%20ajfp%20arges%20-%20impozit%20micro%202026%20site.pdf")
# US
nsrc("us_irc11", "26 U.S.C. 11(b) - 21% corporate rate (Cornell LII)", "https://www.law.cornell.edu/uscode/text/26/11")
nsrc("us_i1120", "IRS - Instructions for Form 1120 (15th day of 4th month; June 30 FYE 3rd month; weekend/holiday rolls to next business day)", "https://www.irs.gov/instructions/i1120")
nsrc("us_i1120s", "IRS - Instructions for Form 1120-S (15th day of 3rd month)", "https://www.irs.gov/instructions/i1120s")
nsrc("us_i1065", "IRS - Instructions for Form 1065 (15th day of 3rd month)", "https://www.irs.gov/instructions/i1065")
nsrc("us_i941", "IRS - Instructions for Form 941 (Apr 30, Jul 31, Oct 31, Jan 31)", "https://www.irs.gov/instructions/i941")
nsrc("us_i940", "IRS - Instructions for Form 940 (January 31)", "https://www.irs.gov/instructions/i940")
nsrc("us_i1099", "IRS - Instructions for Forms 1099-MISC and 1099-NEC (NEC Jan 31; MISC Feb 28 paper / Mar 31 electronic)", "https://www.irs.gov/instructions/i1099mec")
nsrc("us_6651", "26 U.S.C. 6651 - failure to file (5% a month, max 25%) and failure to pay (0.5% a month, max 25%)", "https://www.law.cornell.edu/uscode/text/26/6651")
nsrc("us_10k", "17 CFR 249.310 - Form 10-K: 60 / 75 / 90 days", "https://www.ecfr.gov/current/title-17/chapter-II/part-249/subpart-D/section-249.310")
nsrc("us_10q", "17 CFR 249.308a - Form 10-Q: 40 / 45 days, first three quarters", "https://www.ecfr.gov/current/title-17/chapter-II/part-249/subpart-D/section-249.308a")
nsrc("us_12b2", "17 CFR 240.12b-2 - accelerated (75m to under 700m USD public float) and large accelerated (700m USD or more) filer", "https://www.ecfr.gov/current/title-17/part-240/section-240.12b-2")
nsrc("us_sx401", "17 CFR 210.4-01(a)(1) - financial statements filed with the SEC not prepared under US GAAP are presumed misleading", "https://www.ecfr.gov/current/title-17/part-210/section-210.4-01")
nsrc("us_edgar_access", "SEC - Accessing EDGAR Data (declared User-Agent, 10 requests/second; updated 20 Nov 2026)", "https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data")
nsrc("us_de_corp", "Delaware Division of Corporations - Pay taxes: annual report and franchise tax due March 1 (200 USD penalty plus 1.5% a month)", "https://corp.delaware.gov/paytaxes/")
nsrc("us_de_cit", "Delaware Division of Revenue - Corporate income tax FAQ (8.7%)", "https://revenue.delaware.gov/frequently-asked-questions/corporate-income-tax-faqs/")
nsrc("us_ca_ftb", "California FTB - Business tax rates (8.84%; banks 10.84%; S corp 1.5%; AMT 6.65%; last updated 09/24/2025)", "https://www.ftb.ca.gov/file/business/tax-rates.html")
nsrc("us_ca_min", "California FTB - Corporations: 800 USD minimum franchise tax", "https://www.ftb.ca.gov/file/business/types/corporations/index.html")
nsrc("us_ca_wayfair", "CDTFA - Wayfair implementation: 500,000 USD remote seller threshold (operative April 25, 2019)", "https://www.cdtfa.ca.gov/industry/wayfair.htm")
nsrc("us_ny_9a", "NY Department of Taxation and Finance - Article 9-A franchise tax (CT-3 due April 15 / within 3 1/2 months; next business day)", "https://www.tax.ny.gov/bus/ct/article9a.htm")
nsrc("us_ny_nexus", "NY Department of Taxation and Finance - Registration requirement for businesses with no physical presence (over 500,000 USD and over 100 sales in the preceding four sales tax quarters; South Dakota v. Wayfair; updated July 29, 2026)", "https://www.tax.ny.gov/pubs_and_bulls/publications/sales/nexus.htm")
nsrc("us_tx_franchise", "Texas Comptroller - Franchise tax (2026-2027: no tax due 2,650,000 USD; 0.375% retail/wholesale; 0.75% other; EZ 0.331% to 20m USD; due May 15)", "https://comptroller.texas.gov/taxes/franchise/")
nsrc("us_tx_remote", "Texas Comptroller - Remote sellers (500,000 USD safe harbor, preceding twelve calendar months)", "https://comptroller.texas.gov/taxes/sales/remote-sellers.php")
# Canada
nsrc("ca_rates", "CRA - Corporation tax rates (federal 15% / 9%; provincial lower and higher rates)", "https://www.canada.ca/en/revenue-agency/services/tax/businesses/topics/corporations/corporation-tax-rates.html")
nsrc("ca_ab", "Alberta - Tax, levy and prescribed interest rates (8% general, 2% small business, 500,000 CAD limit)", "https://www.alberta.ca/about-tax-levy-rates-prescribed-interest-rates")
nsrc("ca_qc", "Quebec Ministere des Finances - Information bulletin 2026-3 (29 April 2026): SBD rate 3.2% to 2.2%; general rate 11.5%", "https://cdn-contenu.quebec.ca/cdn-contenu/adm/min/finances/publications-adm/Bulletins/EN/BULEN_2026-3.pdf")
nsrc("ca_t2_file", "CRA - When to file your corporation income tax return (six months; next business day)", "https://www.canada.ca/en/revenue-agency/services/tax/businesses/topics/corporations/corporation-income-tax-return/when-file-your-corporation-income-tax-return.html")
nsrc("ca_balance", "CRA - Balance-due day (two months; three months for qualifying CCPCs; ITA 157(1)(b))", "https://www.canada.ca/en/revenue-agency/services/tax/businesses/topics/corporations/corporation-payments/paying-your-balance-corporation-tax/balance-day.html")
nsrc("ca_gst_rates", "CRA - GST/HST calculator (and rates)", "https://www.canada.ca/en/revenue-agency/services/tax/businesses/topics/gst-hst-businesses/charge-collect-which-rate/calculator.html")
nsrc("ca_gst_register", "CRA - When to register for and start charging the GST/HST (small supplier 30,000 CAD)", "https://www.canada.ca/en/revenue-agency/services/tax/businesses/topics/gst-hst-businesses/when-register-charge.html")
nsrc("ca_info_returns", "CRA - When to file information returns (T4 last day of February; late-filing penalties)", "https://www.canada.ca/en/revenue-agency/services/tax/businesses/topics/payroll/file-information-returns-slip-summaries/when-to-file.html")
nsrc("ca_bc_pst", "Government of British Columbia - PST (7%)", "https://www2.gov.bc.ca/gov/content/taxes/sales-taxes/pst")
# news feeds (phase 16)
nsrc("news_govuk_atom", "GOV.UK - organisation Atom feeds (HMRC, Companies House) and search Atom feeds", "https://www.gov.uk/government/organisations/hm-revenue-customs.atom")
nsrc("news_ec_press", "European Commission Press Corner RSS", "https://ec.europa.eu/commission/presscorner/api/rss?language=en")
nsrc("news_eurlex_rss", "EUR-Lex RSS: legislative acts adopted (rssId=162)", "https://eur-lex.europa.eu/EN/display-feed.rss?rssId=162")
nsrc("news_imf_media", "IMF Media Center RSS (press briefings and news; fetched 29 November 2026)", "https://mediacenter.imf.org/rss")

# ------------------------------------------------------------------ helpers
def F(value, status, source=None, **kw):
    d = {"value": value, "status": status}
    if source: d["source"] = source
    d.update(kw); return d
def P(note, **kw):
    d = {"value": None, "status": "PENDING", "note": note}; d.update(kw); return d
def rate(id, value, status, source, **kw):
    d = F(value, status, source, id=id, unit="%"); d.update(kw); return d
def prate(id, note, **kw):
    d = P(note, id=id, unit="%"); d.update(kw); return d
def ob(id, name, authority, frequency, due, status, source=None, **kw):
    d = {"id": id, "name": name, "authority": authority, "frequency": frequency, "due": due, "status": status}
    if source: d["source"] = source
    d.update(kw); return d
def pob(id, name, authority, frequency, note, **kw):
    d = {"id": id, "name": name, "authority": authority, "frequency": frequency, "due": None, "status": "PENDING", "note": note}
    d.update(kw); return d

EU_TIERS = {"basis": "at least 2 of 3 not exceeded", "currency": "EUR", "status": "STATUTORY", "source": "eu_size",
            "note": "EU directive figures; member states may raise the small thresholds to 7.5m / 15m EUR - the national figures are PENDING for each member state.",
            "tiers": [{"tier": "micro", "max": {"balance_sheet": 450000, "turnover": 900000, "employees": 10}},
                      {"tier": "small", "max": {"balance_sheet": 5000000, "turnover": 10000000, "employees": 50}},
                      {"tier": "medium", "max": {"balance_sheet": 25000000, "turnover": 50000000, "employees": 250}}]}

def write(code, pack):
    pack.setdefault("schema", 1)
    pack.setdefault("accessed", ACCESSED)
    with open(os.path.join(OUT, code + ".json"), "w", encoding="utf-8") as f:
        json.dump(pack, f, indent=1, ensure_ascii=False); f.write("\n")

# ------------------------------------------------------------------ UK (full pack)
UK_CO = ["ltd", "ltd_guarantee", "plc"]
UK = {
 "code": "GB", "name": "United Kingdom", "level": "FULL", "currency": "GBP", "language": "en-GB",
 "authorities": [{"id": "hmrc", "name": "HM Revenue & Customs", "url": "https://www.gov.uk/government/organisations/hm-revenue-customs"},
                 {"id": "companies_house", "name": "Companies House", "url": "https://www.gov.uk/government/organisations/companies-house"}],
 "entity_types": [
   {"id": "ltd", "name": "Private company limited by shares", "kind": "company", "tax": "corporation_tax", "registers": True, "template": "company"},
   {"id": "ltd_guarantee", "name": "Private company limited by guarantee", "kind": "company", "tax": "corporation_tax", "registers": True, "template": "company"},
   {"id": "plc", "name": "Public limited company", "kind": "company", "tax": "corporation_tax", "registers": True, "public": True, "template": "company"},
   {"id": "llp", "name": "Limited liability partnership", "kind": "partnership", "tax": "partners_self_assessment", "registers": True, "template": "company"},
   {"id": "partnership", "name": "General partnership", "kind": "partnership", "tax": "partners_self_assessment", "template": "company"},
   {"id": "sole_trader", "name": "Sole trader", "kind": "individual", "tax": "self_assessment", "template": "individual"},
   {"id": "individual", "name": "Individual / landlord (Self Assessment)", "kind": "individual", "tax": "self_assessment", "template": "individual"}],
 "size_tiers": {"basis": "at least 2 of 3 not exceeded (two consecutive years rule applies after the first year)", "currency": "GBP",
                "status": "CONFIRMED", "source": "SOURCES#4", "applies_from": "accounting periods beginning on or after 6 April 2025",
                "tiers": [{"tier": "micro", "max": {"turnover": 1000000, "balance_sheet": 500000, "employees": 10}},
                          {"tier": "small", "max": {"turnover": 15000000, "balance_sheet": 7500000, "employees": 50}},
                          {"tier": "medium", "max": {"turnover": 54000000, "balance_sheet": 27000000, "employees": 250}}]},
 "consolidation": F("Parent companies prepare group accounts unless subject to the small companies regime and not in an ineligible group (CA 2006 s399).", "STATUTORY", "uk_ca2006_registers", rule="small_group_exempt"),
 "gaap": [{"id": "frs105", "name": "FRS 105 (micro-entities)", "tiers": ["micro"], "status": "CONFIRMED", "source": "SOURCES#18", "coa": "frs105"},
          {"id": "frs102", "name": "FRS 102 (Section 1A for small; full for medium/large)", "tiers": ["small", "medium", "large"], "status": "CONFIRMED", "source": "SOURCES#16", "coa": "frs102"},
          {"id": "ifrs", "name": "UK-adopted IFRS", "tiers": ["listed", "large"], "status": "CONFIRMED", "source": "SOURCES#19", "coa": "ifrs"}],
 "taxes": [
   {"id": "vat", "name": "VAT", "rates": [rate("standard", 20, "CONFIRMED", "SOURCES#7"), rate("reduced", 5, "CONFIRMED", "SOURCES#7"), rate("zero", 0, "CONFIRMED", "SOURCES#7")],
    "registration_threshold": F(90000, "CONFIRMED", "uk_vat_register", unit="GBP", test="rolling_12_months_or_next_30_days"),
    "deregistration_threshold": F(88000, "CONFIRMED", "uk_vat_register", unit="GBP")},
   {"id": "corporation_tax", "name": "Corporation Tax", "rates": [rate("main", 25, "CONFIRMED", "uk_ct_rates", **{"from": "2023-04-01"}), rate("small_profits", 19, "CONFIRMED", "uk_ct_rates", **{"from": "2023-04-01"})],
    "thresholds": {"lower_limit": F(50000, "CONFIRMED", "uk_ct_rates", unit="GBP"), "upper_limit": F(250000, "CONFIRMED", "uk_ct_rates", unit="GBP")},
    "note": "Marginal Relief between the limits; limits are divided by associated companies and pro-rated for short periods (see the source)."},
   {"id": "paye", "name": "PAYE / NICs", "note": "Rates by tax year live in app/folionyx/payroll.py (RATES_2026_27 / RATES_2027_28) with their own statuses."}],
 "obligations": [
   ob("ch_accounts", "Annual accounts to Companies House", "companies_house", "annual", {"rule": "offset", "anchor": "period_end", "months": 9, "day": "same_or_last"}, "CONFIRMED", "SOURCES#15",
      applies={"legal_forms": ["ltd", "ltd_guarantee", "llp"]}, penalty="uk_ch_accounts_private", plugin="companies_house", quarter_reporting=False,
      note="First accounts and ARD changes have different periods (source)."),
   ob("ch_accounts_plc", "Annual accounts to Companies House (public company)", "companies_house", "annual", {"rule": "offset", "anchor": "period_end", "months": 6, "day": "same_or_last"}, "CONFIRMED", "SOURCES#15",
      applies={"legal_forms": ["plc"]}, penalty="uk_ch_accounts_public", plugin="companies_house"),
   ob("cs01", "Confirmation statement (CS01)", "companies_house", "annual", {"rule": "offset", "anchor": "review_period_end", "days": 14}, "CONFIRMED", "SOURCES#14",
      applies={"legal_forms": ["ltd", "ltd_guarantee", "plc", "llp"]}, plugin="companies_house", penalty="uk_cs01",
      note="Not filing is a criminal offence (uk_ch_penalties); there is no civil late-filing penalty scale."),
   ob("ct600", "Company Tax Return (CT600)", "hmrc", "annual", {"rule": "offset", "anchor": "period_end", "months": 12, "day": "same_or_last"}, "CONFIRMED", "SOURCES#12",
      applies={"legal_forms": UK_CO}, penalty="uk_ct600", plugin="hmrc.ct600"),
   ob("ct_payment", "Corporation Tax payment", "hmrc", "annual", {"rule": "offset", "anchor": "period_end", "months": 9, "day": "same_or_last", "days": 1}, "CONFIRMED", "SOURCES#13",
      applies={"legal_forms": UK_CO}, note="Month-end periods use the month-end convention (31 Mar -> 1 Jan; 30 Jun -> 1 Apr) - DERIVED reading of '9 months and 1 day'. Large companies pay by quarterly instalments - instalment dates are not generated (PENDING)."),
   ob("vat_return", "VAT Return (MTD)", "hmrc", "quarterly", {"rule": "offset", "anchor": "vat_quarter_end", "months": 1, "day": "same_or_last", "days": 7}, "CONFIRMED", "SOURCES#25",
      applies={"requires": ["vat_registered"]}, penalty="uk_vat_late_submission", plugin="hmrc.vat", note="Quarter ends follow the client's VAT stagger (entity.vat_stagger 1: Mar/Jun/Sep/Dec, 2: Apr/Jul/Oct/Jan, 3: May/Aug/Nov/Feb - stagger mapping DERIVED; the HMRC obligations API returns the real periods and wins)."),
   ob("paye_payment", "PAYE / NIC payment (monthly)", "hmrc", "monthly", {"rule": "tax_month_day", "day": 22}, "CONFIRMED", "SOURCES#26", applies={"requires": ["employer"]}, plugin="payroll"),
   ob("eps", "Employer Payment Summary (when claiming or no payments)", "hmrc", "monthly", {"rule": "tax_month_day", "day": 19}, "CONFIRMED", "uk_eps", applies={"requires": ["employer"]}, plugin="hmrc.rti", conditional="Only needed in a tax month with no payments to employees or when claiming reductions (e.g. Employment Allowance, statutory pay recovery, CIS suffered)"),
   ob("fps", "Full Payment Submission (on or before each payday)", "hmrc", "event", {"rule": "event", "event": "payday"}, "CONFIRMED", "uk_paye_penalties", applies={"requires": ["employer"]}, penalty="uk_paye_late", plugin="hmrc.rti"),
   ob("p60", "P60 to employees", "employees", "annual", {"rule": "fixed", "month": 5, "day": 31, "year": "tax_year_end"}, "CONFIRMED", "SOURCES#34", applies={"requires": ["employer"]}),
   ob("p11d", "P11D / P11D(b) (benefits not payrolled)", "hmrc", "annual", {"rule": "fixed", "month": 7, "day": 6, "year": "tax_year_end"}, "CONFIRMED", "SOURCES#34", applies={"requires": ["employer"]}, plugin="hmrc.p11d"),
   ob("class1a_payment", "Class 1A NIC payment", "hmrc", "annual", {"rule": "fixed", "month": 7, "day": 22, "year": "tax_year_end"}, "CONFIRMED", "SOURCES#35", applies={"requires": ["employer"]}),
   ob("cis300", "CIS monthly return (CIS300)", "hmrc", "monthly", {"rule": "tax_month_day", "day": 19}, "CONFIRMED", "SOURCES#27", applies={"requires": ["cis_contractor"]}, plugin="hmrc.cis"),
   ob("cis_payment", "CIS deductions payment", "hmrc", "monthly", {"rule": "tax_month_day", "day": 22}, "CONFIRMED", "SOURCES#28", applies={"requires": ["cis_contractor"]}),
   ob("sa_return", "Self Assessment online return", "hmrc", "annual", {"rule": "fixed", "month": 1, "day": 31, "year": "tax_year_end_plus_1"}, "CONFIRMED", "SOURCES#30",
      applies={"legal_forms": ["sole_trader", "individual", "partnership", "llp"]}, penalty="uk_sa_late", plugin="hmrc.itsa"),
   ob("sa_poa2", "Self Assessment second payment on account", "hmrc", "annual", {"rule": "fixed", "month": 7, "day": 31, "year": "tax_year_end"}, "CONFIRMED", "SOURCES#32",
      applies={"legal_forms": ["sole_trader", "individual", "partnership", "llp"]}),
   ob("agm_plc", "Annual general meeting (public company)", "members", "annual", {"rule": "offset", "anchor": "period_end", "months": 6, "day": "same_or_last"}, "STATUTORY", "uk_ca2006_registers",
      applies={"legal_forms": ["plc"]}, note="CA 2006 s336: within 6 months beginning with the day after the accounting reference date. Private companies need no AGM unless their articles require one.")],
 "registers": [{"id": "members", "name": "Register of members", "status": "STATUTORY", "source": "uk_ca2006_registers", "section": "s113"},
               {"id": "directors", "name": "Register of directors", "status": "STATUTORY", "source": "uk_ca2006_registers", "section": "s162"},
               {"id": "psc", "name": "Register of people with significant control", "status": "STATUTORY", "source": "uk_ca2006_registers", "section": "s790M"},
               {"id": "charges", "name": "Copies of charge instruments (charges are registered at Companies House)", "status": "STATUTORY", "source": "uk_ca2006_registers", "section": "s859P"},
               {"id": "minutes", "name": "Minutes of directors' meetings (keep 10 years)", "status": "STATUTORY", "source": "uk_ca2006_registers", "section": "s248"},
               {"id": "resolutions", "name": "Members' resolutions and general meeting minutes (keep 10 years)", "status": "STATUTORY", "source": "uk_ca2006_registers", "section": "s355"}],
 "e_invoicing": [{"id": "mtd_vat", "scope": "VAT records and returns", "rule": "Making Tax Digital: digital records and API submission", "status": "CONFIRMED", "source": "SOURCES#44"},
                 {"id": "einvoice_2029", "scope": "B2B and B2G VAT invoices", "from": "2029-04-01", "rule": "VAT-registered persons must be able to issue and receive VAT invoices as e-invoices unless exempt", "status": "ANNOUNCED", "source": "uk_einvoicing",
                  "note": "Announced at Budget 2025; scope details and legislation still to come."}],
 "plugins": {"companies_house": "folionyx.companies_house", "hmrc.vat": "folionyx.hmrc.api", "hmrc.ct600": "folionyx.hmrc.ct600", "hmrc.rti": "folionyx.hmrc.rti",
             "hmrc.cis": "folionyx.hmrc.cis", "hmrc.p11d": "folionyx.hmrc.p11d", "hmrc.itsa": "folionyx.hmrc.api", "payroll": "folionyx.payroll", "ixbrl": "folionyx.ixbrl"},
 "business_day_roll": None,
 "pending": ["Corporation Tax quarterly instalment dates for large companies", "Bank-holiday calendar (UK due dates are not moved for weekends)", "Scottish and Welsh income tax bands 2027/28 (see payroll statuses)"]
}
write("GB", UK)

# ------------------------------------------------------------------ US federal + states
US = {
 "code": "US", "name": "United States (federal)", "level": "DATA", "currency": "USD", "language": "en-US",
 "authorities": [{"id": "irs", "name": "Internal Revenue Service", "url": "https://www.irs.gov/"},
                 {"id": "sec", "name": "U.S. Securities and Exchange Commission (EDGAR)", "url": "https://www.sec.gov/"}],
 "entity_types": [
   {"id": "c_corp", "name": "C corporation", "kind": "company", "tax": "corporate_income_tax", "form": "1120", "template": "company"},
   {"id": "s_corp", "name": "S corporation", "kind": "company", "tax": "pass_through", "form": "1120-S", "template": "company"},
   {"id": "partnership", "name": "Partnership / multi-member LLC taxed as a partnership", "kind": "partnership", "tax": "pass_through", "form": "1065", "template": "company"},
   {"id": "llc_single", "name": "Single-member LLC", "kind": "company", "tax": "PENDING", "template": "company", "note": "Federal classification (disregarded entity or election) - citation PENDING."},
   {"id": "sole_prop", "name": "Sole proprietorship", "kind": "individual", "tax": "PENDING", "template": "individual", "note": "Form 1040 Schedule C dates PENDING."}],
 "size_tiers": {"basis": "no statutory micro/small/medium regime for accounts in this pack; SEC filer status by public float", "status": "CONFIRMED", "source": "us_12b2", "currency": "USD",
                "filer_status": [{"id": "large_accelerated", "min_public_float": 700000000}, {"id": "accelerated", "min_public_float": 75000000, "max_public_float": 700000000}, {"id": "non_accelerated"}],
                "note": "Accelerated status also needs 12 months of reporting and one annual report filed, and has revenue exclusions (see 12b-2)."},
 "consolidation": P("US GAAP consolidation (ASC 810) citation not fetched."),
 "gaap": [{"id": "us_gaap", "name": "US GAAP (FASB ASC); required for SEC filings", "status": "STATUTORY", "source": "us_sx401", "coa": "frs102",
           "note": "Uses the FRS 102 chart as a base until a US GAAP chart is added (PENDING)."}],
 "taxes": [
   {"id": "corporate_income_tax", "name": "Federal corporate income tax", "rates": [rate("flat", 21, "STATUTORY", "us_irc11")]},
   {"id": "sales_tax", "name": "Sales and use tax", "rates": [], "note": "State level - economic nexus after South Dakota v. Wayfair, 138 S.Ct. 2080 (2018) (cited on the NY page, us_ny_nexus). See each state pack."}],
 "obligations": [
   ob("f1120", "Form 1120 corporate return", "irs", "annual", {"rule": "offset", "anchor": "period_end", "months": 4, "day": 15, "exceptions": [{"if_period_end_month": 6, "months": 3}]}, "CONFIRMED", "us_i1120", applies={"legal_forms": ["c_corp"]}, penalty="us_6651"),
   ob("f1120s", "Form 1120-S", "irs", "annual", {"rule": "offset", "anchor": "period_end", "months": 3, "day": 15}, "CONFIRMED", "us_i1120s", applies={"legal_forms": ["s_corp"]}),
   ob("f1065", "Form 1065", "irs", "annual", {"rule": "offset", "anchor": "period_end", "months": 3, "day": 15}, "CONFIRMED", "us_i1065", applies={"legal_forms": ["partnership"]}),
   ob("f941", "Form 941 quarterly payroll return", "irs", "quarterly_calendar", {"rule": "offset", "anchor": "calendar_quarter_end", "months": 1, "day": "last"}, "CONFIRMED", "us_i941", applies={"requires": ["employer"]}),
   ob("f940", "Form 940 annual FUTA return", "irs", "annual_calendar", {"rule": "fixed", "month": 1, "day": 31, "year": "calendar_next"}, "CONFIRMED", "us_i940", applies={"requires": ["employer"]}),
   ob("f1099nec", "Form 1099-NEC", "irs", "annual_calendar", {"rule": "fixed", "month": 1, "day": 31, "year": "calendar_next"}, "CONFIRMED", "us_i1099", applies={"requires": ["pays_contractors"]}),
   ob("f1099misc", "Form 1099-MISC (electronic)", "irs", "annual_calendar", {"rule": "fixed", "month": 3, "day": 31, "year": "calendar_next"}, "CONFIRMED", "us_i1099", applies={"requires": ["pays_contractors"]}, note="Paper filing: February 28."),
   ob("f10k", "Form 10-K annual report", "sec", "annual", {"rule": "offset", "anchor": "period_end", "days": 90, "by_filer_status": {"large_accelerated": 60, "accelerated": 75}}, "STATUTORY", "us_10k", applies={"requires": ["listed"]}),
   ob("f10q", "Form 10-Q quarterly report (Q1-Q3)", "sec", "quarterly_q1_q3", {"rule": "offset", "anchor": "fiscal_quarter_end", "days": 45, "by_filer_status": {"large_accelerated": 40, "accelerated": 40}}, "STATUTORY", "us_10q", applies={"requires": ["listed"]}),
   pob("f8k", "Form 8-K current report", "sec", "event", "Event-driven. Search results point to four business days after the event (General Instruction B.1), but SEC's form PDF could not be fetched from this box (HTTP 403 without a declared contact User-Agent). Confirm before relying on it.", applies={"requires": ["listed"]})],
 "e_invoicing": [P("No federal e-invoicing mandate identified; not verified.", id="federal")],
 "registers": [P("Corporate records and registers are state law (see the state packs).", id="state_law")],
 "subdivisions": ["US-DE", "US-CA", "US-NY", "US-TX"],
 "business_day_roll": "next_business_day", "business_day_roll_source": "us_i1120",
 "pending": ["Form 1040 / Schedule C dates", "Single-member LLC classification", "8-K deadline (fetch blocked)", "Federal holiday calendar (only weekends are rolled)", "Estimated tax instalments", "US GAAP chart of accounts"]
}
write("US", US)

def state(code, name, authority, taxes, obligations, pending, nexus=None):
    p = {"code": code, "name": name, "parent": "US", "level": "DATA", "currency": "USD", "authorities": [authority], "taxes": taxes, "obligations": obligations, "pending": pending,
         "business_day_roll": "next_business_day", "business_day_roll_source": "us_i1120"}
    if nexus: p["sales_tax_nexus"] = nexus
    write(code, p)

state("US-DE", "Delaware", {"id": "de", "name": "Delaware Division of Corporations / Division of Revenue", "url": "https://corp.delaware.gov/"},
      [{"id": "corporate_income_tax", "name": "Delaware corporate income tax", "rates": [rate("flat", 8.7, "CONFIRMED", "us_de_cit")]},
       {"id": "franchise_tax", "name": "Franchise tax", "rates": [prate("franchise", "Authorized-shares / assumed-par methods and minimums not fetched.")]},
       {"id": "sales_tax", "name": "Sales tax", "rates": [prate("state", "Not verified.")]}],
      [ob("de_annual_report", "Annual franchise tax report and payment (domestic corporations)", "de", "annual_calendar", {"rule": "fixed", "month": 3, "day": 1, "year": "calendar_next"}, "CONFIRMED", "us_de_corp",
          applies={"legal_forms": ["c_corp", "s_corp"]}, penalty="us_de_annual_report"),
       pob("de_llc_tax", "LLC / LP annual tax", "de", "annual_calendar", "Amount and due date not found on the fetched page.", applies={"legal_forms": ["partnership", "llc_single"]})],
      ["Franchise tax computation", "LLC annual tax", "Sales tax position"])
state("US-CA", "California", {"id": "ftb", "name": "Franchise Tax Board / CDTFA", "url": "https://www.ftb.ca.gov/"},
      [{"id": "corporate_income_tax", "name": "Corporation franchise / income tax", "rates": [rate("general", 8.84, "CONFIRMED", "us_ca_ftb"), rate("banks_financials", 10.84, "CONFIRMED", "us_ca_ftb"), rate("s_corp", 1.5, "CONFIRMED", "us_ca_ftb"), rate("amt", 6.65, "CONFIRMED", "us_ca_ftb")],
        "minimum": F(800, "CONFIRMED", "us_ca_min", unit="USD", note="The page says corporations newly incorporated or qualified on or after 1 January 2020 are not required to pay it in their first taxable year.")},
       {"id": "sales_tax", "name": "Sales and use tax", "rates": [prate("statewide", "Statewide base rate not fetched.")]}],
      [pob("ca_form100", "Form 100 return", "ftb", "annual", "Due date not fetched.", applies={"legal_forms": ["c_corp", "s_corp"]})],
      ["Form 100 due date", "Statewide sales tax rate", "LLC fee"],
      nexus={"threshold": F(500000, "CONFIRMED", "us_ca_wayfair", unit="USD", basis="preceding or current calendar year; sales of tangible personal property for delivery in California, including related persons")})
state("US-NY", "New York", {"id": "nys", "name": "NY Department of Taxation and Finance", "url": "https://www.tax.ny.gov/"},
      [{"id": "corporate_franchise_tax", "name": "Article 9-A franchise tax (highest of business income, capital and fixed dollar minimum bases, plus MTA surcharge)",
        "rates": [prate("business_income", "Search results indicate 6.5% (7.25% where the business income base exceeds 5m USD) - the official rate page was not fetched.")]},
       {"id": "sales_tax", "name": "Sales and use tax", "rates": [prate("state", "State rate not fetched.")]}],
      [ob("ny_ct3", "Form CT-3 franchise tax return", "nys", "annual", {"rule": "offset", "anchor": "period_end", "months": 3, "days": 15, "calendar_year": {"month": 4, "day": 15}}, "CONFIRMED", "us_ny_9a",
          applies={"legal_forms": ["c_corp"]}, note="Page relates to tax years beginning in 2025; 'within 3 1/2 months' for fiscal years is modelled as 3 months + 15 days.")],
      ["Article 9-A rates", "State sales tax rate", "S corporation return (CT-3-S)"],
      nexus={"threshold": F(500000, "CONFIRMED", "us_ny_nexus", unit="USD", transactions=100, basis="immediately preceding four sales tax quarters; both tests must be exceeded")})
state("US-TX", "Texas", {"id": "txcpa", "name": "Texas Comptroller of Public Accounts", "url": "https://comptroller.texas.gov/"},
      [{"id": "franchise_tax", "name": "Franchise (margin) tax - report years 2026 and 2027",
        "rates": [rate("retail_wholesale", 0.375, "CONFIRMED", "us_tx_franchise"), rate("other", 0.75, "CONFIRMED", "us_tx_franchise"), rate("ez_computation", 0.331, "CONFIRMED", "us_tx_franchise", max_revenue=20000000)],
        "thresholds": {"no_tax_due": F(2650000, "CONFIRMED", "us_tx_franchise", unit="USD"), "compensation_deduction_limit": F(480000, "CONFIRMED", "us_tx_franchise", unit="USD")}},
       {"id": "sales_tax", "name": "Sales and use tax", "rates": [prate("state", "State rate not fetched.")]}],
      [ob("tx_franchise", "Annual franchise tax report", "txcpa", "annual_calendar", {"rule": "fixed", "month": 5, "day": 15, "year": "calendar_next"}, "CONFIRMED", "us_tx_franchise",
          applies={"legal_forms": ["c_corp", "s_corp", "partnership", "llc_single"]})],
      ["State sales tax rate", "Which entity types are taxable (listed on the page - not modelled)"],
      nexus={"threshold": F(500000, "CONFIRMED", "us_tx_remote", unit="USD", basis="total Texas revenue in the preceding twelve calendar months (safe harbor)")})

# ------------------------------------------------------------------ Canada
CA = {
 "code": "CA", "name": "Canada (federal)", "level": "DATA", "currency": "CAD", "language": "en-CA",
 "authorities": [{"id": "cra", "name": "Canada Revenue Agency", "url": "https://www.canada.ca/en/revenue-agency.html"}],
 "entity_types": [{"id": "ccpc", "name": "Canadian-controlled private corporation", "kind": "company", "tax": "corporate_income_tax", "form": "T2", "template": "company"},
                  {"id": "corporation", "name": "Other corporation (public / non-CCPC)", "kind": "company", "tax": "corporate_income_tax", "form": "T2", "template": "company"},
                  {"id": "partnership", "name": "Partnership", "kind": "partnership", "tax": "PENDING", "template": "company"},
                  {"id": "sole_prop", "name": "Sole proprietor", "kind": "individual", "tax": "PENDING", "template": "individual"}],
 "size_tiers": {"basis": "tax: CCPC small business deduction (business limit); accounts: no statutory micro/small regime in this pack", "status": "PENDING", "tiers": [],
                "note": "Federal business limit not on the fetched page; provincial limits are in the CRA table."},
 "consolidation": P("ASPE / IFRS consolidation citation not fetched."),
 "gaap": [P("ASPE (private enterprises) and IFRS (publicly accountable enterprises) - CPA Canada Handbook citation not fetched.", id="aspe_ifrs", name="ASPE / IFRS")],
 "taxes": [
   {"id": "corporate_income_tax", "name": "Federal corporate income tax (net)", "rates": [rate("general", 15, "CONFIRMED", "ca_rates"), rate("small_business", 9, "CONFIRMED", "ca_rates"),
                                                                                        rate("zero_emission_mfg_general", 7.5, "CONFIRMED", "ca_rates"), rate("zero_emission_mfg_small", 4.5, "CONFIRMED", "ca_rates")]},
   {"id": "gst_hst", "name": "GST / HST", "rates": [rate("gst", 5, "CONFIRMED", "ca_gst_rates"), rate("hst_on", 13, "CONFIRMED", "ca_gst_rates", province="ON"), rate("hst_ns", 14, "CONFIRMED", "ca_gst_rates", province="NS", **{"from": "2025-04-01"}),
                                                    rate("hst_nb", 15, "CONFIRMED", "ca_gst_rates", province="NB"), rate("hst_nl", 15, "CONFIRMED", "ca_gst_rates", province="NL"), rate("hst_pe", 15, "CONFIRMED", "ca_gst_rates", province="PE")],
    "registration_threshold": F(30000, "CONFIRMED", "ca_gst_register", unit="CAD", test="four_consecutive_calendar_quarters_or_single_quarter")}],
 "obligations": [
   ob("t2", "T2 corporation income tax return", "cra", "annual", {"rule": "offset", "anchor": "period_end", "months": 6, "day": "same_or_last"}, "CONFIRMED", "ca_t2_file", applies={"legal_forms": ["ccpc", "corporation"]}),
   ob("t2_balance", "Corporation tax balance due", "cra", "annual", {"rule": "offset", "anchor": "period_end", "months": 2, "day": "same_or_last", "by_flag": {"ccpc_sbd_3_months": 3}}, "CONFIRMED", "ca_balance",
      applies={"legal_forms": ["ccpc", "corporation"]}, note="Three months for CCPCs meeting the ITA 157(1)(b) conditions (set the entity flag ccpc_sbd_3_months)."),
   ob("t4", "T4 slips and summary", "cra", "annual_calendar", {"rule": "fixed", "month": 2, "day": "last", "year": "calendar_next"}, "CONFIRMED", "ca_info_returns", applies={"requires": ["employer"]}, penalty="ca_info_return_late"),
   pob("gst_return", "GST/HST return", "cra", "periodic", "Reporting periods and due dates not fetched.", applies={"requires": ["vat_registered"]}),
   pob("payroll_remit", "Payroll source deduction remittances", "cra", "monthly", "Remitter types and due dates not fetched.", applies={"requires": ["employer"]})],
 "e_invoicing": [P("No federal e-invoicing mandate identified; not verified.", id="federal")],
 "registers": [P("Corporate registers depend on the CBCA or provincial statute - not fetched.", id="corporate_law")],
 "subdivisions": ["CA-ON", "CA-QC", "CA-BC", "CA-AB"],
 "business_day_roll": "next_business_day", "business_day_roll_source": "ca_t2_file",
 "pending": ["GST/HST filing periods", "Payroll remittance schedule", "Federal business limit citation", "ASPE / IFRS citation", "Provincial corporate returns (Quebec CO-17, Alberta AT1)"]
}
write("CA", CA)
def prov(code, name, rates, extra_taxes=(), pending=()):
    write(code, {"code": code, "name": name, "parent": "CA", "level": "DATA", "currency": "CAD",
                 "taxes": [{"id": "provincial_corporate_income_tax", "name": name + " corporate income tax", "rates": rates}] + list(extra_taxes),
                 "obligations": [], "pending": list(pending), "business_day_roll": "next_business_day", "business_day_roll_source": "ca_t2_file"})
prov("CA-ON", "Ontario", [rate("higher", 11.5, "CONFIRMED", "ca_rates"), rate("lower", 2.2, "CONFIRMED", "ca_rates", **{"from": "2026-07-01"}), rate("lower_before_2026_07_01", 3.2, "CONFIRMED", "ca_rates", to="2026-06-30")],
     extra_taxes=[{"id": "hst", "name": "HST (Ontario)", "rates": [rate("hst", 13, "CONFIRMED", "ca_gst_rates")]}])
prov("CA-QC", "Quebec", [rate("general", 11.5, "CONFIRMED", "ca_qc"), rate("sbd", 2.2, "ANNOUNCED", "ca_qc", note="Taxation years starting after 29 April 2026 (information bulletin - confirm enactment)"), rate("sbd_before", 3.2, "CONFIRMED", "ca_qc")],
     extra_taxes=[{"id": "qst", "name": "Quebec sales tax", "rates": [rate("qst", 9.975, "CONFIRMED", "ca_gst_rates")]}], pending=["Revenu Quebec CO-17 due dates", "SBD eligibility conditions (primary/manufacturing or hours test)"])
prov("CA-BC", "British Columbia", [rate("higher", 12, "CONFIRMED", "ca_rates"), rate("lower", 2, "CONFIRMED", "ca_rates")],
     extra_taxes=[{"id": "pst", "name": "BC PST", "rates": [rate("general", 7, "CONFIRMED", "ca_bc_pst")]}])
prov("CA-AB", "Alberta", [rate("general", 8, "CONFIRMED", "ca_ab"), rate("small_business", 2, "CONFIRMED", "ca_ab")], pending=["Alberta AT1 return dates"])

# ------------------------------------------------------------------ EU 12 (largest by GDP, Eurostat)
GDP = {"DE": 4387, "FR": 2935, "IT": 2211, "ES": 1599, "NL": 1115, "PL": 852, "BE": 619, "SE": 564, "IE": 562, "AT": 500, "DK": 400, "RO": 355}
def vat(std, reduced=(), super_=None, parking=None):
    r = [rate("standard", std, "CONFIRMED", "eu_vat_rates")]
    for i, x in enumerate(reduced): r.append(rate("reduced_%d" % (i + 1), x, "CONFIRMED", "eu_vat_rates"))
    if super_ is not None: r.append(rate("super_reduced", super_, "CONFIRMED", "eu_vat_rates"))
    if parking is not None: r.append(rate("parking", parking, "CONFIRMED", "eu_vat_rates"))
    return {"id": "vat", "name": "VAT", "rates": r}
VIDA = {"id": "vida", "scope": "EU-wide (ViDA)", "rule": "Member states may mandate domestic e-invoicing; cross-border B2B digital reporting from 1 July 2030; domestic systems aligned by 1 January 2035",
        "from": "2030-07-01", "status": "CONFIRMED", "source": "eu_vida"}
def eu(code, name, currency, authority, vatd, cit, einv, gaap_name, pending):
    write(code, {"code": code, "name": name, "parent": "EU", "level": "DATA", "currency": currency, "authorities": [authority],
                 "eu_gdp_2024_eur_bn": F(GDP[code], "CONFIRMED", "eurostat_gdp"),
                 "entity_types": [{"id": "company", "name": "Limited company (national legal forms PENDING)", "kind": "company", "tax": "corporate_income_tax", "template": "company"},
                                  {"id": "sole_prop", "name": "Sole proprietor", "kind": "individual", "tax": "PENDING", "template": "individual"}],
                 "size_tiers": EU_TIERS,
                 "gaap": [P("National GAAP (%s) citation not fetched; IFRS for consolidated accounts of listed groups under the IAS Regulation - citation not fetched." % gaap_name, id="local_gaap", name=gaap_name)],
                 "taxes": [vatd, {"id": "corporate_income_tax", "name": "Corporate income tax", "rates": cit}],
                 "obligations": [pob("cit_return", "Corporate income tax return", authority["id"], "annual", "Filing deadline not verified."),
                                 pob("vat_return", "VAT return", authority["id"], "periodic", "Periodicity and deadline not verified.", applies={"requires": ["vat_registered"]}),
                                 pob("annual_accounts", "Annual accounts filing (business register)", "register", "annual", "Deadline not verified.")],
                 "e_invoicing": einv + [VIDA], "pending": pending, "business_day_roll": None})

eu("DE", "Germany", "EUR", {"id": "bmf_de", "name": "Bundesministerium der Finanzen / Finanzaemter", "url": "https://www.bundesfinanzministerium.de/"}, vat(19, [7]),
   [rate("kst", 15, "STATUTORY", "de_kstg", to="2027-12-31"), rate("kst_2028", 14, "STATUTORY", "de_kstg", year=2028), rate("kst_2029", 13, "STATUTORY", "de_kstg", year=2029),
    rate("kst_2030", 12, "STATUTORY", "de_kstg", year=2030), rate("kst_2031", 11, "STATUTORY", "de_kstg", year=2031), rate("kst_2032", 10, "STATUTORY", "de_kstg", **{"from": "2032-01-01"}),
    prate("solidarity_surcharge", "Solidaritaetszuschlag on corporation tax - not re-fetched."), prate("trade_tax", "Gewerbesteuer depends on the municipal multiplier.")],
   [{"id": "receive", "scope": "B2B domestic", "from": "2025-01-01", "rule": "All businesses must be able to receive e-invoices", "status": "CONFIRMED", "source": "de_einv"},
    {"id": "issue_general", "scope": "B2B domestic", "from": "2027-01-01", "rule": "Transition for other invoice types ends 31 December 2026 for issuers above 800,000 EUR prior-year turnover", "status": "CONFIRMED", "source": "de_einv"},
    {"id": "issue_all", "scope": "B2B domestic", "from": "2028-01-01", "rule": "Issuers with prior-year turnover up to 800,000 EUR (and non-compliant EDI) may use other invoice types until the end of 2027", "status": "CONFIRMED", "source": "de_einv"}],
   "HGB", ["CIT return deadline", "Solidarity surcharge", "Trade tax", "HGB size thresholds as transposed"])
eu("FR", "France", "EUR", {"id": "dgfip", "name": "DGFiP (impots.gouv.fr)", "url": "https://www.impots.gouv.fr/"}, vat(20, [5.5, 10], 2.1),
   [rate("is", 25, "CONFIRMED", "fr_is"), rate("is_pme", 15, "CONFIRMED", "fr_is", up_to=42500, condition="turnover 10m EUR or less, capital fully paid and at least 75% held by individuals"),
    prate("social_contribution", "Contribution sociale sur l'IS 3.3% (summary of an earlier fetch) - not re-checked on the cited page.")],
   [{"id": "receive", "scope": "B2B domestic", "from": "2026-09-01", "rule": "All businesses must be able to receive e-invoices", "status": "CONFIRMED", "source": "fr_einv"},
    {"id": "issue_large", "scope": "B2B domestic + e-reporting", "from": "2026-09-01", "rule": "Large and mid-size companies issue e-invoices and e-report", "status": "CONFIRMED", "source": "fr_einv", "applies_tiers": ["large", "medium", "listed"]},
    {"id": "issue_sme", "scope": "B2B domestic + e-reporting", "from": "2027-09-01", "rule": "SMEs and micro-enterprises issue e-invoices and e-report", "status": "CONFIRMED", "source": "fr_einv", "applies_tiers": ["small", "micro"]}],
   "Plan comptable general (PCG)", ["IS return deadline (liasse fiscale)", "TVA return deadlines", "PCG citation", "Social contribution"])
eu("IT", "Italy", "EUR", {"id": "ade", "name": "Agenzia delle Entrate", "url": "https://www.agenziaentrate.gov.it/"}, vat(22, [5, 10], 4),
   [rate("ires", 24, "CONFIRMED", "it_ires"), prate("irap", "IRAP standard rate not fetched."), prate("ires_reduced_2025", "Conditional reduced rate for 2025 only (legge di bilancio 2025) - conditions not modelled.")],
   [{"id": "sdi", "scope": "B2B / B2C domestic", "rule": "Electronic invoices through the Sistema di Interscambio (SDI); updated technical specifications v1.10 usable from 11 January 2027", "status": "CONFIRMED", "source": "it_sdi"},
    P("SDI B2B start date not re-read.", id="sdi_start")],
   "OIC (Codice civile)", ["Redditi SC deadline", "IVA annual return deadline", "IRAP"])
eu("ES", "Spain", "EUR", {"id": "aeat", "name": "Agencia Tributaria (AEAT)", "url": "https://sede.agenciatributaria.gob.es/"}, vat(21, [10], 4),
   [rate("general", 25, "CONFIRMED", "es_is"), rate("micropyme_first_50k_2026", 19, "CONFIRMED", "es_is", year=2026, up_to=50000, condition="net turnover under 1m EUR"), rate("micropyme_rest_2026", 21, "CONFIRMED", "es_is", year=2026),
    rate("erd_2026", 23, "CONFIRMED", "es_is", year=2026, note="Entidades de reducida dimension (art. 101 LIS)"), rate("new_entities", 15, "CONFIRMED", "es_is")],
   [{"id": "b2b_large", "scope": "B2B domestic", "from": "2027-10-06", "rule": "Issue and receive e-invoices where VAT turnover exceeded 8m EUR in the prior calendar year", "status": "CONFIRMED", "source": "es_einv", "applies_tiers": ["medium", "large", "listed"]},
    {"id": "b2b_rest", "scope": "B2B domestic", "from": "2028-10-06", "rule": "All other businesses and professionals", "status": "CONFIRMED", "source": "es_einv"},
    {"id": "verifactu", "scope": "Billing software (VERI*FACTU)", "to": "2028-10-05", "rule": "Billing systems must be adapted before 6 October 2028 (Real Decreto-ley 43/2026)", "status": "CONFIRMED", "source": "es_verifactu"}],
   "Plan General de Contabilidad (PGC)", ["Modelo 200 deadline", "IVA (Modelo 303) deadlines"])
eu("NL", "Netherlands", "EUR", {"id": "bd", "name": "Belastingdienst", "url": "https://www.belastingdienst.nl/"}, vat(21, [9]),
   [rate("vpb_low", 19, "CONFIRMED", "nl_vpb", up_to=200000), rate("vpb_high", 25.8, "CONFIRMED", "nl_vpb")],
   [P("B2B e-invoicing mandate not verified.", id="b2b")], "Dutch GAAP (BW2 Titel 9 / RJ)", ["VPB deadline", "BTW deadlines", "B2B mandate"])
eu("PL", "Poland", "PLN", {"id": "kas", "name": "Ministerstwo Finansow / KAS (podatki.gov.pl)", "url": "https://www.podatki.gov.pl/"}, vat(23, [5, 8]),
   [rate("cit", 19, "CONFIRMED", "pl_cit"), rate("cit_small", 9, "CONFIRMED", "pl_cit", condition="small taxpayer: 2025 revenue incl. VAT up to PLN 8,517,000 (2 million EUR) and other conditions; not on capital gains")],
   [{"id": "ksef_large", "scope": "B2B domestic (KSeF)", "from": "2026-02-01", "rule": "Issuing in KSeF for taxpayers whose 2024 sales exceeded PLN 200m", "status": "CONFIRMED", "source": "pl_ksef"},
    {"id": "ksef_rest", "scope": "B2B domestic (KSeF)", "from": "2026-04-01", "rule": "Issuing in KSeF for other taxpayers (monthly invoiced sales up to PLN 10,000 exempt until end of 2026)", "status": "CONFIRMED", "source": "pl_ksef"},
    {"id": "ksef_receive", "scope": "B2B domestic (KSeF)", "from": "2026-02-01", "rule": "Receiving through KSeF", "status": "CONFIRMED", "source": "pl_ksef"}],
   "Ustawa o rachunkowosci", ["CIT-8 deadline", "JPK_V7 deadlines", "Size thresholds as transposed"])
eu("BE", "Belgium", "EUR", {"id": "spf", "name": "SPF Finances / FOD Financien", "url": "https://finances.belgium.be/"}, vat(21, [6, 12], None, 12),
   [rate("isoc", 25, "CONFIRMED", "be_isoc"), rate("isoc_sme", 20, "CONFIRMED", "be_isoc", up_to=100000, condition="companies meeting art. 215 CIR 92 (claimed at code 1754)")],
   [{"id": "b2b", "scope": "B2B domestic", "from": "2026-01-01", "rule": "Structured e-invoicing between VAT-registered businesses", "status": "CONFIRMED", "source": "be_einv"},
    {"id": "ereporting", "scope": "E-reporting", "from": "2028-01-01", "rule": "Planned e-reporting (not yet law)", "status": "PROPOSED", "source": "be_einv"}],
   "Belgian GAAP (CSA/WVV)", ["ISOC return deadline", "VAT return deadlines"])
eu("SE", "Sweden", "SEK", {"id": "skv", "name": "Skatteverket", "url": "https://www.skatteverket.se/"}, vat(25, [6, 12]), [rate("bolagsskatt", 20.6, "CONFIRMED", "se_bolag")],
   [P("B2B e-invoicing mandate not verified.", id="b2b")], "BFNAR / K2-K3", ["Inkomstdeklaration 2 deadline", "Moms deadlines", "B2B mandate"])
eu("IE", "Ireland", "EUR", {"id": "revenue", "name": "Revenue Commissioners", "url": "https://www.revenue.ie/"}, vat(23, [9, 13.5]),
   [rate("trading", 12.5, "CONFIRMED", "ie_ct"), rate("non_trading", 25, "CONFIRMED", "ie_ct", note="Also excepted trades"), prate("pillar_two", "Minimum tax for large groups - source not pinned.")],
   [{"id": "phase1", "scope": "VAT-registered large corporates: domestic B2B e-invoicing and real-time reporting", "from": "2028-11-01", "status": "CONFIRMED", "source": "ie_einv", "applies_tiers": ["large", "listed"]},
    {"id": "phase2", "scope": "VAT-registered businesses in cross-border EU B2B trade", "from": "2029-11-01", "status": "CONFIRMED", "source": "ie_einv"},
    {"id": "phase3", "scope": "Full ViDA requirements for cross-border EU B2B", "from": "2030-07-01", "status": "CONFIRMED", "source": "ie_einv"}],
   "Irish GAAP (FRS 102 as applied in Ireland)", ["CT1 deadline", "VAT3 deadlines", "Pillar Two", "Exact November day for phases 1 and 2 (modelled as the 1st)"])
eu("AT", "Austria", "EUR", {"id": "bmf_at", "name": "Bundesministerium fuer Finanzen (usp.gv.at)", "url": "https://www.usp.gv.at/"}, vat(20, [10, 13], None, 13),
   [rate("kost", 23, "CONFIRMED", "at_kost", **{"from": "2024-01-01"})], [P("B2B e-invoicing mandate not verified.", id="b2b")], "UGB", ["KoeSt return deadline", "UVA deadlines", "B2B mandate", "Mindestkoerperschaftsteuer"])
eu("DK", "Denmark", "DKK", {"id": "skat", "name": "Skattestyrelsen", "url": "https://skat.dk/"}, vat(25, [0]),
   [rate("selskabsskat", 22, "CONFIRMED", "dk_sel", year=2026), rate("hydrocarbon", 25, "CONFIRMED", "dk_sel")], [P("B2B e-invoicing mandate not verified.", id="b2b")], "Aarsregnskabsloven", ["Selvangivelse deadline", "Moms deadlines", "B2B mandate"])
eu("RO", "Romania", "RON", {"id": "anaf", "name": "ANAF", "url": "https://www.anaf.ro/"}, vat(21, [11]),
   [prate("profit_tax", "Standard profit tax rate not fetched."), rate("micro", 1, "CONFIRMED", "ro_micro", threshold_eur=100000, note="Micro-enterprise revenue tax; revenue threshold 100,000 EUR (with linked enterprises)")],
   [P("RO e-Factura dates (B2B reporting 2024, B2C 2025, 5 calendar days) from search only - not fetched.", id="efactura")],
   "OMFP 1802/2014", ["Profit tax rate", "e-Factura dates", "D101 / D300 deadlines"])

# ------------------------------------------------------------------ EU umbrella + roadmap
write("EU", {"code": "EU", "name": "European Union (shared rules)", "level": "DATA", "currency": "EUR",
             "members_in_scope": F(list(GDP.keys()), "CONFIRMED", "eurostat_gdp", note="12 largest EU economies by 2024 GDP at current prices; the 2025 order is the same except IE ahead of SE; Czechia is 13th (321bn EUR)."),
             "size_tiers": EU_TIERS, "e_invoicing": [VIDA], "obligations": [], "taxes": [], "pending": ["IAS Regulation (EC) 1606/2002 citation (EUR-Lex pages not fetchable from this box)"]})
ROADMAP = {"note": "Later packs slot in by adding a JSON file with the same schema - no code changes. Every value starts PENDING until an official source is cited.",
           "regions": [{"region": "Eastern EU", "codes": ["CZ", "HU", "SK", "BG", "HR", "SI", "LT", "LV", "EE"]},
                       {"region": "Rest of EU / EEA / CH", "codes": ["PT", "GR", "FI", "LU", "CY", "MT", "NO", "IS", "LI", "CH"]},
                       {"region": "Australia & New Zealand", "codes": ["AU", "NZ"]},
                       {"region": "Asia", "codes": ["SG", "HK", "JP", "IN", "CN", "MY", "ID", "KR"]},
                       {"region": "Middle East", "codes": ["AE", "SA", "QA", "BH", "OM", "KW"], "note": "UAE e-invoicing and KSA ZATCA (FATOORA) to be researched from official sources."},
                       {"region": "South America", "codes": ["BR", "MX", "AR", "CL", "CO", "PE"]},
                       {"region": "Africa", "codes": ["ZA", "NG", "KE", "EG", "MA", "GH"]}]}
with open(os.path.join(OUT, "_roadmap.json"), "w", encoding="utf-8") as f:
    json.dump(ROADMAP, f, indent=1); f.write("\n")
with open(os.path.join(OUT, "_sources.json"), "w", encoding="utf-8") as f:
    json.dump(S, f, indent=1, ensure_ascii=False); f.write("\n")

if __name__ == "__main__":
    print("wrote", len([x for x in os.listdir(OUT) if not x.startswith("_")]), "packs;", len(S), "sources; new numbers 72 to", n - 1)
