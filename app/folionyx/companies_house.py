"""Companies House: public data API lookups and XML Gateway software filing (accounts and confirmation statement).

Environment variables (never stored in files):
  CH_API_KEY                 public data API key (developer.company-information.service.gov.uk)
  CH_PRESENTER_ID            presenter ID issued by Companies House after software-filing testing
  CH_PRESENTER_AUTH          presenter authentication code
  CH_AUTH_CODE_<NUMBER>      the company's 6-character authentication code, e.g. CH_AUTH_CODE_01234567
  CH_ENV=test (default) | live ; live also needs CH_ALLOW_LIVE=1
XML Gateway: https://xmlgw.companieshouse.gov.uk/v1-0/xmlgw/Gateway (GatewayTest=1 for the test service).
Schemas listed live on the CH Schema Status page (checked Nov 2026): FormSubmission-v2-11.xsd, ConfirmationStatement-v1-3.xsd.
Accounts submissions stay PENDING in testing until CH reviews them manually; status is polled with GetSubmissionStatus.
"""
import base64
import datetime
import hashlib
import json
import os
import xml.etree.ElementTree as ET
from urllib.parse import quote

from .transport import UrllibTransport

API = "https://api.company-information.service.gov.uk"
GATEWAY = "https://xmlgw.companieshouse.gov.uk/v1-0/xmlgw/Gateway"
GT_NS = "http://www.govtalk.gov.uk/CM/envelope"
CH_HDR_NS = "http://xmlgw.companieshouse.gov.uk/Header"
CH_NS = "http://xmlgw.companieshouse.gov.uk"


class CHError(RuntimeError):
    pass


def status():
    live = os.environ.get("CH_ENV") == "live" and os.environ.get("CH_ALLOW_LIVE") == "1"
    return {"api_key_present": bool(os.environ.get("CH_API_KEY")),
            "presenter_present": bool(os.environ.get("CH_PRESENTER_ID") and os.environ.get("CH_PRESENTER_AUTH")),
            "environment": "live" if live else "test"}


def _api_get(path, transport=None):
    key = os.environ.get("CH_API_KEY")
    if not key:
        raise CHError("CH_API_KEY is not set. Register for a free key at developer.company-information.service.gov.uk and export it.")
    auth = base64.b64encode((key + ":").encode()).decode()
    r = (transport or UrllibTransport()).request("GET", API + path, {"Authorization": "Basic " + auth, "Accept": "application/json"})
    if r.status == 404:
        raise CHError("Company not found")
    if r.status >= 400:
        raise CHError("Companies House API error %s" % r.status)
    return r.json()


def normalise_number(n):
    n = (n or "").strip().upper().replace(" ", "")
    if n.isdigit():
        n = n.zfill(8)
    if len(n) != 8:
        raise CHError("Company number must be 8 characters (e.g. 01234567 or SC123456)")
    return n


def lookup(number, transport=None):
    n = normalise_number(number)
    profile = _api_get("/company/%s" % quote(n), transport)
    history = _api_get("/company/%s/filing-history?items_per_page=25" % quote(n), transport)
    return {"profile": profile, "filing_history": history}


def _md5(s):
    return hashlib.md5(s.encode("utf-8")).hexdigest()


def _sub(parent, tag, text=None, **attrs):
    e = ET.SubElement(parent, tag, attrs)
    if text is not None:
        e.text = str(text)
    return e


