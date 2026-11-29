"""Phase 11: 2027/28 payroll rate table with status, PENDING blocks and approver override. EXAMPLE data only."""
import unittest
from decimal import Decimal as D

from apibase import ApiCase
from folionyx import api, payroll as P

EMP = {"tax_code": "1257L", "ni_letter": "A", "dob": "1990-01-01"}


class Table(unittest.TestCase):
    def test_tax_year_from_pay_date(self):
        self.assertEqual(P.tax_year_for("2027-04-05"), "2026-27")
        self.assertEqual(P.tax_year_for("2027-04-06"), "2027-28")

    def test_published_2027_28_values(self):
        t = P.RATES_2027_28
        self.assertEqual(t["nic"]["weekly"]["LEL"], D("133"))
        self.assertEqual(t["nic"]["annual"]["LEL"], D("6916"))
        self.assertEqual(t["nic"]["weekly"]["PT"], D("242"))
        self.assertEqual(t["employment_allowance"], 10500)
        self.assertEqual(t["student_loans"]["5"]["annual"], D("26025"))
        self.assertEqual(t["student_loans"]["2"]["annual"], D("29385"))
        self.assertEqual(t["ssp_weekly"], D("127.55"))
        self.assertEqual(t["smp_weekly"], D("201.11"))
        self.assertEqual(dict(t["nmw"])["2027-04-01"]["21+"], D("13.21"))
        # per-period student loan figures: annual / 12 or / 52, rounded down (the 2026/27 convention)
        self.assertEqual(t["student_loans"]["5"]["monthly"], D("2168.75"))
        self.assertEqual(t["student_loans"]["5"]["weekly"], D("500.48"))

    def test_pending_items_are_none_not_reused(self):
        t = P.RATES_2027_28
        for path in ("scot_bands", "wales_bands", "nic.monthly.LEL", "student_loans.1", "student_loans.4"):
            self.assertIsNone(P._get(t, path), path)
            self.assertEqual(P.status_of("2027-28", path)[0], "PENDING", path)
        self.assertIsNotNone(P.RATES_2026_27["scot_bands"])     # the 2026/27 value exists but is not used for 2027/28

    def test_every_item_has_status_and_source(self):
        rows = P.rate_table("2027-28")
        self.assertTrue(rows)
        for r in rows:
            self.assertIn(r["status"], ("CONFIRMED", "ANNOUNCED", "PROPOSED", "DERIVED", "STATUTORY", "PENDING"), r)
            self.assertTrue(r["source"], r)
            if r["value"] is None:
                self.assertEqual(r["status"], "PENDING", r)
        self.assertTrue(P.warnings_for("2027-28"))
        self.assertEqual(P.warnings_for("2026-27"), [])

    def test_pending_needed(self):
        self.assertEqual(P.pending_needed("2027-28", [EMP], "weekly"), [])
        self.assertEqual(P.pending_needed("2027-28", [EMP], "monthly"), ["nic.monthly.LEL"])
        self.assertEqual(P.pending_needed("2027-28", [dict(EMP, tax_code="S1257L", student_loan="1")], "weekly"),
                         ["scot_bands", "student_loans.1"])
        self.assertEqual(P.pending_needed("2027-28", [dict(EMP, tax_code="C1257L", student_loan="4")], "weekly"),
                         ["student_loans.4", "wales_bands"])

    def test_weekly_calc_uses_2027_28_lel(self):
        with P.rates_for("2027-28"):
            r = P.nic("A", D("135"), "weekly")
            self.assertIn("bands", r)
            self.assertEqual(r["employee"], D("0"))
            c = P.calculate(EMP, 1, D("800"), {}, "weekly", "2027-04-09")
            self.assertEqual(c["tax_year"], "2027-28")
        self.assertEqual(P.R()["tax_year"], "2026-27")         # context restored

    def test_overrides_only_for_pending(self):
        t = P.table_with_overrides("2027-28", {"nic.monthly.LEL": "577"})
        self.assertEqual(t["nic"]["monthly"]["LEL"], D("577"))
        self.assertIsNone(P.RATES_2027_28["nic"]["monthly"]["LEL"])   # base table untouched
        with self.assertRaises(P.LedgerError):
            P.table_with_overrides("2027-28", {"er_rate": "0.1"})
        with self.assertRaises(P.LedgerError):
            P.table_with_overrides("2027-28", {"scot_bands": [[3967, "0.19"]]})


