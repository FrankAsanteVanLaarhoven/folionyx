import os
import re
import unittest

from helpers import Books, WHO
from folionyx import ct, ixbrl

INFO = {"directors": ["EXAMPLE Director"], "signing_director": "EXAMPLE Director", "approval_date": "2027-02-01",
        "average_employees": 1, "principal_activity": "EXAMPLE consultancy", "include_pl": True}


def _sale(led, net_pounds, date="2026-05-01"):
    c = led.add_contact("EXAMPLE Customer %s" % net_pounds, "customer", WHO)
    led.create_invoice("sales", c, "EX-%s" % net_pounds, date, date,
                       [{"description": "EXAMPLE", "account": "4000", "net": str(net_pounds), "vat_code": "O"}], "04-sales-invoices/ex.md", WHO)


class IxbrlTests(unittest.TestCase):
    def _gen(self, coa, framework=None):
        b = Books(coa=coa, fy="2026-04-01")
        try:
            _sale(b.led, 12000)
            info = dict(INFO, framework=framework) if framework else dict(INFO)
            return ixbrl.generate(b.led, "2026-04-01", "2027-03-31", info)
        finally:
            b.close()

    def test_frs102_and_frs105_generate_and_validate(self):
        for coa in ("frs102", "frs105"):
            x = self._gen(coa)
            v = ixbrl.validate(x)
            self.assertTrue(v["ok"], (coa, v["errors"]))
            self.assertGreater(v["facts"], 10)
            self.assertIn(ixbrl.ENTRY_POINT, x)
            self.assertIn("display:none", x)
            self.assertIn("EXAMPLE Director", x)
        self.assertIn("Micro-entities", self._gen("frs105"))

    def test_bad_concept_and_default_member_flagged(self):
        x = self._gen("frs102")
        bad = re.sub(r'name="core:Turnover[A-Za-z]*"', 'name="core:NotARealConceptEXAMPLE"', x, count=1)
        if bad == x:
            bad = x.replace('name="core:', 'name="core:NotARealConceptEXAMPLE', 1)
        v = ixbrl.validate(bad)
        self.assertFalse(v["ok"])
        self.assertTrue(any("NotARealConceptEXAMPLE" in e for e in v["errors"]), v["errors"])
        seg = ('<xbrli:segment><xbrldi:explicitMember dimension="bus:EntityOfficersDimension">'
               'bus:AllEntityOfficersEntityOfficersTotalDefault</xbrldi:explicitMember></xbrli:segment>')
        m = re.search(r'(<xbrli:context id="[^"]+"><xbrli:entity><xbrli:identifier[^>]*>[^<]*</xbrli:identifier>)(</xbrli:entity>)', x)
        self.assertIsNotNone(m, "no undimensioned context found")
        dflt = x[:m.end(1)] + seg + x[m.end(1):]
        v2 = ixbrl.validate(dflt)
        self.assertTrue(any("default member" in e for e in v2["errors"]), v2["errors"])
        self.assertFalse(ixbrl.validate("<html>not ixbrl")["ok"])

    @unittest.skipUnless(os.environ.get("FOLIONYX_ARELLE"), "set FOLIONYX_ARELLE to run Arelle (slow, optional)")
    def test_arelle_clean(self):
        for coa in ("frs102", "frs105"):
            r = ixbrl.arelle_validate(self._gen(coa))
            self.assertTrue(r["ok"], (coa, r["messages"][:20]))


class CorporationTaxTests(unittest.TestCase):
    def _ct(self, profit, associates=0, start="2026-04-01", end="2027-03-31", **kw):
        b = Books(coa="frs102", fy=start)
        try:
            _sale(b.led, profit, start)
            return ct.compute(b.led, start, end, associates=associates, **kw)
        finally:
            b.close()

    def test_rates_and_marginal_relief(self):
        self.assertEqual(self._ct(40000)["corporation_tax"], 7600.00)            # small profits rate 19%
        mr = self._ct(100000)
        self.assertEqual(mr["marginal_relief"], 2250.00)                         # 3/200 x (250,000 - 100,000)
        self.assertEqual(mr["corporation_tax"], 22750.00)
        self.assertEqual(self._ct(300000)["corporation_tax"], 75000.00)          # main rate 25%
        self.assertEqual(self._ct(100000, associates=2)["corporation_tax"], 25000.00)  # limits / 3 -> upper 83,333
        self.assertEqual(self._ct(100000, capital_allowances=60000)["corporation_tax"], 7600.00)
        self.assertEqual(self._ct(100000, losses_brought_forward=60000)["losses_used"], 60000.00)

    def test_straddling_period_split_by_financial_year(self):
        c = self._ct(36500, start="2026-01-01", end="2026-12-31")
        self.assertEqual([p["fy"] for p in c["financial_years"]], [2025, 2026])
        self.assertEqual([p["days"] for p in c["financial_years"]], [90, 275])
        self.assertEqual(c["corporation_tax"], 6935.00)
        with self.assertRaises(ValueError):
            self._ct(1000, start="2026-01-01", end="2027-03-31")


if __name__ == "__main__":
    unittest.main()
