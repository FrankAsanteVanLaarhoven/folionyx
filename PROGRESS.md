# Folionyx engine — build progress

Updated after each phase. Run the tests with `python3 -m unittest discover -s app/tests -t app/tests` from this folder.

| Phase | Scope | Status | Tests |
| --- | --- | --- | --- |
| 1 | Checklist renamed to "Switching to Folionyx from Xero/QuickBooks"; Xero/QB CSV importers (CoA, contacts, TB/opening balances, invoices) | ✅ complete | `test_importers.py` |
| 2 | Double-entry ledger, invoices/credit notes, receipts/payments, periods & locking, reports (TB, P&L, BS, GL, aged, VAT 9-box), bank reconciliation | ✅ complete | `test_ledger.py` (11 tests) |
| 3 | Bank statement import (CSV, OFX/QFX, CAMT.053), dedupe, rules, suggestions; Open Banking stub | ✅ complete (live Open Banking calls not built — stub only) | `test_bank.py` (5 tests) |
| 4 | Payroll 2026/27 engine, payslips, payroll journal | ✅ complete (validate against HMRC Basic PAYE Tools per client before live use) | `test_payroll.py` (8 tests) |
| 5 | HMRC MTD VAT / ITSA / RTI (sandbox + mocks, approval gate) | ✅ complete against sandbox/mocks (production needs HMRC recognition; RTI needs vendor ID) | `test_hmrc.py` (8 tests) |
| 6 | Companies House XML gateway filing + public API lookup | ✅ complete against mocks (live filing needs a CH software-filer presenter account) | `test_companies_house.py` (4 tests) |
| 7 | iXBRL (FRC 2026 taxonomy) + CT computation note | ✅ complete (Arelle-clean FRS 102 + FRS 105; CT computation tagging added in phase 8) | `test_ixbrl.py` (5 tests; Arelle test runs when FOLIONYX_ARELLE is set) |
| 8 | CT600 v3 (schema v1.994) XML + GovTalk envelope + IRmark, tagged iXBRL computation (HMRC CT2024 taxonomy), accounts iXBRL attached, Transaction Engine ETS / Test in Live via mocks, Filings page UI | ✅ complete against ETS mocks (CT2025 taxonomy package not obtainable here - periods ending after 31 Mar 2026 blocked until installed; live filing needs HMRC CT recognition + vendor ID) | `test_ct600.py` (9 tests incl. HMRC CIS IRmark samples; Arelle test runs when FOLIONYX_ARELLE is set) |
| 9 | Confirmation statement with changes (SIC, capital, shareholders, email, lawful purpose; director verification statement), registered office (AD01) and PSC forms; identity-verification checks | ✅ complete against mocks (CS01 v1-3 / ConfirmationAndVerificationStatement v1-0, AD01 v2-7, PSC01/PSC07 v1-2, PSC verification statement v1-0 - all XSD-valid; live filing needs a CH presenter account) | `test_cs01_changes.py` (9 tests incl. the CH published CVS example) |
| 10 | CIS300 monthly return, CIS verification (CISrequest), deduction statements; P11D / P11D(b), Class 1A, payrolling-benefits status | ✅ complete against mocks (CIS300 + CISrequest XSD-valid with IRmark, HMRC samples validate; deduction statements; P11D/P11D(b) on HMRC EXB 2025-26 and 2026-27 schemas, reproduces HMRC sample totals; Class 1A 15% confirmed for 2026-27; mandatory payrolling from 6 Apr 2027 applied) | `test_cis_p11d.py` (12 tests incl. HMRC CIS and EXB samples) |
| 11 | 2027/28 payroll rate table by tax year with CONFIRMED / ANNOUNCED / PENDING status; live-run block + approver override | ✅ complete against mocks (2026/27 and 2027/28 tables selected by pay date; every 2027/28 value has a status; PENDING values are empty and never copied from 2026/27; UI warning banner; live run blocked on PENDING unless an approved single-use override supplies the values; 2027-28 FPS/EPS blocked until HMRC's schemas are loaded) | `test_rates_2027.py` (9 tests) |

Full suite (28 November 2026): **89 tests OK** (2 Arelle tests skipped unless `FOLIONYX_ARELLE` is set; 89 OK with Arelle). Everything runs against mocks, HMRC sandbox / test-service formats and the Companies House test gateway format; nothing is sent live.
