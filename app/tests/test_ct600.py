import os
import re
import shutil
import tempfile
import unittest
from decimal import Decimal

from helpers import Books, WHO, fixture
from apibase import ApiCase, Env
from folionyx import api, ct, ixbrl
from folionyx.hmrc import ct600, rti

INFO = {"company_name": "EXAMPLE Test Ltd", "company_number": "00000001", "utr": "1234567890", "declarant_name": "EXAMPLE Director",
        "declarant_status": "Director", "trade": "EXAMPLE consultancy"}
ACC = {"directors": ["EXAMPLE Director"], "signing_director": "EXAMPLE Director", "approval_date": "2026-09-01",
       "average_employees": 1, "principal_activity": "EXAMPLE consultancy", "include_pl": True}


def _books(sales, fy="2025-04-01", depreciation=0):
    b = Books(coa="frs102", fy=fy)
    c = b.led.add_contact("EXAMPLE Customer", "customer", WHO)
    b.led.create_invoice("sales", c, "EX-1", fy[:4] + "-05-01", fy[:4] + "-05-01",
                         [{"description": "EXAMPLE", "account": "4000", "net": str(sales), "vat_code": "O"}], "x.md", WHO)
    if depreciation:
        b.led.post_journal(fy[:4] + "-12-31", "EXAMPLE depreciation", [{"account": "7010", "debit": str(depreciation)},
                                                                       {"account": "0031", "credit": str(depreciation)}], "x.md", WHO)
    return b


def _c(profit, associates=0, start="2025-04-01", end="2026-03-31", ca=0):
    """A synthetic ct.compute() result (pounds)."""
    return {"period_start": start, "period_end": end, "turnover": profit, "profit_before_tax": profit, "addbacks": [], "capital_allowances": ca,
            "adjusted_trading_profit": profit - ca, "losses_used": 0, "taxable_total_profits": profit - ca, "augmented_profits": profit - ca,
            "associates": associates}


class IRmarkSamples(unittest.TestCase):
    def test_irmark_matches_hmrc_published_samples(self):
        for name in ("cis300-valid-irmark.xml", "verification-valid-irmark.xml"):
            x = fixture("cis/" + name)
            expected = re.search(r"<IRmark Type=\"generic\">([^<]+)</IRmark>", x).group(1)
            self.assertEqual(rti.irmark_of(x), expected, name)


class Figures(unittest.TestCase):
    def test_rates_and_marginal_relief(self):
        f = ct600.figures(_c(40000))
        self.assertEqual(f["financial_years"][0]["rate"], Decimal("0.19"))
        self.assertEqual(f["tax_payable"], Decimal("7600.00"))
        f = ct600.figures(_c(115000))   # 25% less 3/200 x (250,000 - 115,000)
        self.assertEqual((f["corporation_tax"], f["marginal_relief"], f["net_ct_chargeable"]), (Decimal("28750.00"), Decimal("2025.00"), Decimal("26725.00")))
        self.assertTrue(f["small_or_marginal"])
        f = ct600.figures(_c(300000))
        self.assertEqual(f["tax_payable"], Decimal("75000.00"))
        self.assertFalse(f["small_or_marginal"])
        f = ct600.figures(_c(60000, associates=1))   # limits halved: 25,000 / 125,000
        self.assertEqual(f["marginal_relief"], Decimal("975.00"))
        self.assertEqual(f["tax_payable"], Decimal("14025.00"))

    def test_fy2026_fy2027_split_and_unknown_year(self):
        f = ct600.figures(_c(36500, start="2026-10-01", end="2027-09-30"))
        self.assertEqual([x["fy"] for x in f["financial_years"]], [2026, 2027])
        self.assertEqual(sum(x["profit"] for x in f["financial_years"]), 36500)
        self.assertEqual(f["tax_payable"], Decimal("6935.00"))
        with self.assertRaises(ct600.CT600Error):
            ct600.figures(_c(1000, start="2029-04-01", end="2030-03-31"))
        self.assertIn(2027, ct.RATES)


