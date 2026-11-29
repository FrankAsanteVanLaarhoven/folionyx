# Gap analysis — Folionyx pack vs a full accounting and audit practice suite

Date: 28 November 2026 (Europe/London). Benchmark: what a UK practice running clients on Xero or QuickBooks, plus a practice-management and payroll add-on, would expect to have.

**Status update (Folionyx engine 2.0.0):** Folionyx now has its own engine in `app/folionyx/` — a real double-entry ledger, invoicing, bank statement import and reconciliation, a 2026/27 payroll engine, HMRC MTD VAT / ITSA / RTI and Companies House clients, and iXBRL accounts. All seven build phases are complete and tested (see [PROGRESS.md](PROGRESS.md); 50 automated tests). **What is built is not the same as what is recognised:** live client submissions still need HMRC production approval, an HMRC RTI vendor ID, a Companies House software-filer presenter account and an Open Banking provider contract (section 4). Until those are in place, keep live client books and filings in HMRC-recognised software and use Folionyx in sandbox/test mode or as a parallel run.

Legend: ✅ existed before · ➕ added today · 🔶 partly covered · ⛔ not built (roadmap).

## 1. Coverage matrix

| Area | What a full suite needs | Before today | Now | Where |
| --- | --- | --- | --- | --- |
| Client archive | Numbered per-client folder tree, retention, naming, traceability | ✅ | ✅ + `15-cis`, `aml-kyc`, `software-migration`, payroll `hr-records` | `archive/_client-template/` |
| Individuals (SA) | Separate archive for individuals / sole traders / landlords | ⛔ | ➕ | `archive/_individual-template/` |
| Chart of accounts | FRS 102, FRS 105, IFRS | ✅ | ✅ | `chart-of-accounts/` |
| Chart of accounts | Sole trader / partnership mapped to SA103F, SA105, SA800 (MTD ITSA categories) | ⛔ | ➕ | `chart-of-accounts/sole-trader-partnership.csv` |
| Month-end close | Ordered checklist with owners and approval gate | ✅ | ✅ owners updated for PayrollBot / TaxBot, CIS and VAT links | `checklists/month-end-close.md` |
| Year-end close | Accounts, CT600, CS01, deadlines | ✅ | ✅ owners updated, payroll year-end, director SA hand-off, AIA/asset register step | `checklists/year-end-close.md` |
| Payroll | Payroll run checklist with 2026/27 rates, RTI, AE, statutory pay, NMW check, tax-year end | 🔶 (steps only) | ➕ | `checklists/payroll-run.md` |
| HR | Starter / leaver forms, per-employee HR folder, right-to-work | ⛔ | ➕ | `templates/payroll-starter-form.md`, `payroll-leaver-form.md`, `06-payroll/hr-records/` |
| Self Assessment | SA100/SA800 checklist, deadlines, POA, penalties, MTD ITSA | ⛔ | ➕ | `checklists/self-assessment.md`, `templates/individual-intake.md` |
| VAT | Full VAT return checklist: MTD, schemes (standard, cash, flat rate, annual), DRC, box mapping | 🔶 (section D) | ➕ | `checklists/vat-return.md` |
| CIS | Monthly CIS300, verification, deductions, statements, DRC link | ⛔ | ➕ | `checklists/cis-monthly.md`, `archive/_client-template/15-cis/` |
| Fixed assets | Register + depreciation policy + capital allowances note | 🔶 (step only) | ➕ | `templates/fixed-asset-register.csv`, `templates/depreciation-policy.md` |
| Bank reconciliation | Standard rec template with sign-off | 🔶 (step only) | ➕ | `templates/bank-reconciliation.md` |
| Accruals / prepayments | Schedule with reversal and evidence path | 🔶 | ➕ | `templates/accruals-prepayments-schedule.csv` |
| Aged debtors / creditors | Invoice-level ageing templates | 🔶 | ➕ | `templates/aged-debtors.csv`, `templates/aged-creditors.csv` |
| Management accounts | Pack template with KPIs | ⛔ | ➕ | `templates/management-accounts-pack.md` |
| Engagement | Engagement letter with squad scope table | 🔶 (folder only) | ➕ | `templates/engagement-letter.md` |
| AML / KYC | CDD record per MLR 2017 reg 28, risk assessment, monitoring | 🔶 (retention only) | ➕ | `templates/aml-kyc-cdd.md` |
| Onboarding | Client onboarding checklist end-to-end | ⛔ | ➕ | `checklists/client-onboarding.md` |
| Approvals | Approval log (who approved what, when, how) | 🔶 (checklist lines) | ➕ | `templates/approval-log.csv` |
| Deadlines | Compliance calendar + recurring/relative rules | 🔶 (year-end table) | ➕ | `deadlines/` |
| Switching to Folionyx | Take-on from Xero / QuickBooks into Folionyx, with CSV importers | ⛔ | ➕ | `checklists/switching-to-folionyx-from-xero-quickbooks.md`, `app/folionyx/importers.py` |
| Data protection | UK GDPR policy, access matrix, breach process | ⛔ | ➕ | `policies/DATA-PROTECTION-AND-ACCESS.md` |
| Squad governance | Roles and RACI across all 9 agents | 🔶 (README table) | ➕ | `squad/ROLES-AND-RACI.md`, `squad/squad.json` |
| Software | Name, browser UI to view and operate the pack | ⛔ | ➕ **Folionyx** UI | `app/` |
| Client creation | Create a client from template safely | Manual copy | ➕ UI button with confirmation, never overwrites | `app/server.py` |

