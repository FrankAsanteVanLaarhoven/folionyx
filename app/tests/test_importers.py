import unittest

from helpers import Books, WHO, fixture
from folionyx import importers, reports


class ImporterTests(unittest.TestCase):
    def setUp(self):
        self.b = Books(fy="2025-04-01")
        self.led = self.b.led

    def tearDown(self):
        self.b.close()

    def test_xero_coa_preview_and_commit(self):
        plan = importers.coa_plan(self.led, fixture("xero_coa.csv"))
        self.assertEqual(plan["source"], "xero")
        actions = {p["code"]: p["action"] for p in plan["plan"]}
        self.assertEqual(actions["200"], "create")
        r = importers.commit_coa(self.led, fixture("xero_coa.csv"), WHO, "00-intake/software-migration/xero_coa.csv")
        self.assertGreaterEqual(r["created"], 1)
        self.assertEqual(self.led.account("200")["type"], "income")
        self.assertEqual(self.led.account("090")["is_bank"], 1)
        self.assertEqual(importers.account_for(self.led, "Sales"), "200")

    def test_qb_coa(self):
        src, accts = importers.parse_coa(fixture("qb_coa.csv"))
        self.assertEqual(src, "quickbooks")
        self.assertEqual([a["code"] for a in accts], ["4000", "6100", "1201"])
        self.assertEqual(accts[1]["type"], "expense")

    def test_contacts(self):
        r = importers.commit_contacts(self.led, fixture("xero_contacts.csv"), WHO, "00-intake/software-migration/c.csv")
        self.assertEqual(r["added"], 2)
        r2 = importers.commit_contacts(self.led, fixture("xero_contacts.csv"), WHO, "x/c.csv")
        self.assertEqual(r2["added"], 0)  # re-import does not duplicate
        self.assertTrue(self.led.find_contact("EXAMPLE Supplier Ltd"))

    def test_xero_tb_opening_balances_balance(self):
        importers.commit_coa(self.led, fixture("xero_coa.csv"), WHO, "x/coa.csv")
        importers.commit_tb(self.led, fixture("xero_tb.csv"), "2026-03-31", WHO, "x/tb.csv")
        tb = reports.trial_balance(self.led, "2026-03-31")
        self.assertTrue(tb["balanced"])
        self.assertEqual(tb["total_debit"], 210000)
        self.assertEqual(self.led.balance("090"), 150000)
        self.assertEqual(self.led.balance("9980"), 0)

    def test_qb_tb(self):
        src, rows = importers.parse_tb(fixture("qb_tb.csv"))
        self.assertEqual(len(rows), 4)
        importers.commit_tb(self.led, fixture("qb_tb.csv"), "2026-03-31", WHO, "x/tb.csv")
        self.assertEqual(self.led.balance("3000"), -186000)

    def test_open_item_invoices_agree_to_aged_debtors(self):
        importers.commit_coa(self.led, fixture("xero_coa.csv"), WHO, "x/coa.csv")
        importers.commit_contacts(self.led, fixture("xero_contacts.csv"), WHO, "x/c.csv")
        importers.commit_tb(self.led, fixture("qb_tb.csv"), "2026-03-31", WHO, "x/tb.csv")
        r = importers.commit_invoices(self.led, fixture("xero_invoices.csv"), "sales", "open_items", WHO, "x/inv.csv", conversion_date="2026-03-31")
        self.assertEqual(r["imported"], 1)
        aged = reports.aged(self.led, "debtors", "2026-03-31")
        self.assertEqual(aged["totals"]["total"], 60000)
        self.assertTrue(aged["reconciles"])
        self.assertTrue(reports.trial_balance(self.led, "2026-03-31")["balanced"])

    def test_qb_invoice_list(self):
        src, invs = importers.parse_invoices(fixture("qb_invoices.csv"))
        self.assertEqual(src, "quickbooks")
        self.assertEqual(len(invs), 1)
        self.assertEqual(invs[0]["number"], "1001")

    def test_xero_invoice_as_transaction_posts_vat(self):
        importers.commit_coa(self.led, fixture("xero_coa.csv"), WHO, "x/coa.csv")
        importers.commit_contacts(self.led, fixture("xero_contacts.csv"), WHO, "x/c.csv")
        importers.commit_invoices(self.led, fixture("xero_invoices.csv"), "sales", "transactions", WHO, "x/inv.csv")
        vr = reports.vat_return(self.led, "2026-03-01", "2026-03-31")
        self.assertEqual(vr["boxes"]["vatDueSales"], 10000)
        self.assertEqual(vr["boxes"]["totalValueSalesExVAT"], 500)

    def test_amount_parsing(self):
        from folionyx.money import to_pence
        self.assertEqual(to_pence("£1,234.56"), 123456)
        self.assertEqual(to_pence("(10.00)"), -1000)


if __name__ == "__main__":
    unittest.main()
