"""RTI Full Payment Submission (FPS) and Employer Payment Summary (EPS) XML for tax year 2026-27.

Schema: HMRC 'RTI RIM 2027 v1.0' (Real Time Information internet submissions: 2026 to 2027 technical
specifications, GOV.UK). Namespaces:
  FPS http://www.govtalk.gov.uk/taxation/PAYE/RTI/FullPaymentSubmission/26-27/1
  EPS http://www.govtalk.gov.uk/taxation/PAYE/RTI/EmployerPaymentSummary/26-27/1
The bundled XSDs (data/rti/) validate the IRenvelope when the optional lxml package is installed.

Submission goes through HMRC's Government Gateway Transaction Engine (GovTalk envelope, class HMRC-PAYE-RTI-FPS /
HMRC-PAYE-RTI-EPS) using the employer's or agent's Government Gateway credentials, which Folionyx does not hold.
Folionyx generates and validates the file with placeholders, records approval, and only at submission time substitutes
the Gateway user ID/password and HMRC vendor ID from environment variables (HMRC_RTI_SENDER_ID, HMRC_RTI_PASSWORD,
HMRC_VENDOR_ID) in memory. The IRmark covers the IRenvelope only, so substitution does not change it.
Endpoints: sandbox = External Test Service https://test-transaction-engine.tax.service.gov.uk/submission;
production = https://transaction-engine.tax.service.gov.uk/submission (needs HMRC_ENV=production + HMRC_ALLOW_PRODUCTION=1
and HMRC recognition of the product).
"""
import base64
import threading
import hashlib
import os
import xml.etree.ElementTree as ET
from decimal import Decimal

from .. import __version__

FPS_NS = "http://www.govtalk.gov.uk/taxation/PAYE/RTI/FullPaymentSubmission/26-27/1"
EPS_NS = "http://www.govtalk.gov.uk/taxation/PAYE/RTI/EmployerPaymentSummary/26-27/1"
# Schemas by tax year. 2027-28 = HMRC 'RTI RIM 2028 v2.0' (GOV.UK 'Real Time Information internet submissions: 2027 to 2028
# technical specifications', updated 6 Oct 2026): adds payrolled benefits (Cars, Vans, PrivateMedical, OtherNonMandatedPBiKs,
# real-time Class 1A) for mandatory payrolling from 6 April 2027.
YEARS = {
    "2026-27": {"fps_ns": FPS_NS, "eps_ns": EPS_NS, "fps_xsd": "FullPaymentSubmission-2027-v1-0.xsd",
                "eps_xsd": "EmployerPaymentSummary-2027-v1-0.xsd", "start": "2026-04-06", "end": "2027-04-05"},
    "2027-28": {"fps_ns": "http://www.govtalk.gov.uk/taxation/PAYE/RTI/FullPaymentSubmission/27-28/2",
                "eps_ns": "http://www.govtalk.gov.uk/taxation/PAYE/RTI/EmployerPaymentSummary/27-28/2",
                "fps_xsd": "FullPaymentSubmission-2028-v2-0.xsd", "eps_xsd": "EmployerPaymentSummary-2028-v2-0.xsd",
                "start": "2027-04-06", "end": "2028-04-05"},
}
NS_XSD = {}
for _y in YEARS.values():
    NS_XSD[_y["fps_ns"]] = _y["fps_xsd"]
    NS_XSD[_y["eps_ns"]] = _y["eps_xsd"]


class RtiYearError(ValueError):
    pass


def year(tax_year):
    y = YEARS.get(str(tax_year))
    if not y:
        raise RtiYearError("No HMRC RTI schema is bundled for %s (bundled: %s)." % (tax_year, ", ".join(YEARS)))
    return y
GT_NS = "http://www.govtalk.gov.uk/CM/envelope"
DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "rti")
PAY_FREQ = {"weekly": "W1", "fortnightly": "W2", "four_weekly": "W4", "monthly": "M1"}
_NS_LOCK = threading.Lock()
PLAN = {"1": "01", "2": "02", "4": "04", "5": "05"}


def _m(v):
    return "%.2f" % Decimal(str(v or 0))


