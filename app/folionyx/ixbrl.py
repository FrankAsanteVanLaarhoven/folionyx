"""Inline XBRL (iXBRL) accounts from the ledger, tagged with the FRC 2026 Taxonomy Suite v1.0.0 (FRS 102 entry point,
used for both FRS 102 Section 1A small companies and FRS 105 micro-entities via bus:AccountingStandardsDimension),
plus a Corporation Tax computation (HMRC CT computational taxonomy 2025 - concept names NOT yet verified, see ct.py).

Every concept used is checked against data/frc2026_concepts.json, extracted from the official taxonomy zip
(https://www.frc.org.uk/documents/8907/FRC-2026-Taxonomy-v1.0.0.zip). validate() checks structure only - see
VALIDATION_LIMITS.
"""
import datetime
import html
import json
import os
import re
import xml.etree.ElementTree as ET

from . import reports
from .ledger import SYS

NS = {
    "xhtml": "http://www.w3.org/1999/xhtml",
    "ix": "http://www.xbrl.org/2013/inlineXBRL",
    "ixt": "http://www.xbrl.org/inlineXBRL/transformation/2020-02-12",
    "ixt2": "http://www.xbrl.org/inlineXBRL/transformation/2010-04-20",
    "xbrli": "http://www.xbrl.org/2003/instance",
    "xbrldi": "http://xbrl.org/2006/xbrldi",
    "link": "http://www.xbrl.org/2003/linkbase",
    "xlink": "http://www.w3.org/1999/xlink",
    "iso4217": "http://www.xbrl.org/2003/iso4217",
    "core": "http://xbrl.frc.org.uk/fr/2026-01-01/core",
    "bus": "http://xbrl.frc.org.uk/cd/2026-01-01/business",
    "direp": "http://xbrl.frc.org.uk/reports/2026-01-01/direp",
    "num": "http://www.xbrl.org/dtr/type/numeric",
}
ENTRY_POINT = "https://xbrl.frc.org.uk/FRS-102/2026-01-01/FRS-102-2026-01-01.xsd"
TAXONOMY = "FRC 2026 Taxonomy Suite v1.0.0 (published 18 November 2025)"
CH_SCHEME = "http://www.companieshouse.gov.uk/"
MANIFEST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "frc2026_concepts.json")

VALIDATION_LIMITS = [
    "Checks: well-formed XHTML (XML parser), required namespaces, exactly one ix:header with ix:references/link:schemaRef and ix:resources,"
    " every contextRef/unitRef resolves, unique context/unit/fact ids, monetary facts carry unitRef and decimals, every concept and dimension"
    " member exists in the FRC 2026 taxonomy (bundled concept list), and period type (instant/duration) matches the context.",
    "Also: explicit use of a dimension-default member (an XDT error) is detected from the bundled default list.",
    "Not checked: XBRL 2.1 calculation consistency, XBRL Dimensions (XDT) hypercube validity, FRC/Companies House/HMRC filing rules,"
    " Inline XBRL 1.1 conformance-suite rules in full, or the CT computational taxonomy. Use the Companies House test validator"
    " (https://test-validator.companieshouse.gov.uk/xbrl_validate), Arelle, or HMRC's test service before filing.",
]

FRS102_PL_TAGS = [  # (P&L group key, concept, label)
    (1, "core:TurnoverRevenue", "Turnover"), (2, "core:CostSales", "Cost of sales"),
    ("GP", "core:GrossProfitLoss", "Gross profit"), (4, "core:DistributionCosts", "Distribution costs"),
    (5, "core:AdministrativeExpenses", "Administrative expenses"), (6, "core:OtherOperatingIncomeFormat1", "Other operating income"),
    ("OP", "core:OperatingProfitLoss", "Operating profit"), (10, "core:OtherInterestReceivableSimilarIncomeFinanceIncome", "Interest receivable and similar income"),
    (12, "core:InterestPayableSimilarChargesFinanceCosts", "Interest payable and similar expenses"),
    ("PBT", "core:ProfitLossOnOrdinaryActivitiesBeforeTax", "Profit before taxation"),
    (13, "core:TaxTaxCreditOnProfitOrLossOnOrdinaryActivities", "Tax on profit"), ("PAT", "core:ProfitLoss", "Profit for the financial year")]
