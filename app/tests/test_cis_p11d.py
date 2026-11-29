"""Phase 10: CIS300, CIS verification, deduction statements, P11D / P11D(b). EXAMPLE data only; nothing is sent."""
import os
import unittest

from apibase import ApiCase, Env
from folionyx.hmrc import cis, p11d

HERE = os.path.dirname(os.path.abspath(__file__))
CON = {"utr": "2325648152", "accounts_office_ref": "123PP87654321", "paye_ref": "123/R229", "name": "EXAMPLE Build Ltd"}
SUBS = [{"trading_name": "EXAMPLE Foundations", "utr": "1234567890", "nino": "RN000003C", "rate": 30, "verification_number": "V1234567890A",
         "gross": 200000, "materials": 50000},
        {"forename": "SAM", "surname": "EXAMPLE", "utr": "1234567891", "nino": "RN000005A", "rate": 20, "gross": 123456, "materials": 2345},
        {"trading_name": "EXAMPLE Gross Ltd", "utr": "1234567892", "crn": "00000002", "rate": 0, "gross": 500000, "materials": 0}]
DECL = {"employment_status": True, "verification": True}
EMPLOYER = {"name": "EXAMPLE Ltd", "paye_ref": "635/A635"}


def read(*p):
    with open(os.path.join(HERE, "fixtures", *p), encoding="utf-8") as f:
        return f.read()


class CIS(unittest.TestCase):
    def test_hmrc_samples_validate(self):
        for f in ("cis300-valid-irmark.xml", "verification-valid-irmark.xml"):
            v = cis.validate(read("cis", f))
            self.assertTrue(v["ok"], (f, v))

    def test_deductions_and_months(self):
        self.assertEqual(cis.deduction(200000, 50000, 30), 45000)
        self.assertEqual(cis.deduction(123456, 2345, 20), 24222)       # 1211.11 x 20% = 242.222 -> 242.22
        self.assertEqual(cis.deduction(100, 500, 20), 0)
        self.assertEqual(cis.deduction(500000, 0, 0), 0)
        with self.assertRaises(cis.CISError):
            cis.deduction(1, 0, 25)
        self.assertEqual(cis.tax_month("2026-11-28"), ("2026-11-06", "2026-12-05"))
        self.assertEqual(cis.tax_month("2027-01-04"), ("2026-12-06", "2027-01-05"))
        self.assertEqual(cis.deadlines("2026-12-05")["return_due"], "2026-12-19")

    def test_cis300_valid(self):
        x = cis.cis300_xml(CON, "2026-12-05", SUBS, DECL)
        v = cis.validate(x)
        self.assertTrue(v["ok"], v)
        self.assertIn("<TotalPayments>2000.00</TotalPayments>", x)
        self.assertIn("<TotalDeducted>450.00</TotalDeducted>", x)
        self.assertIn("<TotalPayments>1234.00</TotalPayments>", x)     # whole pounds in the schema
        self.assertIn("<UnmatchedRate>yes</UnmatchedRate>", x)
        self.assertIn("<Class>IR-CIS-CIS300MR</Class>", x)
        self.assertIn("<GatewayTest>1</GatewayTest>", x)
        self.assertTrue(cis.validate(cis.cis300_xml(CON, "2026-12-05", [], nil=True, declarations={"inactivity": True}))["ok"])
        tampered = x.replace("<TotalDeducted>450.00</TotalDeducted>", "<TotalDeducted>45.00</TotalDeducted>")
        self.assertFalse(cis.validate(tampered)["ok"])

    def test_cis300_rules(self):
        bad = [lambda: cis.cis300_xml(CON, "2026-12-04", SUBS, DECL),
               lambda: cis.cis300_xml(CON, "2026-12-05", SUBS, {}),
               lambda: cis.cis300_xml(CON, "2026-12-05", [dict(SUBS[0], verification_number=None)], DECL),
               lambda: cis.cis300_xml(CON, "2026-12-05", SUBS, DECL, nil=True),
               lambda: cis.cis300_xml(dict(CON, accounts_office_ref="BAD"), "2026-12-05", SUBS, DECL)]
        for f in bad:
            with self.assertRaises(cis.CISError):
                f()

    def test_verification_request(self):
        x = cis.verify_xml(CON, [{"type": "partnership", "trading_name": "EXAMPLE Partners", "utr": "1234567890", "nino": "RN000004D",
                                  "partnership": {"name": "EXAMPLE & Co", "utr": "0123456789"},
                                  "address": {"lines": ["1 EXAMPLE Street", "Telford"], "postcode": "TF1 1AA", "country": "UK"}},
                                 {"type": "company", "trading_name": "EXAMPLE Gross Ltd", "utr": "1234567892", "crn": "00000002"}])
        self.assertTrue(cis.validate(x)["ok"], cis.validate(x))
        for s in ({"type": "soletrader", "trading_name": "X", "utr": "1234567890"},
                  {"type": "soletrader", "trading_name": "X", "utr": "1234567890", "nino": "TN123456M"},
                  {"type": "company", "trading_name": "X", "utr": "1234567890"}):
            with self.assertRaises(cis.CISError):
                cis.verify_xml(CON, [s])

    def test_statement(self):
        h = cis.deduction_statement_html(CON, "2026-12-05", SUBS[0])
        for txt in ("EXAMPLE Foundations", "V1234567890A", "£2,000.00", "£500.00", "£450.00", "123/R229", "2026-12-05"):
            self.assertIn(txt, h)


