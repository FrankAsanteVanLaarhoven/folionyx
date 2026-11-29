"""CT600 Company Tax Return (v3, RIM artefacts v1.994) with a tagged iXBRL computation and the iXBRL accounts attached,
for submission through HMRC's Transaction Engine.

Verified against HMRC documents (Nov 2026):
  * Schema: CT600 V3 (2026) Artefacts V1.994 'currently in live' (GOV.UK 'Corporation Tax technical specifications for CT600
    RIM artefacts'); namespace http://www.govtalk.gov.uk/taxation/CT/5. V1.995 (CT600 2027) is published but not yet live.
  * Envelope rules: 'Corporation Tax online service validation rules 1.17a' - EnvelopeVersion 2.0; Class HMRC-CT-CT600
    (HMRC-CT-CT600-TIL for Test in Live); GatewayTest 1 for the External Test Service (ETS); Key Type="UTR" in both
    GovTalkDetails and IRheader; ChannelRouting URI = 4-digit vendor ID; IRmark (Type generic) is mandatory.
  * Box mapping from the v1.994 specification (box 155 Trading/Profits ... 315 ChargeableProfits, 329 small profits
    rate/marginal relief, 330-345 FY1, 380-395 FY2, 430 CorporationTax, 435 marginal relief, 440 NetCorporationTaxChargeable,
    475/510/525). Rule 9234: 440 = 430 - 435.
  * Cross-document rule 1607: computation TaxReference and EndOfPeriodCoveredByReturn must match CT600 Reference / To.
  * Computational taxonomy: HMRC 'Taxonomies accepted by HMRC' - CT2024 accepted for accounting periods ending up to
    31 March 2026; CT2025 for later periods. CT2024 v1.0.0 is bundled (data/ctcomp). The CT2025 package could not be
    downloaded here - install it with install_taxonomy(<zip>) (tools/ctcomp_import.py) before filing periods ending after
    31 March 2026; until then those returns are blocked from approval.
Credentials: HMRC_CT_SENDER_ID / HMRC_CT_PASSWORD (Government Gateway user ID/password of the company or agent, or the
test credentials issued by HMRC SDS) and HMRC_VENDOR_ID, read from the environment only at submission time.
Endpoints: ETS https://test-transaction-engine.tax.service.gov.uk/submission (default). Test in Live (class -TIL, live TE)
needs HMRC_CT_TEST_IN_LIVE=1. Live filing needs HMRC_ENV=production + HMRC_ALLOW_PRODUCTION=1 (not used in this build).
"""
import base64
import datetime
import glob
import html
import json
import os
import re
import xml.etree.ElementTree as ET
import zipfile
from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP

from .. import __version__, ct as ctmod
from . import rti

CT_NS = "http://www.govtalk.gov.uk/taxation/CT/5"
GT_NS = rti.GT_NS
DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
XSD = os.path.join(DATA, "ct600", "CT-2014-v1-994.xsd")
CTCOMP_DIR = os.path.join(DATA, "ctcomp")
CLASS = "HMRC-CT-CT600"
CLASS_TIL = "HMRC-CT-CT600-TIL"
CH_SCHEME = "http://www.companieshouse.gov.uk/"
IX = "http://www.xbrl.org/2013/inlineXBRL"
UNVERIFIED = [
    "CT2025 computational taxonomy package not available from HMRC's download location during this build; periods ending"
    " after 31 March 2026 are blocked until it is installed (install_taxonomy).",
    "Rates of tax are tagged as decimal fractions (0.19 shown as 19 with scale -2); HMRC's sample does not show the convention.",
    "The computation uses Inline XBRL 1.1 (the accounts format); HMRC's CT2024 sample uses Inline XBRL 1.0.",
    "Only the trading-income path is modelled (no property income, chargeable gains, group relief, R&D, loss carry-back,"
    " ring fence or supplementary pages). Capital allowances are a single input, not a pool computation.",
    "CT600 business rules in the HMRC Schematron (data/ct600/CT-2014-v1-994.sch) are not executed; HMRC's ETS/TPVS apply them.",
]


class CT600Error(RuntimeError):
    pass


# ------------------------------------------------------------------ taxonomy registry
def taxonomies():
    """Installed computational taxonomies (data/ctcomp/*_concepts.json), newest first."""
    out = []
    for p in sorted(glob.glob(os.path.join(CTCOMP_DIR, "ct*_concepts.json")), reverse=True):
        with open(p, encoding="utf-8") as f:
            m = json.load(f)
        m["_file"] = os.path.basename(p)
        out.append(m)
    return out


def taxonomy_for(period_end):
    """HMRC accepts a computational taxonomy for accounting periods whose end date is within its accepted range."""
    for m in taxonomies():
        lo, hi = m.get("accepted_period_end_from") or "0000", m.get("accepted_period_end_to") or "9999"
        if lo <= period_end <= hi:
            return m
    raise CT600Error("No installed HMRC CT computational taxonomy is accepted for an accounting period ending %s. HMRC lists CT2025"
                     " for periods ending after 31 March 2026; install its package with tools/ctcomp_import.py <CT2025 zip>." % period_end)


