"""Phase 13: jurisdiction-plugin engine - packs as data, entity model, due-date rules, client creation with an entity."""
import datetime
import json
import os
import shutil
import tempfile
import unittest

import helpers  # noqa: F401  (sets sys.path)
from folionyx import api
from folionyx import jurisdictions as J
from folionyx.jurisdictions import dates as D
from folionyx.compliance import obligations as O

d = datetime.date


def ent(**kw):
    base = {"country": "GB", "legal_form": "ltd", "size_tier": "small", "year_end": "03-31", "incorporated": "2019-06-12"}
    base.update(kw)
    return J.validate_entity(base)


def due(entity, ob_id, start, end):
    cal = O.calendar(entity, start, end, start)
    return [(i["period_end"], i["due"]) for i in cal["items"] if i["obligation"] == ob_id]


class Packs(unittest.TestCase):
    def test_every_pack_validates_and_cites_known_sources(self):
        self.assertEqual(J.validate_sources(), [])
        for code in J.codes():
            self.assertEqual(J.validate(J.get(code)), [], code)

    def test_coverage(self):
        self.assertEqual(J.get("GB")["level"], "FULL")
        for c in ("US", "CA", "DE", "FR", "IT", "ES", "NL", "PL", "BE", "SE", "IE", "AT", "DK", "RO"):
            self.assertIn(c, J.codes())
        self.assertEqual(set(J.get("US")["subdivisions"]), {"US-DE", "US-CA", "US-NY", "US-TX"})
        self.assertEqual(set(J.get("CA")["subdivisions"]), {"CA-ON", "CA-QC", "CA-BC", "CA-AB"})
        self.assertTrue(J.roadmap()["regions"])

    def test_pending_facts_carry_no_numbers(self):
        for code in J.codes():
            for path, f in J.walk_facts(J.get(code)):
                if f.get("status") == "PENDING":
                    self.assertIsNone(f.get("value"), "%s %s" % (code, path))

    def test_resolve_merges_layers(self):
        r = J.resolve("US", "US-TX")
        self.assertEqual(r["layers"], ["US", "US-TX"])
        self.assertIn("tx_franchise", [o["id"] for o in r["obligations"]])
        self.assertEqual(r["sales_tax_nexus"]["threshold"]["value"], 500000)
        self.assertEqual(J.resolve("DE")["layers"][0], "EU")

    def test_size_classification_two_of_three(self):
        gb = J.get("GB")
        self.assertEqual(J.classify_size(gb, {"turnover": 900000, "balance_sheet": 400000, "employees": 30}, False)["tier"], "micro")
        self.assertEqual(J.classify_size(gb, {"turnover": 20000000, "balance_sheet": 5000000, "employees": 40}, False)["tier"], "small")
        self.assertEqual(J.classify_size(gb, {"turnover": 60000000, "balance_sheet": 30000000, "employees": 300}, False)["tier"], "large")
        self.assertEqual(J.classify_size(gb, {"turnover": 1}, True)["tier"], "listed")

    def test_entity_validation(self):
        e = ent(size_tier="auto", metrics={"turnover": 100000, "balance_sheet": 50000, "employees": 2})
        self.assertEqual(e["size_tier"], "micro")
        self.assertEqual(e["template"], "company")
        self.assertEqual(ent(legal_form="sole_trader")["template"], "individual")
        for bad in ({"country": "ZZ"}, {"country": "GB", "legal_form": "gmbh"}, {"country": "US", "legal_form": "c_corp", "subdivision": "US-FL"},
                    {"country": "GB", "legal_form": "ltd", "year_end": "13-01"}, {"country": "EU", "legal_form": "x"}):
            with self.assertRaises(J.PackError):
                J.validate_entity(bad)