def envelope(cls, form_identifier, company, submission_number, form_builder=None, document=None, test=True,
             presenter_id=None, presenter_auth=None, contact=None):
    """GovTalk envelope for the CH XML Gateway. Presenter credentials are MD5-hashed (CHMD5) as CH requires;
    when they are not supplied, placeholders are used and the file is for review only."""
    ET.register_namespace("", GT_NS)
    root = ET.Element("{%s}GovTalkMessage" % GT_NS)
    _sub(root, "{%s}EnvelopeVersion" % GT_NS, "1.0")
    h = _sub(root, "{%s}Header" % GT_NS)
    md = _sub(h, "{%s}MessageDetails" % GT_NS)
    _sub(md, "{%s}Class" % GT_NS, cls)
    _sub(md, "{%s}Qualifier" % GT_NS, "request")
    _sub(md, "{%s}TransactionID" % GT_NS, datetime.datetime.now().strftime("%Y%m%d%H%M%S%f")[:20])
    _sub(md, "{%s}GatewayTest" % GT_NS, "1" if test else "0")
    sd = _sub(h, "{%s}SenderDetails" % GT_NS)
    ida = _sub(sd, "{%s}IDAuthentication" % GT_NS)
    _sub(ida, "{%s}SenderID" % GT_NS, _md5(presenter_id) if presenter_id else "PRESENTER-ID-MD5")
    au = _sub(ida, "{%s}Authentication" % GT_NS)
    _sub(au, "{%s}Method" % GT_NS, "CHMD5")
    _sub(au, "{%s}Value" % GT_NS, _md5(presenter_auth) if presenter_auth else "PRESENTER-AUTH-MD5")
    if contact and contact.get("email"):
        _sub(sd, "{%s}EmailAddress" % GT_NS, contact["email"])
    gd = _sub(root, "{%s}GovTalkDetails" % GT_NS)
    _sub(gd, "{%s}Keys" % GT_NS)
    body = _sub(root, "{%s}Body" % GT_NS)
    fs = _sub(body, "{%s}FormSubmission" % CH_HDR_NS)
    fh = _sub(fs, "{%s}FormHeader" % CH_HDR_NS)
    num = normalise_number(company["number"])
    prefix = num[:2] if num[:2].isalpha() else ""
    _sub(fh, "{%s}CompanyNumber" % CH_HDR_NS, num[2:] if prefix else num)
    _sub(fh, "{%s}CompanyType" % CH_HDR_NS, company.get("type") or (prefix if prefix in ("SC", "NI", "OC", "SO", "NC", "R") else "EW"))
    _sub(fh, "{%s}CompanyName" % CH_HDR_NS, company["name"].upper())
    _sub(fh, "{%s}CompanyAuthenticationCode" % CH_HDR_NS, company.get("auth_code") or "AUTHCD")
    _sub(fh, "{%s}PackageReference" % CH_HDR_NS, company.get("package_reference") or "0012")
    _sub(fh, "{%s}Language" % CH_HDR_NS, "EN")
    _sub(fh, "{%s}FormIdentifier" % CH_HDR_NS, form_identifier)
    _sub(fh, "{%s}SubmissionNumber" % CH_HDR_NS, "%06d" % int(submission_number))
    if contact and contact.get("name") and contact.get("phone"):
        _sub(fh, "{%s}ContactName" % CH_HDR_NS, contact["name"])
        _sub(fh, "{%s}ContactNumber" % CH_HDR_NS, contact["phone"])
    _sub(fs, "{%s}DateSigned" % CH_HDR_NS, datetime.date.today().isoformat())
    form = _sub(fs, "{%s}Form" % CH_HDR_NS)  # required by FormSubmission-v2-11; empty for accounts
    if form_builder:
        form_builder(form)
    if document:
        doc = _sub(fs, "{%s}Document" % CH_HDR_NS)
        _sub(doc, "{%s}Data" % CH_HDR_NS, base64.b64encode(document["data"]).decode())
        _sub(doc, "{%s}Date" % CH_HDR_NS, document.get("date") or datetime.date.today().isoformat())
        _sub(doc, "{%s}Filename" % CH_HDR_NS, document["filename"])
        _sub(doc, "{%s}ContentType" % CH_HDR_NS, "application/xml")
        _sub(doc, "{%s}Category" % CH_HDR_NS, "ACCOUNTS")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode")