## 1a. Folionyx engine (built 28 November 2026; phases 8–11 added the same day)

| Area | Built | Tested | Live use needs |
| --- | --- | --- | --- |
| Double-entry ledger (integer pence, balanced journals, immutable lines, reversals, hash-chained journals, period lock/unlock, audit trail, source-document path on every journal) | ✅ | `test_ledger.py` | — |
| Sales/purchase invoices, credit notes, receipts/payments, multi-currency invoices, aged debtors/creditors | ✅ | `test_ledger.py` | — |
| Reports: trial balance, P&L, balance sheet (FRS 102 / FRS 105 formats), general ledger, VAT 9-box (incl. reverse charge, NI/EU) | ✅ | `test_ledger.py` | — |
| Import from Xero / QuickBooks (chart, contacts, trial balance as opening balances, invoices) | ✅ | `test_importers.py` | — |
| Bank: CSV, OFX/QFX, CAMT.053 import, de-duplication, rules, match suggestions, create/ignore, reconciliation statement | ✅ | `test_bank.py` | — |
| Open Banking feeds (TrueLayer, Yapily, GoCardless BAD) | 🔶 stub only — disabled, no live calls built | `test_bank.py` (disabled state) | Provider contract + credentials; then build and test the live connector |
| Payroll 2026/27: PAYE (rUK/Scotland/Wales, K/BR/D/NT, week1/month1), Class 1 NIC (all letters, directors), student/PG loans, auto-enrolment, SSP, SMP, NMW check, payslips, payroll journal | ✅ | `test_payroll.py` | Parallel-run against HMRC Basic PAYE Tools for each client |
| Payroll 2027/28 rate table by tax year: every item labelled CONFIRMED / ANNOUNCED / PROPOSED / DERIVED / STATUTORY / PENDING with its GOV.UK source; PENDING items are empty (never the 2026/27 value); a live run that needs one is blocked unless a named approver approves an override; UI warning and Rates tab | ✅ | `test_rates_2027.py` | Fill PENDING items as GOV.UK publishes them (Scottish/Welsh bands, Plan 1/4, monthly LEL); RTI 2027-28 schemas and PAYE routines v25 before April 2027 |
| HMRC MTD VAT (obligations, submit, view), ITSA cumulative update, OAuth PKCE, fraud-prevention headers | ✅ sandbox + mocks | `test_hmrc.py` | HMRC production credentials (VAT recognition; ITSA production access) |
| RTI FPS / EPS XML (2026-27 schemas, IRmark, XSD validation) and Transaction Engine submission | ✅ test-service + mocks | `test_hmrc.py` | HMRC RTI recognition and vendor ID; Government Gateway sender credentials |
| Companies House: public API lookup, accounts (iXBRL) and CS01 via XML gateway | ✅ test gateway + mocks | `test_companies_house.py` | CH software-filer presenter account and passing CH's test submissions |
| CS01 with changes (SIC codes, statement of capital, shareholders and transfers, registered email, lawful purpose) and the confirmation-and-verification statement for directors (ConfirmationAndVerificationStatement-v1-0); AD01 registered office (v2-7); PSC01 / PSC07 (v1-2); PSC verification statement (v1-0); identity-verification readiness check | ✅ XSD-valid, test gateway + mocks | `test_cs01_changes.py` | As above |
| iXBRL accounts, FRC 2026 taxonomy, FRS 102 and FRS 105; built-in validator; optional Arelle validation | ✅ Arelle-clean | `test_ixbrl.py` | Ready for testing with Companies House / HMRC |
| Corporation Tax computation (19%/25%, marginal relief, associates, FY split, losses, capital allowances entered manually) | ✅ | `test_ixbrl.py`, `test_ct600.py` | — |
| CT600 (schema v1.994) with GovTalk envelope and IRmark, iXBRL computation tagged with HMRC's CT2024 computational taxonomy (Arelle-clean), iXBRL accounts attached, HMRC validation rules (keys, 1604/1607/1614), External Test Service / Test in Live via mocks | ✅ ETS + mocks | `test_ct600.py` | HMRC CT online-filing recognition and vendor ID; the CT2025 taxonomy package for periods ending after 31 Mar 2026 (install with `app/tools/ctcomp_import.py`) |
| CIS300 monthly return and CIS verification (CISrequest v1-2) with IRmark; deduction calculation; monthly payment and deduction statements | ✅ test service + mocks | `test_cis_p11d.py` | RTI/CIS recognition (vendor ID) and the contractor's Government Gateway credentials |
| P11D and P11D(b) (HMRC EXB schemas 2025-26 and 2026-27), Class 1A at 15%, adjustments, payrolled sections left off; mandatory payrolling of cars, fuel, vans and medical from 6 April 2027 | ✅ test service + mocks | `test_cis_p11d.py` | As RTI; the EXB 2027-28 schema when HMRC publishes it |
| Approval gate: every submission needs a named human approver for the exact payload (sha256), single use, logged to `approval-log.csv` | ✅ | `test_hmrc.py`, `test_companies_house.py` | — |
| DEMO client "DEMO (example data)", every record labelled EXAMPLE | ✅ | rebuilt on every release | — |