SAMPLE_EMP = {"title": "MR", "forename": "TERENCE", "surname": "SMITH", "nino": "RN000001A", "works_no": "1234-ABCD", "director": True,
              "sections": {"F": {"cars": [
                  {"make": "Range Rover HSE", "registered": "1996-11-08", "cc": 4554, "fuel": "D", "co2": None, "list_price": 3335800,
                   "accessories": 21200, "capital_contribution": 0, "private_use_payment": 0, "cash_equivalent": 1242000, "fuel_cash_equivalent": 891700},
                  {"make": "AUDI", "registered": "2019-10-01", "avail_from": "2025-09-01", "avail_to": "2026-04-05", "fuel": "F", "co2": 50,
                   "zero_emission_mileage": 120, "list_price": 2120000, "accessories": 0, "capital_contribution": 0, "private_use_payment": 0,
                   "cash_equivalent": 202000, "fuel_cash_equivalent": 229600}]},
                  "N": {"travel": {"cost": 7500, "made_good": 0, "taxable": 7500}, "home_phone": {"cost": 35000, "made_good": 0, "taxable": 35000}}}}


class P11D(unittest.TestCase):
    def test_hmrc_samples_validate(self):
        for f in ("p11d-sample-2026.xml", "p11db-sample-2026.xml"):
            v = p11d.validate(read("exb", f))
            self.assertTrue(v["ok"], (f, v))

    def test_reproduces_hmrc_2025_26_sample_totals(self):
        x, s = p11d.exb_xml(EMPLOYER, "2025-26", [SAMPLE_EMP])
        self.assertTrue(p11d.validate(x)["ok"], p11d.validate(x))
        self.assertEqual(s["total_benefit"], 2565300)      # HMRC sample: TotalBenefit 25653.00
        self.assertEqual(s["nic_payable"], 384795)         # HMRC sample: NICpayable 3847.95
        self.assertIn('NICsRate="15.00"', x)
        self.assertNotIn("IRmark", x)                      # HMRC: no IRmark on IR-PAYE-EXB
        self.assertIn("<P46CarRecordCount>0</P46CarRecordCount>", x)

    def test_2026_27_schema_payrolled_and_adjustments(self):
        x, s = p11d.exb_xml(EMPLOYER, "2026-27", [SAMPLE_EMP], payrolled=["F"])
        self.assertTrue(p11d.validate(x)["ok"], p11d.validate(x))
        self.assertIn("EXB/26-27/1", x)
        self.assertNotIn("P46Car", x)
        self.assertEqual(s["total_benefit"], 0)
        self.assertTrue(any("payrolled" in n for n in s["notes"]))
        self.assertEqual((s["class1a_rate"], s["class1a_rate_status"]), ("15.00", "CONFIRMED"))
        x, s = p11d.exb_xml(EMPLOYER, "2026-27", [SAMPLE_EMP], adjustments={"amount_not_due": ("EXAMPLE made good", 100000)})
        self.assertTrue(p11d.validate(x)["ok"], p11d.validate(x))
        self.assertEqual(s["adjusted_total"], 2465300)
        self.assertIn('AdjustmentRequired="yes"', x)

    def test_p11db_only_and_rules(self):
        x, s = p11d.exb_xml(EMPLOYER, "2026-27", [])
        self.assertTrue(p11d.validate(x)["ok"])
        self.assertIn("are not due", x)
        with self.assertRaises(p11d.P11DError):
            p11d.exb_xml(EMPLOYER, "2027-28", [SAMPLE_EMP])            # no 2027-28 schema yet; cars/medical payrolled anyway
        bad = dict(SAMPLE_EMP, sections={"F": {"cars": [dict(SAMPLE_EMP["sections"]["F"]["cars"][1], zero_emission_mileage=None)]}})
        with self.assertRaises(p11d.P11DError):
            p11d.exb_xml(EMPLOYER, "2026-27", [bad])
        self.assertEqual(p11d.nic(10037, "15.00"), 1505)   # 1505.55 -> third decimal 5 rounds down
        self.assertEqual(p11d.nic(10044, "15.00"), 1507)   # 1506.6 -> rounds up

    def test_mandatory_payrolling_constants(self):
        self.assertEqual(p11d.MANDATORY_PAYROLL_FROM, 2028)
        self.assertEqual(set(p11d.MANDATORY_PAYROLL_SECTIONS), {"F", "G", "I"})
        self.assertEqual(p11d.CLASS1A[2028][1], "ANNOUNCED")