def _sub(parent, tag, text=None, **attrs):
    e = ET.SubElement(parent, tag, {k: v for k, v in attrs.items() if v is not None})
    if text is not None:
        e.text = str(text)
    return e


def _hours_band(hours):
    if hours is None:
        return "E"
    h = float(hours)
    return "A" if h < 16 else "B" if h < 24 else "C" if h < 30 else "D"


def _envelope(cls, office_no, paye_ref, ns, body_builder, test=True, sender_id="", period_end="2027-04-05"):  # period_end = tax year end
    keys = [("TaxOfficeNumber", office_no), ("TaxOfficeReference", paye_ref)]
    return govtalk_envelope(cls, keys, ns, body_builder, test=test, period_end=period_end, sender="Employer", sender_id=sender_id)


def govtalk_envelope(cls, keys, ns, body_builder, test=True, period_end="2027-04-05", sender="Employer", sender_id="",
                     organisation="HMRC", ir_keys=None, default_currency=True, irmark=True):
    """Generic GovTalk 2.0 envelope for the Transaction Engine (RTI, CT600, CIS). keys = [(Type, value)] used in both
    GovTalkDetails and the IRheader (CT and RTI rules require them to match). Credentials are placeholders."""
    root = ET.Element("{%s}GovTalkMessage" % GT_NS)
    _sub(root, "{%s}EnvelopeVersion" % GT_NS, "2.0")
    hdr = _sub(root, "{%s}Header" % GT_NS)
    md = _sub(hdr, "{%s}MessageDetails" % GT_NS)
    for t, v in (("Class", cls), ("Qualifier", "request"), ("Function", "submit"), ("CorrelationID", ""), ("Transformation", "XML"),
                 ("GatewayTest", "1" if test else "0")):
        _sub(md, "{%s}%s" % (GT_NS, t), v)
    sd = _sub(hdr, "{%s}SenderDetails" % GT_NS)
    ida = _sub(sd, "{%s}IDAuthentication" % GT_NS)
    _sub(ida, "{%s}SenderID" % GT_NS, sender_id or "SUPPLIED-AT-SUBMISSION")
    au = _sub(ida, "{%s}Authentication" % GT_NS)
    _sub(au, "{%s}Method" % GT_NS, "clear")
    _sub(au, "{%s}Role" % GT_NS, "principal")
    _sub(au, "{%s}Value" % GT_NS, "SUPPLIED-AT-SUBMISSION")
    gd = _sub(root, "{%s}GovTalkDetails" % GT_NS)
    k0 = _sub(gd, "{%s}Keys" % GT_NS)
    for t, v in keys:
        _sub(k0, "{%s}Key" % GT_NS, v, Type=t)
    td = _sub(gd, "{%s}TargetDetails" % GT_NS)
    _sub(td, "{%s}Organisation" % GT_NS, organisation)
    cr = _sub(gd, "{%s}ChannelRouting" % GT_NS)
    ch = _sub(cr, "{%s}Channel" % GT_NS)
    _sub(ch, "{%s}URI" % GT_NS, "VENDOR-ID-ISSUED-BY-HMRC")
    _sub(ch, "{%s}Product" % GT_NS, "Folionyx")
    _sub(ch, "{%s}Version" % GT_NS, __version__)
    _sub(root, "{%s}Body" % GT_NS)
    env = ET.Element("{%s}IRenvelope" % ns)
    irh = _sub(env, "{%s}IRheader" % ns)
    k = _sub(irh, "{%s}Keys" % ns)
    for t, v in (ir_keys if ir_keys is not None else keys):
        _sub(k, "{%s}Key" % ns, v, Type=t)
    _sub(irh, "{%s}PeriodEnd" % ns, period_end)
    if default_currency:
        _sub(irh, "{%s}DefaultCurrency" % ns, "GBP")
    if irmark:   # HMRC: IRmark "should not be used" for IR-PAYE-EXB (Hints and Tips 1.8, item 27)
        _sub(irh, "{%s}IRmark" % ns, None, Type="generic")
    _sub(irh, "{%s}Sender" % ns, sender)
    body_builder(env)
    return root, env


