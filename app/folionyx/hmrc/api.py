"""HMRC MTD API clients. Endpoints and versions checked on developer.service.hmrc.gov.uk (see SOURCES.md):

VAT (MTD) API 1.0             Accept: application/vnd.hmrc.1.0+json   scopes read:vat / write:vat
  GET  /organisations/vat/{vrn}/obligations?from&to[&status=O|F]
  POST /organisations/vat/{vrn}/returns
  GET  /organisations/vat/{vrn}/returns/{periodKey}
  GET  /organisations/vat/{vrn}/liabilities?from&to   GET /organisations/vat/{vrn}/payments?from&to
Obligations (MTD) API 3.0     Accept: application/vnd.hmrc.3.0+json   scope read:self-assessment
  GET  /obligations/details/{nino}/income-and-expenditure?typeOfBusiness&businessId&fromDate&toDate&status
Self Employment Business 5.0  Accept: application/vnd.hmrc.5.0+json   scopes read/write:self-assessment
  PUT  /individuals/business/self-employment/{nino}/{businessId}/cumulative/{taxYear}   (tax years from 2025-26)
Test Fraud Prevention Headers 1.0 (sandbox, application-restricted): GET /test/fraud-prevention-headers/validate
  GET /test/fraud-prevention-headers/{api}/validation-feedback?connectionMethod=DESKTOP_APP_DIRECT  (feedback on the last real request per endpoint)
"""
import json
import re
from urllib.parse import urlencode

from . import env
from ..transport import UrllibTransport

VRN_RE = re.compile(r"^\d{9}$")
NINO_RE = re.compile(r"^[A-CEGHJ-PR-TW-Z]{2}\d{6}[A-D]$")


class HmrcError(RuntimeError):
    def __init__(self, status, body):
        self.status, self.body = status, body
        super().__init__("HMRC returned %s: %s" % (status, json.dumps(body)[:400]))


class Client:
    def __init__(self, token_fn, fraud_headers, transport=None, test_scenario=None):
        self.token_fn = token_fn          # callable(scope) -> access token
        self.fraud = fraud_headers or {}
        self.t = transport or UrllibTransport()
        self.base = env()[1]["api"]
        self.scenario = test_scenario if env()[0] == "sandbox" else None

    def _call(self, method, path, scope, version, body=None):
        h = {"Accept": "application/vnd.hmrc.%s+json" % version, "Authorization": "Bearer " + self.token_fn(scope)}
        h.update(self.fraud)
        if body is not None:
            h["Content-Type"] = "application/json"
        if self.scenario:
            h["Gov-Test-Scenario"] = self.scenario
        r = self.t.request(method, self.base + path, h, json.dumps(body) if body is not None and not isinstance(body, (bytes, str)) else body)
        data = r.json() if r.body else {}
        if r.status >= 400:
            raise HmrcError(r.status, data)
        return {"status": r.status, "data": data, "correlation_id": next((v for k, v in r.headers.items() if k.lower() in ("x-correlationid", "x-correlation-id")), None)}

    # --- VAT
    def vat_obligations(self, vrn, date_from, date_to, status=None):
        if not VRN_RE.match(vrn or ""):
            raise ValueError("VRN must be 9 digits")
        q = {"from": date_from, "to": date_to}
        if status in ("O", "F"):
            q["status"] = status
        return self._call("GET", "/organisations/vat/%s/obligations?%s" % (vrn, urlencode(q)), "read:vat", "1.0")

    def vat_submit(self, vrn, body_bytes):
        if not VRN_RE.match(vrn or ""):
            raise ValueError("VRN must be 9 digits")
        return self._call("POST", "/organisations/vat/%s/returns" % vrn, "write:vat", "1.0", body_bytes)

    def vat_view(self, vrn, period_key):
        return self._call("GET", "/organisations/vat/%s/returns/%s" % (vrn, period_key), "read:vat", "1.0")

    def vat_liabilities(self, vrn, date_from, date_to):
        if not VRN_RE.match(vrn or ""):
            raise ValueError("VRN must be 9 digits")
        return self._call("GET", "/organisations/vat/%s/liabilities?%s" % (vrn, urlencode({"from": date_from, "to": date_to})), "read:vat", "1.0")

    def vat_payments(self, vrn, date_from, date_to):
        if not VRN_RE.match(vrn or ""):
            raise ValueError("VRN must be 9 digits")
        return self._call("GET", "/organisations/vat/%s/payments?%s" % (vrn, urlencode({"from": date_from, "to": date_to})), "read:vat", "1.0")

    # --- MTD Income Tax
    def itsa_obligations(self, nino, type_of_business=None, business_id=None, date_from=None, date_to=None, status=None):
        if not NINO_RE.match((nino or "").upper()):
            raise ValueError("Invalid National Insurance number")
        q = {k: v for k, v in (("typeOfBusiness", type_of_business), ("businessId", business_id), ("fromDate", date_from),
                               ("toDate", date_to), ("status", status)) if v}
        return self._call("GET", "/obligations/details/%s/income-and-expenditure%s" % (nino.upper(), ("?" + urlencode(q)) if q else ""),
                          "read:self-assessment", "3.0")

    def itsa_cumulative_update(self, nino, business_id, tax_year, body_bytes):
        if not re.match(r"^\d{4}-\d{2}$", tax_year or ""):
            raise ValueError("Tax year must look like 2026-27")
        return self._call("PUT", "/individuals/business/self-employment/%s/%s/cumulative/%s" % (nino.upper(), business_id, tax_year),
                          "write:self-assessment", "5.0", body_bytes)


