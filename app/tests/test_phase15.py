"""Phase 15: compliance automation - calendar via the API, completion tracking, risk, draft reminders behind the approval
gate, penalty estimator, refunds tracker, VAT registration monitor, company secretary, lawful tax-savings optimiser.
EXAMPLE data only; nothing is sent."""
import datetime
import json
import os
import unittest

from apibase import ApiCase
from helpers import WHO
from folionyx import api, approvals
from folionyx.compliance import monitor, optimiser, penalties as P, vatreg
from folionyx import jurisdictions as J

ENTITY = {"country": "GB", "legal_form": "ltd", "size_tier": "small", "year_end": "03-31", "incorporated": "2019-06-12", "vat_stagger": 1,
          "flags": {"vat_registered": False, "employer": True}}


class Base(ApiCase):
    def setUp(self):
        super().setUp()
        self.post("entity", {"entity": ENTITY})

    def sale(self, date, pounds, code="Z"):
        led = self.ledger()
        try:
            p = int(pounds * 100)
            led.post_journal(date, "EXAMPLE sale", [{"account": "1200", "debit": p}, {"account": "4000", "credit": p, "vat_code": code, "vat_role": "net", "vat_side": "S"}],
                             "EXAMPLE/sales.csv", WHO)
        finally:
            led.close()


class Calendar(Base):
    def test_calendar_mark_done_and_risk(self):
        cal = self.get("compliance/calendar", {"from": "2025-12-01", "to": "2026-12-31"})[1]
        ch = [i for i in cal["items"] if i["obligation"] == "ch_accounts" and i["period_end"] == "2026-03-31"][0]
        self.assertEqual(ch["due"], "2026-12-31")
        self.assertIn("2026-12-30", ch["reminders"])
        r = monitor.assess(None, J.validate_entity(ENTITY), "2026-12-29")
        top = [i for i in r["items"] if i["obligation"] == "ch_accounts"][0]
        self.assertEqual(top["risk_band"], "high")
        self.post("compliance/mark", {"key": ch["key"], "obligation": "ch_accounts", "period_end": ch["period_end"], "due": ch["due"], "done_on": "2027-01-15"})
        cal = self.get("compliance/calendar", {"from": "2025-12-01", "to": "2026-12-31"})[1]
        self.assertEqual([i for i in cal["items"] if i["key"] == ch["key"]][0]["done"]["late"], 1)
        with self.assertRaises(api.ApiError):
            self.post("compliance/mark", {"key": "x", "obligation": "x", "period_end": "2026-01-01", "approval_ref": "APR-NOPE"})
        q = self.get("compliance/quarters", {"year": "2026"})[1]
        self.assertTrue(any(i["obligation"] == "ch_accounts" for i in q["quarters"]["Q4"]))

    def test_reminders_are_drafts_and_sending_needs_approval(self):
        self.post("cosec/add", {"register": "directors", "entry": {"name": "EXAMPLE Director", "email": "director@example.invalid", "appointed": "2019-06-12"}, "source_document": "EXAMPLE consent"})
        out = self.post("compliance/reminders/build", {"today": "2026-12-17"})[1]
        ch = [d for d in out["drafted"] if d["key"].startswith("ch_accounts")]
        self.assertEqual(ch[0]["offset_days"], 14)
        self.assertEqual(len(ch), 1)                                    # only the most urgent arrived reminder
        again = self.post("compliance/reminders/build", {"today": "2026-12-17"})[1]
        self.assertFalse([d for d in again["drafted"] if d["key"].startswith("ch_accounts")])
        row = [r for r in out["outbox"] if r["key"].startswith("ch_accounts")][0]
        self.assertEqual(row["status"], "draft")
        self.assertEqual([x["role"] for x in row["recipients"]], ["client", "director"])
        with self.assertRaises(api.ApiError):
            self.post("compliance/reminders/status", {"id": row["id"], "status": "sent_manually"})
        a = self.post("compliance/reminders/request-approval", {"id": row["id"]})[1]
        self.assertEqual(a["item_type"], "Client reminder (outgoing message)")
        with self.assertRaises(api.ApiError):
            self.post("compliance/reminders/status", {"id": row["id"], "status": "sent_manually"})
        self.approve(a["approval_ref"])
        self.assertEqual(self.post("compliance/reminders/status", {"id": row["id"], "status": "sent_manually"})[1]["status"], "sent_manually")
        self.assertEqual(self.mock.calls, [])                         # nothing went over the network