## 2. Where Folionyx now beats Xero / QuickBooks out of the box

- **Approval gate everywhere**: every filing, payment and submission is gated on a logged client-or-Frank approval (`approval-log.csv`). Xero/QuickBooks let any user with rights submit.
- **Source-document traceability rule**: every ledger line must point to an archive path.
- **UK practice compliance in one place**: retention (incl. OSS 10-year, NMW, AE), AML/CDD, GDPR access matrix, engagement letters — normally spread over separate practice-management tools.
- **Payroll + CIS + SA + company work under one squad**, with explicit RACI and hand-offs (PayrollBot → TaxBot for director P60/P11D; CIS deductions suffered → SA).
- **Framework-correct charts** (FRS 105 Section C, FRS 102 Format 1, IAS 1, SA103F).
- **Tamper-evident books**: journal lines cannot be edited or deleted (database triggers); corrections are reversals; journals are hash-chained.
- **Accounts → iXBRL → Companies House in one place**, validated against the FRC 2026 taxonomy, instead of a separate tagging product.
- **Credentials never stored**: HMRC tokens are kept in memory only; RTI and Companies House credentials are read from environment variables at the moment of submission and never written to the archive.

## 1b. Global compliance (phases 13–16, 29 November 2026)

Jurisdiction packs as data (UK full; US + 4 states, Canada + 4 provinces, EU-12 as data with deadlines PENDING), entity model, obligations calendar, risk, reminders (drafts), penalty estimator, company secretary, refunds, VAT registration monitor, tax-savings optimiser (UK) and news. See PROGRESS.md rows 13–16 and docs/.

## 3. Still missing (roadmap)