def install_taxonomy(zip_path, accepted_from=None, accepted_to=None, dest=CTCOMP_DIR):
    """Read an HMRC CT computational taxonomy package (zip) and write its concept manifest next to the bundled one."""
    with zipfile.ZipFile(zip_path) as z:
        names = z.namelist()
        pkg = next((n for n in names if n.endswith("META-INF/taxonomyPackage.xml")), None)
        if not pkg:
            raise CT600Error("Not a taxonomy package (no META-INF/taxonomyPackage.xml)")
        meta = z.read(pkg).decode("utf-8")
        entry = re.search(r'entryPointDocument href="([^"]+)"', meta).group(1)
        xsd = next((n for n in names if re.search(r"/ct-comp/ct-comp-\d{4}\.xsd$", n)), None)
        if not xsd:
            raise CT600Error("Package has no ct-comp/ct-comp-YYYY.xsd")
        s = z.read(xsd).decode("utf-8")
    ns = re.search(r'targetNamespace="([^"]+)"', s).group(1)
    year = re.search(r"ct-comp-(\d{4})\.xsd$", xsd).group(1)
    concepts = {}
    for a in re.findall(r"<xsd?:element ([^>]*?)/?>", s):
        n = re.search(r'\bname="([^"]+)"', a)
        if not n:
            continue
        g = lambda k: (re.search(r'\b%s="([^"]+)"' % k, a) or [None, None])[1]
        concepts["ct-comp:" + n.group(1)] = {"type": g("type"), "periodType": g("xbrli:periodType"), "abstract": g("abstract") or "false",
                                             "substitutionGroup": g("substitutionGroup")}
    out = {"taxonomy": "HMRC CT Computational Taxonomy CT%s (%s)" % (year, os.path.basename(zip_path)), "namespace": ns, "entry_point": entry,
           "accepted_period_end_from": accepted_from, "accepted_period_end_to": accepted_to, "package": os.path.basename(zip_path),
           "concepts": concepts}
    os.makedirs(dest, exist_ok=True)
    target = os.path.join(dest, "ct%s_concepts.json" % year)
    with open(target, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=0, sort_keys=True)
    return {"manifest": target, "namespace": ns, "entry_point": entry, "concepts": len(concepts)}


# ------------------------------------------------------------------ CT600 figures (whole pounds, per box)
def _w(x):
    return int(Decimal(str(max(0.0, float(x)))).to_integral_value(ROUND_DOWN))


def _p(x):
    return Decimal(str(x)).quantize(Decimal("0.01"), ROUND_HALF_UP)


def figures(c):
    """CT600 box figures from ct.compute(): whole-pound profits split across financial years by days, tax per FY at
    the small profits or main rate, standard marginal relief (box 435) where profits fall between the limits."""
    ps, pe = datetime.date.fromisoformat(c["period_start"]), datetime.date.fromisoformat(c["period_end"])
    days = sorted(ctmod._split_days(ps, pe).items())
    if len(days) > 2:
        raise CT600Error("An accounting period can span at most two financial years")
    total_days = sum(d for _, d in days)
    trading = _w(c["adjusted_trading_profit"])
    losses = min(trading, _w(c["losses_used"]))
    net = trading - losses
    chargeable = net
    extra = max(0.0, float(c["augmented_profits"]) - float(c["taxable_total_profits"]))   # exempt distributions
    augmented = chargeable + _w(extra)
    assoc = int(c.get("associates") or 0)
    fys, used = [], 0
    for i, (fy, d) in enumerate(days):
        share = chargeable - used if i == len(days) - 1 else int((Decimal(chargeable) * d / total_days).to_integral_value(ROUND_HALF_UP))
        used += share
        aug = Decimal(augmented) * d / total_days
        r = ctmod.RATES.get(fy)
        if not r:
            raise CT600Error("No Corporation Tax rates held for FY%d" % fy)
        div = 1 + max(0, assoc)
        lower = Decimal(r["lower"]) * d / 365 / div
        upper = Decimal(r["upper"]) * d / 365 / div
        if aug <= lower:
            rate, mr, basis = Decimal(str(r["small"])), Decimal(0), "small profits rate"
        else:
            rate, basis = Decimal(str(r["main"])), "main rate"
            mr = Decimal(0)
            if aug < upper and aug > 0:
                n, dd = r["fraction"]
                mr = Decimal(n) / Decimal(dd) * (upper - aug) * Decimal(share) / aug
                basis = "main rate less marginal relief"
        fys.append({"fy": fy, "days": d, "profit": share, "rate": rate, "tax": _p(Decimal(share) * rate), "marginal_relief": _p(mr), "basis": basis})
    box430 = sum((f["tax"] for f in fys), Decimal("0.00"))
    box435 = sum((f["marginal_relief"] for f in fys), Decimal("0.00"))
    box440 = box430 - box435
    return {"turnover": _w(c.get("turnover", 0)), "trading_profits": trading, "losses_bf_used": losses, "net_trading_profits": net,
            "profits_before_other_deductions": net, "chargeable_profits": chargeable, "augmented_profits": augmented, "associates": assoc,
            "small_or_marginal": any(f["basis"] != "main rate" for f in fys), "financial_years": fys,
            "corporation_tax": box430, "marginal_relief": box435, "net_ct_chargeable": box440, "tax_payable": box440,
            "profit_before_tax": c["profit_before_tax"], "addbacks": c["addbacks"], "capital_allowances": c["capital_allowances"]}