def _split_ref(employer_ref):
    """'123/AB45678' -> ('123', 'AB45678')"""
    if "/" not in (employer_ref or ""):
        raise ValueError("Employer PAYE reference must look like 123/AB45678")
    a, b = employer_ref.split("/", 1)
    return a.strip(), b.strip()


def fps_xml(company, run, employees_by_id, test=True, correction=None, final=False):
    """company: {paye_ref '123/AB456', accounts_office_ref}; run: payroll.pay_run(); employees_by_id: {id: employees row}.
    correction: {'late_reason': 'H'} marks an additional FPS that corrects an earlier one (see year_end_correction).
    final: sets FinalSubmission/ForYear on the last FPS of the tax year."""
    office, ref = _split_ref(company.get("paye_ref"))
    yr = year(run["tax_year"])
    ns = yr["fps_ns"]
    q = lambda t: "{%s}%s" % (ns, t)

    def build(env):
        fps = _sub(env, q("FullPaymentSubmission"))
        er = _sub(fps, q("EmpRefs"))
        _sub(er, q("OfficeNo"), office)
        _sub(er, q("PayeRef"), ref)
        _sub(er, q("AORef"), company.get("accounts_office_ref") or "")
        _sub(fps, q("RelatedTaxYear"), _short_year(run["tax_year"]))
        for s in run["payslips"]:
            emp = employees_by_id[s["employee_id"]]
            e = _sub(fps, q("Employee"))
            ed = _sub(e, q("EmployeeDetails"))
            if emp.get("nino"):
                _sub(ed, q("NINO"), emp["nino"].replace(" ", "").upper())
            nm = _sub(ed, q("Name"))
            _sub(nm, q("Fore"), emp["forename"])
            _sub(nm, q("Sur"), emp["surname"])
            if emp.get("address") or emp.get("postcode"):
                ad = _sub(ed, q("Address"))
                for line in [x.strip() for x in (emp.get("address") or "").split(",") if x.strip()][:4]:
                    _sub(ad, q("Line"), line)
                if emp.get("postcode"):
                    _sub(ad, q("UKPostcode"), emp["postcode"].upper())
            if emp.get("dob"):
                _sub(ed, q("BirthDate"), emp["dob"])
            _sub(ed, q("Gender"), (emp.get("gender") or "F")[0].upper())
            em = _sub(e, q("Employment"))
            if emp.get("director"):
                _sub(em, q("DirectorsNIC"), "AN")
            if emp.get("start_date") and emp["start_date"] >= yr["start"] and int(run["period_no"]) == _first_period(run, s["employee_id"]):
                st = _sub(em, q("Starter"))
                _sub(st, q("StartDate"), emp["start_date"])
                _sub(st, q("StartDec"), "A")
            _sub(em, q("PayId"), emp["payroll_id"])
            if emp.get("leave_date"):
                _sub(em, q("LeavingDate"), emp["leave_date"])
            ytd = s["ytd"]
            ftd = _sub(em, q("FiguresToDate"))
            _sub(ftd, q("TaxablePay"), _m(ytd["taxable_pay"]))
            _sub(ftd, q("TotalTax"), _m(ytd["tax"]))
            if Decimal(ytd.get("student_loan", "0")):
                _sub(ftd, q("StudentLoansTD"), _m(ytd["student_loan"]))
            if Decimal(ytd.get("postgrad_loan", "0")):
                _sub(ftd, q("PostgradLoansTD"), _m(ytd["postgrad_loan"]))
            if Decimal(str(ytd.get("pbik_total", "0"))):
                _sub(ftd, q("BenefitsTaxedViaPayrollYTD"), _m(ytd["pbik_total"]))
            p = _sub(em, q("Payment"))
            _sub(p, q("PayFreq"), PAY_FREQ[run["frequency"]])
            _sub(p, q("PmtDate"), run["pay_date"])
            if correction and correction.get("late_reason"):
                _sub(p, q("LateReason"), correction["late_reason"])
            _sub(p, q("MonthNo" if run["frequency"] == "monthly" else "WeekNo"), run["period_no"])
            _sub(p, q("PeriodsCovered"), 1)
            _sub(p, q("HoursWorked"), _hours_band(s.get("hours")))
            code = s["tax_code"].upper().replace(" ", "")
            regime = None
            if code[:1] in ("S", "C"):  # rUK codes never start with S or C
                regime, code = code[0], code[1:]
            noncum = None
            for suf in ("W1", "M1", "X"):
                if code.endswith(suf):
                    code, noncum = code[:-len(suf)], "yes"
            if emp.get("week1month1"):
                noncum = "yes"
            _sub(p, q("TaxCode"), code, BasisNonCumulative=noncum, TaxRegime=regime)
            _sub(p, q("TaxablePay"), _m(s["taxable_pay"]))
            pbik_total = Decimal(str(s.get("pbik_total") or 0))
            # item 59: net pay after statutory deductions, including the value of payrolled benefits (data item guide 2027-28)
            _sub(p, q("PayAfterStatDedns"), _m(Decimal(s["total_pay"]) - Decimal(s["tax"]) - Decimal(s["ee_nic"]) - Decimal(s["student_loan"])
                                                - Decimal(s["postgrad_loan"]) + pbik_total))
            if pbik_total or Decimal(str(ytd.get("pbik_total", "0"))):
                _sub(p, q("BenefitsTaxedViaPayroll"), _m(pbik_total))
            if run["tax_year"] >= "2027-28":
                _benefits_2028(p, q, s)
            if Decimal(s.get("pension_ee", "0")):
                _sub(p, q("EmpeePenContribnsPaid"), _m(s["pension_ee_gross"]))
            if Decimal(s.get("student_loan", "0")):
                _sub(p, q("StudentLoanRecovered"), _m(s["student_loan"]), PlanType=PLAN.get(str(emp.get("student_loan")), "01"))
            if Decimal(s.get("postgrad_loan", "0")):
                _sub(p, q("PostgradLoanRecovered"), _m(s["postgrad_loan"]))
            _sub(p, q("TaxDeductedOrRefunded"), _m(s["tax"]))
            if s.get("nic_bands") is not None:
                nv = _sub(em, q("NIlettersAndValues"))
                b = s["nic_bands"]
                ytd_b = s.get("nic_bands_ytd") or b
                _sub(nv, q("NIletter"), s["ni_letter"])
                _sub(nv, q("GrossEarningsForNICsInPd"), _m(s["total_pay"]))
                _sub(nv, q("GrossEarningsForNICsYTD"), _m(ytd["pay"]))
                _sub(nv, q("AtLELYTD"), _m(ytd_b["at_lel"]))
                _sub(nv, q("LELtoPTYTD"), _m(ytd_b["lel_to_pt"]))
                _sub(nv, q("PTtoUELYTD"), _m(ytd_b["pt_to_uel"]))
                _sub(nv, q("TotalEmpNICInPd"), _m(Decimal(s["ee_nic"]) + Decimal(s["er_nic"])))
                _sub(nv, q("TotalEmpNICYTD"), _m(Decimal(ytd["ee_nic"]) + Decimal(ytd["er_nic"])))
                _sub(nv, q("EmpeeContribnsInPd"), _m(s["ee_nic"]))
                _sub(nv, q("EmpeeContribnsYTD"), _m(ytd["ee_nic"]))
        if final:
            fs = _sub(fps, q("FinalSubmission"))
            _sub(fs, q("ForYear"), "yes")
    root, env = _envelope("HMRC-PAYE-RTI-FPS", office, ref, ns, build, test, period_end=yr["end"])
    return _finalise(root, env, ns)


