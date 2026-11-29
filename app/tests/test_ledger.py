import sqlite3
import unittest

from helpers import Books, WHO
from folionyx import reports
from folionyx.ledger import LedgerError

SRC = "02-books/EXAMPLE.md"


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.b = Books()
        self.led = self.b.led
        self.cust = self.led.add_contact("EXAMPLE Customer", "customer", WHO)
        self.supp = self.led.add_contact("EXAMPLE Supplier", "supplier", WHO)

    def tearDown(self):
        self.b.close()

    def j(self, date, lines, memo="EXAMPLE"):
        return self.led.post_journal(date, memo, lines, SRC, WHO)

    def test_unbalanced_journal_rejected(self):
        with self.assertRaises(LedgerError):
            self.j("2026-05-01", [{"account": "1200", "debit": "100"}, {"account": "3000", "credit": "99.99"}])

    def test_needs_source_document_and_who(self):
        with self.assertRaises(LedgerError):
            self.led.post_journal("2026-05-01", "x", [{"account": "1200", "debit": "1"}, {"account": "3000", "credit": "1"}], "", WHO)
        with self.assertRaises(LedgerError):
            self.led.post_journal("2026-05-01", "x", [{"account": "1200", "debit": "1"}, {"account": "3000", "credit": "1"}], SRC, "")

    def test_postings_are_immutable_at_database_level(self):
        self.j("2026-05-01", [{"account": "1200", "debit": "100"}, {"account": "3000", "credit": "100"}])
        for sql in ("UPDATE journal_lines SET amount=1", "DELETE FROM journal_lines", "UPDATE journals SET memo='x'", "DELETE FROM journals",
                    "DELETE FROM audit_log"):
            with self.assertRaises(sqlite3.DatabaseError, msg=sql):
                self.led.conn.execute(sql)

    def test_reversal_nets_to_zero_and_chain_verifies(self):
        r = self.j("2026-05-01", [{"account": "1200", "debit": "100"}, {"account": "3000", "credit": "100"}])
        jid = r["id"] if isinstance(r, dict) else r
        self.led.reverse_journal(jid, "2026-05-02", WHO, "EXAMPLE posted in error")
        self.assertEqual(self.led.balance("1200"), 0)
        with self.assertRaises(LedgerError):
            self.led.reverse_journal(jid, "2026-05-03", WHO, "twice")
        self.assertTrue(self.led.verify_chain()["ok"])

    def test_period_lock(self):
        p = self.led.period_for("2026-05-15")
        self.led.lock_period(p["id"], WHO)
        with self.assertRaises(LedgerError):
            self.j("2026-05-15", [{"account": "1200", "debit": "1"}, {"account": "3000", "credit": "1"}])
        with self.assertRaises(LedgerError):   # April is locked too (earlier periods lock with it)
            self.j("2026-04-15", [{"account": "1200", "debit": "1"}, {"account": "3000", "credit": "1"}])
        with self.assertRaises(LedgerError):
            self.led.unlock_period(p["id"], WHO, "")
        self.led.unlock_period(p["id"], WHO, "EXAMPLE correction agreed with client")
        self.j("2026-05-15", [{"account": "1200", "debit": "1"}, {"account": "3000", "credit": "1"}])
        with self.assertRaises(LedgerError):  # outside any financial period
            self.j("2030-01-01", [{"account": "1200", "debit": "1"}, {"account": "3000", "credit": "1"}])

    def test_sales_invoice_credit_note_and_receipt(self):
        inv = self.led.create_invoice("sales", self.cust, "EX-1", "2026-05-10", "2026-06-09",
                                      [{"description": "EXAMPLE", "account": "4000", "net": "1000", "vat_code": "S"}], SRC, WHO)
        inv_id = inv["id"] if isinstance(inv, dict) else inv
        self.assertEqual(self.led.balance("1100"), 120000)
        self.assertEqual(self.led.balance("2201"), -20000)
        cn = self.led.create_invoice("sales", self.cust, "EX-CN1", "2026-05-20", "2026-05-20",
                                     [{"description": "EXAMPLE credit", "account": "4000", "net": "100", "vat_code": "S"}], SRC, WHO, is_credit=True)
        cn_id = cn["id"] if isinstance(cn, dict) else cn
        self.led.allocate_credit(cn_id, inv_id, "120", WHO)
        self.led.record_payment(inv_id, "2026-06-01", "1080", "1200", WHO, "03-bank-statements/EXAMPLE.csv")
        self.assertEqual(self.led.invoice(inv_id)["outstanding"], 0)
        self.assertEqual(self.led.balance("1100"), 0)
        with self.assertRaises(LedgerError):   # overpayment
            self.led.record_payment(inv_id, "2026-06-02", "1", "1200", WHO, SRC)
        with self.assertRaises(sqlite3.DatabaseError):
            self.led.conn.execute("UPDATE invoices SET gross=1")

    def test_vat_nine_boxes(self):
        L = self.led
        L.create_invoice("sales", self.cust, "S1", "2026-04-10", None, [{"description": "std", "account": "4000", "net": "1000", "vat_code": "S"},
                                                                       {"description": "zero", "account": "4002", "net": "500", "vat_code": "Z"},
                                                                       {"description": "outside", "account": "4004", "net": "300", "vat_code": "O"}], SRC, WHO)
        L.create_invoice("purchase", self.supp, "P1", "2026-04-12", None, [{"description": "std", "account": "6340", "net": "200", "vat_code": "S"}], SRC, WHO)
        L.create_invoice("purchase", self.supp, "P2", "2026-04-13", None, [{"description": "RC service", "account": "6620", "net": "1000", "vat_code": "RC"}], SRC, WHO)
        L.create_invoice("purchase", self.supp, "P3", "2026-04-14", None, [{"description": "NI EU goods", "account": "5000", "net": "400", "vat_code": "NIEU_P"}], SRC, WHO)
        b = reports.vat_return(L, "2026-04-01", "2026-06-30")["boxes"]
        self.assertEqual(b["vatDueSales"], 20000 + 20000)          # output VAT + reverse charge
        self.assertEqual(b["vatDueAcquisitions"], 8000)
        self.assertEqual(b["totalVatDue"], 48000)
        self.assertEqual(b["vatReclaimedCurrPeriod"], 4000 + 20000 + 8000)
        self.assertEqual(b["netVatDue"], 16000)
        self.assertEqual(b["totalValueSalesExVAT"], 1500)            # outside scope excluded
        self.assertEqual(b["totalValuePurchasesExVAT"], 1600)
        self.assertEqual(b["totalAcquisitionsExVAT"], 400)
        body = reports.hmrc_vat_body(reports.vat_return(L, "2026-04-01", "2026-06-30"), "26A1")
        from folionyx.hmrc.api import validate_vat_body
        self.assertEqual(validate_vat_body(body), [])
        self.assertEqual(body["netVatDue"], 160.0)

    def test_reports_balance(self):
        L = self.led
        self.j("2026-04-01", [{"account": "1200", "debit": "100"}, {"account": "3000", "credit": "100"}])
        L.create_invoice("sales", self.cust, "S1", "2026-04-10", "2026-04-20", [{"description": "x", "account": "4000", "net": "1000", "vat_code": "S"}], SRC, WHO)
        L.create_invoice("purchase", self.supp, "P1", "2026-04-12", "2026-05-12", [{"description": "x", "account": "6340", "net": "250", "vat_code": "S"}], SRC, WHO)
        self.j("2026-04-30", [{"account": "8200", "debit": "50"}, {"account": "1200", "credit": "50"}], "EXAMPLE dividend") if L.account("8200") else None
        tb = reports.trial_balance(L, "2027-03-31")
        self.assertTrue(tb["balanced"])
        pl = reports.profit_and_loss(L, "2026-04-01", "2027-03-31")
        self.assertEqual(pl["profit"], 75000)
        bs = reports.balance_sheet(L, "2027-03-31")
        self.assertTrue(bs["balanced"], bs["warnings"])
        self.assertEqual(bs["share_capital"], 10000)
        aged = reports.aged(L, "debtors", "2026-06-30")
        self.assertEqual(aged["totals"]["61-90"], 120000)
        self.assertTrue(aged["reconciles"])
        self.assertTrue(reports.aged(L, "creditors", "2026-06-30")["reconciles"])
        gl = reports.general_ledger(L, "1100", "2026-04-01", "2027-03-31")
        self.assertEqual(gl["closing"], 120000)

    def test_frs105_balance_sheet(self):
        b = Books(coa="frs105")
        try:
            L = b.led
            acc = {a["code"]: a for a in L.accounts()}
            inc = [c for c, a in acc.items() if (a["statement_line"] or "").startswith("IS A")][0]
            L.post_journal("2026-05-01", "EXAMPLE", [{"account": "1200", "debit": "500"}, {"account": inc, "credit": "500"}], SRC, WHO)
            bs = reports.balance_sheet(L, "2027-03-31")
            self.assertTrue(bs["balanced"])
            self.assertEqual(bs["net_assets"], 50000)
        finally:
            b.close()

    def test_foreign_currency_invoice(self):
        inv = self.led.create_invoice("sales", self.cust, "EUR-1", "2026-05-01", None,
                                      [{"description": "EXAMPLE EUR", "account": "4010", "net": "1150", "vat_code": "Z"}], SRC, WHO,
                                      currency="EUR", fx_rate="1.15")
        self.assertEqual(self.led.balance("1100"), 100000)
        self.assertTrue(reports.trial_balance(self.led, "2027-03-31")["balanced"])

    def test_audit_trail_records_actions(self):
        self.j("2026-05-01", [{"account": "1200", "debit": "1"}, {"account": "3000", "credit": "1"}])
        actions = {a["action"] for a in self.led.audit_log()}
        self.assertTrue({"initialise", "post_journal"} & actions)


if __name__ == "__main__":
    unittest.main()