# ------------------------------------------------------------------ tagged computation (iXBRL)
def _e(s):
    return html.escape(str(s if s is not None else ""), quote=True)


class _Comp:
    def __init__(self, crn, start, end, trade):
        self.crn, self.start, self.end, self.n = crn, start, end, 0
        self.dims = '<xbrli:segment><xbrldi:explicitMember dimension="ct-comp:BusinessTypeDimension">ct-comp:Company</xbrldi:explicitMember></xbrli:segment>'
        # trade schedule items sit in the UKTrade hypercube: typed BusinessNameDimension (the trade), BusinessType = Trade
        self.trade_dims = ('<xbrli:segment><xbrldi:typedMember dimension="ct-comp:BusinessNameDimension"><ct-comp:BusinessNameDomain>%s'
                           '</ct-comp:BusinessNameDomain></xbrldi:typedMember><xbrldi:explicitMember dimension="ct-comp:BusinessTypeDimension">'
                           'ct-comp:Trade</xbrldi:explicitMember><xbrldi:explicitMember dimension="ct-comp:TerritoryDimension">ct-comp:UK'
                           '</xbrldi:explicitMember></xbrli:segment>') % _e(trade)

    def _id(self):
        self.n += 1
        return "cf%d" % self.n

    def money(self, concept, pounds, ctx="d", decimals=0):
        v = Decimal(str(pounds))
        txt = ("{:,.2f}" if decimals == 2 else "{:,.0f}").format(abs(v))
        if v == 0:
            return '<ix:nonFraction name="%s" contextRef="%s" unitRef="GBP" decimals="%d" format="ixt:fixed-zero" id="%s">0</ix:nonFraction>' % (
                concept, ctx, decimals, self._id())
        sign = ' sign="-"' if v < 0 else ""
        tag = '<ix:nonFraction name="%s" contextRef="%s" unitRef="GBP" decimals="%d" format="ixt:num-dot-decimal"%s id="%s">%s</ix:nonFraction>' % (
            concept, ctx, decimals, sign, self._id(), txt)
        return "(%s)" % tag if v < 0 else tag

    def rate(self, concept, fraction):
        pct = (Decimal(fraction) * 100).normalize()
        return '<ix:nonFraction name="%s" contextRef="d" unitRef="pure" decimals="INF" scale="-2" format="ixt:num-dot-decimal" id="%s">%s</ix:nonFraction>%%' % (
            concept, self._id(), "{:f}".format(pct))

    def integer(self, concept, n):
        if int(n) == 0:
            return '<ix:nonFraction name="%s" contextRef="d" unitRef="pure" decimals="INF" format="ixt:fixed-zero" id="%s">0</ix:nonFraction>' % (concept, self._id())
        return '<ix:nonFraction name="%s" contextRef="d" unitRef="pure" decimals="INF" format="ixt:num-dot-decimal" id="%s">%d</ix:nonFraction>' % (
            concept, self._id(), int(n))

    def text(self, concept, value, ctx="i"):
        return '<ix:nonNumeric name="%s" contextRef="%s" id="%s">%s</ix:nonNumeric>' % (concept, ctx, self._id(), _e(value))

    def date(self, concept, iso, ctx="i"):
        d = datetime.date.fromisoformat(iso)
        return '<ix:nonNumeric name="%s" contextRef="%s" format="ixt:date-day-month-year" id="%s">%02d/%02d/%04d</ix:nonNumeric>' % (
            concept, ctx, self._id(), d.day, d.month, d.year)

    def resources(self):
        ent = '<xbrli:entity><xbrli:identifier scheme="%s">%s</xbrli:identifier>%s</xbrli:entity>'
        co, tr = ent % (CH_SCHEME, _e(self.crn), self.dims), ent % (CH_SCHEME, _e(self.crn), self.trade_dims)
        dur = '<xbrli:period><xbrli:startDate>%s</xbrli:startDate><xbrli:endDate>%s</xbrli:endDate></xbrli:period>' % (self.start, self.end)
        return ('<xbrli:context id="d">%s%s</xbrli:context><xbrli:context id="t">%s%s</xbrli:context>'
                '<xbrli:context id="i">%s<xbrli:period><xbrli:instant>%s</xbrli:instant></xbrli:period></xbrli:context>'
                '<xbrli:unit id="GBP"><xbrli:measure>iso4217:GBP</xbrli:measure></xbrli:unit>'
                '<xbrli:unit id="pure"><xbrli:measure>xbrli:pure</xbrli:measure></xbrli:unit>') % (co, dur, tr, dur, co, self.end)


ADDBACK_TAGS = {"Depreciation": "ct-comp:AdjustmentsDepreciation", "Amortisation": "ct-comp:AdjustmentsAmortisation",
                "Loss on disposal of fixed assets": "ct-comp:AdjustmentsLossOrProfitOnSale",
                "Business entertainment (CTA 2009 s1298)": "ct-comp:AdjustmentsEntertaining"}