FRS105_PL_TAGS = [
    ("A", "core:TurnoverRevenue", "Turnover"), ("B", "core:OtherOperatingIncomeFormat2", "Other income"),
    ("C", "core:RawMaterialsConsumablesUsed", "Cost of raw materials and consumables"), ("D", "core:StaffCostsEmployeeBenefitsExpense", "Staff costs"),
    ("E", "core:DepreciationAmortisationImpairmentExpense", "Depreciation and other amounts written off assets"),
    ("F", "core:OtherOperatingExpensesFormat2", "Other charges"), ("PBT", "core:ProfitLossOnOrdinaryActivitiesBeforeTax", "Profit before tax"),
    ("G", "core:TaxTaxCreditOnProfitOrLossOnOrdinaryActivities", "Tax"), ("PAT", "core:ProfitLoss", "Profit for the financial year")]


def manifest():
    with open(MANIFEST, encoding="utf-8") as f:
        return json.load(f)


def _e(s):
    return html.escape(str(s if s is not None else ""), quote=True)


class Doc:
    def __init__(self, company_number):
        self.cn = company_number
        self.contexts, self.facts, self.units = {}, [], {"GBP": "iso4217:GBP", "pure": "xbrli:pure"}
        self.n = 0

    def ctx(self, kind, start=None, end=None, dims=None):
        dims = tuple(sorted((dims or {}).items()))
        key = (kind, start, end, dims)
        for cid, v in self.contexts.items():
            if v == key:
                return cid
        cid = "c%d" % (len(self.contexts) + 1)
        self.contexts[cid] = key
        return cid

    def num(self, concept, value_pence, ctx, display_negative_brackets=False, decimals="0", scale="0"):
        """value_pence is the concept's own sign (positive = normal balance). Whole pounds, decimals=0."""
        self.n += 1
        v = int(round(value_pence / 100.0))
        sign = ' sign="-"' if v < 0 else ""
        txt = "{:,}".format(abs(v))
        tag = '<ix:nonFraction name="%s" contextRef="%s" unitRef="GBP" decimals="%s" scale="%s" format="ixt:num-dot-decimal" id="f%d"%s>%s</ix:nonFraction>' % (
            concept, ctx, decimals, scale, self.n, sign, txt)
        if v == 0:
            tag = '<ix:nonFraction name="%s" contextRef="%s" unitRef="GBP" decimals="%s" scale="%s" format="ixt:fixed-zero" id="f%d">-</ix:nonFraction>' % (
                concept, ctx, decimals, scale, self.n)
        self.facts.append((concept, ctx))
        neg_display = (v < 0) != display_negative_brackets if v else False
        return ("(%s)" % tag) if neg_display else tag

    def pure(self, concept, value, ctx):
        self.n += 1
        self.facts.append((concept, ctx))
        return '<ix:nonFraction name="%s" contextRef="%s" unitRef="pure" decimals="0" format="ixt:num-dot-decimal" id="f%d">%s</ix:nonFraction>' % (
            concept, ctx, self.n, _e(value))

    def text(self, concept, value, ctx, hidden=False):
        self.n += 1
        self.facts.append((concept, ctx))
        return '<ix:nonNumeric name="%s" contextRef="%s" id="f%d">%s</ix:nonNumeric>' % (concept, ctx, self.n, _e(value))

    def date(self, concept, iso, ctx):
        self.n += 1
        self.facts.append((concept, ctx))
        d = datetime.date.fromisoformat(iso)
        return '<ix:nonNumeric name="%s" contextRef="%s" format="ixt:date-day-monthname-year-en" id="f%d">%d %s %d</ix:nonNumeric>' % (
            concept, ctx, self.n, d.day, d.strftime("%B"), d.year)

    def boolean(self, concept, value, ctx):
        self.n += 1
        self.facts.append((concept, ctx))
        fmt = "ixt:fixed-true" if value else "ixt:fixed-false"
        return '<ix:nonNumeric name="%s" contextRef="%s" format="%s" id="f%d">%s</ix:nonNumeric>' % (concept, ctx, fmt, self.n, "Yes" if value else "No")

    def resources_xml(self):
        out = []
        for cid, (kind, start, end, dims) in self.contexts.items():
            seg = ""
            if dims:
                seg = "<xbrli:segment>%s</xbrli:segment>" % "".join(
                    '<xbrldi:explicitMember dimension="%s">%s</xbrldi:explicitMember>' % (d, m) for d, m in dims)
            per = "<xbrli:instant>%s</xbrli:instant>" % end if kind == "instant" else \
                "<xbrli:startDate>%s</xbrli:startDate><xbrli:endDate>%s</xbrli:endDate>" % (start, end)
            out.append('<xbrli:context id="%s"><xbrli:entity><xbrli:identifier scheme="%s">%s</xbrli:identifier>%s</xbrli:entity>'
                       '<xbrli:period>%s</xbrli:period></xbrli:context>' % (cid, CH_SCHEME, _e(self.cn), seg, per))
        for uid, measure in self.units.items():
            out.append('<xbrli:unit id="%s"><xbrli:measure>%s</xbrli:measure></xbrli:unit>' % (uid, measure))
        return "".join(out)


