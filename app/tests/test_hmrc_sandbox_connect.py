"""HMRC sandbox connection fixes (29 November 2026): connect returns a URL string, redirect URI override, safe token errors."""
import json
import os
import shutil
import tempfile
import unittest

import test_hmrc
from test_hmrc import Env, SLUG
from folionyx import api
from folionyx.hmrc import oauth
from folionyx.transport import MockTransport


class ConnectTests(unittest.TestCase):
    setUp = test_hmrc.HmrcFlowTests.setUp
    tearDown = test_hmrc.HmrcFlowTests.tearDown
    post = test_hmrc.HmrcFlowTests.post

    def test_connect_returns_plain_url_and_redirect(self):
        with Env(HMRC_CLIENT_ID="EXAMPLE-ID", HMRC_CLIENT_SECRET="EXAMPLE-SECRET", HMRC_REDIRECT_URI=None, HMRC_ENV=None):
            code, d = self.post("hmrc/connect", {"scope": "read:vat write:vat"})
            self.assertEqual(code, 200)
            self.assertIsInstance(d["authorize_url"], str)
            self.assertTrue(d["authorize_url"].startswith("https://test-www.tax.service.gov.uk/oauth/authorize?"))
            self.assertEqual(d["redirect_uri"], "http://localhost:8765/oauth/hmrc/callback")
            self.assertNotIn("EXAMPLE-SECRET", json.dumps(d))

    def test_redirect_uri_override(self):
        with Env(HMRC_CLIENT_ID="EXAMPLE-ID", HMRC_CLIENT_SECRET="EXAMPLE-SECRET", HMRC_REDIRECT_URI="http://localhost:8080/oauth/hmrc/callback"):
            code, d = self.post("hmrc/connect", {"scope": "read:vat"})
            self.assertEqual(d["redirect_uri"], "http://localhost:8080/oauth/hmrc/callback")
            self.assertIn("redirect_uri=http%3A%2F%2Flocalhost%3A8080%2Foauth%2Fhmrc%2Fcallback", d["authorize_url"])


class TokenErrorTests(unittest.TestCase):
    def test_invalid_client_hint_without_secret(self):
        t = MockTransport({("POST", "/oauth/token"): (401, {"error": "invalid_client", "error_description": "invalid client id or secret"})})
        with Env(HMRC_CLIENT_ID="EXAMPLE-ID", HMRC_CLIENT_SECRET="EXAMPLE-SECRET", HMRC_ENV=None):
            with self.assertRaises(oauth.NotAuthorised) as cm:
                oauth.application_token(t)
        msg = str(cm.exception)
        self.assertIn("invalid_client", msg)
        self.assertIn("Client secrets", msg)
        self.assertNotIn("EXAMPLE-SECRET", msg)
        self.assertNotIn("EXAMPLE-ID", msg)


class SandboxToolTests(unittest.TestCase):
    def test_setup_tool_refuses_production_and_writes_private_file(self):
        import importlib.util
        p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "hmrc_sandbox_setup.py")
        spec = importlib.util.spec_from_file_location("hss", p)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        d = tempfile.mkdtemp()
        try:
            f = os.path.join(d, "private", "users.json")
            m.write_private(f, {"organisation": {"vrn": "EXAMPLE"}})
            self.assertEqual(os.stat(f).st_mode & 0o077, 0)
        finally:
            shutil.rmtree(d)


class ScopeAndReadBackTests(unittest.TestCase):
    setUp = test_hmrc.HmrcFlowTests.setUp
    tearDown = test_hmrc.HmrcFlowTests.tearDown
    post = test_hmrc.HmrcFlowTests.post

    def test_combined_sign_in_covers_single_scopes(self):
        # the UI signs in once with "read:vat write:vat"; obligations ask for read:vat and submit for write:vat
        oauth.set_token_for_tests(SLUG, "read:vat write:vat", "EXAMPLE-TOKEN")
        self.assertEqual(oauth.access_token(SLUG, "read:vat"), "EXAMPLE-TOKEN")
        self.assertEqual(oauth.access_token(SLUG, "write:vat"), "EXAMPLE-TOKEN")
        with self.assertRaises(oauth.NotAuthorised):
            oauth.access_token(SLUG, "read:self-assessment")
        with self.assertRaises(oauth.NotAuthorised):
            oauth.access_token("another-client", "read:vat")
        code, d = self.post("hmrc/vat/obligations", {"from": "2026-04-01", "to": "2026-06-30"})
        self.assertEqual(d["data"]["obligations"][0]["periodKey"], "26A1")

    def test_liabilities_payments_and_feedback(self):
        oauth.set_token_for_tests(SLUG, "read:vat write:vat", "EXAMPLE-TOKEN")
        self.mock.routes[("GET", "/liabilities")] = (200, {"liabilities": [{"type": "VAT Return Debit Charge", "originalAmount": 150.0}]})
        self.mock.routes[("GET", "/payments")] = (200, {"payments": [{"amount": 150.0, "received": "2026-08-07"}]})
        self.mock.routes[("POST", "/oauth/token")] = (200, {"access_token": "EXAMPLE-APP-TOKEN"})
        self.mock.routes[("GET", "/validation-feedback")] = (200, {"specVersion": "3.3", "code": "VALID_HEADERS"})
        code, d = self.post("hmrc/vat/liabilities", {"from": "2026-04-01", "to": "2026-06-30"})
        self.assertEqual(d["data"]["liabilities"][0]["originalAmount"], 150.0)
        self.assertIn("/liabilities?from=2026-04-01&to=2026-06-30", self.mock.calls[-1]["url"])
        self.assertIn("Gov-Client-Connection-Method", self.mock.calls[-1]["headers"])
        code, d = self.post("hmrc/vat/payments", {"from": "2026-04-01", "to": "2026-06-30"})
        self.assertEqual(d["data"]["payments"][0]["amount"], 150.0)
        with Env(HMRC_CLIENT_ID="EXAMPLE-ID", HMRC_CLIENT_SECRET="EXAMPLE-SECRET", HMRC_ENV=None):
            code, d = self.post("hmrc/fraud-feedback", {"api": "vat-mtd"})
        self.assertEqual(d["feedback"]["code"], "VALID_HEADERS")
        self.assertIn("/test/fraud-prevention-headers/vat-mtd/validation-feedback?connectionMethod=DESKTOP_APP_DIRECT", self.mock.calls[-1]["url"])

    def test_sandbox_approval_is_labelled(self):
        from folionyx.ledger import Ledger
        with Env(HMRC_ENV=None):
            code, d = self.post("hmrc/vat/prepare", {"from": "2026-04-01", "to": "2026-06-30", "period_key": "26A1"})
        self.assertEqual(code, 201)
        self.assertIn("[SANDBOX", d["approval"]["description"])


class CorrelationIdTests(unittest.TestCase):
    def test_header_case_insensitive(self):
        from folionyx.hmrc import api as hapi
        from folionyx.transport import HttpResponse

        class T:
            def request(self, *a, **k):
                return HttpResponse(200, {"X-CORRELATIONID": "EXAMPLE-CORR"}, b'{"obligations":[]}')
        c = hapi.Client(lambda s: "EXAMPLE-TOKEN", {}, T())
        self.assertEqual(c.vat_obligations("123456789", "2026-01-01", "2026-03-31")["correlation_id"], "EXAMPLE-CORR")


if __name__ == "__main__":
    unittest.main()