def comp_ixbrl(c, info, fig=None):
    """info: company_name, company_number, utr, period_of_account_start/end (defaults: the accounting period)."""
    tax = taxonomy_for(c["period_end"])
    fig = fig or figures(c)
    trade = (info.get("trade") or info.get("principal_activity") or "Trade").strip()[:160] or "Trade"
    k = _Comp(info["company_number"], c["period_start"], c["period_end"], trade)
    rows = []

    def row(label, cell, cls=""):
        rows.append('<tr%s><td>%s</td><td class="n">%s</td></tr>' % (' class="%s"' % cls if cls else "", _e(label), cell))

    hdr = ("<p>Company: %s<br/>UTR: %s<br/>Period of account: %s to %s<br/>Return period: %s to %s<br/>Software: %s %s</p>") % (
        k.text("ct-comp:CompanyName", info["company_name"]), k.text("ct-comp:TaxReference", info["utr"]),
        k.date("ct-comp:PeriodOfAccountStartDate", info.get("period_of_account_start") or c["period_start"]),
        k.date("ct-comp:PeriodOfAccountEndDate", info.get("period_of_account_end") or c["period_end"]),
        k.date("ct-comp:StartOfPeriodCoveredByReturn", c["period_start"]), k.date("ct-comp:EndOfPeriodCoveredByReturn", c["period_end"]),
        k.text("ct-comp:NameOfProductionSoftware", "Folionyx"), k.text("ct-comp:VersionOfProductionSoftware", __version__))
    row("Profit/(loss) before tax per statutory accounts", k.money("ct-comp:ProfitLossPerAccounts", _w(c["profit_before_tax"]) if c["profit_before_tax"] >= 0
                                                                     else -_w(-c["profit_before_tax"]), "t"))
    by_tag = {}
    for a in c["addbacks"]:
        t = ADDBACK_TAGS.get(a["reason"])
        if t:
            by_tag[t] = by_tag.get(t, 0) + a["amount"]
    dal = [t for t in ("ct-comp:AdjustmentsDepreciation", "ct-comp:AdjustmentsAmortisation", "ct-comp:AdjustmentsLossOrProfitOnSale") if t in by_tag]
    labels = {"ct-comp:AdjustmentsDepreciation": "Depreciation", "ct-comp:AdjustmentsAmortisation": "Amortisation",
              "ct-comp:AdjustmentsLossOrProfitOnSale": "Loss (or profit) on sale", "ct-comp:AdjustmentsEntertaining": "Entertaining"}
    for t in dal:
        row("Add: " + labels[t], k.money(t, _w(by_tag[t]), "t"))
    if dal:
        row("Depreciation, amortisation and loss or profit on sale", k.money("ct-comp:AdjustmentsDepreciationAmortisationAndLossOrProfitOnSale",
                                                                            sum(_w(by_tag[t]) for t in dal), "t"), "sub")
    if "ct-comp:AdjustmentsEntertaining" in by_tag:
        row("Add: Entertaining", k.money("ct-comp:AdjustmentsEntertaining", _w(by_tag["ct-comp:AdjustmentsEntertaining"]), "t"))
    adjusted_before_ca = float(c["adjusted_trading_profit"]) + float(c["capital_allowances"])
    if adjusted_before_ca >= 0:
        row("Adjusted profit for the period", k.money("ct-comp:AdjustedProfitForThePeriod", _w(adjusted_before_ca), "t"), "total")
    else:
        row("Adjusted loss for the period", k.money("ct-comp:AdjustedLossOfPeriod", _w(-adjusted_before_ca), "t"), "total")
    row("Less: capital allowances", k.money("ct-comp:TotalCapitalAllowances", _w(c["capital_allowances"]), "t"))
    row("Adjusted trading profit of this period", k.money("ct-comp:AdjustedTradingProfitOfThisPeriod", fig["trading_profits"]), "total")
    if fig["losses_bf_used"]:
        row("Less: trading losses brought forward", k.money("ct-comp:TradingLossesBroughtForwardSetAgainstTradingProfits", fig["losses_bf_used"]))
    row("Net trading profits", k.money("ct-comp:NetTradingProfits", fig["net_trading_profits"]))
    row("Profits before other deductions and reliefs", k.money("ct-comp:ProfitsBeforeOtherDeductionsAndReliefs", fig["profits_before_other_deductions"]))
    row("Total profits chargeable to corporation tax", k.money("ct-comp:TotalProfitsChargeableToCorporationTax", fig["chargeable_profits"]), "total")
    tax_rows = []
    if fig["associates"]:
        tax_rows.append('<tr><td>Number of associated companies in this period</td><td class="n">%s</td></tr>' % k.integer(
            "ct-comp:NumberOfAssociatedCompaniesInThisPeriod", fig["associates"]))
    for i, f in enumerate(fig["financial_years"], 1):
        tax_rows.append('<tr><td>Financial year %s: profit %s at %s</td><td class="n">%s</td></tr>' % (
            '<ix:nonNumeric name="ct-comp:FinancialYear%dCoveredByTheReturn" contextRef="d" id="%s">%d</ix:nonNumeric>' % (i, k._id(), f["fy"]),
            k.money("ct-comp:FY%dAmountOfProfitChargeableAtFirstRate" % i, f["profit"]), k.rate("ct-comp:FY%dFirstRateOfTax" % i, f["rate"]),
            k.money("ct-comp:FY%dTaxAtFirstRate" % i, f["tax"], decimals=2)))
    tax_rows.append('<tr class="sub"><td>Corporation tax</td><td class="n">%s</td></tr>' % k.money("ct-comp:CorporationTaxChargeable", fig["corporation_tax"], decimals=2))
    if fig["marginal_relief"]:
        tax_rows.append('<tr><td>Less: marginal relief</td><td class="n">(%s)</td></tr>' % k.money(
            "ct-comp:MarginalRateReliefForRingFenceTradesPayable", fig["marginal_relief"], decimals=2))
    tax_rows.append('<tr><td>Net corporation tax payable</td><td class="n">%s</td></tr>' % k.money("ct-comp:NetCorporationTaxPayable", fig["net_ct_chargeable"], decimals=2))
    tax_rows.append('<tr><td>Tax chargeable</td><td class="n">%s</td></tr>' % k.money("ct-comp:TaxChargeable", fig["net_ct_chargeable"], decimals=2))
    tax_rows.append('<tr class="total"><td>Tax payable</td><td class="n">%s</td></tr>' % k.money("ct-comp:TaxPayable", fig["tax_payable"], decimals=2))
    body = ('<h1>Corporation Tax computation</h1>%s<h2>Trading income: accounts adjustments - %s</h2><table>%s</table>'
            '<h2>Computation of tax chargeable (GBP)</h2><table>%s</table>'
            '<p class="note">Prepared by Folionyx from the ledger. Draft until approved by the company.</p>') % (
        hdr, '<ix:nonNumeric name="ct-comp:DescriptionOfTrade" contextRef="t" id="%s">%s</ix:nonNumeric>' % (k._id(), _e(trade)),
        "".join(rows), "".join(tax_rows))
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<html xmlns="http://www.w3.org/1999/xhtml" xmlns:ix="%s" '
            'xmlns:ixt="http://www.xbrl.org/inlineXBRL/transformation/2020-02-12" xmlns:xbrli="http://www.xbrl.org/2003/instance" '
            'xmlns:xbrldi="http://xbrl.org/2006/xbrldi" xmlns:link="http://www.xbrl.org/2003/linkbase" xmlns:xlink="http://www.w3.org/1999/xlink" '
            'xmlns:iso4217="http://www.xbrl.org/2003/iso4217" xmlns:ct-comp="%s"><head><meta http-equiv="Content-Type" content="text/html; charset=UTF-8"/>'
            '<title>Corporation Tax computation %s</title><style type="text/css">body{font-family:Arial,sans-serif;margin:2em}td{padding:2px 12px}td.n{text-align:right}'
            'tr.total td{border-top:1px solid #000;font-weight:bold}tr.sub td{font-style:italic}</style></head><body>'
            '<div style="display:none"><ix:header><ix:references><link:schemaRef xlink:type="simple" xlink:href="%s"/></ix:references>'
            '<ix:resources>%s</ix:resources></ix:header></div>%s</body></html>') % (
        IX, tax["namespace"], _e(c["period_end"]), tax["entry_point"], k.resources(), body)