def validate_vat_body(b):
    """Local checks matching the VAT API request schema before anything is sent."""
    errs = []
    if not re.match(r"^[A-Z0-9#]{4}$", str(b.get("periodKey", ""))):
        errs.append("periodKey must be 4 characters (from the obligations list)")
    for k in ("vatDueSales", "vatDueAcquisitions", "totalVatDue", "vatReclaimedCurrPeriod"):
        v = b.get(k)
        if not isinstance(v, (int, float)) or abs(v) > 9999999999999.99 or round(v, 2) != v:
            errs.append("%s must be a number with at most 2 decimal places" % k)
    if not isinstance(b.get("netVatDue"), (int, float)) or b["netVatDue"] < 0:
        errs.append("netVatDue must be zero or positive")
    for k in ("totalValueSalesExVAT", "totalValuePurchasesExVAT", "totalValueGoodsSuppliedExVAT", "totalAcquisitionsExVAT"):
        if not isinstance(b.get(k), int):
            errs.append("%s must be whole pounds" % k)
    if abs(round(b.get("vatDueSales", 0) + b.get("vatDueAcquisitions", 0), 2) - b.get("totalVatDue", 0)) > 0.001:
        errs.append("totalVatDue must equal box 1 + box 2")
    if abs(abs(round(b.get("totalVatDue", 0) - b.get("vatReclaimedCurrPeriod", 0), 2)) - b.get("netVatDue", 0)) > 0.001:
        errs.append("netVatDue must equal the difference between box 3 and box 4")
    if b.get("finalised") is not True:
        errs.append("finalised must be true (the user's declaration)")
    return errs


SA_TO_SE = {  # sole-trader chart code -> Self Employment Business API 5.0 field
    "SA-4000": ("periodIncome", "turnover"), "SA-4010": ("periodIncome", "other"),
    "SA-5000": ("periodExpenses", "costOfGoods"), "SA-5100": ("periodExpenses", "paymentsToSubcontractors"),
    "SA-6000": ("periodExpenses", "wagesAndStaffCosts"), "SA-6100": ("periodExpenses", "carVanTravelExpenses"),
    "SA-6200": ("periodExpenses", "premisesRunningCosts"), "SA-6300": ("periodExpenses", "maintenanceCosts"),
    "SA-6400": ("periodExpenses", "adminCosts"), "SA-6500": ("periodExpenses", "advertisingCosts"),
    "SA-6600": ("periodExpenses", "interestOnBankOtherLoans"), "SA-6610": ("periodExpenses", "financeCharges"),
    "SA-6620": ("periodExpenses", "irrecoverableDebts"), "SA-6700": ("periodExpenses", "professionalFees"),
    "SA-6800": ("periodExpenses", "depreciation"), "SA-6900": ("periodExpenses", "otherExpenses"),
}


def itsa_cumulative_body(led, period_start, period_end):
    """Cumulative (tax-year-to-date) income and expenses for one self-employment, from the SA- chart codes."""
    from ..reports import balances
    body = {"periodDates": {"periodStartDate": period_start, "periodEndDate": period_end},
            "periodIncome": {"turnover": 0.0, "other": 0.0}, "periodExpenses": {}}
    unmapped = []
    for r in balances(led, period_end, period_start):
        if not r["bal"] or r["type"] not in ("income", "expense"):
            continue
        m = SA_TO_SE.get(r["code"])
        if not m:
            unmapped.append(r["code"])
            continue
        sec, field = m
        val = -r["bal"] if sec == "periodIncome" else r["bal"]
        body[sec][field] = round(body[sec].get(field, 0) + val / 100.0, 2)
    if not body["periodExpenses"]:
        body["periodExpenses"] = {"otherExpenses": 0.0}
    return body, unmapped