def accounts_submission(company, ixbrl_bytes, submission_number, test=True, contact=None):
    return envelope("Accounts", "Accounts", company, submission_number, document={"data": ixbrl_bytes, "filename": "accounts.html"},
                    test=test, contact=contact)


def _n(v):
    """Decimal text for CH share figures (up to 6 dp, no exponent)."""
    from decimal import Decimal
    d = Decimal(str(v)).normalize()
    s = format(d, "f")
    return s


def _name(parent, p, order=("Title", "Forename", "OtherForenames", "Surname")):
    for k in order:
        v = p.get(k.lower() if k != "OtherForenames" else "other_forenames")
        if v:
            _sub(parent, "{%s}%s" % (CH_NS, k), v)


def _address(parent, tag, a, ro=False):
    """AddressBaseType / ROAddressType. ro=True uses the registered-office country list (GB-ENG, GB-WLS, GB-SCT, GB-NIR, GBR, UNDEF)
    and requires a postcode."""
    e = _sub(parent, "{%s}%s" % (CH_NS, tag))
    for k in ("premise", "street", "thoroughfare", "post_town", "county"):
        if a.get(k):
            _sub(e, "{%s}%s" % (CH_NS, {"post_town": "PostTown"}.get(k, k.capitalize())), a[k])
    if a.get("other_foreign_country") and not ro:
        _sub(e, "{%s}OtherForeignCountry" % CH_NS, a["other_foreign_country"])
    else:
        _sub(e, "{%s}Country" % CH_NS, a.get("country") or "GB-ENG")
    if a.get("postcode") or ro:
        _sub(e, "{%s}Postcode" % CH_NS, a.get("postcode") or "")
    if ro and a.get("care_of"):
        _sub(e, "{%s}CareofName" % CH_NS, a["care_of"])
    return e


def _verification(parent, tag, p):
    vd = _sub(parent, "{%s}%s" % (CH_NS, tag))
    _sub(vd, "{%s}CompaniesHousePersonalCode" % CH_NS, p["personal_code"])
    vs = _sub(vd, "{%s}VerificationStatements" % CH_NS)
    _sub(vs, "{%s}VerificationStatementForIndividual" % CH_NS, "INDIVIDUAL_VERIFIED")
    if p.get("name_mismatch_reason"):
        _sub(vd, "{%s}NameMismatchReason" % CH_NS, p["name_mismatch_reason"])


NAME_MISMATCH = ("PREFERRED_NAME", "LEGALLY_CHANGED", "TRANSLATION_OR_DIFF_CONV", "REGISTER_ERROR", "NOT_SAY")


def _check_person(p, what, need_dob=True):
    if not (p.get("surname") or "").strip():
        raise CHError("%s: surname is required." % what)
    if need_dob and not p.get("dob"):
        raise CHError("%s %s: date of birth is required." % (what, p.get("surname")))
    if p.get("personal_code") is not None and p.get("personal_code") != "":
        c = str(p["personal_code"]).strip()
        if len(c) != 11 or not c.isalnum():
            raise CHError("%s %s: a Companies House personal code is 11 letters/digits." % (what, p.get("surname")))
        p["personal_code"] = c.upper()
    if p.get("name_mismatch_reason") and p["name_mismatch_reason"] not in NAME_MISMATCH:
        raise CHError("Name mismatch reason must be one of %s." % ", ".join(NAME_MISMATCH))