def comp_validate(xhtml, utr=None, period_end=None):
    errors, warnings = [], []
    try:
        root = ET.fromstring(xhtml.encode("utf-8"))
    except ET.ParseError as e:
        return {"ok": False, "errors": ["Not well-formed (HMRC error 3303): %s" % e], "warnings": []}
    ref = root.find(".//{%s}references/{http://www.xbrl.org/2003/linkbase}schemaRef" % IX)
    href = ref.get("{http://www.w3.org/1999/xlink}href") if ref is not None else None
    man = next((m for m in taxonomies() if m["entry_point"] == href), None)
    if not man:
        return {"ok": False, "errors": ["schemaRef %s is not an installed HMRC CT computational taxonomy entry point" % href], "warnings": []}
    if period_end:
        try:
            if taxonomy_for(period_end)["entry_point"] != href:
                errors.append("Taxonomy %s is not accepted for a period ending %s" % (man["taxonomy"], period_end))
        except CT600Error as e:
            errors.append(str(e))
    ctxs = {}
    for cx in root.iter("{http://www.xbrl.org/2003/instance}context"):
        dims = {m.get("dimension"): (m.text or "").strip() for m in cx.iter("{http://xbrl.org/2006/xbrldi}explicitMember")}
        if dims.get("ct-comp:BusinessTypeDimension") not in ("ct-comp:Company", "ct-comp:Trade"):
            errors.append("Context %s must carry BusinessTypeDimension (Company or Trade; the dimension has no default)" % cx.get("id"))
        if dims.get("ct-comp:BusinessTypeDimension") == "ct-comp:Trade" and cx.find(".//{http://xbrl.org/2006/xbrldi}typedMember") is None:
            errors.append("Trade context %s needs the typed BusinessNameDimension (name of the trade)" % cx.get("id"))
        ctxs[cx.get("id")] = cx.find(".//{http://www.xbrl.org/2003/instance}instant") is not None
    units = {u.get("id") for u in root.iter("{http://www.xbrl.org/2003/instance}unit")}
    seen, n = {}, 0
    for tag in ("nonFraction", "nonNumeric"):
        for f in root.iter("{%s}%s" % (IX, tag)):
            n += 1
            name, cref = f.get("name"), f.get("contextRef")
            cdef = man["concepts"].get(name)
            if not cdef:
                errors.append("Concept %s is not in %s" % (name, man["taxonomy"]))
                continue
            if cdef["abstract"] == "true":
                errors.append("Concept %s is abstract" % name)
            if cref not in ctxs:
                errors.append("Fact %s refers to unknown context %s" % (name, cref))
                continue
            if (cdef["periodType"] == "instant") != ctxs[cref]:
                errors.append("Concept %s is %s but context %s is not" % (name, cdef["periodType"], cref))
            if tag == "nonFraction":
                if f.get("unitRef") not in units:
                    errors.append("Fact %s has an unknown unit" % name)
                if cdef["type"] == "xbrli:monetaryItemType" and f.get("unitRef") != "GBP":
                    errors.append("Monetary fact %s must be in GBP" % name)
            val = "".join(f.itertext()).strip()
            key = (name, cref)
            if key in seen and seen[key] != val:
                errors.append("Inconsistent duplicate fact values (%s) - HMRC error 3314" % name)
            seen[key] = val
            if name == "ct-comp:TaxReference" and utr and val != utr:
                errors.append("TaxReference must equal the CT600 UTR (HMRC error 1607)")
            if name == "ct-comp:TaxReference" and not re.match(r"^[0-9]{10}$", val):
                errors.append("TaxReference must be 10 digits")
            if name == "ct-comp:EndOfPeriodCoveredByReturn" and period_end:
                d = datetime.date.fromisoformat(period_end)
                if val != "%02d/%02d/%04d" % (d.day, d.month, d.year):
                    errors.append("EndOfPeriodCoveredByReturn must equal the CT600 period end (HMRC error 1607)")
    for req in ("ct-comp:CompanyName", "ct-comp:TaxReference", "ct-comp:StartOfPeriodCoveredByReturn", "ct-comp:EndOfPeriodCoveredByReturn"):
        if not any(k[0] == req for k in seen):
            errors.append("Missing %s" % req)
    if not n:
        errors.append("No tagged facts")
    return {"ok": not errors, "errors": errors, "warnings": warnings, "facts": n, "taxonomy": man["taxonomy"]}


