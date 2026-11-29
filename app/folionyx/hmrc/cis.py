"""Construction Industry Scheme (CIS): CIS300 monthly return, subcontractor verification (CISrequest) and the monthly
payment and deduction statement each subcontractor must be given.

Schemas: CISreturn-v1-2.xsd / CISrequest-v1-2.xsd (HMRC, bundled in data/cis with core-v2-0.xsd).
GovTalk classes IR-CIS-CIS300MR and IR-CIS-VERIFY, TargetDetails Organisation "IR", keys TaxOfficeNumber and
TaxOfficeReference (from the employer PAYE reference). IRmark is required and is checked against HMRC's published
"valid file with IRmark" samples in the tests.

Nothing here sends anything. Files carry placeholder credentials; the server injects the PAYE Government Gateway
credentials from environment variables (HMRC_RTI_SENDER_ID / HMRC_RTI_PASSWORD / HMRC_VENDOR_ID) only after a named
approver has approved the exact file, and sends to the Transaction Engine test service unless HMRC_ENV=production.
"""
import datetime
import html
import os
import re
import xml.etree.ElementTree as ET
from decimal import Decimal, ROUND_FLOOR

from . import rti
from .rti import _sub, _finalise, govtalk_envelope, irmark_of, GT_NS

RETURN_NS = "http://www.govtalk.gov.uk/taxation/CISreturn"
REQUEST_NS = "http://www.govtalk.gov.uk/taxation/CISrequest"
CLASS_RETURN = "IR-CIS-CIS300MR"
CLASS_VERIFY = "IR-CIS-VERIFY"
DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "cis")
RATES = {"gross": 0, "standard": 20, "higher": 30}   # GOV.UK 'What you must do as a CIS contractor'
UNVERIFIED = [
    "TotalPayments and CostOfMaterials must be whole pounds in the schema (pattern .00); Folionyx rounds pence down to the pound. "
    "HMRC does not state the rounding direction in the schema - confirm with the CIS guide (CIS340).",
    "The deduction is computed to the penny (rounded down) on (gross - materials) x rate; HMRC's own sample shows pence in TotalDeducted.",
]


class CISError(ValueError):
    pass


def tax_month(d):
    """Tax month containing date d: 6th of one month to 5th of the next. Returns (start, end) ISO dates."""
    d = datetime.date.fromisoformat(d) if isinstance(d, str) else d
    if d.day >= 6:
        start = d.replace(day=6)
        end = (start.replace(day=1) + datetime.timedelta(days=32)).replace(day=5)
    else:
        end = d.replace(day=5)
        start = (end.replace(day=1) - datetime.timedelta(days=1)).replace(day=6)
    return start.isoformat(), end.isoformat()


def deadlines(period_end):
    """Return due 19th after the tax month end; payment due 22nd (electronic); statements within 14 days (by the 19th)."""
    e = datetime.date.fromisoformat(period_end)
    return {"return_due": e.replace(day=19).isoformat(), "statements_due": e.replace(day=19).isoformat(),
            "payment_due_electronic": e.replace(day=22).isoformat()}


def deduction(gross_pence, materials_pence, rate):
    """CIS deduction in pence: rate% of (gross excluding VAT - materials), never negative, rounded down to the penny."""
    if rate not in (0, 20, 30):
        raise CISError("CIS rate must be 0, 20 or 30 (as given by HMRC on verification).")
    labour = max(0, int(gross_pence) - int(materials_pence))
    return int((Decimal(labour) * rate / 100).to_integral_value(rounding=ROUND_FLOOR))