def generate(led, period_start, period_end, info):
    """info: company_name, company_number, directors [names], signing_director, approval_date, average_employees,
    audit_exemption ('477'), dormant (bool), include_pl (bool), principal_activity (optional), framework override."""
    st = led.settings()
    coa = st.get("coa", "frs102")
    micro = info.get("framework", "frs105" if coa == "frs105" else "frs102") == "frs105"
    cn = (info.get("company_number") or st.get("company_number") or "").strip().upper()
    name = info.get("company_name") or st.get("company_name") or ""
    if not cn or not name:
        raise ValueError("Company name and Companies House number are required (set them in the client settings).")
    pl = reports.profit_and_loss(led, period_start, period_end)
    bs = reports.balance_sheet(led, period_end)
    doc = Doc(cn)
    dur = doc.ctx("duration", period_start, period_end)
    inst = doc.ctx("instant", None, period_end)
    std_member = "bus:Micro-entities" if micro else "bus:SmallEntities"
    hidden = [
        doc.text("bus:AccountingStandardsApplied", "", doc.ctx("duration", period_start, period_end, {"bus:AccountingStandardsDimension": std_member})),
        doc.text("bus:AccountsType", "", doc.ctx("duration", period_start, period_end, {"bus:AccountsTypeDimension": "bus:FullAccounts"})),
        doc.text("bus:AccountsStatusAuditedOrUnaudited", "", doc.ctx("duration", period_start, period_end,
                                                                     {"bus:AccountsStatusDimension": "bus:AuditExempt-NoAccountantsReport"})),
        doc.text("bus:EntityTradingStatus", "", dur),  # trading (the dimension default member) - no explicit member allowed
        doc.text("bus:LegalFormEntity", "", doc.ctx("duration", period_start, period_end, {"bus:LegalFormEntityDimension": "bus:PrivateLimitedCompanyLtd"})),
    ]
    # ----- header block
    body = []
    body.append('<div class="cover"><h1>%s</h1><p>Registered number: %s</p><p>%s accounts for the period %s to %s</p></div>' % (
        doc.text("bus:EntityCurrentLegalOrRegisteredName", name, dur), doc.text("bus:UKCompaniesHouseRegisteredNumber", cn, dur),
        "Micro-entity (FRS 105)" if micro else "Small company (FRS 102 Section 1A)",
        doc.date("bus:StartDateForPeriodCoveredByReport", period_start, inst),
        doc.date("bus:EndDateForPeriodCoveredByReport", period_end, inst)))
    body.append('<p class="hidden-note">Dormant: %s · Balance sheet date: %s</p>' % (
        doc.boolean("bus:EntityDormantTruefalse", bool(info.get("dormant")), dur), doc.date("bus:BalanceSheetDate", period_end, inst)))
    activity = info.get("principal_activity") or st.get("principal_activity") or ""
    if activity:
        body.append('<h2>Principal activity</h2><p>%s</p>' % doc.text("bus:DescriptionPrincipalActivities", activity, dur))
    else:
        body.append('<p class="warn">Principal activity not set - HMRC joint filing checks require it (bus:DescriptionPrincipalActivities).</p>')
    # ----- profit and loss
    if info.get("include_pl", True):
        g = {l["key"]: l["amount"] for l in pl["lines"] if l.get("key") is not None}
        if micro:
            vals = {k: g.get(k, 0) for k in "ABCDEFG"}
            vals["PBT"] = pl["profit_before_tax"]
            vals["PAT"] = pl["profit"]
            tags = FRS105_PL_TAGS
        else:
            vals = {k: g.get(k, 0) for k in (1, 2, 4, 5, 6, 10, 12, 13)}
            vals["GP"] = g.get(1, 0) + g.get(2, 0)
            vals["OP"] = vals["GP"] + g.get(4, 0) + g.get(5, 0) + g.get(6, 0)
            vals["PBT"] = pl["profit_before_tax"]
            vals["PAT"] = pl["profit"]
            tags = FRS102_PL_TAGS
        m = manifest()["concepts"]
        rows = []
        for key, concept, label in tags:
            amt = vals.get(key, 0)
            if not amt and key not in ("PBT", "PAT", 1, "A", "GP", "OP"):
                continue
            bal = m[concept]["balance"]
            fact_val = amt if bal == "credit" else -amt     # amounts arrive credit-positive
            cls = ' class="total"' if key in ("GP", "OP", "PBT", "PAT") else ""
            rows.append('<tr%s><td>%s</td><td class="n">%s</td></tr>' % (cls, _e(label), doc.num(concept, fact_val, dur, display_negative_brackets=(bal == "debit"))))
        body.append('<h2>Profit and loss account</h2><p class="muted">for the period ended %s</p><table class="fs">%s</table>' % (
            _e(_long(period_end)), "".join(rows)))
    # ----- balance sheet
    subs = bs["subtotals"]
    rows = []

    def r(label, concept, val, ctx=inst, total=False, brackets=False):
        rows.append('<tr%s><td>%s</td><td class="n">%s</td></tr>' % (' class="total"' if total else "", _e(label), doc.num(concept, val, ctx, brackets)))
    if bs["called_up_share_capital_not_paid"]:
        r("Called up share capital not paid", "core:CalledUpShareCapitalNotPaidNotExpressedAsCurrentAsset", bs["called_up_share_capital_not_paid"])
    if not micro:
        if subs.get("B.I"):
            r("Intangible assets", "core:IntangibleAssets", subs["B.I"])
        if subs.get("B.II"):
            r("Tangible assets", "core:PropertyPlantEquipment", subs["B.II"])
        if subs.get("B.III"):
            r("Investments", "core:InvestmentsFixedAssets", subs["B.III"])
    r("Fixed assets", "core:FixedAssets", bs["fixed_assets"], total=True)
    if not micro:
        if subs.get("C.I"):
            r("Stocks", "core:TotalInventories", subs["C.I"])
        if subs.get("C.II"):
            r("Debtors", "core:Debtors", subs["C.II"])
        if subs.get("C.III"):
            r("Investments", "core:CurrentAssetInvestments", subs["C.III"])
        if subs.get("C.IV"):
            r("Cash at bank and in hand", "core:CashBankOnHand", subs["C.IV"])
    r("Current assets", "core:CurrentAssets", bs["current_assets"], total=True)
    if bs["prepayments_accrued_income"]:
        r("Prepayments and accrued income", "core:PrepaymentsAccruedIncome", bs["prepayments_accrued_income"])
    within = doc.ctx("instant", None, period_end, {"core:MaturitiesOrExpirationPeriodsDimension": "core:WithinOneYear"})
    after = doc.ctx("instant", None, period_end, {"core:MaturitiesOrExpirationPeriodsDimension": "core:AfterOneYear"})
    r("Creditors: amounts falling due within one year", "core:Creditors", bs["creditors_within_one_year"], ctx=within, brackets=True)
    r("Net current assets (liabilities)", "core:NetCurrentAssetsLiabilities", bs["net_current_assets"], total=True)
    r("Total assets less current liabilities", "core:TotalAssetsLessCurrentLiabilities", bs["total_assets_less_current_liabilities"], total=True)
    if bs["creditors_after_one_year"]:
        r("Creditors: amounts falling due after more than one year", "core:Creditors", bs["creditors_after_one_year"], ctx=after, brackets=True)
    if bs["provisions"]:
        r("Provisions for liabilities", "core:ProvisionsForLiabilitiesBalanceSheetSubtotal", bs["provisions"], brackets=True)
    if bs["accruals_deferred_income"]:
        r("Accruals and deferred income", "core:AccruedLiabilitiesDeferredIncome", bs["accruals_deferred_income"], brackets=True)
    r("Net assets (liabilities)", "core:NetAssetsLiabilities", bs["net_assets"], total=True)
    rows.append('<tr><td colspan="2"><strong>Capital and reserves</strong></td></tr>')
    eq_sc = doc.ctx("instant", None, period_end, {"core:EquityClassesDimension": "core:ShareCapital"})
    eq_re = doc.ctx("instant", None, period_end, {"core:EquityClassesDimension": "core:RetainedEarningsAccumulatedLosses"})
    r("Called up share capital", "core:Equity", bs["share_capital"], ctx=eq_sc)
    if bs["other_reserves"]:
        eq_or = doc.ctx("instant", None, period_end, {"core:EquityClassesDimension": "core:OtherMiscellaneousReserve"})
        r("Other reserves", "core:Equity", bs["other_reserves"], ctx=eq_or)
    r("Profit and loss account", "core:Equity", bs["retained_earnings"], ctx=eq_re)
    r("Shareholders' funds", "core:Equity", bs["capital_and_reserves"], total=True)
    body.append('<h2>Balance sheet</h2><p class="muted">as at %s</p><table class="fs">%s</table>' % (_e(_long(period_end)), "".join(rows)))
    # ----- statements and notes
    d1 = doc.ctx("duration", period_start, period_end, {"bus:EntityOfficersDimension": "bus:Director1"})
    directors = info.get("directors") or []
    signer = info.get("signing_director") or (directors[0] if directors else "")
    stmts = [
        doc.text("direp:StatementThatCompanyEntitledToExemptionFromAuditUnderSection477CompaniesAct2006RelatingToSmallCompanies",
                 "For the year ending %s the company was entitled to exemption from audit under section 477 of the Companies Act 2006 relating to small companies." % _long(period_end), dur),
        doc.text("direp:StatementThatMembersHaveNotRequiredCompanyToObtainAnAudit",
                 "The members have not required the company to obtain an audit in accordance with section 476 of the Companies Act 2006.", dur),
        doc.text("direp:StatementThatDirectorsAcknowledgeTheirResponsibilitiesUnderCompaniesAct",
                 "The directors acknowledge their responsibilities for complying with the requirements of the Act with respect to accounting records and the preparation of accounts.", dur),
        doc.text("direp:StatementThatAccountsHaveBeenPreparedInAccordanceWithProvisionsSmallCompaniesRegime",
                 ("These accounts have been prepared in accordance with the provisions applicable to companies subject to the small companies regime"
                  + (" and in accordance with the micro-entity provisions." if micro else ".")), dur),
    ]
    approval = info.get("approval_date")
    body.append('<div class="statements">%s</div>' % "".join("<p>%s</p>" % s for s in stmts))
    if approval and signer:
        body.append('<p>The financial statements were approved by the board of directors on %s and signed on its behalf by %s, Director.%s</p>' % (
            doc.date("core:DateAuthorisationFinancialStatementsForIssue", approval, inst), doc.text("bus:NameEntityOfficer", signer, d1),
            doc.text("core:DirectorSigningFinancialStatements", "", d1)))
    else:
        body.append('<p class="warn">Approval date and signing director not set - the accounts are a DRAFT and must not be filed.</p>')
    if info.get("average_employees") not in (None, ""):
        body.append('<h3>Employees</h3><p>The average number of persons employed by the company during the period was %s.</p>' % doc.pure(
            "core:AverageNumberEmployeesDuringPeriod", int(info["average_employees"]), dur))
    if info.get("ct_note"):
        body.append(info["ct_note"])
    resources = doc.resources_xml()
    head_hidden = "".join(h for h in hidden if h)
    title = "%s - accounts %s" % (name, period_end)
    out = """<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:ix="%(ix)s" xmlns:ixt="%(ixt)s" xmlns:ixt2="%(ixt2)s" xmlns:xbrli="%(xbrli)s" xmlns:xbrldi="%(xbrldi)s" xmlns:link="%(link)s" xmlns:xlink="%(xlink)s" xmlns:iso4217="%(iso4217)s" xmlns:core="%(core)s" xmlns:bus="%(bus)s" xmlns:direp="%(direp)s" xmlns:num="%(num)s" xml:lang="en">
<head><meta http-equiv="Content-Type" content="text/html; charset=UTF-8"/><title>%(title)s</title>
<style type="text/css">body{font-family:Arial,Helvetica,sans-serif;font-size:10pt;max-width:780px;margin:24px auto;color:#111}h1{font-size:16pt}h2{font-size:12pt;margin-top:24px;border-bottom:1px solid #999}table.fs{width:100%%;border-collapse:collapse}table.fs td{padding:3px 4px}td.n{text-align:right;width:140px}tr.total td{font-weight:bold;border-top:1px solid #333}.muted{color:#555}.warn{color:#a00;font-weight:bold}.hidden-note{font-size:8pt;color:#777}.ix-hidden{display:none}</style></head>
<body>
<div style="display:none"><ix:header><ix:hidden>%(hidden)s</ix:hidden><ix:references><link:schemaRef xlink:type="simple" xlink:href="%(entry)s"/></ix:references><ix:resources>%(resources)s</ix:resources></ix:header></div>
%(body)s
<p class="hidden-note">Prepared with Folionyx from the client's ledger. Taxonomy: %(tax)s.</p>
</body></html>""" % dict(NS, title=_e(title), hidden=head_hidden, entry=ENTRY_POINT, resources=resources, body="\n".join(body), tax=_e(TAXONOMY))
    return out