def arelle_validate_comp(xhtml, timeout=600):
    """XBRL 2.1 + XDT + Inline XBRL validation with Arelle, resolving the HMRC taxonomy from the bundled package zip."""
    import shutil
    import subprocess
    import tempfile
    exe = os.environ.get("FOLIONYX_ARELLE") or shutil.which("arelleCmdLine")
    if not exe:
        return {"available": False, "message": "Arelle is not installed (optional)."}
    href = re.search(r'schemaRef[^>]*href="([^"]+)"', xhtml).group(1)
    man = next((m for m in taxonomies() if m["entry_point"] == href), None)
    pkg = os.path.join(CTCOMP_DIR, (man or {}).get("package") or "CT2024-v1.0.0.zip")
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "computation.xhtml")
        with open(p, "w", encoding="utf-8") as f:
            f.write(xhtml)
        try:
            r = subprocess.run([exe, "--packages", pkg, "--file", p, "--validate"], capture_output=True, text=True, timeout=timeout)
        except (OSError, subprocess.TimeoutExpired) as e:
            return {"available": True, "ok": False, "messages": [str(e)]}
    lines = [l for l in (r.stdout + r.stderr).splitlines() if l.strip() and not l.startswith("[info") and not l.startswith(" - ")]
    return {"available": True, "ok": not any(l.startswith("[") for l in lines), "messages": lines[:200]}


# ------------------------------------------------------------------ CT600 XML
def _sub(parent, tag, text=None, **attrs):
    return rti._sub(parent, "{%s}%s" % (CT_NS, tag), text, **attrs)


def _wp(n):
    return "%d.00" % int(n)