def confirmation_statement_submission(company, review_date, submission_number, test=True, contact=None, registered_email=None,
                                      changes=None, directors=None, members=False):
    """Confirmation statement (CS01), with or without changes.

    changes (all optional; only what has changed since the last statement):
      sic_codes:            up to 4 SIC 2007 codes (4-5 digits)
      statement_of_capital: [{currency, total_unpaid, shares: [{share_class, prescribed_particulars, num_shares, aggregate_nominal}]}]
                            (totals are computed from the share lines)
      shareholdings:        [{share_class, number_held, transfers: [{date, number}], shareholders: [{surname, forename} | {name}], address}]
                            (only needed for non-traded companies when shareholder information has changed)
      trading_on_market:    bool (default false)
    directors: [{title, forename, other_forenames, surname, dob, personal_code, name_mismatch_reason}] - when given the
      ConfirmationAndVerificationStatement-v1-0 form is used (live since 18 Nov 2025) with a verification statement for each
      director; otherwise ConfirmationStatement-v1-3. FormIdentifier stays "ConfirmationStatement" for both (per the CH example)."""
    changes = changes or {}
    if not review_date:
        raise CHError("Give the review (confirmation) date.")
    sic = [str(s).strip() for s in changes.get("sic_codes") or [] if str(s).strip()]
    if len(sic) > 4 or any(not s.isdigit() or not 4 <= len(s) <= 5 for s in sic):
        raise CHError("SIC codes: up to 4 codes of 4-5 digits (SIC 2007).")
    if registered_email and ("@" not in registered_email or len(registered_email) > 256):
        raise CHError("The registered email address does not look valid.")
    for d in directors or []:
        _check_person(d, "Director")
        if not d.get("forename"):
            raise CHError("Director %s: forename is required on a verification statement." % d.get("surname"))
        if not d.get("personal_code"):
            raise CHError("Director %s has no Companies House personal code. Since 18 Nov 2026 Companies House will not accept "
                          "a confirmation statement until every director has verified their identity." % d.get("surname"))
    form_name = "ConfirmationAndVerificationStatement" if directors else "ConfirmationStatement"

    def form(f):
        cs = _sub(f, "{%s}%s" % (CH_NS, form_name))
        _sub(cs, "{%s}TradingOnMarket" % CH_NS, "true" if changes.get("trading_on_market") else "false")
        _sub(cs, "{%s}ReviewDate" % CH_NS, review_date)
        if sic:
            sc = _sub(cs, "{%s}SICCodes" % CH_NS)
            for s in sic:
                _sub(sc, "{%s}SICCode" % CH_NS, s)
        if changes.get("statement_of_capital"):
            soc = _sub(cs, "{%s}StatementOfCapital" % CH_NS)
            for cap in changes["statement_of_capital"]:
                shares = cap.get("shares") or []
                if not shares:
                    raise CHError("Statement of capital: each currency needs at least one share class.")
                from decimal import Decimal
                c = _sub(soc, "{%s}Capital" % CH_NS)
                _sub(c, "{%s}TotalAmountUnpaid" % CH_NS, _n(cap.get("total_unpaid") or 0))
                _sub(c, "{%s}TotalNumberOfIssuedShares" % CH_NS, _n(sum(Decimal(str(s["num_shares"])) for s in shares)))
                _sub(c, "{%s}ShareCurrency" % CH_NS, (cap.get("currency") or "GBP").upper())
                _sub(c, "{%s}TotalAggregateNominalValue" % CH_NS, _n(sum(Decimal(str(s["aggregate_nominal"])) for s in shares)))
                for s in shares:
                    se = _sub(c, "{%s}Shares" % CH_NS)
                    _sub(se, "{%s}ShareClass" % CH_NS, s["share_class"])
                    _sub(se, "{%s}PrescribedParticulars" % CH_NS, s["prescribed_particulars"])
                    _sub(se, "{%s}NumShares" % CH_NS, _n(s["num_shares"]))
                    _sub(se, "{%s}AggregateNominalValue" % CH_NS, _n(s["aggregate_nominal"]))
        for h in changes.get("shareholdings") or []:
            he = _sub(cs, "{%s}Shareholdings" % CH_NS)
            _sub(he, "{%s}ShareClass" % CH_NS, h["share_class"])
            _sub(he, "{%s}NumberHeld" % CH_NS, _n(h["number_held"]))
            for t in h.get("transfers") or []:
                te = _sub(he, "{%s}Transfers" % CH_NS)
                _sub(te, "{%s}DateOfTransfer" % CH_NS, t["date"])
                _sub(te, "{%s}NumberSharesTransferred" % CH_NS, _n(t["number"]))
            holders = h.get("shareholders") or []
            if not 1 <= len(holders) <= 10:
                raise CHError("Each shareholding needs 1 to 10 shareholders (joint holders).")
            for p in holders:
                pe = _sub(he, "{%s}Shareholders" % CH_NS)
                ne = _sub(pe, "{%s}Name" % CH_NS)
                if p.get("name"):
                    _sub(ne, "{%s}AmalgamatedName" % CH_NS, p["name"])
                else:
                    _sub(ne, "{%s}Surname" % CH_NS, p["surname"])
                    if p.get("forename"):
                        _sub(ne, "{%s}Forename" % CH_NS, p["forename"])
                if p.get("address"):
                    _address(pe, "Address", p["address"])
        if registered_email:
            _sub(cs, "{%s}RegisteredEmailAddress" % CH_NS, registered_email)
        _sub(cs, "{%s}AcceptLawfulPurposeStatement" % CH_NS, "true")
        _sub(cs, "{%s}StateConfirmation" % CH_NS, "true")
        if directors:
            vs = _sub(cs, "{%s}VerificationStatement" % CH_NS)
            for d in directors:
                de = _sub(vs, "{%s}%s" % (CH_NS, "Member" if members else "Director"))
                pe = _sub(de, "{%s}Person" % CH_NS)
                _name(pe, d)
                _sub(pe, "{%s}DOB" % CH_NS, d["dob"])
                _verification(pe, "VerificationDetails", d)
    return envelope("ConfirmationStatement", "ConfirmationStatement", company, submission_number, form_builder=form, test=test,
                    contact=contact)


