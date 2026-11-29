"""Phase 12: year-end corrections (EYU / correction FPS), CIS deductions in the ledger (both sides), payrolled benefits on
the FPS (2027-28 schema, mandatory payrolling from April 2027). EXAMPLE data only; nothing is sent."""
import datetime
import os
import unittest
from decimal import Decimal as D

from apibase import ApiCase
from helpers import WHO
from folionyx import api, cis_ledger, payroll as P
from folionyx.hmrc import eyu, rti

EMP = {"payroll_id": "EX1", "forename": "ALEX", "surname": "EXAMPLE", "nino": "RN000001A", "dob": "1990-01-01", "gender": "M",
       "start_date": "2026-04-06", "tax_code": "1257L", "ni_letter": "A", "annual_salary": 3600000, "source_document": "06-payroll/EXAMPLE.md"}
CAR = {"make": "EXAMPLE Motors EV", "first_registered": "2026-01-10", "co2": 0, "fuel": "A", "id": "EX26AMP", "price": "40000.00",
       "available_from": "2027-04-06", "cash_equivalent": "1600.00"}


class Benefits(unittest.TestCase):
    def test_pbik_taxed_not_nicable_and_limit_on_cash(self):
        emp = {"tax_code": "1257L", "ni_letter": "A", "dob": "1990-01-01"}
        base = P.calculate(emp, 1, D("3000"), {}, "monthly", "2026-04-30")
        withb = P.calculate(emp, 1, D("3000"), {}, "monthly", "2026-04-30", benefits={"medical": "100"})
        self.assertEqual(withb["taxable_pay"] - base["taxable_pay"], D("100"))
        self.assertEqual(withb["tax"] - base["tax"], D("20.00"))         # basic rate on the benefit
        self.assertEqual(withb["ee_nic"], base["ee_nic"])                 # benefits are not Class 1 earnings
        self.assertEqual(withb["class1a_pbik"], D("0"))                   # 2026-27: Class 1A stays on the P11D(b)
        low = P.calculate(emp, 1, D("100"), {}, "monthly", "2026-04-30", benefits={"other": "5000"})
        self.assertEqual(low["tax"], D("50.00"))                          # overriding limit: 50% of cash pay

    def test_2027_28_real_time_class1a_and_car_data_required(self):
        emp = {"tax_code": "1257L", "ni_letter": "A", "dob": "1990-01-01"}
        with P.rates_for("2027-28", {"nic.monthly.LEL": "577"}):
            r = P.calculate(emp, 1, D("3000"), {}, "monthly", "2027-04-30", benefits={"car": "133.33", "cars": [CAR], "medical": "50"})
            self.assertEqual(r["class1a_pbik"], D("27.50"))              # 15% x 183.33 = 27.4995 -> 27.50? rounds half down at 0.5p
            with self.assertRaises(P.LedgerError):
                P.calculate(emp, 1, D("3000"), {}, "monthly", "2027-04-30", benefits={"car": "133.33"})
            with self.assertRaises(P.LedgerError):
                P.calculate(emp, 1, D("3000"), {}, "monthly", "2027-04-30", benefits={"car": "1", "cars": [dict(CAR, co2=None)]})


class Methods(unittest.TestCase):
    def test_correction_methods(self):
        t = datetime.date(2026, 11, 29)
        self.assertEqual(eyu.method_for("2019-20", t)["method"], "EYU")
        self.assertFalse(eyu.method_for("2019-20", t)["bundled"])
        m = eyu.method_for("2023-24", t)
        self.assertEqual((m["method"], m["bundled"]), ("CORRECTION_FPS", False))
        self.assertEqual(eyu.method_for("2026-27", t)["method"], "NEXT_FPS")
        self.assertEqual(eyu.method_for("2026-27", datetime.date(2027, 5, 1))["method"], "CORRECTION_FPS")
        self.assertTrue(eyu.method_for("2026-27", datetime.date(2027, 5, 1))["bundled"])
        with self.assertRaises(eyu.EYUError):
            eyu.method_for("2030-31", t)