class Documents(unittest.TestCase):
    def setUp(self):
        self.b = _books(120000, depreciation=2000)

    def tearDown(self):
        self.b.close()

    def _docs(self, **kw):
        c = ct.compute(self.b.led, "2025-04-01", "2026-03-31", 5000, kw.get("associates", 0))
        comp = ct600.comp_ixbrl(c, INFO)
        acc = ixbrl.generate(self.b.led, "2025-04-01", "2026-03-31", ACC)
        return c, comp, acc

    def test_computation_tags_and_rules(self):
        c, comp, _ = self._docs()
        v = ct600.comp_validate(comp, "1234567890", "2026-03-31")
        self.assertTrue(v["ok"], v["errors"])
        for t in ("ct-comp:ProfitLossPerAccounts", "ct-comp:AdjustmentsDepreciation", "ct-comp:TotalCapitalAllowances", "ct-comp:TaxReference",
                  "ct-comp:FY1AmountOfProfitChargeableAtFirstRate", "ct-comp:MarginalRateReliefForRingFenceTradesPayable", "BusinessNameDimension"):
            self.assertIn(t, comp)
        self.assertFalse(ct600.comp_validate(comp, "9999999999", "2026-03-31")["ok"])        # rule 1607 UTR
        self.assertFalse(ct600.comp_validate(comp, "1234567890", "2026-02-28")["ok"])        # rule 1607 period end
        bad = comp.replace('name="ct-comp:NetTradingProfits"', 'name="ct-comp:NotAConceptEXAMPLE"')
        self.assertFalse(ct600.comp_validate(bad)["ok"])

    def test_ct600_xml_valid_and_irmark(self):
        c, comp, acc = self._docs(associates=1)
        x = ct600.ct600_xml(c, INFO, acc, comp)
        v = ct600.validate(x)
        self.assertTrue(v["ok"], v["errors"])
        self.assertIn("<Class>HMRC-CT-CT600</Class>", x)
        self.assertIn('<Key Type="UTR">1234567890</Key>', x)
        self.assertIn("<GatewayTest>1</GatewayTest>", x)
        self.assertIn("<ThisPeriod>1</ThisPeriod>", x)
        self.assertIn("SUPPLIED-AT-SUBMISSION", x)
        tampered = x.replace("<ChargeableProfits>", "<ChargeableProfits>1", 1)
        self.assertTrue(any("IRmark" in e for e in ct600.validate(tampered)["errors"]))
        til = ct600.ct600_xml(c, INFO, acc, comp, til=True)
        self.assertIn("<Class>HMRC-CT-CT600-TIL</Class>", til)
        with Env(HMRC_CT_TEST_IN_LIVE=None):
            with self.assertRaises(ct600.CT600Error):
                ct600.endpoint(til)
        with Env(HMRC_CT_TEST_IN_LIVE="1"):
            self.assertEqual(ct600.endpoint(til)[1], "test-in-live")
        self.assertEqual(ct600.endpoint(x)[0], rti.TE["sandbox"])
        with self.assertRaises(ct600.CT600Error):
            ct600.ct600_xml(c, dict(INFO, utr="12345"), acc, comp)

    def test_periods_after_march_2026_need_ct2025(self):
        with self.assertRaises(ct600.CT600Error) as e:
            ct600.taxonomy_for("2026-12-31")
        self.assertIn("CT2025", str(e.exception))

    def test_install_taxonomy_from_package(self):
        d = tempfile.mkdtemp()
        try:
            r = ct600.install_taxonomy(os.path.join(ct600.CTCOMP_DIR, "CT2024-v1.0.0.zip"), None, "2026-03-31", dest=d)
            self.assertEqual(r["namespace"], "http://www.hmrc.gov.uk/schemas/ct/comp/2024-01-01")
            self.assertGreater(r["concepts"], 1000)
        finally:
            shutil.rmtree(d)

    @unittest.skipUnless(os.environ.get("FOLIONYX_ARELLE"), "set FOLIONYX_ARELLE to run Arelle (optional)")
    def test_arelle_computation_clean(self):
        _, comp, _ = self._docs(associates=1)
        r = ct600.arelle_validate_comp(comp)
        self.assertTrue(r["ok"], r["messages"][:20])


class CT600Flow(ApiCase):
    def test_prepare_approve_submit_ets_with_mock(self):
        led = self.ledger()
        try:
            c = led.add_contact("EXAMPLE Customer", "customer", WHO)
            led.create_invoice("sales", c, "EX-1", "2025-06-01", "2025-06-01",
                               [{"description": "EXAMPLE", "account": "4000", "net": "80000", "vat_code": "O"}], "x.md", WHO)
        finally:
            led.close()
        q = {"from": "2025-04-01", "to": "2026-03-31", "approval_date": "2026-09-01", "directors": "EXAMPLE Director",
             "declarant_name": "EXAMPLE Director", "declarant_status": "Director"}
        st, r = self.post("ct600/prepare", q)
        self.assertEqual(st, 200)
        self.assertTrue(r["validation"]["ok"], r["validation"])
        self.assertEqual(r["figures"]["chargeable_profits"], 80000)
        st, r = self.post("ct600/prepare", dict(q, request_approval=True))
        ref = r["approval"]["approval_ref"]
        with self.assertRaises(Exception):
            self.post("ct600/submit", {"ref": ref})          # not approved yet
        self.assertFalse(any("transaction-engine" in x["url"] for x in self.mock.calls))
        self.approve(ref)
        with Env(HMRC_CT_SENDER_ID=None, HMRC_CT_PASSWORD=None, HMRC_VENDOR_ID=None):
            with self.assertRaises(api.ApiError):
                self.post("ct600/submit", {"ref": ref})
        with Env(HMRC_CT_SENDER_ID="EXAMPLE-CT-USER", HMRC_CT_PASSWORD="EXAMPLE-CT-PW", HMRC_VENDOR_ID="9999"):
            st, res = self.post("ct600/submit", {"ref": ref})
            self.assertEqual(st, 200)
            self.assertEqual(res["mode"], "ets")
            sent = self.mock.calls[-1]
            self.assertIn("test-transaction-engine", sent["url"])
            self.assertIn("<SenderID>EXAMPLE-CT-USER</SenderID>", sent["body"])
            with self.assertRaises(Exception):
                self.post("ct600/submit", {"ref": ref})      # single use
        self.assert_no_secret_on_disk("EXAMPLE-CT-PW")