class Flow(ApiCase):
    def _emp(self):
        st, r = self.post("payroll/employees", {"employee": {"payroll_id": "EX1", "forename": "ALEX", "surname": "EXAMPLE", "nino": "RN000001A",
                                                               "dob": "1990-01-01", "gender": "M", "start_date": "2026-04-06", "tax_code": "1257L",
                                                               "ni_letter": "A", "annual_salary": 3600000, "source_document": "06-payroll/EXAMPLE.md"}})
        self.assertIn(st, (200, 201), r)
        return r.get("id") or r.get("employee_id")

    def test_live_run_blocked_then_override_approved(self):
        eid = self._emp()
        q = {"period": 1, "pay_date": "2027-04-30", "frequency": "monthly", "source_document": "06-payroll/EXAMPLE-2027-04.md", "items": {str(eid): {}}}
        st, r = self.post("payroll/run", q)
        self.assertEqual(st, 409, r)
        self.assertEqual(r["pending"], ["nic.monthly.LEL"])
        with self.assertRaises(api.ApiError):                            # reason required
            self.post("payroll/override/request", {"tax_year": "2027-28", "values": {"nic.monthly.LEL": "577"}})
        st, r = self.post("payroll/override/request", {"tax_year": "2027-28", "values": {"nic.monthly.LEL": "577"},
                                                       "reason": "EXAMPLE: checked HMRC 2027/28 rates and thresholds for employers"})
        ref = r["approval"]["approval_ref"]
        with self.assertRaises(Exception):
            self.post("payroll/run", dict(q, override_ref=ref))          # not approved yet
        self.approve(ref, name="EXAMPLE Payroll Manager", role="Responsible accountant")
        st, r = self.post("payroll/run", dict(q, override_ref=ref))
        self.assertEqual(st, 201, r)
        self.assertEqual(r["tax_year"], "2027-28")
        self.assertEqual(r["overrides_used"], ["nic.monthly.LEL"])
        self.assertTrue(r["rate_warnings"])
        with self.assertRaises(Exception):                               # single use
            self.post("payroll/run", dict(q, period=2, pay_date="2027-05-31", override_ref=ref))
        st, r = self.post("payroll/run", dict(q, period=1, pay_date="2027-04-30", frequency="weekly"))
        self.assertEqual(st, 201, r)                                     # weekly needs no PENDING item
        st, x = self.post("rti/fps", {"run_id": r["run_id"]})              # 2027-28 RTI schema (RIM 2028 v2.0) now bundled
        self.assertTrue(x["validation"]["ok"], x["validation"])

    def test_calc_preview_needs_explicit_values_and_rates_route(self):
        st, r = self.post("payroll/calc", {"employee": EMP, "gross": "3000", "pay_date": "2027-04-30", "frequency": "monthly"})
        self.assertEqual(st, 409)
        st, r = self.post("payroll/calc", {"employee": EMP, "gross": "3000", "pay_date": "2027-04-30", "frequency": "monthly",
                                           "preview_values": {"nic.monthly.LEL": "577"}})
        self.assertEqual(st, 200, r)
        self.assertEqual(r["preview_values_used"], ["nic.monthly.LEL"])
        st, r = self.post("payroll/rates", {"tax_year": "2027-28"})
        self.assertEqual(st, 200)
        self.assertTrue(any(i["item"] == "scot_bands" and i["status"] == "PENDING" for i in r["table"]))
        st, r = self.post("payroll/calc", {"employee": EMP, "gross": "3000", "pay_date": "2026-11-30", "frequency": "monthly"})
        self.assertEqual((st, r["tax_year"], r["rate_warnings"]), (200, "2026-27", []))


if __name__ == "__main__":
    unittest.main()
