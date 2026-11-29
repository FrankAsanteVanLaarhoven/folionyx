import base64
import json
import os
import shutil
import tempfile
import unittest

from helpers import WHO
from folionyx import api
from folionyx import companies_house as ch
from folionyx.ledger import Ledger, LedgerError
from folionyx.transport import MockTransport
from test_hmrc import Env, _read

SLUG = "example-ch-client"
NUM = "00000001"
CLEAR = dict(CH_PRESENTER_ID=None, CH_PRESENTER_AUTH=None, CH_AUTH_CODE_00000001=None, CH_API_KEY=None, CH_ENV=None, CH_ALLOW_LIVE=None)


class CompaniesHouseTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="folionyx-ch-")
        self.archive = os.path.join(self.root, "archive")
        os.makedirs(os.path.join(self.archive, SLUG))
        with open(os.path.join(self.archive, SLUG, "CLIENT.json"), "w") as f:
            json.dump({"name": "EXAMPLE CH Client Ltd"}, f)
        self.post("init", {"coa": "frs105", "fy_start": "2026-01-01",
                           "company": {"company_name": "EXAMPLE CH Client Ltd", "company_number": NUM, "directors": "EXAMPLE Director",
                                       "principal_activity": "EXAMPLE consultancy"}})
        led = Ledger(os.path.join(self.archive, SLUG))
        try:
            cust = led.add_contact("EXAMPLE Customer Ltd", "customer", WHO)
            led.create_invoice("sales", cust, "EX-1", "2026-03-01", "2026-03-31",
                               [{"description": "EXAMPLE", "account": "4000", "net": "5000", "vat_code": "O"}], "04-sales-invoices/ex.md", WHO)
        finally:
            led.close()
        self.mock = MockTransport({
            ("GET", "/company/%s/filing-history" % NUM): (200, {"items": [{"type": "AA", "date": "2025-09-01"}]}),
            ("GET", "/company/%s" % NUM): (200, {"company_name": "EXAMPLE CH CLIENT LTD", "company_status": "active"}),
            ("POST", "xmlgw.companieshouse.gov.uk"): (200, "<GovTalkMessage><Qualifier>acknowledgement</Qualifier></GovTalkMessage>"),
        })
        api.TRANSPORT = self.mock

    def tearDown(self):
        api.TRANSPORT = None
        shutil.rmtree(self.root, ignore_errors=True)

    def post(self, sub, d):
        d = dict(d, confirm=True)
        d.setdefault("who", WHO)
        return api.post(self.archive, "/api/c/%s/%s" % (SLUG, sub), d, 8765)

    def test_lookup_needs_key_and_uses_basic_auth(self):
        with Env(**CLEAR):
            with self.assertRaises(api.ApiError):
                self.post("ch/lookup", {})
        with Env(**dict(CLEAR, CH_API_KEY="EXAMPLE-KEY")):
            st, out = self.post("ch/lookup", {"number": "1"})
        self.assertEqual(out["profile"]["company_status"], "active")
        self.assertEqual(out["filing_history"]["items"][0]["type"], "AA")
        h = self.mock.calls[0]["headers"]["Authorization"]
        self.assertEqual(base64.b64decode(h.split()[1]).decode(), "EXAMPLE-KEY:")
        self.assertEqual(ch.normalise_number("sc 123456"), "SC123456")
        with self.assertRaises(ch.CHError):
            ch.normalise_number("123456789")

    def test_cs01_validates_and_placeholders(self):
        with Env(**CLEAR):
            st, out = self.post("ch/cs01", {"review_date": "2026-11-01"})
        self.assertTrue(out["validation"]["ok"], out["validation"])
        self.assertTrue(any("ConfirmationStatement-v1-3" in n for n in out["validation"]["notes"]))
        x = out["xml"]
        for ph in ("PRESENTER-ID-MD5", "PRESENTER-AUTH-MD5", ">AUTHCD<", "<GatewayTest>1</GatewayTest>"):
            self.assertIn(ph, x)
        with Env(**dict(CLEAR, CH_PRESENTER_ID="EXAMPLE-PID", CH_PRESENTER_AUTH="EXAMPLE-PAUTH", CH_AUTH_CODE_00000001="EX1234")):
            y = ch.inject_credentials(x, NUM)
        self.assertNotIn("PRESENTER-ID-MD5", y)
        self.assertIn(ch._md5("EXAMPLE-PID"), y)
        self.assertIn(">EX1234<", y)
        self.assertNotIn("EXAMPLE-PAUTH", y)   # only the MD5 is sent
        with Env(**CLEAR):
            with self.assertRaises(ch.CHError):
                ch.inject_credentials(x, NUM)

    def test_accounts_package_and_gated_submit(self):
        with Env(**CLEAR):
            st, out = self.post("ch/accounts", {"from": "2026-01-01", "to": "2026-12-31", "approval_date": "2027-02-01",
                                                "include_pl": "0", "request_approval": True})
        self.assertEqual(st, 200, out.get("error"))
        self.assertTrue(out["validation"]["ok"], out["validation"])
        self.assertTrue(out["ixbrl_validation"]["ok"], out["ixbrl_validation"])
        self.assertIn("accounts.html</ns1:Filename>", out["xml"])
        doc = base64.b64decode(out["xml"].split("Data>")[1].split("<")[0]).decode("utf-8")
        self.assertIn("ix:header", doc)
        self.assertNotIn("Corporation tax computation", doc)   # HMRC-only note never goes to the public register
        ref = out["approval"]["approval_ref"]
        with self.assertRaises(LedgerError):                    # not yet approved
            self.post("ch/submit", {"ref": ref})
        self.post("approvals/decide", {"ref": ref, "decision": "approved", "approver_name": "EXAMPLE Director", "approver_role": "Director"})
        with Env(**CLEAR):
            with self.assertRaises(api.ApiError):               # approved, but no presenter credentials in the environment
                self.post("ch/submit", {"ref": ref})
        self.assertEqual([c for c in self.mock.calls if c["method"] == "POST"], [])
        creds = dict(CLEAR, CH_PRESENTER_ID="EXAMPLE-PID", CH_PRESENTER_AUTH="EXAMPLE-PAUTH", CH_AUTH_CODE_00000001="EX1234")
        with Env(**creds):
            st, res = self.post("ch/submit", {"ref": ref})
        self.assertEqual(st, 200)
        sent = self.mock.calls[-1]["body"]
        self.assertIn(ch._md5("EXAMPLE-PID"), sent)
        with Env(**creds):
            with self.assertRaises(LedgerError):                # single use
                self.post("ch/submit", {"ref": ref})
        for dp, _, fs in os.walk(self.archive):                 # no credential or its hash stored
            for fn in fs:
                b = _read(os.path.join(dp, fn))
                self.assertNotIn(b"EX1234", b, fn)
                self.assertNotIn(ch._md5("EXAMPLE-PID").encode(), b, fn)

    def test_live_lock(self):
        with Env(**dict(CLEAR, CH_ENV="live")):
            self.assertEqual(ch.status()["environment"], "test")
        with Env(**dict(CLEAR, CH_ENV="live", CH_ALLOW_LIVE="1")):
            self.assertEqual(ch.status()["environment"], "live")
        with Env(**dict(CLEAR, CH_PRESENTER_ID="a", CH_PRESENTER_AUTH="b")):
            with self.assertRaises(ch.CHError):
                ch.submit("<x><GatewayTest>0</GatewayTest></x>", self.mock)


if __name__ == "__main__":
    unittest.main()
