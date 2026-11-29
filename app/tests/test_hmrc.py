import json
import os
import shutil
import tempfile
import unittest

from helpers import WHO
from folionyx import api, approvals, payroll
from folionyx.hmrc import fraud, oauth, rti
from folionyx.hmrc import api as hapi
from folionyx.ledger import LedgerError
from folionyx.transport import MockTransport

SLUG = "example-vat-client"
VRN = "123456789"


def _read(p):
    with open(p, "rb") as f:
        return f.read()


def _write(p, b):
    with open(p, "wb") as f:
        f.write(b)


class Env:
    def __init__(self, **kw):
        self.kw, self.old = kw, {}

    def __enter__(self):
        for k, v in self.kw.items():
            self.old[k] = os.environ.get(k)
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def __exit__(self, *a):
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


class HmrcFlowTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="folionyx-hmrc-")
        self.archive = os.path.join(self.root, "archive")
        os.makedirs(os.path.join(self.archive, SLUG))
        os.makedirs(os.path.join(self.root, "app", "data"))
        with open(os.path.join(self.archive, SLUG, "CLIENT.json"), "w") as f:
            json.dump({"name": "EXAMPLE VAT Client Ltd"}, f)
        self.post("init", {"coa": "frs102", "fy_start": "2026-04-01",
                           "company": {"company_name": "EXAMPLE VAT Client Ltd", "vrn": VRN, "nino": "AA123456A", "itsa_business_id": "XAIS12345678901",
                                       "paye_ref": "123/AB45678", "accounts_office_ref": "123PA00045678"}})
        self.mock = MockTransport({
            ("GET", "/organisations/vat/%s/obligations" % VRN): (200, {"obligations": [{"periodKey": "26A1", "start": "2026-04-01", "end": "2026-06-30", "status": "O"}]}),
            ("POST", "/organisations/vat/%s/returns" % VRN): (201, {"processingDate": "2026-07-01T10:00:00Z", "formBundleNumber": "EX-123456789012"}),
            ("GET", "/organisations/vat/%s/returns/26A1" % VRN): (200, {"periodKey": "26A1", "netVatDue": 200.0}),
            ("PUT", "/cumulative/2026-27"): (204, ""),
            ("POST", "test-transaction-engine"): (200, "<GovTalkMessage>EXAMPLE ack</GovTalkMessage>"),
        })
        api.TRANSPORT = self.mock
        oauth.clear()

    def tearDown(self):
        api.TRANSPORT = None
        oauth.clear()
        shutil.rmtree(self.root, ignore_errors=True)

    def post(self, sub, d):
        d = dict(d, confirm=True)
        d.setdefault("who", WHO)
        return api.post(self.archive, "/api/c/%s/%s" % (SLUG, sub), d, 8765)

    def _prepare_vat(self):
        from folionyx.ledger import Ledger
        led = Ledger(os.path.join(self.archive, SLUG))
        try:
            cust = led.add_contact("EXAMPLE Customer Ltd", "customer", WHO)
            led.create_invoice("sales", cust, "EX-1", "2026-05-01", "2026-05-31",
                               [{"description": "EXAMPLE", "account": "4000", "net": "1000", "vat_code": "S"}], "04-sales-invoices/ex.md", WHO)
        finally:
            led.close()
        st, out = self.post("hmrc/vat/prepare", {"from": "2026-04-01", "to": "2026-06-30", "period_key": "26A1"})
        self.assertEqual(st, 201, out)
        return out

    def test_not_signed_in(self):
        with self.assertRaises(api.ApiError) as e:
            self.post("hmrc/vat/obligations", {"from": "2026-04-01", "to": "2026-06-30"})
        self.assertEqual(e.exception.code if hasattr(e.exception, "code") else 401, 401)

    def test_vat_obligations_submit_view_with_approval_gate(self):
        oauth.set_token_for_tests(SLUG, "read:vat", "EXAMPLE-TOKEN")
        oauth.set_token_for_tests(SLUG, "write:vat", "EXAMPLE-TOKEN")
        st, ob = self.post("hmrc/vat/obligations", {"from": "2026-04-01", "to": "2026-06-30", "client_info": {"screen": {"width": 1440, "height": 900}, "window": {"width": 1200, "height": 800}}})
        self.assertEqual(ob["data"]["obligations"][0]["periodKey"], "26A1")
        call = self.mock.calls[-1]
        self.assertEqual(call["headers"]["Accept"], "application/vnd.hmrc.1.0+json")
        self.assertEqual(call["headers"]["Gov-Client-Connection-Method"], "DESKTOP_APP_DIRECT")
        self.assertTrue(call["url"].startswith("https://test-api.service.hmrc.gov.uk"))

        prep = self._prepare_vat()
        ref = prep["approval"]["approval_ref"]
        self.assertEqual(prep["body"]["periodKey"], "26A1")
        n_calls = len(self.mock.calls)
        # 1. pending -> refused, nothing sent
        with self.assertRaises(LedgerError):
            self.post("hmrc/vat/submit", {"ref": ref})
        self.assertEqual(len(self.mock.calls), n_calls)
        # 2. bot / system approvers are refused
        for bad in ("TaxBot", "system", ""):
            with self.assertRaises(LedgerError):
                self.post("approvals/decide", {"ref": ref, "decision": "approved", "approver_name": bad, "approver_role": "Director"})
        # 3. tampered payload after approval -> refused
        self.post("approvals/decide", {"ref": ref, "decision": "approved", "approver_name": "EXAMPLE Director", "approver_role": "Director"})
        from folionyx.ledger import Ledger
        led = Ledger(os.path.join(self.archive, SLUG))
        r = approvals.get(led, ref)
        led.close()
        p = os.path.join(self.archive, SLUG, r["payload_path"])
        good = _read(p)
        bad = good.replace(b'"netVatDue":200.0', b'"netVatDue":1.0')
        self.assertNotEqual(good, bad)
        _write(p, bad)
        with self.assertRaises(LedgerError):
            self.post("hmrc/vat/submit", {"ref": ref})
        self.assertEqual(len(self.mock.calls), n_calls)
        _write(p, good)
        # 4. approved -> sent exactly the approved bytes
        st, res = self.post("hmrc/vat/submit", {"ref": ref})
        self.assertEqual(st, 200, res)
        sent = self.mock.calls[-1]
        self.assertEqual(sent["method"], "POST")
        self.assertEqual(approvals.sha256(sent["body"]), r["payload_sha256"])
        self.assertEqual(res["data"]["formBundleNumber"], "EX-123456789012")
        # 5. single use
        with self.assertRaises(LedgerError):
            self.post("hmrc/vat/submit", {"ref": ref})
        log = _read(os.path.join(self.archive, SLUG, "approval-log.csv")).decode("utf-8")
        self.assertIn("EXAMPLE Director", log)
        self.assertIn("EX-123456789012", log)
        st, v = self.post("hmrc/vat/view", {"period_key": "26A1"})
        self.assertEqual(v["data"]["periodKey"], "26A1")

    def test_hmrc_rejection_leaves_approval_unused(self):
        oauth.set_token_for_tests(SLUG, "write:vat", "EXAMPLE-TOKEN")
        self.mock.routes[("POST", "/organisations/vat/%s/returns" % VRN)] = (403, {"code": "DUPLICATE_SUBMISSION"})
        ref = self._prepare_vat()["approval"]["approval_ref"]
        self.post("approvals/decide", {"ref": ref, "decision": "approved", "approver_name": "EXAMPLE Director", "approver_role": "Director"})
        st, res = self.post("hmrc/vat/submit", {"ref": ref})
        self.assertEqual(st, 502)
        self.assertEqual(res["hmrc"]["code"], "DUPLICATE_SUBMISSION")
        from folionyx.ledger import Ledger
        led = Ledger(os.path.join(self.archive, SLUG))
        self.assertIsNone(approvals.get(led, ref)["executed_at"])
        led.close()

    def test_itsa_cumulative(self):
        oauth.set_token_for_tests(SLUG, "write:self-assessment", "EXAMPLE-TOKEN")
        st, out = self.post("hmrc/itsa/prepare", {"from": "2026-04-06", "to": "2026-07-05", "tax_year": "2026-27"})
        self.assertEqual(st, 201)
        self.assertEqual(out["body"]["periodDates"]["periodEndDate"], "2026-07-05")
        ref = out["approval"]["approval_ref"]
        with self.assertRaises(LedgerError):
            self.post("hmrc/itsa/submit", {"ref": ref, "tax_year": "2026-27"})
        self.post("approvals/decide", {"ref": ref, "decision": "approved", "approver_name": "EXAMPLE Sole Trader", "approver_role": "Client"})
        st, res = self.post("hmrc/itsa/submit", {"ref": ref, "tax_year": "2026-27"})
        self.assertEqual(st, 200, res)
        call = self.mock.calls[-1]
        self.assertEqual(call["method"], "PUT")
        self.assertIn("/individuals/business/self-employment/AA123456A/XAIS12345678901/cumulative/2026-27", call["url"])
        self.assertEqual(call["headers"]["Accept"], "application/vnd.hmrc.5.0+json")

    def test_rti_fps_eps_validate_and_gate(self):
        from folionyx.ledger import Ledger
        led = Ledger(os.path.join(self.archive, SLUG))
        try:
            eid = payroll.add_employee(led, {"payroll_id": "EX1", "forename": "EXAMPLE", "surname": "Employee", "dob": "1990-01-01",
                                             "gender": "F", "address": "1 EXAMPLE Street", "postcode": "AB1 2CD", "start_date": "2026-04-01",
                                             "tax_code": "1257L", "ni_letter": "A", "source_document": "06-payroll/starter.md"}, WHO)
            rid = payroll.run_payroll(led, 1, "2026-04-30", {eid: {"gross": "3000", "hours": 160}}, WHO, "06-payroll/p1.md")
        finally:
            led.close()
        st, fps = self.post("rti/fps", {"run_id": rid, "request_approval": True})
        self.assertTrue(fps["validation"]["ok"], fps["validation"])
        x = fps["xml"]
        self.assertIn("SUPPLIED-AT-SUBMISSION", x)
        self.assertIn("<GatewayTest>1</GatewayTest>", x)
        self.assertIn('<IRmark Type="generic">', x)
        mark = x.split('<IRmark Type="generic">')[1].split("<")[0]
        self.assertEqual(mark, rti.irmark_of(x, rti.FPS_NS))
        st, eps = self.post("rti/eps", {"tax_month": 2, "no_payment": ["2026-05-06", "2026-06-05"]})
        self.assertTrue(eps["validation"]["ok"], eps["validation"])
        ref = fps["approval"]["approval_ref"]
        self.post("approvals/decide", {"ref": ref, "decision": "approved", "approver_name": "EXAMPLE Director", "approver_role": "Director"})
        with Env(HMRC_RTI_SENDER_ID=None, HMRC_RTI_PASSWORD=None, HMRC_VENDOR_ID=None):
            with self.assertRaises(api.ApiError):
                self.post("rti/submit", {"ref": ref})
        self.assertFalse(any("transaction-engine" in c["url"] for c in self.mock.calls))
        with Env(HMRC_RTI_SENDER_ID="EXAMPLE-SENDER", HMRC_RTI_PASSWORD="EXAMPLE-PW", HMRC_VENDOR_ID="9999"):
            st, res = self.post("rti/submit", {"ref": ref})
        self.assertEqual(st, 200)
        sent = self.mock.calls[-1]
        self.assertIn("test-transaction-engine", sent["url"])
        self.assertIn("<SenderID>EXAMPLE-SENDER</SenderID>", sent["body"])
        # credentials never written to disk
        for dp, _, fs in os.walk(self.archive):
            for fn in fs:
                with open(os.path.join(dp, fn), "rb") as f:
                    self.assertNotIn(b"EXAMPLE-PW", f.read(), fn)