class Penalties(unittest.TestCase):
    def test_companies_house(self):
        self.assertEqual(P.estimate("uk_ch_accounts_private", due="2026-12-31", filed="2027-01-20")["amount"], "150.00")
        self.assertEqual(P.estimate("uk_ch_accounts_private", due="2026-12-31", filed="2027-02-15")["amount"], "375.00")
        self.assertEqual(P.estimate("uk_ch_accounts_private", due="2026-12-31", filed="2027-08-01", late_last_year=True)["amount"], "3000.00")
        self.assertEqual(P.estimate("uk_ch_accounts_public", due="2026-09-30", filed="2026-10-15")["amount"], "750.00")

    def test_ct600_vat_paye_sa(self):
        self.assertEqual(P.estimate("uk_ct600", due="2027-03-31", filed="2027-04-02")["amount"], "200.00")
        self.assertEqual(P.estimate("uk_ct600", due="2027-03-31", filed="2027-10-05", unpaid_tax=10000)["amount"], "1400.00")
        self.assertEqual(P.estimate("uk_ct600", due="2027-03-31", filed="2027-04-02", late_three_in_a_row=True)["amount"], "1000.00")
        self.assertEqual(P.estimate("uk_vat_late_submission", due="2027-05-07", filed="2027-05-10", points_before=3)["amount"], "200.00")
        self.assertEqual(P.estimate("uk_vat_late_submission", due="2027-05-07", filed="2027-05-10", points_before=0)["amount"], "0.00")
        self.assertEqual(P.estimate("uk_vat_late_payment", due="2027-05-07", paid="2027-05-20", amount=5000)["amount"], "0.00")
        self.assertEqual(P.estimate("uk_vat_late_payment", due="2027-05-07", paid="2027-05-30", amount=5000)["amount"], "150.00")
        self.assertEqual(P.estimate("uk_paye_late", employees=12)["amount"], "200.00")
        self.assertEqual(P.estimate("uk_paye_late", employees=12, first_failure_in_year=True)["amount"], "0.00")
        self.assertEqual(P.estimate("uk_sa_late", due="2027-01-31", filed="2027-02-10")["amount"], "100.00")

    def test_us_and_ca(self):
        self.assertEqual(P.estimate("us_6651", due="2027-04-15", filed="2027-07-20", tax_due=10000)["amount"], "2000.00")
        self.assertEqual(P.estimate("us_6651", due="2027-04-15", filed="2028-04-20", tax_due=10000)["amount"], "2500.00")   # capped at 25%
        self.assertEqual(P.estimate("ca_info_return_late", due="2027-02-28", filed="2027-04-30", slips=30)["amount"], "610.00")   # 61 days x $10
        self.assertEqual(P.estimate("ca_info_return_late", due="2027-02-28", filed="2027-03-05", slips=3)["amount"], "100.00")

    def test_every_rule_cites_a_known_source(self):
        src = J.sources()
        for rid, r in P.RULES.items():
            self.assertTrue(r["source"] in src or r["source"].startswith("SOURCES#"), rid)
        self.assertEqual(P.estimate("no_such_rule")["status"], "PENDING")


