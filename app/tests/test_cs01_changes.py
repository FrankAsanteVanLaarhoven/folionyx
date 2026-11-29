"""Phase 9: confirmation statement with changes, AD01, PSC forms, identity-verification checks. EXAMPLE data only."""
import os
import unittest
import xml.etree.ElementTree as ET

from apibase import ApiCase, Env
from folionyx import api, companies_house as ch

COMP = {"number": "00000001", "name": "EXAMPLE Filing Ltd"}
DIR = {"title": "MR", "forename": "ALEX", "surname": "EXAMPLE", "dob": "1980-02-03", "personal_code": "EXA12345678"}
CHANGES = {"sic_codes": ["62020", "69201"],
           "statement_of_capital": [{"currency": "GBP", "total_unpaid": 0, "shares": [
               {"share_class": "ORDINARY", "prescribed_particulars": "EXAMPLE: one vote per share, full dividend and capital rights.",
                "num_shares": 100, "aggregate_nominal": "100"},
               {"share_class": "PREFERENCE", "prescribed_particulars": "EXAMPLE: no votes, fixed 5% dividend.",
                "num_shares": 50, "aggregate_nominal": "0.5"}]}],
           "shareholdings": [{"share_class": "ORDINARY", "number_held": 100, "transfers": [{"date": "2026-05-01", "number": 25}],
                              "shareholders": [{"surname": "EXAMPLE", "forename": "ALEX"}]},
                             {"share_class": "PREFERENCE", "number_held": 50, "shareholders": [{"name": "EXAMPLE HOLDINGS LIMITED"}]}]}
PSC = {"forename": "ALEX", "surname": "EXAMPLE", "dob": "1980-02-03", "nationality": "British", "country_of_residence": "England",
       "natures_of_control": ["OWNERSHIPOFSHARES_75TO100PERCENT", "VOTINGRIGHTS_75TO100PERCENT"], "personal_code": "EXA12345678",
       "residential_address": {"premise": "2", "street": "EXAMPLE Road", "post_town": "London", "postcode": "N1 1AA", "country": "GB-ENG"}}
CH = "{http://xmlgw.companieshouse.gov.uk}"


def form(xml):
    root = ET.fromstring(xml.encode())
    return root.find(".//{http://xmlgw.companieshouse.gov.uk/Header}Form")[0]


class Forms(unittest.TestCase):
    def ok(self, xml):
        v = ch.validate(xml)
        self.assertTrue(v["ok"], v)
        return v

    def test_cs01_with_changes_and_verification(self):
        x = ch.confirmation_statement_submission(COMP, "2026-11-20", 1, registered_email="filing@example.com", changes=CHANGES, directors=[dict(DIR)])
        v = self.ok(x)
        self.assertIn("ConfirmationAndVerificationStatement validates", " ".join(v["notes"]))
        f = form(x)
        self.assertEqual([e.text for e in f.iter(CH + "SICCode")], ["62020", "69201"])
        self.assertEqual(f.find(CH + "StatementOfCapital/" + CH + "Capital/" + CH + "TotalNumberOfIssuedShares").text, "150")
        self.assertEqual(f.find(CH + "StatementOfCapital/" + CH + "Capital/" + CH + "TotalAggregateNominalValue").text, "100.5")
        self.assertEqual(f.find(".//" + CH + "CompaniesHousePersonalCode").text, "EXA12345678")
        self.assertEqual(f.find(CH + "AcceptLawfulPurposeStatement").text, "true")
        self.assertIn("FormIdentifier>ConfirmationStatement</", x)

    def test_cs01_changes_without_directors_uses_v1_3(self):
        v = self.ok(ch.confirmation_statement_submission(COMP, "2026-11-20", 1, changes={"sic_codes": ["62020"]}))
        self.assertIn("ConfirmationStatement-v1-3", " ".join(v["notes"]))

    def test_cs01_rejects_bad_input(self):
        for kw in ({"changes": {"sic_codes": ["1", "2", "3", "4", "5"]}}, {"changes": {"sic_codes": ["ABCDE"]}},
                   {"directors": [dict(DIR, personal_code="")]}, {"directors": [dict(DIR, personal_code="SHORT")]},
                   {"registered_email": "not-an-email"},
                   {"changes": {"shareholdings": [{"share_class": "A", "number_held": 1, "shareholders": []}]}}):
            with self.assertRaises(ch.CHError):
                ch.confirmation_statement_submission(COMP, "2026-11-20", 1, **kw)

    def test_companies_house_published_example_validates(self):
        from lxml import etree as LX
        here = os.path.dirname(os.path.abspath(__file__))
        doc = LX.parse(os.path.join(here, "fixtures", "ch", "ex-ConfirmationAndVerificationStatement.xml"))
        f = doc.find(".//{http://xmlgw.companieshouse.gov.uk}ConfirmationAndVerificationStatement")
        sch = LX.XMLSchema(LX.parse(os.path.join(ch.DATA, "forms", "ConfirmationAndVerificationStatement-v1-0.xsd")))
        self.assertTrue(sch.validate(f), sch.error_log)

    def test_ad01(self):
        x = ch.registered_office_submission(COMP, {"premise": "1", "street": "EXAMPLE Street", "post_town": "London", "postcode": "EC1A 1AA",
                                                   "country": "GB-ENG"}, 2)
        self.ok(x)
        self.assertEqual(form(x).find(CH + "AcceptAppropriateOfficeAddressStatement").text, "true")
        with self.assertRaises(ch.CHError):
            ch.registered_office_submission(COMP, {"premise": "1", "post_town": "London"}, 2)
        with self.assertRaises(ch.CHError):
            ch.registered_office_submission(COMP, {"premise": "1", "post_town": "Paris", "postcode": "75001", "country": "FRA"}, 2)

    def test_psc_forms(self):
        self.ok(ch.psc_notification_submission(COMP, dict(PSC), "2026-11-25", 3))
        self.ok(ch.psc_notification_submission(COMP, dict(PSC, personal_code=""), "2026-11-25", 3))   # code may follow within 14 days
        x = ch.psc_cessation_submission(COMP, dict(PSC), "2026-11-25", 4)
        self.ok(x)
        self.assertEqual(form(x).find(".//" + CH + "Month").text, "2")
        self.ok(ch.psc_verification_submission(COMP, dict(PSC), 5))
        with self.assertRaises(ch.CHError):
            ch.psc_notification_submission(COMP, dict(PSC, natures_of_control=["OWNS_IT_ALL"]), "2026-11-25", 3)
        with self.assertRaises(ch.CHError):
            ch.psc_verification_submission(COMP, dict(PSC, personal_code=""), 5)

    def test_idv_rules(self):
        r = ch.idv_check("2026-11-20", [{"forename": "ALEX", "surname": "EXAMPLE"}, {"surname": "CORP", "corporate": True}, dict(DIR)],
                         [{"surname": "EXAMPLE", "is_director": True}, {"surname": "OTHER", "dob": "1970-06-01"}, dict(PSC)])
        self.assertEqual(len(r["blockers"]), 1)
        self.assertIn("ALEX EXAMPLE", r["blockers"][0])
        self.assertTrue(any("2026-12-04" in w for w in r["warnings"]))
        self.assertTrue(any("birth month" in w for w in r["warnings"]))
        self.assertTrue(any("Corporate director" in n for n in r["notes"]))