class DueDates(unittest.TestCase):
    def test_add_months_and_month_end(self):
        self.assertEqual(D.add_months(d(2026, 3, 31), 9, "same_or_last"), d(2026, 12, 31))
        self.assertEqual(D.add_months(d(2026, 8, 31), 6, "same_or_last"), d(2027, 2, 28))
        self.assertEqual(D.roll(d(2027, 5, 15), "next_business_day"), d(2027, 5, 17))   # Saturday -> Monday

    def test_uk_dates(self):
        e = ent(vat_stagger=1, flags={"vat_registered": True})
        self.assertIn(("2026-03-31", "2026-12-31"), due(e, "ch_accounts", "2026-01-01", "2027-12-31"))
        self.assertIn(("2026-03-31", "2027-01-01"), due(e, "ct_payment", "2026-01-01", "2027-12-31"))
        self.assertIn(("2026-03-31", "2027-03-31"), due(e, "ct600", "2026-01-01", "2027-12-31"))
        self.assertIn(("2027-03-31", "2027-05-07"), due(e, "vat_return", "2027-01-01", "2027-12-31"))
        self.assertIn(("2027-06-12", "2027-06-26"), due(e, "cs01", "2027-01-01", "2027-12-31"))
        plc = ent(legal_form="plc")
        self.assertIn(("2026-03-31", "2026-09-30"), due(plc, "ch_accounts_plc", "2026-01-01", "2026-12-31"))
        self.assertEqual(due(ent(), "vat_return", "2027-01-01", "2027-12-31"), [])    # not VAT registered

    def test_us_and_ca_dates(self):
        cal_year = J.validate_entity({"country": "US", "legal_form": "c_corp", "year_end": "12-31"})
        self.assertIn(("2026-12-31", "2027-04-15"), due(cal_year, "f1120", "2027-01-01", "2027-12-31"))
        june = J.validate_entity({"country": "US", "legal_form": "c_corp", "year_end": "06-30"})
        self.assertIn(("2027-06-30", "2027-09-15"), due(june, "f1120", "2027-01-01", "2027-12-31"))
        listed = J.validate_entity({"country": "US", "legal_form": "c_corp", "year_end": "06-30", "listed": True, "filer_status": "accelerated"})
        self.assertIn(("2027-06-30", "2027-09-13"), due(listed, "f10k", "2027-01-01", "2027-12-31"))
        self.assertIn(("2026-12-31", "2027-02-09"), due(listed, "f10q", "2027-01-01", "2027-12-31"))
        ca = J.validate_entity({"country": "CA", "subdivision": "CA-ON", "legal_form": "ccpc", "year_end": "08-31"})
        # 28 Feb 2027 is a Sunday: the CRA weekend rule (business_day_roll_source) moves it to Monday 1 March
        self.assertIn(("2026-08-31", "2027-03-01"), due(ca, "t2", "2026-09-01", "2027-12-31"))

    def test_pending_and_missing_data_are_reported_not_guessed(self):
        de = J.validate_entity({"country": "DE", "legal_form": J.get("DE")["entity_types"][0]["id"], "year_end": "12-31"})
        cal = O.calendar(de, "2027-01-01", "2027-12-31")
        self.assertEqual(cal["items"], [])
        self.assertTrue(cal["pending"])
        nodate = J.validate_entity({"country": "GB", "legal_form": "ltd"})
        self.assertTrue(O.calendar(nodate, "2027-01-01", "2027-12-31")["needs_data"])


class ClientCreation(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="folionyx-p13-")
        import server
        self.server = server
        self.old = server.ARCHIVE
        server.ARCHIVE = os.path.join(self.root, "archive")
        os.makedirs(server.ARCHIVE)
        for t in ("_client-template", "_individual-template"):
            os.makedirs(os.path.join(server.ARCHIVE, t, "00-intake"))

    def tearDown(self):
        self.server.ARCHIVE = self.old
        shutil.rmtree(self.root, ignore_errors=True)

    def test_create_with_entity_derives_template_and_stores_entity(self):
        code, meta = self.server.create_client("EXAMPLE Sole Trader", "company", {"country": "GB", "legal_form": "sole_trader"})
        self.assertEqual(code, 201)
        self.assertEqual(meta["template"], "individual")
        with open(os.path.join(self.server.ARCHIVE, meta["slug"], "CLIENT.json")) as f:
            self.assertEqual(json.load(f)["entity"]["legal_form"], "sole_trader")
        code, meta = self.server.create_client("EXAMPLE US Inc", "company", {"country": "US", "subdivision": "US-DE", "legal_form": "c_corp", "year_end": "12-31"})
        self.assertEqual(code, 201)
        code, body = self.server.create_client("EXAMPLE Bad", "company", {"country": "GB", "legal_form": "gmbh"})
        self.assertEqual(code, 400)
        self.assertFalse(os.path.exists(os.path.join(self.server.ARCHIVE, "example-bad")))

    def test_entity_can_be_set_before_books(self):
        code, meta = self.server.create_client("EXAMPLE Later Ltd", "company")
        r = api.post(self.server.ARCHIVE, "/api/c/%s/entity" % meta["slug"], {"confirm": True, "who": "EXAMPLE Tester",
                     "entity": {"country": "GB", "legal_form": "ltd", "year_end": "12-31"}}, 0)
        self.assertEqual(r[1]["entity"]["year_end"], "12-31")
        self.assertEqual(api.get(self.server.ARCHIVE, "/api/c/%s/entity" % meta["slug"], {}, 0)[1]["entity"]["country"], "GB")


class PackApi(unittest.TestCase):
    def test_routes(self):
        code, body = api.get("/nonexistent", "/api/packs", {}, 0)
        self.assertEqual(code, 200)
        self.assertIn("GB", [c["code"] for c in body["countries"]])
        self.assertEqual(api.get("/x", "/api/packs/GB", {}, 0)[1]["level"], "FULL")
        self.assertEqual(api.get("/x", "/api/packs/CA-QC/resolved", {}, 0)[1]["layers"], ["CA", "CA-QC"])
        self.assertIn("regions", api.get("/x", "/api/packs/_roadmap", {}, 0)[1])
        with self.assertRaises(api.ApiError):
            api.get("/x", "/api/packs/ZZ", {}, 0)



class Docs(unittest.TestCase):
    def test_architecture_documents_present(self):
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        for name in ("ARCHITECTURE-GLOBAL.md", "OUTCOME-AS-A-SERVICE.md", "AGENT-ROSTER.md", "NEWS-LICENSING.md"):
            self.assertTrue(os.path.isfile(os.path.join(root, "docs", name)), name)
        with open(os.path.join(root, "docs", "AGENT-ROSTER.md"), encoding="utf-8") as f:
            self.assertIn("No agents have been created", f.read())
        with open(os.path.join(root, "SOURCES.md"), encoding="utf-8") as f:
            body = f.read()
        for v in J.sources().values():
            if v.get("how") != "existing SOURCES.md entry":     # earlier entries keep their original wording
                self.assertIn(v["url"], body)


if __name__ == "__main__":
    unittest.main()