class VatRegistration(Base):
    def test_uk_rolling_12_month_test_from_the_ledger(self):
        self.post("year/add", {})
        for m in range(4, 13):
            self.sale("2025-%02d-15" % m, 8000)
        for m in range(1, 4):
            self.sale("2026-%02d-15" % m, 8000)
        self.sale("2026-03-20", 8000, code="E")                        # exempt: not taxable turnover
        r = self.get("vatreg/uk", {"as_of": "2026-03-31"})[1]
        self.assertEqual(r["current_rolling_12_pence"], 9600000)
        self.assertEqual(r["result"], "must register")
        self.assertEqual(r["went_over_in"], "2026-03")
        self.assertEqual(r["register_by"], "2026-04-30")
        self.assertEqual(r["effective_date"], "2026-05-01")
        a = self.post("vatreg/request-approval", {"as_of": "2026-03-31"})[1]
        self.assertEqual(a["item_type"], "VAT registration application")

    def test_forward_look_and_not_required(self):
        self.sale("2025-06-15", 1000)
        r = self.get("vatreg/uk", {"as_of": "2025-06-30"})[1]
        self.assertEqual(r["result"], "not yet required")
        r = self.get("vatreg/uk", {"as_of": "2025-06-30", "expected_next_30_days": "95000"})[1]
        self.assertEqual((r["result"], r["effective_date"]), ("must register", "2025-06-30"))
        with self.assertRaises(api.ApiError):
            self.post("vatreg/request-approval", {"as_of": "2025-06-30"})

    def test_us_nexus_and_canada(self):
        s = {x["state"]: x for x in vatreg.us_nexus({"US-CA": {"sales": 600000}, "US-NY": {"sales": 600000, "transactions": 50}, "US-DE": {"sales": 1}})}
        self.assertEqual(s["US-CA"]["result"], "nexus - register")
        self.assertEqual(s["US-NY"]["result"], "below threshold")      # NY needs both tests
        self.assertEqual(s["US-DE"]["result"], "PENDING")
        self.assertEqual(vatreg.ca_test([5000, 5000, 5000, 5000])["result"], "small supplier")
        self.assertEqual(vatreg.ca_test([1000, 31000, 0, 0])["result"], "must register")


class Refunds(Base):
    def test_vat_repayment_suggested_and_claim_needs_approval(self):
        led = self.ledger()
        try:
            led.post_journal("2025-05-10", "EXAMPLE purchase", [{"account": "5000", "debit": 100000, "vat_code": "S", "vat_role": "net", "vat_side": "P"},
                                                                {"account": "2202", "debit": 20000, "vat_code": "S", "vat_role": "tax", "vat_side": "P"},
                                                                {"account": "1200", "credit": 120000}], "EXAMPLE/bill.pdf", WHO)
        finally:
            led.close()
        sug = self.get("refunds/suggest", {"today": "2025-08-15"})[1]["suggestions"]
        self.assertEqual(sug[0]["kind"], "VAT repayment")
        self.assertEqual(sug[0]["amount"], 20000)
        r = self.post("refunds", sug[0])[1]
        with self.assertRaises(api.ApiError):
            self.post("refunds/move", {"id": r["id"], "status": "claimed"})
        a = self.post("refunds/request-approval", {"id": r["id"]})[1]
        with self.assertRaises(api.ApiError):
            self.post("refunds/move", {"id": r["id"], "status": "claimed", "approval_ref": a["approval_ref"]})
        self.approve(a["approval_ref"])
        self.post("refunds/move", {"id": r["id"], "status": "claimed", "approval_ref": a["approval_ref"]})
        with self.assertRaises(api.ApiError):
            self.post("refunds/move", {"id": r["id"], "status": "received"})        # amount from the bank statement required
        done = self.post("refunds/move", {"id": r["id"], "status": "received", "received_amount": 20000})[1]
        self.assertEqual(done["status"], "received")
        self.assertEqual(self.get("refunds")[1]["received_pence"], 20000)