class CS01Flow(ApiCase):
    def test_cs01_blocked_until_directors_verified_then_mock_submit(self):
        q = {"review_date": "2026-11-20", "registered_email": "filing@example.com", "changes": CHANGES}
        st, r = self.post("ch/cs01", dict(q, officers=[{"forename": "ALEX", "surname": "EXAMPLE"}], request_approval=True))
        self.assertEqual(st, 400)
        self.assertTrue(r["identity_verification"]["blockers"])
        st, r = self.post("ch/cs01", dict(q, directors=[dict(DIR)], request_approval=True))
        self.assertEqual(st, 200, r)
        self.assertIn("changes: sic_codes, statement_of_capital, shareholdings, registered_email", r["approval"]["description"]
                      if "description" in r["approval"] else self.ledger_desc(r["approval"]["approval_ref"]))
        ref = r["approval"]["approval_ref"]
        with self.assertRaises(Exception):
            self.post("ch/submit", {"ref": ref})
        self.approve(ref)
        with Env(CH_PRESENTER_ID="EXAMPLE-PRESENTER", CH_PRESENTER_AUTH="EXAMPLE-PAUTH", CH_AUTH_CODE_00000001="ZQ9X7W", CH_ENV=None):
            st, res = self.post("ch/submit", {"ref": ref})
            self.assertEqual(st, 200)
            body = self.mock.calls[-1]["body"]
            self.assertIn("<GatewayTest>1</GatewayTest>", body)
            self.assertIn("ConfirmationAndVerificationStatement", body)
            with self.assertRaises(Exception):
                self.post("ch/submit", {"ref": ref})
        self.assert_no_secret_on_disk("EXAMPLE-PAUTH")
        self.assert_no_secret_on_disk("ZQ9X7W")

    def ledger_desc(self, ref):
        led = self.ledger()
        try:
            return led.conn.execute("SELECT description FROM approvals WHERE approval_ref=?", (ref,)).fetchone()[0]
        finally:
            led.close()

    def test_ad01_and_psc_routes_request_separate_approvals(self):
        refs = []
        for sub, d, item in (("ch/ad01", {"address": {"premise": "1", "post_town": "London", "postcode": "EC1A 1AA"}}, "Companies House registered office change (AD01)"),
                             ("ch/psc01", {"psc": PSC, "notification_date": "2026-11-25"}, "Companies House PSC notification (PSC01)"),
                             ("ch/psc07", {"psc": PSC, "cessation_date": "2026-11-25"}, "Companies House PSC cessation (PSC07)"),
                             ("ch/pscverify", {"psc": PSC}, "Companies House PSC verification statement")):
            st, r = self.post(sub, dict(d, request_approval=True))
            self.assertEqual(st, 200, r)
            self.assertTrue(r["validation"]["ok"], r["validation"])
            refs.append(r["approval"]["approval_ref"])
            led = self.ledger()
            try:
                self.assertEqual(led.conn.execute("SELECT item_type FROM approvals WHERE approval_ref=?", (refs[-1],)).fetchone()[0], item)
            finally:
                led.close()
        self.assertEqual(len(set(refs)), 4)
        self.assertFalse(any("xmlgw" in c["url"] for c in self.mock.calls))
        with self.assertRaises(api.ApiError):
            self.post("ch/ad01", {"address": {"premise": "1"}})


if __name__ == "__main__":
    unittest.main()