def _pounds_whole(p):
    return "%d.00" % (max(0, int(p)) // 100)


def _money(p):
    p = max(0, int(p))
    return "%d.%02d" % (p // 100, p % 100)


def _keys(contractor):
    office, ref = rti._split_ref(contractor.get("paye_ref"))
    return [("TaxOfficeNumber", office), ("TaxOfficeReference", ref)]


def _contractor(parent, ns, contractor):
    utr = re.sub(r"\D", "", contractor.get("utr") or "")
    ao = (contractor.get("accounts_office_ref") or contractor.get("ao_ref") or "").replace(" ", "").upper()
    if len(utr) != 10:
        raise CISError("The contractor UTR must be 10 digits.")
    if not re.fullmatch(r"[0-9]{3}P[A-Z][A-Z0-9]{8}", ao):
        raise CISError("The Accounts Office reference must look like 123PA00012345 (13 characters).")
    c = _sub(parent, "{%s}Contractor" % ns)
    _sub(c, "{%s}UTR" % ns, utr)
    _sub(c, "{%s}AOref" % ns, ao)


def _name(parent, ns, s):
    if s.get("trading_name"):
        _sub(parent, "{%s}TradingName" % ns, s["trading_name"])
    else:
        n = _sub(parent, "{%s}Name" % ns)
        if s.get("title"):
            _sub(n, "{%s}Ttl" % ns, s["title"])
        fores = s.get("forenames") or ([s["forename"]] if s.get("forename") else [])
        if not fores or not s.get("surname"):
            raise CISError("A subcontractor needs a trading name, or forename and surname.")
        for f in fores[:2]:
            _sub(n, "{%s}Fore" % ns, f)
        _sub(n, "{%s}Sur" % ns, s["surname"])


def _display(s):
    return s.get("trading_name") or " ".join(x for x in [s.get("forename")] + [s.get("surname")] if x)


def cis300_xml(contractor, period_end, subcontractors, declarations=None, nil=False, test=True, sender="Company"):
    """CIS300 monthly return.
    contractor: {utr, accounts_office_ref, paye_ref '123/AB45678'}
    period_end: the 5th of the month (end of the tax month)
    subcontractors: [{trading_name | forename+surname, works_ref, utr, crn, nino, rate (0/20/30), verification_number
                      (required at 30%), gross (pence, excl. VAT), materials (pence)}]  - TotalDeducted is computed
    declarations: {employment_status: True, verification: True, inactivity: False}  information_correct is always 'yes'
                  (the approver confirms it when approving)."""
    if not re.fullmatch(r"\d{4}-\d{2}-05", period_end or ""):
        raise CISError("The CIS return period end is the 5th of the month (end of the tax month).")
    declarations = declarations or {}
    if nil and subcontractors:
        raise CISError("A nil return cannot list subcontractors.")
    if not nil and not subcontractors:
        raise CISError("List the subcontractors paid in the month, or file a nil return.")
    if not nil and not (declarations.get("employment_status") and declarations.get("verification")):
        raise CISError("Confirm the employment-status declaration (none of the subcontractors is an employee) and that every "
                       "subcontractor has been verified with HMRC.")
    ns = RETURN_NS
    rows = []

    def build(env):
        r = _sub(env, "{%s}CISreturn" % ns)
        _contractor(r, ns, contractor)
        if nil:
            _sub(r, "{%s}NilReturn" % ns, "yes")
        for s in subcontractors or []:
            rate = int(s.get("rate", 20))
            ded = deduction(s.get("gross", 0), s.get("materials", 0), rate)
            if rate == 30 and not s.get("verification_number"):
                raise CISError("%s: a verification number is required when deducting at the higher (30%%) rate." % _display(s))
            e = _sub(r, "{%s}Subcontractor" % ns)
            _name(e, ns, s)
            if s.get("works_ref"):
                _sub(e, "{%s}WorksRef" % ns, s["works_ref"])
            if rate == 30:
                _sub(e, "{%s}UnmatchedRate" % ns, "yes")
            for k, tag in (("utr", "UTR"), ("crn", "CRN"), ("nino", "NINO")):
                if s.get(k):
                    _sub(e, "{%s}%s" % (ns, tag), str(s[k]).replace(" ", "").upper())
            if s.get("verification_number"):
                _sub(e, "{%s}VerificationNumber" % ns, s["verification_number"].replace(" ", "").upper())
            _sub(e, "{%s}TotalPayments" % ns, _pounds_whole(s.get("gross", 0)))
            _sub(e, "{%s}CostOfMaterials" % ns, _pounds_whole(s.get("materials", 0)))
            _sub(e, "{%s}TotalDeducted" % ns, _money(ded))
            rows.append(dict(s, rate=rate, deducted=ded))
        d = _sub(r, "{%s}Declarations" % ns)
        if not nil:
            _sub(d, "{%s}EmploymentStatus" % ns, "yes")
            _sub(d, "{%s}Verification" % ns, "yes")
        _sub(d, "{%s}InformationCorrect" % ns, "yes")
        if declarations.get("inactivity"):
            _sub(d, "{%s}Inactivity" % ns, "yes")
    keys = _keys(contractor)
    root, env = govtalk_envelope(CLASS_RETURN, keys, ns, build, test=test, period_end=period_end, sender=sender, organisation="IR")
    return _finalise(root, env, ns)


def verify_xml(contractor, subcontractors, test=True, sender="Company", period_end=None):
    """CISrequest - verify (or match) up to 100 subcontractors.
    subcontractors: [{action 'verify'|'match', type soletrader|partnership|trust|company, trading_name | forename+surname,
                      works_ref, utr, crn, nino, partnership: {name, utr}, address: {lines: [...], postcode, country}, telephone}]"""
    if not 1 <= len(subcontractors or []) <= 100:
        raise CISError("A verification request covers 1 to 100 subcontractors.")
    ns = REQUEST_NS

    def build(env):
        r = _sub(env, "{%s}CISrequest" % ns)
        _contractor(r, ns, contractor)
        for s in subcontractors:
            t = s.get("type") or "soletrader"
            if t not in ("soletrader", "partnership", "trust", "company"):
                raise CISError("Subcontractor type must be soletrader, partnership, trust or company.")
            if not s.get("utr"):
                raise CISError("%s: the subcontractor's UTR is needed to verify." % _display(s))
            if t == "soletrader" and not s.get("nino"):
                raise CISError("%s: a sole trader is verified with their National Insurance number (not a temporary number)." % _display(s))
            if t == "company" and not s.get("crn"):
                raise CISError("%s: a company is verified with its company registration number." % _display(s))
            if s.get("nino") and re.match(r"^(TN|\d{2})", s["nino"].upper()):
                raise CISError("%s: temporary National Insurance numbers cannot be verified." % _display(s))
            e = _sub(r, "{%s}Subcontractor" % ns)
            _sub(e, "{%s}Action" % ns, s.get("action") or "verify")
            _sub(e, "{%s}Type" % ns, t)
            _name(e, ns, s)
            if s.get("works_ref"):
                _sub(e, "{%s}WorksRef" % ns, s["works_ref"])
            for k, tag in (("utr", "UTR"), ("crn", "CRN"), ("nino", "NINO")):
                if s.get(k):
                    _sub(e, "{%s}%s" % (ns, tag), str(s[k]).replace(" ", "").upper())
            if s.get("partnership"):
                pe = _sub(e, "{%s}Partnership" % ns)
                if s["partnership"].get("name"):
                    _sub(pe, "{%s}Name" % ns, s["partnership"]["name"])
                if s["partnership"].get("utr"):
                    _sub(pe, "{%s}UTR" % ns, s["partnership"]["utr"])
            if s.get("address"):
                a = _sub(e, "{%s}Address" % ns)
                for line in (s["address"].get("lines") or [])[:4]:
                    _sub(a, "{%s}Line" % ns, line)
                if s["address"].get("postcode"):
                    _sub(a, "{%s}PostCode" % ns, s["address"]["postcode"])
                if s["address"].get("country"):
                    _sub(a, "{%s}Country" % ns, s["address"]["country"])
            if s.get("telephone"):
                _sub(e, "{%s}Telephone" % ns, s["telephone"])
        _sub(r, "{%s}Declaration" % ns, "yes")
    pe = period_end or tax_month(datetime.date.today())[1]
    root, env = govtalk_envelope(CLASS_VERIFY, _keys(contractor), ns, build, test=test, period_end=pe, sender=sender, organisation="IR")
    return _finalise(root, env, ns)


_SCHEMA = {}


def _schema(name):
    from lxml import etree as LX
    if name not in _SCHEMA:
        with open(os.path.join(DATA, name), "rb") as f:
            txt = f.read().replace(b"http://www.inlandrevenue.gov.uk/schemas/core-v2-0.xsd", b"core-v2-0.xsd")
        _SCHEMA[name] = LX.XMLSchema(LX.fromstring(txt, base_url=os.path.join(DATA, name)))
    return _SCHEMA[name]


def validate(xml_text):
    """Class, keys (GovTalkDetails = IRheader), IRmark recomputed, and the IRenvelope against the bundled CIS XSD."""
    errors, notes = [], []
    try:
        root = ET.fromstring(xml_text.encode("utf-8"))
    except ET.ParseError as e:
        return {"ok": False, "errors": ["Not well-formed: %s" % e], "notes": notes}
    cls = root.findtext("{%s}Header/{%s}MessageDetails/{%s}Class" % (GT_NS, GT_NS, GT_NS))
    ns = {CLASS_RETURN: RETURN_NS, CLASS_VERIFY: REQUEST_NS}.get(cls)
    if not ns:
        return {"ok": False, "errors": ["Class must be %s or %s" % (CLASS_RETURN, CLASS_VERIFY)], "notes": notes}
    env = root.find("{%s}Body/{%s}IRenvelope" % (GT_NS, ns))
    if env is None:
        return {"ok": False, "errors": ["No IRenvelope in namespace %s" % ns], "notes": notes}
    gk = [(k.get("Type"), k.text) for k in root.findall("{%s}GovTalkDetails/{%s}Keys/{%s}Key" % (GT_NS, GT_NS, GT_NS))]
    ik = [(k.get("Type"), k.text) for k in env.findall("{%s}IRheader/{%s}Keys/{%s}Key" % (ns, ns, ns))]
    if gk != ik:
        errors.append("GovTalkDetails keys %s do not match IRheader keys %s" % (gk, ik))
    if root.findtext("{%s}GovTalkDetails/{%s}TargetDetails/{%s}Organisation" % (GT_NS, GT_NS, GT_NS)) != "IR":
        errors.append("TargetDetails/Organisation must be IR for CIS")
    mark = env.findtext("{%s}IRheader/{%s}IRmark" % (ns, ns))
    if not mark:
        errors.append("IRmark missing")
    elif mark != irmark_of(xml_text, ns):
        errors.append("IRmark does not match the Body (file changed after it was generated)")
    else:
        notes.append("IRmark verified")
    try:
        from lxml import etree as LX
        sch = _schema("CISreturn-v1-2.xsd" if ns == RETURN_NS else "CISrequest-v1-2.xsd")
        if not sch.validate(LX.fromstring(ET.tostring(env))):
            errors += ["XSD: %s" % e.message for e in sch.error_log][:20]
        else:
            notes.append("IRenvelope validates against %s" % ("CISreturn-v1-2.xsd" if ns == RETURN_NS else "CISrequest-v1-2.xsd"))
    except ImportError:
        notes.append("Install lxml to validate against the CIS XSDs.")
    return {"ok": not errors, "errors": errors, "notes": notes}


def deduction_statement_html(contractor, period_end, s, deducted_pence=None):
    """Monthly payment and deduction statement for one subcontractor (to be given within 14 days of the tax month end).
    Contents follow the Income Tax (Construction Industry Scheme) Regulations 2005, reg 4(10): contractor name and employer
    reference, tax month end, subcontractor name and UTR, verification number where tax was deducted at the higher rate,
    gross amount paid (excluding VAT), cost of materials, and amount deducted."""
    rate = int(s.get("rate", 20))
    ded = deduction(s.get("gross", 0), s.get("materials", 0), rate) if deducted_pence is None else deducted_pence
    f = lambda p: "£{:,.2f}".format(int(p) / 100)
    rows = [("Contractor", contractor.get("name", "")), ("Contractor's employer reference", contractor.get("paye_ref", "")),
            ("Tax month ending", period_end), ("Subcontractor", _display(s)), ("Subcontractor's UTR", s.get("utr", "")),
            ("Verification number", s.get("verification_number", "") if rate == 30 else "(not required - deduction not at the higher rate)"),
            ("Gross amount paid (excluding VAT)", f(s.get("gross", 0))), ("Less cost of materials", f(s.get("materials", 0))),
            ("Amount liable to deduction", f(max(0, int(s.get("gross", 0)) - int(s.get("materials", 0))))),
            ("Deduction rate", "%d%%" % rate), ("Amount deducted", f(ded)),
            ("Amount payable to subcontractor", f(int(s.get("gross", 0)) - ded))]
    tr = "".join("<tr><th>%s</th><td>%s</td></tr>" % (html.escape(a), html.escape(str(b))) for a, b in rows)
    return ('<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>CIS payment and deduction statement</title>'
            '<style>body{font-family:system-ui,sans-serif;margin:2em}th{text-align:left;padding:4px 16px 4px 0}td{padding:4px 0}</style>'
            '</head><body><h1>CIS payment and deduction statement</h1><table>%s</table>'
            "<p>Keep this statement: it shows the tax deducted on account of your tax and National Insurance.</p></body></html>") % tr


def submit(xml_text, transport=None):
    """Called ONLY by the server after approvals.require_approved(). Uses the PAYE Government Gateway credentials and the
    Transaction Engine chosen by HMRC_ENV (test service unless production is enabled)."""
    return rti.submit(xml_text, transport)