class CompanySecretary(Base):
    def test_registers_psc_and_idv_checks(self):
        self.post("cosec/add", {"register": "members", "entry": {"name": "EXAMPLE Holder A", "shares": 60, "entered": "2019-06-12"}, "source_document": "EXAMPLE IN01"})
        self.post("cosec/add", {"register": "members", "entry": {"name": "EXAMPLE Holder B", "shares": 40, "entered": "2019-06-12"}, "source_document": "EXAMPLE IN01"})
        d = self.post("cosec/add", {"register": "directors", "entry": {"name": "EXAMPLE Holder A", "appointed": "2019-06-12"}, "source_document": "EXAMPLE consent"})[1]
        f = {x["check"] + ":" + x.get("person", "") for x in self.get("cosec/checks")[1]["findings"]}
        self.assertIn("psc_missing:EXAMPLE Holder A", f)
        self.assertIn("psc_missing:EXAMPLE Holder B", f)
        self.assertIn("director_idv:EXAMPLE Holder A", f)
        self.post("cosec/add", {"register": "psc", "entry": {"name": "EXAMPLE Holder A", "natures_of_control": ["ownership-of-shares-50-to-75-percent"], "notifiable_on": "2019-06-12"}, "source_document": "EXAMPLE PSC notice"})
        self.post("cosec/idv", {"register": "directors", "id": d["id"], "on": "2026-01-10"})
        f = {x["check"] + ":" + x.get("person", "") for x in self.get("cosec/checks")[1]["findings"]}
        self.assertNotIn("psc_missing:EXAMPLE Holder A", f)
        self.assertNotIn("director_idv:EXAMPLE Holder A", f)
        self.assertIn("psc_idv:EXAMPLE Holder A", f)
        self.post("cosec/cease", {"register": "members", "id": 2, "on": "2026-06-01", "source_document": "EXAMPLE stock transfer"})
        with self.assertRaises(api.ApiError):
            self.post("cosec/cease", {"register": "members", "id": 2, "on": "2026-06-02", "source_document": "EXAMPLE"})
        regs = self.get("cosec/registers")[1]
        self.assertEqual(len(regs["members"]["rows"]), 2)              # history kept
        with self.assertRaises(api.ApiError):
            self.post("cosec/add", {"register": "members", "entry": {"name": "EXAMPLE C", "shares": 1, "entered": "2026-01-01"}, "source_document": ""})

    def test_minutes_resolution_and_agm(self):
        m = self.post("cosec/minutes", {"minutes": {"date": "2026-11-29", "chair": "EXAMPLE Director", "present": ["EXAMPLE Director"],
                      "items": [{"title": "Accounts", "discussion": "EXAMPLE", "resolution": "the accounts be approved"}], "key_notes": ["EXAMPLE note"]}})[1]
        self.assertIn("KEY NOTES", m["text"])
        self.assertIn("s248", m["text"])
        self.assertTrue(os.path.exists(os.path.join(self.archive, self.SLUG, m["path"])))
        with self.assertRaises(api.ApiError):                           # never overwritten
            self.post("cosec/minutes", {"minutes": {"date": "2026-11-29", "chair": "X", "present": ["X"], "items": [{"title": "t"}]}})
        with self.assertRaises(api.ApiError):
            self.post("cosec/resolution", {"resolution": {"date": "2026-11-29", "kind": "ordinary", "resolutions": [{"text": "X be removed", "purpose": "remove_director"}]}})
        w = self.post("cosec/resolution", {"resolution": {"date": "2026-11-29", "kind": "special", "resolutions": [{"text": "the articles be amended"}]}})[1]
        self.assertIn("not less than 75%", w["text"])
        with self.assertRaises(api.ApiError):                           # private company: no statutory AGM
            self.post("cosec/agm", {"agm": {"meeting_date": "2027-08-01", "place": "X", "year_end_date": "2027-03-31", "business": ["x"]}})
        self.post("entity", {"entity": dict(ENTITY, legal_form="plc")})
        a = self.post("cosec/agm", {"agm": {"meeting_date": "2027-10-15", "place": "EXAMPLE", "year_end_date": "2027-03-31", "business": ["Accounts"]}})[1]
        self.assertEqual(a["latest_date"], "2027-09-30")
        self.assertTrue(a["warnings"])