def registered_office_submission(company, address, submission_number, test=True, contact=None):
    """AD01 change of registered office (ChangeRegisteredOfficeAddress-v2-7): ROAddressType plus the statement that the
    new address is an appropriate address (required since 4 March 2024, ECCTA)."""
    for k in ("premise", "post_town", "postcode"):
        if not (address.get(k) or "").strip():
            raise CHError("Registered office: %s is required." % k.replace("_", " "))
    if (address.get("country") or "GB-ENG") not in ("GB-ENG", "GB-WLS", "GB-SCT", "GB-NIR", "GBR", "UNDEF"):
        raise CHError("Registered office country must be GB-ENG, GB-WLS, GB-SCT, GB-NIR, GBR or UNDEF.")

    def form(f):
        e = _sub(f, "{%s}ChangeRegisteredOfficeAddress" % CH_NS)
        _address(e, "Address", address, ro=True)
        _sub(e, "{%s}AcceptAppropriateOfficeAddressStatement" % CH_NS, "true")
    return envelope("ChangeRegisteredOfficeAddress", "ChangeRegisteredOfficeAddress", company, submission_number, form_builder=form,
                    test=test, contact=contact)


NATURE_OF_CONTROL = None


def _natures():
    global NATURE_OF_CONTROL
    if NATURE_OF_CONTROL is None:
        import re
        with open(os.path.join(DATA, "PSCBaseTypes-v1-4.xsd"), encoding="utf-8") as fh:
            s = fh.read()
        i = s.find('name="NatureOfControlsType"')
        j = s.find("</xs:complexType>", i)
        NATURE_OF_CONTROL = tuple(re.findall(r'enumeration value="([^"]+)"', s[i:j]))
    return NATURE_OF_CONTROL


