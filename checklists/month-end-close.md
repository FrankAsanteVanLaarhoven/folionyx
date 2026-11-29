# Month-end close checklist

Use one copy of this checklist per client per month. Do not invent figures. Attach document paths in the Evidence column.

**Approval gate (mandatory):** nothing is **filed, sent, paid or submitted** — including VAT returns, RTI submissions, payment runs, or any letter or return to HMRC or Companies House — until the **client or Frank** has approved. LedgerLead sign-off of the close is not a substitute for that gate. If a statutory deadline is at risk, escalate immediately; do not bypass the gate.

**How to complete:** copy this file into `02-books/<FY>/<MM>/trial-balance-and-workings/` and complete the columns. Status values: `Not started` / `In progress` / `Done` / `N/A` / `Blocked`.

| Field | Value |
| --- | --- |
| Client | *[from intake — do not invent]* |
| Period (YYYY-MM) | |
| Financial year folder | |
| VAT period ending this month? | Yes / No |
| Payroll run(s) this month? | Yes / No |
| Prepared by (CaptureBot) | |
| Payroll prepared by (PayrollBot) | |
| LedgerLead review date | |
| Client or Frank approval (date, person, method) | |
| Destruction-review implications noted? | Yes / No / N/A |

## Owners

| Owner | Role in this close |
| --- | --- |
| CaptureBot | Data entry, document capture, reconciliations draft |
| FilingBot | HMRC / Companies House filings, only after the approval gate |
| ForensicBot | Audit or forensic queries arising in the period |
| ForecastBot | Forecast or budget roll-forward, if in scope |
| FundingBot | Covenant or facility tests, if in scope |
| SocialCommerceBot | Platform / marketplace capture and payout recs |
| PayrollBot | Payroll runs, RTI drafts, pensions, statutory pay, payroll journals and HR records (see [payroll-run.md](payroll-run.md)) |
| TaxBot | Directors' / proprietors' personal-tax knock-ons (dividends, benefits, DLA), Self Assessment and MTD for Income Tax (see [self-assessment.md](self-assessment.md)) |
| LedgerLead | Technical review and close sign-off |
| Client or Frank | Approval gate |

---

## A. Capture and completeness

| Step | Task | Owner | Evidence / path | Status |
| --- | --- | --- | --- | --- |
| A1 | Confirm all source documents for the month are in the archive (sales, purchases, receipts, payroll, platforms, correspondence) and named per the convention | CaptureBot | | |
| A2 | Chase `DOC-MISSING` items; file missing-document notes where a posting is still required | CaptureBot | | |
| A3 | Import or attach bank, card and payment-service feeds/statements for every account | CaptureBot | | |
| A4 | Post sales invoices and credit notes; agree the sales ledger to series 04 | CaptureBot | | |
| A5 | Post platform / social-commerce sales, fees and payouts; reconcile reports to payouts and to the bank | SocialCommerceBot, CaptureBot | | |
| A6 | Post purchase invoices, receipts and expense claims; agree the purchase ledger to series 05 | CaptureBot | | |
| A7 | Review VAT coding on all new postings (Standard 20% / Reduced 5% / Zero / Exempt / Outside scope / reverse charge). Correct before any VAT return is drafted | CaptureBot | | |
| A8 | Confirm every new ledger line has a source-document path | CaptureBot | | |

## B. Payroll and RTI

| Step | Task | Owner | Evidence / path | Status |
| --- | --- | --- | --- | --- |
| B1 | Complete payroll for each pay date in the month using [payroll-run.md](payroll-run.md); agree gross-to-net and employer's NIC/pension to the payroll report | PayrollBot | | |
| B2 | Prepare FPS (and EPS if needed). **Do not submit** until the approval gate in section G is complete, except where the client or Frank has given standing written approval for on-or-before-payday RTI and that approval is on the permanent file | PayrollBot | | |
| B3 | File FPS/EPS acknowledgements in `06-payroll/` and post the payroll journals with paths to the report pack | PayrollBot, CaptureBot | | |
| B4 | Reconcile PAYE/NIC, net wages, pension and any student-loan or other payroll control accounts | PayrollBot, CaptureBot | | |
| B5 | If this month includes 5 April, plan year-end payroll artefacts (P60, final FPS, P11D timetable to 6 July) — do not wait for the company year end if it differs | PayrollBot | | |

## C. Bank, controls and month-end accounting