def _benefits_2028(p, q, s):
    """FPS 2027-28 Payment/Benefits (RTI data items 255-355): mandated cars/fuel, vans/fuel, private medical, other
    (non-mandated) payrolled benefits and real-time Class 1A NICs. Once a YTD figure is sent it must be sent for the rest of the year."""
    per = {k: Decimal(str(v)) for k, v in (s.get("pbik") or {}).items()}
    ytd = {k: Decimal(str(v)) for k, v in (s.get("pbik_ytd") or {}).items()}
    if not any(ytd.values()) and not s.get("pbik_cars"):
        return
    b = _sub(p, q("Benefits"))
    if ytd.get("car") or ytd.get("car_fuel") or s.get("pbik_cars"):
        cs = _sub(b, q("Cars"))
        for c in s.get("pbik_cars") or []:
            car = _sub(cs, q("Car"))
            _sub(car, q("Make"), c["make"])
            _sub(car, q("FirstRegd"), c["first_registered"])
            _sub(car, q("CO2"), c["co2"])
            if c.get("zero_emissions_mileage") not in (None, ""):
                _sub(car, q("ZeroEmissionsMileage"), c["zero_emissions_mileage"])
            _sub(car, q("Fuel"), c["fuel"])
            if c.get("id"):
                _sub(car, q("ID"), c["id"])
            _sub(car, q("Amendment"), "yes" if c.get("amendment") else "no")
            _sub(car, q("Price"), _m(c["price"]))
            for k, t in (("price_of_accessories", "PriceOfAccs"), ("capital_contribution", "CapContribn"), ("private_use_contribution", "PrivUseContribn")):
                if c.get(k) not in (None, ""):
                    _sub(car, q(t), _m(c[k]))
            _sub(car, q("AvailFrom"), c["available_from"])
            _sub(car, q("CashEquiv"), _m(c["cash_equivalent"]))
            if c.get("available_to"):
                _sub(car, q("AvailTo"), c["available_to"])
            if c.get("engine_size") not in (None, ""):
                _sub(car, q("EngineSize"), c["engine_size"])
            if c.get("fuel_provided"):
                ff = _sub(car, q("FreeFuel"))
                _sub(ff, q("Provided"), c["fuel_provided"])
                _sub(ff, q("CashEquiv"), _m(c.get("fuel_cash_equivalent") or 0))
                if c.get("fuel_withdrawn"):
                    _sub(ff, q("Withdrawn"), c["fuel_withdrawn"])
        _sub(cs, q("CashEquiv"), _m(per.get("car", 0)))
        _sub(cs, q("CashEquivYTD"), _m(ytd.get("car", 0)))
        if ytd.get("car_fuel"):
            _sub(cs, q("CashEquivFuel"), _m(per.get("car_fuel", 0)))
            _sub(cs, q("CashEquivFuelYTD"), _m(ytd["car_fuel"]))
    if ytd.get("van") or ytd.get("van_fuel"):
        vs = _sub(b, q("Vans"))
        _sub(vs, q("CashEquiv"), _m(per.get("van", 0)))
        _sub(vs, q("CashEquivYTD"), _m(ytd.get("van", 0)))
        if ytd.get("van_fuel"):
            _sub(vs, q("CashEquivFuel"), _m(per.get("van_fuel", 0)))
            _sub(vs, q("CashEquivFuelYTD"), _m(ytd["van_fuel"]))
    if ytd.get("medical"):
        pm = _sub(b, q("PrivateMedical"))
        if Decimal(str(s.get("medical_cost") or 0)):
            _sub(pm, q("CostToEmployer"), _m(s["medical_cost"]))
        _sub(pm, q("CashEquiv"), _m(per.get("medical", 0)))
        _sub(pm, q("CashEquivYTD"), _m(ytd["medical"]))
    if ytd.get("other"):
        _sub(b, q("OtherNonMandatedPBiKs"), _m(per.get("other", 0)))
        _sub(b, q("OtherNonMandatedPBiKsYTD"), _m(ytd["other"]))
    if Decimal(str(s.get("class1a_pbik_ytd") or 0)):
        _sub(b, q("Class1ANICs"), _m(s.get("class1a_pbik") or 0))
        _sub(b, q("Class1ANICsYTD"), _m(s["class1a_pbik_ytd"]))


