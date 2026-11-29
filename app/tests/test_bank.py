import os
import unittest

from helpers import Books, WHO
from folionyx import bank, openbanking
from folionyx.ledger import LedgerError

CSV = """Date,Description,Reference,Paid out,Paid in,Balance
01/05/2026,EXAMPLE CUSTOMER LTD,EX-1,,1200.00,1200.00
03/05/2026,EXAMPLE BANK CHARGES,FEE,5.00,,1195.00
04/05/2026,EXAMPLE STATIONERY,,24.00,,1171.00
"""
OFX = """OFXHEADER:100
DATA:OFXSGML

<OFX><BANKMSGSRSV1><STMTTRNRS><STMTRS><BANKTRANLIST>
<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20260510<TRNAMT>-12.50<FITID>EX-F1<NAME>EXAMPLE COFFEE</STMTTRN>
<STMTTRN><TRNTYPE>CREDIT<DTPOSTED>20260511<TRNAMT>50.00<FITID>EX-F2<NAME>EXAMPLE REFUND</STMTTRN>
</BANKTRANLIST></STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>
"""
CAMT = """<?xml version="1.0"?><Document xmlns="urn:iso:std:iso:20022:tech:xsd:camt.053.001.08"><BkToCstmrStmt><Stmt>
<Ntry><Amt Ccy="GBP">99.00</Amt><CdtDbtInd>DBIT</CdtDbtInd><Sts><Cd>BOOK</Cd></Sts><BookgDt><Dt>2026-05-12</Dt></BookgDt><AcctSvcrRef>EX-C1</AcctSvcrRef><NtryDtls><TxDtls><RmtInf><Ustrd>EXAMPLE RENT</Ustrd></RmtInf></TxDtls></NtryDtls></Ntry>
<Ntry><Amt Ccy="GBP">10.00</Amt><CdtDbtInd>CRDT</CdtDbtInd><Sts><Cd>PDNG</Cd></Sts><BookgDt><Dt>2026-05-13</Dt></BookgDt><AcctSvcrRef>EX-C2</AcctSvcrRef></Ntry>
</Stmt></BkToCstmrStmt></Document>"""


class BankTests(unittest.TestCase):
    def setUp(self):
        self.b = Books()
        self.led = self.b.led
        self.cust = self.led.add_contact("EXAMPLE Customer Ltd", "customer", WHO)

    def tearDown(self):
        self.b.close()

    def imp(self, name, text):
        return bank.import_statement(self.led, "1200", name, text, WHO, "03-bank-statements/" + name)

    def test_formats_detected_and_parsed(self):
        self.assertEqual(bank.detect_format("a.csv", CSV), "csv")
        self.assertEqual(bank.detect_format("a.qfx", OFX), "ofx")
        self.assertEqual(bank.detect_format("a.xml", CAMT), "camt053")
        t = bank.parse_csv(CSV)
        self.assertEqual([x["amount"] for x in t], [120000, -500, -2400])
        self.assertEqual([x["amount"] for x in bank.parse_ofx(OFX)], [-1250, 5000])
        c = bank.parse_camt053(CAMT)
        self.assertEqual(len(c), 1)            # pending entry skipped
        self.assertEqual(c[0]["amount"], -9900)

    def test_dedupe_on_reimport(self):
        self.imp("s.csv", CSV)
        self.imp("s.ofx", OFX)
        self.imp("s2.ofx", OFX)
        self.imp("s2.csv", CSV)
        self.assertEqual(len(bank.bank_lines(self.led, "1200")), 5)

    def test_suggestion_match_rules_and_reconciliation(self):
        inv = self.led.create_invoice("sales", self.cust, "EX-1", "2026-04-20", "2026-05-20",
                                      [{"description": "EXAMPLE", "account": "4000", "net": "1000", "vat_code": "S"}], "04-sales-invoices/x.md", WHO)
        inv_id = inv["id"] if isinstance(inv, dict) else inv
        self.imp("s.csv", CSV)
        lines = {l["description"]: l for l in bank.bank_lines(self.led, "1200")}
        sug = bank.suggestions(self.led, lines["EXAMPLE CUSTOMER LTD"]["id"])["suggestions"]
        self.assertEqual(sug[0]["type"], "invoice")
        self.assertGreaterEqual(sug[0]["score"], 90)
        bank.match_invoice(self.led, lines["EXAMPLE CUSTOMER LTD"]["id"], inv_id, WHO)
        self.assertEqual(self.led.invoice(inv_id)["outstanding"], 0)
        rule = bank.add_rule(self.led, "EXAMPLE charges", "BANK CHARGES", "6630", WHO, direction="out", vat_code="E")
        rid = rule["id"] if isinstance(rule, dict) else rule
        s2 = bank.suggestions(self.led, lines["EXAMPLE BANK CHARGES"]["id"])["suggestions"]
        self.assertTrue(any(s["type"] == "rule" for s in s2))
        bank.apply_rule(self.led, lines["EXAMPLE BANK CHARGES"]["id"], rid, WHO)
        bank.create_from_line(self.led, lines["EXAMPLE STATIONERY"]["id"], "6340", WHO, vat_code="S")
        self.assertEqual(self.led.balance("2202"), 400)    # VAT-inclusive split: 24.00 = 20.00 + 4.00
        rec = bank.reconciliation(self.led, "1200", "2026-05-31", 117100)
        self.assertTrue(rec["reconciled"], rec)
        self.assertEqual(rec["ledger_balance"], 117100)
        with self.assertRaises(LedgerError):
            bank.ignore_line(self.led, lines["EXAMPLE STATIONERY"]["id"], WHO, "")

    def test_unreconciled_shows_difference(self):
        self.imp("s.csv", CSV)
        rec = bank.reconciliation(self.led, "1200", "2026-05-31", 117100)
        self.assertFalse(rec["reconciled"])
        self.assertEqual(len(rec["unmatched_statement_lines"]), 3)

    def test_open_banking_disabled_without_credentials(self):
        for k in ("TRUELAYER_CLIENT_ID", "TRUELAYER_CLIENT_SECRET", "FOLIONYX_OPENBANKING"):
            os.environ.pop(k, None)
        st = {p["provider"]: p for p in openbanking.status()}
        self.assertEqual(set(st), {"truelayer", "yapily", "gocardless"})
        self.assertFalse(any(p["enabled"] for p in st.values()))
        with self.assertRaises(openbanking.ConnectorDisabled):
            openbanking.connector("truelayer")
        os.environ.update(TRUELAYER_CLIENT_ID="x", TRUELAYER_CLIENT_SECRET="y")
        try:
            self.assertFalse({p["provider"]: p for p in openbanking.status()}["truelayer"]["enabled"])  # also needs FOLIONYX_OPENBANKING=1
        finally:
            os.environ.pop("TRUELAYER_CLIENT_ID"); os.environ.pop("TRUELAYER_CLIENT_SECRET")


if __name__ == "__main__":
    unittest.main()