| Step | Task | Owner | Evidence / path | Status |
| --- | --- | --- | --- | --- |
| C1 | Reconcile every bank, card and payment-service account to the statement. Investigate unreconciled items | CaptureBot | | |
| C2 | **Bank rec sign-off:** LedgerLead reviews and signs the bank reconciliations (date and name on the rec pack). A close is not complete without this sign-off | LedgerLead | | |
| C3 | Reconcile trade debtors, trade creditors, VAT, PAYE, payroll, directors' loan, and other material control accounts | CaptureBot | | |
| C4 | Post accruals and prepayments for the month (or confirm none required), each with a calculation path | CaptureBot | | |
| C5 | Post depreciation (and amortisation) if the policy is to post monthly; otherwise confirm the register is updated for additions and disposals | CaptureBot | | |
| C6 | Review directors' loan / intercompany movements; flag overdrawn DLA or personally paid items | CaptureBot, LedgerLead | | |
| C7 | Review aged debtors and creditors; record any agreed bad-debt or credit-note action (no invented write-offs) | CaptureBot | | |
| C8 | Extract the trial balance and management accounts; sense-check against the prior month and against known activity | CaptureBot, LedgerLead | | |

## D. VAT return (Making Tax Digital) — complete when the VAT period ends this month

Mark the section N/A if no VAT period ends this month.

| Step | Task | Owner | Evidence / path | Status |
| --- | --- | --- | --- | --- |
| D1 | Confirm the scheme (standard, cash accounting, flat rate, annual accounting, retail, or other) and the period dates | CaptureBot | | |
| D1a | Run [vat-return.md](vat-return.md) in full; this section is the summary | CaptureBot | | |
| D2 | Prepare the VAT account and box workings from digitally linked records (MTD). No copy-and-paste between unlinked systems | CaptureBot | | |
| D3 | Include reverse-charge, bad-debt relief, and any OSS figures only where supported by documents. Remember **10-year** retention if OSS (or historic MOSS) applies | CaptureBot | | |
| D4 | LedgerLead reviews the draft return and workings | LedgerLead | | |
| D5 | **Approval gate:** client or Frank approves the return (and any payment amount) in writing | Client or Frank | | |
| D6 | FilingBot submits via compatible MTD software and files the acknowledgement in `07-vat/`. Payment is made only if also approved | FilingBot | | |

## E. Specialist add-ons (N/A if not in scope this month)

| Step | Task | Owner | Evidence / path | Status |
| --- | --- | --- | --- | --- |
| E1 | Roll forward the forecast or budget and explain variances that matter | ForecastBot | | |
| E2 | Test loan covenants or facility conditions that are measured monthly; escalate breaches | FundingBot | | |
| E3 | Respond to any audit, due-diligence or forensic request arising in the period | ForensicBot | | |
| E4a | If the client is a CIS contractor, complete [cis-monthly.md](cis-monthly.md) (return due 19th; payment with PAYE by 22nd electronic) | PayrollBot, CaptureBot | | |
| E4b | Flag director or proprietor personal-tax items arising (dividends declared, benefits, overdrawn DLA, MTD for Income Tax quarterly update due) to TaxBot | TaxBot, LedgerLead | | |
| E4 | Diary Companies House confirmation-statement or other mid-year filings that fall due; do not file without the approval gate | FilingBot | | |

## F. LedgerLead close sign-off

| Step | Task | Owner | Evidence / path | Status |
| --- | --- | --- | --- | --- |
| F1 | Review the pack: TB, bank recs (signed), control recs, VAT draft (if any), payroll, open `DOC-MISSING` items, and specialist notes | LedgerLead | | |
| F2 | Confirm no filing, payment or submission has been made without a recorded client-or-Frank approval | LedgerLead | | |
| F3 | Sign off the month, or list outstanding items that block sign-off | LedgerLead | | |

## G. Approval gate and any submissions

| Step | Task | Owner | Evidence / path | Status |
| --- | --- | --- | --- | --- |
| G1 | Send the close pack (and any proposed filings or payment instructions) to the client or Frank | LedgerLead | | |
| G2 | Record approval or changes. If approval is refused or not received, **do not file, send, pay or submit** | Client or Frank | | |
| G3 | After approval, FilingBot (or the payment operator) executes only the approved items and files acknowledgements | FilingBot | | |

---

LedgerLead sign-off: ______________________ date: __________

Client or Frank approval: ______________________ date: __________

Items expressly approved to file / send / pay / submit (list, or “none”):