class Flow(ApiCase):
    def test_cis300_and_p11d_approval_gate_and_mock_submit(self):
        subs = [{"trading_name": "EXAMPLE Foundations", "utr": "1234567890", "nino": "RN000003C", "rate": 20, "gross": "1000.00", "materials": "200"}]
        st, r = self.post("cis/cis300", {"period_end": "2026-12-05", "subcontractors": subs, "declarations": DECL,
                                          "accounts_office_ref": "123PA00045678", "request_approval": True})
        self.assertEqual(st, 200, r)
        self.assertEqual(r["rows"][0]["deducted"], 16000)
        ref = r["approval"]["approval_ref"]
        st, sv = self.post("cis/statements", {"period_end": "2026-12-05", "subcontractors": subs})
        self.assertTrue(sv["saved"][0].startswith("15-cis/"))
        with self.assertRaises(Exception):
            self.post("cis/submit", {"ref": ref})
        self.approve(ref)
        with Env(HMRC_RTI_SENDER_ID="EXAMPLE-CIS-USER", HMRC_RTI_PASSWORD="EXAMPLE-CIS-PW", HMRC_VENDOR_ID="9999", HMRC_ENV=None):
            st, res = self.post("cis/submit", {"ref": ref})
            self.assertEqual(st, 200)
            self.assertIn("test-transaction-engine", self.mock.calls[-1]["url"])
            with self.assertRaises(Exception):
                self.post("cis/submit", {"ref": ref})
        self.assert_no_secret_on_disk("EXAMPLE-CIS-PW")

        emp = [{"forename": "ALEX", "surname": "EXAMPLE", "nino": "RN000001A", "sections": {"I": {"cost": "900", "made_good": "0", "cash_equivalent": "900"}}}]
        st, r = self.post("p11d/prepare", {"tax_year": "2026-27", "employees": emp, "request_approval": True})
        self.assertEqual(st, 200, r)
        self.assertEqual(r["summary"]["nic_payable"], 13500)
        ref = r["approval"]["approval_ref"]
        self.approve(ref)
        with Env(HMRC_RTI_SENDER_ID="EXAMPLE-CIS-USER", HMRC_RTI_PASSWORD="EXAMPLE-CIS-PW", HMRC_VENDOR_ID="9999", HMRC_ENV=None):
            st, res = self.post("p11d/submit", {"ref": ref})
            self.assertEqual(st, 200)
            self.assertIn("IR-PAYE-EXB", self.mock.calls[-1]["body"])
        self.assert_no_secret_on_disk("EXAMPLE-CIS-PW")


if __name__ == "__main__":
    unittest.main()