def psc_notification_submission(company, psc, notification_date, submission_number, test=True, contact=None, confirmation_date=None):
    """PSC01 - notify an individual person with significant control (PSCNotification-v1-2).
    psc: {title, forename, other_forenames, surname, dob, nationality, country_of_residence,
          service_address (dict) | service_address_same_as_ro: true, residential_address (dict) | residential_same_as_service: true,
          natures_of_control: [...], personal_code, name_mismatch_reason}
    The personal code is optional in the schema: a new PSC may supply it now or within 14 days (Companies House guidance)."""
    _check_person(psc, "PSC")
    for k in ("nationality", "country_of_residence"):
        if not psc.get(k):
            raise CHError("PSC %s: %s is required." % (psc.get("surname"), k.replace("_", " ")))
    noc = psc.get("natures_of_control") or []
    bad = [x for x in noc if x not in _natures()]
    if not noc or bad:
        raise CHError("PSC natures of control must be one or more of the Companies House codes%s." % (" (unknown: %s)" % ", ".join(bad) if bad else ""))

    def form(f):
        e = _sub(f, "{%s}PSCNotification" % CH_NS)
        ind = _sub(e, "{%s}Individual" % CH_NS)
        _name(ind, psc)
        sa = _sub(ind, "{%s}ServiceAddress" % CH_NS)
        if psc.get("service_address_same_as_ro") or not psc.get("service_address"):
            _sub(sa, "{%s}SameAsRegisteredOffice" % CH_NS, "true")
        else:
            _address(sa, "Address", psc["service_address"])
        _sub(ind, "{%s}DOB" % CH_NS, psc["dob"])
        _sub(ind, "{%s}Nationality" % CH_NS, psc["nationality"])
        _sub(ind, "{%s}CountryOfResidence" % CH_NS, psc["country_of_residence"])
        ra = _sub(ind, "{%s}ResidentialAddress" % CH_NS)
        if psc.get("residential_same_as_service") or not psc.get("residential_address"):
            _sub(ra, "{%s}SameAsServiceAddress" % CH_NS, "true")
        else:
            _address(ra, "Address", psc["residential_address"])
        if psc.get("personal_code"):
            _verification(ind, "VerificationDetails", psc)
        nc = _sub(e, "{%s}NatureOfControls" % CH_NS)
        for x in noc:
            _sub(nc, "{%s}NatureOfControl" % CH_NS, x)
        _sub(e, "{%s}NotificationDate" % CH_NS, notification_date)
        _sub(e, "{%s}ConfirmationDate" % CH_NS, confirmation_date or notification_date)
    return envelope("PSCNotification", "PSCNotification", company, submission_number, form_builder=form, test=test, contact=contact)


def _psc_ident(parent, p):
    _name(parent, p, order=("Title", "Surname", "Forename", "OtherForenames"))
    if p.get("dob"):
        pd = _sub(parent, "{%s}PartialDOB" % CH_NS)
        _sub(pd, "{%s}Month" % CH_NS, int(p["dob"][5:7]))
        _sub(pd, "{%s}Year" % CH_NS, int(p["dob"][:4]))


def psc_cessation_submission(company, psc, cessation_date, submission_number, test=True, contact=None, confirmation_date=None):
    """PSC07 - an individual stops being a PSC (PSCCessation-v1-2). Identified by name and month/year of birth."""
    _check_person(psc, "PSC", need_dob=False)

    def form(f):
        e = _sub(f, "{%s}PSCCessation" % CH_NS)
        _psc_ident(_sub(e, "{%s}Individual" % CH_NS), psc)
        _sub(e, "{%s}CessationDate" % CH_NS, cessation_date)
        _sub(e, "{%s}ConfirmationDate" % CH_NS, confirmation_date or cessation_date)
    return envelope("PSCCessation", "PSCCessation", company, submission_number, form_builder=form, test=test, contact=contact)