def _long(iso):
    d = datetime.date.fromisoformat(iso)
    return "%d %s %d" % (d.day, d.strftime("%B"), d.year)


def validate(xhtml):
    errors, warnings = [], []
    try:
        root = ET.fromstring(xhtml.encode("utf-8"))
    except ET.ParseError as e:
        return {"ok": False, "errors": ["Not well-formed XML/XHTML: %s" % e], "warnings": [], "limits": VALIDATION_LIMITS}
    if root.tag != "{%s}html" % NS["xhtml"]:
        errors.append("Root element must be xhtml:html")
    declared = dict(re.findall(r'xmlns:([A-Za-z0-9]+)="([^"]+)"', xhtml[:3000]))
    for p in ("ix", "xbrli", "link", "xlink", "iso4217", "core", "bus"):
        if declared.get(p) != NS[p]:
            errors.append("Namespace prefix %s must be declared as %s" % (p, NS[p]))
    headers = root.findall(".//{%s}header" % NS["ix"])
    if len(headers) != 1:
        errors.append("Exactly one ix:header is required (found %d)" % len(headers))
    refs = root.findall(".//{%s}references/{%s}schemaRef" % (NS["ix"], NS["link"]))
    if not refs:
        errors.append("ix:references must contain a link:schemaRef")
    elif refs[0].get("{%s}href" % NS["xlink"]) != ENTRY_POINT:
        warnings.append("schemaRef is not the FRC 2026 FRS 102 entry point")
    ctxs = {}
    for c in root.iter("{%s}context" % NS["xbrli"]):
        cid = c.get("id")
        if cid in ctxs:
            errors.append("Duplicate context id %s" % cid)
        inst = c.find(".//{%s}instant" % NS["xbrli"])
        start, end = c.find(".//{%s}startDate" % NS["xbrli"]), c.find(".//{%s}endDate" % NS["xbrli"])
        if inst is None and (start is None or end is None):
            errors.append("Context %s has no valid period" % cid)
        if start is not None and end is not None and start.text > end.text:
            errors.append("Context %s ends before it starts" % cid)
        ident = c.find(".//{%s}identifier" % NS["xbrli"])
        if ident is None or ident.get("scheme") != CH_SCHEME or not (ident.text or "").strip():
            errors.append("Context %s needs a Companies House identifier" % cid)
        dims = {m.get("dimension"): (m.text or "").strip() for m in c.iter("{%s}explicitMember" % NS["xbrldi"])}
        ctxs[cid] = {"instant": inst is not None, "dims": dims}
    units = {u.get("id") for u in root.iter("{%s}unit" % NS["xbrli"])}
    try:
        man = manifest()
    except (OSError, ValueError):
        man = None
        warnings.append("Concept list missing - concept names not checked")
    ids, n_facts = set(), 0
    for tag in ("nonFraction", "nonNumeric"):
        for f in root.iter("{%s}%s" % (NS["ix"], tag)):
            n_facts += 1
            name, cref, fid = f.get("name", ""), f.get("contextRef"), f.get("id")
            if fid in ids:
                errors.append("Duplicate fact id %s" % fid)
            ids.add(fid)
            if cref not in ctxs:
                errors.append("Fact %s refers to unknown context %s" % (name, cref))
                continue
            if tag == "nonFraction":
                if f.get("unitRef") not in units:
                    errors.append("Fact %s has missing/unknown unitRef" % name)
                if f.get("decimals") is None:
                    errors.append("Fact %s needs a decimals attribute" % name)
                txt = "".join(f.itertext()).strip()
                if f.get("format") != "ixt:fixed-zero" and not re.match(r"^[0-9][0-9,]*(\.[0-9]+)?$", txt):
                    errors.append("Fact %s value %r does not match num-dot-decimal" % (name, txt))
            if man:
                prefix, _, local = name.partition(":")
                c = man["concepts"].get(name)
                if not c:
                    errors.append("Concept %s is not in the FRC 2026 taxonomy" % name)
                    continue
                if c["abstract"] == "true":
                    errors.append("Concept %s is abstract and cannot be reported" % name)
                if c["periodType"] == "instant" and not ctxs[cref]["instant"] or c["periodType"] == "duration" and ctxs[cref]["instant"]:
                    errors.append("Concept %s is %s but context %s is not" % (name, c["periodType"], cref))
                if tag == "nonFraction" and c["type"] == "xbrli:monetaryItemType" and f.get("unitRef") != "GBP":
                    errors.append("Monetary fact %s must use the GBP unit" % name)
                for dim, mem in ctxs[cref]["dims"].items():
                    if dim not in man["concepts"] or mem not in man["concepts"]:
                        errors.append("Dimension %s / member %s not in the taxonomy" % (dim, mem))
                    elif man.get("dimension_defaults", {}).get(dim) == mem:
                        errors.append("Context %s uses the default member %s of %s explicitly (XDT error)" % (cref, mem, dim))
    if not n_facts:
        errors.append("No tagged facts")
    return {"ok": not errors, "errors": errors, "warnings": warnings, "facts": n_facts, "contexts": len(ctxs), "limits": VALIDATION_LIMITS}