class Flow(ApiCase):
    def _emp(self, **kw):
        st, r = self.post("payroll/employees", {"employee": dict(EMP, **kw)})
        return r.get("id") or r.get("employee_id")

    def test_fps_2027_28_with_payrolled_benefits_validates(self):
        eid = self._emp()
        q = {"period": 1, "pay_date": "2027-04-30", "frequency": "weekly", "source_document": "06-payroll/EXAMPLE-2027-04.md",
             "items": {str(eid): {"gross": "700", "benefits": {"car": "30.77", "car_fuel": "10.00", "van": "5", "medical": "8", "other": "2",
                                                                "medical_cost": "8", "cars": [dict(CAR, fuel_provided="2027-04-06", fuel_cash_equivalent="520.00")]}}}}
        st, r = self.post("payroll/run", q)
        self.assertEqual(st, 201, r)
        st, f = self.post("payroll/run", dict(q, period=2, pay_date="2027-05-07", items={str(eid): {"gross": "700", "benefits": {
            "car": "30.77", "car_fuel": "10.00", "van": "5", "medical": "8", "other": "2", "cars": [CAR]}}}))
        self.assertEqual(st, 201, f)
        st, x = self.post("rti/fps", {"run_id": f["run_id"]})
        self.assertTrue(x["validation"]["ok"], x["validation"])
        xml = x["xml"]
        self.assertIn("FullPaymentSubmission/27-28/2", xml)
        for tag in ("<Cars>", "<Vans>", "<PrivateMedical>", "<OtherNonMandatedPBiKsYTD>4.00<", "<Class1ANICsYTD>", "<BenefitsTaxedViaPayrollYTD>111.54<",
                    "<CashEquivYTD>61.54<", "<Make>EXAMPLE Motors EV</Make>", "<PeriodEnd>2028-04-05</PeriodEnd>"):
            self.assertIn(tag, xml)
        # 2027-28 EPS now builds against the bundled 27-28/2 schema
        st, e = self.post("rti/eps", {"tax_year": "2027-28", "tax_month": 2, "no_payment": ["2027-05-06", "2027-06-05"]})
        self.assertTrue(e["validation"]["ok"], e["validation"])
        # the pay-run journal carries real-time Class 1A
        led = self.ledger()
        try:
            run = P.pay_run(led, f["run_id"])
            self.assertEqual(D(run["totals"]["class1a_pbik"]), D(run["payslips"][0]["class1a_pbik"]))
        finally:
            led.close()

    def test_year_end_correction_fps(self):
        eid = self._emp(start_date="2026-04-01")
        for n, dt in ((1, "2026-04-30"), (2, "2026-05-29")):
            st, r = self.post("payroll/run", {"period": n, "pay_date": dt, "frequency": "monthly", "source_document": "06-payroll/EX.md",
                                              "items": {str(eid): {"gross": "3000"}}})
            self.assertEqual(st, 201, r)
        st, m = self.post("payroll/eyu", {"tax_year": "2019-20", "method_only": True})
        self.assertEqual(m["method"]["method"], "EYU")
        with self.assertRaises(api.ApiError):
            self.post("payroll/eyu", {"tax_year": "2023-24", "corrections": [{"employee_id": eid, "tax_ytd": "1"}]})
        with self.assertRaises(api.ApiError):                            # no change -> refused
            self.post("payroll/eyu", {"tax_year": "2026-27", "corrections": [{"employee_id": eid}]})
        st, r = self.post("payroll/eyu", {"tax_year": "2026-27", "request_approval": True,
                                          "corrections": [{"employee_id": eid, "tax_ytd": "700.00", "taxable_pay_ytd": "6000.00"}]})
        self.assertEqual(st, 200, r)
        self.assertTrue(r["validation"]["ok"], r["validation"])
        self.assertIn("<TotalTax>700.00</TotalTax>", r["xml"])
        self.assertIn("<TaxDeductedOrRefunded>0.00</TaxDeductedOrRefunded>", r["xml"])
        self.assertIn("<PmtDate>2026-05-29</PmtDate>", r["xml"])
        self.assertNotIn("<Starter>", r["xml"])
        self.assertEqual(r["diff"][0]["changes"]["tax"]["now"], "700.00")
        self.assertEqual(r["approval"]["status"] if "status" in r["approval"] else "pending", "pending")
        self.assertFalse(any("transaction-engine" in c["url"] for c in self.mock.calls))   # nothing sent

    def test_cis_both_sides_in_ledger(self):
        _, sub = self.post("contacts", {"name": "EXAMPLE Groundworks", "kind": "supplier", "source_document": "00-intake/EX.md"})
        _, cust = self.post("contacts", {"name": "EXAMPLE Main Contractor", "kind": "customer", "source_document": "00-intake/EX.md"})
        _, pinv = self.post("invoices", {"kind": "purchase", "contact_id": sub["id"], "number": "EX-P1", "date": "2025-11-10", "due_date": "2025-11-30",
                                         "lines": [{"description": "Labour (EXAMPLE)", "account": "5400", "net": "1000.00", "vat_code": "RC"},
                                                   {"description": "Materials (EXAMPLE)", "account": "5400", "net": "200.00", "vat_code": "RC"}],
                                         "source_document": "03-purchases/EX-P1.pdf"})
        st, r = self.post("cis/ledger/pay", {"invoice_id": pinv["id"] if isinstance(pinv, dict) else pinv, "date": "2025-11-20", "gross": "1200",
                                             "materials": "200", "rate": 20, "utr": "1234567890", "source_document": "03-purchases/EX-P1-pay.md"})
        self.assertEqual(st, 201, r)
        self.assertEqual((r["deduction"], r["cash"], r["tax_month_end"]), (20000, 100000, "2025-12-05"))
        led = self.ledger()
        try:
            self.assertEqual(led.balance("2150"), -20000)
            self.assertEqual(led.balance("1200"), -100000)
            self.assertEqual(led.invoice(pinv["id"] if isinstance(pinv, dict) else pinv)["outstanding"], 0)
        finally:
            led.close()
        st, mth = self.post("cis/ledger/month", {"tax_month_end": "2025-12-05"})
        self.assertEqual(mth["deductions"], 20000)
        st, c3 = self.post("cis/cis300", {"period_end": "2025-12-05", "from_ledger": True, "declarations": {"employment_status": True, "verification": True},
                                          "subcontractors": [{"trading_name": "EXAMPLE Groundworks", "utr": "1234567890"}]})
        self.assertTrue(c3["validation"]["ok"], c3["validation"])
        self.assertIn("<TotalDeducted>200.00</TotalDeducted>", c3["xml"])
        st, _ = self.post("cis/ledger/hmrc-payment", {"date": "2025-12-20", "amount": "200", "source_document": "07-hmrc/EX-paye.md"})
        # subcontractor side: 30% unmatched, VAT standard rated invoice
        _, sinv = self.post("invoices", {"kind": "sales", "contact_id": cust["id"], "number": "EX-S1", "date": "2025-11-12", "due_date": "2025-12-12",
                                         "lines": [{"description": "Labour (EXAMPLE)", "account": "4000", "net": "500.00", "vat_code": "S"}],
                                         "source_document": "02-sales/EX-S1.pdf"})
        sid = sinv["id"] if isinstance(sinv, dict) else sinv
        st, r = self.post("cis/ledger/pay", {"invoice_id": sid, "date": "2025-11-25", "gross": "500", "materials": "0", "rate": 30,
                                             "source_document": "02-sales/EX-S1-receipt.md"})
        self.assertEqual((r["deduction"], r["vat"], r["cash"]), (15000, 10000, 45000))
        led = self.ledger()
        try:
            self.assertEqual(led.balance("1175"), 15000)
            self.assertEqual(led.balance("2150"), 0)
            self.assertEqual(cis_ledger.suffered_ytd(led, "2025-04-06", "2025-12-05"), 15000)
            self.assertTrue(led.verify_chain()["ok"] if isinstance(led.verify_chain(), dict) else led.verify_chain())
        finally:
            led.close()
        st, _ = self.post("cis/ledger/offset", {"date": "2025-12-19", "amount": "150", "source_document": "07-hmrc/EX-eps.md"})
        with self.assertRaises(Exception):
            self.post("cis/ledger/offset", {"date": "2025-12-19", "amount": "1", "source_document": "07-hmrc/EX-eps.md"})


if __name__ == "__main__":
    unittest.main()