def psc_verification_submission(company, psc, submission_number, test=True, contact=None):
    """Provide an existing individual PSC's identity verification details (PSCVerificationStatement-v1-0).
    The FormIdentifier "PSCVerificationStatement" follows the form name; it is not confirmed by a CH example (UNVERIFIED)."""
    _check_person(psc, "PSC", need_dob=False)
    if not psc.get("personal_code"):
        raise CHError("PSC %s: the Companies House personal code is required." % psc.get("surname"))

    def form(f):
        e = _sub(f, "{%s}PSCVerificationStatement" % CH_NS)
        ind = _sub(e, "{%s}Individual" % CH_NS)
        _psc_ident(ind, psc)
        ch_ = _sub(ind, "{%s}Change" % CH_NS)
        _verification(ch_, "VerificationDetails", psc)
    return envelope("PSCVerificationStatement", "PSCVerificationStatement", company, submission_number, form_builder=form, test=test,
                    contact=contact)


def idv_check(review_date, directors=None, pscs=None):
    """Identity-verification readiness for a confirmation statement, per Companies House rules as at 28 Nov 2026:
    - ID verification became a legal requirement on 18 Nov 2025; the 12-month transition for existing directors and PSCs
      ended on 17 Nov 2026, so from 18 Nov 2026 every individual director must be verified before a CS01 is accepted.
    - New directors give their personal code on appointment (AP01) or incorporation.
    - Individual PSCs give their personal code when added to the register or within 14 days.
    - Existing PSCs who are also directors: within 14 days of the company's confirmation statement date (transition rule).
      Existing PSCs who are not directors: within the first 14 days of their birth month (transition rule).
    - Corporate directors/officers, presenters (filers) and LP rules are being introduced later.
    Returns {blockers, warnings, notes}."""
    import datetime as _dt
    out = {"blockers": [], "warnings": [], "notes": []}
    try:
        rd = _dt.date.fromisoformat(review_date)
    except (TypeError, ValueError):
        rd = _dt.date.today()
    for d in directors or []:
        if d.get("corporate"):
            out["notes"].append("Corporate director %s: identity verification for corporate directors is not in force yet." % d.get("surname"))
        elif not d.get("personal_code"):
            out["blockers"].append("Director %s has no Companies House personal code - the confirmation statement will be rejected until they verify (GOV.UK One Login or an ACSP)."
                                   % " ".join(x for x in (d.get("forename"), d.get("surname")) if x))
    for p in pscs or []:
        if p.get("personal_code"):
            continue
        if p.get("is_director"):
            due = rd + _dt.timedelta(days=14)
            out["warnings"].append("PSC %s (also a director): personal code due within 14 days of the confirmation statement date (by %s)." % (p.get("surname"), due.isoformat()))
        elif p.get("dob"):
            m = int(p["dob"][5:7])
            out["warnings"].append("PSC %s: personal code due within the first 14 days of their birth month (month %02d); file the PSC verification statement once they have it." % (p.get("surname"), m))
        else:
            out["warnings"].append("PSC %s: no personal code recorded - file a PSC verification statement once verified." % p.get("surname"))
    out["notes"].append("Rules as published by Companies House at 28 Nov 2026: ID verification mandatory from 18 Nov 2025; transition for existing officers ended 17 Nov 2026.")
    return out


DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "ch")
FORM_XSD = {
    "ConfirmationStatement": "ConfirmationStatement-v1-3.xsd",
    "ConfirmationAndVerificationStatement": "ConfirmationAndVerificationStatement-v1-0.xsd",
    "ChangeRegisteredOfficeAddress": "ChangeRegisteredOfficeAddress-v2-7.xsd",
    "PSCNotification": "PSCNotification-v1-2.xsd",
    "PSCCessation": "PSCCessation-v1-2.xsd",
    "PSCVerificationStatement": "PSCVerificationStatement-v1-0.xsd",
}
_SCHEMAS = {}