| Gap | Why it matters | Next step |
| --- | --- | --- |
| ⛔ HMRC production recognition (MTD VAT, MTD ITSA) and RTI vendor ID | Without them Folionyx can only talk to HMRC's sandbox / test service | Frank registers and completes HMRC's testing (section 4) |
| ⛔ Companies House software-filer approval | Live accounts / CS01 filing | Apply for a presenter account, pass CH test submissions |
| ⛔ Live Open Banking feeds | Automatic bank feeds like Xero/QBO | Sign a provider contract (TrueLayer or Yapily), then build the live connector against its sandbox |
| 🔶 CT2025 computational taxonomy package | CT600s for periods ending after 31 March 2026 need it; the hmrc.gov.uk download now redirects to the web archive and fails | Install it with `app/tools/ctcomp_import.py` once obtained from HMRC (SDST) |
| ⛔ EYU, payrolled-benefits FPS fields (2027-28 RTI), NI workplace postcode fields, CIS deductions posted to the ledger automatically | Remaining payroll/CIS items | Build with the RTI 2027-28 schemas; CIS journals after the first CIS client |
| ⛔ Multi-user login | Practice security | UI is local-only (127.0.0.1); add authentication before any shared deployment |
| ⛔ Client portal / e-signature | Engagement letters, approvals | Use a portal product; store signed PDFs in `01-permanent/` |
| 🔶 Audit methodology (ISA (UK) planning, materiality, sampling templates) | ForensicBot work | Add `templates/audit/` when the first audit engagement arrives |
| 🔶 Budget / forecast workbook | ForecastBot | Add a 3-statement forecast template |
| 🔶 Charity (SORP), LLP SORP, trust (SA900) variants | Other entity types | Add if such clients are taken on |
| ⛔ US / Canada / EU filing connectors (IRS MeF, state e-file, CRA, EU tax portals, KSeF / SDI / Peppol) | Non-UK packs are calendar and workpapers only | Approve the e-invoicing and filing connectors one country at a time (see docs/AGENT-ROSTER.md: EInvoicingBot) |
| 🔶 EU-12 CIT / VAT / accounts deadlines, local GAAP, US 8-K rule, NY rates, CA GST/HST periods and payroll remittances | PENDING in the packs, so those obligations are not calculated | Research from official sources, then update `app/tools/build_packs.py` |
| 🔶 SLA report page | Outcome-as-a-service evidence | Data is recorded (completion, approvals, audit); build the report |
| 🔶 Bank-holiday calendars | UK / EU due dates are not moved for holidays | Add official holiday lists per country |
| 🔶 Licensed news connectors | FT, Bloomberg, Law360, LexisNexis, Argus, Platts, Gulf News, Nikkei, SCMP | Licence first, then build to each vendor's API specification |
| 🔶 OSS returns | EU sellers | Extend VAT checklist and reports when needed |
| 🔶 2027/28 PENDING payroll items and RTI 2027-28 schemas | Needed from 6 April 2027 | Fill Scottish/Welsh bands, Plan 1/4 thresholds and the monthly LEL when published; bundle the RTI 2027-28 schemas and the v25 PAYE routines |

## 4. What Frank must register before live use

All credentials go in environment variables only — never in files or chat.

| Registration | Where | Gives you | Folionyx env vars |
| --- | --- | --- | --- |
| HMRC Developer Hub account + sandbox application (VAT (MTD), Obligations, Self Employment Business, Test Fraud Prevention Headers APIs) | developer.service.hmrc.gov.uk | Client ID / secret for sandbox testing | `HMRC_CLIENT_ID`, `HMRC_CLIENT_SECRET` |
| HMRC production credentials (MTD VAT software recognition; MTD ITSA production access) | Developer Hub "request production credentials" after sandbox testing and fraud-header checks | Live VAT / ITSA submissions | same, plus `HMRC_ENV=production` and `HMRC_ALLOW_PRODUCTION=1` |
| HMRC RTI recognition (Software Development Support Team test service) | SDSTeam@hmrc.gov.uk / RTI developer pages | Vendor ID for FPS/EPS | `HMRC_VENDOR_ID` |
| Government Gateway user ID for each employer (or agent) | gov.uk | RTI sender credentials | `HMRC_RTI_SENDER_ID`, `HMRC_RTI_PASSWORD` |
| HMRC CT online filing: the same vendor ID, plus the company's (or agent's) Government Gateway CT credentials | HMRC SDST | CT600 to ETS / Test in Live | `HMRC_CT_SENDER_ID`, `HMRC_CT_PASSWORD`, `HMRC_VENDOR_ID`; Test in Live `HMRC_CT_TEST_IN_LIVE=1` |
| Companies House software-filer presenter account and test submissions | Companies House XML gateway (software filing) | Presenter ID and authentication code | `CH_PRESENTER_ID`, `CH_PRESENTER_AUTH`, per company `CH_AUTH_CODE_<NUMBER>`; live: `CH_ENV=live`, `CH_ALLOW_LIVE=1` |
| Companies House Public Data API key | developer.company-information.service.gov.uk | Company lookups | `CH_API_KEY` |
| Open Banking provider contract (TrueLayer or Yapily; GoCardless BAD is closed to new sign-ups) | provider | AIS bank feeds | `TRUELAYER_CLIENT_ID` / `TRUELAYER_CLIENT_SECRET` or `YAPILY_APPLICATION_UUID` / `YAPILY_APPLICATION_SECRET`, plus `FOLIONYX_OPENBANKING=1` |

## 5. Unverified points

See the bottom of [SOURCES.md](SOURCES.md) — notably the CT2025 taxonomy, the iXBRL rate convention and ix 1.1 in the CT computation, the PSC verification FormIdentifier, CIS whole-pound rounding, the P11D section N Class 1A treatment, the 2027/28 PENDING payroll items and MTD ITSA production access, plus CIS statement timing, FRS first-year discount, right-to-work retention period, AE re-enrolment, DUAA 2025 changes and pending MLR amendments (S.I. 2026/621).