def _first_period(run, emp_id):
    return int(run.get("first_period_by_employee", {}).get(emp_id, run["period_no"]))


def eps_xml(company, tax_year, tax_month, test=True, no_payment=None, employment_allowance=None, recoverable=None, levy=None):
    """no_payment: (from, to); recoverable: {'SMPRecovered': '...', 'NICCompensationOnSMP': '...'}; levy: {'LevyDueYTD','AnnualAllce'}"""
    office, ref = _split_ref(company.get("paye_ref"))
    yr = year(tax_year)
    ns = yr["eps_ns"]
    q = lambda t: "{%s}%s" % (ns, t)

    def build(env):
        eps = _sub(env, q("EmployerPaymentSummary"))
        er = _sub(eps, q("EmpRefs"))
        _sub(er, q("OfficeNo"), office)
        _sub(er, q("PayeRef"), ref)
        _sub(er, q("AORef"), company.get("accounts_office_ref") or "")
        if no_payment:
            _sub(eps, q("NoPaymentForPeriod"), "yes")
            _sub(eps, q("NoPaymentDates"))
            npd = eps[-1]
            _sub(npd, q("From"), no_payment[0])
            _sub(npd, q("To"), no_payment[1])
        if employment_allowance is not None:
            _sub(eps, q("EmpAllceInd"), "yes" if employment_allowance else "no")
        if recoverable:
            ra = _sub(eps, q("RecoverableAmountsYTD"))
            _sub(ra, q("TaxMonth"), tax_month)
            for k in ("SMPRecovered", "SPPRecovered", "SAPRecovered", "ShPPRecovered", "SPBPRecovered", "SNCPRecovered", "NICCompensationOnSMP",
                      "NICCompensationOnSPP", "NICCompensationOnSAP", "NICCompensationOnShPP", "NICCompensationOnSPBP", "NICCompensationOnSNCP",
                      "CISDeductionsSuffered"):
                if recoverable.get(k):
                    _sub(ra, q(k), _m(recoverable[k]))
        if levy:
            al = _sub(eps, q("ApprenticeshipLevy"))
            _sub(al, q("LevyDueYTD"), _m(levy["LevyDueYTD"]))
            _sub(al, q("TaxMonth"), tax_month)
            _sub(al, q("AnnualAllce"), _m(levy.get("AnnualAllce", 15000)))
        _sub(eps, q("RelatedTaxYear"), _short_year(tax_year))
    root, env = _envelope("HMRC-PAYE-RTI-EPS", office, ref, ns, build, test, period_end=yr["end"])
    return _finalise(root, env, ns)


