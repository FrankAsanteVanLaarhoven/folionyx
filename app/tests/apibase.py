"""Shared set-up for API flow tests: a temporary archive with one EXAMPLE client and a MockTransport."""
import json
import os
import shutil
import tempfile
import unittest

from helpers import WHO
from folionyx import api
from folionyx.hmrc import oauth
from folionyx.transport import MockTransport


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


class ApiCase(unittest.TestCase):
    SLUG = "example-client"
    FY = "2025-04-01"
    COMPANY = {"company_name": "EXAMPLE Filing Ltd", "company_number": "00000001", "utr": "1234567890", "paye_ref": "123/AB45678",
               "accounts_office_ref": "123PA00045678", "principal_activity": "EXAMPLE consultancy", "directors": "EXAMPLE Director"}
    ROUTES = {}

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="folionyx-api-")
        self.archive = os.path.join(self.root, "archive")
        os.makedirs(os.path.join(self.archive, self.SLUG))
        os.makedirs(os.path.join(self.root, "app", "data"))
        with open(os.path.join(self.archive, self.SLUG, "CLIENT.json"), "w") as f:
            json.dump({"name": self.COMPANY["company_name"]}, f)
        self.post("init", {"coa": "frs102", "fy_start": self.FY, "company": self.COMPANY})
        routes = {("POST", "test-transaction-engine"): (200, "<GovTalkMessage>EXAMPLE ack</GovTalkMessage>"),
                  ("POST", "xmlgw.companieshouse.gov.uk"): (200, "<GovTalkMessage>EXAMPLE CH ack</GovTalkMessage>")}
        routes.update(self.ROUTES)
        self.mock = MockTransport(routes)
        api.TRANSPORT = self.mock
        oauth.clear()

    def tearDown(self):
        api.TRANSPORT = None
        oauth.clear()
        shutil.rmtree(self.root, ignore_errors=True)

    def post(self, sub, d):
        d = dict(d, confirm=True)
        d.setdefault("who", WHO)
        return api.post(self.archive, "/api/c/%s/%s" % (self.SLUG, sub), d, 8765)

    def get(self, sub, q=None):
        return api.get(self.archive, "/api/c/%s/%s" % (self.SLUG, sub), q or {}, 8765)

    def ledger(self):
        from folionyx.ledger import Ledger
        return Ledger(os.path.join(self.archive, self.SLUG))

    def approve(self, ref, name="EXAMPLE Director", role="Director"):
        return self.post("approvals/decide", {"ref": ref, "decision": "approved", "approver_name": name, "approver_role": role,
                                              "method": "Folionyx UI"})

    def assert_no_secret_on_disk(self, secret):
        for dp, _, fs in os.walk(self.archive):
            for fn in fs:
                with open(os.path.join(dp, fn), "rb") as f:
                    self.assertNotIn(secret.encode(), f.read(), fn)