def ct600_xml(c, info, accounts_xhtml, comp_xhtml, test=True, til=False, fig=None, return_type="new"):
    """info: company_name, company_number, utr, declarant_name, declarant_status (e.g. Director), sender (Company|Agent)."""
    fig = fig or figures(c)
    utr = re.sub(r"\s", "", info.get("utr") or "")
    if not re.match(r"^[0-9]{10}$", utr):
        raise CT600Error("The company's 10-digit Corporation Tax UTR is required (Ledger settings).")
    name = (info.get("company_name") or "").strip()
    if not 2 <= len(name) <= 56:
        raise CT600Error("Company name must be 2-56 characters for the CT600")
    for k in ("declarant_name", "declarant_status"):
        if not 2 <= len((info.get(k) or "").strip()) <= 56:
            raise CT600Error("Declaration %s is required (2-56 characters)" % k.replace("declarant_", ""))

    def body(env):
        r = _sub(env, "CompanyTaxReturn", ReturnType=return_type)
        ci = _sub(r, "CompanyInformation")
        _sub(ci, "CompanyName", name)
        if info.get("company_number"):
            _sub(ci, "RegistrationNumber", info["company_number"])
        _sub(ci, "Reference", utr)
        _sub(ci, "CompanyType", str(int(info.get("company_type") or 0)))
        pc = _sub(ci, "PeriodCovered")
        _sub(pc, "From", c["period_start"])
        _sub(pc, "To", c["period_end"])
        ris = _sub(r, "ReturnInfoSummary")
        a = _sub(ris, "Accounts")
        _sub(a, "ThisPeriodAccounts", "yes")
        cp = _sub(ris, "Computations")
        _sub(cp, "ThisPeriodComputations", "yes")
        t = _sub(r, "Turnover")
        _sub(t, "Total", _wp(fig["turnover"]))
        calc = _sub(r, "CompanyTaxCalculation")
        inc = _sub(calc, "Income")
        tr = _sub(inc, "Trading")
        _sub(tr, "Profits", _wp(fig["trading_profits"]))
        if fig["losses_bf_used"]:
            _sub(tr, "LossesBroughtForward", _wp(fig["losses_bf_used"]))
        _sub(tr, "NetProfits", _wp(fig["net_trading_profits"]))
        _sub(calc, "ProfitsBeforeOtherDeductions", _wp(fig["profits_before_other_deductions"]))
        _sub(calc, "ChargeableProfits", _wp(fig["chargeable_profits"]))
        ctc = _sub(calc, "CorporationTaxChargeable")
        if fig["associates"] or fig["small_or_marginal"]:
            ac = _sub(ctc, "AssociatedCompanies")
            if fig["associates"]:
                if len(fig["financial_years"]) == 1:
                    _sub(ac, "ThisPeriod", str(fig["associates"]))
                else:
                    afy = _sub(ac, "AssociatedCompaniesFinancialYears")
                    _sub(afy, "FirstYear", str(fig["associates"]))
                    _sub(afy, "SecondYear", str(fig["associates"]))
            if fig["small_or_marginal"]:
                _sub(ac, "StartingOrSmallCompaniesRate", "yes")
        for tagname, f in zip(("FinancialYearOne", "FinancialYearTwo"), fig["financial_years"]):
            fy = _sub(ctc, tagname)
            _sub(fy, "Year", str(f["fy"]))
            dt = _sub(fy, "Details")
            _sub(dt, "Profit", _wp(f["profit"]))
            _sub(dt, "TaxRate", "%.2f" % (f["rate"] * 100))
            _sub(dt, "Tax", "%.2f" % f["tax"])
        _sub(calc, "CorporationTax", "%.2f" % fig["corporation_tax"])
        if fig["marginal_relief"] > 0:
            _sub(calc, "MarginalReliefForRingFenceTrades", "%.2f" % fig["marginal_relief"])
        _sub(calc, "NetCorporationTaxChargeable", "%.2f" % fig["net_ct_chargeable"])
        cto = _sub(r, "CalculationOfTaxOutstandingOrOverpaid")
        _sub(cto, "NetCorporationTaxLiability", "%.2f" % fig["net_ct_chargeable"])
        _sub(cto, "TaxChargeable", "%.2f" % fig["net_ct_chargeable"])
        _sub(cto, "TaxPayable", "%.2f" % fig["tax_payable"])
        dec = _sub(r, "Declaration")
        _sub(dec, "AcceptDeclaration", "yes")
        _sub(dec, "Name", info["declarant_name"].strip())
        _sub(dec, "Status", info["declarant_status"].strip())
        af = _sub(r, "AttachedFiles")
        xs = _sub(af, "XBRLsubmission")
        for tagname, doc, fn in (("Computation", comp_xhtml, "computation.html"), ("Accounts", accounts_xhtml, "accounts.html")):
            el = _sub(xs, tagname)
            ins = _sub(el, "Instance")
            _sub(ins, "EncodedInlineXBRLDocument", base64.b64encode(doc.encode("utf-8")).decode(), Filename=fn)

    root, env = rti.govtalk_envelope(CLASS_TIL if til else CLASS, [("UTR", utr)], CT_NS, body, test=test, period_end=c["period_end"],
                                     sender=info.get("sender") or "Company")
    return rti._finalise(root, env, CT_NS)