def _short_year(ty):
    """'2026-27' -> '26-27' (the RTI RelatedTaxYear pattern)."""
    ty = str(ty)
    return ty[2:] if len(ty) == 7 else ty


def irmark_of(xml_text, ns=None):
    """IRmark (HMRC 'IRmark specification'): remove the IRmark element (keeping the surrounding whitespace text),
    canonicalise the GovTalk Body element with C14N 1.0 (inheriting the envelope namespace), SHA-1, base64.
    Verified against HMRC's published CIS sample files (CIS300 and CISrequest 'valid file with IRmark').
    Uses lxml when installed; otherwise a standard-library path (C14N 2.0 over the Body text) that gives the same
    result for HMRC-style files without comments or namespace prefixes on the Body - verify with HMRC's test service."""
    try:
        from lxml import etree as LX
        doc = LX.fromstring(xml_text.encode("utf-8"))
        body = doc.find("{%s}Body" % GT_NS)
        for el in [e for e in body.iter() if isinstance(e.tag, str) and LX.QName(e).localname == "IRmark"]:
            parent = el.getparent()
            if el.tail:   # lxml would drop the tail with the element; DOM-based HMRC tooling keeps it
                prev = el.getprevious()
                if prev is not None:
                    prev.tail = (prev.tail or "") + el.tail
                else:
                    parent.text = (parent.text or "") + el.tail
            parent.remove(el)
        c14n = LX.tostring(body, method="c14n")
    except ImportError:
        import re
        a = xml_text.index("<Body"); b = xml_text.rindex("</Body>") + len("</Body>")
        body_txt = re.sub(r"<IRmark\b[^>]*>[^<]*</IRmark>|<IRmark\b[^>]*/>", "", xml_text[a:b])
        if "xmlns=" not in body_txt[:body_txt.index(">")]:
            body_txt = body_txt.replace("<Body", '<Body xmlns="%s"' % GT_NS, 1)
        c14n = ET.canonicalize(body_txt).encode("utf-8")
    return base64.b64encode(hashlib.sha1(c14n).digest()).decode()


