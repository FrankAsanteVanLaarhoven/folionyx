import unittest
from decimal import Decimal as D

from helpers import Books, WHO
from folionyx import payroll as P
from folionyx.ledger import LedgerError


class PayeTests(unittest.TestCase):
    """Worked figures cross-checked by hand against HMRC PAYE tax table routines v24 (2026/27)."""

    def test_week1_free_pay(self):
        self.assertEqual(P.week1_value(1257, "weekly"), D("241.92"))
        self.assertEqual(P.week1_value(1257, "monthly"), D("1048.26"))

    def test_month1_examples(self):
        self.assertEqual(P.paye("1257L", D("3000"), "monthly", 1)["tax"], D("390.20"))
        self.assertEqual(P.paye("S1257L", D("3000"), "monthly", 1)["tax"], D("392.27"))
        self.assertEqual(P.paye("K475", D("3000"), "monthly", 1)["tax"], D("730.06"))
        k = P.paye("K475", D("500"), "monthly", 1)
        self.assertEqual(k["tax"], D("179.20"))
        self.assertLessEqual(k["tax"], D("250.00"))  # 50% overriding limit
        self.assertEqual(P.paye("BR", D("1000"), "monthly", 1)["tax"], D("200.00"))
        self.assertEqual(P.paye("NT", D("1000"), "monthly", 1)["tax"], D("0.00"))

    def test_cumulative_and_week1(self):
        # P6: pay to date 18,000; free pay 6 x 1,048.26; taxable 11,710 (floor) all at 20% -> tax to date 2,342.00
        p6 = P.paye("1257L", D("3000"), "monthly", 6, D("15000"), D("1500.00"))
        self.assertEqual(p6["tax_to_date"], D("2342.00"))
        self.assertEqual(p6["tax"], D("842.00"))   # catch-up after under-deduction in P1-P5
        refund = P.paye("1257L", D("0"), "monthly", 6, D("15000"), D("2500.00"))
        self.assertEqual(refund["tax"], D("-758.00"))   # 15,000 - 6,289.56 -> 8,710 x 20% = 1,742.00 due; 2,500 paid
        w1 = P.paye("1257L", D("3000"), "monthly", 6, D("15000"), D("1951.00"), week1month1=True)
        self.assertEqual(w1["tax"], D("390.20"))

    def test_bad_code(self):
        with self.assertRaises(LedgerError):
            P.parse_code("ZZZ")


class NicLoanTests(unittest.TestCase):
    def test_nic_letters(self):
        a = P.nic("A", D("3000"))
        self.assertEqual((a["employee"], a["employer"]), (D("156.16"), D("387.45")))
        self.assertEqual(P.nic("F", D("3000"))["employer"], D("137.55"))
        self.assertEqual(P.nic("H", D("3000"))["employer"], D("0.00"))
        self.assertEqual(P.nic("A", D("500"))["employee"], D("0.00"))
        with self.assertRaises(LedgerError):
            P.nic("Q", D("100"))

    def test_loans(self):
        self.assertEqual(P.loan_deduction("2", D("3000")), D("49"))
        self.assertEqual(P.loan_deduction("PGL", D("3000")), D("75"))
        self.assertEqual(P.loan_deduction("1", D("2000")), D("0"))


class StatutoryTests(unittest.TestCase):
    def test_ssp_smp_nmw_ae(self):
        s = P.ssp(D("500"), 5)
        self.assertEqual(s["weekly_rate"], D("123.25"))
        self.assertEqual(s["amount"], D("123.25"))
        self.assertEqual(P.ssp(D("100"), 5)["weekly_rate"], D("80.00"))   # 80% of AWE is lower
        self.assertEqual(P.smp_week(D("500"), 1)["amount"], D("450.00"))
        self.assertEqual(P.smp_week(D("500"), 10)["amount"], D("194.32"))
        self.assertFalse(P.smp_week(D("100"), 1)["eligible"])
        n = P.nmw_check(D("1000"), 100, "1990-01-01", "2026-06-01")
        self.assertFalse(n["ok"])
        self.assertGreater(n["shortfall"], 0)
        ae = P.auto_enrolment(D("3000"), "monthly", "1990-01-01", "2026-06-01")
        self.assertTrue(ae["status"].startswith("eligible"))
        self.assertEqual(ae["qualifying_earnings"], D("2480"))
        self.assertEqual(ae["employer"], D("74.40"))
        self.assertEqual(ae["employee_deducted"], D("99.20"))


class PayRunTests(unittest.TestCase):
    def setUp(self):
        self.b = Books()
        self.led = self.b.led

    def tearDown(self):
        self.b.close()

    def test_run_post_and_payslip(self):
        eid = P.add_employee(self.led, {"payroll_id": "EX1", "forename": "EXAMPLE", "surname": "Employee", "dob": "1990-01-01",
                                        "tax_code": "1257L", "ni_letter": "A", "student_loan": "2", "annual_salary": "36000",
                                        "source_document": "06-payroll/starter.md"}, WHO)
        with self.assertRaises(LedgerError):
            P.add_employee(self.led, {"payroll_id": "EX2", "forename": "A", "surname": "B"}, WHO)  # no source document
        rid = P.run_payroll(self.led, 1, "2026-04-30", {eid: {"gross": "3000"}}, WHO, "06-payroll/p1.md")
        run = P.pay_run(self.led, rid)
        s = run["payslips"][0]
        self.assertEqual(D(s["tax"]), D("390.20"))
        self.assertEqual(D(s["ee_nic"]), D("156.16"))
        self.assertEqual(D(s["student_loan"]), D("49"))
        self.assertEqual(D(s["net_pay"]), D("3000") - D("390.20") - D("156.16") - D("49") - D(s["pension_ee"]))
        jid = P.post_pay_run(self.led, rid, WHO)
        tb = self.led.conn.execute("SELECT SUM(amount) FROM journal_lines WHERE journal_id=?", (jid,)).fetchone()[0]
        self.assertEqual(tb, 0)
        with self.assertRaises(LedgerError):
            P.post_pay_run(self.led, rid, WHO)
        html = P.payslip_html("EXAMPLE Ltd", s)
        self.assertIn("Net pay", html)
        self.assertNotIn("<script", html)
        html2 = P.payslip_html({"name": "EXAMPLE Ltd", "paye_ref": "123/AB45678"}, s)
        self.assertIn("<h1>EXAMPLE Ltd — payslip</h1>", html2)
        self.assertNotIn("paye_ref", html2)
        rid2 = P.run_payroll(self.led, 2, "2026-05-31", {eid: {"gross": "3000"}}, WHO, "06-payroll/p2.md")
        s2 = P.pay_run(self.led, rid2)["payslips"][0]
        self.assertEqual(D(s2["ytd"]["pay"]), D("6000"))


if __name__ == "__main__":
    unittest.main()