def arelle_validate(xhtml, timeout=600):
    """Optional deep validation with Arelle (XBRL 2.1, XDT, calculations, HMRC joint filing checks) if the user has
    installed it (pip install arelle-release tinycss2) and set FOLIONYX_ARELLE to the arelleCmdLine path, or it is on PATH.
    Arelle downloads the taxonomy from xbrl.frc.org.uk on first use."""
    import shutil
    import subprocess
    import tempfile
    exe = os.environ.get("FOLIONYX_ARELLE") or shutil.which("arelleCmdLine")
    if not exe:
        return {"available": False, "message": "Arelle is not installed. Optional: pip install arelle-release tinycss2"}
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "accounts.xhtml")
        with open(p, "w", encoding="utf-8") as f:
            f.write(xhtml)
        try:
            r = subprocess.run([exe, "--file", p, "--validate", "--calcDecimals", "--plugins", "validate/UK", "--disclosureSystem", "hmrc"],
                               capture_output=True, text=True, timeout=timeout)
        except (OSError, subprocess.TimeoutExpired) as e:
            return {"available": True, "ok": False, "messages": [str(e)]}
    lines = [l for l in (r.stdout + r.stderr).splitlines() if l.strip() and not l.startswith("[info") and not l.startswith("[debug")
             and not l.startswith(" - ")]
    return {"available": True, "ok": not any(l.startswith("[") for l in lines), "messages": lines[:200]}