def validate(xml_text):
    """Well-formedness, GovTalk/IRheader key consistency, IRmark presence and (with lxml) XSD validation of the IRenvelope
    against the bundled CT-2014-v1-994.xsd. The attached computation is also checked with comp_validate()."""
    errors, notes = [], []
    try:
        root = ET.fromstring(xml_text.encode("utf-8"))
    except ET.ParseError as e:
        return {"ok": False, "errors": ["Not well-formed: %s" % e], "notes": notes}
    cls = root.findtext("{%s}Header/{%s}MessageDetails/{%s}Class" % (GT_NS, GT_NS, GT_NS))
    if cls not in (CLASS, CLASS_TIL):
        errors.append("GovTalk Class must be %s (or %s for Test in Live)" % (CLASS, CLASS_TIL))
    gk = [(k.get("Type"), k.text) for k in root.iter("{%s}Key" % GT_NS)]
    env = root.find("{%s}Body/{%s}IRenvelope" % (GT_NS, CT_NS))
    if env is None:
        return {"ok": False, "errors": errors + ["No CT IRenvelope (namespace %s) in the Body" % CT_NS], "notes": notes}
    ik = [(k.get("Type"), k.text) for k in env.find("{%s}IRheader/{%s}Keys" % (CT_NS, CT_NS))]
    if gk != ik or not ik or ik[0][0] != "UTR":
        errors.append("Key Type=UTR must be present and identical in GovTalkDetails and the IRheader")
    ref = env.findtext(".//{%s}CompanyInformation/{%s}Reference" % (CT_NS, CT_NS))
    if ik and ref != ik[0][1]:
        errors.append("CT600 Reference must equal the UTR key")
    mark = env.findtext(".//{%s}IRmark" % CT_NS)
    if not mark:
        errors.append("IRmark missing (HMRC error 2022)")
    elif rti.irmark_of(xml_text) != mark:
        errors.append("IRmark does not match the Body (HMRC error 2021)")
    try:
        from lxml import etree as LX
        schema = LX.XMLSchema(LX.parse(XSD))
        if not schema.validate(LX.fromstring(ET.tostring(env))):
            errors += ["XSD: line %s: %s" % (e.line, e.message) for e in schema.error_log][:20]
        else:
            notes.append("IRenvelope validates against CT-2014-v1-994.xsd")
    except ImportError:
        notes.append("Install the optional lxml package to validate against the HMRC CT600 XSD.")
    comp = env.find(".//{%s}Computation//{%s}EncodedInlineXBRLDocument" % (CT_NS, CT_NS))
    if comp is not None:
        cv = comp_validate(base64.b64decode(comp.text).decode("utf-8"), ref, env.findtext(".//{%s}PeriodCovered/{%s}To" % (CT_NS, CT_NS)))
        errors += ["Computation: " + e for e in cv["errors"]]
    else:
        errors.append("No iXBRL computation attached (computations must be iXBRL - HMRC error 1604)")
    if len(xml_text.encode("utf-8")) > 25 * 1024 * 1024:
        errors.append("Message exceeds 25MB (HMRC error 1614)")
    return {"ok": not errors, "errors": errors, "notes": notes}


def credentials_present():
    return all(os.environ.get(k) for k in ("HMRC_CT_SENDER_ID", "HMRC_CT_PASSWORD", "HMRC_VENDOR_ID"))


def inject_credentials(xml_text):
    if not credentials_present():
        raise CT600Error("HMRC_CT_SENDER_ID, HMRC_CT_PASSWORD and HMRC_VENDOR_ID must be set (HMRC SDS test credentials for ETS/TPVS,"
                         " or the company's/agent's Government Gateway credentials for Test in Live).")
    esc = lambda s: s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    out = xml_text.replace("<SenderID>SUPPLIED-AT-SUBMISSION</SenderID>", "<SenderID>%s</SenderID>" % esc(os.environ["HMRC_CT_SENDER_ID"]), 1)
    out = out.replace("<Value>SUPPLIED-AT-SUBMISSION</Value>", "<Value>%s</Value>" % esc(os.environ["HMRC_CT_PASSWORD"]), 1)
    return out.replace(">VENDOR-ID-ISSUED-BY-HMRC<", ">%s<" % esc(os.environ["HMRC_VENDOR_ID"]), 1)


def endpoint(xml_text):
    """ETS (test TE) for HMRC-CT-CT600 with GatewayTest=1; Test in Live goes to the live TE with the -TIL class and needs
    HMRC_CT_TEST_IN_LIVE=1. Live filing (class HMRC-CT-CT600, GatewayTest 0) needs HMRC production to be enabled."""
    from . import env
    til = "<Class>%s</Class>" % CLASS_TIL in xml_text
    if til:
        if os.environ.get("HMRC_CT_TEST_IN_LIVE") != "1":
            raise CT600Error("Test in Live submissions need HMRC_CT_TEST_IN_LIVE=1.")
        return rti.TE["production"], "test-in-live"
    if "<GatewayTest>1</GatewayTest>" in xml_text:
        return rti.TE["sandbox"], "ets"
    if env()[0] != "production":
        raise CT600Error("Refusing to send a live (GatewayTest=0) CT600 while HMRC_ENV is not production.")
    return rti.TE["production"], "live"


def submit(xml_text, transport=None):
    """POST to the Transaction Engine. Called ONLY by the server after approvals.require_approved() succeeds."""
    from ..transport import UrllibTransport
    url, mode = endpoint(xml_text)
    r = (transport or UrllibTransport()).request("POST", url, {"Content-Type": "text/xml; charset=UTF-8"}, inject_credentials(xml_text))
    return {"status": r.status, "response": r.text[:20000], "endpoint": url, "mode": mode}