class FraudOauthTests(unittest.TestCase):
    def test_fraud_headers_complete(self):
        d = tempfile.mkdtemp()
        try:
            h = fraud.build(d, "EXAMPLE User", {"width": 1440, "height": 900, "scaling_factor": 2, "colour_depth": 24}, {"width": 1200, "height": 800})
            for k in fraud.REQUIRED:
                self.assertIn(k, h)
            self.assertEqual(h["Gov-Client-Device-ID"], fraud.build(d, "x")["Gov-Client-Device-ID"])   # stable per install
            self.assertNotIn("screen size not supplied by the browser", fraud.problems(h))
        finally:
            shutil.rmtree(d)

    def test_oauth_requires_env_and_production_lock(self):
        with Env(HMRC_CLIENT_ID=None, HMRC_CLIENT_SECRET=None):
            with self.assertRaises(oauth.NotAuthorised):
                oauth.authorize_url("x", "read:vat", "http://localhost:8765/oauth/hmrc/callback")
        with Env(HMRC_CLIENT_ID="EXAMPLE-ID", HMRC_CLIENT_SECRET="EXAMPLE-SECRET", HMRC_ENV="production", HMRC_ALLOW_PRODUCTION=None):
            url = oauth.authorize_url("x", "read:vat", "http://localhost:8765/oauth/hmrc/callback")[0]
            self.assertIn("test-www.tax.service.gov.uk", url)
            self.assertIn("code_challenge_method=S256", url)
            self.assertNotIn("EXAMPLE-SECRET", url)
        oauth.clear()

    def test_vat_body_validation(self):
        good = {"periodKey": "26A1", "vatDueSales": 200.0, "vatDueAcquisitions": 0.0, "totalVatDue": 200.0, "vatReclaimedCurrPeriod": 50.0,
                "netVatDue": 150.0, "totalValueSalesExVAT": 1000, "totalValuePurchasesExVAT": 250, "totalValueGoodsSuppliedExVAT": 0,
                "totalAcquisitionsExVAT": 0, "finalised": True}
        self.assertEqual(hapi.validate_vat_body(good), [])
        self.assertTrue(hapi.validate_vat_body(dict(good, netVatDue=10.0)))
        self.assertTrue(hapi.validate_vat_body(dict(good, finalised=False)))
        self.assertTrue(hapi.validate_vat_body(dict(good, totalValueSalesExVAT=1000.5)))


if __name__ == "__main__":
    unittest.main()