class TaxSavings(Base):
    def test_review_eligibility_and_illustrative_saving(self):
        r = self.post("tax/review", {"facts": {"taxable_profit": 150000, "plant_machinery_spend": 20000}})[1]
        ids = [c["id"] for c in r["candidates"]]
        self.assertNotIn("dotas", ids)
        self.assertEqual({x["id"] for x in r["excluded"]}, {"dotas", "gaar", "promoted"})
        aia = [c for c in r["candidates"] if c["id"] == "aia"][0]
        self.assertEqual(aia["eligibility"], "likely")
        # Marginal band: 25% main rate less 3/200 relief -> 26.5% effective on the slice: 20,000 x 26.5% = 5,300
        self.assertEqual(aia["illustrative_ct_saving_gbp"], 5300.0)
        self.assertEqual(aia["source"], "SOURCES#37")
        rd = [c for c in r["candidates"] if c["id"] == "rd_merged"][0]
        self.assertEqual(rd["eligibility"], "needs information")
        for c in r["candidates"]:
            self.assertTrue(c["evidence_required"])
            self.assertTrue(c["source"] in J.sources() or c["source"].startswith("SOURCES#"))

    def test_recommendation_is_an_approval_request(self):
        with self.assertRaises(api.ApiError):
            self.post("tax/recommend", {"relief": "rd_merged", "facts": {}})
        a = self.post("tax/recommend", {"relief": "aia", "facts": {"taxable_profit": 150000, "plant_machinery_spend": 20000}})[1]
        self.assertEqual(a["item_type"], "Tax saving recommendation")
        self.assertEqual(a["decision"], "pending")
        self.assertEqual(a["amount"], 530000)

    def test_other_countries_pending(self):
        self.post("entity", {"entity": {"country": "US", "legal_form": "c_corp", "year_end": "12-31"}})
        r = self.post("tax/review", {"facts": {}})[1]
        self.assertEqual(r["status"], "PENDING")
        self.assertEqual(r["candidates"], [])


class PenaltyExposureAndPortfolio(Base):
    def test_risk_items_carry_penalty_exposure(self):
        e = J.validate_entity(ENTITY)
        r = monitor.assess(None, e, "2027-02-15")
        ch = [i for i in r["items"] if i["obligation"] == "ch_accounts" and i["period_end"] == "2026-03-31"][0]
        self.assertTrue(ch["overdue"])
        self.assertEqual(ch["penalty_estimate"]["amount"], "375.00")     # 31 Dec -> 15 Feb: 1-3 months late, private company
        self.assertEqual(ch["penalty_estimate"]["source"], "uk_ch_penalties")
        r = monitor.assess(None, e, "2026-12-01")
        ct = [i for i in r["items"] if i["obligation"] == "ct600"][0]
        self.assertEqual((ct["penalty_estimate"]["amount"], ct["penalty_estimate"]["basis"]), ("200.00", "if filed one day late"))

    def test_portfolio_overview(self):
        out = api.get(self.archive, "/api/compliance/overview", {"today": ["2026-12-20"]}, 0)[1]
        row = [c for c in out["clients"] if c["slug"] == self.SLUG][0]
        self.assertEqual(row["status"], "ok")
        self.assertIn("risk", row)
        self.assertEqual(row["vat_registration"]["result"], "not yet required")


class Tracking(unittest.TestCase):
    def test_nothing_before_tracking_starts_and_conditional_capped(self):
        e = J.validate_entity(dict(ENTITY))
        e["tracking_from"] = "2026-11-29"
        r = monitor.assess(None, e, "2026-11-29")
        self.assertFalse([i for i in r["items"] if i["due"] < "2026-11-29"])
        eps = [i for i in r["items"] if i["obligation"] == "eps"]
        self.assertTrue(eps and all(i["risk"] <= 40 for i in eps))


if __name__ == "__main__":
    unittest.main()