def validate(xml_text):
    """Well-formedness plus, with the optional lxml package, XSD validation of the FormSubmission (FormSubmission-v2-11)
    and of the form inside it against its own Companies House schema (FORM_XSD). The GovTalk envelope itself is not schema-checked."""
    errors, notes = [], []
    try:
        root = ET.fromstring(xml_text.encode("utf-8"))
    except ET.ParseError as e:
        return {"ok": False, "errors": ["Not well-formed: %s" % e], "notes": notes}
    fs = root.find("{%s}Body/{%s}FormSubmission" % (GT_NS, CH_HDR_NS))
    if fs is None:
        return {"ok": False, "errors": ["No FormSubmission in the GovTalk Body"], "notes": notes}
    try:
        from lxml import etree as LX
    except ImportError:
        notes.append("Install the optional lxml package to validate against the Companies House XSDs.")
        return {"ok": True, "errors": errors, "notes": notes}

    def schema(name):
        if name not in _SCHEMAS:
            _SCHEMAS[name] = LX.XMLSchema(LX.parse(os.path.join(DATA, "forms", name)))
        return _SCHEMAS[name]
    sch = schema("FormSubmission-v2-11.xsd")
    doc = LX.fromstring(ET.tostring(fs))
    for form_el in doc.findall("{%s}Form" % CH_HDR_NS):  # form content is validated against its own schema below
        for child in list(form_el):
            form_el.remove(child)
    if not sch.validate(doc):
        errors += ["FormSubmission XSD: %s" % e.message for e in sch.error_log][:20]
    else:
        notes.append("FormSubmission validates against FormSubmission-v2-11.xsd")
    form_el = fs.find("{%s}Form" % CH_HDR_NS)
    for child in list(form_el) if form_el is not None else []:
        local = child.tag.split("}")[-1]
        x = FORM_XSD.get(local)
        if not x:
            errors.append("No bundled Companies House schema for form %s" % local)
            continue
        s2 = schema(x)
        if not s2.validate(LX.fromstring(ET.tostring(child))):
            errors += ["%s XSD: %s" % (local, e.message) for e in s2.error_log][:20]
        else:
            notes.append("%s validates against %s" % (local, x))
    return {"ok": not errors, "errors": errors, "notes": notes}


def inject_credentials(xml_text, company_number):
    """Files are generated and approved with placeholders so no credential (or hash of one) is ever written to disk.
    At submission time the presenter ID/auth (MD5, as CHMD5 requires) and the company authentication code are read
    from environment variables and substituted in memory."""
    pid, pauth = os.environ.get("CH_PRESENTER_ID"), os.environ.get("CH_PRESENTER_AUTH")
    if not (pid and pauth):
        raise CHError("CH_PRESENTER_ID / CH_PRESENTER_AUTH are not set.")
    num = normalise_number(company_number)
    auth = os.environ.get("CH_AUTH_CODE_" + num)
    if not auth:
        raise CHError("CH_AUTH_CODE_%s is not set (the company's 6-character Companies House authentication code)." % num)
    out = xml_text.replace(">PRESENTER-ID-MD5<", ">%s<" % _md5(pid)).replace(">PRESENTER-AUTH-MD5<", ">%s<" % _md5(pauth))
    return out.replace(">AUTHCD<", ">%s<" % html_escape(auth))


def html_escape(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def submit(xml_text, transport=None):
    """POST to the XML Gateway. Called ONLY by the server after approvals.require_approved() succeeds."""
    st = status()
    if not st["presenter_present"]:
        raise CHError("CH_PRESENTER_ID / CH_PRESENTER_AUTH are not set. Companies House issues a presenter ID after software-filing tests.")
    if "PRESENTER-ID-MD5" in xml_text or "AUTHCD</" in xml_text:
        raise CHError("The file still contains placeholder credentials; regenerate it after setting the environment variables.")
    if st["environment"] == "test" and "<GatewayTest>1</GatewayTest>" not in xml_text:
        raise CHError("Refusing to send a live (GatewayTest=0) file while CH_ENV is test.")
    r = (transport or UrllibTransport()).request("POST", GATEWAY, {"Content-Type": "text/xml; charset=UTF-8"}, xml_text)
    return {"status": r.status, "response": r.text[:20000]}