def _finalise(root, env, ns):
    with _NS_LOCK:  # ElementTree's default-namespace registry is process-global
        ET.register_namespace("", GT_NS)
        outer = ET.tostring(root, encoding="unicode")
        ET.register_namespace("", ns)
        inner = ET.tostring(env, encoding="unicode")
    for empty in ("<Body />", "<Body></Body>"):
        outer = outer.replace(empty, "<Body>" + inner + "</Body>")
    xml_text = '<?xml version="1.0" encoding="UTF-8"?>\n' + outer
    mark = irmark_of(xml_text, ns)
    for empty in ('<IRmark Type="generic" />', '<IRmark Type="generic"></IRmark>'):
        xml_text = xml_text.replace(empty, '<IRmark Type="generic">%s</IRmark>' % mark)
    return xml_text


def validate(xml_text):
    """Well-formedness, namespace and (if lxml is installed) XSD validation of the IRenvelope."""
    errors, notes = [], []
    try:
        root = ET.fromstring(xml_text.encode("utf-8"))
    except ET.ParseError as e:
        return {"ok": False, "errors": ["Not well-formed XML: %s" % e], "notes": notes}
    body = root.find("{%s}Body" % GT_NS)
    env = body[0] if body is not None and len(body) else None
    if env is None or not env.tag.endswith("IRenvelope"):
        return {"ok": False, "errors": ["No IRenvelope in the GovTalk Body"], "notes": notes}
    ns = env.tag[1:].split("}")[0]
    if ns not in NS_XSD:
        return {"ok": False, "errors": ["Unrecognised namespace %s (HMRC error 5001)" % ns], "notes": notes, "namespace": ns}
    xsd = os.path.join(DATA, NS_XSD[ns])
    try:
        from lxml import etree as LX
        schema = LX.XMLSchema(LX.parse(xsd))
        doc = LX.fromstring(ET.tostring(env))
        if not schema.validate(doc):
            errors += ["XSD: line %s: %s" % (e.line, e.message) for e in schema.error_log][:20]
        else:
            notes.append("IRenvelope validates against %s" % os.path.basename(xsd))
    except ImportError:
        notes.append("Install the optional lxml package (pip3 install lxml) to validate against the HMRC XSD; structure checks only.")
    return {"ok": not errors, "errors": errors, "notes": notes, "namespace": ns}


TE = {"sandbox": "https://test-transaction-engine.tax.service.gov.uk/submission",
      "production": "https://transaction-engine.tax.service.gov.uk/submission"}


class RtiError(RuntimeError):
    pass


def credentials_present():
    return all(os.environ.get(k) for k in ("HMRC_RTI_SENDER_ID", "HMRC_RTI_PASSWORD", "HMRC_VENDOR_ID"))


def inject_credentials(xml_text):
    if not credentials_present():
        raise RtiError("HMRC_RTI_SENDER_ID, HMRC_RTI_PASSWORD and HMRC_VENDOR_ID must be set to send RTI (Government Gateway "
                       "credentials of the employer/agent and the vendor ID HMRC issues after recognition testing).")
    esc = lambda s: s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    out = xml_text.replace("<SenderID>SUPPLIED-AT-SUBMISSION</SenderID>", "<SenderID>%s</SenderID>" % esc(os.environ["HMRC_RTI_SENDER_ID"]), 1)
    out = out.replace("<Value>SUPPLIED-AT-SUBMISSION</Value>", "<Value>%s</Value>" % esc(os.environ["HMRC_RTI_PASSWORD"]), 1)
    return out.replace(">VENDOR-ID-ISSUED-BY-HMRC<", ">%s<" % esc(os.environ["HMRC_VENDOR_ID"]), 1)


def submit(xml_text, transport=None):
    """POST to the Transaction Engine. Called ONLY by the server after approvals.require_approved() succeeds.
    Returns HMRC's acknowledgement (which contains the poll URL/CorrelationID); responses must then be polled."""
    from . import env
    from ..transport import UrllibTransport
    name = env()[0]
    if name != "production" and "<GatewayTest>1</GatewayTest>" not in xml_text:
        raise RtiError("Refusing to send a live (GatewayTest=0) RTI file in sandbox mode.")
    body = inject_credentials(xml_text)
    r = (transport or UrllibTransport()).request("POST", TE[name], {"Content-Type": "text/xml; charset=UTF-8"}, body)
    return {"status": r.status, "response": r.text[:20000], "endpoint": TE[name]}
